"""
sound.py — نقّي الصوت وارفعه. ffmpeg محلي، مفيش نت.

    python -I sound.py تسجيل.mp4              # يقيس ويقول، ما يكتبش حاجة
    python -I sound.py تسجيل.mp4 --fix        # ينقّي ويرفع
    python -I sound.py تسجيل.mp4 --fix --clean 2 --level -14

بيشيل الهدير والهسهسة، بيلجم القمم الشاردة، وبيرفع الصوت لمستوى
قياسي بالـLUFS. الفيديو بيتنسخ زي ما هو — الصوت بس اللي بيتعاد.

**ليه مش مجرد رفع صوت:** التسجيل الواطي غالبًا قممه لازقة في
السقف (نقرة ماوس، كحّة، خبطة مكتب). رفع مباشر بيكسرها. لازم
تلجم القمم الأول وبعدين ترفع الجسم.
"""

import argparse
import json
import pathlib
import re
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
DROPS = HERE / "_drops"

# درجة التنقية ← (قوة الشيل، أرضية الضوضاء)
CLEAN = {
    0: None,
    1: (6, -30),    # خفيفة — همهمة جهاز بعيدة
    2: (12, -25),   # متوسطة — مروحة أو تكييف
    3: (20, -20),   # قوية — هسهسة مايك رخيص. بتاكل من الصوت
}

AUD = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wma"}


def run(args, timeout=None):
    return subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def probe(src):
    """بيرجّع (فيه صوت؟، فيه صورة؟، الطول بالثواني)."""
    r = run(["ffprobe", "-v", "error", "-show_entries",
             "stream=codec_type", "-show_entries", "format=duration",
             "-of", "json", str(src)])
    if r.returncode != 0:
        raise SystemExit("ffprobe مش عارف يقرا الملف:\n" + r.stderr[-400:])
    d = json.loads(r.stdout or "{}")
    kinds = [s.get("codec_type") for s in d.get("streams", [])]
    dur = float((d.get("format") or {}).get("duration") or 0)
    return "audio" in kinds, "video" in kinds, dur


def steps(clean):
    """سلسلة التنقية اللي قبل الرفع."""
    f = ["highpass=f=80"]                      # هدير وخبط المكتب
    nn = CLEAN.get(clean)
    if nn:
        f.append(f"afftdn=nr={nn[0]}:nf={nn[1]}:tn=1")
    # بيلجم القمم الشاردة عشان الرفع بعدها ما يكسرش
    f.append("acompressor=threshold=-20dB:ratio=3:attack=15:release=200")
    return f


def measure(src, clean, level, say=print):
    """قراية واحدة بتدّي رقمين: الصوت زي ما هو، والصوت داخل الرفع.

    `asplit` بيخلّي الاتنين في نفس فكّ الترميز — قراية واحدة بدل
    اتنين على ملف ٤٣ دقيقة."""
    chain = ",".join(steps(clean))
    fc = (f"[0:a]asplit=2[raw][w];"
          f"[raw]ebur128=peak=true[r];"
          f"[w]{chain},loudnorm=I={level}:TP=-1.5:LRA=11:"
          f"print_format=json[c]")
    say("بيقيس الصوت…")
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(src),
             "-filter_complex", fc, "-map", "[r]", "-map", "[c]",
             "-f", "null", "-"])
    err = r.stderr or ""
    if r.returncode != 0:
        raise SystemExit("القياس فشل:\n" + err[-600:])

    # ناتج loudnorm — آخر كتلة JSON في المخرجات
    js = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", err, re.S)
    if not js:
        raise SystemExit("ما قدرتش أقرا قياس loudnorm:\n" + err[-600:])
    m = json.loads(js[-1])

    # ناتج ebur128 — ملخّص الملف زي ما هو
    raw = {}
    tail = err[err.rfind("Summary:"):] if "Summary:" in err else ""
    for key, pat in (("i", r"Integrated loudness:\s*\n?\s*I:\s*(-?[\d.]+)"),
                     ("lra", r"Loudness range:\s*\n?\s*LRA:\s*(-?[\d.]+)"),
                     ("tp", r"True peak:\s*\n?\s*Peak:\s*(-?[\d.]+)")):
        g = re.search(pat, tail)
        if g:
            raw[key] = float(g.group(1))
    return raw, m


def verdict(raw, level):
    """يقول للمستخدم إيه المشكلة بالظبط."""
    out = []
    i, tp = raw.get("i"), raw.get("tp")
    if i is None:
        return ["ما قدرتش أقيس — الملف غالبًا مفيهوش صوت مسموع."]
    gap = level - i
    if i < -90:
        out.append("الملف ساكت تمامًا.")
    elif gap >= 6:
        out.append(f"الصوت واطي بـ{gap:.0f} ديسيبل عن المستوى الطبيعي.")
    elif gap <= -3:
        out.append(f"الصوت عالي بـ{-gap:.0f} ديسيبل عن المستوى الطبيعي.")
    else:
        out.append("مستوى الصوت كويس.")
    if tp is not None and tp > -1.0:
        out.append(f"والقمم لازقة في السقف ({tp:.1f} dBTP) — "
                   "رفع مباشر هيكسرها. لازم لجم الأول.")
    lra = raw.get("lra")
    if lra is not None and lra > 14:
        out.append(f"والفرق بين الهمس والعالي كبير ({lra:.0f} LU).")
    return out


def pick_out(src, out, audio_only):
    src = pathlib.Path(src)
    ext = ".m4a" if audio_only else src.suffix
    if out:
        return pathlib.Path(out)
    try:
        src.relative_to(HERE)
        base = src.with_suffix("")
    except ValueError:
        DROPS.mkdir(exist_ok=True)
        base = DROPS / src.stem
    dst = base.with_name(base.name + "-صوت" + ext)
    i = 2
    while dst.exists():
        dst = base.with_name(f"{base.name}-صوت-{i}{ext}")
        i += 1
    return dst


def fix(src, m, clean, level, has_video, audio_only, dst, say=print):
    """الرفعة التانية — بالأرقام اللي اتقاست، عشان الهدف يتحقّق بالظبط."""
    chain = steps(clean)
    chain.append(
        "loudnorm=I={}:TP=-1.5:LRA=11:measured_I={}:measured_TP={}"
        ":measured_LRA={}:measured_thresh={}:offset={}:linear=true"
        .format(level, m["input_i"], m["input_tp"], m["input_lra"],
                m["input_thresh"], m["target_offset"]))
    # `level` الافتراضي بيرفع الناتج للسقف، و AAC بيزوّد فوقه
    # تجاوز بين العيّنات. 0.89 = ‎−1 dBFS‎ بيسيب هامش للاتنين.
    chain.append("alimiter=level=disabled:limit=0.89")

    args = ["ffmpeg", "-v", "error", "-stats", "-y", "-i", str(src),
            "-af", ",".join(chain), "-c:a", "aac", "-b:a", "192k",
            "-ar", "48000"]
    if has_video and not audio_only:
        args += ["-c:v", "copy", "-movflags", "+faststart"]
    else:
        args += ["-vn"]
    args.append(str(dst))

    say("بينقّي ويرفع…")
    r = run(args)
    # ffmpeg بيعمل ملف صفر بايت وقت الفشل — الوجود لوحده مش دليل نجاح
    if r.returncode != 0 or not dst.exists() or dst.stat().st_size < 1000:
        dst.unlink(missing_ok=True)
        raise SystemExit("التنقية فشلت:\n" + (r.stderr or "")[-600:])
    return dst


def main():
    ap = argparse.ArgumentParser(description="نقّي الصوت وارفعه")
    ap.add_argument("src")
    ap.add_argument("--fix", action="store_true", help="نفّذ (من غيرها بيقيس بس)")
    ap.add_argument("--level", type=float, default=-16.0,
                    help="المستوى المطلوب بالـLUFS (-16 كلام · -14 سوشيال)")
    ap.add_argument("--clean", type=int, default=1, choices=[0, 1, 2, 3],
                    help="قوة شيل الضوضاء")
    ap.add_argument("--audio-only", action="store_true",
                    help="طلّع صوت بس من غير الصورة")
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", dest="js", default=None)
    a = ap.parse_args()

    src = pathlib.Path(a.src)
    if not src.exists():
        raise SystemExit(f"مفيش ملف: {src}")
    has_a, has_v, dur = probe(src)
    if not has_a:
        raise SystemExit("الملف ده مفهوش صوت خالص.")

    raw, m = measure(src, a.clean, a.level)
    res = {"src": str(src), "dur": round(dur, 1),
           "before": raw, "level": a.level, "clean": a.clean}

    print()
    print(f"الطول: {dur / 60:.1f} دقيقة")
    if raw.get("i") is not None:
        print(f"الصوت دلوقتي: {raw['i']:.1f} LUFS   "
              f"أعلى قمة: {raw.get('tp', 0):.1f} dBTP")
    for line in verdict(raw, a.level):
        print("  " + line)
    print()

    if not a.fix:
        print("للتنفيذ: زوّد --fix")
        if a.js:
            pathlib.Path(a.js).write_text(
                json.dumps(res, ensure_ascii=False, indent=2),
                encoding="utf-8")
        return

    dst = pick_out(src, a.out, a.audio_only)
    fix(src, m, a.clean, a.level, has_v, a.audio_only, dst)
    res["out"] = str(dst)
    res["mb"] = round(dst.stat().st_size / 1048576, 2)
    print(f"\nخلص: {dst.name}  ({res['mb']} ميجا)")
    print(f"المستوى بقى: {a.level:.0f} LUFS")

    if a.js:
        pathlib.Path(a.js).write_text(
            json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
