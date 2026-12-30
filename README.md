# فيديو واي — Video Way

<img src="assets/brand/videoway.png" width="96" align="left" hspace="14">

ريلز عربية جاهزة للنشر — من نص، أو من فيديو خام.
العربي بيترسم في **كروم** مش بـ`drawtext`، عشان الحروف توصل ببعض صح.

<br clear="left">

![1080×1920](https://img.shields.io/badge/مقاس-1080×1920-ED6F5C) ![بايثون](https://img.shields.io/badge/python-3.14-1F1E1D) ![محلي](https://img.shields.io/badge/يشتغل-أوفلاين-1F1E1D)

---

## التشغيل

```bash
pip install playwright numpy pillow onnxruntime && playwright install chromium
```

```bash
python app.py                      # الواجهة  →  http://localhost:8760
```

على ويندوز: **`VideoWay.vbs`** بيفتحها كنافذة تطبيق من غير شريط عناوين.

الريبو فيه **الأداة بس** — مفيش أي مونتاج ولا مواد ولا ناتج.
أول مرة، لو هتستعمل `make_reels.py` أو `polish_reel.py` من السطر:

```bash
cp reels.sample.json reels.json      # وعدّل فيه نصّك
```

شغلك بيتحفظ في `edits/` و`spaces/` و`_room/` و`_out/` — وكلهم
برّه الجيت، فكل جهاز ليه مشاريعه.

## التلات أدوات

| | بياخد | بيطلّع |
|---|---|---|
| `make_reels.py` | `reels.json` | ريل MP4 من نص — ملف لكل hook |
| `polish_reel.py` | `polish.json` | فيديو خام ← ريل جاهز: قص، تدريج، صوت، كابشنز |
| `matte.py` | `polish.json` | عزل الشخص عن الخلفية |

كلهم في واجهة واحدة، وكلهم بيشتغلوا **أوفلاين**.

## الكابشنز العربية

التفريغ بـ **whisper** الجوّه `ffmpeg` — محلي بالكامل، مفيش أي حاجة بتطلع برّه.
النص بيترسم في كروم كصور شفافة وبيتركّب على الفيديو، لأن `drawtext` بتقطّع العربي.

## الموديلات — مش في الريبو

حجمهم كبير، فبيتنزّلوا مرة واحدة في `models/`:

```bash
# تفريغ صوتي (1.5 جيجا)
curl -L -o models/ggml-medium.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-medium.bin

# عزل الشخص (14 ميجا)
curl -L -o models/rvm_mobilenetv3_fp32.onnx https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx
```

## الأزمنة المقيسة

| | |
|---|---|
| ريل ٣٠ ثانية من نص | ~٩٠ ثانية |
| تجهيز فيديو خام | ~٤٥ ثانية |
| تفريغ صوتي | ~٨٠ ثانية لـ٣١ ثانية |
| عزل الشخص | ~١٦٥ ثانية لـ٩٤٥ فريم |

## التوتوريال

`_tutorial/` فيه سكربتات بتسجّل الواجهة وهي بتتستخدم وبتركّب منها فيديو شرح.
بليرايت بيصوّر **الصفحة بس** — مفيش أي حاجة من سطح المكتب بتدخل الكادر.

## التفاصيل

- `CLAUDE.md` — القواعد والبيئة و**حاجات اتجرّبت وفشلت**
- `DOCS.md` — كل أداة بالتفصيل
- `README-UI.md` — الواجهة وأداة سطح المكتب
- `templates/README.md` — القوالب الجاهزة

## الأداة الشقيقة

**[جرافيك واي](../graphicway)** — نفس الفلسفة للتصميم الجرافيكي.
