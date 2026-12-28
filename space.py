"""
space.py — المساحة: تخطّط الريل قبل ما تبنيه.

`flows/` بيبصّ **ورا**: بتثبّت طريقة بعد ما الريل ينجح.
المساحة بتبصّ **قدّام**: بتكتب فيها الريل مشهد مشهد قبل ما تبدأ،
وبعدين زرار واحد بيحوّلها مونتاج شغّال.

    python -I space.py                      # المساحات الموجودة
    python -I space.py <اسم>                 # يعرضها
    python -I space.py --new <اسم> [فلو]     # مساحة جديدة
    python -I space.py --build <اسم>         # يحوّلها مونتاج

الملف: `spaces/<اسم>.json`
"""
import argparse
import importlib.util
import io
import json
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = pathlib.Path(__file__).parent
SPACES = HERE / "spaces"
FLOWS = HERE / "flows"
SCHEMA = "videoway.space.1"

# أنواع المشهد. الاسم بيوصف **وظيفته في الريل** مش شكله — ده اللي
# بيخلّي الخطة تتقري من غير ما تفتح المونتاج.
KINDS = {
    "hook":  "الهوك — أول ٣ ثواني",
    "say":   "كلام للكاميرا",
    "broll": "بي-رول فوق الكلام",
    "show":  "عرض / شاشة",
    "end":   "القفلة",
}

CAP_DEFAULT = {"place": "bottom", "y": 430, "size": 84,
               "box": "paper", "hi": "bold"}

# الانتقالات اللي بتتعرض في البورد. `edit.TRANS` فيها ٢١ — دي
# اللي بتتستعمل فعلاً، باسم بيقول شكلها.
TRANS = [
    ("chop",   "قطع حاد"),
    ("fade",   "تلاشي"),
    ("punch",  "بنش-إن (جوّه نفس اللقطة)"),
    ("whip",   "ويب"),
    ("zoom",   "زووم"),
    ("blur",   "ضباب"),
    ("slide",  "زحلقة"),
    ("push",   "دفع"),
    ("wipe-r", "كشف لليمين"),
    ("wipe-l", "كشف للشمال"),
    ("wipe-u", "كشف لفوق"),
    ("grow",   "تكبير"),
    ("match",  "ماتش كَت"),
    ("flow",   "انسياب"),
]


def _mod(name):
    """`python -I` بيشيل مجلد السكربت من sys.path."""
    spec = importlib.util.spec_from_file_location(
        "vw_" + name, HERE / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def slug(s):
    s = re.sub(r"[\\/:*?\"<>|]+", "-", str(s)).strip(" .")
    return s or "مساحة"


def path_of(name):
    return SPACES / (slug(name) + ".json")


def lst():
    if not SPACES.exists():
        return []
    out = []
    for p in sorted(SPACES.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        out.append({"name": d.get("name") or p.stem,
                    "beats": len(d.get("beats") or []),
                    "dur": round(total(d), 2),
                    "flow": d.get("flow") or ""})
    return out


def total(sp):
    return sum(float(b.get("dur") or 0) for b in (sp.get("beats") or []))


def flow_of(name):
    p = FLOWS / str(name) / "flow.json"
    if not name or not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def cap_style(sp):
    """شكل الكابشن: من الفلو لو فيه، وإلا الافتراضي.

    بياخد **كل** مفاتيح الشكل من الفلو زي ما `--grade` بيعمل:
    كابشن بياخد نص شكله بيطلع شكلين فوق بعض.
    """
    fl = flow_of(sp.get("flow"))
    caps = (fl or {}).get("captions")
    # `captions` مفهرسة **باسم التراك**: {"T1": {...}} — مش شكل
    # واحد مسطّح. وممكن تبقى فاضية، لإن الفلو مابيثبّتش شكل كابشن
    # إلا لو نص الكابشنز على الأقل بنفس الشكل.
    if isinstance(caps, dict):
        for v in caps.values():
            if isinstance(v, dict) and v:
                return {k: x for k, x in v.items()
                        if k not in ("text", "t", "dur", "id", "_n")}
    return dict(CAP_DEFAULT)


def new_doc(name, flow=None):
    fl = flow_of(flow)
    return {
        "schema": SCHEMA,
        "name": slug(name),
        "goal": "", "who": "", "never": "",
        "flow": (flow or "") if fl else "",
        "w": int((fl or {}).get("w") or 1080),
        "h": int((fl or {}).get("h") or 1920),
        "fps": int((fl or {}).get("fps") or 30),
        "style": dict((fl or {}).get("style") or
                      {"ground": "#1F1E1D", "ink": "#FAF7EF",
                       "accent": "#ED6F5C"}),
        "beats": [
            {"id": "b1", "kind": "hook", "dur": 2.5,
             "shot": "", "says": "", "src": "", "note": "",
             "trans": "fade"},
        ],
    }


def load(name):
    p = path_of(name)
    if not p.exists():
        raise SystemExit(f"مفيش مساحة اسمها {name}")
    return norm(json.loads(p.read_text(encoding="utf-8")))


def norm(sp):
    """بيملا `trans` الناقص بالافتراضي الفعلي.

    من غير ده، القايمة في البورد بتعرض أول اختيار («قطع حاد»)
    والمشهد مالوش `trans` خالص — فاللي المستخدم شايفه مش اللي
    هيترندر. الافتراضي بيتكتب صريح عشان الاتنين يتطابقوا.
    """
    for i, b in enumerate(sp.get("beats") or []):
        if not str(b.get("trans") or "").strip():
            b["trans"] = "fade" if i == 0 else "chop"
    return sp


def save(sp):
    norm(sp)
    SPACES.mkdir(exist_ok=True)
    p = path_of(sp.get("name"))
    # ملف مؤقت وبعدين استبدال: الفتح بـ"w" بيفضّي الملف **قبل** أي
    # استثناء، فلو حصل غلط في الكتابة الملف بيروح
    t = p.with_suffix(".json.tmp")
    with io.open(t, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(sp, ensure_ascii=False, indent=2) + "\n")
    t.replace(p)
    return p


# ------------------------------------------------------------- الفحص
def check(sp):
    """مشاكل في الخطة نفسها — قبل ما تبقى مونتاج."""
    bad = []
    beats = sp.get("beats") or []
    if not beats:
        bad.append("المساحة فاضية — زوّد مشهد")
    ids = [b.get("id") for b in beats]
    if len(set(ids)) != len(ids):
        bad.append("فيه مشهدين بنفس الرقم")
    for b in beats:
        if float(b.get("dur") or 0) <= 0:
            bad.append(f"{b.get('id')}: المدة صفر")
        # لقطة ١٢ ثانية = تلت الريل على مشهد واحد
        if float(b.get("dur") or 0) > 8:
            bad.append(f"{b.get('id')}: {b['dur']}ث على مشهد واحد — "
                       "طويلة. قسّمها أو اقطع جوّاها")
    return bad


def warn(sp):
    out = []
    t = total(sp)
    if t and not (12 <= t <= 75):
        out.append(f"الريل {t:.1f}ث — برّه المدى اللي بيشتغل "
                   "على إنستجرام وتيك توك (١٢–٧٥ث)")
    beats = sp.get("beats") or []
    if beats and (beats[0].get("kind") != "hook"):
        out.append("أول مشهد مش هوك — أول ٣ ثواني هي اللي بتوقّف "
                   "المتفرّج")
    if beats and float(beats[0].get("dur") or 0) > 4:
        out.append(f"الهوك {beats[0]['dur']}ث — طويل. خلّيه ≤٣")
    n = sum(1 for b in beats if not str(b.get("src") or "").strip())
    if n:
        out.append(f"{n} مشهد من غير مادة — هيترندروا أسود لحد ما "
                   "تحطّ ملفاتهم")
    return out


# --------------------------------------------------------- التحويل
def build(sp, name=None):
    """بيحوّل المساحة لمستند مونتاج شغّال.

    المشهد اللي لسه من غير مادة بياخد **وقته** في التايم لاين
    وكابشنه، من غير لقطة — فبيترندر أسود. ده مقصود: الفجوة باينة
    وبتقولك ناقصك إيه، أحسن من إن الخطة تتزحلق وتبقى غلط.
    """
    E = _mod("edit")
    nm = slug(name or sp.get("name"))
    cap = cap_style(sp)
    vid, txt = [], []
    t, missing = 0.0, 0
    for i, b in enumerate(sp.get("beats") or [], 1):
        dur = float(b.get("dur") or 0)
        if dur <= 0:
            continue
        src = str(b.get("src") or "").strip()
        if src:
            tr = str(b.get("trans") or "").strip() or (
                "chop" if i > 1 else "fade")
            # البنش-إن جوّه نفس اللقطة قطع حاد: التلاشي بين لقطتين
            # من نفس المصدر بيبان **مزدوج**
            ti = 0.02 if tr == "punch" else (0.35 if i > 1 else 0.4)
            vid.append({"id": f"v{i}", "src": src, "t": round(t, 3),
                        "dur": round(dur, 3), "in": 0,
                        "fit": "cover", "trans": tr, "transIn": ti})
        else:
            missing += 1
        says = str(b.get("says") or "").strip()
        if says:
            ct = round(t + 0.25, 3)
            cd = round(max(1.0, dur - 0.45), 3)
            txt.append(dict(cap, id=f"t{i}", t=ct, dur=cd, text=says))
        t += dur

    doc = {
        "schema": "videoway.edit.1",
        "name": nm,
        "w": int(sp.get("w") or 1080),
        "h": int(sp.get("h") or 1920),
        "fps": int(sp.get("fps") or 30),
        "duration": round(t, 3),
        "style": dict(sp.get("style") or {}),
        "tracks": [
            {"id": "V1", "kind": "video", "name": "اللقطات", "z": 0,
             "clips": vid},
            {"id": "T1", "kind": "text", "name": "الكابشنز", "z": 1,
             "clips": txt},
        ],
        "rev": 1,
    }
    bad = E.check(doc)
    if bad:
        return None, bad, missing
    E.save(doc)
    return doc, [], missing


# ------------------------------------------------------------- CLI
def show(sp):
    print(f"\n{sp.get('name')}  ·  {total(sp):.1f}ث  ·  "
          f"{len(sp.get('beats') or [])} مشهد"
          + (f"  ·  فلو: {sp['flow']}" if sp.get("flow") else ""))
    for k in ("goal", "who", "never"):
        if sp.get(k):
            lab = {"goal": "الهدف", "who": "لمين", "never": "ممنوع"}[k]
            print(f"  {lab}: {sp[k]}")
    print()
    t = 0.0
    for b in sp.get("beats") or []:
        d = float(b.get("dur") or 0)
        print(f"  {t:6.2f}  {d:4.1f}ث  {KINDS.get(b.get('kind'), '—'):18s}"
              f"  {b.get('shot') or ''}")
        if b.get("says"):
            print(f"          «{b['says']}»")
        if b.get("note"):
            print(f"          ◆ {b['note']}")
        if not str(b.get("src") or "").strip():
            print("          ⚠ من غير مادة")
        t += d
    for w in warn(sp):
        print(f"\n⚠ {w}")


def main(argv=None):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("name", nargs="?")
    ap.add_argument("flow", nargs="?")
    ap.add_argument("--new", action="store_true")
    ap.add_argument("--build", action="store_true")
    a = ap.parse_args(argv)

    if not a.name:
        rows = lst()
        if not rows:
            print("مفيش مساحات. `--new <اسم>` بيعمل واحدة.")
            return 0
        for r in rows:
            print(f"  {r['name']:28s} {r['dur']:6.1f}ث  "
                  f"{r['beats']} مشهد" +
                  (f"  · فلو {r['flow']}" if r["flow"] else ""))
        return 0

    if a.new:
        sp = new_doc(a.name, a.flow)
        p = save(sp)
        print(f"✓ {p}")
        show(sp)
        return 0

    sp = load(a.name)
    if a.build:
        bad = check(sp)
        if bad:
            print("✗ الخطة فيها مشاكل:")
            for b in bad:
                print("  ", b)
            return 1
        doc, bad, missing = build(sp)
        if bad:
            print("✗ المونتاج اترفض:")
            for b in bad[:5]:
                print("  ", b)
            return 1
        print(f"✓ اتعمل مونتاج {doc['name']} — {doc['duration']}ث · "
              f"{len(doc['tracks'][0]['clips'])} لقطة · "
              f"{len(doc['tracks'][1]['clips'])} كابشن")
        if missing:
            print(f"⚠ {missing} مشهد لسه من غير مادة — وقتهم محجوز "
                  "وهيترندر أسود")
        return 0

    show(sp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
