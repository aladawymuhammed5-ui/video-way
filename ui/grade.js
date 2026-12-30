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
    /* عجلات الألوان: تلوّن كل نطاق لوحده. `temp` العامة بتلوّن
       الكادر كله، ودي بتخلّي الظلال زرقا والهايلايتس دافية في
       نفس اللقطة. كل قيمة −١..١. */
    wheels: {
      on: true,
      lift:   { r: 0, g: 0, b: 0 },   // الظلال
      gamma:  { r: 0, g: 0, b: 0 },   // النص
      gain:   { r: 0, g: 0, b: 0 },   // الهايلايتس
      offset: { r: 0, g: 0, b: 0 }    // الكادر كله
    },
    /* التفاصيل. الحقول دي كلها محايدة بصفر، فملف من غير القسم ده
       بيطلّع **نفس** الفلتر القديم بالحرف. */
    detail: {
      on: true,
      vibrance: 0,   // −١..١ — تشبّع بيشتغل على الباهت ويسيب المشبّع
      sharpen: 0,    //  ٠..١
      skin: 0,       //  ٠..١ — تنعيم البشرة جوه قناع لونها
      skinShow: 0    //  ١ = ورّي القناع بدل الصورة
    },
    /* HSL: ستّ نطاقات لون، كل واحد بتشبّعه وسطوعه وميله.
       مسطّحة عن قصد — `read`/`trim`/سلايدرات الواجهة كلهم بيشتغلوا
       على أرقام، فالكائن المتداخل كان هيحتاج تعديل في التلاتة. */
    hsl: {
      on: true,
      redS: 0, redL: 0, redH: 0,   // أحمر
      ylwS: 0, ylwL: 0, ylwH: 0,   // أصفر وبرتقالي
      grnS: 0, grnL: 0, grnH: 0,   // أخضر
      cynS: 0, cynL: 0, cynH: 0,   // سماوي
      bluS: 0, bluL: 0, bluH: 0,   // أزرق
      mgnS: 0, mgnL: 0, mgnH: 0    // بنفسجي
    },
    curves: { on: true },        // حقولها مصفوفات — CURVES تحت
    out: { black: 0, white: 1 }  // نقط الإخراج — إحساس الفيلم
  };

  /* القناع: شكل واحد على التدريج — التدريج بيشتغل جوّاه بس.
     كل الأرقام **نِسب من الكادر** (مش بكسل) فالقناع ما بيتعلّقش
     بمقاس معيّن. feather نسبة من أصغر بُعد. */
  var MASK_DEF = {
    kind: 'ellipse',             // ellipse | rect
    x: 0.5, y: 0.5,              // المركز
    rx: 0.3, ry: 0.3,            // نص العرض / نص الارتفاع
    angle: 0,                    // بالدرجات
    round: 0,                    // استدارة أركان المستطيل ٠..١
    feather: 0.06,
    expand: 0,                   // −١..١ بيكبّر أو يصغّر الشكل
    opacity: 1,
    inverted: false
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

  var SECTIONS = ['basic', 'wheels', 'detail', 'hsl', 'curves', 'out'];

  var WHEELS = ['lift', 'gamma', 'gain', 'offset'];

  /* أوزان النطاقات. المعامل **٢** مش ٤:
     (1−x)² + 2x(1−x) + x² = 1 بالظبط عند أي x،
     فالعجلات التلاتة بنفس القيمة = إزاحة ثابتة زي offset.
     بـ٤ المجموع بيبقى 1+2x−2x² — يعني النص بياخد ضعف ونص
     اللي الأطراف بتاخده، والعجلة «المحايدة» بتقوّس الصورة. */
  function wW(x) {
    var s = (1 - x) * (1 - x), m = 2 * x * (1 - x), h = x * x;
    return [s, m, h];
  }

  /* جدول قناة واحدة من العجلات. `0.25` معايرة: الطرف الكامل
     بيدّي إزاحة ٢٥٪ — أبعد من كده بيبوّظ اللقطة بدل ما يدرّجها. */
  function wheelTable(w, ch, N) {
    var v = [], i, x, k;
    for (i = 0; i < N; i++) {
      x = i / (N - 1);
      k = wW(x);
      var d = w.lift[ch] * k[0] + w.gamma[ch] * k[1] + w.gain[ch] * k[2]
            + w.offset[ch];
      v.push(Math.max(0, Math.min(1, x + d * 0.25)).toFixed(4));
    }
    return v.join(' ');
  }

  function wheelsFlat(w) {
    for (var i = 0; i < WHEELS.length; i++) {
      var o = w[WHEELS[i]];
      if (o.r || o.g || o.b) return false;
    }
    return true;
  }

  function num(v, d) { var n = +v; return isFinite(n) ? n : d; }

  /* بيرجّع دايمًا الشكل الكامل، أيًا كان شكل اللي دخل. */
  function read(g) {
    var o = {on: true};
    SECTIONS.forEach(function (s) {
      o[s] = {};
      // النسخ لازم يبقى **عميق**: `o[s][k] = DEF[s][k]` على كائن
      // بيخلّي كل الكليبات ماسكة نفس العجلة، فتعديل واحدة بيغيّر
      // الباقي وبيغيّر الافتراضي نفسه
      for (var k in DEF[s]) {
        var d = DEF[s][k];
        o[s][k] = (d && typeof d === 'object')
          ? {r: d.r, g: d.g, b: d.b} : d;
      }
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
        var d = DEF[s][k];
        if (d && typeof d === 'object') {         // عجلة
          var w = src[k] || {};
          o[s][k] = {r: num(w.r, 0), g: num(w.g, 0), b: num(w.b, 0)};
          continue;
        }
        o[s][k] = (k === 'on') ? (src[k] !== false) : num(src[k], d);
      }
      if (s === 'curves') CURVES.forEach(function (ch) {
        o.curves[ch] = cleanPts(src[ch]);
      });
    });

    /* الطبقات الزيادة. كل واحدة بتتقري بنفس `read` فبتاخد نفس
       الشكل الكامل — بس من غير `more` جوّه `more` (طبقة واحدة
       مستوى واحد؛ التداخل مالوش معنى هنا). */
    if (Array.isArray(g.more) && g.more.length) {
      o.more = [];
      for (var li = 0; li < g.more.length && li < 7; li++) {
        var L = read(g.more[li]);
        delete L.more;
        o.more.push(L);
      }
    }

    if (g.mask && typeof g.mask === 'object') {
      o.mask = {};
      for (var mk in MASK_DEF) {
        o.mask[mk] = (mk in g.mask)
          ? (mk === 'inverted' ? !!g.mask[mk]
             : mk === 'kind' ? (g.mask[mk] === 'rect' ? 'rect' : 'ellipse')
             : num(g.mask[mk], MASK_DEF[mk]))
          : MASK_DEF[mk];
      }
    }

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
        if (DEF[s][k] && typeof DEF[s][k] === 'object') {
          var w = v || {};
          if (!w.r && !w.g && !w.b) continue;      // محايدة — ما تتحفظش
          (keep = keep || {})[k] = {r: +(+w.r || 0).toFixed(4),
                                    g: +(+w.g || 0).toFixed(4),
                                    b: +(+w.b || 0).toFixed(4)};
          continue;
        }
        if (num(v, DEF[s][k]) === DEF[s][k]) continue;
        (keep = keep || {})[k] = +(+v).toFixed(4);
      }
      if (s === 'curves') CURVES.forEach(function (ch) {
        var pts = cleanPts(gr.curves && gr.curves[ch]);
        if (!isIdentity(pts)) (keep = keep || {})[ch] = pts;
      });
      if (keep) out[s] = keep;
    });
    if (gr.mask) {
      var m = {};
      for (var mk in MASK_DEF)
        if (gr.mask[mk] !== MASK_DEF[mk]) m[mk] = gr.mask[mk];
      m.kind = gr.mask.kind;     // النوع بيتحفظ دايمًا
      out.mask = m;
    }
    /* الطبقة الفاضية بتتشال. بس الطبقة اللي ليها قناع بتتحفظ حتى
       لو تدريجها محايد: القناع لوحده مقصود — بتعزل منطقة عشان
       اللي فوقها يشتغل جوّاها. */
    if (Array.isArray(gr.more) && gr.more.length) {
      var ls = [];
      for (var li = 0; li < gr.more.length; li++) {
        var t2 = trim(gr.more[li]);
        if (t2) ls.push(t2);
      }
      if (ls.length) out.more = ls;
    }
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

  /* صورة القناع كـdata URI: الشكل أبيض على خلفية سودا.
     بتتحط في feImage وبتتحوّل لألفا جوه الفلتر. */
  function maskImage(m, W, H) {
    var mn = Math.min(W, H);
    var ex = m.expand * mn * 0.5;
    var cx = m.x * W, cy = m.y * H;
    var rx = Math.max(1, m.rx * W + ex), ry = Math.max(1, m.ry * H + ex);
    var rot = m.angle
      ? ' transform="rotate(' + m.angle + ' ' + cx + ' ' + cy + ')"' : '';
    var shape;
    if (m.kind === 'rect') {
      var r = m.round * Math.min(rx, ry);
      shape = '<rect x="' + (cx - rx) + '" y="' + (cy - ry) + '" width="' +
        (rx * 2) + '" height="' + (ry * 2) + '" rx="' + r + '" ry="' + r +
        '" fill="#fff"' + rot + '/>';
    } else {
      shape = '<ellipse cx="' + cx + '" cy="' + cy + '" rx="' + rx +
        '" ry="' + ry + '" fill="#fff"' + rot + '/>';
    }
    var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W +
      '" height="' + H + '"><rect width="' + W + '" height="' + H +
      '" fill="#000"/>' + shape + '</svg>';
    return 'data:image/svg+xml;utf8,' + encodeURIComponent(svg);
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

  /* ـــــــــــــــــــــــــــــــــــــــ التفاصيل و HSL

     كل اللي تحت بيشتغل بالألفا، مش بالطرح بين صورتين. السبب:
     `feComposite operator="arithmetic"` بيحسب الألفا بنفس المعادلة،
     فـ`k2=1 k3=-1` بيدّي ألفا **صفر** والصورة بتختفي خالص.
     الطريق الآمن: تحط القناع في الألفا، و`in` بيضرب الألفات
     و`over` بيركّب — فالناتج `أصل·(1−م) + معدّل·م` بالظبط.

     قياس التشبّع: مجموع الفروق الدورية الموجبة
     (R−G) + (G−B) + (B−R) — اللي سالب بيتقصّ على صفر — بيساوي
     **max − min** لأي ترتيب. يعني الكروما بالظبط، من غير أي شرط. */

  var UID = 0;
  function uid(p) { return p + (++UID); }

  /* صورة ألفاها = مجموع الفروق الدورية × الكسب. قناة اللون فيها
     لا تهم — `in` بياخد الألفا بس. */
  function chromaA(inp, gain, out) {
    var d = uid('CD');
    return '<feColorMatrix in="' + inp + '" result="' + d +
      '" type="matrix" values="1 -1 0 0 0  0 1 -1 0 0  -1 0 1 0 0  0 0 0 0 1"/>' +
      '<feColorMatrix in="' + d + '" result="' + out +
      '" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  ' +
      [gain, gain, gain].map(function (x) { return x.toFixed(3); }).join(' ') +
      ' 0 0"/>';
  }

  /* قناع نطاق لون: فرقين موجبين مضروبين في بعض عن طريق `in`
     (بيضرب الألفات). الكسب بيوسّع النطاق — من غيره القناع
     بيمسك الألوان الصارخة بس. */
  var BANDS = {
    red: [[1, -1, 0], [1, 0, -1]],   // R فوق G و B
    ylw: [[1, 0, -1], [0, 1, -1]],   // R و G فوق B
    grn: [[-1, 1, 0], [0, 1, -1]],
    cyn: [[-1, 1, 0], [-1, 0, 1]],
    blu: [[-1, 0, 1], [0, -1, 1]],
    mgn: [[1, -1, 0], [0, -1, 1]]
  };

  function diffA(inp, w, gain, out) {
    return '<feColorMatrix in="' + inp + '" result="' + out +
      '" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  ' +
      [w[0] * gain, w[1] * gain, w[2] * gain].map(function (x) {
        return x.toFixed(3); }).join(' ') + ' 0 0"/>';
  }

  function bandMask(inp, band, out) {
    var w = BANDS[band], a = uid('BA'), b = uid('BB');
    /* الكسب **٥** مقيس، مش مخمّن: في لقطة حقيقية فروق القنوات
       صغيرة — (R−G) عند المئين ٩٥ طلعت ٠.٠٨٦ و(R−B) ٠.٢٧٥،
       فحاصل ضربهم ٠.٠٢ بس. بكسب ٢.٢ القناع كان بيطلع ٠.١ —
       حرّكت تشبّع الأحمر **٠.١** على مقياس ١٠٠. بـ٥ بيوصل ٠.٥٢
       عند المئين ٩٥ والأحمر الصريح بياخد القناع كامل. */
    return diffA(inp, w[0], 5.0, a) + diffA(inp, w[1], 5.0, b) +
      '<feComposite in="' + a + '" in2="' + b + '" operator="in" result="' +
      out + '"/>';
  }

  /* يركّب صورة معدّلة على الأصل من خلال قناع في الألفا */
  function thru(adj, mask, base, out) {
    var k = uid('TH');
    return '<feComposite in="' + adj + '" in2="' + mask +
      '" operator="in" result="' + k + '"/>' +
      '<feComposite in="' + k + '" in2="' + base +
      '" operator="over" result="' + out + '"/>';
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
  function svgOne(gr, W, H, base, outName) {
    var b = gr.basic, o = gr.out, s = '';
    if (!gr.on || b.on === false) {
      // الطبقة المقفولة لازم تمرّر اللي قبلها، مش ترجّع فاضي —
      // وإلا الطبقة اللي بعدها بتبدأ من اللقطة الخام
      return (base && outName)
        ? '<feOffset dx="0" dy="0" in="' + base + '" result="' + outName + '"/>'
        : '';
    }
    // أول بدائل الطبقة لازم تاخد ناتج اللي قبلها صراحة: البديل
    // اللي من غير `in` بياخد السورس لو هو الأول في الفلتر
    if (base) s += '<feOffset dx="0" dy="0" in="' + base + '"/>';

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

    // العجلات: جدول لكل قناة. بعد توازن اللون عشان تشتغل على
    // اللقطة بعد ما تتوحّد، وقبل التشبّع عشان التشبّع يشوف لونها.
    var w = gr.wheels;
    if (w && w.on !== false && !wheelsFlat(w)) {
      var NW = 33;
      s += '<feComponentTransfer>' +
        ['R', 'G', 'B'].map(function (C, i) {
          return '<feFunc' + C + ' type="table" tableValues="' +
                 wheelTable(w, 'rgb'[i], NW) + '"/>';
        }).join('') + '</feComponentTransfer>';
    }

    // قصّ الأسود بيرفع التشبّع المحسوس، فاللوك الداكن محتاج يرجّعه.
    if (b.sat !== 1)
      s += '<feColorMatrix type="saturate" values="' + b.sat.toFixed(3) + '"/>';

    // المنحنيات بعد التصحيح الأساسي وقبل نقط الإخراج. اللوما
    // بتتركّب مع منحنى القناة في جدول واحد لكل قناة.
    var cv = gr.curves;
    if (cv && cv.on !== false) {
      var N = 65, j;
      // الاسم مش `base`: `var` نطاقها الدالة كلها، فكانت بتغطّي
      // باراميتر الطبقة وبتخلّي القناع يركّب على اللقطة الخام
      var lumaT = isIdentity(cleanPts(cv.luma))
        ? null : curveTable(cv.luma, N);
      var tv = {}, any = false;
      ['r', 'g', 'b'].forEach(function (ch) {
        var own = isIdentity(cleanPts(cv[ch])) ? null : cleanPts(cv[ch]);
        if (!lumaT && !own) return;
        var xs = [];
        for (j = 0; j < N; j++) xs.push(lumaT ? lumaT[j] : j / (N - 1));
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

    /* ـــــــ HSL: لكل نطاق لون قناعه، وبيتركّب على اللي قبله.
       مكانه بعد التشبّع العام وقبل المنحنيات — زي ريسولف. */
    var hs = gr.hsl, cur = null;
    if (hs && hs.on !== false) {
      var bk2;
      for (bk2 in BANDS) {
        var S = hs[bk2 + 'S'] || 0, L = hs[bk2 + 'L'] || 0,
            Hh = hs[bk2 + 'H'] || 0;
        if (!S && !L && !Hh) continue;
        if (!cur) { cur = uid('HC'); s += '<feOffset dx="0" dy="0" result="' + cur + '"/>'; }
        var mk = uid('HM'), ad = uid('HA'), nx = uid('HC');
        s += bandMask(cur, bk2, mk);
        var step = '';
        if (Hh) step += '<feColorMatrix type="hueRotate" values="' +
          (Hh * 40).toFixed(2) + '"/>';
        if (S) step += '<feColorMatrix type="saturate" values="' +
          Math.max(0, 1 + S).toFixed(3) + '"/>';
        if (L) step += fn3('linear', 'slope="1" intercept="' +
          (L * 0.25).toFixed(4) + '"');
        s += '<feOffset dx="0" dy="0" in="' + cur + '"/>' + step +
             '<feOffset dx="0" dy="0" result="' + ad + '"/>';
        s += thru(ad, mk, cur, nx);
        cur = nx;
      }
    }

    /* ـــــــ الحيوية: نفس قياس الكروما، بس مقلوب. الباهت بياخد
       الزيادة كاملة والمشبّع ما بياخدش — فالبشرة ما بتحمرّش
       والسما ما بتتفرتكش. وبالسالب العكس: بيهدّي الصارخ بس. */
    var dt = gr.detail;
    if (dt && dt.on !== false && dt.vibrance) {
      if (!cur) { cur = uid('HC'); s += '<feOffset dx="0" dy="0" result="' + cur + '"/>'; }
      var v = dt.vibrance, cm = uid('VC'), vw = uid('VW'), va = uid('VA'),
          vn = uid('HC');
      s += chromaA(cur, 1.6, cm);
      if (v > 0) {
        s += '<feComponentTransfer in="' + cm + '" result="' + vw +
          '"><feFuncA type="table" tableValues="1 0"/></feComponentTransfer>';
      } else {
        vw = cm;
      }
      s += '<feColorMatrix in="' + cur + '" type="saturate" values="' +
        Math.max(0, 1 + v * 1.1).toFixed(3) + '" result="' + va + '"/>';
      s += thru(va, vw, cur, vn);
      cur = vn;
    }

    /* ـــــــ الحِدّة: نواة ٣×٣. `preserveAlpha` لازم، وإلا الحافة
       بتاكل الألفا وبيبان إطار حوالين الكادر. */
    if (dt && dt.on !== false && dt.sharpen > 0) {
      var a2 = dt.sharpen * 0.85;
      s += '<feConvolveMatrix order="3" preserveAlpha="true" divisor="1"' +
        (cur ? ' in="' + cur + '"' : '') +
        ' kernelMatrix="0 ' + (-a2).toFixed(3) + ' 0 ' +
        (-a2).toFixed(3) + ' ' + (1 + 4 * a2).toFixed(3) + ' ' +
        (-a2).toFixed(3) + ' 0 ' + (-a2).toFixed(3) + ' 0"/>';
      cur = uid('HC');
      s += '<feOffset dx="0" dy="0" result="' + cur + '"/>';
    }

    /* ـــــــ تنعيم البشرة: ضبابة جوه قناع لون البشرة بس.
       البشرة R>G>B، فنفس حساب النطاق بيمسكها. الضبابة بتتركّب
       بقوّة القناع، فالعين والشعر (أغمق وأبرد) بيفضلوا حادّين.
       `skinShow` بيعرض القناع نفسه — من غيره مش هتعرف بيمسك إيه. */
    if (dt && dt.on !== false && (dt.skin > 0 || dt.skinShow)) {
      if (!cur) { cur = uid('HC'); s += '<feOffset dx="0" dy="0" result="' + cur + '"/>'; }
      var sm = uid('SM'), sb = uid('SB'), sn = uid('HC');
      // نفس المعايرة: بكسب ٣ القناع كان بيغطّي **٠.٣٪** من الكادر
      // بأقصى قوّة ٠.٠٦ — يعني مش موجود. (R−G) أصغر فبتاخد كسب أكبر
      /* وبوّابة لمعان كمان: لون البشرة لوحده بياخد ٥١.٦٪ من كادر
         في محل خشبه دافي — الخشب R>G>B زي البشرة بالظبط. الشعر
         والظل (تحت ٠.٢٥) والهايلايت المحروق (فوق ٠.٩) بيتشالوا. */
      s += diffA(cur, [1, -1, 0], 8.0, sm + 'a') +
           diffA(cur, [0, 1, -1], 6.0, sm + 'b') +
           '<feColorMatrix in="' + cur + '" result="' + sm + 'l"' +
           ' type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  ' +
           '0.2126 0.7152 0.0722 0 0"/>' +
           '<feComponentTransfer in="' + sm + 'l" result="' + sm + 'g">' +
           '<feFuncA type="table" tableValues="0 0 0.6 1 1 1 1 0.7 0"/>' +
           '</feComponentTransfer>' +
           '<feComposite in="' + sm + 'a" in2="' + sm + 'b' +
           '" operator="in" result="' + sm + 'p"/>' +
           '<feComposite in="' + sm + 'p" in2="' + sm + 'g' +
           '" operator="in" result="' + sm + '"/>';
      if (dt.skinShow) {
        s += '<feFlood flood-color="#ED6F5C" result="' + sb + '"/>' +
             thru(sb, sm, cur, sn);
      } else {
        s += '<feGaussianBlur in="' + cur + '" stdDeviation="' +
          (dt.skin * 5.0).toFixed(2) + '" result="' + sb + '"/>' +
          '<feComponentTransfer in="' + sm + '" result="' + sm + 'o">' +
          '<feFuncA type="linear" slope="' + dt.skin.toFixed(3) +
          '" intercept="0"/></feComponentTransfer>' +
          thru(sb, sm + 'o', cur, sn);
      }
      cur = sn;
    }
    if (cur) s += '<feOffset dx="0" dy="0" in="' + cur + '"/>';

    if (o.black !== 0 || o.white !== 1)
      s += fn3('linear', 'slope="' + (o.white - o.black).toFixed(4) +
               '" intercept="' + o.black.toFixed(4) + '"');

    /* القناع آخر حاجة: التدريج كله بيتعمل عادي، وبعدين بنقص منه
       جوه الشكل بس وبنركّبه على اللقطة الأصلية. كده مش محتاجين
       نكرّر اللاير ولا نفتح ديكودر تاني للفيديو. */
    var m = gr.mask;
    if (m && W && H) {
      var mn = Math.min(W, H);
      var sd = Math.max(0.01, m.feather * mn / 3);
      var op = clamp01(m.opacity);
      // الاتجاه والشفافية في جدول واحد بعد التنعيم
      var tv = m.inverted ? (op.toFixed(3) + ' 0') : ('0 ' + op.toFixed(3));
      s += '<feOffset dx="0" dy="0" result="G"/>' +
        '<feImage x="0" y="0" width="' + W + '" height="' + H +
        '" result="MSRC" href="' + maskImage(m, W, H) + '"/>' +
        // اللمعان ← ألفا
        '<feColorMatrix in="MSRC" type="matrix" result="MA" values="' +
        '0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0.2126 0.7152 0.0722 0 0"/>' +
        '<feGaussianBlur in="MA" stdDeviation="' + sd.toFixed(2) +
        '" result="MB"/>' +
        '<feComponentTransfer in="MB" result="MC">' +
        '<feFuncA type="table" tableValues="' + tv + '"/>' +
        '</feComponentTransfer>' +
        '<feComposite in="G" in2="MC" operator="in" result="IN"/>' +
        '<feComposite in="IN" in2="' + (base || 'SourceGraphic') +
        '" operator="over"/>';
    }
    if (outName) s += '<feOffset dx="0" dy="0" result="' + outName + '"/>';
    return s;
  }

  /* الطبقات: `grade` نفسها هي الطبقة الأولى، و`grade.more[]` اللي
     فوقها. كل طبقة بتشتغل على **ناتج** اللي تحتها، وليها قناعها
     — يعني تدرّج الخلفية في طبقة والوش في طبقة فوقها.

     الشكل ده بيخلّي كل ملف قديم زي ما هو بالحرف: من غير `more`
     الناتج هو نفس الناتج القديم بالظبط. */
  function svg(gr, W, H) {
    UID = 0;
    var more = gr.more || [];
    if (!more.length) return svgOne(gr, W, H, null, null);
    var s = svgOne(gr, W, H, null, 'L0'), i;
    for (i = 0; i < more.length; i++)
      s += svgOne(more[i], W, H, 'L' + i,
                  i === more.length - 1 ? null : 'L' + (i + 1));
    return s;
  }

  root.VW_GRADE = {DEF: DEF, SECTIONS: SECTIONS, CURVES: CURVES,
                   read: read, trim: trim, svg: svg, toneTable: toneTable,
                   curveTable: curveTable, curveAt: curveAt,
                   cleanPts: cleanPts, isIdentity: isIdentity,
                   MASK_DEF: MASK_DEF, maskImage: maskImage};
})(typeof window !== 'undefined' ? window : this);
