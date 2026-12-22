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


def means(path, start, dur):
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
             "-vf", f"scale={SIZE}:{SIZE}",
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
            rgb = means(m, float(c.get("in", 0) or 0), float(c["dur"]))
            if not rgb:
                continue
            shots.append((c, rgb))
            if not quiet:
                print(f"   {c['id']:10} سطوع {luma(rgb):.3f} "
                      f"أحمر/أزرق {rgb[0] / max(1e-6, rgb[2]):.3f}", flush=True)
    if not shots:
        raise SystemExit("مفيش لقطات أقدر أقيسها.")

    L = [luma(r) for _, r in shots]
    RB = [r[0] / max(1e-6, r[2]) for _, r in shots]
    GL = [r[1] / max(1e-6, luma(r)) for _, r in shots]
    tL = float(target) if target else statistics.median(L)
    tRB = statistics.median(RB)
    tGL = statistics.median(GL)

    out = []
    for c, rgb in shots:
        # تعريض: نقرّب السطوع من الهدف، بحدود عشان مفيش لقطة تتحرق
        ex = max(0.80, min(1.25, tL / max(1e-6, luma(rgb))))
        # حرارة: نسبة الأحمر للأزرق. سالب = نبرّدها
        rb = rgb[0] / max(1e-6, rgb[2])
        temp = max(-0.6, min(0.6, (tRB / rb - 1) / 0.6))
        gl = rgb[1] / max(1e-6, luma(rgb))
        tint = max(-0.4, min(0.4, (tGL / max(1e-6, gl) - 1) / 0.6))
        g = {"exposure": round(ex, 3), "temp": round(temp, 3),
             "tint": round(tint, 3), "lift": 0, "gamma": 1}
        out.append((c, g))
    return out, {"luma": round(tL, 3), "rb": round(tRB, 3)}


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
              f"حرارة {g['temp']:+.3f} · صبغة {g['tint']:+.3f}")
    if a.apply:
        for c, g in res:
            c["grade"] = g
        E.save(doc)
        print()
        print(f"اتكتبت على {len(res)} لقطة في {a.name}")
    if a.js:
        pathlib.Path(a.js).write_text(json.dumps(
            {"target": tgt, "grades": {c["id"]: g for c, g in res}},
            ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
