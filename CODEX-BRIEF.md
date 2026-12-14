# بريف لكودكس — تمبلتس الريلز

> اقرا `CLAUDE.md` الأول. ده الملف اللي بيقول لك إيه المطلوب منك بالظبط.

## التقسيم

| مين | إيه |
|---|---|
| المستخدم | يختار الشكل |
| كلود | يحوّل الاختيار لمواصفات بأرقام (الجدول تحت) |
| **كودكس** | **يكتب ملفات التمبلت على المواصفات دي** |

**مهم:** ما تخترعش شكل من عندك. لو الجدول تحت فاضي، استنى يتملا.
ستايل بكلام عام («ألوان جريئة»، «شكل عصري») بيضر أكتر مما ينفع — الأرقام بس.

---

## شكل ملف التمبلت

كل تمبلت = ملف واحد في `templates/<الاسم>.json`:

```json
{
  "name": "bold-bottom",
  "canvas": [1080, 1920],

  "hook":  { "top": 300, "size": 108, "weight": 700, "line_height": 1.28,
             "align": "center", "side_margin": 90, "capsule": false },

  "beat":  { "top": 1000, "size": 68, "weight": 500, "line_height": 1.4,
             "align": "center", "side_margin": 90, "capsule": false },

  "cta":   { "bottom": 240, "size": 54, "weight": 700,
             "capsule": true, "radius": 999, "pad": [40, 56] },

  "caption": { "bottom": 380, "size": 54, "weight": 700,
               "capsule": true, "radius": 18, "pad": [14, 26],
               "bg": "#1F1E1DE6" },

  "colors": { "ground": "#1F1E1D", "ink": "#FAF7EF", "accent": "#ED6F5C" },

  "veil": "linear-gradient(180deg, #0000 0%, #0006 45%, #000C 100%)",

  "anim": { "in": "rise-blur", "in_dur": 0.55, "in_ease": "power3.out",
            "out": "rise-fade", "out_dur": 0.35, "out_ease": "power2.in",
            "rise_px": 48 },

  "progress_bar": { "show": true, "height": 10, "bottom": 90 }
}
```

كل القيم بالبكسل على كانفاس ١٠٨٠×١٩٢٠، والزمن بالثواني.

---

## المواصفات المطلوبة

<!-- كلود بيملا الجدول ده بعد ما المستخدم يختار. -->

| التمبلت | الوصف | الحالة |
|---|---|---|
| | | |

---

## قواعد لازمة

1. **ما تلمسش** `make_reels.py` ولا `polish_reel.py` ولا `matte.py`. ملفات JSON بس في `templates/`.
2. **الخطوط محلية** في `assets/fonts.css` — ما تضيفش أي لينك خارجي.
3. **العربي بيترسم في كروم**، مش بـ`drawtext`. ما تحاولش تغيّر ده.
4. **ما تكتبش ألوان من عندك.** استخدم اللي في `colors` بس.
5. كل تمبلت لازم يعدّي الفحص ده:

```powershell
python -c "import json,glob,sys; [json.load(open(f,encoding='utf-8')) for f in glob.glob('templates/*.json')]; print('كل التمبلتس JSON سليم')"
```

6. **ما ترندرش فيديو** عشان تتأكد. لو عايز تشوف، ارسم فريم واحد.

---

## لما تخلص

اكتب في آخر الملف ده سطر لكل تمبلت عملته: الاسم، ومين الـJSON بتاعه، وأي حاجة في المواصفات ماقدرتش تنفذها وليه.
