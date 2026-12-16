"""فحص الكيبورد والتركيز وحالة الرندر — لقطات في _shots/ على E:."""
import pathlib
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

OUT = pathlib.Path(__file__).parent
URL = "http://127.0.0.1:8760/"

from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    br = p.chromium.launch()
    pg = br.new_page(viewport={"width": 1440, "height": 900})
    pg.goto(URL)
    pg.wait_for_timeout(1500)

    # ١. التنقل بالكيبورد
    seen = []
    for _ in range(14):
        pg.keyboard.press("Tab")
        info = pg.evaluate("""() => {
            const a = document.activeElement;
            if (!a || a === document.body) return null;
            const s = getComputedStyle(a);
            return {tag: a.tagName.toLowerCase(),
                    txt: (a.textContent || a.name || a.id || '').trim().slice(0, 22),
                    outline: s.outlineWidth + ' ' + s.outlineStyle};
        }""")
        if info:
            seen.append(info)
    print("— التنقل بالتاب —")
    for x in seen:
        print(f"  {x['tag']:8} {x['txt']:24} outline={x['outline']}")

    # ٢. حقل في حالة تركيز
    pg.focus("input[name=id]")
    pg.wait_for_timeout(300)
    pg.locator("#form").screenshot(path=str(OUT / "after-4-focus.png"))
    print("after-4-focus.png")

    # ٣. حالة الرندر الحقيقية
    pg.click("#renderOne")
    pg.wait_for_timeout(14000)
    pg.locator(".panel").screenshot(path=str(OUT / "after-5-render.png"))
    print("after-5-render.png",
          pg.evaluate("document.querySelector('#jobNow').textContent"))

    br.close()
