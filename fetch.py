"""
fetch.py — ينزّل فيديو من لينك (تيك توك · إنستجرام · يوتيوب · إلخ).

    python -I fetch.py "https://www.tiktok.com/@x/video/123"
    python -I fetch.py "<لينك>" --audio          # الصوت بس، mp3
    python -I fetch.py "<لينك>" --json out.json

الملف بينزل في `_drops/` جنب الأداة، فبيبان على طول في لوحة
«ملفات المشروع» وفي المونتاج.

ده الجزء الوحيد في الأداة اللي بيحتاج نت — لأن ده شغله.
"""

import argparse
import json
import pathlib
import re
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent
DROPS = HERE / "_drops"


def safe(name, limit=60):
    name = re.sub(r'[\\/:*?"<>|\r\n\t]', " ", str(name))
    name = re.sub(r"\s+", " ", name).strip(" .")
    return (name[:limit] or "فيديو").strip()


def fetch(url, audio=False, quiet=False):
    try:
        import yt_dlp
    except ImportError:
        raise SystemExit("yt-dlp مش متسطّب. pip install yt-dlp")

    DROPS.mkdir(exist_ok=True)
    seen = {}

    def hook(d):
        if quiet:
            return
        if d["status"] == "downloading":
            pct = d.get("_percent_str", "").strip()
            # السيرفر بيقرا السطور دي ويطلّعها كتقدّم
            if pct and pct != seen.get("pct"):
                seen["pct"] = pct
                print(f"   {pct}", flush=True)
        elif d["status"] == "finished":
            print("   خلص التنزيل، بيجهّز الملف…", flush=True)

    opts = {
        "outtmpl": str(DROPS / "%(title).60s [%(id)s].%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "noprogress": True,     # سطور yt-dlp بتتلخبط مع سطورنا
        "no_warnings": True,
        "progress_hooks": [hook],
        "restrictfilenames": False,
        "windowsfilenames": True,
        "overwrites": False,
    }
    if audio:
        opts["format"] = "ba/b"
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio",
                                   "preferredcodec": "mp3",
                                   "preferredquality": "192"}]
    else:
        opts["format"] = "bv*+ba/b"
        opts["merge_output_format"] = "mp4"

    if not quiet:
        print("بينزّل…", flush=True)

    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=True)

    path = None
    for d in (info.get("requested_downloads") or []):
        if d.get("filepath"):
            path = pathlib.Path(d["filepath"])
    if path is None:
        path = pathlib.Path(info.get("_filename") or "")
    if not path or not path.exists():
        raise SystemExit("نزّل بس ما لقيتش الملف — جرّب تاني.")

    try:
        rel = path.relative_to(HERE).as_posix()
    except ValueError:
        rel = str(path)

    return {
        "src": rel,
        "name": path.name,
        "title": info.get("title") or path.stem,
        "uploader": info.get("uploader") or "",
        "dur": round(float(info.get("duration") or 0), 2),
        "mb": round(path.stat().st_size / 1048576, 2),
        "site": info.get("extractor_key") or "",
    }


def main():
    ap = argparse.ArgumentParser(description="نزّل فيديو من لينك")
    ap.add_argument("url")
    ap.add_argument("--audio", action="store_true", help="الصوت بس (mp3)")
    ap.add_argument("--json", dest="js", default=None)
    a = ap.parse_args()

    r = fetch(a.url, a.audio)
    print()
    print(f"خلص: {r['name']}")
    print(f"  {r['site']} · {r['dur']:.0f}ث · {r['mb']} ميجا")
    if r["uploader"]:
        print(f"  من: {r['uploader']}")
    if a.js:
        pathlib.Path(a.js).write_text(
            json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
