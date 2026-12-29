"""شيل الهوا — السكتات و«الآآآه» من مونتاج.

بياخد اسم مونتاج، بيحلّل صوته، وبيشيل:

  · **السكتات** الأطول من حد معيّن — بيسيب ٠.١٥ث سكوت طبيعي.
    من غيرها الكلام بيطلع متلهّث مش محترف.

  · **الحشو المسحوب** («آآآه») — ده صوت **مسموع**، فكشف السكوت
    مابيشوفوش خالص. بيتعرف بحاجتين مع بعض: طاقته شبه ثابتة على
    مدى طويل، ومافيهوش أي ذروة حروف ساكنة. المدّ الطبيعي جوه
    كلمة (مثلاً «ماااك») فيه حروف ساكنة على طرفه فبيفضل.

القص بيمشي على **زمن الريل**: كل لقطة في كل تراك بتتقطّع عند
المناطق دي وتتزحلق، فالصورة والصوت بيفضلوا متزامنين. نقط
الكاميرا بتتعاد من أول كل قطعة لأنها بتتقاس من بداية اللقطة.

    python -I -X utf8 tighten.py <اسم>            # يقول بس
    python -I -X utf8 tighten.py <اسم> --apply    # ينفّذ

نسخة من المستند بتتحفظ جنبه قبل أي تغيير.
"""
import argparse
import json
import pathlib
import shutil
import subprocess

# ويندوز بيفتح نافذة كومند سودا لكل عملية ابن لما الأب نفسه مالوش
# كونسول — والأداة بتشتغل بـ`pythonw`. يعني كل نداء ffmpeg أو ffprobe
# كان بينطّ نافذة قدام المستخدم وبتفضل قاعدة لحد ما العملية تخلص،
# وفيه ٥٦ نداء في الأدوات. بيتقري «الكومند بيهنج».
# `subprocess.run` و`check_output` و`call` كلهم بيعدّوا على `Popen`،
# فالحارس هنا بيغطّيهم كلهم من غير ما نلمس أي نداء.
if __import__("sys").platform == "win32":
    _VW_POPEN = subprocess.Popen

    class _VwPopen(_VW_POPEN):
        def __init__(self, *a, **k):
            k["creationflags"] = k.get("creationflags", 0) | 0x08000000
            super().__init__(*a, **k)

    subprocess.Popen = _VwPopen

import sys
import tempfile

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")

HERE = pathlib.Path(__file__).parent
EDITS = HERE / "edits"

WIN = 320            # ٢٠ ملي عند ١٦ كيلو
SR = 16000
QUIET = -30.0        # تحتها يبقى سكوت
KEEP = 0.15          # السكوت الطبيعي اللي بيفضل
MIN_SIL = 0.32       # أقصر سكتة تستاهل القص
MIN_UH = 0.36        # أقصر حشو
MIN_GAIN = 0.20      # أقصر قص يستاهل — أقل من كده بيقسّم لقطة ببلاش
EDGE = 0.25          # سكتة أول وآخر الريل بتفضل: الافتتاحية والنهاية
FLAT = 2.4           # ثبات الطاقة — أقل من كده يبقى صوت مسحوب


def media(src):
    p = pathlib.Path(src)
    return p if p.is_absolute() else (HERE / src)


def timeline_audio(doc, wav):
    """بيبني صوت الريل كله زي ما الرندر بيبنيه بالظبط."""
    au = [c for tr in doc["tracks"] if tr["kind"] == "audio"
          for c in tr["clips"] if media(c.get("src", "")).exists()]
    if not au:
        return False
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for c in au:
        cmd += ["-i", str(media(c["src"]))]
    parts, labels = [], []
    for i, c in enumerate(au):
        a0 = float(c.get("in", 0))
        a1 = a0 + float(c["dur"])
        dl = int(float(c["t"]) * 1000)
        parts.append(f"[{i}:a]atrim=start={a0:.3f}:end={a1:.3f},"
                     f"asetpts=PTS-STARTPTS,adelay={dl}|{dl},"
                     f"volume={float(c.get('gain', 1.0)):.3f}[a{i}]")
        labels.append(f"[a{i}]")
    parts.append("".join(labels) +
                 f"amix=inputs={len(labels)}:duration=longest:normalize=0[o]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[o]",
            "-ac", "1", "-ar", str(SR), "-t", f"{doc['duration']:.3f}",
            str(wav)]
    subprocess.run(cmd, check=True, capture_output=True)
    return True


def analyse(wav, keep=KEEP):
    """بيرجّع (مناطق القص، التفاصيل)."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(wav), "-f", "s16le",
         "-ac", "1", "-ar", str(SR), "-"],
        capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    n = len(a) // WIN
    f = a[:n * WIN].reshape(n, WIN)
    db = 20 * np.log10(np.maximum(np.sqrt((f ** 2).mean(axis=1)), 1) / 32768)
    # معدّل عبور الصفر: الحروف الساكنة بتقفّزه، حرف العلة بيخلّيه
    # واطي وثابت. ده اللي بيفرّق الحشو عن المدّ جوه كلمة.
    zcr = (np.abs(np.diff(np.sign(f), axis=1)) > 0).mean(axis=1)

    found = []

    # --- السكتات
    i = 0
    while i < n:
        if db[i] > QUIET:
            i += 1
            continue
        j = i
        while j < n and db[j] <= QUIET:
            j += 1
        s, e = i * 0.02, j * 0.02
        # سكوت الافتتاحية والنهاية مقصود — الريل بيفتح ويقفل عليه
        on_edge = s < EDGE or e > (n * 0.02) - EDGE
        if (j - i) * 0.02 >= MIN_SIL and not on_edge:
            found.append({"kind": "سكتة", "s": s, "e": e,
                          "cut": (s, max(s, e - keep))})
        i = j

    # --- الحشو المسحوب
    m = int(MIN_UH / 0.02)
    i = 0
    while i < n - m:
        if db[i] <= QUIET:
            i += 1
            continue
        j = i
        while j < n and db[j] > QUIET:
            j += 1
        k = i
        while k < j - m:
            if db[k:k + m].std() < FLAT:
                e = k + m
                while e < j and db[k:e + 1].std() < FLAT + 0.4:
                    e += 1
                z = zcr[k:e]
                spikes = int((z > z.min() * 2.2 + 0.03).sum())
                # صفر بالظبط: أي ذروة ساكنة معناها كلام. أحسن
                # نسيب حشوة من إننا ناكل كلمة
                if spikes == 0:
                    found.append({"kind": "آآآه", "s": k * 0.02,
                                  "e": e * 0.02,
                                  "cut": (k * 0.02, e * 0.02)})
                k = e
            else:
                k += 1
        i = j

    found.sort(key=lambda x: x["s"])
    cuts = []
    for it in found:
        s, e = it["cut"]
        if e - s < MIN_GAIN:
            continue
        if cuts and s <= cuts[-1][1] + 0.08:
            cuts[-1] = (cuts[-1][0], max(cuts[-1][1], e))
        else:
            cuts.append((s, e))
    return cuts, found


# ------------------------------------------------- جراحة التايم لاين
def surgery(doc, cuts, fps):
    def snap(x):
        # من غير تقريب عشري: سماحية فحص التداخل ١e-6، والتقريب
        # لأربع خانات بيخلّي نهاية القطعة تتعدّى بداية اللي بعدها
        return round(x * fps) / fps

    cuts = [(snap(a), snap(b)) for a, b in cuts if snap(b) > snap(a)]

    def removed(t):
        r = 0.0
        for a, b in cuts:
            if t <= a:
                break
            r += min(t, b) - a
        return r

    def M(t):
        return snap(t - removed(t))

    def pieces(t0, t1):
        out, cur = [], t0
        for a, b in cuts:
            if b <= cur or a >= t1:
                continue
            if a > cur:
                out.append((cur, min(a, t1)))
            cur = max(cur, b)
        if cur < t1:
            out.append((cur, t1))
        return [(s, e) for s, e in out if e - s > 0.05]

    def cam_at(keys, rel):
        ks = sorted(keys, key=lambda k: k["t"])
        if rel <= ks[0]["t"]:
            return dict(ks[0])
        for p, q in zip(ks, ks[1:]):
            if p["t"] <= rel <= q["t"]:
                u = 0 if q["t"] == p["t"] else (rel - p["t"]) / (q["t"] - p["t"])
                return {k: p[k] + (q[k] - p[k]) * u
                        for k in ("zoom", "panX", "panY") if k in p}
        return dict(ks[-1])

    for tr in doc["tracks"]:
        new = []
        for c in tr["clips"]:
            t0 = float(c["t"])
            t1 = t0 + float(c["dur"])
            if tr["kind"] == "text":
                # النص ما يتقطّعش — بيتزحلق وبس
                a, b = M(t0), M(t1)
                if b - a < 0.3:
                    b = a + 0.3
                c["t"], c["dur"] = a, snap(b - a)
                new.append(c)
                continue
            segs = pieces(t0, t1)
            for idx, (s, e) in enumerate(segs):
                nc = json.loads(json.dumps(c))
                nc["t"] = M(s)
                nc["dur"] = snap(M(e) - M(s))
                if "in" in nc:
                    nc["in"] = snap(float(c.get("in", 0)) + (s - t0))
                if idx:
                    nc["id"] = f"{c['id']}_{idx}"
                    # قطع جوه نفس اللقطة: حاد. التلاشي بيزدوّج الخلفية
                    nc["transIn"] = 0.02
                if c.get("camk"):
                    k0 = cam_at(c["camk"], s - t0)
                    k1 = cam_at(c["camk"], e - t0)
                    k0["t"], k1["t"] = 0, snap(e - s)
                    nc["camk"] = [k0, k1]
                new.append(nc)
        tr["clips"] = new

    doc["duration"] = M(doc["duration"])
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--keep", type=float, default=KEEP,
                    help="السكوت اللي يفضل بعد كل قص (ثانية)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--json", dest="js", action="store_true")
    a = ap.parse_args()

    p = EDITS / f"{a.name}.json"
    if not p.exists():
        print("مفيش مونتاج بالاسم ده:", a.name)
        return 2
    doc = json.loads(p.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory() as td:
        wav = pathlib.Path(td) / "t.wav"
        if not timeline_audio(doc, wav):
            print("المونتاج مالوش تراك صوت")
            return 2
        cuts, found = analyse(wav, a.keep)

    tot = sum(b - s for s, b in cuts)
    if a.js:
        print(json.dumps({"cuts": cuts, "found": found, "total": tot,
                          "duration": doc["duration"]}, ensure_ascii=False))
        return 0

    if not cuts:
        print("مفيش هوا يتشال — الكلام متراصّ أصلاً")
        return 0

    print(f"{'النوع':<8}{'من':>8}{'لـ':>8}{'يتشال':>8}")
    for it in found:
        s, e = it["cut"]
        if e - s >= MIN_GAIN:
            print(f"{it['kind']:<8}{it['s']:>8.2f}{it['e']:>8.2f}{e - s:>8.2f}")
    print()
    print(f"المجموع: {tot:.2f}ث   الطول {doc['duration']:.2f} ← "
          f"{doc['duration'] - tot:.2f}")

    if not a.apply:
        print("\nده عرض بس. ضيف --apply عشان ينفّذ.")
        return 0

    bak = p.with_suffix(".json.bak")
    shutil.copy2(p, bak)
    doc = surgery(doc, cuts, float(doc.get("fps", 30)))
    tmp = p.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, indent=1))
    tmp.replace(p)
    print(f"\nاتنفّذ. النسخة القديمة في {bak.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
