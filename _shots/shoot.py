"""لقطات للواجهة — قبل وبعد. بتتحفظ في _shots/ على E:.

    python -I -X utf8 _shots/shoot.py before
"""
import pathlib
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TAG = (sys.argv[1] if len(sys.argv) > 1 else "shot")
OUT = pathlib.Path(__file__).parent
URL = "http://127.0.0.1:8760/"

from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    br = p.chromium.launch()
    pg = br.new_page(viewport={"width": 1440, "height": 900})
    pg.goto(URL)
    pg.wait_for_timeout(1500)

    pg.screenshot(path=str(OUT / f"{TAG}-1-home.png"))
    print(f"{TAG}-1-home.png")

    pg.evaluate("""() => {
        localStorage.setItem('vw.edit', 'ديمو-ماكينة');
        localStorage.setItem('vw.who', 'محمد');
    }""")
    pg.reload()
    pg.wait_for_timeout(1200)
    pg.click("button[data-view='edit']")
    pg.wait_for_timeout(6000)
    pg.screenshot(path=str(OUT / f"{TAG}-2-editor.png"))
    print(f"{TAG}-2-editor.png")

    # نافذة أصغر — عشان نتأكد إن الواجهة ما بتتكسرش
    pg.set_viewport_size({"width": 900, "height": 760})
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(OUT / f"{TAG}-3-narrow.png"))
    print(f"{TAG}-3-narrow.png")

    br.close()
print("تمام:", OUT)
