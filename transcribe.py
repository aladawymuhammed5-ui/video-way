"""
transcribe.py — صوت ← نص. محلي بالكامل، مفيش نت ولا API ولا اشتراك.

    python -I transcribe.py صوت.mp3
    python -I transcribe.py صوت.mp3 --json out.json
    python -I transcribe.py صوت.mp3 --lang ar --max-len 42

بيستعمل whisper.cpp اللي جوه ffmpeg والموديل اللي في models/.
بيطلّع سطور، كل سطر بوقته وطوله — جاهزة تتحط في ريل أو مونتاج.
"""

import argparse
import json
import pathlib
import re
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
import time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent
MODELS = HERE / "models"

# من الأسرع للأدق. أول واحد موجود هو اللي بيتستعمل.
# الترتيب ده كان مقلوب: medium (١.٤ جيجا) كان الأول، فكل تفريغ
# كان بياخد أضعاف وقته من غير سبب. small أسرع ٥-٨ مرات وكفاية
# للعربي الواضح. للصوت الصعب: --model ggml-medium.bin
PREFER = ["ggml-small-q5_1.bin", "ggml-small.bin", "ggml-base.bin",
          "ggml-medium-q5_0.bin", "ggml-medium-q8_0.bin", "ggml-medium.bin"]

# أدق موديل موجود — للي يختار الدقة على السرعة
ACCURATE = ["ggml-medium-q5_0.bin", "ggml-medium-q8_0.bin", "ggml-medium.bin",
            "ggml-small-q5_1.bin", "ggml-small.bin", "ggml-base.bin"]


def pick_model(name=None, best=False):
    if name == "best":
        name = None
        best = True
    if name:
        p = pathlib.Path(name)
        if not p.is_absolute():
            p = MODELS / name
        if not p.exists():
            raise SystemExit(f"مفيش موديل بالاسم ده: {p}")
        return p
    for n in (ACCURATE if best else PREFER):
        p = MODELS / n
        if p.exists():
            return p
    raise SystemExit(
        "مفيش موديل تفريغ في models/.\n"
        "نزّل ggml-small-q5_1.bin (سريع) من whisper.cpp.")


def srt_seconds(t):
    h, m, rest = t.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_srt(text):
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [x for x in block.splitlines() if x.strip()]
        if len(lines) < 2:
            continue
        rng = next((x for x in lines if "-->" in x), None)
        if not rng:
            continue
        a, b = [x.strip() for x in rng.split("-->")]
        body = " ".join(lines[lines.index(rng) + 1:]).strip()
        if not body:
            continue
        t0, t1 = srt_seconds(a), srt_seconds(b)
        out.append({"t": round(t0, 2), "dur": round(max(0.4, t1 - t0), 2),
                    "text": body})
    return out


def run(src, lang="ar", max_len=42, model=None, quiet=False):
    """بيرجّع (سطور، ثواني الشغل). كل سطر: t · dur · text."""
    src = pathlib.Path(src)
    if not src.exists():
        raise SystemExit(f"مفيش ملف: {src}")
    mdl = pick_model(model)

    work = HERE / "_work" / "transcribe"
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)

    # ffmpeg بيتكسر مع مسارات ويندوز جوه الفلتر — بنشتغل جوه الفولدر
    # بأسماء مجرّدة. (مكتوبة في CLAUDE.md)
    shutil.copy(mdl, work / "model.bin")
    wav = work / "in.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src),
                    "-ac", "1", "-ar", "16000", str(wav)], check=True)

    vad = ""
    for n in ("ggml-silero-v5.1.2.bin", "silero-vad.bin"):
        if (MODELS / n).exists():
            shutil.copy(MODELS / n, work / "vad.bin")
            # الـVAD بيشيل السكوت قبل الموديل — بيوفّر وقت على الصوت
            # اللي فيه وقفات، وده حال أي رسالة صوتية.
            vad = ":vad_model=vad.bin"
            break

    if not quiet:
        print(f"الموديل: {mdl.name}{'  + VAD' if vad else ''}")
        print("بيفرّغ… (محلي، مفيش نت)")

    t0 = time.time()
    subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "in.wav",
         "-af", (f"whisper=model=model.bin:language={lang}:format=srt:"
                 f"destination=out.srt:queue=30:use_gpu=0:"
                 f"max_len={max_len}{vad}"),
         "-f", "null", "-"],
        cwd=work, check=True)
    took = time.time() - t0

    f = work / "out.srt"
    if not f.exists() or f.stat().st_size == 0:
        raise SystemExit("التفريغ طلع فاضي — جرّب ملف صوت أوضح.")
    return parse_srt(f.read_text(encoding="utf-8")), took


def main():
    ap = argparse.ArgumentParser(description="صوت ← نص، محلي بالكامل")
    ap.add_argument("src")
    ap.add_argument("--lang", default="ar")
    ap.add_argument("--max-len", type=int, default=42)
    ap.add_argument("--model", default=None)
    ap.add_argument("--json", dest="js", default=None)
    a = ap.parse_args()

    lines, took = run(a.src, a.lang, a.max_len, a.model)
    total = lines[-1]["t"] + lines[-1]["dur"] if lines else 0

    print()
    for l in lines:
        print(f"  {l['t']:>6.2f}  {l['text']}")
    print()
    print(f"{len(lines)} سطر · {total:.1f}ث صوت · التفريغ خد {took:.0f}ث")

    if a.js:
        pathlib.Path(a.js).write_text(
            json.dumps({"lines": lines, "seconds": round(total, 2)},
                       ensure_ascii=False, indent=2), encoding="utf-8")
        print("اتحفظ:", a.js)


if __name__ == "__main__":
    main()
