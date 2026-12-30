#!/usr/bin/env python
"""قبل / بعد — نسختين جنب بعض بنفس المؤشر، والفرق **مقيس**.

مش بس تبصّ بعينك: كل علامة بتجيب معاها فرق السطوع والتشبّع والدفا
وحياد الأبيض بين النسختين. ده اللي بيفرّق بين «حاسس إنها أدفى»
وبين «أدفى بـ8.3».

العلامات: لو واحد من الاتنين رندر مونتاج، بتتاخد من **بدايات
اللقطات** في مستنده — فكل علامة قطع حقيقي مش رقم مستدير. وإلا
بتتوزّع بالتساوي.

    python -I compare.py A.mp4 B.mp4 [--marks 1,3,4.5]
"""
import sys, os, json, hashlib, pathlib, subprocess, argparse, urllib.parse
sys.stdout.reconfigure(encoding="utf-8")

if sys.platform == "win32":
    _Popen = subprocess.Popen
    class _Quiet(_Popen):
        def __init__(self, *a, **k):
            k["creationflags"] = k.get("creationflags", 0) | 0x08000000
            super().__init__(*a, **k)
    subprocess.Popen = _Quiet

import numpy as np

HERE = pathlib.Path(__file__).parent
CMP = HERE / "_review" / "_cmp"
EDITS = HERE / "edits"
DROPS = HERE / "_drops"


def dur(f):
    try:
        return float(subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(f)]).decode().strip())
    except Exception:
        return 0.0


def vids():
    """الفيديوهات اللي ينفع تتقارن — الناتج والمونتاجات والمسحوب."""
    seen, out = set(), []
    for d, tag in ((HERE / "_out", "ناتج"), (EDITS, "مونتاج"), (DROPS, "مسحوب")):
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.mp4"), key=lambda x: -x.stat().st_mtime):
            if f.resolve() in seen:
                continue
            seen.add(f.resolve())
            out.append({"name": f.name, "where": tag, "path": str(f),
                        "mb": round(f.stat().st_size / 1048576, 1),
                        "dur": round(dur(f), 2)})
    return out


def _marks(a, b, n=11):
    """بدايات اللقطات لو فيه مستند، وإلا توزيع بالتساوي."""
    D = min(dur(a), dur(b))
    for f in (a, b):
        j = EDITS / (pathlib.Path(f).stem + ".json")
        if not j.exists():
            continue
        try:
            doc = json.loads(j.read_text(encoding="utf-8"))
        except Exception:
            continue
        ts = sorted({round(float(c.get("t", 0)) + 0.25, 2)
                     for tr in doc.get("tracks", [])
                     if tr.get("kind") == "video"
                     for c in tr.get("clips", [])})
        ts = [t for t in ts if 0 <= t < D]
        if len(ts) >= 2:
            return ts
    if D <= 0:
        return []
    return [round(D * (i + 0.5) / n, 2) for i in range(n)]


def _stat(f, t, png=None):
    """نداء ffmpeg **واحد** للقياس والصورة مع بعض.

    كان نداءين لكل علامة لكل فيديو — ١٢ علامة يبقى ٤٨ عملية
    و٣٠ ثانية. الصورة بتتكتب من نفس البكسلات بـPIL."""
    W, H = 300, 533
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(f), "-map", "0:v:0",
         "-frames:v", "1", "-vf", f"scale={W}:{H}", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    if len(raw) < W * H * 3:
        return None
    x = np.frombuffer(raw, np.uint8).reshape(H, W, 3).astype(float)
    if png:
        from PIL import Image
        png.parent.mkdir(parents=True, exist_ok=True)
        Image.frombytes("RGB", (W, H), raw[:W * H * 3]).save(png, quality=82)
    lum = 0.299 * x[..., 0] + 0.587 * x[..., 1] + 0.114 * x[..., 2]
    mx, mn = x.max(2), x.min(2)
    m = lum >= np.percentile(lum, 95)
    return {"lum": round(float(lum.mean()), 1),
            "sat": round(float(np.where(mx > 0, (mx - mn) / np.maximum(mx, 1), 0).mean() * 100), 1),
            "warm": round(float(x[..., 0].mean() - x[..., 2].mean()), 1),
            "white": round(float(x[..., 0][m].mean() - x[..., 2][m].mean()), 1)}


def _u(p):
    """المسار فيه عربي ومسافات — من غير ترميز اللينك بيتكسر."""
    if not p:
        return None
    p = pathlib.Path(p)
    if not p.exists():
        return None
    return "/file?p=" + urllib.parse.quote(str(p))


def pair(a, b, marks=None, thumbs=True):
    a, b = str(pathlib.Path(a).resolve()), str(pathlib.Path(b).resolve())
    key = hashlib.md5((a + "|" + b).encode("utf-8")).hexdigest()[:12]
    d = CMP / key
    ms = marks if marks else _marks(a, b)
    # أربع نوى — العلامات مستقلة عن بعضها تمامًا
    from concurrent.futures import ThreadPoolExecutor
    jobs = []
    for i, t in enumerate(ms):
        jobs.append((i, float(t), d / f"a{i:02d}.jpg" if thumbs else None,
                     d / f"b{i:02d}.jpg" if thumbs else None))
    with ThreadPoolExecutor(max_workers=4) as ex:
        res = list(ex.map(lambda j: (j[0], j[1], _stat(a, j[1], j[2]),
                                     _stat(b, j[1], j[3]), j[2], j[3]), jobs))
    rows = []
    for i, t, sa, sb, pa, pb in sorted(res):
        if not sa or not sb:
            continue
        rows.append({
            "t": round(float(t), 2), "a": sa, "b": sb,
            "d": {k: round(sb[k] - sa[k], 1) for k in sa},
            "ua": _u(pa), "ub": _u(pb)})
    # المتوسط — ده الحكم على اللوك ككل مش على لقطة
    avg = {}
    if rows:
        for k in ("lum", "sat", "warm", "white"):
            avg[k] = {"a": round(sum(r["a"][k] for r in rows) / len(rows), 1),
                      "b": round(sum(r["b"][k] for r in rows) / len(rows), 1)}
            avg[k]["d"] = round(avg[k]["b"] - avg[k]["a"], 1)
    return {"a": a, "b": b, "nameA": pathlib.Path(a).name, "nameB": pathlib.Path(b).name,
            "durA": round(dur(a), 2), "durB": round(dur(b), 2),
            "urlA": _u(a), "urlB": _u(b),
            "marks": rows, "avg": avg, "key": key}


def main():
    ap = argparse.ArgumentParser(description="قبل / بعد بالقياس")
    ap.add_argument("a", nargs="?"), ap.add_argument("b", nargs="?")
    ap.add_argument("--marks", default="")
    ap.add_argument("--list", action="store_true")
    g = ap.parse_args()
    if g.list or not (g.a and g.b):
        for v in vids():
            print(f"{v['where']:7} {v['name']:38} {v['dur']:6.2f}ث  {v['mb']:6.1f} ميجا")
        return
    ms = [float(x) for x in g.marks.split(",") if x.strip()] if g.marks else None
    r = pair(g.a, g.b, ms, thumbs=False)
    print(f"{r['nameA']}  ({r['durA']}ث)   ←→   {r['nameB']}  ({r['durB']}ث)\n")
    print(f"{'ثانية':>7} {'سطوع':>14} {'تشبّع':>14} {'دفا':>14} {'أبيض':>14}")
    for m in r["marks"]:
        print(f"{m['t']:7.2f} "
              f"{m['a']['lum']:6.1f}→{m['b']['lum']:5.1f} ({m['d']['lum']:+5.1f}) "
              f"{m['a']['sat']:5.1f}→{m['b']['sat']:4.1f} ({m['d']['sat']:+4.1f}) "
              f"{m['a']['warm']:5.1f}→{m['b']['warm']:4.1f} ({m['d']['warm']:+4.1f}) "
              f"{m['a']['white']:5.1f}→{m['b']['white']:4.1f} ({m['d']['white']:+4.1f})")
    if r["avg"]:
        v = r["avg"]
        print(f"\n{'المتوسط':>7} "
              f"{v['lum']['a']:6.1f}→{v['lum']['b']:5.1f} ({v['lum']['d']:+5.1f}) "
              f"{v['sat']['a']:5.1f}→{v['sat']['b']:4.1f} ({v['sat']['d']:+4.1f}) "
              f"{v['warm']['a']:5.1f}→{v['warm']['b']:4.1f} ({v['warm']['d']:+4.1f}) "
              f"{v['white']['a']:5.1f}→{v['white']['b']:4.1f} ({v['white']['d']:+4.1f})")


if __name__ == "__main__":
    main()
