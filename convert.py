"""
convert.py — حوّل أي ملف لأي صيغة. ffmpeg محلي، مفيش نت.

    python -I convert.py فيديو.mp4 mp3
    python -I convert.py فيديو.mp4 mp4 --json out.json

الصيغ: mp3 · wav · m4a  (صوت)  ·  mp4 · webm  (فيديو)  ·  gif
الناتج بينزل جنب الملف الأصلي، أو في `_drops/` لو الأصل برّه الأداة.
"""

import argparse
import json
import pathlib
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

# الصيغة ← (امتداد، أوامر ffmpeg)
RECIPES = {
    "mp3": (".mp3", ["-vn", "-c:a", "libmp3lame", "-b:a", "192k"]),
    "wav": (".wav", ["-vn", "-c:a", "pcm_s16le", "-ar", "48000"]),
    "m4a": (".m4a", ["-vn", "-c:a", "aac", "-b:a", "192k"]),
    "mp4": (".mp4", ["-c:v", "libx264", "-preset", "medium", "-crf", "20",
                     "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                     "-movflags", "+faststart"]),
    "webm": (".webm", ["-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0",
                       "-c:a", "libopus"]),
    "gif": (".gif", ["-vf", "fps=12,scale=480:-1:flags=lanczos", "-loop", "0"]),
}


def convert(src, fmt, out=None, quiet=False):
    src = pathlib.Path(src)
    if not src.exists():
        raise SystemExit(f"مفيش ملف: {src}")
    fmt = fmt.lower().lstrip(".")
    if fmt not in RECIPES:
        raise SystemExit(f"صيغة مش معروفة: {fmt}. المتاح: "
                         + " · ".join(RECIPES))

    ext, args = RECIPES[fmt]
    if out:
        dst = pathlib.Path(out)
    else:
        # جوه الأداة؟ يفضل مكانه. برّه؟ ينزل في _drops عشان يبان في الواجهة
        try:
            src.relative_to(HERE)
            dst = src.with_suffix(ext)
        except ValueError:
            DROPS.mkdir(exist_ok=True)
            dst = DROPS / (src.stem + ext)
    if dst.resolve() == src.resolve():
        dst = dst.with_name(dst.stem + "-محوّل" + ext)
    i = 2
    while dst.exists():
        dst = dst.with_name(f"{dst.stem.rstrip('0123456789-')}-{i}{ext}")
        i += 1

    if not quiet:
        print(f"بيحوّل لـ{fmt}…", flush=True)
    r = subprocess.run(["ffmpeg", "-v", "error", "-stats", "-y",
                        "-i", str(src), *args, str(dst)],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    # ffmpeg بيعمل ملف صفر بايت وقت الفشل — الوجود لوحده مش دليل نجاح
    if r.returncode != 0 or not dst.exists() or dst.stat().st_size < 1000:
        dst.unlink(missing_ok=True)
        raise SystemExit("التحويل فشل:\n" + (r.stderr or "")[-600:])

    try:
        rel = dst.relative_to(HERE).as_posix()
    except ValueError:
        rel = str(dst)
    return {"src": rel, "name": dst.name,
            "mb": round(dst.stat().st_size / 1048576, 2)}


def main():
    ap = argparse.ArgumentParser(description="حوّل أي ملف لأي صيغة")
    ap.add_argument("src")
    ap.add_argument("fmt", help=" · ".join(RECIPES))
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", dest="js", default=None)
    a = ap.parse_args()

    r = convert(a.src, a.fmt, a.out)
    print(f"خلص: {r['name']}  ({r['mb']} ميجا)")
    if a.js:
        pathlib.Path(a.js).write_text(
            json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
