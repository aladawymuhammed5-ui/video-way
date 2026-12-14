# -*- coding: utf-8 -*-
"""
بيحوّل البريستس لـCSS واحد، ويطلّع بريفيو لكل واحد، ويبني الكتالوج.

    python -I templates/build.py            # CSS + بريفيوهات + كتالوج
    python -I templates/build.py --css      # الـCSS بس (أسرع، من غير كروم)

النواتج:
    templates/_compiled.css   ← make_reels.py بيحقنه في reel-template.html
    templates/previews/*.jpg
    templates/catalog.html    ← افتحه وتفرّج
"""
import json
import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):      # الكونسول cp1252 بيكسر على العربي
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = Path(__file__).parent
ROOT = HERE.parent
ASSETS = ROOT / "assets"
W, H = 1080, 1920

# المنطقة الآمنة لإنستجرام — مقيسة من دليل Safe Zone
SAFE_TOP, SAFE_BOTTOM, PAD = 220, 420, 72

BRAND = {"ground": "#1F1E1D", "ink": "#FAF7EF", "accent": "#ED6F5C"}

# نص تجريبي للبريفيو بس — مالوش دعوة بأي ريل حقيقي
DEMO = {
    "hook": "تعرف إن ٩٠٪ من الريلز بتفشل في *أول ثانيتين*؟",
    "beat": "السبب مش المونتاج — السبب إن الناس مش فاهمة النص.",
    "cta": "ابعتلي كلمة «ريل»",
    "kicker": "ريلز",
    "ghost": "٠١",
}
DEMO_NUM = {**DEMO, "hook": "١١٠", "beat": "درس مسجّل · شهادة معتمدة"}


def load_presets():
    out = []
    for f in sorted((HERE / "presets").glob("*.json")):
        out.append(json.loads(f.read_text(encoding="utf-8")))
    return out


def part(kind, name):
    f = HERE / "parts" / kind / f"{name}.css"
    if not f.exists():
        raise SystemExit(f"مش لاقي القطعة: {f}")
    return f.read_text(encoding="utf-8")


def compile_css(presets):
    """كل بريست = قطعه ورا بعض، والـ@ بتتبدل بمحدّد الطبقة."""
    out = [f":root{{--safe-t:{SAFE_TOP}px;--safe-b:{SAFE_BOTTOM}px;--pad:{PAD}px}}"]
    for p in presets:
        sel = f".layout-{p['name']}"
        out.append(f"\n/* ===== {p['name']} — {p['title']} ===== */")
        for kind in ("bg", "text", "chip", "deco"):
            css = part(kind, p[kind])
            out.append(css.replace("@ ", sel + " ").replace("@{", sel + "{")
                          .replace("@ {", sel + " {"))
    return "\n".join(out)


MARKUP = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<link href="{fontcss}" rel="stylesheet"><style>
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:{ground};
  font-family:'IBM Plex Sans Arabic',sans-serif}}
:root{{--ground:{ground};--accent:{accent};--ink:{ink};--dim:{ink}B3}}
#stage{{position:absolute;inset:0}}
#bg,#veil{{position:absolute}}
#veil{{display:none}}
#deco{{position:absolute;inset:0;display:none;pointer-events:none}}
#subject{{position:absolute;inset:0;display:none;background-size:cover;
  background-position:center bottom}}
.clip{{position:absolute;color:var(--ink);z-index:3}}
.hook{{font-weight:700}} .beat{{font-weight:400}}
.cta{{right:var(--pad);left:var(--pad);text-align:center;background:var(--accent);
  color:#fff;font-size:52px;font-weight:700;padding:34px 44px;border-radius:999px}}
/* حدود المنطقة الآمنة — بتتشال في الريل الحقيقي */
#safe{{position:absolute;inset:{st}px {pad}px {sb}px {pad}px;
  border:2px dashed #ED6F5C55;display:{safeshow}}}
{compiled}
</style></head><body>
<div id="stage" class="layout-{name}">
  <div id="bg" style="{bgstyle}"></div>
  <div id="veil"></div>
  <div id="subject" style="{substyle}"></div>
  <div id="deco"><i data-kicker="{kicker}" data-ghost="{ghost}" style="{d1}"></i><i style="{d2}"></i></div>
  <h1 class="clip hook">{hook}</h1>
  <div class="clip beat">{beat}</div>
  <div class="clip cta">{cta}</div>
  <div id="safe"></div>
</div></body></html>"""


def emphasise(text):
    """*كلمة* تبقى <em>, وكل سطر يتلف في span عشان الكبسولات."""
    import html as _h
    parts, out, on = text.split("*"), [], False
    for seg in parts:
        seg = _h.escape(seg, quote=False)
        out.append(f"<em>{seg}</em>" if on else seg)
        on = not on
    return f"<span>{''.join(out)}</span>"


def preview_html(p, compiled, demo=None, photo=None, cutout=None,
                 img2=None, safeshow="none"):
    d = demo or (DEMO_NUM if p["text"] == "number" else DEMO)
    bgstyle = f"background-image:url('{photo}')" if photo and p["bg"].startswith(
        ("photo", "split")) else ""
    substyle = f"background-image:url('{cutout}')" if cutout else ""
    d1 = d2 = ""
    if p["deco"] == "two-cards":
        d1 = f"background-image:url('{photo}')" if photo else ""
        d2 = f"background-image:url('{img2 or photo}')" if photo else ""
    return MARKUP.format(
        fontcss=(ASSETS / "fonts.css").resolve().as_uri(), W=W, H=H,
        ground=BRAND["ground"], accent=BRAND["accent"], ink=BRAND["ink"],
        st=SAFE_TOP, sb=SAFE_BOTTOM, pad=PAD, safeshow=safeshow,
        compiled=compiled, name=p["name"], bgstyle=bgstyle, substyle=substyle,
        kicker=d["kicker"], ghost=d["ghost"], d1=d1, d2=d2,
        hook=emphasise(d["hook"]), beat=emphasise(d["beat"]), cta=d["cta"])


def main():
    presets = load_presets()
    compiled = compile_css(presets)
    (HERE / "_compiled.css").write_text(compiled, encoding="utf-8")
    print(f"_compiled.css — {len(presets)} بريست")
    if "--css" in sys.argv:
        return

    photo = cutout = None
    ph = HERE / "sample.jpg"
    cu = HERE / "sample-cutout.png"
    if ph.exists():
        photo = ph.resolve().as_uri()
    if cu.exists():
        cutout = cu.resolve().as_uri()

    from playwright.sync_api import sync_playwright
    (HERE / "previews").mkdir(exist_ok=True)
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        for p in presets:
            f = HERE / f"_prev_{p['name']}.html"
            f.write_text(preview_html(p, compiled, photo=photo, cutout=cutout),
                         encoding="utf-8")
            pg.goto(f.resolve().as_uri())
            pg.wait_for_timeout(260)
            pg.screenshot(path=str(HERE / "previews" / f"{p['name']}.jpg"),
                          type="jpeg", quality=88)
            f.unlink()
            print("  ", p["name"])
        br.close()

    cells = "".join(f"""
<figure>
  <img src="previews/{p['name']}.jpg" loading="lazy">
  <figcaption>
    <b>{p['title']}</b>
    <code>{p['name']}</code>
    <p>{p['note']}</p>
    <small>قطع: {p['bg']} · {p['text']} · {p['chip']} · {p['deco']}
    {'· <u>محتاج ' + p['needs'] + '</u>' if p.get('needs') else ''}</small>
  </figcaption>
</figure>""" for p in presets)

    (HERE / "catalog.html").write_text(f"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>مكتبة تمبلتس الريلز</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{background:#141312;color:#FAF7EF;font-family:'Segoe UI',system-ui,sans-serif;padding:40px}}
h1{{font-size:34px;margin-bottom:6px}}
.sub{{color:#FAF7EF99;margin-bottom:34px;line-height:1.7}}
.sub code{{background:#2A2825;padding:3px 9px;border-radius:6px;color:#ED6F5C}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:30px}}
figure{{background:#1F1E1D;border-radius:14px;overflow:hidden;border:1px solid #333}}
img{{width:100%;display:block}}
figcaption{{padding:16px 18px 20px}}
b{{font-size:21px;display:block;margin-bottom:8px}}
code{{background:#2A2825;color:#ED6F5C;padding:4px 10px;border-radius:6px;font-size:14px}}
p{{color:#FAF7EFB3;font-size:15px;line-height:1.6;margin:12px 0 10px}}
small{{color:#FAF7EF66;font-size:12.5px}} u{{color:#ED6F5C;text-decoration:none}}
</style></head><body>
<h1>مكتبة تمبلتس الريلز</h1>
<div class="sub">اختار شكل، وحط اسمه في <code>reels.json</code> كده:
<code>"template": "sentence-mark"</code><br>
الكلمة اللي بين <code>*نجمتين*</code> في النص بتطلع بلون البراند.<br>
كل التمبلتس مبنية جوه المنطقة الآمنة لإنستجرام (١٠١٠×١٢٨٠ · ٤٢٠px محجوزة تحت).</div>
<div class="g">{cells}</div></body></html>""", encoding="utf-8")
    print("catalog.html جاهز")


if __name__ == "__main__":
    main()
