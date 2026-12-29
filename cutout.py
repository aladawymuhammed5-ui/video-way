"""
cutout.py — يعزل الشخص من فيديو ويطلّع WebM بخلفية شفافة.

    python -I cutout.py لقطة.mp4
    python -I cutout.py لقطة.mp4 --start 3 --dur 6
    python -I cutout.py لقطة.mp4 --json out.json

الناتج في `_drops/` — ملف WebM فيه الشخص بس، الخلفية شفافة. تحطه
على تراك فوق أي لقطة تانية في المونتاج فيبان عليها.

RobustVideoMatting بـonnxruntime — محلي بالكامل، مفيش نت.
بياخد حوالي ٦ فريمات في الثانية، يعني لقطة ١٠ ثواني ≈ دقيقة.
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
import time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent
MODEL = HERE / "models" / "rvm_mobilenetv3_fp32.onnx"
DROPS = HERE / "_drops"


def probe(src):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate",
         "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(src)],
        capture_output=True, text=True)
    vals = [x for x in r.stdout.split() if x]
    w, h = int(vals[0]), int(vals[1])
    num, den = vals[2].split("/")
    fps = float(num) / float(den or 1)
    dur = float(vals[3]) if len(vals) > 3 else 0.0
    return w, h, fps, dur


IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def harden(a):
    """القناع بيطلع نص شفاف على جسم الشخص نفسه، فاللي تحته بيبان
    من خلاله — يعني لو غمّقت الخلفية الراجل بيتغمّق معاها. بنشدّه:
    اللي فوق ٠.٧ يبقى صلب، واللي تحت ٠.٢ يبقى شفاف، والحافة بينهم
    تفضل ناعمة عشان ما يبانش مقصوص بمقص."""
    import numpy as np
    return np.clip((a - 0.2) / 0.5, 0, 1)


def run_still(src, out=None, width=1080, quiet=False):
    """صورة ثابتة ← PNG بخلفية شفافة.

    ffmpeg بيتعامل مع الصورة كأنها فيديو فريمين وبيتجاهل اتجاه
    الـEXIF، فنص الصور الراسية كانت بتطلع مقلوبة أو فاضية. بنقراها
    بـPIL ونقلبها بنفسنا."""
    import numpy as np
    import onnxruntime as ort
    from PIL import Image, ImageOps

    t0 = time.time()
    with Image.open(src) as im0:
        im = ImageOps.exif_transpose(im0).convert("RGB")
    w0, h0 = im.size
    W = min(width, w0) // 2 * 2
    H = int(round(W * h0 / w0 / 2)) * 2
    im = im.resize((W, H), Image.LANCZOS)
    if not quiet:
        print(f"صورة · {W}x{H}", flush=True)

    img = np.asarray(im, np.uint8)
    sess = ort.InferenceSession(str(MODEL),
                                providers=["CPUExecutionProvider"])
    rec = [np.zeros((1, 1, 1, 1), np.float32)] * 4
    src_t = (img.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
    # الموديل متدرّب على فيديو، فأول فريم بيطلع قناع ضعيف. بنعدّيه
    # مرتين والحالة المخزّنة بتتحسّن.
    for _ in range(2):
        fgr, pha, *rec = sess.run(None, {
            "src": src_t, "r1i": rec[0], "r2i": rec[1],
            "r3i": rec[2], "r4i": rec[3],
            "downsample_ratio": np.array([0.5], np.float32)})
    a = harden(np.clip(pha[0, 0], 0, 1))
    cover = float((a > 0.5).mean())
    if cover < 0.005:
        raise SystemExit("العزل ما لقاش شخص واضح في الصورة دي.")

    DROPS.mkdir(exist_ok=True)
    dst = pathlib.Path(out) if out else DROPS / (src.stem[:40] + "-معزول.png")
    i = 2
    while dst.exists():
        dst = dst.with_name(f"{dst.stem.rstrip('0123456789-')}-{i}.png")
        i += 1
    Image.fromarray(np.dstack([img, (a * 255).astype(np.uint8)]),
                    "RGBA").save(dst)
    try:
        rel = dst.relative_to(HERE).as_posix()
    except ValueError:
        rel = str(dst)
    return {"src": rel, "name": dst.name, "kind": "image",
            "srcW": W, "srcH": H,
            "mb": round(dst.stat().st_size / 1048576, 2),
            "cover": round(cover, 3),
            "seconds": round(time.time() - t0, 1)}


def run(src, start=0.0, dur=None, out=None, width=720, quiet=False):
    import numpy as np
    import onnxruntime as ort

    src = pathlib.Path(src)
    if not src.exists():
        raise SystemExit(f"مفيش ملف: {src}")
    if not MODEL.exists():
        raise SystemExit(f"مفيش موديل العزل: {MODEL}")
    if src.suffix.lower() in IMG_EXT:
        return run_still(src, out=out, quiet=quiet)

    w0, h0, fps, total_dur = probe(src)
    dur = float(dur or max(0.1, total_dur - start))
    # الموديل بيشتغل على عرض أصغر — أسرع بكتير والفرق مش باين
    W = min(width, w0) // 2 * 2
    H = int(round(W * h0 / w0 / 2)) * 2
    frames = max(1, int(dur * fps))

    DROPS.mkdir(exist_ok=True)
    dst = pathlib.Path(out) if out else DROPS / (src.stem[:40] + "-معزول.webm")
    i = 2
    while dst.exists():
        dst = dst.with_name(f"{dst.stem.rstrip('0123456789-')}-{i}.webm")
        i += 1

    if not quiet:
        print(f"{frames} فريم · {W}x{H} · {fps:.0f} ف/ث", flush=True)

    dec = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", str(src),
         "-t", f"{dur:.3f}", "-vf", f"scale={W}:{H}:flags=lanczos",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, bufsize=10 ** 8)

    # WebM بـyuva420p = ألفا حقيقية، وكروم بيعرضها — فالشخص بيبان
    # فوق أي لقطة تحته في المونتاج من غير أي تركيب زيادة.
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
         "-s", f"{W}x{H}", "-r", f"{fps:.5f}", "-i", "-",
         "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p",
         "-b:v", "0", "-crf", "30", "-row-mt", "1",
         "-y", str(dst)],
        stdin=subprocess.PIPE)

    sess = ort.InferenceSession(str(MODEL),
                                providers=["CPUExecutionProvider"])
    rec = [np.zeros((1, 1, 1, 1), np.float32)] * 4
    ratio = np.array([0.5], np.float32)

    nbytes = W * H * 3
    i, t0, cover = 0, time.time(), []
    while True:
        buf = dec.stdout.read(nbytes)
        if len(buf) < nbytes:
            break
        img = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        src_t = (img.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
        fgr, pha, *rec = sess.run(None, {
            "src": src_t, "r1i": rec[0], "r2i": rec[1],
            "r3i": rec[2], "r4i": rec[3], "downsample_ratio": ratio})
        a = harden(np.clip(pha[0, 0], 0, 1))
        rgba = np.dstack([img, (a * 255).astype(np.uint8)])
        enc.stdin.write(rgba.tobytes())
        cover.append(float((a > 0.5).mean()))
        i += 1
        if i % 30 == 0 and not quiet:
            el = time.time() - t0
            print(f"   {i}/{frames} · باقي ~{el / i * (frames - i):.0f}ث",
                  flush=True)

    enc.stdin.close()
    enc.wait()
    dec.wait()

    if not dst.exists() or dst.stat().st_size < 2000:
        dst.unlink(missing_ok=True)
        raise SystemExit("العزل ما طلّعش ملف — جرّب لقطة فيها شخص واضح.")

    try:
        rel = dst.relative_to(HERE).as_posix()
    except ValueError:
        rel = str(dst)
    return {
        "src": rel, "name": dst.name, "kind": "video",
        "srcW": W, "srcH": H, "dur": round(i / fps, 2),
        "mb": round(dst.stat().st_size / 1048576, 2),
        "cover": round(sum(cover) / max(1, len(cover)), 3),
        "seconds": round(time.time() - t0, 1),
    }


def main():
    ap = argparse.ArgumentParser(description="اعزل الشخص ← WebM شفاف")
    ap.add_argument("src")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--dur", type=float, default=None)
    ap.add_argument("--width", type=int, default=720)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", dest="js", default=None)
    a = ap.parse_args()

    r = run(a.src, a.start, a.dur, a.out, a.width)
    print()
    print(f"خلص في {r['seconds']:.0f} ثانية: {r['name']}  ({r['mb']} ميجا)")
    print(f"الشخص بياخد {r['cover'] * 100:.0f}٪ من الكادر في المتوسط")
    if r["cover"] < 0.02:
        print("تحذير: مالقيتش شخص تقريبًا — اتأكد إن اللقطة فيها واحد واضح.")
    if a.js:
        pathlib.Path(a.js).write_text(
            json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
