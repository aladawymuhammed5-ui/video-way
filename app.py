"""
app.py — واجهة محلية لأداة الريلز.

    python app.py

بيقوم سيرفر على http://localhost:8760 ويفتح المتصفح.
المكتبة القياسية بس — مفيش أي تسطيب.

    python app.py --selftest     يفحص نفسه ويقفل
    python app.py --no-open      من غير ما يفتح المتصفح
"""

import array
import hashlib
import io
import base64
import json
import mimetypes
import os
import pathlib
import re
import secrets
import socket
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
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# pythonw بيشغّل من غير كونسول، فـsys.stdout بيبقى None وأي print بترمي.
# بنوجّه الطبع لملف سجل في الحالة دي.
if sys.stdout is None or sys.stderr is None:
    _log = open(pathlib.Path(__file__).parent / "_server.log", "a",
                encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = _log
else:
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

HERE = pathlib.Path(__file__).parent.resolve()
UI = HERE / "ui"
PORT = 8760

# بصمة التشغيل الحالي. بتتغيّر مع كل مرة السيرفر يقوم فيها، والواجهة
# بتستعمل دي عشان الافتتاحية تتعرض **مرة واحدة في كل تشغيل**: الريفرش
# والتنقل بين الشاشات مابيغيّروهاش، وإعادة التشغيل بتغيّرها.
# (`ui_version()` بصمة محتوى الملفات، فمابتتغيّرش مع إعادة التشغيل —
#  فمش صالحة للغرض ده.)
BOOT = secrets.token_hex(8)


def new_boot():
    """بصمة تشغيل جديدة. في دالة لوحدها مش جوه المعالج، لأن `global`
    بعد ما الاسم يتقري في نفس الدالة = SyntaxError — و`ast.parse`
    مابتمسكهاش، `compile()` هي اللي بتمسكها."""
    global BOOT
    BOOT = secrets.token_hex(8)
    return BOOT

# ملفات مسموح نقراها عن طريق /file — أي حاجة برّه دي بتترفض
SERVE_ROOTS = [HERE / "assets", HERE / "templates", HERE / "_thumbs",
               HERE / "edits", HERE / "_strips",
               HERE / "_drops", HERE / "_shots", HERE / "_review",
               HERE / "_room"]

# الملفات اللي بتتسحب على التايم لاين بتتحفظ هنا
DROPS = HERE / "_drops"
EDITS_DIR = HERE / "edits"

# مجلدات الميديا اللي المونتاج بيسحب منها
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


MEDIA_ROOTS = _media_roots([])

JOBS = {}           # job_id -> dict
# العملية نفسها بتتحفظ برّه JOBS، لأن JOBS بيتبعت JSON للواجهة
JOB_PROC = {}       # job_id -> Popen
JOB_LOCK = threading.Lock()

# ---------------------------------------------------- الوصول من الشبكة
# --lan بيخلي السيرفر يسمع على الشبكة كلها بدل الجهاز ده بس.
# ساعتها أي طلب من برّه الجهاز لازم يجيب مفتاح — عشان /file بيقدر
# يوصل لمجلدات الميديا، فمن غير مفتاح أي حد على نفس الواي فاي يقراها.
LAN = "--lan" in sys.argv
KEY_FILE = HERE / "_lan_key.txt"
COOKIE = "vwkey"
WHO = {}            # اسم -> (اسم المستند، آخر وقت ظهر فيه)
WHO_LOCK = threading.Lock()


def lan_key():
    """مفتاح الدخول — بيتولد مرة واحدة ويفضل في _lan_key.txt."""
    if KEY_FILE.exists():
        k = KEY_FILE.read_text(encoding="utf-8").strip()
        if k:
            return k
    k = secrets.token_urlsafe(9)
    KEY_FILE.write_text(k + "\n", encoding="utf-8")
    return k


def lan_ip():
    """عنوان الجهاز على الشبكة المحلية — من غير ما نبعت أي حاجة."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))     # بيسأل جدول الراوتنج بس
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


# ------------------------------------------------------------------ أدوات
def cfg_path():
    return HERE / "reels.json"


def load_cfg():
    return json.loads(cfg_path().read_text(encoding="utf-8"))


def out_dir():
    try:
        return pathlib.Path(load_cfg().get("out", HERE / "out"))
    except Exception:
        return HERE / "out"


def polish_path():
    return HERE / "polish.json"


def load_polish():
    return json.loads(polish_path().read_text(encoding="utf-8"))


def pick_file(kind="video"):
    """فاتح نافذة اختيار ملف ويندوز الحقيقية — أرحم من كتابة المسار بالإيد."""
    import tkinter as tk
    from tkinter import filedialog
    r = tk.Tk()
    r.withdraw()
    r.attributes("-topmost", True)
    if kind == "save":
        f = filedialog.asksaveasfilename(
            defaultextension=".mp4",
            filetypes=[("فيديو", "*.mp4"), ("الكل", "*.*")])
    else:
        types = {
            "image": [("صور", "*.jpg *.jpeg *.png *.webp"), ("الكل", "*.*")],
            "audio": [("صوت", "*.mp3 *.wav *.m4a *.aac *.ogg"), ("الكل", "*.*")],
            "media": [("ميديا", "*.mp4 *.mov *.mkv *.webm *.jpg *.jpeg *.png *.webp"),
                      ("الكل", "*.*")],
        }.get(kind, [("فيديو", "*.mp4 *.mov *.mkv *.webm"), ("الكل", "*.*")])
        f = filedialog.askopenfilename(filetypes=types)
    r.destroy()
    return f or ""


def presets():
    d = HERE / "templates" / "presets"
    if not d.exists():
        return []
    items = []
    for f in sorted(d.glob("*.json")):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            j = {}
        prev = None
        for ext in (".jpg", ".png", ".webp"):
            cand = HERE / "templates" / "previews" / f"{f.stem}{ext}"
            if cand.exists():
                prev = cand
                break
        items.append({
            "id": f.stem,
            "name": j.get("name_ar") or j.get("name") or f.stem,
            "preview": f"/file?p={urllib.parse.quote(str(prev))}" if prev else None,
        })
    return items


# ------------------------------------------------------- مستندات المونتاج
def edit_mod():
    """edit.py بيتحمّل عند الطلب — الواجهة بتشتغل من غيره لو مش موجود."""
    import importlib
    sys.path.insert(0, str(HERE))
    return importlib.import_module("edit")


def flow_mod():
    """flow.py بيتحمّل عند الطلب — زي edit_mod بالظبط."""
    import importlib
    sys.path.insert(0, str(HERE))
    return importlib.import_module("flow")


def space_mod():
    """space.py بيتحمّل عند الطلب — زي edit_mod بالظبط."""
    import importlib
    sys.path.insert(0, str(HERE))
    return importlib.import_module("space")


def quran_mod():
    """quran.py بيتحمّل عند الطلب — زي edit_mod بالظبط."""
    import importlib
    sys.path.insert(0, str(HERE))
    return importlib.import_module("quran")


def cmp_mod():
    """compare.py بيتحمّل عند الطلب — زي edit_mod بالظبط."""
    import importlib
    sys.path.insert(0, str(HERE))
    return importlib.import_module("compare")


def edits_list():
    d = HERE / "edits"
    d.mkdir(exist_ok=True)
    out = []
    for f in sorted(d.glob("*.json")):
        if f.name.endswith((".backup.json", ".deleted.json")):
            continue
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        # أول لقطة فيها مادة — شاشة المشاريع بتطلّع منها صورة
        # الكارت. الحقل ده إضافة: اللي بيقرا الليستة القديمة
        # (قايمة البار) بيتجاهله.
        first = ""
        for t in j.get("tracks", []):
            if t.get("kind") != "video":
                continue
            for c in sorted(t.get("clips", []), key=lambda x: x.get("t", 0)):
                if c.get("src"):
                    first = c["src"]
                    break
            if first:
                break
        mp4 = f.with_suffix(".mp4")
        out.append({"name": j.get("name", f.stem),
                    "duration": j.get("duration", 0),
                    "clips": sum(len(t.get("clips", [])) for t in j.get("tracks", [])),
                    "tracks": len(j.get("tracks", [])),
                    "mtime": int(f.stat().st_mtime),
                    "first": first,
                    "exported": mp4.exists()})
    # الأحدث الأول — شاشة المشاريع بتعرض «كمّل على اللي سبته»
    out.sort(key=lambda d: -d["mtime"])
    return out


def edit_for_ui(name):
    """المستند + روابط ميديا تعدّي من السيرفر المحلي (مش file://)."""
    E = edit_mod()
    doc = E.load(name)
    for tr in doc["tracks"]:
        for c in tr["clips"]:
            if c.get("src"):
                m = E.resolve_media(c["src"])
                if m:
                    c["_url"] = "/file?p=" + urllib.parse.quote(str(m))
    return doc


def filmstrip(src, count=10):
    """شريط صور مصغّرة لكليب — زي اللي في أي برنامج مونتاج. بيتخزّن."""
    E = edit_mod()
    m = E.resolve_media(src)
    if not m:
        return []
    sd = HERE / "_strips"
    sd.mkdir(exist_ok=True)
    key = hashlib.sha1(f"{m}|{m.stat().st_mtime_ns}|{count}".encode()).hexdigest()[:16]
    outs = [sd / f"{key}_{i}.jpg" for i in range(count)]
    if not all(o.exists() for o in outs):
        if m.suffix.lower() in (".mp4", ".mov", ".webm", ".m4v"):
            dur = media_seconds(m) or 1.0
            for i, o in enumerate(outs):
                t = dur * (i + 0.5) / count
                subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}",
                                "-i", str(m), "-map", "0:v:0", "-frames:v", "1",
                                "-vf", "scale=160:-1", "-y", str(o)])
        else:
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(m),
                            "-vf", "scale=160:-1", "-y", str(outs[0])])
            for o in outs[1:]:
                if outs[0].exists():
                    o.write_bytes(outs[0].read_bytes())
    return ["/file?p=" + urllib.parse.quote(str(o)) for o in outs if o.exists()]


def waveform(src, count=220):
    """قمم الصوت للرسم على الكليب. بتتحسب مرة وبتتخزّن في _strips/."""
    E = edit_mod()
    m = E.resolve_media(src)
    if not m:
        return []
    count = max(20, min(600, int(count)))
    sd = HERE / "_strips"
    sd.mkdir(exist_ok=True)
    key = hashlib.sha1(f"wave|{m}|{m.stat().st_mtime_ns}|{count}".encode()
                       ).hexdigest()[:16]
    cache = sd / f"{key}.json"
    if cache.exists():
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            pass

    # مونو ٨ كيلو، ١٦ بت — كفاية للرسم وسريعة
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(m),
                        "-map", "0:a:0", "-ac", "1", "-ar", "8000",
                        "-f", "s16le", "-"], capture_output=True)
    raw = r.stdout
    if len(raw) < 4:
        return []
    a = array.array("h")
    a.frombytes(raw[:len(raw) // 2 * 2])
    step = max(1, len(a) // count)
    peaks = []
    for i in range(0, len(a), step):
        chunk = a[i:i + step]
        peaks.append(round(max(abs(min(chunk)), abs(max(chunk))) / 32768, 3))
        if len(peaks) >= count:
            break
    top = max(peaks) or 1.0
    peaks = [round(v / top, 3) for v in peaks]        # نطبّع عشان الشكل يبان
    cache.write_text(json.dumps(peaks), encoding="utf-8")
    return peaks


def media_seconds(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                            "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True)
        return float(r.stdout.strip())
    except Exception:
        return None


def probe(src):
    """طول الملف ومقاسه — عشان الكليب الجديد يتحط بالقيم الصح."""
    E = edit_mod()
    m = E.resolve_media(src)
    if not m:
        return {"error": "مش لاقي الملف"}
    # المسارات اللي جوه فولدر الأداة تتخزّن نسبية — المستند يفضل
    # شغّال حتى لو الفولدر اتنقل أو اتفتح على جهاز تاني.
    try:
        rel = m.relative_to(HERE).as_posix()
    except ValueError:
        rel = str(m)
    out = {"src": rel, "kind": "video"}
    if m.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
        out["kind"] = "image"
        # الموبايل بيكتب الصورة أفقي ويحط اتجاهها في EXIF. المتصفح
        # بيقلبها، وffprobe لأ — فلازم نقلب المقاس إحنا كمان، وإلا
        # القص بيتحسب على مقاس مش اللي بيتعرض.
        try:
            from PIL import Image
            with Image.open(m) as im:
                w0, h0 = im.size
                if (im.getexif() or {}).get(274, 1) in (5, 6, 7, 8):
                    w0, h0 = h0, w0
            out["srcW"], out["srcH"] = w0, h0
            out["dur"] = 4.0
            return out
        except Exception:
            pass
    elif m.suffix.lower() in (".mp3", ".wav", ".m4a", ".aac", ".ogg"):
        out["kind"] = "audio"
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height",
             "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(m)],
            capture_output=True, text=True)
        vals = [x for x in r.stdout.split() if x and x != "N/A"]
        nums = [float(x) for x in vals]
        # فيديو الموبايل بيتخزّن أفقي والدوران في الميتاداتا. كروم
        # بيقلبه، فلازم نقلب المقاس هنا كمان وإلا القص يطلع غلط.
        rot = 0
        try:
            rr = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream_side_data=rotation",
                 "-show_entries", "stream_tags=rotate",
                 "-of", "default=nw=1:nk=1", str(m)],
                capture_output=True, text=True)
            for line in rr.stdout.split():
                try:
                    rot = int(float(line))
                    break
                except ValueError:
                    pass
        except Exception:
            rot = 0
        if abs(rot) % 180 == 90 and len(nums) >= 2:
            nums[0], nums[1] = nums[1], nums[0]
        if out["kind"] == "audio":
            out["dur"] = nums[-1] if nums else 5.0
        else:
            if len(nums) >= 2:
                out["srcW"], out["srcH"] = int(nums[0]), int(nums[1])
            out["dur"] = (nums[2] if len(nums) >= 3 else
                          (nums[-1] if out["kind"] == "video" and nums else 4.0))
    except Exception as e:
        out["error"] = str(e)
    if out["kind"] == "image":
        out["dur"] = 4.0
    return out


def thumb_for(mp4: pathlib.Path):
    """يطلّع صورة مصغّرة لأول فريم، ويخزّنها."""
    td = HERE / "_thumbs"
    td.mkdir(exist_ok=True)
    jpg = td / (mp4.stem + ".jpg")
    if jpg.exists() and jpg.stat().st_mtime >= mp4.stat().st_mtime:
        return jpg
    subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", "1", "-i", str(mp4),
         "-map", "0:v:0", "-frames:v", "1", "-vf", "scale=240:-2",
         "-y", str(jpg)],
        capture_output=True)
    return jpg if jpg.exists() else None


def project_files():
    """ملفات المشروع اللي المونتاج يقدر يسحب منها: اللي اترفعت بالسحب،
    والفيديو الخام وصوته، وأي حاجة في فولدر الناتج."""
    E = edit_mod()
    seen, items = set(), []

    def add(f, where):
        try:
            f = pathlib.Path(f).resolve()
        except Exception:
            return
        if not f.is_file() or str(f).lower() in seen:
            return
        ext = f.suffix.lower()
        kind = ("audio" if ext in (".mp3", ".wav", ".m4a", ".aac", ".ogg")
                else "image" if ext in (".jpg", ".jpeg", ".png", ".webp")
                else "video" if ext in (".mp4", ".mov", ".webm", ".m4v")
                else None)
        if not kind:
            return
        seen.add(str(f).lower())
        try:
            rel = f.relative_to(HERE).as_posix()
        except ValueError:
            rel = str(f)
        items.append({"name": f.name, "src": rel, "kind": kind, "where": where,
                      "mb": round(f.stat().st_size / 1048576, 2),
                      "mtime": int(f.stat().st_mtime)})

    for f in sorted(DROPS.glob("*")) if DROPS.exists() else []:
        add(f, "اترفع هنا")

    try:                                    # اللي مكتوب في شاشة فيديو خام
        pj = json.loads(polish_path().read_text(encoding="utf-8"))
        for k in ("in", "input", "src", "video", "audio", "music", "vo"):
            if isinstance(pj.get(k), str):
                add(pj[k], "فيديو خام")
    except Exception:
        pass

    d = out_dir()
    if d.exists():
        for f in sorted(d.glob("*.mp4"), key=lambda x: -x.stat().st_mtime)[:30]:
            add(f, "الناتج")

    items.sort(key=lambda x: -x["mtime"])
    return items


def named_files():
    """الملفات اللي المشروع نفسه شاور عليها بالاسم — دول بس المسموحين
    من برّه المجلدات المعلنة، كل ملف لوحده مش الفولدر اللي حواليه."""
    out = set()
    for f in list(EDITS_DIR.glob("*.json")) if EDITS_DIR.exists() else []:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for tr in d.get("tracks", []):
            for c in tr.get("clips", []):
                if c.get("src"):
                    m = edit_mod().resolve_media(c["src"])
                    if m:
                        out.add(str(pathlib.Path(m).resolve()))
    try:
        pj = json.loads(polish_path().read_text(encoding="utf-8"))
        for k in ("in", "input", "src", "video", "audio", "music", "vo", "out"):
            v = pj.get(k)
            if isinstance(v, str) and v:
                q = pathlib.Path(v)
                if q.exists():
                    out.add(str(q.resolve()))
    except Exception:
        pass
    return out


REVIEW = HERE / "_review"


def _stills_index(name):
    return REVIEW / name / "stills" / "index.json"


def stills_read(name):
    p = _stills_index(name)
    if not p.exists():
        return []
    try:
        rows = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    # الصورة ممكن تكون اتمسحت من برّه — اللقطة من غير صورتها
    # بتوقّع المعرض من غير أي رسالة
    out = []
    for r in rows if isinstance(rows, list) else []:
        f = REVIEW / name / "stills" / (str(r.get("id")) + ".jpg")
        if f.exists():
            out.append(r)
    return out


def stills_write(name, rows):
    p = _stills_index(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    # ملف مؤقت وبعدين استبدال: الفتح بـ"w" بيفضّي الملف قبل أي
    # استثناء، فلو الكتابة وقعت المعرض كله بيروح
    t = p.with_suffix(".json.tmp")
    with io.open(t, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    t.replace(p)


def review_board(path, step=1.5):
    """يقطّع الريل فريمات ويرجّعها بتوقيتها. الفريمات بتتخزّن،
    فالفتحة التانية فورية."""
    mp4 = pathlib.Path(path).resolve()
    if not mp4.exists():
        raise FileNotFoundError(mp4)
    d = REVIEW / mp4.stem
    d.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(mp4)], capture_output=True, text=True)
    dur = float((r.stdout or "0").strip() or 0)
    times, t = [], 0.0
    while t < dur:
        times.append(round(t, 2))
        t += step
    out = []
    for i, tt in enumerate(times):
        jpg = d / ("f%03d.jpg" % i)
        if not (jpg.exists() and jpg.stat().st_size > 0
                and jpg.stat().st_mtime >= mp4.stat().st_mtime):
            subprocess.run(
                ["ffmpeg", "-v", "error", "-ss", str(tt), "-i", str(mp4),
                 "-map", "0:v:0", "-frames:v", "1", "-vf", "scale=360:-2",
                 "-y", str(jpg)],
                capture_output=True)
        if jpg.exists() and jpg.stat().st_size > 0:
            out.append({"i": i, "t": tt,
                        "url": "/file?p=" + urllib.parse.quote(str(jpg))})
    return {"name": mp4.stem, "dur": round(dur, 2), "step": step,
            "frames": out, "notes": review_read(mp4.stem)}


# ------------------------------------------------- غرفة مواد الريل
# كل ريل ليه غرفة جنبه فيها اللي بيتبني منه: البريف، سكرين شوتس
# الستايل اللي عايزينه، الفوتج، الأصول، والمراجعة. دي مجرد فولدرات
# وملفات نص — فالمساعد بيقراها زي ما هي من غير أي API.
#
# أسماء الفولدرات إنجليزي عن قصد: المسار العربي بيكسر فلاتر ffmpeg.
ROOM = HERE / "_room"
SECTIONS = {
    "ref": "ريفرنس — الستايل اللي عايزينه",
    "footage": "فوتج — لقطات وبي-رول",
    "assets": "أصول — لوجوهات وأيقونات",
    "sfx": "مؤثرات صوتية",
}
TEXTS = {"brief": "brief.md", "notes": "notes.md"}


def room_dir(name, make=False):
    nm = (name or "").strip()
    if not nm or "/" in nm or "\\" in nm or nm.startswith("."):
        return None
    d = ROOM / nm
    if make:
        for s in SECTIONS:
            (d / s).mkdir(parents=True, exist_ok=True)
    return d


def room_index(d):
    try:
        return json.loads((d / "index.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def room_read(name):
    d = room_dir(name)
    if d is None:
        return {"error": "اسم مش سليم"}
    idx = room_index(d)
    out = {"name": name, "dir": str(d), "sections": {}}
    for key, label in SECTIONS.items():
        items = []
        sub = d / key
        if sub.is_dir():
            for f in sorted(sub.iterdir()):
                if f.is_file() and not f.name.startswith("."):
                    items.append({"file": f.name, "path": str(f),
                                  "size": f.stat().st_size,
                                  "note": (idx.get(key) or {}).get(f.name, "")})
        out["sections"][key] = {"label": label, "items": items}
    for key, fn in TEXTS.items():
        try:
            out[key] = (d / fn).read_text(encoding="utf-8")
        except Exception:
            out[key] = ""
    return out


def room_write(name, data):
    """نص البريف/المراجعة، وصف ملف، أو مسح ملف."""
    d = room_dir(name, make=True)
    if d is None:
        return {"error": "اسم مش سليم"}
    op = data.get("op")

    if op == "text":
        key = data.get("key")
        if key not in TEXTS:
            return {"error": "قسم مش معروف"}
        # ملف مؤقت وبعدين استبدال — الكتابة المباشرة بتفضّي
        # الملف قبل ما ترمي أي استثناء، فالكلام بيروح
        tmp = d / (TEXTS[key] + ".tmp")
        with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(data.get("value") or "")
        os.replace(tmp, d / TEXTS[key])
        return {"ok": True}

    sec, fn = data.get("sec"), (data.get("file") or "")
    if sec not in SECTIONS or "/" in fn or "\\" in fn or not fn:
        return {"error": "ملف مش سليم"}

    if op == "note":
        idx = room_index(d)
        idx.setdefault(sec, {})[fn] = (data.get("note") or "").strip()
        tmp = d / "index.json.tmp"
        with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(idx, f, ensure_ascii=False, indent=2)
        os.replace(tmp, d / "index.json")
        return {"ok": True}

    if op == "delete":
        (d / sec / fn).unlink(missing_ok=True)
        idx = room_index(d)
        if idx.get(sec, {}).pop(fn, None) is not None:
            tmp = d / "index.json.tmp"
            with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(idx, f, ensure_ascii=False, indent=2)
            os.replace(tmp, d / "index.json")
        return {"ok": True}

    return {"error": "أمر مش معروف"}


def review_read(stem):
    f = REVIEW / stem / "notes.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return []


def review_write(stem, notes):
    """بيحفظ الملاحظات، وكل رسمة بتتحفظ صورة مسطّحة جنبها."""
    d = REVIEW / stem
    d.mkdir(parents=True, exist_ok=True)
    # ملاحظة جاية من غير رسمة: لو ليها رسمة متحفوظة قبل كده
    # بتفضل. من غير ده، حفظ من المونتاج بيمسح رسم البورد.
    was = {round(float(x.get("t") or 0), 2): x.get("mark")
           for x in review_read(stem)}
    keep = []
    for n in notes:
        t = float(n.get("t") or 0)
        item = {"t": round(t, 2), "text": (n.get("text") or "").strip()}
        png = n.get("png") or ""
        if png.startswith("data:image/png;base64,"):
            raw = base64.b64decode(png.split(",", 1)[1])
            f = d / ("mark-%06.2f.png" % t)
            f.write_bytes(raw)
            item["mark"] = str(f)
        if not item.get("mark"):
            m = was.get(item["t"])
            if m and pathlib.Path(m).exists():
                item["mark"] = m
        if item["text"] or item.get("mark"):
            keep.append(item)
    keep.sort(key=lambda x: x["t"])
    tmp = d / "notes.json.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(keep, ensure_ascii=False, indent=1))
    tmp.replace(d / "notes.json")
    return keep


def outputs():
    """كل الفيديوهات اللي الأداة طلّعتها، من المكانين.

    ريلز النص بتروح لـ`out_dir()` (مكان بيتظبط في الإعدادات)،
    والمونتاج بيترندر جنب مستنده في `edits/`. الشاشة كانت
    بتعرض الأول بس — فالمستخدم بيصدّر مونتاج، الرسالة بتقول
    `edits/`، وبعدين يفتح «شوف الفيديوهات» ومايلاقيهوش.
    الاتنين هنا، والأحدث فوق، وكل واحد بيقول جاي منين."""
    items = []
    seen = set()
    for d, src in ((out_dir(), "نص"), (HERE / "edits", "مونتاج")):
        try:
            if not d.exists():
                continue
            for f in d.glob("*.mp4"):
                k = str(f.resolve()).lower()
                if k in seen:          # لو الإعدادات مأشّرة على edits
                    continue
                seen.add(k)
                st = f.stat()
                t = thumb_for(f)
                items.append({
                    "name": f.name,
                    "path": str(f),
                    "from": src,
                    "mb": round(st.st_size / 1048576, 1),
                    "mtime": st.st_mtime,
                    "when": time.strftime("%Y-%m-%d %H:%M",
                                          time.localtime(st.st_mtime)),
                    "thumb": f"/file?p={urllib.parse.quote(str(t))}" if t else None,
                })
        except OSError:
            continue                   # فولدر مش موجود أو مقفول
    items.sort(key=lambda x: -x["mtime"])
    return items


# ------------------------------------------------------------------ الرندر
def ui_version():
    """بصمة ملفات الواجهة. النافذة بتفضل مفتوحة أيام، فلما نحدّث
    الأداة الصفحة بتفضل شغّالة بالكود القديم من غير ما حد ياخد
    باله — والمستخدم بيجرّب إصلاح مش موجود عنده أصلاً.
    البصمة من المحتوى مش من وقت التعديل، عشان إعادة تشغيل
    السيرفر لوحدها ما تقولش «فيه تحديث»."""
    h = hashlib.md5()
    try:
        # rglob مش iterdir: ملفات الواجهة بقى فيها فولدرات (ui/i18n)،
        # و iterdir كانت بتعدّيها — يعني تعديل القاموس مايقولش
        # «الأداة اتحدّثت» والمستخدم يجرّب إصلاح مش موجود عنده.
        for f in sorted(UI.rglob("*")):
            if f.is_file() and f.suffix in (".html", ".js", ".css"):
                h.update(str(f.relative_to(UI)).encode("utf-8"))
                h.update(f.read_bytes())
    except Exception:
        return "?"
    return h.hexdigest()[:12]


def stop_job(jid):
    """بيقفل الشغل. لازم الشجرة كلها: الأدوات بتشغّل ffmpeg ابن ليها،
    وقتل البايثون لوحده بيسيب ffmpeg شغّال وهو اللي بياكل المعالج."""
    with JOB_LOCK:
        job = JOBS.get(jid)
        p = JOB_PROC.get(jid)
    if not job:
        return "مفيش شغل بالرقم ده"
    if job.get("done") or p is None:
        return None
    killed = False
    if sys.platform == "win32":
        r = subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                           capture_output=True)
        killed = (r.returncode == 0)
    if not killed:
        try:
            p.kill()
            killed = True
        except Exception:
            pass
    with JOB_LOCK:
        job["stopped"] = True
        job["lines"].append("— اتوقف —")
    return None


def start_job(kind, target, extra=None):
    if kind == "reels":
        cmd = [sys.executable, "-X", "utf8", "make_reels.py"]
        if target:
            cmd.append(target)
        total_hint = "ريل"
    elif kind == "polish":
        cmd = [sys.executable, "-X", "utf8", "polish_reel.py", "polish.json"]
        total_hint = "فيديو"
    elif kind == "matte":
        cmd = [sys.executable, "-X", "utf8", "matte.py", "polish.json"]
        total_hint = "عزل"
    elif kind == "edit":
        cmd = [sys.executable, "-I", "-X", "utf8", "edit.py", "--render", target]
        e = extra or {}
        if e.get("fps"):
            cmd += ["--fps", str(int(e["fps"]))]
        if e.get("out"):
            cmd += ["--out", str(e["out"])]
        total_hint = "مونتاج"
    elif kind == "transcribe":
        cmd = [sys.executable, "-I", "-X", "utf8", "transcribe.py", target,
               "--json", str(HERE / "_work" / "transcribe.json")]
        if extra and extra.get("lang"):
            cmd += ["--lang", extra["lang"]]
        total_hint = "تفريغ"
    elif kind == "fetch":
        cmd = [sys.executable, "-I", "-X", "utf8", "fetch.py", target,
               "--json", str(HERE / "_work" / "fetch.json")]
        if extra and extra.get("audio"):
            cmd.append("--audio")
        total_hint = "تنزيل"
    elif kind == "cutout":
        e = extra or {}
        cmd = [sys.executable, "-I", "-X", "utf8", "cutout.py", target,
               "--start", str(e.get("start", 0)),
               "--dur", str(e.get("dur", 5)),
               "--width", str(e.get("width", 720)),
               "--json", str(HERE / "_work" / "cutout.json")]
        total_hint = "عزل"
    elif kind == "sound":
        e = extra or {}
        cmd = [sys.executable, "-I", "-X", "utf8", "sound.py", target,
               "--level", str(e.get("level", -16)),
               "--clean", str(e.get("clean", 1)),
               "--json", str(HERE / "_work" / "sound.json")]
        if e.get("fix"):
            cmd.append("--fix")
        if e.get("audio_only"):
            cmd.append("--audio-only")
        total_hint = "صوت"
    elif kind == "match":
        cmd = [sys.executable, "-I", "-X", "utf8", "match.py", target,
               "--apply"]
        total_hint = "توحيد"
    elif kind == "cutobj":
        e = extra or {}
        cmd = [sys.executable, "-I", "-X", "utf8", "cutobj.py", target,
               "--start", str(e.get("start", 0)),
               "--feather", str(e.get("feather", 3)),
               "--json", str(HERE / "_work" / "cutout.json")]
        if e.get("dur"):
            cmd += ["--dur", str(e["dur"])]
        if e.get("box"):
            cmd += ["--box", e["box"]]
        total_hint = "عزل عنصر"
    elif kind == "analyze":
        cmd = [sys.executable, "-I", "-X", "utf8", "analyze.py", target,
               "--sens", str((extra or {}).get("sens", 0.3)),
               "--json", str(HERE / "_work" / "analyze.json")]
        total_hint = "تحليل"
    elif kind == "convert":
        cmd = [sys.executable, "-I", "-X", "utf8", "convert.py", target,
               (extra or {}).get("fmt", "mp3"),
               "--json", str(HERE / "_work" / "convert.json")]
        total_hint = "تحويل"
    else:
        raise ValueError("نوع شغل مش معروف")

    jid = str(int(time.time() * 1000))
    job = {"id": jid, "kind": kind, "lines": [], "done": False,
           "ok": None, "started": time.time(), "what": total_hint}
    with JOB_LOCK:
        JOBS[jid] = job

    def run():
        try:
            p = subprocess.Popen(cmd, cwd=str(HERE), stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True,
                                 encoding="utf-8", errors="replace", bufsize=1)
            with JOB_LOCK:
                JOB_PROC[jid] = p
            for line in p.stdout:
                line = line.rstrip()
                if line:
                    with JOB_LOCK:
                        job["lines"].append(line)
                        job["lines"] = job["lines"][-400:]
            p.wait()
            job["ok"] = (p.returncode == 0)
        except Exception as e:
            job["lines"].append(f"الأداة ما اشتغلتش: {e}")
            job["ok"] = False
        finally:
            job["done"] = True
            with JOB_LOCK:
                JOB_PROC.pop(jid, None)

    threading.Thread(target=run, daemon=True).start()
    return jid


# ------------------------------------------------------------------ السيرفر
class Server(ThreadingHTTPServer):
    # ويندوز بيسمح لأكتر من سوكيت يمسك نفس المنفذ مع SO_REUSEADDR،
    # فالضغطة التانية على الاختصار كانت بتفتح سيرفر تاني بدل ما تفشل.
    allow_reuse_address = False


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def send_bytes(self, b, ctype, no_store=False):
        self.send_response(200)
        if no_store:
            # نافذة الأداة بتفضل مفتوحة أيام — من غير ده التعديل ما يظهرش
            self.send_header("Cache-Control", "no-store, must-revalidate")
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def send_ranged(self, path: pathlib.Path):
        """زي send_file بس بيفهم Range — عشان الفيديو يشتغل ويتلف فيه."""
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/javascript":
            ctype += "; charset=utf-8"
        size = path.stat().st_size
        rng = (self.headers.get("Range") or "").strip()
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng) if rng else None
        if not m:
            return self.send_bytes(path.read_bytes(), ctype)

        a, b = m.group(1), m.group(2)
        if a == "":                              # آخر N بايت
            n = int(b or 0)
            start, end = max(0, size - n), size - 1
        else:
            start = int(a)
            end = int(b) if b else size - 1
        end = min(end, size - 1)
        if start > end or start >= size:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return
        with path.open("rb") as fh:
            fh.seek(start)
            data = fh.read(end - start + 1)
        self.send_response(206)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_file(self, path: pathlib.Path, no_store=False):
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/javascript":
            ctype += "; charset=utf-8"
        self.send_bytes(path.read_bytes(), ctype, no_store=no_store)

    # ------------------------------------------------------------- الوصول
    def is_local(self):
        return self.client_address[0] in ("127.0.0.1", "::1")

    def authed(self, q):
        """محلي = مفتوح زي ما كان. من الشبكة = مفتاح لازم."""
        if not LAN or self.is_local():
            return True
        k = lan_key()
        if (q.get("k") or [""])[0] == k:
            return True
        return f"{COOKIE}={k}" in (self.headers.get("Cookie") or "")

    def set_key_cookie(self, path):
        """لينك فيه ?k= — بنحط الكوكي ونرجّع لنفس الصفحة من غيره،
        عشان المفتاح ما يفضلش في شريط العنوان."""
        self.send_response(303)
        self.send_header("Set-Cookie", f"{COOKIE}={lan_key()}; Path=/; "
                                       "Max-Age=2592000; SameSite=Lax")
        self.send_header("Location", path or "/")
        self.end_headers()

    def deny(self, why):
        """٤٠٣ برسالة عربية. send_error مابينفعش — بيحط الرسالة في سطر
        الحالة اللي بيتكتب latin-1، فالاتصال كان بيتقفل من غير أي رد."""
        b = ("<!doctype html><meta charset=utf-8>"
             "<body style='background:#1F1E1D;color:#FAF7EF;font:16px system-ui;"
             "padding:48px;text-align:center'><h2>فيديو واي</h2>"
             f"<p>{why}</p>").encode("utf-8")
        self.send_response(403)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def host_only(self):
        """نوافذ ويندوز (اختيار ملف، فتح مجلد) بتفتح على جهاز صاحب
        السيرفر — فمالهاش معنى لحد داخل من الشبكة."""
        if self.is_local():
            return False
        self.send_json({"error": "النافذة دي بتفتح على جهاز صاحب السيرفر — "
                                 "اسحب الملف أو اكتب مساره."}, 403)
        return True

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        p = u.path

        if LAN and not self.is_local():
            if (q.get("k") or [""])[0] == lan_key():
                return self.set_key_cookie(p)
            if not self.authed(q):
                return self.deny("اللينك ناقصه مفتاح الدخول — "
                                 "اطلبه من صاحب السيرفر.")

        try:
            if p == "/favicon.ico":
                return self.send_file(HERE / "assets" / "brand" / "videoway.ico")

            if p in ("/", "/index.html"):
                return self.send_file(UI / "index.html", no_store=True)

            # أي ملف واجهة جديد في ui/ **لازم** يتكتب هنا بالاسم،
            # وإلا بيرجّع ٤٠٤ في صمت: الصفحة بتحمّل والميزة مش
            # موجودة وخالص.
            if p in ("/app.js", "/app.css", "/timeline.js", "/timeline.css",
                     "/engine.html", "/grade.js", "/intro.js", "/intro.css",
                     "/i18n/ar.js", "/home.js", "/home.css",
                     "/tour.js", "/tour.css", "/quran.js"):
                return self.send_file(UI / p.lstrip("/"), no_store=True)

            if p == "/assets/fonts.css" or p.startswith("/assets/"):
                f = (HERE / p.lstrip("/")).resolve()
                if HERE / "assets" in f.parents or f.parent == HERE / "assets":
                    if f.exists():
                        return self.send_file(f)
                return self.send_error(404)

            if p == "/api/ver":
                return self.send_json({"v": ui_version(), "boot": BOOT})

            if p == "/api/relaunch":
                # السيرفر بيفضل شغّال بعد ما تقفل النافذة. فلو فتحت
                # الأداة تاني، النسخة الجديدة بتلاقي المنفذ مشغول
                # وبتفتح نافذة على اللي شغّال — ونفس `BOOT` يعني
                # **مفيش افتتاحية**، مع إن ده «قفل وفتح» عند المستخدم.
                # فهي بتقول هنا الأول، والبصمة بتتجدّد.
                if self.host_only():
                    return
                return self.send_json({"boot": new_boot()})

            if p == "/api/config":
                return self.send_json(load_cfg())

            if p == "/api/polish":
                return self.send_json(load_polish())

            if p == "/api/pick":
                if self.host_only():
                    return
                kind = (q.get("kind") or ["video"])[0]
                return self.send_json({"path": pick_file(kind)})

            if p == "/api/wave":
                src = (q.get("src") or [""])[0]
                n = int((q.get("n") or ["220"])[0])
                return self.send_json({"peaks": waveform(src, n)})

            if p == "/api/env":
                # الواجهة بتسأل: أنا على جهاز السيرفر ولا داخل من الشبكة؟
                return self.send_json({"local": self.is_local(), "lan": LAN,
                                       "out": str(out_dir())})

            if p == "/api/edits":
                return self.send_json(edits_list())

            if p == "/api/edit":
                name = (q.get("name") or [""])[0]
                if not name:
                    return self.send_json({"error": "ناقص اسم المستند"}, 400)
                return self.send_json(edit_for_ui(name))

            if p == "/api/probe":
                return self.send_json(probe((q.get("src") or [""])[0]))

            if p == "/api/strip":
                src = (q.get("src") or [""])[0]
                n = int((q.get("n") or ["10"])[0])
                return self.send_json({"frames": filmstrip(src, max(1, min(40, n)))})

            if p == "/api/presets":
                return self.send_json(presets())

            # صفحة المعاينة وملفاتها — نفس اللي الرندر بيستعمله
            if p == "/preview/" or p.startswith("/preview/"):
                rel = p[len("/preview/"):] or "index.html"
                f = (HERE / "_work" / "preview" / rel).resolve()
                base = (HERE / "_work" / "preview").resolve()
                if base not in f.parents and f != base:
                    return self.deny("برّه فولدر المعاينة.")
                if not f.exists():
                    return self.send_error(404)
                return self.send_file(f, no_store=True)

            if p == "/api/cutout-result":
                f = HERE / "_work" / "cutout.json"
                if not f.exists():
                    return self.send_json({"error": "مفيش عزل لسه"}, 404)
                return self.send_json(
                    json.loads(f.read_text(encoding="utf-8")))

            if p == "/api/analysis":
                f = HERE / "_work" / "analyze.json"
                if not f.exists():
                    return self.send_json({"error": "مفيش تحليل لسه"}, 404)
                j = json.loads(f.read_text(encoding="utf-8"))
                if j.get("sheet"):
                    j["sheet_url"] = ("/file?p="
                                      + urllib.parse.quote(j["sheet"]))
                for sh in j.get("shots", []):
                    fr = (pathlib.Path(j["folder"])
                          / f"shot{sh['n']:03d}.jpg")
                    if fr.exists():
                        sh["url"] = "/file?p=" + urllib.parse.quote(str(fr))
                return self.send_json(j)

            if p in ("/api/fetched", "/api/converted"):
                f = HERE / "_work" / (
                    "fetch.json" if p.endswith("fetched") else "convert.json")
                if not f.exists():
                    return self.send_json({"error": "مفيش نتيجة لسه"}, 404)
                return self.send_json(
                    json.loads(f.read_text(encoding="utf-8")))

            if p == "/api/sound-result":
                f = HERE / "_work" / "sound.json"
                if not f.exists():
                    return self.send_json({"error": "مفيش قياس لسه"}, 404)
                return self.send_json(
                    json.loads(f.read_text(encoding="utf-8")))

            if p == "/api/transcript":
                f = HERE / "_work" / "transcribe.json"
                if not f.exists():
                    return self.send_json({"error": "مفيش تفريغ لسه"}, 404)
                return self.send_json(
                    json.loads(f.read_text(encoding="utf-8")))

            if p == "/api/bin":
                return self.send_json(project_files())

            if p == "/api/outputs":
                return self.send_json(outputs())

            if p == "/api/videos":
                return self.send_json(cmp_mod().vids())

            if p == "/api/notes":
                # قراءة خفيفة — علامات المسطرة بتتحدّث كتير
                nm = (q.get("name") or [""])[0]
                return self.send_json(review_read(nm) if nm else [])

            if p == "/api/room":
                return self.send_json(room_read((q.get("name") or [""])[0]))

            if p == "/api/quran":
                return self.send_json(quran_mod().meta())

            if p == "/api/spaces":
                S = space_mod()
                return self.send_json({
                    "spaces": S.lst(),
                    "kinds": S.KINDS,
                    "trans": S.TRANS,
                    "flows": [f["name"] for f in flow_mod().ls()]})

            if p == "/api/space":
                S = space_mod()
                nm = (q.get("name") or [""])[0]
                if not nm:
                    return self.send_json({"error": "محتاج اسم"}, 400)
                if not S.path_of(nm).exists():
                    return self.send_json({"error": "مفيش مساحة بالاسم ده"},
                                          404)
                sp = S.load(nm)
                return self.send_json({
                    "space": sp, "total": round(S.total(sp), 2),
                    "bad": S.check(sp), "warn": S.warn(sp)})

            if p == "/api/flows":
                return self.send_json({"flows": flow_mod().ls()})

            if p == "/api/flow":
                r = flow_mod().read((q.get("name") or [""])[0])
                return self.send_json(r, 404 if r.get("error") else 200)

            if p == "/api/air":
                # بيحلّل بس وبيرجّع اللي لقاه — مابيغيّرش حاجة
                nm = (q.get("name") or [""])[0]
                if not nm or "/" in nm or "\\" in nm:
                    return self.send_json({"error": "اسم مش سليم"}, 400)
                r = subprocess.run(
                    [sys.executable, "-I", "-X", "utf8",
                     str(HERE / "tighten.py"), nm, "--json"],
                    capture_output=True, text=True, encoding="utf-8",
                    cwd=str(HERE))
                try:
                    return self.send_json(json.loads(r.stdout.strip()))
                except Exception:
                    return self.send_json(
                        {"error": (r.stdout or r.stderr or "").strip()[:300]
                         or "ما قدرناش نحلّل الصوت"}, 500)

            if p == "/api/shot":
                # فريم واحد من ريل متعمل — لزرار «حوّط» في المونتاج
                nm = (q.get("name") or [""])[0]
                tt = float((q.get("t") or ["0"])[0])
                mp4 = EDITS_DIR / (nm + ".mp4")
                if not nm or not mp4.exists():
                    return self.send_json(
                        {"error": "ارندر المونتاج الأول عشان تحوّط عليه"}, 404)
                d = REVIEW / nm
                d.mkdir(parents=True, exist_ok=True)
                jpg = d / ("at-%06.2f.jpg" % tt)
                subprocess.run(
                    ["ffmpeg", "-v", "error", "-ss", str(tt), "-i", str(mp4),
                     "-map", "0:v:0", "-frames:v", "1",
                     "-vf", "scale=540:-2", "-y", str(jpg)],
                    capture_output=True)
                if not (jpg.exists() and jpg.stat().st_size > 0):
                    return self.send_json({"error": "ما قدرناش نطلّع الفريم"}, 500)
                return self.send_json(
                    {"t": round(tt, 2), "name": nm,
                     "url": "/file?p=" + urllib.parse.quote(str(jpg))})

            if p == "/api/stills":
                nm = (q.get("name") or [""])[0]
                if not nm or "/" in nm or "\\" in nm:
                    return self.send_json({"error": "اسم مش سليم"}, 400)
                return self.send_json({"stills": stills_read(nm)})

            if p == "/api/frame":
                # فريم من محرّك الرندر — للسكوب. بياخد ~٣ث فمش
                # بيتنادى مع كل سحبة، بزرار بس.
                nm = (q.get("name") or [""])[0]
                tt = float((q.get("t") or ["0"])[0])
                if not nm or "/" in nm or "\\" in nm:
                    return self.send_json({"error": "اسم مش سليم"}, 400)
                # `_review` من `SERVE_ROOTS` — `_work` لأ، فالصورة
                # كانت بترجع ٤٠٣ والسكوب يفضل فاضي من غير أي رسالة
                d = REVIEW / nm
                d.mkdir(parents=True, exist_ok=True)
                jpg = d / ("scope-%08.3f.jpg" % tt)
                try:
                    edit_mod().frame_at(nm, tt, jpg)
                except SystemExit as e:
                    return self.send_json({"error": str(e)}, 400)
                except Exception as e:
                    return self.send_json({"error": f"{type(e).__name__}"}, 500)
                return self.send_json(
                    {"t": round(tt, 3), "name": nm,
                     "url": "/file?p=" + urllib.parse.quote(str(jpg))})

            if p == "/api/board":
                src = (q.get("p") or [""])[0]
                if not src:
                    return self.send_json({"error": "مفيش ملف"}, 400)
                step = float((q.get("step") or ["1.5"])[0])
                return self.send_json(review_board(src, step))

            if p == "/api/jobs":
                jid = (q.get("id") or [None])[0]
                with JOB_LOCK:
                    j = JOBS.get(jid)
                if not j:
                    return self.send_json({"error": "مفيش شغل بالرقم ده"}, 404)
                return self.send_json(j)

            if p == "/file":
                raw = (q.get("p") or [""])[0]
                if not raw:
                    return self.send_error(400)
                f = pathlib.Path(raw).resolve()
                allowed = (list(SERVE_ROOTS) + list(MEDIA_ROOTS)
                           + [out_dir().resolve()])
                ok = any(r == f or r in f.parents for r in allowed)
                if not ok:
                    # الفيديو الخام ممكن يكون في أي مكان على الجهاز. بنسمح
                    # بالملف نفسه اللي المشروع شاوره — مش بالفولدر كله.
                    ok = str(f) in named_files()
                if not ok:
                    return self.deny("الملف ده برّه المسارات المسموحة.")
                if not f.exists():
                    return self.send_error(404)
                return self.send_ranged(f)

            return self.send_error(404)

        except FileNotFoundError as e:
            return self.send_json({"error": f"ملف ناقص: {e}"}, 500)
        except Exception as e:
            return self.send_json({"error": str(e)}, 500)

    # --------------------------------------------------------------- POST
    # ------------------------------------------------------------ رفع ملف
    def do_PUT(self):
        """سحب ملف على التايم لاين. المتصفح مابيديش مسار الملف أصلاً،
        فبنرفع البايتات ونحفظها جنب الأداة — وده اللي بيخلي اللي داخل
        من الشبكة يقدر يضيف ملفاته كمان."""
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if not self.authed(q):
            return self.send_json({"error": "محتاج مفتاح الدخول"}, 403)
        if u.path != "/api/upload":
            return self.send_error(404)

        raw = (q.get("name") or ["ملف"])[0]
        name = re.sub(r'[\\/:*?"<>|]', "_", urllib.parse.unquote(raw)).strip()
        name = name[-80:] or "ملف"
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return self.send_json({"error": "ملف فاضي"}, 400)
        if n > 2_000_000_000:
            return self.send_json({"error": "الملف أكبر من ٢ جيجا"}, 400)

        # لو الرفع لغرفة ريل، بيروح لقسمه — غير كده يروح _drops
        into = DROPS
        rm = (q.get("room") or [""])[0]
        sec = (q.get("sec") or [""])[0]
        if rm and sec in SECTIONS:
            d = room_dir(rm, make=True)
            if d is None:
                return self.send_json({"error": "اسم ريل مش سليم"}, 400)
            into = d / sec
        into.mkdir(parents=True, exist_ok=True)
        dst = into / name
        i = 1
        while dst.exists():
            dst = into / f"{pathlib.Path(name).stem}-{i}{pathlib.Path(name).suffix}"
            i += 1

        left = n
        with dst.open("wb") as f:
            while left > 0:
                chunk = self.rfile.read(min(1 << 20, left))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        if left > 0 or dst.stat().st_size == 0:
            dst.unlink(missing_ok=True)
            return self.send_json({"error": "الرفع اتقطع"}, 400)
        return self.send_json(probe(str(dst)))

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if not self.authed(urllib.parse.parse_qs(u.query)):
            return self.send_json({"error": "محتاج مفتاح الدخول"}, 403)
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode("utf-8") if n else "{}"
        try:
            data = json.loads(body)
        except Exception:
            return self.send_json({"error": "البيانات مش JSON سليم"}, 400)

        try:
            if u.path == "/api/room":
                r = room_write((data.get("name") or ""), data)
                return self.send_json(r, 400 if r.get("error") else 200)

            if u.path in ("/api/flow-pin", "/api/flow-new",
                          "/api/flow-grade"):
                F = flow_mod()
                flow = (str(data.get("flow") or "")).strip()
                name = (str(data.get("name") or "")).strip()
                if u.path == "/api/flow-pin":
                    r = F.pin(name, flow, title=data.get("title"),
                              note=data.get("note"))
                elif u.path == "/api/flow-new":
                    r = F.new_doc(flow, name)
                else:
                    r = F.grade(flow, name, apply=bool(data.get("apply")))
                return self.send_json(r, 400 if r.get("error") else 200)

            if u.path == "/api/air":
                nm = (data.get("name") or "").strip()
                if not nm or "/" in nm or "\\" in nm:
                    return self.send_json({"error": "اسم مش سليم"}, 400)
                r = subprocess.run(
                    [sys.executable, "-I", "-X", "utf8",
                     str(HERE / "tighten.py"), nm, "--apply"],
                    capture_output=True, text=True, encoding="utf-8",
                    cwd=str(HERE))
                if r.returncode:
                    return self.send_json(
                        {"error": (r.stdout or r.stderr or "").strip()[:300]},
                        500)
                return self.send_json({"ok": True, "out": (r.stdout or "")})

            if u.path == "/api/notes":
                stem = (data.get("name") or "").strip()
                if not stem or "/" in stem or "\\" in stem:
                    return self.send_json({"error": "اسم مش سليم"}, 400)
                keep = review_write(stem, data.get("notes") or [])
                return self.send_json({"ok": True, "n": len(keep)})

            if u.path == "/api/edit":
                E = edit_mod()
                doc = data.get("doc")
                if not doc or not doc.get("name"):
                    return self.send_json({"error": "مستند مش سليم"}, 400)
                bad = E.check(doc)
                if bad:
                    return self.send_json({"error": "المستند فيه مشاكل",
                                           "problems": bad}, 400)
                # تنبيهات مش أخطاء — بتترجّع مع الحفظ وما بتمنعوش
                try:
                    notes = E.warn(doc)
                except Exception:
                    notes = []
                # رقم النسخة: لو اللي على القرص أحدث يبقى فيه حد تاني
                # حفظ قبلنا — نرفض بدل ما نمسح شغله.
                cur = HERE / "edits" / f"{doc['name']}.json"
                disk = 0
                if cur.exists():
                    try:
                        disk = int(json.loads(
                            cur.read_text(encoding="utf-8")).get("rev") or 0)
                    except Exception:
                        disk = 0
                if int(doc.get("rev") or 0) < disk:
                    return self.send_json(
                        {"error": "حد تاني عدّل المونتاج ده — افتحه تاني",
                         "rev": disk}, 409)
                doc["rev"] = disk + 1
                E.save(doc)
                return self.send_json({"ok": True, "rev": doc["rev"],
                                       "duration": doc["duration"],
                                       "notes": notes})

            if u.path == "/api/job-stop":
                jid = str(data.get("id") or "")
                err = stop_job(jid)
                if err:
                    return self.send_json({"error": err}, 404)
                return self.send_json({"ok": True})

            if u.path == "/api/who":
                name = (str(data.get("name") or "حد")).strip()[:24] or "حد"
                docn = (str(data.get("doc") or "")).strip()[:64]
                now = time.time()
                with WHO_LOCK:
                    WHO[name] = (docn, now)
                    for n2 in [k for k, (d, ts) in WHO.items()
                               if now - ts > 120]:
                        WHO.pop(n2, None)
                    others = sorted(n2 for n2, (d, ts) in WHO.items()
                                    if n2 != name and d == docn and docn
                                    and now - ts < 25)
                return self.send_json({"others": others})

            if u.path == "/api/fetch":
                url = (str(data.get("url") or "")).strip()
                if not re.match(r"^https?://", url):
                    return self.send_json({"error": "اللينك مش سليم"}, 400)
                (HERE / "_work").mkdir(exist_ok=True)
                (HERE / "_work" / "fetch.json").unlink(missing_ok=True)
                return self.send_json({"id": start_job(
                    "fetch", url, {"audio": bool(data.get("audio"))})})

            if u.path == "/api/convert":
                E = edit_mod()
                src = (str(data.get("src") or "")).strip()
                fmt = (str(data.get("fmt") or "mp3")).strip().lower()
                m = E.resolve_media(src) if src else None
                if not m:
                    return self.send_json({"error": "مش لاقي الملف"}, 404)
                (HERE / "_work").mkdir(exist_ok=True)
                (HERE / "_work" / "convert.json").unlink(missing_ok=True)
                return self.send_json({"id": start_job("convert", str(m),
                                                 {"fmt": fmt})})

            if u.path == "/api/preview":
                rid = (str(data.get("id") or "")).strip()
                hook = int(data.get("hook") or 1)
                if not rid:
                    return self.send_json({"error": "مفيش اسم ريل"}, 400)
                r = subprocess.run(
                    [sys.executable, "-X", "utf8", "make_reels.py",
                     "--preview", rid, "--hook", str(hook)],
                    cwd=str(HERE), capture_output=True, text=True,
                    encoding="utf-8", errors="replace")
                if r.returncode != 0:
                    return self.send_json(
                        {"error": (r.stderr or r.stdout or "")[-300:]}, 500)
                return self.send_json({"ok": True, "url": "/preview/index.html"})

            if u.path == "/api/cutobj":
                E = edit_mod()
                src = (str(data.get("src") or "")).strip()
                m = E.resolve_media(src) if src else None
                if not m:
                    return self.send_json({"error": "مش لاقي اللقطة"}, 404)
                box = data.get("box")
                if box and not re.fullmatch(r"[\d.,]{5,40}", str(box)):
                    box = None
                (HERE / "_work").mkdir(exist_ok=True)
                (HERE / "_work" / "cutout.json").unlink(missing_ok=True)
                return self.send_json({"id": start_job("cutobj", str(m), {
                    "start": float(data.get("start") or 0),
                    "dur": float(data.get("dur") or 0) or None,
                    "feather": float(data.get("feather") or 3),
                    "box": box})})

            if u.path == "/api/compare":
                pa, pb = str(data.get("a") or ""), str(data.get("b") or "")
                if not pa or not pb:
                    return self.send_json({"error": "اختار النسختين"}, 400)
                # بس من الفولدرات اللي الأداة بتخدم منها
                ok = [HERE / "_out", HERE / "edits", HERE / "_drops"]
                for x in (pa, pb):
                    r = pathlib.Path(x).resolve()
                    if not r.exists() or not any(
                            str(r).startswith(str(d.resolve())) for d in ok):
                        return self.send_json({"error": "الملف برّه فولدرات الأداة"}, 400)
                ms = data.get("marks") or None
                if ms:
                    ms = [float(x) for x in ms]
                return self.send_json(cmp_mod().pair(pa, pb, ms))

            if u.path == "/api/still":
                nm = str(data.get("name") or "")
                if not nm or "/" in nm or "\\" in nm:
                    return self.send_json({"error": "اسم مش سليم"}, 400)
                tt = float(data.get("t") or 0)
                d = REVIEW / nm / "stills"
                d.mkdir(parents=True, exist_ok=True)
                sid = "s%08.3f" % tt
                jpg = d / (sid + ".jpg")
                try:
                    edit_mod().frame_at(nm, tt, jpg)
                except SystemExit as e:
                    return self.send_json({"error": str(e)}, 400)
                rows = [r for r in stills_read(nm) if r.get("id") != sid]
                rows.append({"id": sid, "t": round(tt, 3),
                             "clip": data.get("clip") or "",
                             "note": data.get("note") or "",
                             "grade": data.get("grade") or None,
                             "url": "/file?p=" + urllib.parse.quote(str(jpg))})
                rows.sort(key=lambda r: r.get("t") or 0)
                stills_write(nm, rows)
                return self.send_json({"stills": rows})

            if u.path == "/api/still/del":
                nm = str(data.get("name") or "")
                sid = str(data.get("id") or "")
                if not nm or "/" in nm or "\\" in nm:
                    return self.send_json({"error": "اسم مش سليم"}, 400)
                rows = [r for r in stills_read(nm) if r.get("id") != sid]
                stills_write(nm, rows)
                f = REVIEW / nm / "stills" / (sid + ".jpg")
                try:
                    f.unlink()
                except OSError:
                    pass
                return self.send_json({"stills": rows})

            if u.path in ("/api/quran/words", "/api/quran/build"):
                Q = quran_mod()
                try:
                    if u.path.endswith("build"):
                        return self.send_json(Q.build(data, edit_mod()))
                    return self.send_json(Q.preview(data))
                except Q.Oops as e:
                    return self.send_json({"error": str(e)}, 400)

            if u.path == "/api/space":
                S = space_mod()
                sp = data.get("space")
                if data.get("new"):
                    sp = S.new_doc(str(data.get("name") or "مساحة"),
                                   data.get("flow") or None)
                if not isinstance(sp, dict) or not sp.get("name"):
                    return self.send_json({"error": "مساحة مش سليمة"}, 400)
                sp["schema"] = S.SCHEMA
                S.save(sp)
                return self.send_json({
                    "space": sp, "total": round(S.total(sp), 2),
                    "bad": S.check(sp), "warn": S.warn(sp)})

            if u.path == "/api/space/build":
                S = space_mod()
                nm = str(data.get("name") or "")
                if not nm or not S.path_of(nm).exists():
                    return self.send_json({"error": "مفيش مساحة بالاسم ده"},
                                          404)
                sp = S.load(nm)
                bad = S.check(sp)
                if bad:
                    return self.send_json({"error": bad[0], "bad": bad}, 400)
                doc, bad, missing = S.build(sp, data.get("as") or None)
                if bad:
                    return self.send_json({"error": bad[0], "bad": bad}, 400)
                return self.send_json({
                    "name": doc["name"], "duration": doc["duration"],
                    "shots": len(doc["tracks"][0]["clips"]),
                    "caps": len(doc["tracks"][1]["clips"]),
                    "missing": missing})

            if u.path == "/api/space/del":
                S = space_mod()
                nm = str(data.get("name") or "")
                p2 = S.path_of(nm) if nm else None
                if not p2 or not p2.exists():
                    return self.send_json({"error": "مفيش مساحة"}, 404)
                p2.unlink()
                return self.send_json({"ok": True})

            if u.path == "/api/track":
                # التتبّع بياخد ~٥ث لكل ثانية لقطة. السيرفر
                # ThreadingHTTPServer فالانتظار هنا مابيوقّفش حد تاني.
                name = str(data.get("name") or "").strip()
                cid = str(data.get("clip") or "").strip()
                if not name or not cid:
                    return self.send_json({"error": "محتاج مونتاج ولقطة"}, 400)
                cmd = [sys.executable, "-I", "-X", "utf8",
                       str(HERE / "track.py"), name, cid, "--apply", "--json"]
                near = data.get("near")
                if near is not None:
                    cmd += ["--near", str(float(near))]
                at = data.get("at")
                if at is not None:
                    cmd += ["--at", str(at)]
                if str(data.get("mode") or "") in ("follow", "lock"):
                    cmd += ["--mode", str(data["mode"])]
                r = subprocess.run(cmd, cwd=str(HERE), capture_output=True,
                                   text=True, encoding="utf-8",
                                   errors="replace", timeout=900)
                line = (r.stdout or "").strip().splitlines()
                out = {}
                for ln in reversed(line):
                    if ln.startswith("{"):
                        try:
                            out = json.loads(ln)
                            break
                        except ValueError:
                            pass
                if not out:
                    msg = (r.stderr or r.stdout or "التتبّع فشل").strip()
                    return self.send_json({"error": msg[-300:]}, 400)
                if out.get("error"):
                    return self.send_json(out, 400)
                return self.send_json(out)

            if u.path == "/api/cutout":
                E = edit_mod()
                src = (str(data.get("src") or "")).strip()
                m = E.resolve_media(src) if src else None
                if not m:
                    return self.send_json({"error": "مش لاقي اللقطة"}, 404)
                (HERE / "_work").mkdir(exist_ok=True)
                (HERE / "_work" / "cutout.json").unlink(missing_ok=True)
                return self.send_json({"id": start_job("cutout", str(m), {
                    "start": float(data.get("start") or 0),
                    "dur": float(data.get("dur") or 5),
                    "width": int(data.get("width") or 720)})})

            if u.path == "/api/match":
                name = (str(data.get("name") or "")).strip()
                if not (HERE / "edits" / f"{name}.json").exists():
                    return self.send_json({"error": "مفيش مستند بالاسم ده"}, 404)
                return self.send_json({"id": start_job("match", name)})

            if u.path == "/api/analyze":
                E = edit_mod()
                src = (str(data.get("src") or "")).strip()
                m = E.resolve_media(src) if src else None
                if not m:
                    return self.send_json({"error": "مش لاقي الفيديو"}, 404)
                try:
                    sens = float(data.get("sens") or 0.3)
                except (TypeError, ValueError):
                    sens = 0.3
                sens = min(0.9, max(0.05, sens))
                (HERE / "_work").mkdir(exist_ok=True)
                (HERE / "_work" / "analyze.json").unlink(missing_ok=True)
                return self.send_json({"id": start_job("analyze", str(m),
                                                       {"sens": sens})})

            if u.path == "/api/transcribe":
                src = (str(data.get("src") or "")).strip()
                E = edit_mod()
                if not src or not E.resolve_media(src):
                    return self.send_json({"error": "مش لاقي ملف الصوت"}, 404)
                f = HERE / "_work" / "transcribe.json"
                f.unlink(missing_ok=True)
                lang = data.get("lang")
                if lang not in ("ar", "en", "auto"):
                    lang = "ar"
                return self.send_json(
                    {"id": start_job("transcribe",
                                     str(E.resolve_media(src)),
                                     {"lang": lang})})

            if u.path == "/api/sound":
                src = (str(data.get("src") or "")).strip()
                E = edit_mod()
                if not src or not E.resolve_media(src):
                    return self.send_json({"error": "مش لاقي الملف"}, 404)
                f = HERE / "_work" / "sound.json"
                f.unlink(missing_ok=True)
                return self.send_json(
                    {"id": start_job("sound", str(E.resolve_media(src)), {
                        "fix": bool(data.get("fix")),
                        "level": float(data.get("level", -16)),
                        "clean": int(data.get("clean", 1)),
                        "audio_only": bool(data.get("audio_only")),
                    })})

            if u.path == "/api/edit-new":
                E = edit_mod()
                base = (str(data.get("name") or "")).strip() or \
                    time.strftime("مونتاج-%m-%d")
                base = re.sub(r'[\\/:*?"<>|]', "-", base)[:60]
                name, i = base, 2
                while (HERE / "edits" / f"{name}.json").exists():
                    name = f"{base}-{i}"
                    i += 1
                doc = E.new_doc(name)
                # لو جه معاه ملف، ننزّله على التراك المناسب على طول
                src = data.get("src")
                if src:
                    info = probe(src)
                    if not info.get("error"):
                        kind = info.get("kind")
                        tid = "A1" if kind == "audio" else "V1"
                        c = {"id": tid.lower() + "_1", "src": info["src"],
                             "t": 0, "dur": round(float(info.get("dur") or 4), 2)}
                        if kind == "audio":
                            c["gain"] = 1
                            c["in"] = 0
                        else:
                            c["srcW"] = info.get("srcW") or 1080
                            c["srcH"] = info.get("srcH") or 1920
                            c["fit"] = "cover"
                            c["trans"] = "fade"
                            if kind == "video":
                                c["in"] = 0
                        for tr in doc["tracks"]:
                            if tr["id"] == tid:
                                tr["clips"].append(c)
                doc["rev"] = 1
                E.save(doc)
                return self.send_json({"name": name})

            if u.path == "/api/edit-del":
                name = (str(data.get("name") or "")).strip()
                f = HERE / "edits" / f"{name}.json"
                if not name or not f.exists():
                    return self.send_json({"error": "مفيش مستند بالاسم ده"}, 404)
                # مش بنمسح: بنخبّيه، فلو غلطت ترجّعه بإعادة التسمية
                f.rename(f.with_suffix(".deleted.json"))
                return self.send_json({"ok": True})

            if u.path == "/api/render-edit":
                name = data.get("name") or ""
                if not (HERE / "edits" / f"{name}.json").exists():
                    return self.send_json({"error": "مفيش مستند بالاسم ده"}, 404)
                # لوحة التصدير بتبعت المعدّل واسم الملف. من غيرهم
                # الناتج زي ما كان بالحرف: `edits/<اسم>.mp4` بمعدّل
                # المستند.
                ex = {}
                try:
                    if data.get("fps"):
                        ex["fps"] = max(12, min(60, int(float(data["fps"]))))
                except (TypeError, ValueError):
                    pass
                fn = re.sub(r'[\\/:*?"<>|]', "-",
                            str(data.get("file") or "").strip())[:80]
                if fn:
                    if not fn.lower().endswith(".mp4"):
                        fn += ".mp4"
                    ex["out"] = str(HERE / "edits" / fn)
                return self.send_json({"id": start_job("edit", name, ex or None)})

            if u.path == "/api/config":
                # نسخة احتياطية قبل أي كتابة
                bak = HERE / "reels.backup.json"
                if cfg_path().exists():
                    bak.write_text(cfg_path().read_text(encoding="utf-8"),
                                   encoding="utf-8")
                cfg_path().write_text(
                    json.dumps(data, ensure_ascii=False, indent=2),
                    encoding="utf-8")
                return self.send_json({"saved": True})

            if u.path == "/api/polish":
                bak = HERE / "polish.backup.json"
                if polish_path().exists():
                    bak.write_text(polish_path().read_text(encoding="utf-8"),
                                   encoding="utf-8")
                polish_path().write_text(
                    json.dumps(data, ensure_ascii=False, indent=2),
                    encoding="utf-8")
                return self.send_json({"saved": True})

            if u.path == "/api/render":
                jid = start_job(data.get("kind", "reels"), data.get("target"))
                return self.send_json({"id": jid})

            if u.path == "/api/reveal":
                if self.host_only():
                    return
                d = pathlib.Path(data.get("which") == "drops"
                                 and DROPS or out_dir())
                d.mkdir(parents=True, exist_ok=True)
                # explorer بيرجّع كود خروج ١ حتى وهو ناجح، فما نفحصهوش.
                subprocess.Popen(f'explorer "{d}"', shell=True)
                return self.send_json({"ok": True, "path": str(d)})

            return self.send_error(404)
        except Exception as e:
            return self.send_json({"error": str(e)}, 500)


def selftest():
    import urllib.request
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    bad = []
    for path in ("/", "/app.js", "/app.css", "/api/config",
                 "/api/presets", "/api/outputs", "/api/polish"):
        try:
            with urllib.request.urlopen(base + path, timeout=10) as r:
                if r.status != 200:
                    bad.append(f"{path} → {r.status}")
        except Exception as e:
            bad.append(f"{path} → {e}")
    srv.shutdown()
    if bad:
        print("فشل:")
        for b in bad:
            print("  ", b)
        raise SystemExit(1)
    print("OK — كل الصفحات ردّت ٢٠٠")


CHROMES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def open_app_window(url):
    """نافذة تطبيق من غير شريط عناوين. مفيش كروم ← المتصفح الافتراضي."""
    for c in CHROMES:
        if pathlib.Path(c).exists():
            subprocess.Popen([c, f"--app={url}", "--window-size=1400,900"])
            return
    webbrowser.open(url)


def init_workspace():
    """Seed a new installation without replacing user projects."""
    for target in (cfg_path(), polish_path()):
        if target.exists():
            continue
        data = target.with_suffix(".sample.json").read_bytes()
        try:
            with target.open("xb") as stream:
                stream.write(data)
        except FileExistsError:
            pass


def main():
    init_workspace()
    if "--selftest" in sys.argv:
        return selftest()

    for f in ("index.html", "app.js", "app.css"):
        if not (UI / f).exists():
            raise SystemExit(f"ناقص ui/{f} — الواجهة مش كاملة.")

    url = f"http://localhost:{PORT}"
    host = "0.0.0.0" if LAN else "127.0.0.1"
    app_mode = "--app" in sys.argv

    # لو فيه نسخة شغّالة، ما نقومش تانية — نفتح نافذة عليها وخلاص.
    # فحص المنفذ ده موثوق، على عكس طلب HTTP اللي ممكن يعدّي على بروكسي ويندوز.
    try:
        srv = Server((host, PORT), H)
    except OSError:
        print("فيه نسخة شغّالة — بفتح نافذة عليها.")
        if "--no-open" not in sys.argv:
            # فتح الأداة من تاني = تشغيل جديد عند المستخدم، حتى لو
            # السيرفر ما وقفش. بنجدّد بصمة التشغيل عشان الافتتاحية
            # تتعرض زي أي تشغيل. لو فشل النداء، النافذة بتفتح عادي.
            # `import urllib.parse` لوحده مابيجيبش `urllib.request` —
            # من غير السطر ده النداء بيرمي AttributeError، والـtry
            # بيبلعه، والافتتاحية مابتظهرش من غير أي رسالة.
            import urllib.request
            try:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{PORT}/api/relaunch", timeout=3):
                    pass
            except Exception:
                pass
            open_app_window(url)
        return

    print(f"فيديو واي شغّال على {url}")
    if LAN:
        print("")
        print("  للتيم — ابعت اللينك ده:")
        print(f"  http://{lan_ip()}:{PORT}/?k={lan_key()}")
        print("")
        print("  المفتاح في _lan_key.txt. أول ما حد يفتح اللينك بيتسجّل")
        print("  في متصفحه فمش هيحتاجه تاني. لو عايز توقف حد، امسح الملف")
        print("  وشغّل تاني — اللينك القديم ما يبقاش شغّال.")
        print("  لو مفتحش عنده، اسمح لبايثون في فايروول ويندوز.")
    print("اقفل بـ Ctrl+C")
    if app_mode:
        threading.Timer(0.5, lambda: open_app_window(url)).start()
    elif "--no-open" not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nاتقفل.")


if __name__ == "__main__":
    main()
