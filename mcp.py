#!/usr/bin/env python
"""فيديو واي كسيرفر MCP — أي عميل AI يقدر يشغّل الإيديتور.

خفيف بالمعنى الحرفي: مكتبة قياسية بس، ملف واحد، ومفيش أي تسطيب.
الناقل stdio وسطر JSON لكل رسالة — ده كل بروتوكول MCP على stdio.

التشغيل:  python -I -X utf8 mcp.py

كل اللي بيتعمل بيعدّي على `check()` بتاعة `edit.py` الأول، فمفيش
عميل يقدر يحفظ مستند مكسور. و`frame` بيرجّع **صورة** من نفس محرّك
الرندر — يعني الـAI بيشوف اللي هيترندر مش بيخمّنه.
"""
import sys, os, json, base64, pathlib, importlib.util, io, contextlib, subprocess

# نافذة كومند سودا لكل عملية ابن لو الأب من غير كونسول — والسيرفر
# ده دايمًا من غير كونسول لإنه بيتشغّل من عميل.
if sys.platform == "win32":
    _Popen = subprocess.Popen
    class _Quiet(_Popen):
        def __init__(self, *a, **k):
            k["creationflags"] = k.get("creationflags", 0) | 0x08000000
            super().__init__(*a, **k)
    subprocess.Popen = _Quiet

HERE = pathlib.Path(__file__).parent

def _mod(name):
    """`-I` بيشيل مجلد السكربت من sys.path — فالتحميل بالمسار."""
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    with contextlib.redirect_stdout(sys.stderr):
        spec.loader.exec_module(m)
    return m

E = _mod("edit")

# ——— الأدوات ———————————————————————————————————————————————

def t_montages():
    out = []
    for f in sorted(E.EDITS.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        n = sum(len(t.get("clips", [])) for t in d.get("tracks", []))
        out.append({"name": d.get("name", f.stem),
                    "duration": round(float(d.get("duration", 0)), 2),
                    "clips": n, "rev": d.get("rev", 0)})
    return out

def _notes(doc):
    """الكلام اللي المستخدم كتبه على الكليبات، بتوقيته — ده اللي
    بيخلّي الطلب مربوط بمكانه في التايم لاين مش عايم."""
    out = []
    for tr in doc.get("tracks", []):
        for c in tr.get("clips", []):
            for key in ("cmt", "ask"):
                v = c.get(key)
                if isinstance(v, str) and v.strip():
                    out.append({"track": tr.get("name") or tr.get("id"),
                                "clip": c.get("id"), "t": c.get("t"),
                                "kind": key, "text": v})
    return sorted(out, key=lambda x: (x["t"] or 0))

def t_read(name):
    doc = E.load(name)
    with contextlib.redirect_stdout(sys.stderr):
        w = E.warn(doc) or []
    return {"doc": doc, "notes": _notes(doc), "warn": w}

def t_write(name, doc):
    # `check` بيفترض الشكل، فمستند مكسور بيرمي AttributeError بدل ما
    # يترفض. حارس الشكل قبلها بيدّي رسالة مفهومة.
    if not isinstance(doc, dict) or not isinstance(doc.get("tracks"), list):
        return {"ok": False, "errors": ["المستند لازم يبقى كائن فيه tracks ليستة"]}
    for tr in doc["tracks"]:
        if not isinstance(tr, dict) or not isinstance(tr.get("clips", []), list):
            return {"ok": False, "errors": ["كل تراك كائن وclips بتاعه ليستة"]}
    doc["name"] = name
    with contextlib.redirect_stdout(sys.stderr):
        bad = E.check(doc)
        if bad:
            return {"ok": False, "errors": bad}
        doc["rev"] = int(doc.get("rev", 0)) + 1    # عشان النافذة المفتوحة تلاحظ
        E.save(doc)
        return {"ok": True, "rev": doc["rev"],
                "warn": E.warn(doc) or [], "look": E.look_warn(doc) or []}

def t_frame(name, t):
    out = HERE / "_review" / name / f"mcp-{float(t):.2f}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.redirect_stdout(sys.stderr):
        E.frame_at(name, float(t), str(out))
    return out

def t_room(name):
    r = HERE / "_room" / name
    if not r.is_dir():
        return {"exists": False, "path": str(r)}
    o = {"exists": True, "path": str(r)}
    for f in ("brief.md", "notes.md"):
        p = r / f
        o[f[:-3]] = p.read_text(encoding="utf-8") if p.exists() else ""
    for sec in ("ref", "footage", "assets", "sfx"):
        d = r / sec
        o[sec] = sorted(x.name for x in d.iterdir()) if d.is_dir() else []
    return o

def t_render(name):
    with contextlib.redirect_stdout(sys.stderr):
        p = E.render(name, quiet=True)
    p = pathlib.Path(p) if p else (E.EDITS / f"{name}.mp4")
    if not p.exists() or p.stat().st_size < 1000:
        # ffmpeg بيسيب ملف صفر بايت وقت الفشل — الحجم هو الفحص
        return {"ok": False, "path": str(p)}
    return {"ok": True, "path": str(p), "size": p.stat().st_size}

TOOLS = [
 {"name": "montages", "description": "ليستة المونتاجات: الاسم والمدة وعدد الكليبات.",
  "inputSchema": {"type": "object", "properties": {}}},
 {"name": "read_montage",
  "description": "مستند المونتاج كامل + كومنتات المستخدم على الكليبات بتوقيتاتها + التنبيهات.",
  "inputSchema": {"type": "object", "required": ["name"],
                  "properties": {"name": {"type": "string"}}}},
 {"name": "write_montage",
  "description": "يحفظ المستند. بيعدّي على الفحص الأول وبيرفض لو فيه خطأ، وبيرجّع تنبيهات الشكل.",
  "inputSchema": {"type": "object", "required": ["name", "doc"],
                  "properties": {"name": {"type": "string"},
                                 "doc": {"type": "object"}}}},
 {"name": "frame",
  "description": "صورة فريم عند ثانية معيّنة من محرّك الرندر نفسه — ده اللي هيترندر بالظبط.",
  "inputSchema": {"type": "object", "required": ["name", "t"],
                  "properties": {"name": {"type": "string"},
                                 "t": {"type": "number"}}}},
 {"name": "room",
  "description": "غرفة الريل: البريف والملاحظات وليستة الريفرنس والفوتج والأصول والمؤثرات.",
  "inputSchema": {"type": "object", "required": ["name"],
                  "properties": {"name": {"type": "string"}}}},
 {"name": "render", "description": "يرندر المونتاج MP4 ويرجّع مساره. بياخد دقايق.",
  "inputSchema": {"type": "object", "required": ["name"],
                  "properties": {"name": {"type": "string"}}}},
]

def call(name, a):
    if name == "montages":      return t_montages()
    if name == "read_montage":  return t_read(a["name"])
    if name == "write_montage": return t_write(a["name"], a["doc"])
    if name == "room":          return t_room(a["name"])
    if name == "render":        return t_render(a["name"])
    if name == "frame":         return t_frame(a["name"], a["t"])
    raise KeyError(f"مفيش أداة اسمها {name}")

# ——— الناقل ————————————————————————————————————————————————

def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()

def main():
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stderr.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        mid, method = msg.get("id"), msg.get("method")
        if mid is None:
            continue                      # إشعار — مالوش رد
        try:
            if method == "initialize":
                ver = (msg.get("params") or {}).get("protocolVersion") or "2024-11-05"
                send({"jsonrpc": "2.0", "id": mid, "result": {
                    "protocolVersion": ver,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "videoway", "version": "1.0.0"}}})
            elif method == "tools/list":
                send({"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}})
            elif method == "tools/call":
                p = msg.get("params") or {}
                # أي طبع على stdout بيكسر الناقل — كل حاجة تروح stderr
                with contextlib.redirect_stdout(sys.stderr):
                    r = call(p.get("name"), p.get("arguments") or {})
                if isinstance(r, pathlib.Path):      # صورة
                    content = [{"type": "image",
                                "data": base64.b64encode(r.read_bytes()).decode(),
                                "mimeType": "image/png"}]
                else:
                    content = [{"type": "text",
                                "text": json.dumps(r, ensure_ascii=False, indent=1)}]
                send({"jsonrpc": "2.0", "id": mid, "result": {"content": content}})
            elif method == "ping":
                send({"jsonrpc": "2.0", "id": mid, "result": {}})
            else:
                send({"jsonrpc": "2.0", "id": mid,
                      "error": {"code": -32601, "message": f"مفيش method اسمها {method}"}})
        except (Exception, SystemExit) as e:
            send({"jsonrpc": "2.0", "id": mid, "result": {
                "isError": True,
                "content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}]}})

if __name__ == "__main__":
    main()
