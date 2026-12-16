"""لقطة لحالة الرندر وهي شغّالة فعلاً — ريل قصير."""
import pathlib
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

OUT = pathlib.Path(__file__).parent
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    br = p.chromium.launch()
    pg = br.new_page(viewport={"width": 1440, "height": 900})
    pg.goto("http://127.0.0.1:8760/")
    pg.wait_for_timeout(1500)
    # نختار أقصر ريل: question-first
    pg.evaluate("""() => {
        const li = [...document.querySelectorAll('#reelList li')]
            .find(x => x.textContent.includes('question-first'));
        li.click();
    }""")
    pg.wait_for_timeout(600)
    pg.click("#renderOne")
    pg.wait_for_timeout(30000)
    pg.locator(".panel").screenshot(path=str(OUT / "after-5-render.png"))
    print("render:", pg.evaluate("document.querySelector('#jobNow').textContent"))
    br.close()
