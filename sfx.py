"""
sfx.py — يولّد مؤثرات صوتية بالكود. مفيش تنزيل ولا رخصة ولا نت.

    python -I sfx.py                 # يطلّع الكل في assets/sfx/
    python -I sfx.py --list

كلها ضوضاء وإيقاع — مفيش أي نغمة موسيقية.
"""

import argparse
import math
import pathlib
import struct
import sys
import wave

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent
OUT = HERE / "assets" / "sfx"
SR = 48000


def write(name, samples, peak=0.7):
    """بيكتب wav مونو ١٦ بت، بمستوى ذروة ثابت عشان مفيش clipping."""
    OUT.mkdir(parents=True, exist_ok=True)
    top = max(1e-9, max(abs(x) for x in samples))
    g = peak / top
    data = b"".join(struct.pack("<h", int(max(-1, min(1, x * g)) * 32767))
                    for x in samples)
    f = OUT / name
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data)
    return f


def noise(n, seed=1):
    """ضوضاء بيضا بمولّد بسيط — نفس النتيجة في كل مرة."""
    x = seed * 2654435761 % 4294967296
    for _ in range(n):
        x = (1103515245 * x + 12345) % 4294967296
        yield x / 2147483648.0 - 1.0


def lowpass(src, cut):
    """مرشّح بسيط — بيقطع الحدة ويخلي الصوت ناعم."""
    a = math.exp(-2 * math.pi * cut / SR)
    y = 0.0
    for x in src:
        y = (1 - a) * x + a * y
        yield y


def highpass(src, cut):
    a = math.exp(-2 * math.pi * cut / SR)
    yp = 0.0
    xp = 0.0
    for x in src:
        yp = a * (yp + x - xp)
        xp = x
        yield yp


def whoosh(dur=0.26, seed=7):
    """هواء بيعدّي: ضوضاء بمرشّح بيفتح وبيقفل. للنص وهو داخل."""
    n = int(SR * dur)
    raw = list(noise(n, seed))
    out = []
    y = 0.0
    for i, x in enumerate(raw):
        u = i / n
        cut = 350 + 5200 * math.sin(math.pi * u) ** 1.6   # بيفتح وبيرجع
        a = math.exp(-2 * math.pi * cut / SR)
        y = (1 - a) * x + a * y
        env = math.sin(math.pi * u) ** 1.4                 # دخول وخروج ناعم
        out.append(y * env)
    return out


def click(dur=0.05, seed=3):
    """طقّة قصيرة حادة — للكلمة المهمة."""
    n = int(SR * dur)
    raw = highpass(noise(n, seed), 2200)
    out = []
    for i, x in enumerate(raw):
        env = math.exp(-26 * i / n)
        out.append(x * env)
    return out


def impact(dur=0.7, seed=11):
    """ضربة: نبضة واطية + ضوضاء مكتومة. للسعر."""
    n = int(SR * dur)
    body = []
    for i in range(n):
        t = i / SR
        u = i / n
        f = 150 * math.exp(-7 * u) + 42          # هبوط سريع، مش نغمة
        body.append(math.sin(2 * math.pi * f * t) * math.exp(-5.5 * u))
    tail = list(lowpass(noise(n, seed), 900))
    return [b * 0.85 + tl * math.exp(-12 * i / n) * 0.5
            for i, (b, tl) in enumerate(zip(body, tail))]


MAKE = {
    "whoosh.wav": (whoosh, 0.62),
    "click.wav": (click, 0.55),
    "impact.wav": (impact, 0.9),
}


def main():
    ap = argparse.ArgumentParser(description="مؤثرات صوتية بالكود")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        for k in MAKE:
            print(" ", k)
        return
    for name, (fn, peak) in MAKE.items():
        f = write(name, fn(), peak)
        kb = f.stat().st_size // 1024
        print(f"  {name:12} {kb:>4}ك")
    print("خلص:", OUT)


if __name__ == "__main__":
    main()
