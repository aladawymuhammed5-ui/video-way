# -*- coding: utf-8 -*-
"""
edit.py — مستند المونتاج. ده قلب فيديو واي.

ملف واحد بيوصف الفيديو كله: تراكات وكليبات ومواعيد.
انت بتعدّله بالماوس من التايم لاين، والوكيل بيعدّله بالكود، والرندر بيقراه.
**مصدر حقيقة واحد** — مفيش نسختين تختلفوا.

    python -I edit.py --list                 # المستندات الموجودة
    python -I edit.py --new اسم              # مستند فاضي
    python -I edit.py --check اسم            # يفحص من غير رندر
    python -I edit.py --look اسم             # القراية والحركة بس
    python -I edit.py --notes اسم            # الكومنتات والطلبات على الكليبات
    python -I edit.py --render اسم           # MP4

الشكل مأخوذ من OpenTimelineIO (معيار الصناعة) من غير المكتبة نفسها:
tracks ← clips ← (t, dur) بالثواني.
"""
import hashlib
import json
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

import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent
EDITS = HERE / "edits"
def _media_roots(extra):
    """مجلدات الميديا اللي الأداة مسموح لها تقرا منها.

    كانت مكتوبة في الكود بمسارات جهاز واحد (`E:/...`) — يعني أي حد
    تاني بياخد الأداة بتاعته مش هي، واسم عميل بيتنشر مع الكود.
    دلوقتي بتتقري من `_media.txt` جنب السكربت: سطر لكل مسار،
    والملف برّه الجيت فلكل جهاز بتاعه."""
    out = list(extra)
    f = HERE / "_media.txt"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                out.append(pathlib.Path(line))
    return out


MEDIA_ROOTS = _media_roots([HERE])

SCHEMA = "videoway.edit.1"
KINDS = ("video", "text", "audio", "sticker")
FIT = ("device", "cover", "contain", "pip")
# نسب القص للصورة والفيديو — "" يعني من غير قص
RATIOS = ("", "9:16", "4:5", "1:1", "4:3", "16:9", "3:4")
# الكشف (wipe-*) بيتكشف فوق اللقطة اللي قبله — المحرّك بيخلّيها
# كاملة التعتيم وقته بدل ما تبهت.
# لازم تفضل مظبوطة مع `ui/engine.html` و`ui/timeline.js`. الستة
# بتوع كانفا اتزادوا في المحرّك وفي قايمة الواجهة وفضلت الليستة
# دي ناقصة — فالقايمة كانت بتعرضهم والفحص بيرفض الحفظ بعدها
TRANS = ("fade", "whip", "pop", "slide", "zoom", "blur", "punch",
         "wipe-r", "wipe-l", "wipe-u", "wipe-d", "wipe-dg",
         "wipe-c", "wipe-bl", "grow",
         "push", "stack", "chop", "flow", "match", "colour")

BRAND = {"ground": "#1F1E1D", "ink": "#FAF7EF", "accent": "#ED6F5C"}


# ------------------------------------------------------------ أساسيات
def new_doc(name, w=1080, h=1920, fps=30):
    return {
        "schema": SCHEMA, "name": name,
        "w": w, "h": h, "fps": fps, "duration": 0.0,
        "style": dict(BRAND),
        "tracks": [
            {"id": "V1", "kind": "video", "name": "اللقطات", "clips": []},
            {"id": "T1", "kind": "text", "name": "الكابشنز", "clips": []},
            {"id": "A1", "kind": "audio", "name": "الصوت", "clips": []},
        ],
    }


def doc_path(name):
    return EDITS / f"{name}.json"


def load(name):
    f = doc_path(name)
    if not f.exists():
        raise SystemExit(f"مفيش مستند بالاسم ده: {f}")
    return json.loads(f.read_text(encoding="utf-8"))


def save(doc):
    EDITS.mkdir(exist_ok=True)
    f = doc_path(doc["name"])
    if f.exists():                                   # نسخة احتياطية قبل أي كتابة
        (EDITS / f"{doc['name']}.backup.json").write_text(
            f.read_text(encoding="utf-8"), encoding="utf-8")
    doc["duration"] = round(doc_end(doc), 3)
    f.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                 encoding="utf-8")
    return f


def doc_end(doc):
    end = 0.0
    for tr in doc["tracks"]:
        for c in tr["clips"]:
            end = max(end, float(c["t"]) + float(c["dur"]))
    return end


def clips_at(doc, t, kind=None):
    """كل الكليبات الشغّالة عند لحظة معيّنة."""
    out = []
    for tr in doc["tracks"]:
        if kind and tr["kind"] != kind:
            continue
        for c in tr["clips"]:
            if float(c["t"]) <= t < float(c["t"]) + float(c["dur"]):
                out.append((tr, c))
    return out


def resolve_media(src):
    """مسار نسبي أو مطلق ← مسار حقيقي."""
    p = pathlib.Path(src)
    if p.is_absolute():
        return p if p.exists() else None
    for root in MEDIA_ROOTS:
        q = (root / src)
        if q.exists():
            return q.resolve()
    return None


# ------------------------------------------------------------ الفحص
# عناصر الواجهة اللي الملصق ممكن يرسمها بنفسه — `README-TIMELINE.md`
UI_PARTS = ("chip", "note", "ring", "list", "vs", "bar", "callout",
            "quran")


def check(doc):
    """بيرجّع ليستة مشاكل. فاضية = سليم."""
    bad = []
    if doc.get("schema") != SCHEMA:
        bad.append(f"schema مش متوقّع: {doc.get('schema')}")
    ids = set()
    for tr in doc.get("tracks", []):
        if tr.get("kind") not in KINDS:
            bad.append(f"تراك {tr.get('id')}: نوع غريب {tr.get('kind')!r}")
        prev_end, prev_id = -1.0, None
        for c in sorted(tr.get("clips", []), key=lambda x: float(x["t"])):
            cid = c.get("id")
            if cid in ids:
                bad.append(f"رقم كليب متكرّر: {cid}")
            ids.add(cid)
            t, dur = float(c["t"]), float(c["dur"])
            if dur <= 0:
                bad.append(f"{cid}: الطول لازم يبقى أكبر من صفر")
            if t < 0:
                bad.append(f"{cid}: بداية سالبة")
            if t < prev_end - 1e-6:
                # `tr["id"]` كان بيرمي KeyError على تراك من غير رقم،
                # فالفحص كان بيكسر بدل ما يقول التداخل اللي لقاه
                nm = tr.get("name") or tr.get("id") or tr.get("kind")
                bad.append(f"{cid} متداخل مع {prev_id} على نفس التراك {nm}")
            prev_end, prev_id = t + dur, cid
            if c.get("fit") and c["fit"] not in FIT:
                bad.append(f"{cid}: fit مش معروف {c['fit']!r}")
            if c.get("ratio") and c["ratio"] not in RATIOS:
                bad.append(f"{cid}: نسبة مش معروفة {c['ratio']!r}")
            if c.get("trans") and c["trans"] not in TRANS:
                bad.append(f"{cid}: انتقال مش معروف {c['trans']!r}")
            if c.get("zoom") is not None and not 0.05 <= float(c["zoom"]) <= 12:
                bad.append(f"{cid}: زووم غريب {c['zoom']}")
            cr = c.get("crop") or {}
            for side in ("l", "r", "t", "b"):
                v = float(cr.get(side) or 0)
                if not 0 <= v <= 0.9:
                    bad.append(f"{cid}: قص غريب {side}={v}")
            if float(cr.get("l") or 0) + float(cr.get("r") or 0) > 0.9:
                bad.append(f"{cid}: القص الأفقي ماسح الكادر")
            if float(cr.get("t") or 0) + float(cr.get("b") or 0) > 0.9:
                bad.append(f"{cid}: القص الرأسي ماسح الكادر")
            for i, k in enumerate(c.get("camk") or []):
                if not isinstance(k, dict) or "t" not in k:
                    bad.append(f"{cid}: نقطة كاميرا {i} مش سليمة")
                    continue
                # سماحية فريم: اللقطة بتتكتب مقرّبة لرقمين عشريين
                # والنقطة بالرقم الكامل، فـ١.٠٩٣٣ على لقطة ١.٠٩
                # كان بيوقّف الرندر — وده تقريب مش خطأ.
                tol = 1.0 / float(doc.get("fps") or 30)
                if float(k["t"]) < -tol or float(k["t"]) > dur + tol:
                    bad.append(f"{cid}: نقطة كاميرا عند {k['t']}ث برّه الكليب")
                if not 0.05 <= float(k.get("zoom", 1)) <= 12:
                    bad.append(f"{cid}: زووم غريب في نقطة الكاميرا {k.get('zoom')}")
            src = c.get("src")
            if src and resolve_media(src) is None:
                bad.append(f"{cid}: مش لاقي الملف {src}")
            if tr["kind"] == "text" and not str(c.get("text", "")).strip():
                bad.append(f"{cid}: كليب نص فاضي")
            # عناصر الواجهة بترسم نفسها — مالهاش صورة ولا إيموچي.
            # الفحص كان بيرفضها وهي شغّالة في المحرّك، فكل مونتاج
            # فيه إشعار أو عدّاد أو قايمة كان بيتمنع من الحفظ.
            q = c.get("quran")
            if q and not (isinstance(q, dict) and q.get("words")
                          and q.get("plays") and "to" in q):
                bad.append(f"{cid}: كارت القرآن ناقص كلماته أو توقيتها — "
                           "اعمله من قسم القرآن")
            if tr["kind"] == "sticker" and not (
                    c.get("src") or str(c.get("emoji", "")).strip()
                    or any(c.get(k) for k in UI_PARTS)):
                bad.append(f"{cid}: ملصق من غير صورة ولا إيموچي ولا عنصر واجهة")
    return bad


_DUR = {}
TIMED = (".mp4", ".mov", ".webm", ".mkv", ".m4v",
         ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus")


def media_duration(path):
    """طول ملف فيديو أو صوت بالثواني. صفر لو مش عارف."""
    key = str(path)
    if key in _DUR:
        return _DUR[key]
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration", "-of", "default=nw=1:nk=1", key],
                       capture_output=True, text=True)
    try:
        d = float(r.stdout.strip())
    except ValueError:
        d = 0.0
    _DUR[key] = d
    return d


_CODEC = {}


def video_codec(path):
    """اسم كودك الفيديو، أو "" لو ما عرفناش.

    متخزّنة بالمسار ووقت التعديل والحجم. من غير التخزين دي كانت
    `warn()` بتنادي ffprobe **لكل لقطة فيديو في كل حفظة** — وكل
    لمسة سلايدر حفظة. على ريل فيه ٢٥ لقطة ده ٢٥ عملية، وكل واحدة
    بتفتح نافذة كومند لو الأداة شغّالة بـ`pythonw`.
    وقت التعديل في المفتاح عشان `convert.py` لما يبدّل الملف
    القراية تتعاد — وإلا التنبيه بيفضل يقول HEVC بعد ما اتحوّل.
    """
    try:
        st = pathlib.Path(path).stat()
        key = (str(path), st.st_mtime_ns, st.st_size)
    except OSError:
        key = (str(path), 0, 0)
    if key in _CODEC:
        return _CODEC[key]
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_name", "-of", "csv=p=0",
             str(path)],
            capture_output=True, text=True, timeout=20)
        line = (r.stdout or "").strip().splitlines()[0]
        out = line.split(",")[0].strip().lower()
    except Exception:
        out = ""
    _CODEC[key] = out
    return out


def warn(doc):
    """تنبيهات مش أخطاء: المستند بيترندر بس الناتج مش اللي متوقّع.

    أهمها اللقطة الأطول من مادتها — بتترندر تجميد على آخر فريم
    من غير ما حد ياخد باله، عشان المحرّك بيسحب لوقت مش موجود.
    """
    out = []
    H2 = int(doc.get("h") or 1920)
    W2 = int(doc.get("w") or 1080)
    # نفس مصدر `look.py`: المستند يقدر يغيّر المنطقة الآمنة
    SB = float((doc.get("safe") or {}).get("b") or 420)
    for tr in doc.get("tracks", []):
        for c in sorted(tr.get("clips", []), key=lambda x: float(x["t"])):
            # الكارت الطاير: قاعه لازم يفضل فوق المنطقة اللي واجهة
            # إنستجرام بتغطّيها. في الريفرنس اللي اتقيس منه الكارت
            # قاعه عند ١٧٠٠ — جوه المحظور. ما نكررش الغلطة.
            if str(c.get("fit") or "") == "pip":
                pp = c.get("pip") or {}
                ph = float(pp.get("h", 0.52)) * H2
                bot = float(pp.get("y", 0.42)) * H2 + ph / 2
                if bot > H2 - SB:
                    out.append(f"{c.get('id')}: قاع الكارت {bot:.0f} "
                               f"والحد {H2 - SB:.0f} — واجهة إنستجرام "
                               f"بتغطّيه. نزّل `pip.y` أو `pip.h`")
                pw = float(pp.get("w", 0.64)) * W2
                if pw > W2 * 0.96:
                    out.append(f"{c.get('id')}: الكارت عرضه {pw:.0f} من "
                               f"{W2} — ده مش كارت، ده الكادر")
            src = c.get("src")
            if not src or not str(src).lower().endswith(TIMED):
                continue
            path = resolve_media(src)
            if path is None:
                continue                      # الملف الناقص خطأ في check
            # HEVC: كروم بتاع الأداة بيعرضه (كودك النظام) ومحرّك
            # الرندر لأ — فاللقطة بتطلع سودا من غير أي رسالة.
            # لقيناها بعد رندر كامل، فالفحص بقى بيقولها قبله.
            # VP9 و AV1 كروم بيفكّهم عادي — و`cutout.py` نفسه
            # بيطلّع VP9. المشكلة في HEVC والكودكات الاحترافية بس.
            if video_codec(path) in ("hevc", "h265", "prores", "dnxhd"):
                out.append(
                    f"{c.get('id')}: {pathlib.Path(src).name} كودك "
                    f"{video_codec(path)} — هيطلع أسود في الرندر. "
                    f"حوّله: python convert.py \"{src}\" mp4")

            have = media_duration(path)
            if have <= 0:
                continue
            start = float(c.get("in") or 0)
            need = start + float(c["dur"])
            gap = need - have
            if start >= have - 1e-6:
                out.append(f"{c.get('id')}: بداية القص {start:.2f}ث بعد "
                           f"آخر المادة ({have:.2f}ث) — اللقطة هتطلع مجمّدة")
            elif gap > 0.05:
                out.append(f"{c.get('id')}: أطول من مادته بـ{gap:.2f}ث — "
                           f"آخر {gap:.2f}ث هتتجمّد على فريم واحد "
                           f"(المادة {have:.2f}ث · محتاج {need:.2f}ث)")
    return out


# ------------------------------------------------------------ الرندر
def _opens(path, kind):
    """بيفك فريم واحد (أو حتة صوت). الهيدر السليم مش دليل كفاية.

    `framemd5` بيكتب سطر من غير `#` لكل فريم اتفك فعلا. لو الفحص
    نفسه علّق أو ffmpeg مش موجود بنقول «سليم» — ما نوقفش تصدير
    على شك."""
    try:
        r = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-map", f"0:{kind}:0",
             f"-frames:{kind}", "1", "-f", "framemd5", "-"],
            capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return True
    if any(x.strip() and not x.startswith(b"#")
           for x in r.stdout.splitlines()):
        return True
    if pathlib.Path(path).suffix.lower() not in IMG_EXT:
        return False
    # صور ffmpeg مابيفكهاش وكروم بيعرضها (WebP متحرك مثلا)
    try:
        from PIL import Image
        with Image.open(path) as im:
            im.load()
        return True
    except ImportError:
        return True
    except Exception:
        return False


def broken(doc):
    """ملفات موجودة بس مابتتفتحش — أخطاء بتوقف التصدير قبل ما يبدأ.

    من غيره المحرّك كان بيستنى مهلة السحب في **كل فريم** لفيديو
    عمره ما هيتحمّل: دقايق من غير رسالة، والناتج أسود. مش في
    `check()` لأن دي بترفض الحفظ كمان وبتتنادى في كل حفظة."""
    use = {}
    for tr in doc.get("tracks", []):
        kind = "a" if tr.get("kind") == "audio" else "v"
        for c in tr.get("clips", []):
            path = resolve_media(c["src"]) if c.get("src") else None
            if path is None:
                continue
            if kind == "v" and path.suffix.lower() not in VID_EXT | IMG_EXT:
                continue                  # SVG وأي حاجة مانعرفش نحكم عليها
            use.setdefault((path, kind), []).append(float(c.get("t") or 0))
    if not use:
        return []
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        ok = list(ex.map(lambda k: _opens(*k), use))
    out = []
    for ((path, kind), ts), good in zip(use.items(), ok):
        if good:
            continue
        at = "، ".join(f"{t:.1f}ث" for t in sorted(ts)[:4])
        what = ("الصوت" if kind == "a" else
                "الصورة" if path.suffix.lower() in IMG_EXT else "الفيديو")
        out.append(f"{path.name} (عند {at}): مش قادر أفتح {what} — "
                   f"الملف تالف أو ناقص. ضيفه تاني أو امسح الكليب.")
    return out


def render(name, out=None, fps=None, quiet=False):
    """بيرسم كل فريم في كروم من نفس المحرّك اللي الواجهة بتعرضه."""
    doc = load(name)
    bad = check(doc) or broken(doc)
    if bad:
        for b in bad:
            print("  ✗", b)
        raise SystemExit("المستند فيه مشاكل — اتصلّحت الأول.")
    if not quiet:
        for w in warn(doc):
            print("  ⚠", w)
        for w in look_warn(doc):
            print("  ⚠", w)

    fps = fps or doc["fps"]
    total = doc_end(doc)
    if total <= 0:
        raise SystemExit("المستند فاضي — مفيش حاجة ترندر.")

    work = HERE / "_work" / f"edit_{name}"
    frames = work / "frames"
    if frames.exists():
        import shutil
        shutil.rmtree(frames)
    frames.mkdir(parents=True)

    from playwright.sync_api import sync_playwright
    engine = (HERE / "ui" / "engine.html").resolve().as_uri()
    n = int(round(total * fps))
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": doc["w"], "height": doc["h"]},
                         device_scale_factor=1)
        pg.goto(engine)
        pg.wait_for_function("window.VW && window.VW.ready === true", timeout=20000)
        said = []

        def _say(nm):
            if not quiet and not said:
                print("   بيجهّز اللقطات للرندر…", flush=True)
                said.append(1)

        pg.evaluate("doc => window.VW.load(doc)",
                    _absolutise(doc, proxy=True, say=_say))
        pg.wait_for_timeout(500)
        for i in range(n):
            # لازم نستنى الفيديو يوصل للفريم المطلوب قبل الصورة.
            # `currentTime = x` بيرجع على طول والفك بيحصل بعدين،
            # فمن غير الانتظار الصورة بتتاخد من الفريم اللي قبله.
            pg.evaluate("t => window.VW.render(t)", i / fps)
            pg.screenshot(path=str(frames / f"f{i:05d}.jpg"),
                          type="jpeg", quality=93)
            # كل ١٥٠ فريم يعني خبر كل ٥ ثواني على ٣٠ فريم —
            # شريط التقدّم كان بيقف مكانه والمستخدم يفتكره علّق.
            # ١٠ فريمات ≈ ثانيتين، والسطر رخيص.
            if not quiet and (i % 10 == 0 or i == n - 1):
                print(f"   {i + 1}/{n}", flush=True)
        br.close()

    out = pathlib.Path(out) if out else (HERE / "edits" / f"{name}.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    if not quiet:
        print("   بيجمّع الفريمات والصوت في ملف واحد…", flush=True)
    _mux(doc, frames, fps, out)
    if out.stat().st_size < 10000:
        raise SystemExit("الرندر طلّع ملف فاضي — ffmpeg وقع.")
    return out


def frame_at(name, t, out=None):
    """فريم واحد من **محرّك الرندر** نفسه — مش من المعاينة.

    المعاينة في الواجهة كروم تاني بإعدادات تانية: ملف HEVC بيبان
    فيها وبيترندر أسود. فأي قياس لازم يتاخد من هنا.

    `proxy=False`: البروكسي بيفيد لما تسحب فريم ورا فريم، وعمل
    نسخة كاملة عشان صورة واحدة ضياع ١٢ ثانية.
    """
    doc = load(name)
    bad = check(doc)
    if bad:
        raise SystemExit("المستند فيه مشاكل: " + bad[0])
    out = pathlib.Path(out) if out else (
        HERE / "_work" / f"edit_{name}" / "peek.jpg")
    out.parent.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright
    engine = (HERE / "ui" / "engine.html").resolve().as_uri()
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": doc["w"], "height": doc["h"]},
                         device_scale_factor=1)
        pg.goto(engine)
        pg.wait_for_function("window.VW && window.VW.ready === true",
                             timeout=20000)
        pg.evaluate("doc => window.VW.load(doc)", _absolutise(doc))
        pg.wait_for_timeout(400)
        pg.evaluate("t => window.VW.render(t)", float(t))
        pg.screenshot(path=str(out), type="jpeg", quality=95)
        br.close()
    # ffmpeg بيعمل ملف صفر بايت وقت الفشل — نفس الحكاية هنا
    if not (out.exists() and out.stat().st_size > 1000):
        raise SystemExit("ما قدرناش نطلّع الفريم")
    return out


VID_EXT = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".mpg"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
PROXY = HERE / "_work" / "proxy"


def _proxy(path, say=None):
    """نسخة من اللقطة كل فريم فيها مفتاح.

    محرّك الرندر بيسحب الفيديو فريم فريم. الملف العادي مفاتيحه
    كل ٢٥٠ فريم، فكل سحبة بتفك من أول المفتاح — قِسناها **٣٠٣
    ملي للفريم**. في نسخة كل فريم فيها مفتاح بقت **١٧ ملي**:
    أسرع ١٨ مرة، والرندر كله من ٣٤٨ث لـ٩٦ث.

    وبما إنها بتتعاد ترميز لـH.264 ٨ بت، ملفات HEVC ١٠ بت
    (اللي كانت بتترندر **سودا** من غير أي رسالة) بتتصلّح هنا
    كمان من غير ما حد يعمل حاجة.

    الملف أكبر ٣ مرات تقريبًا بس في `_work/` وبيتعاد استخدامه.
    لو الترميز فشل بنرجّع None والرندر بيكمّل بالأصل.
    """
    if path.suffix.lower() not in VID_EXT:
        return None
    PROXY.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()[:16]
    dst = PROXY / (key + ".mp4")
    try:
        if (dst.exists() and dst.stat().st_size > 10000
                and dst.stat().st_mtime >= path.stat().st_mtime):
            return dst
    except OSError:
        pass
    if say:
        say(path.name)
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(path),
         "-map", "0:v:0", "-c:v", "libx264", "-crf", "16",
         "-preset", "ultrafast", "-g", "1", "-pix_fmt", "yuv420p",
         "-an", str(dst)], capture_output=True)
    # ffmpeg بيعمل ملف صفر بايت وقت الفشل — الوجود مش دليل نجاح
    if r.returncode or not dst.exists() or dst.stat().st_size < 10000:
        dst.unlink(missing_ok=True)
        return None
    return dst


def _absolutise(doc, proxy=False, say=None):
    """المسارات تبقى file:// عشان كروم يقراها.

    `proxy=True` بيبدّل لقطات الفيديو بنسخ كل فريم فيها مفتاح —
    الرندر بيبقى أسرع ٣.٦ مرة. شوف `_proxy`."""
    d = json.loads(json.dumps(doc, ensure_ascii=False))
    seen = {}
    for tr in d["tracks"]:
        for c in tr["clips"]:
            if c.get("src"):
                m = resolve_media(c["src"])
                if m:
                    # الصوت بيتقرا من الأصل وقت الدمج —
                    # البروكسي للصورة بس
                    if proxy and tr.get("kind") == "video":
                        k = str(m.resolve())
                        if k not in seen:
                            seen[k] = _proxy(m, say)
                        m = seen[k] or m
                    c["_url"] = m.as_uri()
            # صورة «بعد» في مكوّن قبل-وبعد
            if c.get("src2"):
                m2 = resolve_media(c["src2"])
                if m2:
                    c["_url2"] = m2.as_uri()
            # أيقونة الإشعار
            nt = c.get("note")
            ic = nt.get("icon") if isinstance(nt, dict) else None
            if ic:
                m3 = resolve_media(ic)
                if m3:
                    nt["_icon"] = m3.as_uri()
    return d


def _mux(doc, frames, fps, out):
    """الفريمات + تراكات الصوت ← MP4."""
    audio = [(tr, c) for tr in doc["tracks"] if tr["kind"] == "audio"
             for c in tr["clips"] if resolve_media(c.get("src", ""))]
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-framerate", str(fps), "-i", str(frames / "f%05d.jpg")]
    for _, c in audio:
        cmd += ["-i", str(resolve_media(c["src"]))]

    if audio:
        parts, labels = [], []
        for i, (_, c) in enumerate(audio, start=1):
            delay = int(float(c["t"]) * 1000)
            gain = float(c.get("gain", 1.0))
            # لازم end كمان. من غيرها كل قطعة بتشتغل من بدايتها
            # **لآخر الملف**، فتراك فيه أكتر من قطعة بيطلع نسخ
            # متخلطة فوق بعض. ما كانش بيبان لأن كل مونتاج كان
            # عنده قطعة صوت واحدة طولها الريل كله.
            a_in = float(c.get("in", 0))
            a_end = a_in + float(c.get("dur", 0))
            parts.append(f"[{i}:a]atrim=start={a_in:.3f}:end={a_end:.3f},"
                         f"asetpts=PTS-STARTPTS,"
                         f"adelay={delay}|{delay},volume={gain:.3f}[a{i}]")
            labels.append(f"[a{i}]")
        parts.append("".join(labels) +
                     f"amix=inputs={len(labels)}:duration=longest:normalize=0,"
                     f"loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
        cmd += ["-filter_complex", ";".join(parts), "-map", "0:v:0",
                "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-ar", "44100"]
    else:
        cmd += ["-map", "0:v:0", "-an"]

    cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "18",
            "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.0",
            "-movflags", "+faststart", "-t", f"{doc_end(doc):.3f}", str(out)]
    subprocess.run(cmd, check=True)


# ------------------------------------------------------------ CLI
def look_warn(doc):
    """تنبيهات الشكل من `look.py`: القراية والحركة والمساحة.

    `check` بيفحص هندسة المستند و`warn` بيمسك مفاجأتين في الرندر.
    الاتنين ما بيشوفوش **اللي هيطلع على الشاشة** — وده كان أكبر
    مصدر رندرات ضايعة: كلمة حمرا على زرار أحمر في `ريل-مكتبة`
    طلعت مش مقرويّة خالص، وما حدش قال.

    الاستيراد جوه الدالة عشان `numpy` و`PIL` ما يتحمّلوش في كل
    رندر وكل `--list`.
    """
    # `python -I` بيشيل مجلد السكربت من `sys.path`، فـ`import look`
    # العادي بيرمي ModuleNotFoundError — والأداة كلها بتتنادى بـ`-I`.
    try:
        import importlib.util as _iu
        sp = _iu.spec_from_file_location("look", HERE / "look.py")
        look = _iu.module_from_spec(sp)
        sp.loader.exec_module(look)
    except Exception as e:
        return [f"فحص القراية مش شغّال: {type(e).__name__}: {e}"]
    out = []
    jobs = ((look.contrast, "القراية", True),
            (look.still, "الحركة", True),
            (look.space, "المساحة", False))
    for fn, nm, needs_media in jobs:
        try:
            out += fn(doc, resolve_media) if needs_media else fn(doc)
        except Exception as e:                   # ما يوقّفش الفحص
            out.append(f"فحص {nm} وقع: {type(e).__name__}: {e}")
    return out


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return
    cmd = a[0]

    if cmd == "--list":
        EDITS.mkdir(exist_ok=True)
        fs = [f for f in sorted(EDITS.glob("*.json"))
              if not f.name.endswith((".backup.json", ".deleted.json"))]
        if not fs:
            print("مفيش مستندات لسه.")
        for f in fs:
            d = json.loads(f.read_text(encoding="utf-8"))
            nclips = sum(len(t["clips"]) for t in d["tracks"])
            print(f"  {d['name']:28} {d.get('duration', 0):>6.1f}ث  {nclips} كليب")
        return

    if len(a) < 2:
        raise SystemExit("ناقص اسم المستند.")
    name = a[1]

    if cmd == "--new":
        f = save(new_doc(name))
        print("اتعمل:", f)
    elif cmd == "--check":
        doc = load(name)
        bad = check(doc) + broken(doc)
        for w in warn(doc):
            print("  ⚠", w)
        for w in look_warn(doc):
            print("  ⚠", w)
        if not bad:
            print("سليم ✓")
        else:
            for b in bad:
                print("  ✗", b)
            sys.exit(1)
    elif cmd == "--notes":
        # الكومنتات والطلبات اللي المستخدم كتبها بالكليك اليمين على
        # الكليب. من غير القراية دي، «طلب للـAI» مجرد صندوق نص.
        doc = load(name)
        n = 0
        for tr in doc.get("tracks") or []:
            for c in tr.get("clips") or []:
                if not (c.get("cmt") or c.get("ask")):
                    continue
                n += 1
                lab = (c.get("text") or c.get("emoji")
                       or str(c.get("src") or "").replace("\\", "/")
                       .split("/")[-1] or c.get("id"))
                print(f"\n  {tr.get('id')} · {c.get('id')} · "
                      f"{float(c.get('t') or 0):.2f}ث  {str(lab)[:40]}")
                if c.get("cmt"):
                    print(f"      ◆ {c['cmt']}")
                if c.get("ask"):
                    print(f"      ✦ {c['ask']}")
        print(f"\n{n} كليب عليه كلام" if n else "مفيش كومنتات")
    elif cmd == "--look":
        ws = look_warn(load(name))
        for w in ws:
            print("  ⚠", w)
        print("الشكل سليم ✓" if not ws else f"{len(ws)} تنبيه شكل")
    elif cmd == "--render":
        # `--fps` و`--out` كانوا باراميترات في `render()` من غير
        # أي طريق يوصلهم من برّه، فلوحة التصدير مكانش ليها
        # حتة تتكلم منها.
        fps = None
        out_to = None
        rest = sys.argv[3:]
        for i, a in enumerate(rest):
            if a == "--fps" and i + 1 < len(rest):
                fps = int(float(rest[i + 1]))
            elif a == "--out" and i + 1 < len(rest):
                out_to = rest[i + 1]
        out = render(name, out=out_to, fps=fps)
        mb = out.stat().st_size / 1e6
        print(f"خلص: {out}  ({mb:.1f} ميجا)")
    else:
        raise SystemExit(f"أمر مش معروف: {cmd}")


if __name__ == "__main__":
    main()
