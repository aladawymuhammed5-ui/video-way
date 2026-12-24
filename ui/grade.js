/* التدريج — مكان واحد للكالرنج، بيستعمله المحرّك والواجهة.
   الاستراكشر في README-COLOR.md. الشكل أقسام بمفاتيح:

     grade = { on, basic: {...}, out: {...} }

   الشكل القديم المسطّح (exposure/temp/gamma/black/outBlack...) لسه
   بيتقرا: read() بيرفعه لمكانه الجديد، فكل الملفات القديمة بتفتح
   وبترندر بالظبط زي الأول. */

(function (root) {
  'use strict';

  /* المحايد لكل حقل. أي حقل بالقيمة دي بيتشال وقت الحفظ. */
  var DEF = {
    basic: {
      on: true,
      temp: 0, tint: 0,          // −١..١ — موجب أدفى / أخضر
      exposure: 1,               // ضرب، ١ = محايد
      gamma: 1,                  // بيفتح النص
      lift: 0,                   // بيرفع الظلال (إزاحة ثابتة)
      contrast: 0,               // −١..١ جديد
      highlights: 0, shadows: 0, // −١..١ جديد
      whites: 0, blacks: 0,      // −١..١ جديد — بتزحزح نقط الدخول
      blackPoint: 0, whitePoint: 1, // مطلق — ده اللي match.py بيكتبه
      sat: 1
    },
    curves: { on: true },        // حقولها مصفوفات — CURVES تحت
    out: { black: 0, white: 1 }  // نقط الإخراج — إحساس الفيلم
  };

  /* قنوات المنحنيات. كل واحدة مصفوفة نقط [[x,y],...] مرتّبة بالـx،
     و[] يعني الهوية (قُطر). الطرفان x=0 و x=1 ثابتين. */
  var CURVES = ['luma', 'r', 'g', 'b'];

  /* المفاتيح المسطّحة القديمة ← مكانها الجديد */
  var OLD = {
    exposure: ['basic', 'exposure'], temp: ['basic', 'temp'],
    tint: ['basic', 'tint'], gamma: ['basic', 'gamma'],
    lift: ['basic', 'lift'], sat: ['basic', 'sat'],
    black: ['basic', 'blackPoint'], white: ['basic', 'whitePoint'],
    outBlack: ['out', 'black'], outWhite: ['out', 'white']
  };

  var SECTIONS = ['basic', 'curves', 'out'];

  function num(v, d) { var n = +v; return isFinite(n) ? n : d; }

  /* بيرجّع دايمًا الشكل الكامل، أيًا كان شكل اللي دخل. */
  function read(g) {
    var o = {on: true};
    SECTIONS.forEach(function (s) {
      o[s] = {};
      for (var k in DEF[s]) o[s][k] = DEF[s][k];
    });
    CURVES.forEach(function (ch) { o.curves[ch] = []; });
    if (!g || typeof g !== 'object') return o;
    if (g.on === false) o.on = false;

    // الأقسام الجديدة الأول
    SECTIONS.forEach(function (s) {
      var src = g[s];
      if (!src || typeof src !== 'object') return;
      for (var k in DEF[s]) {
        if (!(k in src)) continue;
        o[s][k] = (k === 'on') ? (src[k] !== false) : num(src[k], DEF[s][k]);
      }
      if (s === 'curves') CURVES.forEach(function (ch) {
        o.curves[ch] = cleanPts(src[ch]);
      });
    });

    // وبعدين المسطّح القديم — بس للحقول اللي القسم ما حدّدهاش،
    // عشان ملف فيه الاتنين ما يتحسبش مرتين.
    for (var ok in OLD) {
      if (!(ok in g)) continue;
      var s2 = OLD[ok][0], k2 = OLD[ok][1];
      if (g[s2] && typeof g[s2] === 'object' && (k2 in g[s2])) continue;
      o[s2][k2] = num(g[ok], DEF[s2][k2]);
    }
    return o;
  }

  /* بيشيل كل اللي على المحايد — ده اللي بيتحفظ في الملف. */
  function trim(gr) {
    var out = {};
    if (gr.on === false) out.on = false;
    SECTIONS.forEach(function (s) {
      var keep = null;
      for (var k in DEF[s]) {
        var v = gr[s] ? gr[s][k] : DEF[s][k];
        if (k === 'on') { if (v === false) (keep = keep || {}).on = false; continue; }
        if (num(v, DEF[s][k]) === DEF[s][k]) continue;
        (keep = keep || {})[k] = +(+v).toFixed(4);
      }
      if (s === 'curves') CURVES.forEach(function (ch) {
        var pts = cleanPts(gr.curves && gr.curves[ch]);
        if (!isIdentity(pts)) (keep = keep || {})[ch] = pts;
      });
      if (keep) out[s] = keep;
    });
    return Object.keys(out).length ? out : null;
  }

  /* بينضّف مصفوفة نقط: أرقام صالحة، مقصوصة ٠..١، مرتّبة بالـx،
     ومن غير نقطتين على نفس الـx. */
  function cleanPts(a) {
    if (!Array.isArray(a)) return [];
    var out = [], i, x, y;
    for (i = 0; i < a.length; i++) {
      if (!Array.isArray(a[i]) || a[i].length < 2) continue;
      x = +a[i][0]; y = +a[i][1];
      if (!isFinite(x) || !isFinite(y)) continue;
      out.push([clamp01(x), clamp01(y)]);
    }
    out.sort(function (p, q) { return p[0] - q[0]; });
    return out.filter(function (p, i2) {
      return i2 === 0 || p[0] - out[i2 - 1][0] > 1e-6;
    });
  }

  /* قُطر؟ يعني ما بيعملش حاجة. */
  function isIdentity(pts) {
    if (!pts.length) return true;
    for (var i = 0; i < pts.length; i++)
      if (Math.abs(pts[i][0] - pts[i][1]) > 1e-4) return false;
    return pts.length <= 2;
  }

  /* تدرّج أحادي النغمة (Fritsch–Carlson): المنحنى ما بيتجاوزش النقط،
     فمفيش ارتداد في الظلال لما ترفع نقطة في النص. */
  function curveAt(pts, xs) {
    var n = pts.length;
    if (n < 2) return xs.slice();
    var x = [], y = [], i;
    for (i = 0; i < n; i++) { x.push(pts[i][0]); y.push(pts[i][1]); }
    var h = [], d = [], m = [];
    for (i = 0; i < n - 1; i++) {
      h.push(x[i + 1] - x[i]);
      d.push((y[i + 1] - y[i]) / h[i]);
    }
    m.push(d[0]);
    for (i = 1; i < n - 1; i++)
      m.push(d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2);
    m.push(d[n - 2]);
    for (i = 0; i < n - 1; i++) {
      if (d[i] === 0) { m[i] = 0; m[i + 1] = 0; continue; }
      var a = m[i] / d[i], b2 = m[i + 1] / d[i], ss = a * a + b2 * b2;
      if (ss > 9) {
        var t2 = 3 / Math.sqrt(ss);
        m[i] = t2 * a * d[i]; m[i + 1] = t2 * b2 * d[i];
      }
    }
    return xs.map(function (q) {
      if (q <= x[0]) return clamp01(y[0] + m[0] * (q - x[0]));
      if (q >= x[n - 1]) return clamp01(y[n - 1] + m[n - 1] * (q - x[n - 1]));
      var k = 0;
      while (k < n - 2 && q > x[k + 1]) k++;
      var t = (q - x[k]) / h[k], t3 = t * t * t, tt = t * t;
      return clamp01(
        (2 * t3 - 3 * tt + 1) * y[k] + (t3 - 2 * tt + t) * h[k] * m[k] +
        (-2 * t3 + 3 * tt) * y[k + 1] + (t3 - tt) * h[k] * m[k + 1]);
    });
  }

  /* عيّنات المنحنى بـn نقطة — نفس الكود اللي الواجهة بترسم بيه،
     فاللي بتشوفه في المحرّر هو اللي بيترندر. */
  function curveTable(pts, n) {
    var xs = [], i;
    for (i = 0; i < n; i++) xs.push(i / (n - 1));
    return curveAt(cleanPts(pts), xs);
  }

  function clamp01(x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
  function smooth(e0, e1, x) {
    var t = clamp01((x - e0) / (e1 - e0));
    return t * t * (3 - 2 * t);
  }

  /* منحنى نبرة واحد للكونتراست والهايلايت والشادو مع بعض.
     تلاتة جداول مركّبة بتعمل حوافّ، فبنحسبهم في جدول واحد. */
  function toneTable(con, hi, sh, n) {
    var v = [], i, x, y, w;
    for (i = 0; i < n; i++) {
      x = i / (n - 1);
      y = x;
      if (con > 0) y = y + con * (y * y * (3 - 2 * y) - y);
      else if (con < 0) y = y + (-con) * ((0.5 + (y - 0.5) * 0.35) - y);
      if (hi) {
        w = smooth(0.5, 1, y);
        y = y + hi * w * (hi > 0 ? (1 - y) : (y - 0.5));
      }
      if (sh) {
        w = 1 - smooth(0, 0.5, y);
        y = y + sh * w * (sh > 0 ? (0.5 - y) : y);
      }
      v.push(clamp01(y).toFixed(4));
    }
    return v.join(' ');
  }

  function fn3(type, attrs) {
    return '<feComponentTransfer>' +
      ['R', 'G', 'B'].map(function (ch) {
        return '<feFunc' + ch + ' type="' + type + '" ' + attrs + '/>';
      }).join('') + '</feComponentTransfer>';
  }

  /* بيطلّع بدائل الفلتر جوّه <filter>. الترتيب مقصود:
     جاما ← نقط الدخول ← منحنى النبرة ← توازن اللون ← تشبّع ← نقط الإخراج.
     الجاما الأول وإلا بتزحزح الأطراف، ونقط الإخراج آخر حاجة عشان
     اللوك ما يتمسحش. ملف قديم بيطلّع نفس البدائل بالظبط. */
  function svg(gr) {
    var b = gr.basic, o = gr.out, s = '';
    if (!gr.on || b.on === false) return '';

    if (b.gamma !== 1)
      s += fn3('gamma', 'amplitude="1" exponent="' + (1 / b.gamma).toFixed(4) +
               '" offset="0"');

    // نقط الدخول: المطلق من التوحيد، وفوقه إزاحة whites/blacks
    var bk = b.blackPoint - 0.20 * b.blacks;
    var wh = b.whitePoint - 0.35 * b.whites;
    if (bk !== 0 || wh !== 1) {
      var span = Math.max(0.05, wh - bk);
      s += fn3('linear', 'slope="' + (1 / span).toFixed(4) +
               '" intercept="' + (-bk / span).toFixed(4) + '"');
    }

    if (b.contrast || b.highlights || b.shadows)
      s += fn3('table', 'tableValues="' +
               toneTable(b.contrast, b.highlights, b.shadows, 33) + '"');

    // توازن اللون من غير ما يغيّر السطوع: بنقسم على كسب اللوما،
    // وإلا الحرارة بتبوّظ نقط السواد والبياض اللي ظبطناها فوق.
    var r = 1 + b.temp * 0.30, g2 = 1 + b.tint * 0.30, bl = 1 - b.temp * 0.30;
    var lg = 0.2126 * r + 0.7152 * g2 + 0.0722 * bl;
    r = b.exposure * r / lg; g2 = b.exposure * g2 / lg; bl = b.exposure * bl / lg;
    s += '<feColorMatrix type="matrix" values="' +
         r + ' 0 0 0 ' + b.lift + ' 0 ' + g2 + ' 0 0 ' + b.lift +
         ' 0 0 ' + bl + ' 0 ' + b.lift + ' 0 0 0 1 0"/>';

    // قصّ الأسود بيرفع التشبّع المحسوس، فاللوك الداكن محتاج يرجّعه.
    if (b.sat !== 1)
      s += '<feColorMatrix type="saturate" values="' + b.sat.toFixed(3) + '"/>';

    // المنحنيات بعد التصحيح الأساسي وقبل نقط الإخراج. اللوما
    // بتتركّب مع منحنى القناة في جدول واحد لكل قناة.
    var cv = gr.curves;
    if (cv && cv.on !== false) {
      var N = 65, j;
      var base = isIdentity(cleanPts(cv.luma))
        ? null : curveTable(cv.luma, N);
      var tv = {}, any = false;
      ['r', 'g', 'b'].forEach(function (ch) {
        var own = isIdentity(cleanPts(cv[ch])) ? null : cleanPts(cv[ch]);
        if (!base && !own) return;
        var xs = [];
        for (j = 0; j < N; j++) xs.push(base ? base[j] : j / (N - 1));
        tv[ch] = own ? curveAt(own, xs) : xs;
        any = true;
      });
      if (any) {
        s += '<feComponentTransfer>' +
          ['r', 'g', 'b'].map(function (ch) {
            var vals = tv[ch] || (function () {
              var xs = [];
              for (var j2 = 0; j2 < N; j2++) xs.push(j2 / (N - 1));
              return xs;
            })();
            return '<feFunc' + ch.toUpperCase() +
              ' type="table" tableValues="' +
              vals.map(function (v) { return v.toFixed(4); }).join(' ') + '"/>';
          }).join('') + '</feComponentTransfer>';
      }
    }

    if (o.black !== 0 || o.white !== 1)
      s += fn3('linear', 'slope="' + (o.white - o.black).toFixed(4) +
               '" intercept="' + o.black.toFixed(4) + '"');
    return s;
  }

  root.VW_GRADE = {DEF: DEF, SECTIONS: SECTIONS, CURVES: CURVES,
                   read: read, trim: trim, svg: svg, toneTable: toneTable,
                   curveTable: curveTable, curveAt: curveAt,
                   cleanPts: cleanPts, isIdentity: isIdentity};
})(typeof window !== 'undefined' ? window : this);
