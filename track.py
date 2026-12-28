"""
track.py — الكاميرا تتبع الشخص. اللقطة الثابتة بتبقى متحرّكة.

بتصوّر نفسك والموبايل ثابت وانت بتتحرّك في الكادر، والأداة بتطلّع
حركة كاميرا بتفضل مركّزة عليك — الخلفية هي اللي بتعدّي وراك.

    python -I track.py مونتاج لقطة          # يقيس ويقول
    python -I track.py مونتاج لقطة --apply  # يكتب الحركة
    python -I track.py ملف.mp4 --start 2 --dur 6

المفاتيح:
    --on head|body   نقطة التتبّع — الافتراضي الراس (زي كاب كات)
    --at 0.5         مكان الشخص في الكادر أفقيًا، ٠=يمين ١=شمال
    --dead 0.10      منطقة ميتة: الكاميرا ما تتحركش غير لما يخرج منها
    --zoom auto|1.4  الزووم — auto بيحسب أقل زووم ما يبيّنش فراغ

الرياضة اللي المحرّك بيرسم بيها (`placeMedia` في `ui/engine.html`):
    شاشة = (1-zoom)/2 + panX + u·zoom          · u مكان البكسل في المصدر
فعشان الشخص يقع عند الكسر f:
    panX = f - u·zoom + (zoom-1)/2
وعشان النافذة ما تخرجش برّه المصدر (ده اللي كاب كات بيسمّيه
«fit canvas»):
    |panX| ≤ (zoom-1)/2
    يعني zoom ≥ max( f/umin , (1-f)/(1-umax) )
"""
import argparse
import importlib.util
import json
import pathlib
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = pathlib.Path(__file__).parent
MODEL = HERE / "models" / "rvm_mobilenetv3_fp32.onnx"
EDITS = HERE / "edits"
# عرض التحليل. الموديل بيشتغل على ٢٥٦ أسرع ١٥ مرة من ١٠٨٠،
# ومركز الشخص مابيفرقش بكسل واحد على الكادر الكامل.
ANA_W = 256


def _edit():
    """`python -I` بيشيل مجلد السكربت من sys.path، فالاستيراد العادي
    بيرمي ModuleNotFoundError من غير ما حد يربطه بالـ-I."""
    spec = importlib.util.spec_from_file_location("vw_edit", HERE / "edit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def probe(src):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate",
         "-show_entries", "format=duration", "-of", "json", str(src)],
        capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    st = (d.get("streams") or [{}])[0]
    num, _, den = (st.get("r_frame_rate") or "30/1").partition("/")
    fps = float(num) / float(den or 1)
    return (int(st.get("width") or 0), int(st.get("height") or 0), fps,
            float((d.get("format") or {}).get("duration") or 0))


# ------------------------------------------------------- إيجاد الشخص
def _blob(m, W, last_u, near):
    """أعمدة الشخص الواحد من القناع.

    القناع ممكن يبقى فيه أكتر من شخص. لو أخدنا صندوق القناع كله،
    المركز بيقع **بينهم**: لقطة فيها اتنين واحد عند ٠.٢٧ والتاني
    عند ٠.٧٤ طلعت ٠.٥٠ — الكاميرا بتتبع الفراغ اللي بينهم.

    والاتنين مش لازم يكونوا منفصلين: في اللقطة دي القناع **متصل**
    من أول عمود لآخر عمود (الترابيزة والدراعات بتوصّلهم)، فتقسيم
    بالفجوات مابيشتغلش. اللي بيفرق بينهم **وادي** في ملف الأعمدة:
    القمم ٣٧٠ و٣٢٩ والوادي ١١٤.
    """
    import numpy as np
    cols = m.sum(0).astype(float)
    occ = np.where(cols > 0)[0]
    if len(occ) < 4:
        return 0, W - 1
    a, b = int(occ[0]), int(occ[-1])
    seg = cols[a:b + 1]
    k = max(3, (b - a) // 25)
    sm = np.convolve(seg, np.ones(k) / k, "same")

    lo, hi = int(len(sm) * 0.15), int(len(sm) * 0.85)
    parts = [(a, b)]
    if hi > lo + 2:
        vi = lo + int(np.argmin(sm[lo:hi]))
        lpk, rpk = sm[:vi].max(initial=0), sm[vi:].max(initial=0)
        # الوادي لازم يبقى أعمق من نص أقصر قمّة، وإلا ده شخص واحد
        if sm[vi] < 0.6 * min(lpk, rpk):
            parts = [(a, a + vi), (a + vi + 1, b)]

    if len(parts) == 1:
        return parts[0]
    ref = last_u if last_u is not None else near
    if ref is None:
        return max(parts, key=lambda r: seg[r[0] - a:r[1] - a + 1].sum())
    return min(parts, key=lambda r: abs((r[0] + r[1]) / 2 / W - ref))


def path_of(src, start, dur, on="head", quiet=False, near=None):
    """مسار الشخص: ليستة (t, u, v) — كسور من عرض وارتفاع المصدر."""
    import numpy as np
    import onnxruntime as ort

    if not MODEL.exists():
        raise SystemExit(f"مفيش موديل العزل: {MODEL}")
    w0, h0, fps, total = probe(src)
    if not w0:
        raise SystemExit(f"ما قدرتش أقرا الملف: {src}")
    dur = float(dur or max(0.1, total - start))
    W = min(ANA_W, w0) // 2 * 2
    H = int(round(W * h0 / w0 / 2)) * 2
    frames = max(1, int(dur * fps))
    if not quiet:
        print(f"بيحلّل {frames} فريم على {W}x{H}…", flush=True)

    dec = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", str(src),
         "-t", f"{dur:.3f}", "-vf", f"scale={W}:{H}:flags=bilinear",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, bufsize=10 ** 8)
    sess = ort.InferenceSession(str(MODEL),
                                providers=["CPUExecutionProvider"])
    rec = [np.zeros((1, 1, 1, 1), np.float32)] * 4
    ratio = np.array([1.0], np.float32)

    out, nbytes, i, t0 = [], W * H * 3, 0, time.time()
    last_u = None
    while True:
        buf = dec.stdout.read(nbytes)
        if len(buf) < nbytes:
            break
        img = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        x = (img.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
        _fgr, pha, *rec = sess.run(None, {
            "src": x, "r1i": rec[0], "r2i": rec[1],
            "r3i": rec[2], "r4i": rec[3], "downsample_ratio": ratio})
        m = pha[0, 0] > 0.5
        t = i / fps
        if m.sum() > (W * H) * 0.004:
            x0, x1 = _blob(m, W, last_u, near)
            sub = m[:, x0:x1 + 1]
            ys = np.where(sub.any(1))[0]
            xs = np.where(sub.any(0))[0] + x0
            u = (xs.min() + xs.max()) / 2 / W
            last_u = u
            if on == "head":
                # الراس: ربع المسافة من قمّة القناع — نفس النقطة
                # اللي الشرح بيقول تحطّها «over the head»
                v = (ys.min() + (ys.max() - ys.min()) * 0.22) / H
            else:
                v = (ys.min() + ys.max()) / 2 / H
            out.append((t, float(u), float(v)))
        else:
            out.append((t, None, None))
        i += 1
        if i % 60 == 0 and not quiet:
            el = time.time() - t0
            print(f"   {i}/{frames} · باقي ~{el / i * (frames - i):.0f}ث",
                  flush=True)
    dec.wait()
    if not out:
        raise SystemExit("ما قدرتش أقرا أي فريم من اللقطة.")
    found = sum(1 for _, u, _ in out if u is not None)
    if found < len(out) * 0.5:
        raise SystemExit(
            f"الشخص ظهر في {found} فريم من {len(out)} بس — "
            "التتبّع محتاج شخص واضح في معظم اللقطة.")
    return out, fps


# ------------------------------------------------------ تنعيم ومنطقة ميتة
def _fill(vals):
    """الفريمات اللي الشخص اختفى فيها بتاخد آخر مكان معروف."""
    last, out = None, []
    for v in vals:
        if v is not None:
            last = v
        out.append(last)
    first = next((v for v in out if v is not None), 0.5)
    return [first if v is None else v for v in out]


def _smooth(vals, n):
    """متوسط متحرّك. المركز الخام بيرجف فريم لفريم — من غير تنعيم
    الكاميرا بتترعش والريل بيبان آلي."""
    if n < 2:
        return list(vals)
    out, half = [], n // 2
    for i in range(len(vals)):
        a, b = max(0, i - half), min(len(vals), i + half + 1)
        out.append(sum(vals[a:b]) / (b - a))
    return out


def _deadzone(vals, dead):
    """الكاميرا بتقف مكانها لحد ما الشخص يخرج من شريط في النص.
    ده اللي بيخلّيها تبان كاميرامان مش سيرفو — وكمان بيقلّل الزووم
    المطلوب، لأن مدى حركة الكاميرا بيبقى أصغر من مدى حركة الشخص."""
    if dead <= 0:
        return list(vals)
    cam, out = vals[0], []
    for v in vals:
        if v > cam + dead:
            cam = v - dead
        elif v < cam - dead:
            cam = v + dead
        out.append(cam)
    return out


def _simplify(ts, xs, ys, tol=0.004):
    """بيقلّل النقط: نقطة كل ما المسار يبعد عن الخط المستقيم.
    مفتاح لكل فريم بيعمل مستند ضخم من غير فايدة."""
    keep = [0]
    i = 0
    while i < len(ts) - 1:
        j = i + 1
        while j < len(ts):
            k, bad = i + 1, False
            while k < j:
                r = (ts[k] - ts[i]) / (ts[j] - ts[i] or 1)
                if (abs(xs[i] + (xs[j] - xs[i]) * r - xs[k]) > tol or
                        abs(ys[i] + (ys[j] - ys[i]) * r - ys[k]) > tol):
                    bad = True
                    break
                k += 1
            if bad:
                break
            j += 1
        keep.append(j - 1)
        i = j - 1
    if keep[-1] != len(ts) - 1:
        keep.append(len(ts) - 1)
    return sorted(set(keep))


# ------------------------------------------------------------ الحساب
def plan(pts, fps, at="auto", atv="auto", dead=0.10, zoom="auto",
         smooth=0.35):
    """بيحوّل مسار الشخص لنقط `camk`."""
    ts = [t for t, _, _ in pts]
    us = _deadzone(_smooth(_fill([u for _, u, _ in pts]),
                           max(1, int(smooth * fps))), dead)
    vs = _deadzone(_smooth(_fill([v for _, _, v in pts]),
                           max(1, int(smooth * fps))), dead * 1.4)

    umin, umax = min(us), max(us)
    vmin, vmax = min(vs), max(vs)

    # مكان الشخص في الكادر. `auto` بيختار المكان اللي **بيقلّل**
    # الزووم: من f/umin = (1-f)/(1-umax) يطلع
    #     f = umin / (1 - umax + umin)   وبعدها   zoom = 1/(1-umax+umin)
    # يعني شخص واقف مكانه بياخد زووم ١.٠٠ ويفضل مكانه، وشخص بيتنطّ
    # من ٠.٣ لـ٠.٧ بياخد ١.٦٧ وبيبقى في النص. لو حطّينا ٠.٥ على طول،
    # شخص واقف عند ٠.٧٧ كان بياخد **٢.١٤×** — قصّة مش محتاجينها.
    at = (umin / (1 - umax + umin)) if at == "auto" else float(at)
    atv = (vmin / (1 - vmax + vmin)) if atv == "auto" else float(atv)

    # أقل زووم ما يخلّيش النافذة تخرج برّه المصدر — «fit canvas»
    need = max(at / max(umin, 1e-6), (1 - at) / max(1 - umax, 1e-6),
               atv / max(vmin, 1e-6), (1 - atv) / max(1 - vmax, 1e-6), 1.0)
    z = need if zoom == "auto" else float(zoom)
    lim = (z - 1) / 2

    xs, ys, clipped = [], [], 0
    for u, v in zip(us, vs):
        # panX = f - u·zoom + (zoom-1)/2  — مشتقّة من `placeMedia`
        px = at - u * z + lim
        py = atv - v * z + lim
        cx = max(-lim, min(lim, px))
        cy = max(-lim, min(lim, py))
        # «محدود» يعني القيمة **اتغيّرت**. القيمة اللي على الحدّ
        # بالظبط هي الناتج الصح للزووم المحسوب، مش مشكلة — أول
        # نسخة كانت بتنبّه على ١٨٠ فريم من ١٨٠ وكلهم سليمين.
        if abs(cx - px) > 1e-6 or abs(cy - py) > 1e-6:
            clipped += 1
        xs.append(cx)
        ys.append(cy)

    idx = _simplify(ts, xs, ys)
    camk = [{"t": round(ts[i], 3), "zoom": round(z, 4),
             "panX": round(xs[i], 4), "panY": round(ys[i], 4)} for i in idx]
    return {
        "camk": camk, "zoom": z, "need": need,
        "u": (umin, umax), "v": (vmin, vmax),
        "move": (max(xs) - min(xs), max(ys) - min(ys)),
        "at": at, "atv": atv, "clipped": clipped,
        "frames": len(ts),
    }


def report(r, quiet=False):
    if quiet:
        return
    print(f"\nالشخص اتحرّك أفقيًا {r['u'][0]:.2f}→{r['u'][1]:.2f} "
          f"ورأسيًا {r['v'][0]:.2f}→{r['v'][1]:.2f} من المصدر")
    print(f"مكانه في الكادر: {r['at']:.2f} أفقي · {r['atv']:.2f} رأسي")
    print(f"أقل زووم ما يبيّنش فراغ: {r['need']:.2f}×  "
          f"(المستعمل {r['zoom']:.2f}×)")
    print(f"حركة الكاميرا: {r['move'][0]:.3f} أفقي · "
          f"{r['move'][1]:.3f} رأسي")
    print(f"{len(r['camk'])} نقطة من {r['frames']} فريم")
    if r["clipped"]:
        print(f"⚠ {r['clipped']} فريم اتحدّوا عند الحافة — "
              "الشخص خرج برّه اللي الزووم ده يقدر يلحقه. "
              "زوّد `--zoom` أو `--dead`.")


def main(argv=None):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("target", help="اسم مونتاج أو ملف فيديو")
    ap.add_argument("clip", nargs="?", help="رقم اللقطة جوه المونتاج")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--dur", type=float, default=None)
    ap.add_argument("--on", choices=["head", "body"], default="head")
    ap.add_argument("--at", default="auto",
                    help="مكانه أفقيًا — auto بيقلّل الزووم، أو رقم")
    ap.add_argument("--atv", default="auto")
    ap.add_argument("--dead", type=float, default=0.10)
    ap.add_argument("--smooth", type=float, default=0.35)
    ap.add_argument("--zoom", default="auto")
    ap.add_argument("--near", type=float, default=None,
                    help="مين تتبع لو فيه أكتر من شخص — كسر من العرض")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    ed = _edit()
    doc = clip = None
    if a.clip:
        doc = ed.load(a.target)
        for tr in doc.get("tracks", []):
            for c in tr.get("clips", []):
                if c.get("id") == a.clip:
                    clip = c
        if clip is None:
            raise SystemExit(f"مفيش لقطة اسمها {a.clip} في {a.target}")
        src = ed.resolve_media(clip.get("src", ""))
        start = float(clip.get("in") or 0)
        dur = float(clip.get("dur") or 0)
    else:
        src = a.target
        start, dur = a.start, a.dur

    pts, fps = path_of(src, start, dur, a.on, quiet=a.json, near=a.near)
    r = plan(pts, fps, at=a.at, atv=a.atv, dead=a.dead,
             zoom=a.zoom, smooth=a.smooth)
    if not a.json:
        report(r)

    if a.apply:
        if clip is None:
            raise SystemExit("--apply محتاج مونتاج ولقطة.")
        clip["camk"] = r["camk"]
        clip.pop("zoom", None)
        clip.pop("panX", None)
        clip.pop("panY", None)
        bad = ed.check(doc)
        if bad:
            if a.json:
                print(json.dumps({"error": bad[0]}, ensure_ascii=False))
            else:
                print("\n✗ الفحص رفض:")
                for b in bad[:5]:
                    print("  ", b)
            return 1
        ed.save(doc)
        if not a.json:
            print(f"\n✓ اتكتبت على {a.clip} في {a.target}")
    elif not a.json:
        print("\n(ما اتكتبش حاجة — زوّد `--apply`)")
    if a.json:
        print(json.dumps(r, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
