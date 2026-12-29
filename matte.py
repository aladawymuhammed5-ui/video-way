"""
matte.py — يعزل الشخص عن الخلفية ويطلّع قناع (matte) للفيديو كله.

بيستخدم RobustVideoMatting شغّال بـonnxruntime — محلي، من غير نت.
الموديل بيفتكر الفريم اللي فات، فالقناع بيطلع ثابت مش برجرجة.

بيطلّع حاجتين جنب بعض:
    _matte/matte.mp4   القناع (أبيض = الشخص)
    _matte/plate.mp4   الصورة الأصلية بنفس المقاس

وبعد كده تركّب أي خلفية بينهم بـFFmpeg.

التشغيل:
    python matte.py polish.json
"""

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

import numpy as np

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent
MODEL = HERE / "models" / "rvm_mobilenetv3_fp32.onnx"
OUT = HERE / "_matte"
W = 1080


def main():
    import onnxruntime as ort

    cfg = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    src = pathlib.Path(cfg["in"])
    x, y, cw, ch = cfg["crop"]
    h = int(round(W * ch / cw / 2)) * 2
    fps = eval(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", str(src)],
        capture_output=True, text=True).stdout.strip())
    dur = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout)
    total = int(dur * fps)
    OUT.mkdir(exist_ok=True)

    print(f"{total} فريم · {W}x{h} · {fps} ف/ث", flush=True)

    dec = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", str(src),
         "-vf", f"crop={cw}:{ch}:{x}:{y},scale={W}:{h}:flags=lanczos",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, bufsize=10**8)

    enc_a = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray",
         "-s", f"{W}x{h}", "-r", str(fps), "-i", "-",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "12",
         "-pix_fmt", "yuv420p", "-y", str(OUT / "matte.mp4")],
        stdin=subprocess.PIPE)

    enc_p = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{h}", "-r", str(fps), "-i", "-",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
         "-pix_fmt", "yuv420p", "-y", str(OUT / "plate.mp4")],
        stdin=subprocess.PIPE)

    sess = ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])
    rec = [np.zeros((1, 1, 1, 1), np.float32)] * 4
    ratio = np.array([0.5], np.float32)

    nbytes = W * h * 3
    cover, i, t0 = [], 0, time.time()
    while True:
        buf = dec.stdout.read(nbytes)
        if len(buf) < nbytes:
            break
        img = np.frombuffer(buf, np.uint8).reshape(h, W, 3)
        src_t = (img.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
        fgr, pha, *rec = sess.run(None, {
            "src": src_t, "r1i": rec[0], "r2i": rec[1],
            "r3i": rec[2], "r4i": rec[3], "downsample_ratio": ratio})
        a = (np.clip(pha[0, 0], 0, 1) * 255).astype(np.uint8)
        enc_a.stdin.write(a.tobytes())
        enc_p.stdin.write(buf)
        cover.append(float((a > 128).mean()))
        i += 1
        if i % 60 == 0:
            el = time.time() - t0
            print(f"  {i}/{total} · {el:.0f}s · باقي ~{el/i*(total-i):.0f}s",
                  flush=True)

    for p in (enc_a, enc_p):
        p.stdin.close()
        p.wait()
    dec.wait()

    # فين الشخص بيظهر وفين الشاشة بس
    segs, on, start = [], False, 0.0
    for n, c in enumerate(cover):
        t = n / fps
        if c > 0.05 and not on:
            on, start = True, t
        elif c <= 0.05 and on:
            on = False
            if t - start > 0.4:
                segs.append((round(start, 2), round(t, 2)))
    if on:
        segs.append((round(start, 2), round(len(cover) / fps, 2)))

    (OUT / "segments.json").write_text(
        json.dumps({"fps": fps, "size": [W, h], "speaker": segs},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nخلص في {time.time()-t0:.0f} ثانية")
    print(f"الشخص ظاهر في {len(segs)} مقطع:")
    for a, b in segs:
        print(f"   {a:5.1f}s → {b:5.1f}s")


if __name__ == "__main__":
    main()
