# -*- coding: utf-8 -*-
"""يسجّل استخدام حقيقي للواجهة. بليرايت بيصوّر الصفحة نفسها — مش سطح المكتب."""
import pathlib, shutil, sys, time
from playwright.sync_api import sync_playwright

for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass

HERE = pathlib.Path(__file__).parent
OUT = HERE / "clips"
URL = "http://localhost:8760/"
W, H = 1280, 800


def glide(pg, x, y, steps=22):
    """حركة ماوس ناعمة — القفز المفاجئ بيبان وحش في التوتوريال."""
    pg.mouse.move(x, y, steps=steps)
    pg.wait_for_timeout(260)


def click(pg, sel, pause=900):
    el = pg.query_selector(sel)
    if not el:
        print("مش لاقي:", sel); return False
    # من غير ده الضغطة بتروح لمكان غلط لو الزرار تحت حدود الشاشة
    el.scroll_into_view_if_needed()
    pg.wait_for_timeout(500)
    b = el.bounding_box()
    glide(pg, b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    pg.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    pg.wait_for_timeout(pause)
    return True


def shoot(name, fn):
    d = OUT / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(viewport={"width": W, "height": H},
                            record_video_dir=str(d),
                            record_video_size={"width": W, "height": H})
        pg = ctx.new_page()
        pg.goto(URL)
        pg.wait_for_timeout(1800)
        fn(pg)
        pg.wait_for_timeout(700)
        ctx.close(); b.close()
    v = sorted(d.glob("*.webm"))
    if v:
        final = OUT / f"{name}.webm"
        shutil.move(str(v[0]), final)
        shutil.rmtree(d, ignore_errors=True)
        print(f"  {name}: {final.stat().st_size//1024} ك.ب")
        return final
    print(f"  {name}: ما طلعش فيديو"); return None


# ---------------------------------------------------------------- اللقطات
def s1_pick(pg):
    """يفتح ريل من القايمة ويعدّل الهوك."""
    items = pg.query_selector_all("#reelList li")
    if len(items) > 1:
        b = items[1].bounding_box()
        glide(pg, b["x"] + b["width"]/2, b["y"] + b["height"]/2)
        pg.mouse.click(b["x"] + b["width"]/2, b["y"] + b["height"]/2)
        pg.wait_for_timeout(1100)

    inp = pg.query_selector_all("#hooks input")
    if inp:
        b = inp[0].bounding_box()
        glide(pg, b["x"] + b["width"]/2, b["y"] + b["height"]/2)
        pg.mouse.click(b["x"] + b["width"]/2, b["y"] + b["height"]/2)
        pg.wait_for_timeout(400)
        pg.keyboard.press("Control+A")
        pg.keyboard.press("Delete")
        pg.wait_for_timeout(300)
        for ch in "السياحة مش سوق واحد":
            pg.keyboard.type(ch)
            pg.wait_for_timeout(55)
        pg.wait_for_timeout(1600)      # الحفظ التلقائي بيبان


def s2_render(pg):
    """يدوس رندر ويسيب السجل يجري."""
    items = pg.query_selector_all("#reelList li")
    if len(items) > 4:
        b = items[4].bounding_box()
        pg.mouse.click(b["x"] + b["width"]/2, b["y"] + b["height"]/2)
        pg.wait_for_timeout(900)
    click(pg, "#renderOne", 1200)
    pg.wait_for_timeout(9000)          # السجل بيتحرّك


def s3_results(pg):
    click(pg, '.tab[data-view="out"]', 2600)
    pg.mouse.wheel(0, 240); pg.wait_for_timeout(1400)
    pg.mouse.wheel(0, 240); pg.wait_for_timeout(1600)


def s4_raw(pg):
    click(pg, '.tab[data-view="raw"]', 1800)
    pg.mouse.wheel(0, 200); pg.wait_for_timeout(1500)
    el = pg.query_selector("#rawForm select[name=captions]")
    if el:
        b = el.bounding_box()
        glide(pg, b["x"] + b["width"]/2, b["y"] + b["height"]/2)
        pg.wait_for_timeout(1400)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    print("بسجّل اللقطات:")
    for name, fn in (("01-pick", s1_pick), ("02-render", s2_render),
                     ("03-results", s3_results), ("04-raw", s4_raw)):
        shoot(name, fn)
    print("خلص.")
