# -*- coding: utf-8 -*-
"""قياس الشكل: السطوع والتباين والحركة.

ليه الملف ده موجود
------------------
`check` في `edit.py` بيفحص **هندسة المستند** — تسعتاشر بند عن
schema وتداخل كليبات وقيم مش معروفة وملفات ناقصة. و`warn` بيمسك
مفاجأتين في الرندر: كودك HEVC، واللقطة الأطول من مادتها.

مفيش حاجة خالص بتفحص **اللي هيطلع على الشاشة**. ستاشر مصيدة من
مية وتلتاشر في `CLAUDE.md` من نوع «حاجة مابتبانش على خلفيتها» —
أكبر فئة في الجدول كله: الأيقونة الغامقة على الداكن، النص الأبيض
على شاشة الكمبيوتر، الزجاج الفاتح، والهالة اللي اتقريت بقناة
الأحمر لوحدها. وكلها اتكشفت **بعد رندر كامل**.

الملف ده بيدّي الأرقام اللي الفحص ده محتاجها. `contrast.py`
بيستعمله، وتنبيه اللقطة الساكنة وملف تعريف الحركة في
`analyze.py` هيستعملوا نفس الدوال.
"""
import pathlib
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


import numpy as np
from PIL import Image

W, H = 1080, 1920
SAFE_T, SAFE_B, PAD = 220, 420, 72   # نفس أرقام `ui/engine.html`
STILLS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")


# ------------------------------------------------------- السطوع
def lum(rgb):
    """سطوع مدرك. القناة الواحدة بتكدب: هالة دافية بترفع الأخضر
    والأزرق وبتسيب الأحمر مطروح منه الظل، فقراية قناة الأحمر
    بتقول «أغمق» وهي أفتح (١٢٠ مقابل ١٠٣ في الحالة دي)."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return 0.299 * r + 0.587 * g + 0.114 * b


def hex_lum(c):
    c = str(c).lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        v = [int(c[i:i + 2], 16) for i in (0, 2, 4)]
    except ValueError:
        return None
    return 0.299 * v[0] + 0.587 * v[1] + 0.114 * v[2]


def ratio(a, b):
    """نسبة تباين على طريقة WCAG بس بالسطوع المدرك — القيمة
    المطلقة مش مهمة، المقارنة بين لقطة ولقطة هي المهمة."""
    hi, lo = max(a, b), min(a, b)
    return (hi + 16) / (lo + 16)


# ------------------------------------------------------- الفريمات
def frame_at(path, t):
    """فريم واحد من ملف، PIL RGB. None لو فشل.

    الصور الثابتة ليها مسار لوحدها: `-ss` على صورة بيرجّع صفر
    بايت حتى بـ`-ss 0`.
    """
    path = pathlib.Path(path)
    if not path.exists():
        return None
    if path.suffix.lower() in STILLS:
        try:
            return Image.open(path).convert("RGB")
        except Exception:
            return None
    cmd = ["ffmpeg", "-v", "error"]
    if t > 0.02:
        cmd += ["-ss", f"{t:.3f}"]
    cmd += ["-i", str(path), "-map", "0:v:0", "-frames:v", "1",
            "-f", "image2pipe", "-vcodec", "png", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode or len(r.stdout) < 100:
        return None
    import io
    try:
        return Image.open(io.BytesIO(r.stdout)).convert("RGB")
    except Exception:
        return None


def cover(im, w=W, h=H):
    """يملا الكادر زي `fit:"cover"` في المحرّك.

    الزووم والإزاحة بيتجاهلوا عن قصد: حساب الكاميرا بيتعمل في
    `camkTriples` وإعادة كتابته هنا بتكرّر رياضة دقيقة في مكانين.
    ولقياس **متوسط سطوع شريط عريض** الفرق مهمل — زووم ١.٠٤
    بيزحلق المحتوى ٢٪ والمتوسط بيفضل هو هو.
    """
    k = max(w / im.width, h / im.height)
    nw, nh = max(1, round(im.width * k)), max(1, round(im.height * k))
    im = im.resize((nw, nh), Image.LANCZOS)
    x, y = (nw - w) // 2, (nh - h) // 2
    return im.crop((x, y, x + w, y + h))


# ------------------------------------------------------- الحجاب
# ألوان الصناديق — **لازم تفضل زي اللي في `ui/engine.html`**.
# اللي مش هنا (زجاج · تغميق) شفّاف فوق مادة مجهولة، فمفيش فحص ليه.
# (خلفية، حبر، لون الكلمة المهمة)
BOX_COLORS = {
    "paper": ("#F0E9D8", "#1A1713", "#B8403B"),
    "red":   ("#B8403B", "#FFFFFF", "#FFFFFF"),
    "cream": ("#FAF7EF", "#1F1E1D", None),
}


def _box_colors(doc, v):
    """لون الصندوق وحبره، أو None لو مش معروف بالظبط."""
    if not isinstance(v, str):
        return None
    if v in BOX_COLORS:
        return BOX_COLORS[v]
    st = doc.get("style") or {}
    if v == "ink":
        return (st.get("ground"), st.get("ink"), None)
    if v == "coral":
        return (st.get("accent"), "#1F1E1D", None)
    if v.startswith("#"):
        return (v, "#FFFFFF", None)
    return None


def scrim_alpha(y_from_bottom, height):
    """تعتيم الحجاب عند ارتفاع معيّن — نسخة طبق الأصل من الـCSS
    في `ui/engine.html`:

        background: linear-gradient(to top,
            rgba(0,0,0,.82), rgba(0,0,0,.58) 42%, rgba(0,0,0,0))
        mask-image:  linear-gradient(to top, #000, #000 46%, transparent)

    الناتج = تعتيم التدرّج × قناع التدرّج. التضبيب
    (`backdrop-filter: blur(12px)`) مش محسوب لأنه ما بيغيّرش
    **متوسط** السطوع، بيوزّعه بس.
    """
    if not height or height <= 0:
        return 0.0
    u = y_from_bottom / float(height)
    if u >= 1:
        return 0.0
    g = (0.82 + (0.58 - 0.82) * (u / 0.42)) if u <= 0.42 \
        else 0.58 * (1 - u) / (1 - 0.42)
    m = 1.0 if u <= 0.46 else (1 - u) / (1 - 0.46)
    return max(0.0, g * m)


# ------------------------------------------------------- صندوق النص
# متوسط عرض الحرف العربي في Cairo بولد، كسر من حجم الخط. مقيس
# على كابشنز الريلز الموجودة: ٢٢ حرف في سطر عند حجم ٧٦ وعرض ٩٣٦.
CHAR_EM = 0.48


def text_lines(text, size, avail):
    """عدد السطور بعد اللف. تقدير — بس كفاية لتحديد ارتفاع
    الصندوق، والتنبيه مش محتاج دقة البكسل."""
    per = max(1, int(avail / max(1.0, CHAR_EM * size)))
    n = 0
    for part in str(text).replace("\\n", "\n").split("\n"):
        plain = part.replace("*", "")
        n += max(1, -(-len(plain) // per))
    return n


def text_rect(c):
    """صندوق كليب النص في إحداثيات الكادر: (x0, y0, x1, y1).

    من `ui/engine.html`: `left = right = c.x ?? PAD`، والموضع
    `bottom` بيحط **قاع** الصندوق على `c.y` من تحت الكادر.
    """
    x = int(c.get("x", PAD))
    x0, x1 = x, W - x
    size = float(c.get("size") or 76)
    lh = float(c.get("lh") or 1.34)
    h = text_lines(c.get("text", ""), size, x1 - x0) * size * lh
    place = c.get("place") or "bottom"
    if place == "top":
        y0 = float(c.get("y", SAFE_T))
    elif place == "mid":
        y0 = H / 2 - h / 2
    else:
        y0 = H - float(c.get("y", SAFE_B + 180)) - h
    return (x0, int(round(y0)), x1, int(round(y0 + h)))


# ------------------------------------------------------- الحركة
def motion(path, ss=0.0, dur=None, fps=10, w=96, h=170):
    """متوسط فرق الفريم عن اللي قبله. ده مقياس الحركة الحقيقي.

    عدّ الكاتس بيكدب: ريفرنس بنفسجي غامق من أول فريم لآخر فريم
    طلع «٠ كات» وهو فيه تلات تغييرات حادة. وريل تاني طلع «٣ كاتس
    ومتوسط لقطة ١٢.٥ث» فاتقرى بطيء، ومتوسط حركته ١٣.٨٩.
    """
    cmd = ["ffmpeg", "-v", "error"]
    if ss and ss > 0.02:
        cmd += ["-ss", f"{ss:.3f}"]
    cmd += ["-i", str(path)]
    if dur:
        cmd += ["-t", f"{float(dur):.3f}"]
    cmd += ["-map", "0:v:0", "-vf",
            f"fps={fps},scale={w}:{h},format=gray",
            "-f", "rawvideo", "-"]
    r = subprocess.run(cmd, capture_output=True)
    a = np.frombuffer(r.stdout, np.uint8)
    n = len(a) // (w * h)
    if n < 2:
        return 0.0, np.zeros(0)
    a = a[:n * w * h].reshape(n, h, w).astype(np.float32)
    d = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2))
    return float(d.mean()), d


# ------------------------------------------------------- فحص القراية
# معايرة على حالات حقيقية من ريل خواطر، مش على رقم من كتاب:
#  · أحمر `#D32F2F` (٩٦) على خلفية ٩١–١٧٦ → نسبة ١.٢–١.٧،
#    والنص كان **مختفي** في الرندر فعلاً.
#  · أبيض (٢٥٥) على خلفية ٩٥–١١٣ → نسبة ٢.١–٢.٤، وكان
#    **مقروء تمامًا**.
# فالحد بين الاتنين، مش ٣.٠ بتاعة WCAG: `.cap` فيها
# `text-shadow: 0 10px 44px #000B` بتغمّق اللي حوالين الحروف
# نفسها، فالنص بيقرا عند نسبة أقل من النص العادي.
WARN_AT, BAD_AT = 1.9, 1.45


def _under(doc, t):
    """اللقطة اللي تحت النص عند لحظة معيّنة — أعلى تراك فيديو
    بيغطّي الوقت ده. المحرّك بيرتّب التراكات بنوعها، و`z` بيغلب."""
    best = None
    for tr in doc.get("tracks", []):
        if (tr.get("kind") or "") != "video":
            continue
        z = float(tr.get("z", 0))
        for c in tr.get("clips", []):
            s = float(c.get("t", 0))
            if s - 1e-6 <= t < s + float(c.get("dur", 0)):
                if best is None or z >= best[0]:
                    best = (z, c)
    return best[1] if best else None


def _sticker_over(doc, t, rect):
    """فيه ملصق شغّال بيغطّي صندوق النص؟

    هندسته من `ui/engine.html`: `size` هو العرض، `ar` = عرض/ارتفاع،
    و`x`/`y` كسور من الكادر لـ**مركز** العنصر.
    """
    x0, y0, x1, y1 = rect
    for tr in doc.get("tracks", []):
        if (tr.get("kind") or "") != "sticker":
            continue
        for c in tr.get("clips", []):
            s = float(c.get("t", 0))
            if not (s - 1e-6 <= t < s + float(c.get("dur", 0))):
                continue
            w = float(c.get("size") or 0)
            if w <= 0:
                continue
            h = w / float(c.get("ar") or 1)
            cx, cy = float(c.get("x", .5)) * W, float(c.get("y", .5)) * H
            if (cx - w / 2 < x1 and cx + w / 2 > x0
                    and cy - h / 2 < y1 and cy + h / 2 > y0):
                return True
    return False


def _bg_lum(doc, c, resolve):
    """متوسط سطوع اللي ورا النص، بعد الحجاب."""
    x0, y0, x1, y1 = text_rect(c)
    y0, y1 = max(0, y0), min(H, y1)
    if y1 <= y0:
        return None, "صندوق النص برّه الكادر"
    t = float(c.get("t", 0)) + min(0.5, float(c.get("dur", 0)) * 0.5)
    vc = _under(doc, t)
    # `fit` غير cover معناه إن المادة جوه نافذة أصغر من الكادر
    # (إطار جهاز مثلاً) والباقي خلفية. حساب النافذة بيتعمل في
    # `baseFit` في المحرّك، وإعادة كتابته هنا بتكرّر رياضة دقيقة
    # في مكانين. أحسن نقول «ما قدرتش أحكم» من إننا نكدب: كابشن
    # أبيض تحت إطار موبايل طلع «نسبة ١.٠» وهو على أسود ومقروء.
    if vc is not None and str(vc.get("fit") or "cover") not in (
            "cover", "fill"):
        return None, None
    # التدريج بيغيّر السطوع كله: تعريض ٠.٦٢ وظلال ‎−٠.١٨‎ نزّلوا
    # لقطة من ١٩٨ لحوالي ٧٠ في الرندر، فالقراية بتقول «مش باين»
    # وهو باين. حساب التدريج في `ui/grade.js` — نسخه هنا بيحطّه
    # في مكانين، وده بالظبط اللي `README-COLOR.md` بيحذّر منه.
    if vc is not None and (vc.get("grade") or {}).get("on"):
        return None, None
    # ملصق مغطّي مكان النص (حجاب علوي مثلاً) بيغيّر الخلفية كمان
    if _sticker_over(doc, t, (x0, y0, x1, y1)):
        return None, None
    if vc is None:
        g = hex_lum((doc.get("style") or {}).get("ground") or "#000000")
        base = np.full((y1 - y0, x1 - x0), g if g is not None else 0.0)
    else:
        p = resolve(vc.get("src"))
        if p is None:
            return None, None
        im = frame_at(p, float(vc.get("in") or 0)
                      + (t - float(vc.get("t", 0))))
        if im is None:
            return None, None
        base = lum(np.asarray(cover(im)).astype(np.float32))[y0:y1, x0:x1]

    sc = c.get("scrim")
    if sc:
        hgt = 860 if sc is True else float(sc)
        rows = np.array([1 - scrim_alpha(H - y, hgt)
                         for y in range(y0, y1)], dtype=np.float32)
        base = base * rows[:, None]
    return float(base.mean()), None


def contrast(doc, resolve):
    """تنبيهات القراية. بترجّع ليستة نصوص — فاضية يعني تمام.

    بتعدّي على الكلام نفسه ولون الكلمة المهمة كمان، لأن التانية
    بتاخد `accent` مش لون الكليب: أحمر `#D32F2F` سطوعه ٩٦ وخلفية
    الكابشن كانت ٩١ — النص اختفى والكليب لونه أبيض فعادي.
    """
    out = []
    st = doc.get("style") or {}
    ink = st.get("ink") or "#FFFFFF"
    acc = st.get("accent") or ink
    for tr in doc.get("tracks", []):
        if (tr.get("kind") or "") != "text":
            continue
        for c in tr.get("clips", []):
            cid = c.get("id", "?")
            if c.get("mark"):
                continue           # الشريط بياخد لونه معاه
            if c.get("stroke"):
                continue           # الستروك بيعزل الحرف عن أي خلفية
            # الصندوق اللي **لونه معروف بالظبط** بيتفحص زي اللوحة.
            # كان بيتعدّى كله، يعني أبيض على كريمي كان بيعدّي من غير
            # أي رسالة — نفس البق اللي مسكناه في اللوحة قبل كده.
            bxc = _box_colors(doc, c.get("box")) if c.get("box") else None
            if c.get("box") and bxc is None:
                continue           # زجاج أو تغميق: شفّاف فوق مادة مجهولة
            box_fg = None
            if bxc:
                bg = hex_lum(bxc[0])
                if bg is None:
                    continue
                box_fg, note = bxc[1], None
            elif c.get("plate"):
                # مشهد لوحة: الخلفية **لون معروف بالظبط**، مش
                # تقدير — فده أدق فحص في الملف كله. كان بيتعدّى
                # مع الصندوق والشريط، فنص داكن على لوحة داكنة
                # مكانش حد هيشوفه.
                pv = c.get("plate")
                pv = st.get("ground") if pv is True else pv
                bg = hex_lum(pv) if isinstance(pv, str) else None
                if bg is None:
                    continue
                note = None
            else:
                bg, note = _bg_lum(doc, c, resolve)
            if bg is None:
                if note:
                    out.append(f"{cid}: {note}")
                continue
            body = c.get("color") or box_fg or ink
            acc_c = c.get("emColor") or (bxc and bxc[2]) or acc
            if c.get("under") and not c.get("emColor"):
                acc_c = body      # الخط هو التمييز، مش اللون
            cols = [("الكلام", body)]
            # لو الاتنين نفس اللون التنبيه بيتكرّر على فاضي
            if "*" in str(c.get("text", "")) and \
                    str(acc_c).lower() != str(body).lower():
                cols.append(("الكلمة المهمة", acc_c))
            for what, col in cols:
                fl = hex_lum(col)
                if fl is None:
                    continue
                rt = ratio(fl, bg)
                # الحد ١.٩ معاير **ومعاه الظل الافتراضي** اللي بيغمّق
                # حوالين الحروف. `shadow:"none"` بيشيله، فالنص بيحتاج
                # تباين حقيقي أعلى.
                lim = 2.6 if c.get("shadow") == "none" else WARN_AT
                if rt >= lim:
                    continue
                how = "مش باين" if rt < BAD_AT else "ضعيف"
                if c.get("shadow") == "none" and rt >= WARN_AT:
                    how = "ضعيف من غير ظل"
                if c.get("shadow") == "none":
                    fix = "شيل `shadow:\"none\"` أو حطّ `stroke`"
                elif bxc:
                    fix = "غيّر لون النص أو لون الصندوق"
                elif c.get("plate"):
                    # الحجاب والصندوق مالهمش معنى على لوحة:
                    # الخلفية لون مكتوب في الكليب نفسه.
                    fix = "غيّر لون النص أو لون اللوحة"
                elif not c.get("scrim"):
                    fix = "زوّد `scrim`"
                else:
                    fix = "حطّ `box` أو `mark`"
                out.append(
                    f"{cid}: {what} {how} — لونه سطوعه {fl:.0f} "
                    f"وخلفيته {bg:.0f}، النسبة {rt:.1f}. {fix}")
    return out


# ------------------------------------------------------- فحص الحركة
# معايرة من ريل خواطر: اللقطات اللي اتقرت «ساكنة» قياسها كان
# ٠.١٥–١.٧٠، واللي اتقرت حيّة ٣.١٥–١٤.٠٢. الحد بينهم.
STILL_AT = 2.5
# ٤٪ زووم على طول اللقطة هو الـKen Burns المتعارف عليه، وهو
# اللي بيمنع الكادر إنه «يموت». تحت ٣٪ مش بيبان.
CAM_AT = 0.03


def _lerp(ks, at):
    """قيمة المفاتيح عند لحظة — استكمال خطّي، وثبات برّه المدى."""
    if not ks:
        return None
    if at <= ks[0][0]:
        return ks[0][1]
    if at >= ks[-1][0]:
        return ks[-1][1]
    for (t0, v0), (t1, v1) in zip(ks, ks[1:]):
        if t0 <= at <= t1:
            u = 0 if t1 == t0 else (at - t0) / (t1 - t0)
            return [p + (q - p) * u for p, q in zip(v0, v1)]
    return ks[-1][1]


def cam_travel(c, dur=None):
    """أكبر سفر في حركة الكاميرا **جوه اللقطة المعروضة**.

    الحركة ممكن تمتد أطول من اللقطة: لقطة طولها ١.٨ث وحركتها
    مكتوبة لـ٥ث وأول جزء فيها ثابت — فحساب السفر على الحركة كلها
    بيقول «بتتحرّك» واللي بيتعرض ساكن. تلات لقطات فاتوا كده.

    الإزاحة بتتضرب في اتنين لأن سفر ٠.٠٢ في كل اتجاه بيحرّك
    الصورة بعرض ٤٪ من الكادر — نفس إحساس زووم ٤٪.
    """
    ks, mode = [], None
    if c.get("camk"):
        mode = "camk"
        for k in sorted(c["camk"], key=lambda x: float(x.get("t", 0))):
            ks.append((float(k.get("t", 0)),
                       [float(k.get("zoom") or 1),
                        float(k.get("panX") or 0),
                        float(k.get("panY") or 0)]))
    elif c.get("cam"):
        mode = "cam"                 # الشكل القديم: [[t, cx, cy, w], …]
        try:
            for p in sorted(c["cam"], key=lambda x: float(x[0])):
                ks.append((float(p[0]),
                           [float(p[1]), float(p[2]), float(p[3])]))
        except Exception:
            return 0.0
    if len(ks) < 2:
        return 0.0
    d = float(dur if dur else ks[-1][0]) or ks[-1][0]
    rows = [_lerp(ks, d * i / 8.0) for i in range(9)]
    rng = [max(r[i] for r in rows) - min(r[i] for r in rows)
           for i in range(3)]
    if mode == "camk":
        return max(rng[0], rng[1] * 2, rng[2] * 2)
    # cam: (cx, cy, w) جوه الصورة — الزووم من تغيّر العرض،
    # والإزاحة من تحرّك المركز منسوبة للعرض
    w = max(r[2] for r in rows) or 1.0
    return max(rng[2] / w, rng[0] / w, rng[1] / w)


def still(doc, resolve):
    """تنبيهات اللقطة الميتة. ليستة فاضية يعني تمام.

    ده اللي خلّى ريل كامل يترفض بـ«مفيش حركات فيه كتير»: خمس
    لقطات من اتناشر كانت ساكنة (مودال بيقفل الصفحة فالسكرول
    مابيشتغلش فيها) ومفيش حاجة قالت — لا الفحص ولا التنبيهات.

    اللقطة الساكنة **اللي عليها حركة كاميرا مش ساكنة في الناتج**،
    علشان كده الشرطين لازم يتحققوا مع بعض.
    """
    out = []
    for tr in doc.get("tracks", []):
        if (tr.get("kind") or "") != "video":
            continue
        for c in tr.get("clips", []):
            cid, src = c.get("id", "?"), c.get("src")
            if not src:
                continue
            dur = float(c.get("dur") or 0)
            # القصّة الخاطفة مالهاش علاقة بالسكون — دي قطعة
            # بتعدّي في عشر فريمات ونصّها انتقال
            if dur < 0.5:
                continue
            if cam_travel(c, dur) >= CAM_AT:
                continue                      # الكاميرا بتحرّكها
            p = resolve(src)
            if p is None:
                continue
            if pathlib.Path(p).suffix.lower() in STILLS:
                out.append(
                    f"{cid}: صورة ثابتة من غير حركة كاميرا — "
                    f"هتترندر فريم مجمّد {dur:.1f}ث. "
                    f"حطّ `camk`")
                continue
            m, _ = motion(p, float(c.get("in") or 0), dur)
            if m < STILL_AT:
                out.append(
                    f"{cid}: اللقطة ساكنة (حركة {m:.1f}) ومفيش حركة "
                    f"كاميرا — حطّ `camk` بزووم ٤٪ أو غيّر المادة")
    return out


# ------------------------------------------------------- فحص المساحة
def _safe(doc):
    sf = doc.get("safe") or {}
    return (float(sf.get("t") or SAFE_T), float(sf.get("b") or SAFE_B))


def _box(c, kind):
    """صندوق كليب في إحداثيات الكادر، أو None لو مش معروف."""
    if kind == "text":
        return text_rect(c)
    if kind == "sticker":
        w = float(c.get("size") or 0)
        if w <= 0:
            return None
        h = w / float(c.get("ar") or 1)
        cx, cy = float(c.get("x", .5)) * W, float(c.get("y", .5)) * H
        return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    return None


def space(doc):
    """المنطقة الآمنة والتداخل بين العناصر.

    واجهة إنستجرام بتغطّي ٢٢٠px من فوق و٤٢٠px من تحت. كارت نهاية
    بـ`place:"mid"` قاعه طلع ٣٨٧ — جوه المنطقة المغطّاة، واتكشف
    بالقياس اليدوي مش بفحص.

    **الحكم على الحافة المعروفة بالظبط بس.** `place:"bottom"`
    بيحط قاع الصندوق على `y` بالضبط، و`top` بيحط قمّته — دول
    أرقام مش تقدير. الحافة التانية محتاجة ارتفاع الصندوق، وده
    بيتقدّر من لف السطور: كابشن `size:400` اتحسب ٨ سطور وارتفاع
    ٤٢٨٨ وهو بيترندر سطرين. التقدير اللي بيطلع أطول من نص الكادر
    بيتسيب من غير حكم بدل ما ينبّه غلط.
    """
    out = []
    st, sb = _safe(doc)
    items = []
    for tr in doc.get("tracks", []):
        k = tr.get("kind") or ""
        if k not in ("text", "sticker"):
            continue
        for c in tr.get("clips", []):
            b = _box(c, k)
            if not b:
                continue
            cid = c.get("id", "?")
            # ملصق بعرض الكادر = تدريج أو حجاب، المفروض يوصل
            # للحواف. ده مش محتوى.
            full = k == "sticker" and (b[2] - b[0]) >= W * 0.95
            sane = (b[3] - b[1]) <= H * 0.5
            place = (c.get("place") or "bottom") if k == "text" else None
            if not full:
                # الحافة المضبوطة
                if place == "bottom" and b[3] > H - sb + 1:
                    out.append(f"{cid}: قاعه {H - b[3]:.0f} من تحت "
                               f"والحد {sb:.0f} — واجهة إنستجرام "
                               f"بتغطّيه")
                elif place == "top" and b[1] < st - 1:
                    out.append(f"{cid}: قمّته {b[1]:.0f} والحد "
                               f"{st:.0f} — واجهة إنستجرام بتغطّيه")
                if sane:                      # الحافة المقدّرة
                    if place != "top" and b[1] < st - 1:
                        out.append(f"{cid}: بيطلع فوق المنطقة الآمنة "
                                   f"(قمّته {b[1]:.0f} والحد {st:.0f})")
                    if place != "bottom" and b[3] > H - sb + 1:
                        out.append(f"{cid}: بينزل تحت المنطقة الآمنة "
                                   f"(قاعه {H - b[3]:.0f} من تحت)")
            if sane and not full:
                items.append((tr.get("id") or k, c, b))
    for i, (ti, ci, bi) in enumerate(items):
        for tj, cj, bj in items[i + 1:]:
            if ti == tj:
                continue           # نفس التراك — `check` بيمسكه
            s1 = float(ci.get("t", 0))
            e1 = s1 + float(ci.get("dur") or 0)
            s2 = float(cj.get("t", 0))
            e2 = s2 + float(cj.get("dur") or 0)
            if not (s2 < e1 - 1e-6 and e2 > s1 + 1e-6):
                continue
            ox = min(bi[2], bj[2]) - max(bi[0], bj[0])
            oy = min(bi[3], bj[3]) - max(bi[1], bj[1])
            if ox > 8 and oy > 8:
                out.append(
                    f"{ci.get('id','?')} و{cj.get('id','?')} متداخلين "
                    f"في نفس الوقت ({ox:.0f}×{oy:.0f}px)")
    return out
