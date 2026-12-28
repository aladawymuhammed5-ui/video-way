# -*- coding: utf-8 -*-
"""
flow.py — قسم الفلو. الطريقة اللي نجحت، متثبّتة.

التمبلتس بتثبّت **الشكل**. الفلو بيثبّت **الطريقة**: التراكات
وترتيبها، والأرقام المقيسة للتدريج، وطبقات البراند، والخطوات
بالترتيب، والفخاخ اللي وقعنا فيها وإحنا بنعمله.

    python -I flow.py                        # الفلوهات الموجودة
    python -I flow.py اسم-الفلو               # يعرض الفلو كله
    python -I flow.py --pin مونتاج اسم-الفلو  # يثبّت فلو من مونتاج نجح
    python -I flow.py --new مونتاج-جديد اسم-الفلو   # مونتاج بهيكل الفلو
    python -I flow.py --grade مونتاج اسم-الفلو      # يحطّ أرقام التدريج

الفرق بين `--new` و`--grade`: `--new` بيجهّز التراكات وطبقات
البراند وهي فاضية، وانت بتنزّل لقطاتك. `--grade` بيجي بعد كده
ويحطّ التدريج المقيس على كل كليب في التراك المناسب. التدريج
مابيتحطّش في `--new` لإنه مالوش مكان يتحط فيه من غير كليبات.
"""
import json
import pathlib
import re
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent
FLOWS = HERE / "flows"
EDITS = HERE / "edits"
SCHEMA = "videoway.flow.1"


def _edit():
    """`python -I` بيشيل مجلد السكربت من المسار، فالاستيراد العادي بيقع."""
    import importlib.util as iu
    sp = iu.spec_from_file_location("edit", HERE / "edit.py")
    m = iu.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def safe(name):
    nm = (name or "").strip()
    if not nm or "/" in nm or "\\" in nm or nm.startswith("."):
        return None
    return nm


# ------------------------------------------------------------ قراية وكتابة
def flow_path(name):
    return FLOWS / name / "flow.json"


def ls():
    out = []
    if not FLOWS.is_dir():
        return out
    for d in sorted(FLOWS.iterdir()):
        f = d / "flow.json"
        if not f.is_file():
            continue
        try:
            fl = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            out.append({"name": d.name, "error": f"{type(e).__name__}: {e}"})
            continue
        out.append({
            "name": fl.get("name") or d.name,
            "title": fl.get("title") or d.name,
            "note": fl.get("note") or "",
            "from": fl.get("from") or "",
            "tracks": len(fl.get("tracks") or []),
            "steps": len(fl.get("steps") or []),
            "traps": len(fl.get("traps") or []),
            "doc": (d / "flow.md").is_file(),
        })
    return out


def read(name):
    nm = safe(name)
    if nm is None:
        return {"error": "اسم مش سليم"}
    f = flow_path(nm)
    if not f.is_file():
        return {"error": f"مفيش فلو بالاسم ده: {nm}"}
    fl = json.loads(f.read_text(encoding="utf-8"))
    md = f.parent / "flow.md"
    fl["md"] = md.read_text(encoding="utf-8") if md.is_file() else ""
    return fl


# ------------------------------------------------------------------ تثبيت
def _one_grade(clips):
    """التدريج الأساسي للتراك + التنويعات.

    الاختلاف بين الكليبات مش عشوائي عادةً: اللقطة الأساسية ليها
    تدريج والبي-رول ليه تدريج أفتح. اختيار «الأكتر تكرارًا» لوحده
    بيرمي ده، فالتنويعات بتتحفظ ومعاها الملفات اللي عليها —
    عشان اللي بيقرا الفلو يعرف إمتى يستعمل كل واحد.
    """
    seen = {}
    for c in clips:
        g = c.get("grade")
        if not g:
            continue
        k = json.dumps(g, sort_keys=True, ensure_ascii=False)
        e = seen.setdefault(k, {"n": 0, "srcs": set()})
        e["n"] += 1
        if c.get("src"):
            e["srcs"].add(pathlib.Path(c["src"]).name)
    if not seen:
        return None, []
    order = sorted(seen.items(), key=lambda kv: -kv[1]["n"])
    main = json.loads(order[0][0])
    alts = [{"grade": json.loads(k), "clips": v["n"],
             "srcs": sorted(v["srcs"])} for k, v in order[1:]]
    return main, alts


# المفاتيح اللي بتخص الكليب نفسه مش شكله — مابتتثبّتش
CAP_SKIP = ("id", "t", "dur", "text", "src", "in", "srcW", "srcH")


def _cap_shape(clips):
    """شكل الكابشن السايد في التراك + التنويعات.

    ٩٦ كابشن في المستندات كلها بيستعملوا ١٣ شكل بس، وأول تلاتة
    بيغطّوا نصّهم. الشكل ده (المكان والحجم والصندوق والحجاب) هو
    اللي بيتعب في ظبطه، مش الكلام — فهو اللي بيتثبّت.
    """
    seen = {}
    for c in clips:
        sh = {k: v for k, v in c.items() if k not in CAP_SKIP}
        if not sh:
            continue
        k = json.dumps(sh, sort_keys=True, ensure_ascii=False)
        e = seen.setdefault(k, {"n": 0, "ids": []})
        e["n"] += 1
        e["ids"].append(c.get("id"))
    if not seen:
        return None, [], None
    order = sorted(seen.items(), key=lambda kv: -kv[1]["n"])
    top = order[0][1]["n"]
    n = sum(v["n"] for v in seen.values())
    # شكل بيغطّي كابشنين من تسعة مش شكل الفلو — ده كابشنز
    # مفصّلة واحد واحد. لو اتثبّت، `--grade` هيسطّح التسعة كلهم
    # على شكل الاتنين. الشرط: نصّهم على الأقل، وكليبين على الأقل.
    if top < 2 or top * 2 < n:
        return None, [], (f"الكابشنز مفصّلة واحد واحد — أكتر شكل "
                          f"متكرر على {top} من {n}، فمفيش شكل اتثبّت")
    main = json.loads(order[0][0])
    alts = [{"shape": json.loads(k), "clips": v["n"],
             "ids": v["ids"]} for k, v in order[1:]]
    return main, alts, None


def _exposure(g):
    if not g:
        return None
    b = g.get("basic") or {}
    v = b.get("exposure", g.get("exposure"))
    try:
        return float(v)
    except (TypeError, ValueError):
        return None



def _md(fl):
    """flow.md بيتولّد من flow.json كل مرة — فما يقدرش يختلف عنه.
    الكلام كله (الخطوات والليه والفخاخ) متخزّن في الـJSON، فالملف ده
    للقراية بس. ما تعدّلش فيه — عدّل الـJSON."""
    T = chr(96)
    L = [f"# {fl.get('title') or fl['name']}", ""]
    if fl.get("note"):
        L += [fl["note"], ""]
    L += [f"> متولّد من {T}flow.json{T} — ما تعدّلش فيه، عدّل الـJSON.", ""]
    L += [f"**من:** {T}{fl.get('from') or '—'}{T} · "
          f"{fl.get('w')}×{fl.get('h')} · {fl.get('fps')} فريم/ث · "
          f"{fl.get('duration')}ث"]
    if fl.get("separation"):
        L += ["", f"**فصل الشخص عن الخلفية:** {fl['separation']}×"]
    L += ["", "## الطبقات من تحت لفوق", "",
          "| تراك | z | نوع | اسم | كليبات |", "|---|---|---|---|---|"]
    kz = {"video": 0, "text": 1, "sticker": 2}
    for t in sorted(fl.get("tracks") or [],
                    key=lambda x: x.get("z") if x.get("z") is not None
                    else kz.get(x["kind"], 9)):
        z = t.get("z")
        L.append(f"| {T}{t['id']}{T} | {z if z is not None else '—'} | "
                 f"{t['kind']} | {t.get('name','')} | {t.get('clips',0)} |")
    if fl.get("grades"):
        L += ["", "## الأرقام المقيسة", ""]
        for tid, g in fl["grades"].items():
            b = g.get("basic") or {}
            bits = " · ".join(f"{k} {v}" for k, v in b.items() if k != "on")
            L.append(f"- **{tid}** — {bits}")
            if g.get("out"):
                L.append(f"  - out: {g['out']}")
            for alt in (fl.get("variants") or {}).get(tid) or []:
                ab = alt["grade"].get("basic") or {}
                abits = " · ".join(f"{k} {v}" for k, v in ab.items()
                                   if k != "on")
                L.append(f"  - تنويعة ({alt['clips']} كليب · "
                         f"{'، '.join(alt['srcs'])}): {abits}")
    if fl.get("captions"):
        L += ["", "## شكل الكابشن", ""]
        for tid, sh in fl["captions"].items():
            bits = " · ".join(f"{k} {v}" for k, v in sh.items())
            L.append(f"- **{tid}** — {bits}")
            for alt in (fl.get("cap_variants") or {}).get(tid) or []:
                ab = " · ".join(f"{k} {v}" for k, v in alt["shape"].items())
                L.append(f"  - تنويعة ({alt['clips']} كليب · "
                         f"{'، '.join(str(i) for i in alt['ids'])}): {ab}")
    if fl.get("stickers"):
        L += ["", "## طبقات البراند", ""]
        for st in fl["stickers"]:
            L.append(f"- **{st['track']}** — {T}{st['src']}{T}")
    if fl.get("steps"):
        L += ["", "## الخطوات", ""]
        for i, st in enumerate(fl["steps"], 1):
            if isinstance(st, str):
                L.append(f"{i}. {st}")
                continue
            tool = f" — {T}{st['tool']}{T}" if st.get("tool") else ""
            L.append(f"{i}. **{st.get('do','')}**{tool}")
            if st.get("why"):
                L.append(f"   ليه: {st['why']}")
    for key, head in (("checks", "الفحص قبل التسليم"),
                      ("traps", "فخاخ الفلو ده")):
        if not fl.get(key):
            continue
        L += ["", f"## {head}", ""]
        for x in fl[key]:
            L.append(f"- {x if isinstance(x, str) else x.get('do','')}")
    if fl.get("pin_notes"):
        L += ["", "## ملاحظات التثبيت", ""]
        for n in fl["pin_notes"]:
            L.append(f"- {n}")
    return "\n".join(L) + "\n"

def pin(doc_name, flow_name, title=None, note=None):
    """يستخرج الفلو من مستند مونتاج شغّال."""
    nm = safe(flow_name)
    if nm is None:
        return {"error": "اسم فلو مش سليم"}
    E = _edit()
    doc = E.load(doc_name)
    dur = float(doc.get("duration") or E.doc_end(doc))

    tracks, grades, stickers, notes = [], {}, [], []
    variants, captions, cap_variants = {}, {}, {}
    for tr in doc["tracks"]:
        clips = tr.get("clips") or []
        t = {"id": tr["id"], "kind": tr["kind"],
             "name": tr.get("name") or tr["id"], "clips": len(clips)}
        if tr.get("z") is not None:
            t["z"] = tr["z"]
        tracks.append(t)

        if tr["kind"] == "text" and clips:
            sh, salts, why = _cap_shape(clips)
            if why:
                notes.append(f"تراك {tr['id']}: {why}")
            if sh:
                captions[tr["id"]] = sh
                if salts:
                    cap_variants[tr["id"]] = salts
                    n = sum(a["clips"] for a in salts)
                    notes.append(
                        f"تراك {tr['id']}: شكل كابشن أساسي على "
                        f"{len(clips) - n} كليب، و{len(salts)} تنويعة على "
                        f"{n} — اتحفظوا في cap_variants")

        g, alts = _one_grade(clips)
        if g:
            grades[tr["id"]] = g
            if alts:
                variants[tr["id"]] = alts
                n = sum(a["clips"] for a in alts)
                notes.append(
                    f"تراك {tr['id']}: التدريج الأساسي على "
                    f"{len(clips) - n} كليب، و{len(alts)} تنويعة على "
                    f"{n} — اتحفظوا في variants")

        # طبقة براند = ملصق واحد ماشي على طول الريل، مش محتوى
        if tr["kind"] == "sticker" and len(clips) == 1:
            c = clips[0]
            if float(c.get("dur") or 0) >= dur - 1.0 and c.get("src"):
                s = {k: v for k, v in c.items() if k not in ("id", "t", "dur")}
                s["track"] = tr["id"]
                try:
                    rel = pathlib.Path(c["src"]).relative_to(HERE)
                    s["src"] = str(rel).replace("\\", "/")
                except ValueError:
                    s["src"] = c["src"]
                stickers.append(s)

    # رقم توقيع الفلو: فصل الشخص عن الخلفية
    exps = {tid: _exposure(g) for tid, g in grades.items()}
    vids = [t["id"] for t in tracks if t["kind"] == "video"]
    sep = None
    if len(vids) >= 2:
        a, b = exps.get(vids[0]), exps.get(vids[1])
        if a and b:
            sep = round(max(a, b) / min(a, b), 3)

    fl = {
        "schema": SCHEMA, "name": nm,
        "title": title or nm,
        "note": note or "",
        "from": doc.get("name"),
        "w": doc.get("w"), "h": doc.get("h"), "fps": doc.get("fps"),
        "duration": round(dur, 2),
        "style": doc.get("style") or {},
        "tracks": tracks,
        "grades": grades,
        "variants": variants,
        "captions": captions,
        "cap_variants": cap_variants,
        "stickers": stickers,
        "steps": [], "checks": [], "traps": [],
    }
    if sep:
        fl["separation"] = sep
    if notes:
        fl["pin_notes"] = notes

    # الفلو القديم بيحتفظ بالكلام المكتوب بالإيد — التثبيت بيحدّث
    # الأرقام بس، عشان ما يمسحش خطوات وفخاخ اتكتبت على مهل
    old = flow_path(nm)
    if old.is_file():
        try:
            prev = json.loads(old.read_text(encoding="utf-8"))
            for k in ("title", "note", "steps", "checks", "traps"):
                if prev.get(k):
                    fl[k] = prev[k]
        except Exception:
            pass

    d = FLOWS / nm
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "flow.json.tmp"
    tmp.write_text(json.dumps(fl, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    tmp.replace(old)
    (d / "flow.md").write_text(_md(fl), encoding="utf-8")
    return {"ok": True, "name": nm, "path": str(old),
             "tracks": len(tracks), "grades": len(grades),
             "stickers": len(stickers), "separation": sep,
             "notes": notes}


# ------------------------------------------------------------------ تطبيق
def new_doc(flow_name, doc_name):
    """مونتاج جديد بهيكل الفلو — تراكات وطبقات براند، من غير لقطات."""
    fl = read(flow_name)
    if fl.get("error"):
        return fl
    E = _edit()
    base = re.sub(r'[\\/:*?"<>|]', "-", (doc_name or "").strip())[:60]
    if not base:
        return {"error": "اسم المونتاج فاضي"}
    name, i = base, 2
    while E.doc_path(name).exists():
        name, i = f"{base}-{i}", i + 1

    doc = E.new_doc(name, fl.get("w") or 1080, fl.get("h") or 1920,
                    fl.get("fps") or 30)
    if fl.get("style"):
        doc["style"] = dict(fl["style"])
    doc["flow"] = fl["name"]

    doc["tracks"] = []
    for t in fl["tracks"]:
        tr = {"id": t["id"], "kind": t["kind"],
              "name": t.get("name") or t["id"], "clips": []}
        if t.get("z") is not None:
            tr["z"] = t["z"]
        doc["tracks"].append(tr)

    dur = float(fl.get("duration") or 30)
    missing = []
    for s in fl.get("stickers") or []:
        src = HERE / s["src"] if not pathlib.Path(s["src"]).is_absolute() \
            else pathlib.Path(s["src"])
        if not src.exists():
            missing.append(s["src"])
            continue
        c = {k: v for k, v in s.items() if k != "track"}
        c["src"] = str(src).replace("\\", "/")
        c["id"] = s["track"].lower()
        c["t"] = 0
        c["dur"] = round(dur, 2)
        for tr in doc["tracks"]:
            if tr["id"] == s["track"]:
                tr["clips"].append(c)

    doc["rev"] = 1
    E.save(doc)
    return {"ok": True, "name": name, "flow": fl["name"],
            "tracks": len(doc["tracks"]), "missing": missing}


def grade(flow_name, doc_name, apply=False):
    """يحطّ أرقام الفلو على المستند: تدريج اللقطات وشكل الكابشن.

    الكابشن بيتاخد **شكله كله** من الفلو — الكلام بس هو اللي
    بيفضل. لو اتحطّ المفاتيح الناقصة وخلاص، كابشن عليه `plate`
    كان هياخد `box` كمان ويبقى الاتنين فوق بعض.
    """
    fl = read(flow_name)
    if fl.get("error"):
        return fl
    E = _edit()
    doc = E.load(doc_name)
    grades = fl.get("grades") or {}
    caps = fl.get("captions") or {}
    hits, skip = [], []
    for tr in doc["tracks"]:
        g, sh = grades.get(tr["id"]), caps.get(tr["id"])
        if not g and not sh:
            continue
        for c in tr.get("clips") or []:
            if g:
                same = json.dumps(c.get("grade"), sort_keys=True) == \
                    json.dumps(g, sort_keys=True)
                if same:
                    skip.append(c.get("id"))
                    continue
                hits.append({"clip": c.get("id"), "track": tr["id"],
                             "kind": "تدريج", "had": bool(c.get("grade"))})
                if apply:
                    c["grade"] = json.loads(json.dumps(g))
                continue

            cur = {k: v for k, v in c.items() if k not in CAP_SKIP}
            if json.dumps(cur, sort_keys=True, ensure_ascii=False) == \
                    json.dumps(sh, sort_keys=True, ensure_ascii=False):
                skip.append(c.get("id"))
                continue
            hits.append({"clip": c.get("id"), "track": tr["id"],
                         "kind": "كابشن", "had": bool(cur)})
            if apply:
                for k in list(c):
                    if k not in CAP_SKIP:
                        del c[k]
                c.update(json.loads(json.dumps(sh, ensure_ascii=False)))
    if apply and hits:
        E.save(doc)
    return {"ok": True, "doc": doc["name"], "flow": fl["name"],
            "applied": apply, "clips": hits, "already": len(skip)}


# -------------------------------------------------------------------- عرض
def _p(s=""):
    print(s)


def show(name):
    fl = read(name)
    if fl.get("error"):
        _p(fl["error"])
        return 1
    _p(f"=== {fl.get('title') or fl['name']} ===")
    if fl.get("note"):
        _p(fl["note"])
    _p()
    _p(f"من: {fl.get('from') or '—'} · "
       f"{fl.get('w')}×{fl.get('h')} · {fl.get('fps')} فريم/ث · "
       f"{fl.get('duration')}ث")
    if fl.get("separation"):
        _p(f"فصل الشخص عن الخلفية: {fl['separation']}×")
    _p()
    _p("الطبقات من تحت لفوق:")
    for t in sorted(fl.get("tracks") or [],
                    key=lambda x: (x.get("z") if x.get("z") is not None
                                   else {"video": 0, "text": 1,
                                         "sticker": 2}.get(x["kind"], 9))):
        z = t.get("z")
        zs = f"z={z}" if z is not None else "—"
        g = " · تدريج" if (fl.get("grades") or {}).get(t["id"]) else ""
        _p(f"  {t['id']:<4} {zs:<7} {t['kind']:<8} {t.get('name','')}"
           f"  ({t.get('clips', 0)} كليب){g}")
    if fl.get("grades"):
        _p()
        _p("الأرقام المقيسة:")
        for tid, g in fl["grades"].items():
            b = g.get("basic") or {}
            bits = " · ".join(f"{k} {v}" for k, v in b.items() if k != "on")
            _p(f"  {tid}: {bits}")
            if g.get("out"):
                _p(f"       out: {g['out']}")
            for alt in (fl.get("variants") or {}).get(tid) or []:
                ab = alt["grade"].get("basic") or {}
                bits = " · ".join(f"{k} {v}" for k, v in ab.items()
                                  if k != "on")
                _p(f"       تنويعة ({alt['clips']} كليب · "
                   f"{'، '.join(alt['srcs'])}): {bits}")
    if fl.get("captions"):
        _p()
        _p("شكل الكابشن:")
        for tid, sh in fl["captions"].items():
            bits = " · ".join(f"{k} {v}" for k, v in sh.items())
            _p(f"  {tid}: {bits}")
            for alt in (fl.get("cap_variants") or {}).get(tid) or []:
                ab = " · ".join(f"{k} {v}" for k, v in alt["shape"].items())
                _p(f"       تنويعة ({alt['clips']} كليب · "
                   f"{'، '.join(str(i) for i in alt['ids'])}): {ab}")

    if fl.get("stickers"):
        _p()
        _p("طبقات البراند:")
        for s in fl["stickers"]:
            _p(f"  {s['track']}: {s['src']}")
    for key, head in (("steps", "الخطوات"), ("checks", "الفحص"),
                      ("traps", "فخاخ الفلو ده")):
        items = fl.get(key) or []
        if not items:
            continue
        _p()
        _p(head + ":")
        for i, it in enumerate(items, 1):
            if isinstance(it, dict):
                line = it.get("do") or it.get("text") or ""
                tool = f"  [{it['tool']}]" if it.get("tool") else ""
                _p(f"  {i}. {line}{tool}")
                if it.get("why"):
                    _p(f"     ليه: {it['why']}")
            else:
                _p(f"  {i}. {it}")
    if fl.get("pin_notes"):
        _p()
        for n in fl["pin_notes"]:
            _p("  ملاحظة تثبيت: " + n)
    return 0


def main(argv):
    a = list(argv)
    if not a:
        rows = ls()
        if not rows:
            _p("مفيش فلوهات لسه. ثبّت واحد:")
            _p("  python -I flow.py --pin <مونتاج> <اسم-الفلو>")
            return 0
        _p(f"{len(rows)} فلو:")
        for r in rows:
            if r.get("error"):
                _p(f"  {r['name']}: مكسور — {r['error']}")
                continue
            _p(f"  {r['name']:<24} {r['title']}")
            if r["note"]:
                _p(f"  {'':<24} {r['note']}")
            _p(f"  {'':<24} {r['tracks']} تراك · {r['steps']} خطوة · "
               f"{r['traps']} فخ · من {r['from'] or '—'}")
        return 0

    op = a[0]
    if op == "--pin":
        if len(a) < 3:
            _p("الاستعمال: --pin <مونتاج> <اسم-الفلو>")
            return 2
        r = pin(a[1], a[2])
        if r.get("error"):
            _p(r["error"])
            return 1
        _p(f"اتثبّت: {r['path']}")
        _p(f"  {r['tracks']} تراك · {r['grades']} تدريج · "
           f"{r['stickers']} طبقة براند"
           + (f" · فصل {r['separation']}×" if r.get("separation") else ""))
        for n in r.get("notes") or []:
            _p("  " + n)
        _p("  flow.md اتولّد. الخطوات والفخاخ بتتكتب في flow.json")
        return 0

    if op == "--new":
        if len(a) < 3:
            _p("الاستعمال: --new <مونتاج-جديد> <اسم-الفلو>")
            return 2
        r = new_doc(a[2], a[1])
        if r.get("error"):
            _p(r["error"])
            return 1
        _p(f"اتعمل مونتاج «{r['name']}» بهيكل فلو «{r['flow']}» "
           f"({r['tracks']} تراك)")
        for m in r.get("missing") or []:
            _p(f"  ملف براند ناقص، اتساب: {m}")
        return 0

    if op in ("--grade", "--grade-apply"):
        if len(a) < 3:
            _p("الاستعمال: --grade <مونتاج> <اسم-الفلو> [--apply]"
           "  — تدريج اللقطات وشكل الكابشن")
            return 2
        r = grade(a[2], a[1], apply=("--apply" in a or op == "--grade-apply"))
        if r.get("error"):
            _p(r["error"])
            return 1
        if not r["clips"]:
            _p(f"كل الكليبات عليها أرقام الفلو خلاص ({r['already']} كليب)")
            return 0
        _p(("اتحطّ على " if r["applied"] else "هيتحطّ على ")
           + f"{len(r['clips'])} كليب:")
        for c in r["clips"]:
            _p(f"  {c['track']} · {c['clip']} · {c.get('kind','')}"
               + ("  (كان عليه شكل تاني)" if c["had"] else ""))
        if not r["applied"]:
            _p("  زوّد --apply عشان يتكتب")
        return 0

    return show(op)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
