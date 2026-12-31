# فيديو واي | من نص عربي لريل رأسي

[English](README.md) · [القوالب](templates/README.md) · [التلوين](README-COLOR.md) · [التايم لاين](README-TIMELINE.md)

اكتب أكتر من افتتاحية لنفس الريل، وحدد توقيت الجمل. الأداة بترسم النص العربي في Chromium وبتصدّر فيديو منفصل لكل افتتاحية.

![واجهة فيديو واي](assets/editor.png)

الأداة بتفتح على **شاشة المشاريع**: كروت بصورة ومدة وآخر لمسة،
تضغط على واحد يفتح. «مشروع جديد» بيسألك الاسم ويبدأ منين — فاضي
أو من ملف عندك أو من فلو نجح قبل كده. ولما الشكل يعجبك في
المعاينة، «تصدير الفيديو» بيسألك الاسم والجودة ويقولك الوقت
المتوقّع قبل ما يبدأ.

أول تشغيل بيعرض جولة ست خطوات، وزرار «جولة سريعة» في البار
بيعيدها في أي وقت.

[تحميل فيديو التجربة](https://github.com/aladawymuhammed5-ui/video-way/releases/tag/v0.1.0-preview)

## تشغيل ويندوز من غير كتابة أوامر

[تحميل ZIP](https://github.com/aladawymuhammed5-ui/video-way/archive/refs/heads/main.zip) · [اسأل أو شارك تجربتك](https://github.com/aladawymuhammed5-ui/video-way/discussions) · [ساهم في التطوير](CONTRIBUTING.md)

فك الضغط في فولدر ثابت تقدر تكتب فيه، وافتح **Setup-VideoWay.cmd** بدبل كليك وأنت متصل بالإنترنت. هيطلب موافقتك قبل تثبيت الأدوات الناقصة من WinGet، وبعدها هينزّل مكتبات بايثون وChromium. لو طلب منك تفتح ملف التثبيت تاني بعد تنزيل الأدوات، افتحه من نفس الفولدر. بعد التثبيت افتح **VideoWay Editor** من سطح المكتب أو **Launch-VideoWay.cmd** من الفولدر. سيب الفولدر في مكانه عشان الاختصار يفضل شغال.

## أول تشغيل على ويندوز

ثبّت [Git](https://git-scm.com/downloads) و[Python](https://www.python.org/downloads/) و[Node.js](https://nodejs.org/) و[FFmpeg](https://ffmpeg.org/download.html). اتأكد إن أوامر `ffmpeg` و`ffprobe` و`npx` متاحة في PowerShell. جرّبنا Python 3.14 وNode 24.

```powershell
git clone https://github.com/aladawymuhammed5-ui/video-way.git
cd video-way
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -X utf8 app.py --selftest
.\.venv\Scripts\python.exe -X utf8 app.py
```

هتلاقي الواجهة على http://localhost:8760 . أول تشغيل بيجهز ملفات الإعدادات الناقصة من العينات وبيحافظ على ملفاتك الموجودة. سيب نافذة التشغيل مفتوحة.

## جرّب أول ريل من غير فيديو خام

افتح PowerShell تاني في فولدر المشروع. الأمر الأول بيطبع مسار صفحة المعاينة، والتاني بيصدّر الفيديو. أول تصدير ممكن يحتاج إنترنت لتنزيل HyperFrames.

```powershell
.\.venv\Scripts\python.exe -X utf8 make_reels.py --preview shrimp-price
.\.venv\Scripts\python.exe -X utf8 make_reels.py shrimp-price
```

افتح `_out/shrimp-price.mp4` وشوف النتيجة. غيّر أول جملة في `hooks` جوه مشروع `shrimp-price` في `reels.json` وجرّب تاني. احتفظ بنسخة من الناتج لو عايز تقارن النسختين.

<img src="assets/sample.gif" width="220" alt="عينة متحركة من الفيديو الناتج">

<a id="models"></a>

## الموديلات الاختيارية

الريل النصي مش محتاج موديلات. للتفريغ التلقائي اتأكد إن الأمر `ffmpeg -filters | findstr whisper` بيظهر الفلتر. أنشئ المجلد بالأمر `New-Item -ItemType Directory -Force models` في PowerShell، ونزّل اللي محتاجه بس.

```powershell
# تفريغ صوتي (1.5 جيجا)
curl.exe -L -o models/ggml-medium.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-medium.bin

# عزل الشخص (14 ميجا)
curl.exe -L -o models/rvm_mobilenetv3_fp32.onnx https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx
```


## مراجع الاستخدام

[الواجهة](README-UI.md) · [نظام التصميم](DESIGN-SYSTEM.md) · [نصوص الواجهة](UX-WRITING.md) · [سجل التغييرات](CHANGELOG.md) · [الأدوات](DOCS.md) · [التحكم من عميل ذكاء اصطناعي](README-MCP.md) · [خطط التطوير](ROADMAP.md)
