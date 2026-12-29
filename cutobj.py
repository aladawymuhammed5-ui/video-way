"""
cutobj.py — يعزل العنصر البارز في اللقطة (ماكينة · منتج · أي حاجة).

    python -I cutobj.py صورة.jpg
    python -I cutobj.py لقطة.mp4 --start 2 --dur 4
    python -I cutobj.py لقطة.mp4 --feather 4 --json out.json

الفرق عن `cutout.py`: ده مش بيدوّر على بني آدم. بيدوّر على
**العنصر اللي العين بتروح عليه** في الكادر، فينفع للماكينات
والمنتجات والقطع.

u2net بـonnxruntime — محلي بالكامل، مفيش نت.
الصورة بتطلع PNG والفيديو WebM، الاتنين بخلفية شفافة في `_drops/`.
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
MODEL = HERE / "models" / "u2net.onnx"
DROPS = HERE / "_drops"
N = 320                       # الموديل بيشتغل على ٣٢٠×٣٢٠


def session():
    import onnxruntime as ort
    if not MODEL.exists():
        raise SystemExit(f"مفيش موديل العزل: {MODEL}")
    return ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])


def alpha_of(sess, rgb, feather=3, box=None):
    """بيرجّع قناع ألفا بمقاس الصورة الأصلية.
    box = (x, y, w, h) بالكسور: الموديل بيشوف الجزء ده بس، فإنت
    اللي بتحدد العنصر بدل ما هو يختار الأبرز."""
    import numpy as np
    from PIL import Image, ImageFilter

    h, w = rgb.shape[:2]
    if box:
        bx = int(max(0, min(1, box[0])) * w)
        by = int(max(0, min(1, box[1])) * h)
        bw = max(8, int(max(0.02, min(1, box[2])) * w))
        bh = max(8, int(max(0.02, min(1, box[3])) * h))
        bw = min(bw, w - bx)
        bh = min(bh, h - by)
        sub = rgb[by:by + bh, bx:bx + bw]
        a_sub = alpha_of(sess, np.ascontiguousarray(sub), feather)
        full = np.zeros((h, w), dtype="uint8")
        full[by:by + bh, bx:bx + bw] = a_sub
        return full
    small = np.asarray(Image.fromarray(rgb).resize((N, N), Image.BILINEAR),
                       dtype="float32") / 255.0
    # نفس التطبيع اللي الموديل اتدرّب عليه
    mean = np.array([0.485, 0.456, 0.406], dtype="float32")
    std = np.array([0.229, 0.224, 0.225], dtype="float32")
    x = ((small - mean) / std).transpose(2, 0, 1)[None]
    out = sess.run(None, {sess.get_inputs()[0].name: x})[0][0, 0]
    out = (out - out.min()) / max(1e-6, out.max() - out.min())
    # القناع بيطلع واطي وباهت على الحاجات اللي مش بني آدم. بنشدّه
    # بين المئين ٢٠ و٨٠ عشان يبقى قناع حقيقي مش ظل.
    lo, hi = np.percentile(out, 20), np.percentile(out, 80)
    if hi - lo > 0.02:
        out = np.clip((out - lo) / (hi - lo), 0, 1)

    m = Image.fromarray((out * 255).astype("uint8")).resize(
        (w, h), Image.BILINEAR)
    if feather > 0:
        # الحافة الحادة بتبان مقصوصة — التنعيم بيخليها طبيعية
        m = m.filter(ImageFilter.GaussianBlur(float(feather)))
    return np.asarray(m, dtype="uint8")


def still(src, dst, feather, quiet=False, box=None):
    import numpy as np
    from PIL import Image, ImageOps
    sess = session()
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    rgb = np.asarray(im)
    a = alpha_of(sess, rgb, feather, box)
    out = Image.fromarray(np.dstack([rgb, a]), "RGBA")
    out.save(dst)
    return {"srcW": im.width, "srcH": im.height,
            "cover": round(float((a > 128).mean()), 3)}


def moving(src, dst, start, dur, feather, width=720, quiet=False, box=None):
    import numpy as np
    sess = session()
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate",
         "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(src)],
        capture_output=True, text=True)
    v = [x for x in r.stdout.split() if x]
    w0, h0 = int(v[0]), int(v[1])
    num, den = v[2].split("/")
    fps = float(num) / float(den or 1)
    total = float(v[3]) if len(v) > 3 else 0.0
    dur = float(dur or max(0.1, total - start))
    W = min(width, w0) // 2 * 2
    H = int(round(W * h0 / w0 / 2)) * 2
    frames = max(1, int(dur * fps))

    dec = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", str(src),
         "-t", f"{dur:.3f}", "-vf", f"scale={W}:{H}:flags=lanczos",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, bufsize=10 ** 8)
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
         "-s", f"{W}x{H}", "-r", f"{fps:.5f}", "-i", "-",
         "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p",
         "-b:v", "0", "-crf", "30", "-row-mt", "1", "-y", str(dst)],
        stdin=subprocess.PIPE)

    nb = W * H * 3
    i, t0, cover = 0, time.time(), []
    while True:
        buf = dec.stdout.read(nb)
        if len(buf) < nb:
            break
        rgb = np.frombuffer(buf, "uint8").reshape(H, W, 3)
        a = alpha_of(sess, rgb, feather, box)
        enc.stdin.write(np.dstack([rgb, a]).tobytes())
        cover.append(float((a > 128).mean()))
        i += 1
        if i % 15 == 0 and not quiet:
            el = time.time() - t0
            print(f"   {i}/{frames} · باقي ~{el / i * (frames - i):.0f}ث",
                  flush=True)
    enc.stdin.close()
    enc.wait()
    dec.wait()
    return {"srcW": W, "srcH": H, "dur": round(i / fps, 2),
            "cover": round(sum(cover) / max(1, len(cover)), 3)}


def run(src, start=0.0, dur=None, feather=3, out=None, quiet=False, box=None):
    src = pathlib.Path(src)
    if not src.exists():
        raise SystemExit(f"مفيش ملف: {src}")
    DROPS.mkdir(exist_ok=True)
    is_img = src.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp")
    ext = ".png" if is_img else ".webm"
    dst = pathlib.Path(out) if out else DROPS / (src.stem[:40] + "-عنصر" + ext)
    i = 2
    while dst.exists():
        dst = dst.with_name(f"{dst.stem.rstrip('0123456789-')}-{i}{ext}")
        i += 1

    if not quiet:
        print(f"بيعزل العنصر… ({'صورة' if is_img else 'فيديو'})", flush=True)
    t0 = time.time()
    info = (still(src, dst, feather, quiet, box) if is_img
            else moving(src, dst, start, dur, feather, quiet=quiet, box=box))

    if not dst.exists() or dst.stat().st_size < 2000:
        dst.unlink(missing_ok=True)
        raise SystemExit("العزل ما طلّعش ملف.")
    try:
        rel = dst.relative_to(HERE).as_posix()
    except ValueError:
        rel = str(dst)
    info.update({"src": rel, "name": dst.name,
                 "kind": "image" if is_img else "video",
                 "mb": round(dst.stat().st_size / 1048576, 2),
                 "seconds": round(time.time() - t0, 1)})
    if is_img:
        info["dur"] = 4.0
    return info


def main():
    ap = argparse.ArgumentParser(description="اعزل العنصر البارز")
    ap.add_argument("src")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--dur", type=float, default=None)
    ap.add_argument("--feather", type=float, default=3,
                    help="تنعيم الحافة بالبكسل")
    ap.add_argument("--box", default=None,
                    help="x,y,w,h بالكسور — العنصر اللي عايزه إنت")
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", dest="js", default=None)
    a = ap.parse_args()

    box = None
    if a.box:
        try:
            box = [float(x) for x in a.box.split(',')]
            assert len(box) == 4
        except Exception:
            raise SystemExit('--box لازم يبقى x,y,w,h بالكسور')
    r = run(a.src, a.start, a.dur, a.feather, a.out, box=box)
    print()
    print(f"خلص في {r['seconds']:.0f} ثانية: {r['name']} ({r['mb']} ميجا)")
    print(f"العنصر بياخد {r['cover'] * 100:.0f}٪ من الكادر")
    if r["cover"] < 0.02:
        print("تحذير: مالقيتش عنصر واضح — اللقطة يمكن مزدحمة أو مسطّحة.")
    if a.js:
        pathlib.Path(a.js).write_text(
            json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
