"""
quran.py — قرآن سيكشن: آيات وتلاوة ← مونتاج جاهز، الكلمة بتنوّر مع القارئ.

    python -I quran.py                                  # القرّاء
    python -I quran.py 4:171-173 --reciter 6 --name اسم
    python -I quran.py 4:171 --from-word 15 --size 16:9

**نص القرآن عمره ما بيتكتب بالإيد ولا بيتاخد من تفريغ آلي.** بييجي من
نسخة Tanzil العثمانية (`assets/quran/quran-uthmani.txt`) زي ما هي بالحرف،
وممنوع أي كود يعدّل الملف ده — ده شرط الرخصة كمان.

التلاوة وتوقيت كل كلمة والترجمة من quran.com — **بيحتاج نت**، وبيتخزّنوا
في `_work/quran/` فالمرة التانية من غير نت. أو تلاوة من عندك بتوقيتات
اتسجّلت بالضغط مع القارئ من الواجهة.
"""
import argparse
import concurrent.futures
import importlib.util
import json
import pathlib
import re
import subprocess
import sys
import unicodedata
import urllib.parse
import urllib.request
import uuid

# نفس حارس نافذة الكومند السودا اللي في باقي الأدوات
if sys.platform == "win32" and subprocess.Popen.__name__ != "_VwPopen":
    _VW_POPEN = subprocess.Popen

    class _VwPopen(_VW_POPEN):
        def __init__(self, *a, **k):
            k["creationflags"] = k.get("creationflags", 0) | 0x08000000
            super().__init__(*a, **k)

    subprocess.Popen = _VwPopen

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent
DATA = HERE / "assets" / "quran"
CACHE = HERE / "_work" / "quran"
DROPS = HERE / "_drops"
API = "https://api.quran.com/api/v4"
HOSTS = {"api.quran.com", "verses.quran.com", "mirrors.quranicaudio.com"}

RECITERS = [
    (6, "محمود خليل الحصري"),
    (12, "محمود خليل الحصري — معلم"),
    (9, "محمد صديق المنشاوي — مرتل"),
    (8, "محمد صديق المنشاوي — مجود"),
    (2, "عبد الباسط عبد الصمد — مرتل"),
    (1, "عبد الباسط عبد الصمد — مجود"),
    (11, "محمد محمود الطبلاوي"),
    (7, "مشاري راشد العفاسي"),
    (3, "عبد الرحمن السديس"),
    (10, "سعود الشريم"),
    (4, "أبو بكر الشاطري"),
    (5, "هاني الرفاعي"),
]
SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
THEMES = [("cream", "كريمي"), ("night", "ليلي"), ("green", "أخضر")]
TRANSLATION = 20            # Saheeh International — الاستخدام غير التجاري
MAX_AYAT = 60
LEAD, TAIL, RATE = 0.6, 1.0, 44100
BARS = 170

_LETTER = re.compile("[\u0621-\u064a\u0671]")
_TEXT = {}


class Oops(Exception):
    """غلط بيتقال للمستخدم زي ما هو."""


# --------------------------------------------------------------- النص
def surahs():
    return json.loads((DATA / "surahs.json").read_text(encoding="utf-8"))


def _text():
    if not _TEXT:
        f = DATA / "quran-uthmani.txt"
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            p = line.split("|", 2)
            if len(p) == 3 and p[0].isdigit() and p[1].isdigit():
                _TEXT[int(p[0]), int(p[1])] = p[2].strip()
        if len(_TEXT) != 6236:
            n = len(_TEXT)
            _TEXT.clear()
            raise Oops(f"ملف نص القرآن ناقص: {n} آية من ٦٢٣٦")
    return _TEXT


def words(s, a):
    """كلمات الآية. علامة الوقف بتفضل مع الكلمة اللي قبلها، فترقيم
    الكلمات بيطابق ترقيم quran.com (متراجع على الـ٦٢٣٦ آية)."""
    raw = _text().get((s, a))
    if raw is None:
        raise Oops(f"مفيش آية {s}:{a}")
    out = []
    for w in raw.split():
        if _LETTER.search(w) or not out:
            out.append(w)
        else:
            out[-1] += " " + w
    # Tanzil بيحط البسملة في أول الآية ١ من كل سورة غير الفاتحة والتوبة،
    # وهي مش من الآية ولا في ملف تلاوتها.
    if a == 1 and s not in (1, 9):
        out = out[4:]
    return out


def ar_num(n):
    return "".join(chr(0x660 + int(d)) for d in str(n))


# --------------------------------------------------------------- النت
def _get(url):
    u = urllib.parse.urlparse(url)
    if u.scheme != "https" or u.hostname not in HOSTS:
        raise Oops("رابط التلاوة جاي من موقع مش متوقّع")
    err = None
    for _ in range(3):
        try:
            rq = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(rq, timeout=40) as r:
                return r.read()
        except Exception as e:
            err = e
    raise Oops("ماقدرتش أوصل لـquran.com — اتأكد من النت وجرب تاني "
               f"({type(err).__name__})")


def _cached(path, make):
    if path.exists() and path.stat().st_size > 0:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_bytes(make())
    tmp.replace(path)
    return path


def _audio_url(u):
    if u.startswith("//"):
        return "https:" + u
    return u if u.startswith("http") else "https://verses.quran.com/" + u


def recitation(rid, s, a):
    """ملف الآية وتوقيت كلماتها: [(أول كلمة، بعد آخر كلمة، بداية، نهاية)]."""
    d = CACHE / str(rid)
    k = f"{s:03d}{a:03d}"
    j = _cached(d / (k + ".json"),
                lambda: _get(f"{API}/verses/by_key/{s}:{a}?audio={rid}"))
    au = (json.loads(j.read_text(encoding="utf-8"))["verse"].get("audio") or {})
    if not au.get("url"):
        j.unlink(missing_ok=True)
        raise Oops(f"القارئ ده مالوش تسجيل للآية {s}:{a}")
    mp3 = _cached(d / (k + ".mp3"), lambda: _get(_audio_url(au["url"])))
    n = len(words(s, a))
    seg = []
    for x in au.get("segments") or []:
        if len(x) < 4:
            continue
        i, e, t0, t1 = (int(float(v)) for v in x[:4])
        i, e = max(0, i), min(n, e)
        if i < e and t1 > t0:
            seg.append((i, e, t0 / 1000, t1 / 1000))
    seg.sort(key=lambda x: x[2])
    return mp3, seg


def translation(s, a):
    d = CACHE / "tr"
    k = f"{s:03d}{a:03d}"
    f = _cached(d / (k + ".json"), lambda: _get(
        f"{API}/verses/by_key/{s}:{a}?words=true&translations={TRANSLATION}"))
    v = json.loads(f.read_text(encoding="utf-8"))["verse"]
    txt = re.sub(r"<sup.*?</sup>|<[^>]+>", "", v["translations"][0]["text"])
    gloss = [(w.get("translation") or {}).get("text") or ""
             for w in v.get("words") or [] if w.get("char_type_name") == "word"]
    return " ".join(txt.split()), gloss


# ------------------------------------------------------------- الترجمة
def _toks(x):
    x = unicodedata.normalize("NFKD", x)
    x = "".join(c for c in x if not unicodedata.combining(c)).lower()
    return [w[:5] for w in re.findall(r"[a-z]{3,}", x)
            if w not in ("the", "and", "for", "you", "who", "that", "are",
                         "was", "his", "from", "with", "not", "them")]


def chunks(txt, hi=72):
    """يقسّم الترجمة عند علامات الترقيم، وأي جزء طويل عند أقرب مسافة."""
    out = []
    for p in re.split(r"(?<=[.;:,!?])\s+|\s+(?=[-–—]\s)", txt):
        while len(p) > hi:
            n = -(-len(p) // hi)
            at = p.rfind(" ", 0, len(p) // n + 8)
            if at <= 0:
                break
            out.append(p[:at])
            p = p[at + 1:]
        if out and len(out[-1]) + len(p) + 1 <= hi * 0.75 and \
                not out[-1].endswith("."):
            out[-1] += " " + p
        elif p:
            out.append(p)
    return [p for p in (re.sub(r"^[-–—]\s*", "", x) for x in out) if p]


def align(parts, gloss, n):
    """كل جزء ترجمة بيبدأ عند أنهي كلمة عربي.

    المعنى الحرفي لكل كلمة (`gloss`) بيتقارن بكلمات كل جزء، والبرمجة
    الديناميكية بتختار تقسيمة ماشية لقدّام بس. التقسيم بنسبة الطول
    لوحده كان هيعرض ترجمة جملة فوق جملة تانية.
    """
    k = len(parts)
    if k <= 1 or n < k:
        return [round(i * n / max(1, k)) for i in range(k)]
    sets = [set(_toks(p)) for p in parts]
    g = [_toks(x) for x in gloss] + [[]] * n
    total = sum(map(len, parts))
    edge, acc = [], 0
    for p in parts:
        edge.append(acc / total * n)
        acc += len(p)
    bad = float("-inf")
    best = [[bad] * (n + 1) for _ in range(k + 1)]
    back = [[0] * (n + 1) for _ in range(k + 1)]
    best[0][0] = 0.0
    for c in range(k):
        pre = [0.0]
        for w in range(n):
            pre.append(pre[-1] + (1.0 if any(t in sets[c] for t in g[w]) else 0))
        for i in range(c, n):
            if best[c][i] == bad:
                continue
            base = best[c][i] - pre[i] - 0.06 * abs(i - edge[c])
            last = c == k - 1
            for j in ([n] if last else range(i + 1, n - (k - c - 1) + 1)):
                v = base + pre[j]
                if v > best[c + 1][j]:
                    best[c + 1][j], back[c + 1][j] = v, i
    out, j = [], n
    for c in range(k, 0, -1):
        j = back[c][j]
        out.append(j)
    return out[::-1]


# --------------------------------------------------------------- الصوت
def _pcm(path, t0=0.0, t1=None):
    import numpy as np
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0",
           "-ac", "2", "-ar", str(RATE), "-f", "s16le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode or not r.stdout:
        raise Oops(f"ملف التلاوة مش بيتقري: {pathlib.Path(path).name}")
    x = np.frombuffer(r.stdout, dtype="<i2").reshape(-1, 2)
    return x[int(t0 * RATE):None if t1 is None else int(t1 * RATE)]


def _peaks(x):
    import numpy as np
    m = np.abs(x.astype("float32")).max(axis=1)
    out = [float(np.sqrt((p ** 2).mean())) if len(p) else 0.0
           for p in np.array_split(m, BARS)]
    top = max(out) or 1.0
    return [round(max(0.05, (v / top) ** 0.7), 3) for v in out]


def _fill(seg, n, dur):
    """كلمة ناقص توقيتها بتلزق في اللي قبلها بدل ما تفضل باهتة للأبد."""
    seen = {i for s in seg for i in range(s[0], s[1])}
    seg = [list(s) for s in seg]
    for i in range(n):
        if i in seen:
            continue
        # آخر ظهور للكلمة اللي قبلها؛ من غيرها أول مقطع في الآية
        prev = [s for s in seg if s[1] == i]
        nxt = [s for s in seg if s[0] == i + 1]
        if prev:
            prev[-1][1] = i + 1
        elif nxt:
            nxt[0][0] = i
        else:
            raise Oops("توقيت الكلمات ناقص في الآية دي عند القارئ ده — "
                       "جرب قارئ تاني")
    return seg


# --------------------------------------------------------------- البناء
def _plan(sp):
    try:
        s, a1 = int(sp.get("surah")), int(sp.get("from"))
        a2 = int(sp.get("to") or a1)
        w1 = int(sp.get("fromWord") or 1)
        w2 = int(sp.get("toWord") or 0)
    except (TypeError, ValueError):
        raise Oops("اختار السورة والآيات الأول")
    rows = surahs()
    if not 1 <= s <= 114 or not 1 <= a1 <= a2 <= rows[s - 1]["ayat"]:
        raise Oops("رقم الآيات مش مظبوط للسورة دي")
    if a2 - a1 + 1 > MAX_AYAT:
        raise Oops(f"أقصى حاجة {MAX_AYAT} آية في الفيديو الواحد")
    n1, n2 = len(words(s, a1)), len(words(s, a2))
    w2 = w2 or n2
    if not 1 <= w1 <= n1 or not 1 <= w2 <= n2 or (a1 == a2 and w2 < w1):
        raise Oops("كلمة البداية أو النهاية مش مظبوطة")
    bsm = bool(sp.get("basmala")) and a1 == 1 and w1 == 1 and s not in (1, 9)
    return rows[s - 1], s, a1, a2, w1, w2, bsm


def selection(sp):
    """الكلمات المختارة بالترتيب: [(سورة، آية، رقم الكلمة من صفر)]."""
    _, s, a1, a2, w1, w2, bsm = _plan(sp)
    out = [(1, 1, i) for i in range(4)] if bsm else []
    for a in range(a1, a2 + 1):
        lo = w1 - 1 if a == a1 else 0
        hi = w2 if a == a2 else len(words(s, a))
        out += [(s, a, i) for i in range(lo, hi)]
    return out


def _ends(sel, bsm):
    """كل كلمة ومعاها آيتها، ورقم الآية لو هي آخر كلمة فيها."""
    out = []
    for s, a, i in sel:
        ws = words(s, a)
        last = i == len(ws) - 1 and not (bsm and s == 1)
        out.append([ws[i], f"{s}:{a}", ar_num(a) if last else ""])
    return out


def preview(sp):
    """اللي الواجهة بتعرضه: الكلمات المختارة، وكلمات أول وآخر آية."""
    _, s, a1, a2, _, _, bsm = _plan(sp)
    return {"words": _ends(selection(sp), bsm),
            "first": words(s, a1), "last": words(s, a2)}


def compose(sp, edit):
    """بيرجّع (بيانات الكارت، صوت PCM، قايمة ملاحظات)."""
    import numpy as np
    row, s, a1, a2, w1, w2, bsm = _plan(sp)
    sel = selection(sp)
    idx = {k: i for i, k in enumerate(sel)}
    ayat = ([(1, 1)] if bsm else []) + [(s, a) for a in range(a1, a2 + 1)]
    plays, notes = [], []

    if sp.get("src"):
        f = edit.resolve_media(str(sp["src"]))
        if not f:
            raise Oops("مش لاقي ملف التلاوة")
        x = _pcm(f)
        ts = [float(t) for t in sp.get("times") or []]
        if len(ts) != len(sel):
            raise Oops(f"التوقيت متسجل لـ{len(ts)} كلمة من {len(sel)} — "
                       "كمل الضغط لآخر كلمة")
        end = len(x) / RATE
        if any(b <= a for a, b in zip(ts, ts[1:])) or ts[0] < 0 or ts[-1] >= end:
            raise Oops("توقيت الكلمات مش ماشي لقدام — سجله تاني")
        plays = [[t + LEAD, i, i + 1] for i, t in enumerate(ts)]
    else:
        rid = int(sp.get("reciter") or RECITERS[0][0])
        if rid not in dict(RECITERS):
            raise Oops("قارئ مش معروف")
        with concurrent.futures.ThreadPoolExecutor(4) as ex:
            got = list(ex.map(lambda k: recitation(rid, *k), ayat))
            raws = list(ex.map(lambda g: _pcm(g[0]), got))
        parts, at = [], 0.0
        for (ss, a), (_, seg), x in zip(ayat, got, raws):
            dur = len(x) / RATE
            n = len(words(ss, a))
            if not seg:
                raise Oops(f"القارئ ده مالوش توقيت كلمات للآية {a} — "
                           "جرب قارئ تاني")
            seg = _fill(seg, n, dur)
            lo, hi = 0.0, dur
            keep = [g for g in seg if any((ss, a, i) in idx
                                          for i in range(g[0], g[1]))]
            first = [i for i in range(n) if (ss, a, i) in idx]
            if first[0] > 0:
                b = [g[3] for g in seg if g[3] <= keep[0][2]]
                lo = max([0.0, keep[0][2] - 0.15] + b[-1:])
            if first[-1] < n - 1:
                z = keep[-1]
                f2 = [g[2] for g in seg if g[2] >= z[3] - 0.02]
                hi = min([dur, z[3] + 0.25] + f2[:1])
            for g in keep:
                i0 = max(g[0], first[0])
                i1 = min(g[1], first[-1] + 1)
                plays.append([at + g[2] - lo + LEAD,
                              idx[ss, a, i0], idx[ss, a, i1 - 1] + 1])
            y = x[int(lo * RATE):int(hi * RATE)].copy()
            k = min(len(y) // 2, int(0.03 * RATE))   # طرفين ناعمين: من غير طقّة
            if k:
                ramp = np.linspace(0, 1, k)[:, None]
                y[:k] = (y[:k] * ramp).astype("<i2")
                y[-k:] = (y[-k:] * ramp[::-1]).astype("<i2")
            parts.append(y)
            at += len(y) / RATE
        x = np.concatenate(parts)

    start = {}
    for t, i, j in plays:
        for w in range(i, j):
            start.setdefault(w, t)
    ws = _ends(sel, bsm)

    tr = []
    if sp.get("translation", True):
        try:
            with concurrent.futures.ThreadPoolExecutor(4) as ex:
                got = list(ex.map(lambda k: translation(*k), ayat))
        except Oops as e:
            got = []
            notes.append(f"الترجمة ماوصلتش فالفيديو من غيرها: {e}")
        for (ss, a), (txt, gloss) in zip(ayat, got):
            n = len(words(ss, a))
            ps = chunks(txt)
            at = align(ps, gloss, n) + [n]
            for p, b, e in zip(ps, at, at[1:]):
                hit = [idx[ss, a, i] for i in range(b, e) if (ss, a, i) in idx]
                if hit:
                    tr.append([round(start[hit[0]], 3), p])

    card = {
        "ref": {"surah": s, "from": a1, "to": a2, "fromWord": w1, "toWord": w2},
        "surah": row["ar"], "surahEn": row["en"],
        "words": ws,
        "plays": [[round(t, 3), i, j] for t, i, j in plays],
        "tr": tr, "showTr": bool(tr),
        "wave": _peaks(x),
        "from": LEAD, "to": round(LEAD + len(x) / RATE, 3),
        "theme": sp.get("theme") if sp.get("theme") in dict(THEMES) else "cream",
        "credit": str(sp.get("credit") or "").strip()[:60],
    }
    return card, x, notes


def _mod(name):
    """`python -I` بيشيل مجلد السكربت من sys.path."""
    sp = importlib.util.spec_from_file_location("vw_" + name, HERE / (name + ".py"))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def _free(name, edit):
    """عمرنا ما نكتب فوق مشروع موجود."""
    name = re.sub(r'[\\/:*?"<>|]+', "-", name).strip(" .")[:80] or "قرآن"
    base, i = name, 2
    while edit.doc_path(name).exists():
        name, i = f"{base} {i}", i + 1
    return name


def build(sp, edit=None):
    E = edit or _mod("edit")
    w, h = SIZES.get(sp.get("size"), SIZES["9:16"])
    card, x, notes = compose(sp, E)
    r = card["ref"]
    span = f"{r['from']}" + (f"-{r['to']}" if r["to"] != r["from"] else "")
    name = _free(str(sp.get("name") or "").strip()
                 or f"قرآن {card['surah']} {span}", E)

    DROPS.mkdir(exist_ok=True)
    out = DROPS / f"تلاوة - {name}.m4a"
    i = 2
    while out.exists():
        out, i = DROPS / f"تلاوة - {name} ({i}).m4a", i + 1
    # على الأنبوب من غير ملف وسيط: اسم مؤقت مشترك كان بيخلّي بناءين في
    # نفس اللحظة يكتبوا فوق بعض، يعني تلاوة ممكن تدخل على آيات تانية
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar",
                    str(RATE), "-ac", "2", "-i", "-", "-c:a", "aac",
                    "-b:a", "192k", str(out)], input=x.tobytes(), check=True)

    dur = len(x) / RATE
    doc = {
        "schema": E.SCHEMA, "name": name, "w": w, "h": h, "fps": 30,
        "duration": 0.0, "style": dict(E.BRAND),
        "tracks": [
            {"id": "Q1", "kind": "sticker", "name": "القرآن", "clips": [
                {"id": "q1", "t": 0, "dur": round(LEAD + dur + TAIL, 3),
                 # صفر بالظبط بيخفي الكليب عند t=0، فأول فريم كان بيطلع أسود
                 "trans": "fade", "transIn": 0.05, "quran": card}]},
            {"id": "A1", "kind": "audio", "name": "التلاوة", "clips": [
                {"id": "a1", "t": LEAD, "dur": round(dur, 3), "in": 0, "gain": 1,
                 "src": out.relative_to(HERE).as_posix()}]},
        ],
        "rev": 1,
    }
    bad = E.check(doc)
    if bad:
        raise Oops(bad[0])
    E.save(doc)
    return {"name": name, "duration": doc["duration"],
            "words": len(card["words"]), "notes": notes}


def meta():
    return {"surahs": surahs(), "reciters": RECITERS, "themes": THEMES,
            "sizes": list(SIZES), "max": MAX_AYAT}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ref", nargs="?", help="سورة:آية أو سورة:من-إلى")
    ap.add_argument("--reciter", type=int, default=6)
    ap.add_argument("--from-word", type=int, default=1)
    ap.add_argument("--to-word", type=int, default=0)
    ap.add_argument("--size", default="9:16", choices=list(SIZES))
    ap.add_argument("--theme", default="cream", choices=[k for k, _ in THEMES])
    ap.add_argument("--credit", default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--basmala", action="store_true")
    ap.add_argument("--no-translation", action="store_true")
    a = ap.parse_args()
    if not a.ref:
        for i, n in RECITERS:
            print(f"  {i:3d}  {n}")
        return 0
    m = re.fullmatch(r"(\d+):(\d+)(?:-(\d+))?", a.ref)
    if not m:
        raise SystemExit("اكتبها كده: 4:171-173")
    try:
        r = build({"surah": m[1], "from": m[2], "to": m[3] or m[2],
                   "fromWord": a.from_word, "toWord": a.to_word,
                   "reciter": a.reciter, "size": a.size, "theme": a.theme,
                   "credit": a.credit, "name": a.name, "basmala": a.basmala,
                   "translation": not a.no_translation})
    except Oops as e:
        raise SystemExit(f"✗ {e}")
    for n in r["notes"]:
        print("⚠", n)
    print(f"✓ {r['name']} — {r['duration']}ث · {r['words']} كلمة")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
