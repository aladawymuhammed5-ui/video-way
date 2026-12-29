# -*- coding: utf-8 -*-
"""
rec.py — يسجّل رحلة على موقع مقاطع قصيرة جاهزة للمونتاج.

    python -I rec.py رحلة.json
    python -I rec.py رحلة.json --only 03        # لقطة واحدة
    python -I rec.py رحلة.json --list           # اللقطات بس

**ده والـ`fetch.py` بس اللي بيحتاجوا نت.**

المشكلة اللي الأداة دي بتحلّها
------------------------------
تسجيل الشاشة بيطلع فيه تحميل وانتظار واستقرار، والجزء المفيد
جواه ثانية أو اتنين. تحديده بفرق الفريمات **فشل مرتين**: مرة
الذروة وقعت على تحميل الصفحة (الأبيض بيبقى محتوى = أكبر فرق في
المقطع كله)، ومرة آخر ١.٧٥ث طلعت استقرار بعد الحركة فسبع لقطات
من اتناشر اترندروا ثابتين.

الحل: **حجاب بلون البراند** بيغطّي الصفحة من أول فريم وبيتشال
لحظة ما الحركة تبدأ وبيرجع لما تخلص. فالجزء المفيد هو الفريمات
اللي مش لونها الحجاب — بتتحدد بالظبط من غير أي تخمين، ولونه نفس
خلفية الريل فالقص بيطلع نضيف.

وكمان: المتصفح **مابيصوّرش مؤشر الماوس**، فالمتفرّج بيشوف الصفحة
بتتغيّر من غير ما يعرف اتضغط فين. المؤشر هنا نقطة مرسومة بتتحرّك
مع الماوس وبتصغّر وقت الضغط.

شكل ملف الرحلة
--------------
```json
{
  "site": "https://example.com/",
  "out": "_room/اسم/footage/مقاطع",
  "veil": "#E13627",
  "w": 540, "h": 960,
  "wait": 4200,
  "pre": "try{localStorage.setItem('tour','off')}catch(e){}",
  "shots": [
    {"name": "01-الرئيسية", "do": [["roll", 1700]]},
    {"name": "02-المنتج", "url": "productDetails/13652",
     "before": [["roll", 400]],
     "do": [["tap", "a:has-text('اضف')"], ["roll", 260]]}
  ]
}
```

`before` بيتعمل **ورا الحجاب** (تجهيز مش بيتصوّر)، و`do`
بيتعمل والحجاب مرفوع. الأفعال:

| | |
|---|---|
| `["roll", dy]` | سكرول مستمر لمسافة dy |
| `["tap", "محدّد"]` | المؤشر بيروح للعنصر وبيضغط |
| `["type", "كلام"]` | كتابة |
| `["glide", x, y]` | تحريك المؤشر بس |
| `["wait", ms]` | انتظار |

٥٤٠×٩٦٠ مقيس: صفّين منتجات (تخطيط موبايل حقيقي)، وحدّة التسجيل
مرفوعًا لـ٧٦٠ **٢.٧٢** مقابل ٢.٠ للسكرين شوت.
"""
import argparse
import json
import pathlib
import shutil
import sys
import time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent

# `%` جوه الـCSS بيكسر أي تنسيق بـ`%s`، علشان كده `__X__`
INIT = """
__PRE__
(function(){
 function add(){
  if(document.getElementById('vwveil'))return;
  const v=document.createElement('div'); v.id='vwveil';
  v.style.cssText='position:fixed;inset:0;background:__VEIL__;'+
   'z-index:2147483646;pointer-events:none';
  (document.body||document.documentElement).appendChild(v);
  const d=document.createElement('div'); d.id='vwcur';
  d.style.cssText='position:fixed;width:30px;height:30px;'+
   'border-radius:50%;background:__VEIL__44;'+
   'border:3px solid __VEIL__;pointer-events:none;'+
   'z-index:2147483647;transform:translate(-50%,-50%);'+
   'transition:transform .09s;left:-99px;top:-99px';
  (document.body||document.documentElement).appendChild(d);
  addEventListener('mousemove',e=>{
    d.style.left=e.clientX+'px'; d.style.top=e.clientY+'px';},true);
  addEventListener('mousedown',()=>{
    d.style.transform='translate(-50%,-50%) scale(.5)';},true);
  addEventListener('mouseup',()=>{
    d.style.transform='translate(-50%,-50%) scale(1)';},true);
 }
 if(document.body) add(); else addEventListener('DOMContentLoaded',add);
})();"""

VEIL_OFF = "var e=document.getElementById('vwveil');if(e)e.style.display='none'"
VEIL_ON = "var e=document.getElementById('vwveil');if(e)e.style.display='block'"


# ------------------------------------------------------------ الأفعال
def glide(p, x, y, w, h, n=13):
    """المؤشر بيتحرّك بالراحة — النطّة بتبان آلية."""
    for i in range(1, n + 1):
        u = 1 - (1 - i / n) ** 3
        p.mouse.move(x * u + (w / 2) * (1 - u), y * u + (h / 2) * (1 - u))
        p.wait_for_timeout(14)


def roll(p, dy, n=40, step=55):
    """سكرول مستمر بسرعة صاعدة ونازلة.

    ١١ خطوة × ٣٦ ملي كانت ٠.٤ث حركة في مقطع ١.٢ث — الباقي سكون،
    فمتوسط الحركة طلع نص اللي المفروض. والسرعة الثابتة بتتقري
    آلية، علشان كده السرعة بتزيد وتقل.
    """
    for i in range(n):
        u = i / max(1, n - 1)
        wgt = 0.55 + 0.9 * (1 - abs(2 * u - 1)) ** 0.7
        p.mouse.wheel(0, dy / n * wgt)
        p.wait_for_timeout(step)


def tap(p, sel, w, h, settle=700):
    el = p.locator(sel).first
    el.scroll_into_view_if_needed(timeout=8000)
    p.wait_for_timeout(200)
    b = el.bounding_box()
    if b:
        glide(p, b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, w, h)
    el.click(timeout=8000, force=True)
    p.wait_for_timeout(settle)


def run(p, acts, w, h):
    for a in acts or []:
        k = a[0]
        if k == "roll":
            roll(p, float(a[1]), *(int(x) for x in a[2:4]))
        elif k == "tap":
            tap(p, a[1], w, h, *(int(x) for x in a[2:3]))
        elif k == "type":
            p.keyboard.type(str(a[1]), delay=int(a[2]) if len(a) > 2 else 110)
        elif k == "glide":
            glide(p, float(a[1]), float(a[2]), w, h)
        elif k == "wait":
            p.wait_for_timeout(int(a[1]))
        else:
            raise SystemExit(f"فعل مش معروف: {k}")


# ------------------------------------------------------------ التسجيل
def shoot(cfg, s, out):
    """لقطة واحدة في جلسة متصفح لوحدها — عشان تطلع ملف مستقل."""
    from playwright.sync_api import sync_playwright
    w, h = int(cfg.get("w", 540)), int(cfg.get("h", 960))
    veil = cfg.get("veil", "#E13627")
    init = (INIT.replace("__PRE__", s.get("pre", cfg.get("pre", "")))
                .replace("__VEIL__", veil))
    url = s.get("url") or ""
    if url and not url.startswith("http"):
        url = cfg["site"].rstrip("/") + "/" + url.lstrip("/")
    tmp = out / "_t"
    shutil.rmtree(tmp, ignore_errors=True)
    ok = True
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=["--hide-scrollbars"])
        ctx = br.new_context(
            viewport={"width": w, "height": h},
            locale=cfg.get("locale", "ar-EG"),
            is_mobile=True, has_touch=True,
            record_video_dir=str(tmp),
            # لازم يساوي الـviewport — الأكبر بيحط شرايط رمادي
            # وما بيكبّرش الصورة
            record_video_size={"width": w, "height": h})
        ctx.add_init_script(init)
        p = ctx.new_page()
        try:
            p.goto(url or cfg["site"], wait_until="domcontentloaded",
                   timeout=60000)
            p.wait_for_timeout(int(s.get("wait", cfg.get("wait", 4200))))
            run(p, s.get("before"), w, h)      # تجهيز ورا الحجاب
            p.wait_for_timeout(400)
            p.evaluate(VEIL_OFF)               # ← بداية الجزء المفيد
            p.wait_for_timeout(180)
            run(p, s.get("do"), w, h)
            p.wait_for_timeout(260)
            p.evaluate(VEIL_ON)                # ← نهايته
            p.wait_for_timeout(420)
        except Exception as e:
            ok = False
            print("   ⚠", s["name"], str(e).splitlines()[0][:64])
        ctx.close()
        br.close()
    v = list(tmp.glob("*.webm"))
    dst = None
    if v:
        dst = out / f"{s['name']}.webm"
        shutil.move(str(v[0]), str(dst))
    shutil.rmtree(tmp, ignore_errors=True)
    return dst, ok


# ------------------------------------------------------------ الحجاب
def veil_span(f, veil, fps=20):
    """بداية وطول أطول فترة **مش مغطّاة بالحجاب**، بالثواني.

    أول فريمات الملف بيضا قبل ما الحجاب يتركّب، علشان كده
    بندوّر بعد أول ظهور للحجاب — من غير كده بيقول «مفتوح من
    الصفر» وهو مش مفتوح.
    """
    import numpy as np
    import subprocess
    # نفس حارس نافذة الكومند — `rec.py` بيستورده جوه دالة
    if __import__("sys").platform == "win32":
        _P = subprocess.Popen
        class _VwPopen(_P):
            def __init__(self, *a, **k):
                k["creationflags"] = k.get("creationflags", 0) | 0x08000000
                super().__init__(*a, **k)
        subprocess.Popen = _VwPopen
    w, h = 48, 85
    c = veil.lstrip("#")
    rgb = np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)])
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(f), "-map", "0:v:0",
         "-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    n = len(a) // (w * h * 3)
    if n < 2:
        return 0.0, 0.0
    a = a[:n * w * h * 3].reshape(n, h, w, 3).astype(int)
    cov = np.abs(a - rgb).mean(axis=(1, 2, 3)) < 14
    if not cov.any():
        return 0.0, n / fps
    first = int(np.argmax(cov))
    best, i = (0, 0), first
    while i < n:
        if cov[i]:
            i += 1
            continue
        j = i
        while j < n and not cov[j]:
            j += 1
        if j - i > best[1] - best[0]:
            best = (i, j)
        i = j
    return best[0] / fps, (best[1] - best[0]) / fps


def main():
    ap = argparse.ArgumentParser(description="يسجّل رحلة على موقع")
    ap.add_argument("plan")
    ap.add_argument("--only", default=None, help="اسم لقطة أو بدايته")
    ap.add_argument("--list", action="store_true", dest="ls")
    a = ap.parse_args()

    p = pathlib.Path(a.plan)
    if not p.is_absolute():
        p = HERE / a.plan
    cfg = json.loads(p.read_text(encoding="utf-8"))
    shots = cfg["shots"]
    if a.only:
        shots = [s for s in shots if s["name"].startswith(a.only)]
        if not shots:
            raise SystemExit(f"مفيش لقطة اسمها {a.only}")
    if a.ls:
        for s in cfg["shots"]:
            print(f"  {s['name']:26} {len(s.get('do') or [])} فعل")
        return

    out = pathlib.Path(cfg["out"])
    if not out.is_absolute():
        out = HERE / cfg["out"]
    out.mkdir(parents=True, exist_ok=True)
    veil = cfg.get("veil", "#E13627")
    pts_f = out / "_نقاط.json"
    pts = {}
    if pts_f.exists():
        try:
            pts = json.loads(pts_f.read_text(encoding="utf-8"))
        except Exception:
            pts = {}

    t0 = time.time()
    for s in shots:
        dst, ok = shoot(cfg, s, out)
        if dst is None:
            print(f"   ✗ {s['name']}")
            continue
        ss, ln = veil_span(dst, veil)
        pts[s["name"]] = [round(ss, 2), round(ln, 2)]
        flag = "✓" if ok else "△"
        note = "" if ln >= 0.6 else "   ⚠ نافذة قصيرة"
        print(f"   {flag} {s['name']:26} مفيد {ln:.2f}ث من {ss:.2f}{note}")

    pts_f.write_text(json.dumps(pts, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    print(f"\nخلص: {len(shots)} مقطع في {out}  ({time.time() - t0:.0f}ث)")
    print(f"النقاط: {pts_f.name}")


if __name__ == "__main__":
    main()
