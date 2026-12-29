"""
match.py — يوحّد ألوان وإضاءة لقطات مونتاج.

    python -I match.py اسم-المونتاج
    python -I match.py اسم-المونتاج --apply      # يكتب التعديل في المستند
    python -I match.py اسم-المونتاج --target 0.46

بيقيس متوسط السطوع ونسبة الأحمر للأزرق في كل لقطة، وبيحسب لكل
واحدة تعريض وحرارة وصبغة تقرّبها من المتوسط العام — فاللقطات اللي
من قاعة باردة واللي من صالة دافية يبقوا على نفس النغمة.

الحسابات بتتكتب في `grade` على الكليب، والمحرّك بيطبّقها في
المعاينة وفي الرندر بنفس الكود.
"""

import argparse
import importlib.util
import json
import pathlib
import statistics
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

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location("edit", HERE / "edit.py")
E = importlib.util.module_from_spec(spec)
spec.loader.exec_module(E)

SAMPLES = 3            # فريمات لكل لقطة
SIZE = 64              # بنصغّرها جدًا — إحنا عايزين المتوسط بس


def means(path, start, dur, crop=None):
    """متوسط R G B للقطة. بيرجّع None لو مش قادر يقراها."""
    path = pathlib.Path(path)
    # الصورة الثابتة فريم واحد، و-ss عليها بيرجّع فاضي حتى بصفر
    still = path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp")
    vals = []
    for i in range(1 if still else SAMPLES):
        pre = []
        if not still:
            at = start + dur * (i + 0.5) / SAMPLES
            pre = ["-ss", f"{at:.3f}"]
        r = subprocess.run(
            ["ffmpeg", "-v", "error", *pre, "-i", str(path),
             "-map", "0:v:0", "-frames:v", "1",
             "-vf", (f"crop={crop[0]}:{crop[1]}:{crop[2]}:{crop[3]},"
                     if crop else "") + f"scale={SIZE}:{SIZE}",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True)
        buf = r.stdout
        if len(buf) < SIZE * SIZE * 3:
            continue
        n = SIZE * SIZE
        vals.append([sum(buf[j::3]) / n / 255 for j in range(3)])
    if not vals:
        return None
    return [sum(v[j] for v in vals) / len(vals) for j in range(3)]


def visible(c, W=1080, H=1920):
    """الجزء اللي بيبان فعلاً من اللقطة بعد القص والزووم والإزاحة.
    من غير ده بنقيس بكسلات المتفرّج مش شايفها، والنتيجة بتطلع غلط."""
    sw, sh = float(c.get("srcW") or W), float(c.get("srcH") or H)
    r = str(c.get("ratio") or "").split(":")
    bw, bh, bx, by = sw, sh, 0.0, 0.0
    if len(r) == 2 and r[0].isdigit() and r[1].isdigit():
        want = int(r[0]) / int(r[1])
        if sw / sh > want:
            bw = sh * want
            bx = (sw - bw) / 2
        else:
            bh = sw / want
            by = (sh - bh) / 2
    # الزووم: نقيس عند نص الحركة
    ks = [k.get("zoom", 1) for k in (c.get("camk") or [])] or [c.get("zoom", 1)]
    zoom = sum(float(z) for z in ks) / len(ks)
    pan = (c.get("camk") or [{}])[0].get("panX", c.get("panX", 0)) or 0
    pick = min if (c.get("fit") == "contain") else max
    k = pick(W / bw, H / bh) * max(0.05, float(zoom))
    vw, vh = W / k, H / k
    cx = bx + bw / 2 - float(pan) * W / k
    cy = by + bh / 2
    x = max(0, min(sw - vw, cx - vw / 2))
    y = max(0, min(sh - vh, cy - vh / 2))
    return int(max(2, min(sw, vw))), int(max(2, min(sh, vh))), int(x), int(y)


def levels(path, start, dur, crop=None):
    """نقطة السواد والبياض الحقيقية — مئين ١ و٩٩ من التدرّج الرمادي.
    دي اللي بتخلي لقطة سوادها عميق وجنبها سوادها لبني."""
    path = pathlib.Path(path)
    still = path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp")
    buf = b""
    for i in range(1 if still else SAMPLES):
        pre = []
        if not still:
            at = start + dur * (i + 0.5) / SAMPLES
            pre = ["-ss", f"{at:.3f}"]
        r = subprocess.run(
            ["ffmpeg", "-v", "error", *pre, "-i", str(path),
             "-map", "0:v:0", "-frames:v", "1",
             "-vf", (f"crop={crop[0]}:{crop[1]}:{crop[2]}:{crop[3]},"
                     if crop else "") + "scale=96:96",
             "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
        buf += r.stdout
    if not buf:
        return None
    b2 = sorted(buf)
    n = len(b2)
    return (b2[int(n * 0.01)] / 255, b2[n // 2] / 255,
            b2[int(n * 0.99)] / 255)


def luma(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def analyse(doc, target=None, quiet=False):
    shots = []
    for tr in doc["tracks"]:
        if tr["kind"] != "video":
            continue
        for c in tr["clips"]:
            if not c.get("src") or c.get("nograde"):
                continue      # كروت وخلفيات مصنوعة مالهاش لازمة تتوزن
            m = E.resolve_media(c["src"])
            if not m:
                continue
            cr = visible(c, doc.get("w", 1080), doc.get("h", 1920))
            rgb = means(m, float(c.get("in", 0) or 0), float(c["dur"]), cr)
            if not rgb:
                continue
            lv = levels(m, float(c.get("in", 0) or 0), float(c["dur"]), cr)
            shots.append((c, rgb, lv))
            if not quiet:
                print(f"   {c['id']:10} سطوع {luma(rgb):.3f} "
                      f"أحمر/أزرق {rgb[0] / max(1e-6, rgb[2]):.3f}"
                      + (f" · أسود {lv[0]:.3f} وسط {lv[1]:.3f} "
                         f"أبيض {lv[2]:.3f}" if lv else ""),
                      flush=True)
    if not shots:
        raise SystemExit("مفيش لقطات أقدر أقيسها.")

    L = [luma(r) for _, r, _l in shots]
    RB = [r[0] / max(1e-6, r[2]) for _, r, _l in shots]
    GL = [r[1] / max(1e-6, luma(r)) for _, r, _l in shots]
    tL = float(target) if target else statistics.median(L)
    tRB = statistics.median(RB)
    tGL = statistics.median(GL)

    # الهدف للسواد والبياض: أعمق سواد وأفتح بياض موجودين فعلاً،
    # عشان ما نكسرش تفاصيل في لقطة عشان لقطة تانية
    bs = [l[0] for _, _, l in shots if l]
    ms = [l[1] for _, _, l in shots if l]
    ws = [l[2] for _, _, l in shots if l]
    tB = statistics.median(bs) if bs else 0.0
    tM = statistics.median(ms) if ms else 0.5
    tW = statistics.median(ws) if ws else 1.0

    out = []
    for c, rgb, lv in shots:
        # حرارة: نسبة الأحمر للأزرق. سالب = نبرّدها
        rb = rgb[0] / max(1e-6, rgb[2])
        temp = max(-0.25, min(0.25, (tRB / rb - 1) / 0.6))
        gl = rgb[1] / max(1e-6, luma(rgb))
        tint = max(-0.4, min(0.4, (tGL / max(1e-6, gl) - 1) / 0.6))
        g = {"temp": round(temp, 3), "tint": round(tint, 3),
             "lift": 0, "gamma": 1}

        if lv:
            # الفلتر بيعمل: out = (in - black) / (white - black)
            # عايزين b0 تروح tB و w0 تروح tW، فالحل:
            #   white - black = (w0-b0)/(tW-tB)
            #   black = b0 - tB*(white-black)
            # من غير أي قصقصة، وإلا المعادلة تتكسر والنتيجة تبقى
            # أوحش من غير تدريج أصلاً.
            b0, m0, w0 = lv
            # الجاما بتتحط الأول، فنحلّها عشان الوسط يقع في مكانه
            # بعد المدّ. بحث بسيط — مفيش حل مباشر للمعادلة دي.
            R = (tM - tB) / max(1e-6, tW - tB)
            lo, hi = 0.45, 2.2

            def ratio(gm):
                e = 1.0 / gm
                bb, mm, ww = b0 ** e, m0 ** e, w0 ** e
                return (mm - bb) / max(1e-6, ww - bb)

            for _ in range(40):
                mid = (lo + hi) / 2
                if ratio(mid) < R:
                    lo = mid
                else:
                    hi = mid
            gam = round((lo + hi) / 2, 3)
            e = 1.0 / gam
            bb, ww = b0 ** e, w0 ** e
            width = max(0.02, ww - bb) / max(0.05, tW - tB)
            black = bb - tB * width
            g["gamma"] = gam
            g["black"] = round(black, 4)
            g["white"] = round(black + width, 4)
            g["exposure"] = 1
        else:
            g["exposure"] = round(
                max(0.80, min(1.25, tL / max(1e-6, luma(rgb)))), 3)
        out.append((c, g))
    return out, {"luma": round(tL, 3), "rb": round(tRB, 3),
                 "black": round(tB, 3), "white": round(tW, 3)}


# أسماء التوحيد ← حقول basic في ui/grade.js
_MAP = {"exposure": "exposure", "temp": "temp", "tint": "tint",
        "gamma": "gamma", "black": "blackPoint", "white": "whitePoint"}


def write_basic(cur, g):
    """بيكتب نتيجة التوحيد في basic ويسيب باقي الأقسام زي ما هي.

    نقط الإخراج (اللوك) بتفضل — التوحيد بيظبط اللقطات على بعض،
    واللوك بيحدّد المدى النهائي. والحقول اللي المستخدم ظبّطها
    بإيده (كونتراست · هايلايت · ظلال · تشبّع) ما بتتمسحش.
    """
    cur = cur or {}
    # الشكل القديم المسطّح بيترفع لمكانه الأول
    basic = dict(cur.get("basic") or {})
    out = dict(cur.get("out") or {})
    if "basic" not in cur:
        for ok, nk in _MAP.items():
            if ok in cur:
                basic[nk] = cur[ok]
        for ok in ("lift", "sat"):
            if ok in cur:
                basic[ok] = cur[ok]
    if "out" not in cur:
        if "outBlack" in cur:
            out["black"] = cur["outBlack"]
        if "outWhite" in cur:
            out["white"] = cur["outWhite"]
    # وبعدين المقيس بياخد مكانه
    for ok, nk in _MAP.items():
        basic.pop(nk, None)
        if ok in g:
            basic[nk] = g[ok]
    res = {}
    if basic:
        res["basic"] = basic
    if out:
        res["out"] = out
    return res


def main():
    ap = argparse.ArgumentParser(description="وحّد ألوان وإضاءة اللقطات")
    ap.add_argument("name")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--target", type=float, default=None)
    ap.add_argument("--json", dest="js", default=None)
    a = ap.parse_args()

    doc = E.load(a.name)
    print("بيقيس اللقطات…", flush=True)
    res, tgt = analyse(doc, a.target)
    print()
    print(f"الهدف: سطوع {tgt['luma']} · أحمر/أزرق {tgt['rb']}")
    print()
    for c, g in res:
        print(f"  {c['id']:10} تعريض {g['exposure']:.3f} · "
              f"حرارة {g['temp']:+.3f} · صبغة {g['tint']:+.3f}"
              + (f" · أسود {g['black']:+.3f} أبيض {g['white']:.3f} "
                 f"جاما {g['gamma']:.2f}" if "black" in g else ""))
    if a.apply:
        for c, g in res:
            c["grade"] = write_basic(c.get("grade"), g)
        E.save(doc)
        print()
        print(f"اتكتبت على {len(res)} لقطة في {a.name}")
    if a.js:
        pathlib.Path(a.js).write_text(json.dumps(
            {"target": tgt, "grades": {c["id"]: g for c, g in res}},
            ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
