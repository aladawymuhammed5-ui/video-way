# -*- coding: utf-8 -*-
"""يركّب التوتوريال: خلفيات بتترسم في كروم + اللقطات جوه كارت بحواف مدوّرة."""
import json, pathlib, subprocess, sys
from playwright.sync_api import sync_playwright

for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent
BG   = HERE / "bg";  BG.mkdir(exist_ok=True)
SEG  = HERE / "seg"; SEG.mkdir(exist_ok=True)

W, H = 1080, 1920
CARD_X, CARD_Y, CARD_W = 70, 742, 940
CARD_H = round(CARD_W * 800 / 1280)          # 587

FONT = (ROOT / "assets" / "fonts").as_uri()
LOGO = (ROOT / "assets" / "brand" / "videoway.png").as_uri()

TPL = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<link rel="stylesheet" href="{fontcss}">
<style>
*{{box-sizing:border-box;margin:0}}
html,body{{width:1080px;height:1920px;overflow:hidden}}
body{{background:#1F1E1D;color:#FAF7EF;
 font-family:'IBM Plex Sans Arabic',sans-serif;position:relative}}
.top{{position:absolute;top:250px;right:70px;left:70px;
 display:flex;align-items:center;gap:18px}}
.top img{{width:52px;height:52px}}
.top b{{font-size:30px;font-weight:700;letter-spacing:.5px}}
.step{{margin-right:auto;font-size:26px;color:#ED6F5C;font-weight:700;
 font-variant-numeric:tabular-nums}}
h1{{position:absolute;top:360px;right:70px;left:70px;
 font-size:{hs}px;line-height:1.14;font-weight:800;letter-spacing:-1px}}
h1 em{{color:#ED6F5C;font-style:normal}}
.card{{position:absolute;left:{cx}px;top:{cy}px;width:{cw}px;height:{ch}px;
 border-radius:26px;background:#0f0e0e;box-shadow:0 30px 80px #0008}}
.note{{position:absolute;top:{ny}px;right:70px;left:70px;
 font-size:34px;line-height:1.6;color:#b9b2a9}}
.bar{{position:absolute;top:{by}px;right:70px;width:110px;height:7px;
 background:#ED6F5C;border-radius:4px}}
.big{{position:absolute;inset:0;display:flex;flex-direction:column;
 align-items:center;justify-content:center;gap:40px;text-align:center}}
.big img{{width:260px;height:260px}}
.big h2{{font-size:96px;font-weight:800;letter-spacing:-2px}}
.big p{{font-size:40px;color:#b9b2a9;line-height:1.5}}
.big .cta{{margin-top:20px;background:#ED6F5C;color:#fff;font-size:38px;
 font-weight:700;padding:24px 46px;border-radius:999px}}
</style></head><body>{body}</body></html>"""


def page(body, hs=78, ny=1400, by=1340):
    return TPL.format(fontcss=(ROOT / "assets" / "fonts.css").as_uri(),
                      cx=CARD_X, cy=CARD_Y, cw=CARD_W, ch=CARD_H,
                      hs=hs, ny=ny, by=by, body=body)


def step_page(step, title, note, hs=78):
    return page(f"""
<div class="top"><img src="{LOGO}"><b>فيديو واي</b>
 <span class="step">{step} / 4</span></div>
<h1>{title}</h1>
<div class="bar"></div>
<div class="note">{note}</div>
<div class="card"></div>""", hs=hs)


SECTIONS = [
    {"name": "00-intro", "dur": 3.4, "clip": None, "html": page(f"""
<div class="big"><img src="{LOGO}">
 <h2>فيديو واي</h2>
 <p>ريل عربي جاهز للنشر<br>من غير ما تفتح برنامج مونتاج</p></div>""")},

    {"name": "01-pick", "dur": None, "clip": "01-pick", "start": 1.8,
     "html": step_page(1, "اكتب الكلام.<br><em>الأداة بتعمل الباقي.</em>",
                       "اختار ريل من القايمة، وغيّر الهوك. الحفظ تلقائي — مفيش زرار حفظ.")},

    {"name": "02-render", "dur": None, "clip": "02-render", "start": 1.8, "max": 11,
     "html": step_page(2, "دوس <em>رندر</em>.",
                       "السجل بيتحرّك قدامك. ريل ٣٠ ثانية بياخد دقيقة ونص.")},

    {"name": "03-results", "dur": None, "clip": "03-results", "start": 3.6,
     "html": step_page(3, "الملف <em>جاهز للنشر</em>.",
                       "تبويب «الناتج» فيه كل اللي اتصدّر، بصورة ومقاس وتاريخ.")},

    {"name": "04-raw", "dur": None, "clip": "04-raw", "start": 2.8,
     "html": step_page(4, "عندك <em>فيديو خام</em>؟",
                       "قص وتدريج وظبط صوت وكابشنز عربية تلقائية — من نفس الواجهة.")},

    {"name": "05-outro", "dur": 3.6, "clip": None, "html": page(f"""
<div class="big"><img src="{LOGO}">
 <h2>ابدأ دلوقتي</h2>
 <p>الأيقونة على سطح المكتب</p>
 <div class="cta">فيديو واي</div></div>""")},
]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError((r.stderr or "")[-600:])
    return r


def make_mask():
    """قناع حواف مدوّرة للكارت."""
    m = HERE / "mask.png"
    html = f"""<!doctype html><html><body style="margin:0;background:#000">
    <div style="width:{CARD_W}px;height:{CARD_H}px;background:#fff;
    border-radius:26px"></div></body></html>"""
    f = HERE / "_mask.html"; f.write_text(html, encoding="utf-8")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page(viewport={"width": CARD_W, "height": CARD_H})
        pg.goto(f.as_uri()); pg.screenshot(path=str(m)); b.close()
    f.unlink()
    return m


def main():
    print("برسم الخلفيات...")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for s in SECTIONS:
            f = BG / f"{s['name']}.html"
            f.write_text(s["html"], encoding="utf-8")
            pg = b.new_page(viewport={"width": W, "height": H})
            pg.goto(f.as_uri())
            pg.wait_for_load_state("load")
            pg.evaluate("document.fonts.ready")
            pg.wait_for_timeout(250)
            pg.screenshot(path=str(BG / f"{s['name']}.png"))
            pg.close()
        b.close()

    mask = make_mask()
    parts = []
    for s in SECTIONS:
        out = SEG / f"{s['name']}.mp4"
        bg = BG / f"{s['name']}.png"
        if s["clip"]:
            clip = HERE / "clips" / f"{s['clip']}.webm"
            fc = (f"[1:v]scale={CARD_W}:{CARD_H}:flags=lanczos,format=rgba[v];"
                  # القناع أبيض على أسود، فالإضاءة نفسها هي قناة الشفافية
                  f"[2:v]format=gray[m];"
                  f"[v][m]alphamerge[vo];"
                  f"[0:v][vo]overlay={CARD_X}:{CARD_Y}:shortest=1,format=yuv420p[o]")
            cut = []
            if s.get("start"):
                cut = ["-ss", str(s["start"])]
            cap = ["-t", str(s["max"])] if s.get("max") else []
            run(["ffmpeg", "-v", "error", "-loop", "1", "-i", str(bg),
                 *cut, *cap, "-i", str(clip), "-i", str(mask),
                 "-filter_complex", fc, "-map", "[o]",
                 "-r", "30", "-c:v", "libx264", "-crf", "19",
                 "-preset", "medium", "-pix_fmt", "yuv420p", "-y", str(out)])
        else:
            run(["ffmpeg", "-v", "error", "-loop", "1", "-i", str(bg),
                 "-t", str(s["dur"]), "-r", "30", "-vf", "format=yuv420p",
                 "-c:v", "libx264", "-crf", "19", "-preset", "medium",
                 "-y", str(out)])
        d = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                            "format=duration", "-of", "csv=p=0", str(out)],
                           capture_output=True, text=True).stdout.strip()
        print(f"  {s['name']}: {float(d):.1f} ثانية")
        parts.append(out)

    lst = HERE / "parts.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts),
                   encoding="utf-8")
    final = ROOT.parent.parent / "02_Media_Assets" / "reels" / "videoway-tutorial.mp4"
    final.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c", "copy", "-y", str(final)])
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration", "-of", "csv=p=0", str(final)],
                       capture_output=True, text=True).stdout.strip()
    mb = final.stat().st_size / 1048576
    print(f"\nخلص: {final}")
    print(f"{float(d):.1f} ثانية · {mb:.1f} ميجا")


if __name__ == "__main__":
    main()
