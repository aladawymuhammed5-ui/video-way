"""
analyze.py — فكّك ريل: الكاتس فين، وكل لقطة قد إيه.

    python -I analyze.py ريل.mp4
    python -I analyze.py ريل.mp4 --sens 0.25      # أحسس (كاتس أكتر)
    python -I analyze.py ريل.mp4 --json out.json

بيطلّع:
  • أرقام الإيقاع: عدد الكاتس، متوسط اللقطة، أقصر وأطول
  • **الحركة**: متوسطها ومنحناها بالثانية وكام ثانية ساكنة
  • صورة واحدة فيها كل لقطة بفريم وطولها مكتوب تحتها
  • فريم لكل لقطة لوحده في `_shots/<اسم>/`

عدّ الكاتس لوحده بيكدب على الإيقاع: ريل اتقرى «٣ كاتس ومتوسط
لقطة ١٢.٥ث» فبان بطيء، ومتوسط حركته طلع ١٣.٨٩ — الحركة كانت
**جوه اللقطة** مش في القطع. وريفرنس بنفسجي غامق طلع «٠ كات»
وهو فيه تلات تغييرات حادة. علشان كده الحركة بتتقاس دايمًا.

ملحوظة: الطريقة دي بتمسك **القطع الحاد** كويس. الترانزيشن الناعم
(تلاشي · سحب · زووم) ممكن يتعدّى أو يتعدّ كاتين — فالنتيجة بتفرّق
بين «قطع مؤكد» و«يمكن ترانزيشن» حسب قوة التغيّر.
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
OUT = HERE / "_shots"

# خط للأرقام اللي بتتكتب تحت كل لقطة. ffmpeg's drawtext من غير fontfile
# بيعمل segfault، فالرسم كله بـPIL. (مكتوبة في CLAUDE.md)
FONTS = ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
         "C:/Windows/Fonts/tahoma.ttf"]


def duration(src):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration", "-of", "default=nw=1:nk=1", str(src)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def find_cuts(src, sens=0.3):
    """بيرجّع [(زمن، قوة التغيّر)] لكل قطع."""
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(src),
         "-vf", f"select='gt(scene,{sens})',metadata=print:file=-",
         "-an", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    cuts, t = [], None
    for line in (r.stdout or "").splitlines():
        m = re.search(r"pts_time:([\d.]+)", line)
        if m:
            t = float(m.group(1))
            continue
        m = re.search(r"scene_score=([\d.]+)", line)
        if m and t is not None:
            cuts.append((round(t, 3), round(float(m.group(1)), 3)))
            t = None
    return cuts


def shots_from(cuts, total):
    """الكاتس ← لقطات. اللقطة = من كات للّي بعده."""
    marks = [0.0] + [c[0] for c in cuts]
    score = {c[0]: c[1] for c in cuts}
    out = []
    for i, start in enumerate(marks):
        end = marks[i + 1] if i + 1 < len(marks) else total
        if end - start < 0.08:            # أقل من ده مش لقطة، ده وميض
            continue
        out.append({
            "n": len(out) + 1,
            "t": round(start, 2),
            "dur": round(end - start, 2),
            "score": score.get(start, 0.0),
            # تغيّر قوي = قطع. تغيّر متوسط = غالبًا ترانزيشن
            "kind": "قطع" if score.get(start, 1) >= 0.45 or start == 0
                    else "يمكن ترانزيشن",
        })
    return out


def grab(src, shots, folder):
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for sh in shots:
        at = sh["t"] + min(0.25, sh["dur"] / 2)      # جوه اللقطة مش على حدها
        f = folder / f"shot{sh['n']:03d}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{at:.3f}",
                        "-i", str(src), "-map", "0:v:0", "-frames:v", "1",
                        "-vf", "scale=240:-1", "-y", str(f)],
                       capture_output=True)
        if f.exists() and f.stat().st_size > 500:
            files.append((sh, f))
    return files


def sheet(files, dst, cols=6):
    """صورة واحدة: كل لقطة بفريم، وتحتها رقمها وطولها."""
    from PIL import Image, ImageDraw, ImageFont
    if not files:
        return None
    font = None
    for f in FONTS:
        if pathlib.Path(f).exists():
            try:
                font = ImageFont.truetype(f, 15)
                break
            except Exception:
                pass
    font = font or ImageFont.load_default()

    thumbs = [(sh, Image.open(p).convert("RGB")) for sh, p in files]
    w, h = thumbs[0][1].size
    bar, pad = 26, 6
    cols = min(cols, len(thumbs))
    rows = (len(thumbs) + cols - 1) // cols
    W = cols * (w + pad) + pad
    H = rows * (h + bar + pad) + pad
    sheet_img = Image.new("RGB", (W, H), "#1F1E1D")
    d = ImageDraw.Draw(sheet_img)

    for i, (sh, im) in enumerate(thumbs):
        x = pad + (i % cols) * (w + pad)
        y = pad + (i // cols) * (h + bar + pad)
        sheet_img.paste(im, (x, y))
        soft = sh["kind"] != "قطع"
        d.rectangle([x, y + h, x + w, y + h + bar],
                    fill="#3a2f2b" if soft else "#2a2826")
        label = f"{sh['n']}   {sh['dur']:.1f}s   @{sh['t']:.1f}"
        if soft:
            label += "  ~"
        d.text((x + 6, y + h + 5), label,
               fill="#ED6F5C" if soft else "#FAF7EF", font=font)
    sheet_img.save(dst, quality=88)
    return dst


def analyze(src, sens=0.3, quiet=False):
    src = pathlib.Path(src)
    if not src.exists():
        raise SystemExit(f"مفيش ملف: {src}")
    total = duration(src)
    if total <= 0:
        raise SystemExit("مش قادر أقرا طول الفيديو.")

    if not quiet:
        print(f"بيدوّر على الكاتس… ({total:.1f}ث)", flush=True)
    cuts = find_cuts(src, sens)
    shots = shots_from(cuts, total)

    folder = OUT / re.sub(r'[\\/:*?"<>|]', "_", src.stem)[:50]
    if not quiet:
        print(f"{len(shots)} لقطة — بيطلّع الفريمات…", flush=True)
    files = grab(src, shots, folder)
    sh_path = sheet(files, folder / "_كل-اللقطات.jpg")

    durs = [s["dur"] for s in shots] or [0]
    hard = [s for s in shots if s["kind"] == "قطع"]
    res = {
        "src": str(src),
        "seconds": round(total, 2),
        "shots": shots,
        "cuts": max(0, len(shots) - 1),
        "hard_cuts": max(0, len(hard) - 1),
        "avg": round(sum(durs) / len(durs), 2),
        "min": min(durs),
        "max": max(durs),
        "min_at": shots[durs.index(min(durs))]["t"] if shots else 0,
        "max_at": shots[durs.index(max(durs))]["t"] if shots else 0,
        "sheet": sh_path.as_posix() if sh_path else None,
        "folder": folder.as_posix(),
        "sens": sens,
    }
    return res


def motion_profile(src, fps=10):
    """متوسط الحركة ومنحناها بالثانية.

    نفس حساب `look.motion` — لو اتغيّر هناك يتغيّر هنا.
    """
    import importlib.util as iu
    sp = iu.spec_from_file_location(
        "look", pathlib.Path(__file__).parent / "look.py")
    lk = iu.module_from_spec(sp)
    sp.loader.exec_module(lk)
    avg, d = lk.motion(src, fps=fps)
    if len(d) < 2:
        return {"avg": 0.0, "per_sec": [], "dead": 0}
    n = len(d) // fps
    per = [round(float(d[i * fps:(i + 1) * fps].mean()), 1)
           for i in range(max(1, n))]
    return {"avg": round(float(avg), 2), "per_sec": per,
            "dead": int((d < 0.4).sum()), "frames": int(len(d))}


def main():
    ap = argparse.ArgumentParser(description="فكّك ريل: الكاتس والإيقاع")
    ap.add_argument("src")
    ap.add_argument("--sens", type=float, default=0.3,
                    help="حساسية كشف القطع (أقل = كاتس أكتر)")
    ap.add_argument("--json", dest="js", default=None)
    a = ap.parse_args()

    r = analyze(a.src, a.sens)
    try:
        r["motion"] = motion_profile(a.src)
    except Exception as e:
        r["motion"] = {"avg": 0.0, "per_sec": [], "dead": 0,
                       "error": str(e)}
    print()
    print(f"  {r['cuts']} كات في {r['seconds']:.0f} ثانية "
          f"({r['hard_cuts']} منهم قطع حاد)")
    print(f"  متوسط اللقطة: {r['avg']:.2f}ث")
    print(f"  أقصر لقطة: {r['min']:.2f}ث عند {r['min_at']:.1f}")
    print(f"  أطول لقطة: {r['max']:.2f}ث عند {r['max_at']:.1f}")
    m = r.get("motion") or {}
    if m.get("per_sec"):
        fr = max(1, m.get("frames", 1))
        print()
        print(f"  الحركة: متوسط {m['avg']:.2f} · "
              f"ساكن {m['dead']*100//fr}% من الوقت")
        print("  كل ثانية: " + " ".join(f"{v:.0f}" for v in m["per_sec"]))
        # الأرقام دي كلها مقيسة بنفس إعداد `look.motion`
        # (١٠ فريم/ث على ٩٦×١٧٠). الرقم بيتغيّر مع الإعداد، فما
        # ينفعش تقارن رقم من هنا برقم اتحسب بإعداد تاني.
        print("  (بنفس الإعداد: ريل ماشي ٦–٩ · تحت ٢ ميت)")
    print()
    for s in r["shots"]:
        mark = "" if s["kind"] == "قطع" else "  ~ يمكن ترانزيشن"
        print(f"  {s['n']:>3}  {s['t']:>6.2f}  طولها {s['dur']:>5.2f}ث{mark}")
    print()
    if r["sheet"]:
        print("الصورة:", r["sheet"])
    if a.js:
        pathlib.Path(a.js).write_text(
            json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
