"""
polish_reel.py — ياخد فيديو خام ويطلّعه ريل جاهز للنشر.

بيعمل بالترتيب:
  ١. يقص السكتات الطويلة من الصوت (والصورة معاها)
  ٢. يقص الكادر على الجزء المهم ويحطه على خلفية مموّهة ١٠٨٠×١٩٢٠
  ٣. يصلّح الإضاءة والكونتراست والحدّة
  ٤. زووم بطيء داخل اللقطة عشان ما تبقاش ميتة
  ٥. يحرق كابشنز عربية (بتترسم في كروم عشان الحروف توصل صح)
  ٦. يعاير الصوت على -14 LUFS (معيار إنستجرام/تيك توك)

التشغيل:
    python polish_reel.py polish.json
"""

import json
import pathlib
import re
import shutil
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
import tempfile

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent
ASSETS = HERE / "assets"
W, H = 1080, 1920


# --------------------------------------------------------------- أدوات صغيرة
def run(args, **kw):
    return subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", **kw)


def probe(path, entries):
    r = run(["ffprobe", "-v", "error", "-show_entries", entries,
             "-of", "default=nw=1:nk=1", str(path)])
    return [x for x in r.stdout.strip().splitlines() if x]


def duration(path):
    return float(probe(path, "format=duration")[0])


# ------------------------------------------------------------- ١. قص السكتات
def speech_spans(src, noise_db, min_sil, pad):
    """يرجّع قايمة (بداية، نهاية) للأجزاء اللي فيها كلام."""
    r = run(["ffmpeg", "-hide_banner", "-i", str(src),
             "-af", f"silencedetect=noise={noise_db}dB:d={min_sil}",
             "-f", "null", "-"])
    log = r.stderr or ""
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", log)]

    total = duration(src)
    spans, cursor = [], 0.0
    for i, s in enumerate(starts):
        s = max(0.0, s + pad)                 # نسيب شوية هواء قبل القص
        if s > cursor + 0.15:
            spans.append((cursor, s))
        cursor = (ends[i] - pad) if i < len(ends) else total
        cursor = max(0.0, cursor)
    if total > cursor + 0.15:
        spans.append((cursor, total))
    return spans, total


def trim(src, dst, spans):
    sel = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in spans)
    r = run(["ffmpeg", "-hide_banner", "-v", "error", "-i", str(src),
             "-vf", f"select='{sel}',setpts=N/FRAME_RATE/TB",
             "-af", f"aselect='{sel}',asetpts=N/SR/TB",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
             "-c:a", "aac", "-b:a", "192k", "-y", str(dst)])
    if not dst.exists() or dst.stat().st_size == 0:
        raise RuntimeError("القص فشل:\n" + (r.stderr or "")[-500:])


# ------------------------------------------------------------- ١.٥ التثبيت
def stabilize(src, workdir):
    """vidstab على مرّتين: يقيس الاهتزاز الأول، وبعدين يصلّحه."""
    trf = workdir / "transforms.trf"
    out = workdir / "stable.mp4"
    # مسار ويندوز (C:/...) بيكسر الـfilter parser بسبب النقطتين،
    # فبنشغّل ffmpeg جوه الفولدر نفسه وبنستخدم اسم ملف مجرّد.
    esc = "transforms.trf"
    d = run(["ffmpeg", "-hide_banner", "-v", "error", "-i", str(src.resolve()),
             "-vf", f"vidstabdetect=shakiness=8:accuracy=15:result={esc}",
             "-f", "null", "-"], cwd=str(workdir))
    if not trf.exists() or trf.stat().st_size == 0:
        print("      قياس الاهتزاز ما اشتغلش — بكمّل من غيره:\n"
              + (d.stderr or "")[-300:], flush=True)
        return src
    r = run(["ffmpeg", "-hide_banner", "-v", "error", "-i", str(src.resolve()),
             "-vf", (f"vidstabtransform=input={esc}:"
                     f"smoothing=30:zoom=2:optzoom=1:interpol=bicubic"),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
             "-c:a", "copy", "-y", out.name], cwd=str(workdir))
    if not out.exists() or out.stat().st_size == 0:
        print("      التثبيت فشل — بكمّل من غيره:\n"
              + (r.stderr or "")[-300:], flush=True)
        return src
    return out


# ------------------------------------------------------- ١.٧ التفريغ الصوتي
MODELS = HERE / "models"


def srt_time(s):
    h, m, rest = s.split(":")
    sec, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(sec) + int(ms) / 1000


def transcribe(src, workdir, model_name, lang="ar", max_len=42):
    """whisper.cpp جوه ffmpeg — محلي بالكامل، من غير نت ولا API."""
    model = MODELS / model_name
    if not model.exists():
        raise SystemExit(f"مش لاقي الموديل: {model}\n"
                         "نزّله من مستودع whisper.cpp وحطّه في models/")
    # ffmpeg بيكسر على النقطتين في مسار ويندوز، فبنشتغل جوه الفولدر
    shutil.copy(model, workdir / "model.bin")
    run(["ffmpeg", "-hide_banner", "-v", "error", "-i", str(src.resolve()),
         # use_gpu الافتراضي true، وبيعلّق للأبد هنا — لازم 0
         "-af", (f"whisper=model=model.bin:language={lang}:format=srt:"
                 f"destination=out.srt:queue=10:use_gpu=0:max_len={max_len}"),
         "-f", "null", "-"], cwd=str(workdir))

    f = workdir / "out.srt"
    if not f.exists() or f.stat().st_size == 0:
        print("      التفريغ ما طلّعش حاجة — بكمّل من غير كابشنز.", flush=True)
        return []

    caps, prev_end = [], 0.0
    for block in f.read_text(encoding="utf-8", errors="replace").split("\n\n"):
        lines = [x for x in block.strip().splitlines() if x.strip()]
        if len(lines) < 2 or "-->" not in lines[1]:
            continue
        a, b = (x.strip() for x in lines[1].split("-->"))
        try:
            t0, t1 = srt_time(a), srt_time(b)
        except ValueError:
            continue
        text = " ".join(lines[2:]).strip()
        if not text:
            continue
        t0 = max(t0, prev_end)          # الـSRT بيطلع أحيانًا متداخل
        if t1 - t0 < 0.4:
            continue
        caps.append({"t": round(t0, 2), "dur": round(t1 - t0, 2), "text": text})
        prev_end = t1
    return caps


# ------------------------------------------------------------- ٢. الكابشنز
CAP_HTML = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<link href="{fontcss}" rel="stylesheet"><style>
html,body{{margin:0;width:{w}px;height:{h}px;background:transparent;
  font-family:'IBM Plex Sans Arabic',sans-serif}}
.box{{position:absolute;right:80px;left:80px;bottom:{bottom}px;text-align:center}}
.t{{display:inline;font-size:{size}px;line-height:1.5;font-weight:700;color:{ink};
  background:{bg};box-decoration-break:clone;-webkit-box-decoration-break:clone;
  padding:14px 26px;border-radius:18px;
  box-shadow:0 10px 50px #000A}}
</style></head><body><div class="box"><span class="t">{text}</span></div></body></html>"""


def render_captions(caps, style, workdir):
    """يرسم كل كابشن PNG شفاف عن طريق كروم (عشان العربي يتشكّل صح)."""
    from playwright.sync_api import sync_playwright

    fontcss = (ASSETS / "fonts.css").resolve().as_uri()
    out = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": W, "height": H})
        for i, c in enumerate(caps):
            html = CAP_HTML.format(
                fontcss=fontcss, w=W, h=H,
                bottom=style.get("bottom", 420),
                size=style.get("size", 62),
                ink=style.get("ink", "#FFFFFF"),
                bg=style.get("bg", "#1F1E1DE6"),
                text=(c["text"].replace("&", "&amp;")
                      .replace("<", "&lt;").replace(">", "&gt;")))
            f = workdir / f"cap{i:03d}.html"
            f.write_text(html, encoding="utf-8")
            pg.goto(f.resolve().as_uri())
            pg.wait_for_timeout(120)          # الخطوط تحمّل
            png = workdir / f"cap{i:03d}.png"
            pg.screenshot(path=str(png), omit_background=True)
            out.append(png)
        br.close()
    return out


def ramp(keys, axis):
    """يبني تعبير ffmpeg بيتنقّل خطّيًا بين نقاط زمنية (للقص المتحرّك)."""
    ks = sorted(keys, key=lambda k: float(k["t"]))
    expr = str(ks[-1][axis])                       # بعد آخر نقطة: ثابت
    for a, b in reversed(list(zip(ks, ks[1:]))):
        t0, t1 = float(a["t"]), float(b["t"])
        v0, v1 = float(a[axis]), float(b[axis])
        seg = f"{v0}+({v1}-{v0})*(t-{t0})/{max(t1-t0, 0.001):.3f}"
        expr = f"if(lt(t,{t1}),{seg},{expr})"
    return f"if(lt(t,{float(ks[0]['t'])}),{float(ks[0][axis])},{expr})"


# --------------------------------------------------------------- ٣. التركيب
def build(src, dst, cfg, caps_png):
    dur = duration(src)
    g = cfg.get("grade", {})
    push = float(cfg.get("push_in", 0.07))     # زووم بطيء على طول الريل

    crop = cfg.get("crop")
    keys = cfg.get("crop_keys")
    if keys:
        # قص متحرّك: نفس المقاس بس بيتنقّل مع الوقت (الكاميرا اللي بتزحف)
        cw, ch = crop[2], crop[3]
        pre = (f"crop={cw}:{ch}:x='{ramp(keys,'x')}':y='{ramp(keys,'y')}',")
    elif crop:
        pre = f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]},"
        cw, ch = crop[2], crop[3]
    else:
        pre = ""
        cw, ch = (int(x) for x in probe(src, "stream=width,height")[:2])

    fps = eval(probe(src, "stream=r_frame_rate")[0])      # زي 30/1
    fgh = int(round(W * ch / cw / 2)) * 2                 # لازم رقم زوجي
    frames = max(1, int(dur * fps))

    # الزووم البطيء: zoompan هو اللي بيقبل الوقت، مش crop
    motion = (f"scale={W}:{fgh}:flags=lanczos,"
              f"zoompan=z='1+{push}*on/{frames}':d=1:"
              f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
              f"s={W}x{fgh}:fps={fps}")

    fg = (f"[0:v]{pre}setsar=1,split=2[a][b];"
          f"[a]{motion},"
          f"eq=brightness={g.get('brightness',0.05)}:"
          f"contrast={g.get('contrast',1.2)}:"
          f"saturation={g.get('saturation',1.15)},"
          f"unsharp=5:5:{g.get('sharpen',0.7)}[fgv];"
          f"[b]scale={W}:{H}:force_original_aspect_ratio=increase,"
          f"crop={W}:{H},boxblur=45:2,eq=brightness=-0.12:saturation=0.7[bgv];"
          f"[bgv][fgv]overlay=(W-w)/2:{cfg.get('y', 620)}[base]")

    chain, inputs, last = [fg], [], "base"
    for i, (png, c) in enumerate(zip(caps_png, cfg.get("captions", []))):
        inputs += ["-i", str(png)]
        a, b = float(c["t"]), float(c["t"]) + float(c.get("dur", 2.5))
        tag = f"ov{i}"
        chain.append(f"[{last}][{i+1}:v]overlay=0:0:"
                     f"enable='between(t,{a:.2f},{b:.2f})'[{tag}]")
        last = tag

    r = run(["ffmpeg", "-hide_banner", "-v", "error", "-i", str(src)] + inputs +
            ["-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", "0:a",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20",
             "-pix_fmt", "yuv420p",
             "-af", f"loudnorm=I={cfg.get('loudness',-14)}:TP=-1.5:LRA=11",
             "-c:a", "aac", "-b:a", "128k", "-y", str(dst)])
    if not dst.exists() or dst.stat().st_size == 0:
        raise RuntimeError("التركيب فشل:\n" + (r.stderr or "")[-1200:])


# --------------------------------------------------------------- التشغيل
def main():
    if len(sys.argv) < 2:
        raise SystemExit("الاستخدام: python polish_reel.py polish.json")
    cfgfile = pathlib.Path(sys.argv[1])
    if not cfgfile.exists():
        raise SystemExit(f"مش لاقي {cfgfile}")
    cfg = json.loads(cfgfile.read_text(encoding="utf-8"))

    src = pathlib.Path(cfg["in"])
    dst = pathlib.Path(cfg["out"])
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not src.exists():
        raise SystemExit(f"مش لاقي الفيديو: {src}")

    with tempfile.TemporaryDirectory() as td:
        work = pathlib.Path(td)
        stage = src

        ts = cfg.get("trim_silence")
        if ts:
            spans, total = speech_spans(src, ts.get("db", -32),
                                        ts.get("min", 0.45), ts.get("pad", 0.12))
            kept = sum(b - a for a, b in spans)
            if spans and total - kept > 0.3:
                print(f"قص السكتات: {total:.1f}s ← {kept:.1f}s "
                      f"({len(spans)} مقطع، اتشال {total-kept:.1f}s)", flush=True)
                stage = work / "trimmed.mp4"
                trim(src, stage, spans)
            else:
                print("مفيش سكتات تستاهل القص.", flush=True)

        if cfg.get("stabilize"):
            print("بثبّت الكاميرا (مرّتين)...", flush=True)
            stage = stabilize(stage, work)

        caps = cfg.get("captions", [])
        if caps == "auto":
            a = cfg.get("auto_captions", {})
            print("بفرّغ الصوت محليًا...", flush=True)
            caps = transcribe(stage, work, a.get("model", "ggml-medium.bin"),
                              a.get("language", "ar"), a.get("max_len", 42))
            side = pathlib.Path(cfg["out"]).with_suffix(".captions.json")
            side.write_text(json.dumps(caps, ensure_ascii=False, indent=2),
                            encoding="utf-8")
            print(f"طلع {len(caps)} سطر — متحفوظين في {side.name} عشان تصلّحهم",
                  flush=True)
            cfg["captions"] = caps        # build بتقرا من cfg

        pngs = []
        if caps:
            print(f"برسم {len(caps)} كابشن...", flush=True)
            pngs = render_captions(caps, cfg.get("caption_style", {}), work)

        print("بركّب...", flush=True)
        build(stage, dst, cfg, pngs)

    mb = dst.stat().st_size / 1048576
    print(f"\nتمام — {dst}\n{duration(dst):.1f} ثانية · {mb:.1f} ميجا")


if __name__ == "__main__":
    main()
