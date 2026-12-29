"""
make_reels.py — يطلّع ريلز MP4 من reels.json + reel-template.html

الفكرة: القالب بيتكتب مرة واحدة، والمحتوى بيتغيّر من الجيسون.
كل هوك في الريل بيطلع ملف لوحده (عشان تجرّب أكتر من بداية على نفس الفيديو).

التشغيل:
    python make_reels.py            # كل الريلز
    python make_reels.py seafood    # اللي الـ id بتاعه فيه الكلمة دي
"""

import argparse
import html
import io
import json
import pathlib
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
import time

# الطبع بالعربي لازم UTF-8 — بعض التيرمنالات بتفتح بـ cp1252 وبتكسر
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = pathlib.Path(__file__).parent
CFGFILE = HERE / "reels.json"
TPLFILE = HERE / "reel-template.html"
ASSETS = HERE / "assets"
WORK = HERE / "_work"

W, H = 1080, 1920          # مقاس الريل
HFVER = "hyperframes@0.10.21"

# ------------------------------------------------------------------ الفحوصات
for f in (CFGFILE, TPLFILE):
    if not f.exists():
        raise SystemExit(f"ناقص {f.name} جنب السكربت.")
if not (ASSETS / "fonts.css").exists() or not (ASSETS / "gsap.min.js").exists():
    raise SystemExit("ناقص assets/fonts.css أو assets/gsap.min.js — راجع فولدر assets.")

try:
    CFG = json.loads(io.open(CFGFILE, encoding="utf-8").read())
except json.JSONDecodeError as e:
    raise SystemExit(f"reels.json مش JSON سليم — سطر {e.lineno}: {e.msg}")

TPL = io.open(TPLFILE, encoding="utf-8").read()
DEF = CFG.get("defaults", {})
OUT = pathlib.Path(CFG.get("out", HERE / "out"))
OUT.mkdir(parents=True, exist_ok=True)

TEMPLATES = {
    "classic": "Original layout",
    "editorial": "Editorial image and lower-third",
    "split": "Framed visual above the headline",
    "kinetic": "Centered typography with punch-in motion",
    "showcase": "Framed product spotlight",
}

# ------------------------------------------- مكتبة التمبلتس البصرية
TPLDIR = HERE / "templates"
ALIASES = {}            # الاسم العربي ← الاسم المختصر
PRESETS = {}            # الاسم المختصر ← الجيسون بتاعه


def load_library():
    """بيضيف البريستس اللي في templates/presets لقايمة التمبلتس."""
    pdir = TPLDIR / "presets"
    if not pdir.exists():
        return ""
    for f in sorted(pdir.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise SystemExit(f"بريست مكسور: {f.name} — {e.msg}")
        PRESETS[d["name"]] = d
        TEMPLATES[d["name"]] = d.get("title", d["name"])
        if d.get("title"):
            ALIASES[d["title"]] = d["name"]
    css = TPLDIR / "_compiled.css"
    if not css.exists():
        raise SystemExit("مفيش templates/_compiled.css — شغّل: python -I templates/build.py --css")
    return css.read_text(encoding="utf-8")


TPLCSS = load_library()


def resolve(name):
    """يقبل الاسم المختصر أو العربي."""
    return ALIASES.get(name, name)


def esc(s):
    """نص آمن جوه HTML. *كلمة* بتبقى <em> بلون البراند،
    والسطر بيتلف في <span> عشان كبسولات التمبلتس."""
    parts, out, on = str(s).split("*"), [], False
    for seg in parts:
        seg = html.escape(seg, quote=False)
        out.append(f"<em>{seg}</em>" if on else seg)
        on = not on
    return f"<span>{''.join(out)}</span>"


def clip(tag, eid, cls, start, dur, track, text):
    """عنصر واحد على التايم لاين بصيغة هايبرفريمز."""
    return (f'      <{tag} id="{eid}" class="clip {cls}" '
            f'data-start="{start:.2f}" data-duration="{dur:.2f}" '
            f'data-track-index="{track}">{esc(text)}</{tag}>')


def anim(eid, start, dur, rise=48, template="classic"):
    """ظهور بصعود وتلاشي، وخروج هادي قبل النهاية."""
    if template == "kinetic":
        return (f'      tl.fromTo("#{eid}", {{opacity:0, scale:0.83}}, '
                f'{{opacity:1, scale:1, duration:0.4, ease:"back.out(1.15)"}}, {start:.2f});'
                f' tl.to("#{eid}", {{opacity:0, duration:0.22}}, {start + dur - 0.22:.2f});')
    a = (f'      tl.fromTo("#{eid}", {{opacity:0, y:{rise}, filter:"blur(10px)"}}, '
         f'{{opacity:1, y:0, filter:"blur(0px)", duration:0.55, ease:"power3.out"}}, {start:.2f});')
    b = (f'      tl.to("#{eid}", {{opacity:0, y:-{rise//2}, duration:0.35, '
         f'ease:"power2.in"}}, {start + dur - 0.35:.2f});')
    return a + "\n" + b


def layout_at(template, start):
    """Set the stage layout on the seekable timeline."""
    template = resolve(template) if isinstance(template, str) else template
    if not isinstance(template, str) or template not in TEMPLATES:
        raise ValueError(f"Unknown template: {template!r}. Use --list-templates.")
    return f'      tl.set("#stage", {{attr: {{class: "layout-{template}"}}}}, {start:.2f});'


def build_html(reel, hook, compid):
    """يبني ملف index.html كامل لريل واحد بهوك واحد."""
    template = reel.get("template", DEF.get("template", "classic"))
    dur = float(reel.get("duration", 12))
    beats = sorted(reel.get("beats", []), key=lambda b: float(b["t"]))
    cta = reel.get("cta", "")
    cta_s = float(reel.get("cta_seconds", DEF.get("cta_seconds", 2.5)))
    cta_start = max(0.0, dur - cta_s) if cta else dur

    hook_template = reel.get("hook_template", template)
    body, tl, track = [], [layout_at(hook_template, 0)], 0

    # الهوك: من البداية لحد أول بيت (أو لحد الـCTA لو مفيش بيتس)
    hook_end = float(beats[0]["t"]) if beats else cta_start
    hook_dur = max(0.8, hook_end)
    body.append(clip("h1", "hook", "hook", 0.0, hook_dur, track, hook))
    tl.append(anim("hook", 0.0, hook_dur, rise=64, template=hook_template))
    track += 1

    # البيتس: كل واحد لحد اللي بعده
    for i, b in enumerate(beats):
        start = float(b["t"])
        end = float(beats[i + 1]["t"]) if i + 1 < len(beats) else cta_start
        bdur = max(0.8, end - start)
        body.append(clip("div", f"b{i}", "beat", start, bdur, track, b["text"]))
        beat_template = b.get("template", template)
        tl.append(layout_at(beat_template, start))
        tl.append(anim(f"b{i}", start, bdur, template=beat_template))
        track += 1

    # الدعوة للفعل
    if cta:
        body.append(clip("div", "cta", "cta", cta_start, cta_s, track, cta))
        cta_template = reel.get("cta_template", template)
        tl.append(layout_at(cta_template, cta_start))
        tl.append(anim("cta", cta_start, cta_s, rise=36, template=cta_template))

    # الخلفية: صورة لو مكتوبة في الجيسون، وإلا تدرّج من ألوان البراند
    ground = reel.get("ground", DEF.get("ground", "#1F1E1D"))
    accent = reel.get("accent", DEF.get("accent", "#ED6F5C"))
    img = reel.get("image")
    if img and (HERE / img).exists():
        shutil.copy(HERE / img, WORK / "bg_image")
        bgimg = "background: url(bg_image) center/cover no-repeat;"
    else:
        bgimg = (f"background: radial-gradient(900px 1200px at 30% 20%, {accent}44, transparent 60%),"
                 f" radial-gradient(900px 900px at 75% 85%, {accent}22, transparent 60%), {ground};")

    # صور إضافية: الشخص المعزول وكروت قبل/بعد
    subject_style = deco1 = deco2 = ""
    cut = reel.get("cutout")
    if cut and (HERE / cut).exists():
        shutil.copy(HERE / cut, WORK / "cutout.png")
        subject_style = "background-image:url(cutout.png)"
    pair = reel.get("images") or []
    for i, src in enumerate(pair[:2]):
        if (HERE / src).exists():
            shutil.copy(HERE / src, WORK / f"card{i}.jpg")
            style = f"background-image:url(card{i}.jpg)"
            if i == 0:
                deco1 = style
            else:
                deco2 = style

    out = TPL
    for k, v in {
        "__W__": str(W), "__H__": str(H), "__DUR__": f"{dur:.2f}",
        "__BARW__": str(W - 180), "__COMPID__": compid,
        "__FONTCSS__": "assets/fonts.css",
        "__TEMPLATE__": hook_template, "__GROUND__": ground, "__ACCENT__": accent,
        "__INK__": reel.get("ink", DEF.get("ink", "#FAF7EF")),
        "__BGIMG__": bgimg,
        "__TPLCSS__": TPLCSS,
        "__SUBJECT__": subject_style,
        "__KICKER__": html.escape(str(reel.get("kicker", "")), quote=True),
        "__GHOST__": html.escape(str(reel.get("ghost", "")), quote=True),
        "__DECO1__": deco1, "__DECO2__": deco2,
        "__BODY__": "\n".join(body),
        "__TL__": "\n".join(tl),
    }.items():
        out = out.replace(k, v)

    left = [t for t in ("__W__", "__H__", "__DUR__", "__BODY__", "__TL__") if t in out]
    if left:
        raise RuntimeError(f"توكنز فاضلة في القالب: {left}")
    return out


PREVIEW = HERE / "_work" / "preview"


def build_preview(reel, hook):
    """بيبني نفس الصفحة اللي الرندر بيستعملها، في فولدر لوحده.
    يعني اللي بتشوفه في المعاينة هو اللي هيطلع — نفس القالب ونفس الكود."""
    global WORK
    old = WORK
    PREVIEW.mkdir(parents=True, exist_ok=True)
    WORK = PREVIEW                      # build_html بينسخ الصور جوه WORK
    try:
        prepare_work()
        compid = reel.get("id", "r").replace("-", "_")
        html_text = build_html(reel, hook, compid)
        # التايم لاين بيتعمل paused عشان الرندر بيسحبه فريم فريم.
        # في المعاينة بس بنشغّله ونكرّره.
        html_text = html_text.replace("</body>", f"""<script>
(function () {{
  function go() {{
    var t = window.__timelines && window.__timelines["{compid}"];
    if (!t) return setTimeout(go, 60);
    t.repeat(-1).repeatDelay(0.8).play(0);
  }}
  go();
}})();
</script>
</body>""")
        (PREVIEW / "index.html").write_text(html_text, encoding="utf-8")
    finally:
        WORK = old
    return PREVIEW / "index.html"


def prepare_work():
    """فولدر شغل نضيف، مشروع هايبرفريمز صالح."""
    WORK.mkdir(exist_ok=True)
    (WORK / "hyperframes.json").write_text(json.dumps({
        "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
        "paths": {"blocks": "compositions", "assets": "assets"},
    }, indent=2), encoding="utf-8")
    shutil.copy(ASSETS / "gsap.min.js", WORK / "gsap.min.js")
    wa = WORK / "assets"
    wa.mkdir(exist_ok=True)
    shutil.copy(ASSETS / "fonts.css", wa / "fonts.css")
    if not (wa / "fonts").exists():
        shutil.copytree(ASSETS / "fonts", wa / "fonts")


def mix_audio(video, reel):
    """بيحط التعليق والإيقاع على الريل. من غير ده الريل بيطلع ساكت."""
    vo = reel.get("vo")
    beat = reel.get("beat")
    tracks = []
    for key, src, gain in (("vo", vo, reel.get("vo_gain", 1.0)),
                           ("beat", beat, reel.get("beat_gain", 0.25))):
        if not src:
            continue
        f = pathlib.Path(src)
        if not f.is_absolute():
            f = HERE / src
        if not f.exists():
            print(f"      (مش لاقي {key}: {src})", flush=True)
            continue
        tracks.append((f, float(gain)))
    if not tracks:
        return video

    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(video)]
    for f, _ in tracks:
        cmd += ["-i", str(f)]
    parts, labels = [], ""
    for i, (_, g) in enumerate(tracks, start=1):
        parts.append(f"[{i}:a]volume={g:.3f}[a{i}]")
        labels += f"[a{i}]"
    if len(tracks) > 1:
        parts.append(labels + f"amix=inputs={len(tracks)}:duration=longest:"
                              "normalize=0[mix]")
        last = "[mix]"
    else:
        last = "[a1]"
    parts.append(f"{last}loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    dst = video.with_name(video.stem + "-صوت" + video.suffix)
    cmd += ["-filter_complex", ";".join(parts),
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    # ffmpeg بيعمل ملف صفر بايت وقت الفشل
    if r.returncode != 0 or not dst.exists() or dst.stat().st_size < 10000:
        dst.unlink(missing_ok=True)
        print("      (الصوت ما اتركبش — الريل اتساب من غير صوت)", flush=True)
        return video
    video.unlink(missing_ok=True)
    dst.rename(video)
    return video


TRIES = 3        # كروم بيفشل أحيانًا وسط باتش طويل — نعيد بدل ما الملف يسقط
COOLDOWN = 6     # ثواني راحة قبل إعادة المحاولة عشان كروم يقفل نفسه


def render_one(name):
    """يشغّل هايبرفريمز على _work ويرجّع مسار الـMP4. بيعيد المحاولة لو فشل."""
    rd = WORK / "renders"
    last = ""
    for attempt in range(1, TRIES + 1):
        shutil.rmtree(rd, ignore_errors=True)
        r = subprocess.run(["npx", "--yes", HFVER, "render"],
                           cwd=WORK, capture_output=True, text=True, shell=True)
        mp4s = sorted(rd.glob("*.mp4")) if rd.exists() else []
        if mp4s:
            dest = OUT / f"{name}.mp4"
            shutil.move(str(mp4s[-1]), dest)
            return dest
        last = (r.stderr or r.stdout or "")[-500:]
        if attempt < TRIES:
            print(f"      المحاولة {attempt} فشلت — بعيد بعد {COOLDOWN} ثواني...",
                  flush=True)
            time.sleep(COOLDOWN)
    raise RuntimeError(f"الرندر ما طلّعش ملف بعد {TRIES} محاولات.\n{last}")


# ------------------------------------------------------------------ التشغيل
def main():
    parser = argparse.ArgumentParser(description="Render vertical reels from reels.json.")
    parser.add_argument("filter", nargs="?", help="Filter by reel ID")
    parser.add_argument("--list-templates", action="store_true")
    parser.add_argument("--template", choices=TEMPLATES, help="Override the layout for this run")
    parser.add_argument("--preview", metavar="ID",
                        help="يبني صفحة معاينة بس، من غير رندر")
    parser.add_argument("--hook", type=int, default=1, help="رقم الهوك للمعاينة")
    args = parser.parse_args()
    if args.preview:
        reels = [r for r in CFG.get("reels", [])
                 if r.get("id") == args.preview]
        if not reels:
            raise SystemExit(f"مفيش ريل اسمه {args.preview}")
        reel = reels[0]
        hooks = reel.get("hooks") or [""]
        hook = hooks[min(max(1, args.hook), len(hooks)) - 1]
        print(build_preview(reel, hook))
        return
    if args.list_templates:
        for name, description in TEMPLATES.items():
            print(f"{name}: {description}")
        return
    ONLY = args.filter
    reels = CFG.get("reels", [])
    if args.template:
        reels = [dict(reel, template=args.template) for reel in reels]
    if ONLY:
        reels = [r for r in reels if ONLY.lower() in r.get("id", "").lower()]
        if not reels:
            raise SystemExit(f"مفيش ريل الـ id بتاعه فيه '{ONLY}'.")

    jobs = [(r, h, i) for r in reels for i, h in enumerate(r.get("hooks") or [""], 1)]
    print(f"هيترندر {len(jobs)} ملف من {len(reels)} ريل.\n")

    prepare_work()
    done, failed = [], []

    for n, (reel, hook, hi) in enumerate(jobs, 1):
        rid = reel.get("id", f"reel{n}")
        name = f"{rid}-hook{hi}" if len(reel.get("hooks") or [""]) > 1 else rid
        if args.template:
            name = f"{name}-{args.template}"
        print(f"[{n}/{len(jobs)}] {name} ...", end=" ", flush=True)
        t0 = time.time()
        try:
            (WORK / "index.html").write_text(
                build_html(reel, hook, rid.replace("-", "_")), encoding="utf-8")
            dest = render_one(name)
            dest = mix_audio(dest, reel)
            mb = dest.stat().st_size / 1024 / 1024
            print(f"تمام — {time.time()-t0:.0f} ثانية · {mb:.1f} ميجا")
            done.append(dest)
        except Exception as e:
            print("فشل")
            print(f"      {e}")
            failed.append(name)

    print()
    print(f"خلص: {len(done)} ملف في {OUT}")
    for d in done:
        print(f"   • {d.name}")
    if failed:
        print(f"\nفشل {len(failed)}: {', '.join(failed)}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
