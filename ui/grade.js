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
    out: { black: 0, white: 1 }  // نقط الإخراج — إحساس الفيلم
  };

  /* المفاتيح المسطّحة القديمة ← مكانها الجديد */
  var OLD = {
    exposure: ['basic', 'exposure'], temp: ['basic', 'temp'],
    tint: ['basic', 'tint'], gamma: ['basic', 'gamma'],
    lift: ['basic', 'lift'], sat: ['basic', 'sat'],
    black: ['basic', 'blackPoint'], white: ['basic', 'whitePoint'],
    outBlack: ['out', 'black'], outWhite: ['out', 'white']
  };

  var SECTIONS = ['basic', 'out'];

  function num(v, d) { var n = +v; return isFinite(n) ? n : d; }

  /* بيرجّع دايمًا الشكل الكامل، أيًا كان شكل اللي دخل. */
  function read(g) {
    var o = {on: true};
    SECTIONS.forEach(function (s) {
      o[s] = {};
      for (var k in DEF[s]) o[s][k] = DEF[s][k];
    });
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
      if (keep) out[s] = keep;
    });
    return Object.keys(out).length ? out : null;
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

    if (o.black !== 0 || o.white !== 1)
      s += fn3('linear', 'slope="' + (o.white - o.black).toFixed(4) +
               '" intercept="' + o.black.toFixed(4) + '"');
    return s;
  }

  root.VW_GRADE = {DEF: DEF, SECTIONS: SECTIONS, read: read, trim: trim,
                   svg: svg, toneTable: toneTable};
})(typeof window !== 'undefined' ? window : this);
