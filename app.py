"""
app.py — واجهة محلية لأداة الريلز.

    python app.py

بيقوم سيرفر على http://localhost:8760 ويفتح المتصفح.
المكتبة القياسية بس — مفيش أي تسطيب.

    python app.py --selftest     يفحص نفسه ويقفل
    python app.py --no-open      من غير ما يفتح المتصفح
"""

import json
import mimetypes
import pathlib
import re
import subprocess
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

# ملفات مسموح نقراها عن طريق /file — أي حاجة برّه دي بتترفض
SERVE_ROOTS = [HERE / "assets", HERE / "templates", HERE / "_thumbs"]

JOBS = {}           # job_id -> dict
JOB_LOCK = threading.Lock()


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
        f = filedialog.askopenfilename(
            filetypes=[("فيديو", "*.mp4 *.mov *.mkv *.webm"), ("الكل", "*.*")])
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
        prev = HERE / "templates" / "previews" / f"{f.stem}.png"
        items.append({
            "id": f.stem,
            "name": j.get("name_ar") or j.get("name") or f.stem,
            "preview": f"/file?p={urllib.parse.quote(str(prev))}" if prev.exists() else None,
        })
    return items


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


def outputs():
    d = out_dir()
    if not d.exists():
        return []
    items = []
    for f in sorted(d.glob("*.mp4"), key=lambda x: -x.stat().st_mtime):
        t = thumb_for(f)
        items.append({
            "name": f.name,
            "path": str(f),
            "mb": round(f.stat().st_size / 1048576, 1),
            "when": time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime)),
            "thumb": f"/file?p={urllib.parse.quote(str(t))}" if t else None,
        })
    return items


# ------------------------------------------------------------------ الرندر
def start_job(kind, target):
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

    def send_bytes(self, b, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def send_file(self, path: pathlib.Path):
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/javascript":
            ctype += "; charset=utf-8"
        self.send_bytes(path.read_bytes(), ctype)

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        p = u.path

        try:
            if p == "/favicon.ico":
                return self.send_file(HERE / "assets" / "brand" / "videoway.ico")

            if p in ("/", "/index.html"):
                return self.send_file(UI / "index.html")

            if p in ("/app.js", "/app.css"):
                return self.send_file(UI / p.lstrip("/"))

            if p == "/assets/fonts.css" or p.startswith("/assets/"):
                f = (HERE / p.lstrip("/")).resolve()
                if HERE / "assets" in f.parents or f.parent == HERE / "assets":
                    if f.exists():
                        return self.send_file(f)
                return self.send_error(404)

            if p == "/api/config":
                return self.send_json(load_cfg())

            if p == "/api/polish":
                return self.send_json(load_polish())

            if p == "/api/pick":
                kind = (q.get("kind") or ["video"])[0]
                return self.send_json({"path": pick_file(kind)})

            if p == "/api/presets":
                return self.send_json(presets())

            if p == "/api/outputs":
                return self.send_json(outputs())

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
                allowed = list(SERVE_ROOTS) + [out_dir().resolve()]
                if not any(r == f or r in f.parents for r in allowed):
                    return self.send_error(403, "برّه المسارات المسموحة")
                if not f.exists():
                    return self.send_error(404)
                return self.send_file(f)

            return self.send_error(404)

        except FileNotFoundError as e:
            return self.send_json({"error": f"ملف ناقص: {e}"}, 500)
        except Exception as e:
            return self.send_json({"error": str(e)}, 500)

    # --------------------------------------------------------------- POST
    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode("utf-8") if n else "{}"
        try:
            data = json.loads(body)
        except Exception:
            return self.send_json({"error": "البيانات مش JSON سليم"}, 400)

        try:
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
                d = out_dir()
                if d.exists():
                    subprocess.Popen(["explorer", str(d)])
                return self.send_json({"ok": True})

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


def main():
    if "--selftest" in sys.argv:
        return selftest()

    for f in ("index.html", "app.js", "app.css"):
        if not (UI / f).exists():
            raise SystemExit(f"ناقص ui/{f} — الواجهة مش كاملة.")

    url = f"http://localhost:{PORT}"
    app_mode = "--app" in sys.argv

    # لو فيه نسخة شغّالة، ما نقومش تانية — نفتح نافذة عليها وخلاص.
    # فحص المنفذ ده موثوق، على عكس طلب HTTP اللي ممكن يعدّي على بروكسي ويندوز.
    try:
        srv = Server(("127.0.0.1", PORT), H)
    except OSError:
        print("فيه نسخة شغّالة — بفتح نافذة عليها.")
        if "--no-open" not in sys.argv:
            open_app_window(url)
        return

    print(f"فيديو واي شغّال على {url}")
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
