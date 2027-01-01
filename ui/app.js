const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

let CFG = null;
let PRESETS = [], JOB_T0 = 0;
let SEL = -1;
let SAVE_T = null;

// ----------------------------------------------------------------- أدوات
async function api(path, opts) {
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({}));
  if (j && j.error) { toast(j.error); throw new Error(VW_PLAIN(j.error)); }
  return j;
}

/* النافذة بتفضل مفتوحة أيام. لما نحدّث الأداة، الصفحة بتفضل
   شغّالة بالكود القديم — فالإصلاح اللي اتعمل مش موجود عندك،
   وإنت بتجرّبه وبيفشل. بتسأل كل دقيقة ولما ترجع للنافذة. */
let UIVER = null;

async function checkVer() {
  let v;
  try {
    const r = await fetch('/api/ver' + (location.search || ''));
    if (!r.ok) return;
    v = (await r.json()).v;
  } catch (e) { return; }
  if (!v || v === '?') return;
  if (UIVER === null) { UIVER = v; return; }
  if (v === UIVER) return;
  UIVER = v;
  const b = document.getElementById('verNote');
  if (b) b.hidden = false;
}

function toast(msg, ms = 2600) {
  const t = $('#toast');
  t.textContent = VW_PLAIN(msg);
  t.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { t.hidden = true; }, ms);
}

function reel() { return CFG && CFG.reels[SEL]; }

function queueSave() {
  clearTimeout(SAVE_T);
  SAVE_T = setTimeout(async () => {
    await api('/api/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(CFG),
    });
    toast('اتحفظ', 1200);
  }, 700);
}

// ----------------------------------------------------------------- القايمة
function drawList() {
  const ol = $('#reelList');
  ol.innerHTML = '';
  CFG.reels.forEach((r, i) => {
    const li = document.createElement('li');
    if (i === SEL) li.className = 'on';
    const hooks = (r.hooks || []).length;
    li.innerHTML =
      `<div class="nm">${r.id || '(بدون اسم)'}</div>` +
      `<div class="sub">${hooks} هوك · ${(r.beats || []).length} سطر · ${r.duration || 0}ث</div>`;
    li.onclick = () => { SEL = i; drawList(); drawForm(); };
    ol.appendChild(li);
  });
}

// ----------------------------------------------------------------- الفورم
function lineRow(kind, val, idx) {
  const d = document.createElement('div');
  d.className = 'line';
  if (kind === 'hook') {
    d.innerHTML = `<input type="text" value="${esc(val)}" placeholder="الجملة الأولى">
                   <button class="x" title="شيل">×</button>`;
    d.querySelector('input').oninput = e => {
      reel().hooks[idx] = e.target.value; queueSave(); drawList();
    };
  } else {
    d.innerHTML = `<input type="number" step="0.1" min="0" value="${val.t ?? 0}">
                   <input type="text" value="${esc(val.text || '')}" placeholder="نص السطر">
                   <button class="x" title="شيل">×</button>`;
    const [num, txt] = d.querySelectorAll('input');
    num.oninput = e => { reel().beats[idx].t = parseFloat(e.target.value) || 0; queueSave(); };
    txt.oninput = e => { reel().beats[idx].text = e.target.value; queueSave(); };
  }
  d.querySelector('.x').onclick = () => {
    (kind === 'hook' ? reel().hooks : reel().beats).splice(idx, 1);
    drawForm(); drawList(); queueSave();
  };
  return d;
}

function esc(s) {
  return String(s ?? '').replace(/"/g, '&quot;').replace(/</g, '&lt;');
}

function drawForm() {
  const r = reel();
  $('#noSel').hidden = !!r;
  $('#form').hidden = !r;
  if (!r) return;

  const f = $('#form');
  f.id.value = r.id || '';
  f.duration.value = r.duration || 30;
  f.cta.value = r.cta || '';
  f.template.value = r.template || '';
  f.vo.value = r.vo || '';
  f.beat.value = r.beat || '';
  f.vo_gain.value = r.vo_gain ?? 1;
  f.beat_gain.value = r.beat_gain ?? 0.25;
  drawTemplates();

  const hs = $('#hooks'); hs.innerHTML = '';
  (r.hooks || []).forEach((h, i) => hs.appendChild(lineRow('hook', h, i)));

  const bs = $('#beats'); bs.innerHTML = '';
  (r.beats || []).forEach((b, i) => bs.appendChild(lineRow('beat', b, i)));

  const hk = $('#prevHook');
  hk.innerHTML = (r.hooks || ['']).map((h, i) =>
    `<option value="${i + 1}">هوك ${i + 1}</option>`).join('');
  previewSoon();
}

/* ---------------------------------------------- المعاينة الحية
   بتبني نفس الصفحة اللي الرندر بيستعملها، فاللي بتشوفه هو اللي هيطلع.
   من غيرها كنت بتستنى ٩٠ ثانية رندر عشان تشوف شكل جملة. */
let PREV_T = 0;

function previewSoon() {
  clearTimeout(PREV_T);
  PREV_T = setTimeout(previewNow, 700);
}

async function previewNow() {
  const r = reel();
  const wrap = $('#prevWrap');
  if (!r || !r.id) {
    wrap.innerHTML = '<div class="noDoc">اختار ريل من على اليمين.</div>';
    return;
  }
  try {
    await api('/api/preview', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({id: r.id, hook: +($('#prevHook').value || 1)})});
  } catch (e) {
    wrap.innerHTML = '<div class="noDoc">ما عرفتش أبني المعاينة:<br>'
      + e.message + '</div>';
    return;
  }
  const box = wrap.getBoundingClientRect();
  const avail = Math.max(180, ($('#prev').clientWidth || 300) - 24);
  const k = avail / 1080;
  wrap.style.width = Math.round(1080 * k) + 'px';
  wrap.style.height = Math.round(1920 * k) + 'px';
  wrap.innerHTML = `<iframe id="prevFrame" src="/preview/index.html?v=${Date.now()}"
     style="width:1080px;height:1920px;transform:scale(${k})"
     scrolling="no"></iframe>`;
}

// ----------------------------------------------------------------- الناتج
let LAST_OUT = null;               // آخر فيديو اتعمل

/* «افتح آخر فيديو»: بعد التصدير المستخدم عايز يتفرّج، مش
   يدوّر في معرض فيه خمسين ملف على اللي لسه خارج. */
(() => {
  const b = document.getElementById('outLast');
  if (!b) return;
  b.onclick = () => {
    if (!LAST_OUT) return toast('مفيش فيديو اتصدر لسه.');
    playOut(LAST_OUT);
  };
})();

async function drawOutputs() {
  const g = $('#grid');
  g.innerHTML = '<div class="empty">بيحمل…</div>';
  const list = await api('/api/outputs');
  if (!list.length) {
    g.innerHTML = `<div class="empty">${VW_T('empty.outputs')}</div>`;
    return;
  }
  g.innerHTML = '';
  LAST_OUT = list[0] || null;        // الأحدث، عشان «افتح آخر فيديو»
  list.forEach(o => {
    const c = document.createElement('div');
    c.className = 'card';
    c.tabIndex = 0;
    c.title = 'اضغط عشان تتفرج';
    // الفيديوهات جاية من مكانين (ريلز النص · تصدير المونتاج)،
    // فكل كارت بيقول هو من مين — وإلا الليستة بتبقى خليط
    c.innerHTML =
      (o.thumb ? `<img src="${o.thumb}" alt="">` : '<img alt="">') +
      (o.from ? `<span class="ob">${o.from}</span>` : '') +
      `<div class="meta"><div class="nm">${o.name}</div>
       <div class="sub">${o.mb} ميجا · ${o.when}</div></div>`;
    const open = () => playOut(o);
    c.onclick = open;
    c.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { open(); e.preventDefault(); } };
    g.appendChild(c);
  });
}

// ----------------------------------------------------------------- الرندر
const TITLES = { reels: 'بيصدر الريلز', polish: 'بيجهز الفيديو',
                 matte: 'بيعزل الشخص', edit: VW_T('ex.title'),
                 transcribe: 'بيفرغ الصوت', fetch: 'بينزل',
                 convert: 'بيحول', analyze: 'بيحلل المونتاج',
                 cutout: 'بيعزل الشخص', match: 'بيوحد اللقطات' };
let VC = null;             // آخر تفريغ
let GB = null;             // آخر ملف اتجاب أو اتحوّل

/* التايم لاين بيبعت رقم الشغل هنا عشان نفس نافذة السجل تشتغل */
window.watchJob = function (id, kind, title) {
  $('#overlay').hidden = false;
  $('#jobLog').textContent = '';
  $('#jobClose').disabled = true;
  $('#jobTitle').textContent = title || VW_T('ex.title');
  RENDER_KIND = kind || 'edit';
  poll(id);
};

async function render(target, kind = 'reels') {
  $('#overlay').hidden = false;
  $('#jobLog').textContent = '';
  $('#jobClose').disabled = true;
  $('#jobTitle').textContent =
    kind === 'reels' ? (target ? `بيصدر ${target}…` : 'بيصدر كل الريلز…')
                     : TITLES[kind] + '…';

  RENDER_KIND = kind;
  const { id } = await api('/api/render', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ kind, target: target || null }),
  });

  poll(id);
}

/* سبب الوقفة بلغة بني آدم.

   كان بيعرض آخر سطر من المحرّك زي ما هو: «المستند فيه مشاكل —
   اتصلّحت الأول.» — جملة مش بتقول للمستخدم يعمل إيه، والأسطر
   اللي فيها المشكلة الحقيقية (اللي أولها ✗) فوقها في السجل.
   هنا بنمسك الحالات المعروفة ونقول الحكاية كاملة. */
function jobWhy(lines) {
  const all = (lines || []).map(l => VW_PLAIN(l).trim()).filter(Boolean);
  const txt = all.join('\n');
  const esc = x => String(x).replace(/&/g, '&amp;')
    .replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const bad = all.filter(l => l.startsWith('✗')).map(l => l.slice(1).trim());

  let head;
  if (bad.length) head = VW_T('err.check');
  else if (/فاضي/.test(txt) && /مفيش حاجة ترندر/.test(txt))
    head = VW_T('err.empty');
  else if (/chromium|chrome|BrowserType|Executable doesn/i.test(txt))
    head = VW_T('err.chrome');
  else if (/No space left|WinError 112|مساحة/i.test(txt))
    head = VW_T('err.space');
  else if (/ffmpeg|ملف فاضي/i.test(txt)) head = VW_T('err.ffmpeg');
  else {
    const m = /(?:FileNotFoundError|مش موجود)[:\s]+(.+)/.exec(txt);
    head = m ? VW_T('err.missing', {f: m[1].slice(0, 90)})
             : VW_T('err.unknown', {why: all.slice(-1)[0] || '—'});
  }
  return esc(head) + (bad.length
    ? '<ul class="whylist">' +
      bad.slice(0, 8).map(b => '<li>' + esc(b) + '</li>').join('') +
      (bad.length > 8 ? '<li>…و' + (bad.length - 8) + ' كمان</li>' : '') +
      '</ul>'
    : '');
}

/* بيتابع شغل شغّال ويملا نافذة السجل. بيستخدمه الرندر والتايم لاين. */
let JOB_ID = null;      // الشغل الشغّال — زرار «وقّف» بيقفله

function poll(id) {
  JOB_T0 = Date.now();
  JOB_ID = id;
  $('#jobStop').hidden = false;
  $('#jobStop').disabled = false;
  $('#jobStop').textContent = 'وقف';
  const bar = $('#jobBar'), fill = bar.querySelector('i'), now = $('#jobNow');
  bar.className = 'wait'; fill.style.width = '0';
  now.textContent = 'بيشتغل…';

  const tick = setInterval(async () => {
    const j = await api('/api/jobs?id=' + id);
    const log = $('#jobLog');
    log.textContent = j.lines.join('\n');
    log.scrollTop = log.scrollHeight;
    // السجل بيفضل مطوي حتى لو وقع: السبب بكلام عادي مكتوب فوقه

    // آخر سطر فيه i/n من المحرّك = تقدم حقيقي. مفيش؟ يبقى «شغّال» وبس.
    const secs = Math.round((Date.now() - JOB_T0) / 1000);
    let pct = null, what = '';
    for (let i = j.lines.length - 1; i >= 0 && i > j.lines.length - 14; i--) {
      const L = j.lines[i];
      // المونتاج بيطبع رقم الفريم لوحده في السطر
      let m = /^\s*(\d+)\s*\/\s*(\d+)\s*$/.exec(L);
      if (m && +m[2] > 0) {
        pct = Math.min(100, +m[1] / +m[2] * 100);
        what = `فريم ${m[1]} من ${m[2]}`;
        break;
      }
      // الريلز بتطبع [n/N] أول ما تبدأ الملف ده — يعني n-1 خلصوا
      m = /\[(\d+)\/(\d+)\]/.exec(L);
      if (m && +m[2] > 0) {
        pct = Math.min(100, (+m[1] - 1) / +m[2] * 100);
        what = `ملف ${m[1]} من ${m[2]}`;
        break;
      }
    }
    if (pct === null) {
      bar.className = 'wait';
      fill.style.width = '';          // الستايل السطري بيغلب الكلاس
      now.textContent = `بيشتغل… ${secs}ث`;
    } else {
      bar.className = pct > 0 ? '' : 'wait';
      fill.style.width = pct.toFixed(1) + '%';
      now.textContent = `${what} · ${Math.round(pct)}٪ · ${secs}ث`;
    }

    if (j.done) {
      clearInterval(tick);
      JOB_ID = null;
      $('#jobStop').hidden = true;
      $('#jobClose').disabled = false;
      if (j.stopped) {
        $('#jobTitle').textContent = 'اتوقف';
        bar.className = '';
        fill.style.width = '0';
        now.textContent = `اتوقف بعد ${secs}ث`;
        return;
      }
      bar.className = '';
      fill.style.width = '100%';
      if (j.ok) {
        $('#jobTitle').textContent = 'خلص ✓';
        const made = j.lines.filter(l => /\.mp4/i.test(l)).slice(-1)[0] || '';
        const where = {
          fetch: 'الملف نزل في <code>_drops/</code> — تحت تقدر تحوله أو تضيفه للمونتاج.',
          convert: 'الملف اتحول — تحت تقدر تضيفه للمونتاج.',
          transcribe: 'التفريغ خلص — السطور تحت، عدلها زي ما تحب.',
          sound: 'خلص — الأرقام تحت.',
          analyze: 'التحليل خلص — الأرقام والصورة تحت.',
          cutout: 'العزل خلص — نزل على تراك جديد فوق اللقطة الأصلية.',
          match: 'اللقطات اتوحدت — التعريض والحرارة اتظبطوا على كل لقطة.',
        }[RENDER_KIND] ||
          'الملف في فولدر الناتج — افتح تبويب <b>الناتج</b> أو زرار ' +
          '<b>شوف الناتج</b> فوق.';
        now.innerHTML = `خلص في ${secs}ث. ` + where +
          (RENDER_KIND === 'reels' && made
            ? ` <span class="where">${made.trim()}</span>` : '');
        if (RENDER_KIND === 'edit') {
          /* «الملف في فولدر الناتج» كان بيسيب المستخدم يدوّر.
             المسار بيتطبع في آخر سطر: «خلص: <مسار>  (N ميجا)». */
          const L = j.lines.filter(l => /^خلص:/.test(l)).slice(-1)[0] || '';
          const m = /^خلص:\s+(.+?)\s+\(/.exec(L);
          now.innerHTML = VW_T('ex.doneIn', {s: secs}) + ' ' +
            (m ? '<code>' + m[1] + '</code>' : '');
          if (m) {
            const b = document.createElement('button');
            b.className = 'go';
            b.style.marginTop = '10px';
            b.textContent = VW_T('ex.open');
            b.onclick = () => playOut({path: m[1], name: m[1].split(/[\\/]/).pop()});
            now.appendChild(document.createElement('br'));
            now.appendChild(b);
          }
          drawOutputs();
        }
        else if (RENDER_KIND === 'match') { window.vwReopen?.(); }
        else if (RENDER_KIND === 'cutout') { window.vwCutoutDone?.(); }
        else if (RENDER_KIND === 'times') { fillTimes(); }
        else if (RENDER_KIND === 'transcribe') { vcLoadResult(); }
        else if (RENDER_KIND === 'sound') { snLoadResult(); }
        else if (RENDER_KIND === 'fetch') { gbLoad('fetched'); }
        else if (RENDER_KIND === 'convert') { gbLoad('converted'); }
        else if (RENDER_KIND === 'analyze') { anLoad(); }
        else {
          drawOutputs();
          if (RENDER_KIND === 'matte') drawCut();
        }
      } else {
        $('#jobTitle').textContent = VW_T('ex.failed');
        fill.style.background = '#a8362a';
        now.innerHTML = jobWhy(j.lines);
      }
    }
  }, 900);
}

// --------------------------------------------------------- الفيديو الخام
let POL = null;
let RENDER_KIND = 'reels';
let POL_T = null;

function savePolish() {
  clearTimeout(POL_T);
  POL_T = setTimeout(async () => {
    await api('/api/polish', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(POL),
    });
    toast('اتحفظ', 1200);
  }, 700);
}

function fillRaw() {
  const f = $('#rawForm');
  const c = POL.crop || [0, 0, 0, 0];
  const g = POL.grade || {};
  const cs = POL.caption_style || {};
  f.elements.in.value = POL.in || '';
  f.elements.out.value = POL.out || '';
  f.cx.value = c[0]; f.cy.value = c[1]; f.cw.value = c[2]; f.ch.value = c[3];
  f.push_in.value = POL.push_in ?? 0;
  f.brightness.value = g.brightness ?? 0;
  f.contrast.value = g.contrast ?? 1;
  f.saturation.value = g.saturation ?? 1;
  f.loudness.value = POL.loudness ?? -14;
  f.capsize.value = cs.size ?? 54;
  f.captions.value = POL.captions === 'auto' ? 'auto' : 'off';
  $('#rawJson').value = JSON.stringify(POL, null, 2);
}

function readRaw() {
  const f = $('#rawForm');
  const n = x => parseFloat(f[x].value) || 0;
  POL.in = f.elements.in.value;
  POL.out = f.elements.out.value;
  POL.crop = [n('cx'), n('cy'), n('cw'), n('ch')];
  POL.push_in = n('push_in');
  POL.grade = Object.assign(POL.grade || {}, {
    brightness: n('brightness'), contrast: n('contrast'), saturation: n('saturation'),
  });
  POL.loudness = n('loudness');
  POL.caption_style = Object.assign(POL.caption_style || {}, { size: n('capsize') });
  if (f.captions.value === 'auto') POL.captions = 'auto';
  else if (POL.captions === 'auto') POL.captions = [];
  $('#rawJson').value = JSON.stringify(POL, null, 2);
  savePolish();
}

async function drawCut() {
  const g = $('#cutOut');
  g.innerHTML = '';
  ['matte.mp4', 'plate.mp4', 'segments.json'].forEach(n => {
    const d = document.createElement('div');
    d.className = 'card';
    d.innerHTML = `<div class="meta"><div class="nm">_matte/${n}</div>
                   <div class="sub">اتعمل</div></div>`;
    g.appendChild(d);
  });
}

async function initRaw() {
  POL = await api('/api/polish');
  fillRaw();

  $$('#rawForm input, #rawForm select').forEach(el => {
    el.oninput = readRaw;
    el.onchange = readRaw;
  });

  $$('[data-pick]').forEach(b => b.onclick = async () => {
    const which = b.dataset.pick;
    toast('افتح نافذة الاختيار…', 1500);
    const audio = which === 'vo' || which === 'beat';
    const { path } = await api('/api/pick?kind=' +
      (which === 'out' ? 'save' : audio ? 'audio' : 'video'));
    if (!path) return;
    if (audio) {
      const f = $('#form');
      f[which].value = path;
      f[which].dispatchEvent(new Event('input', {bubbles: true}));
    } else {
      $('#rawForm').elements[which].value = path; readRaw();
    }
  });

  $('#applyJson').onclick = () => {
    try {
      POL = JSON.parse($('#rawJson').value);
    } catch (e) {
      return toast('الجيسون مكسور: ' + e.message, 5000);
    }
    fillRaw(); savePolish();
  };

  $('#runRaw').onclick = () => render(null, 'polish');
  $('#runCut').onclick = () => render(null, 'matte');
}

/* مكتبة القوالب — كروت بمعاينة حقيقية من templates/previews/.
   الكارت بيحرّك نفس الـ<select> القديم، فمفيش حاجة تانية اتغيّرت. */
function drawTemplates() {
  const g = $('#tplGrid');
  if (!g) return;
  const cur = $('#form').template.value || '';
  const cards = [{id: '', name: 'الافتراضي', preview: null}, ...PRESETS];
  g.innerHTML = cards.map(p => `
    <button type="button" class="tpl${p.id === cur ? ' on' : ''}"
            data-tpl="${p.id}" aria-pressed="${p.id === cur}">
      ${p.preview ? `<img src="${p.preview}" alt="" loading="lazy">`
                  : `<span class="none">—</span>`}
      <span class="nm">${p.name}</span>
    </button>`).join('');
  g.querySelectorAll('[data-tpl]').forEach(b => b.onclick = () => {
    const sel = $('#form').template;
    sel.value = b.dataset.tpl;
    sel.dispatchEvent(new Event('change', {bubbles: true}));
    drawTemplates();
  });
}

/* رسالة خطأ جنب الزرار اللي سبّبها، مش في مكان تاني */
function errNear(btn, msg) {
  if (!btn) return toast(msg, 6000);
  const host = btn.parentElement;
  let box = host.querySelector('.err');
  if (!box) { box = document.createElement('div'); box.className = 'err';
              host.appendChild(box); }
  box.textContent = msg;
  clearTimeout(box._t);
  box._t = setTimeout(() => box.remove(), 9000);
}

/* مشغّل الناتج — الكارت كان صورة وبس، دلوقتي بتتفرّج على الريل جوه الأداة */
function playOut(o) {
  const v = $('#playVid');
  v.src = '/file?p=' + encodeURIComponent(o.path);
  $('#playName').textContent = o.name;
  $('#playPath').innerHTML = '<code>' + o.path + '</code>';
  $('#playOv').hidden = false;
  v.play().catch(() => {});
}

function closePlayer() {
  const v = $('#playVid');
  v.pause(); v.removeAttribute('src'); v.load();
  $('#playOv').hidden = true;
}

/* السطور من التفريغ ← هوك + بيتس في مواعيدها */
async function fillTimes() {
  const r = reel();
  if (!r) return;
  let t;
  try { t = await api('/api/transcript'); }
  catch (e) { return toast('التفريغ ما طلعش: ' + e.message, 6000); }
  const lines = t.lines || [];
  if (!lines.length) return toast('مالقيتش كلام في الصوت.', 6000);

  r.hooks = [lines[0].text];
  r.beats = lines.slice(1).map(l => ({t: +l.t.toFixed(1), text: l.text}));
  r.duration = Math.ceil(t.seconds);
  queueSave(); drawList(); select(SEL);
  toast(`${lines.length} سطر في مواعيدها · الطول ${r.duration}ث`, 7000);
}

/* ------------------------------------------------- استورد وحوّل */
function gbShow(r) {
  GB = r;
  $('#gbOut').hidden = false;
  $('#gbName').textContent = r.name || r.src;
  const bits = [];
  if (r.site) bits.push(r.site);
  if (r.uploader) bits.push(r.uploader);
  if (r.dur) bits.push(r.dur.toFixed(0) + 'ث');
  if (r.mb) bits.push(r.mb + ' ميجا');
  $('#gbInfo').textContent = bits.join(' · ') || '—';
  $('#gbSrc').value = r.src;
}

function gbJob(kind, body, title) {
  $('#overlay').hidden = false;
  $('#jobLog').textContent = '';
  $('#jobClose').disabled = true;
  $('#jobTitle').textContent = title;
  RENDER_KIND = kind;
  return api(kind === 'fetch' ? '/api/fetch' : '/api/convert', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body),
  }).then(j => poll(j.id));
}

/* نتيجة تحليل الكاتس — أرقام الإيقاع + الصورة اللي فيها كل اللقطات */
async function anLoad() {
  let r;
  try { r = await api('/api/analysis'); }
  catch (e) { return toast('التحليل ما طلعش: ' + e.message, 6000); }
  const box = $('#anStats');
  const cell = (big, small) =>
    `<div class="card" style="padding:10px 14px; min-width:120px">
       <div class="nm" style="font-size:19px">${big}</div>
       <div class="sub">${small}</div></div>`;
  box.innerHTML =
    cell(r.cuts, `كات في ${r.seconds.toFixed(0)} ثانية`) +
    cell(r.hard_cuts, 'منهم قطع حاد') +
    cell(r.avg.toFixed(2) + 'ث', 'متوسط اللقطة') +
    cell(r.min.toFixed(2) + 'ث', `أقصر لقطة · عند ${r.min_at.toFixed(1)}`) +
    cell(r.max.toFixed(2) + 'ث', `أطول لقطة · عند ${r.max_at.toFixed(1)}`) +
    cell(r.shots.length, 'لقطة');
  if (r.sheet_url) {
    $('#anSheet').src = r.sheet_url + '&v=' + Date.now();
    $('#anSheetLink').href = r.sheet_url;
  }
  $('#anOut').hidden = false;
  $('#anOut').scrollIntoView({behavior: 'smooth', block: 'start'});
}

async function gbLoad(which) {
  try { gbShow(await api('/api/' + which)); }
  catch (e) { toast('ما طلعش ملف: ' + e.message, 6000); }
}

/* ------------------------------------------------------ صوت ← نص */
function vcDraw() {
  const box = $('#vcLines');
  $('#vcOut').hidden = !VC;
  if (!VC) return;
  $('#vcSum').textContent =
    `${VC.lines.length} سطر · ${VC.seconds.toFixed(1)}ث`;
  box.innerHTML = VC.lines.map((l, i) => `
    <div class="line">
      <input type="number" step="0.1" value="${l.t}" data-vt="${i}"
             style="width:86px" title="بيظهر إمتى">
      <input type="text" value="${l.text.replace(/"/g, '&quot;')}" data-vx="${i}">
      <button type="button" class="x" data-vd="${i}" title="شيل السطر">×</button>
    </div>`).join('');
  box.querySelectorAll('[data-vt]').forEach(el => el.oninput =
    () => { VC.lines[+el.dataset.vt].t = parseFloat(el.value) || 0; });
  box.querySelectorAll('[data-vx]').forEach(el => el.oninput =
    () => { VC.lines[+el.dataset.vx].text = el.value; });
  box.querySelectorAll('[data-vd]').forEach(el => el.onclick =
    () => { VC.lines.splice(+el.dataset.vd, 1); vcDraw(); });
}

// ------------------------------------------------------------- الصوت
async function snLoadResult() {
  let r;
  try { r = await api('/api/sound-result'); }
  catch (e) { return toast('ما طلعش قياس: ' + e.message, 6000); }

  const lv = +$('#snLevel').value;
  const b = r.before || {};
  const gap = b.i == null ? null : lv - b.i;
  const say = [];
  if (b.i == null) say.push('ما قدرتش أقيس — الملف غالبا مفيهوش صوت مسموع.');
  else if (gap >= 6) say.push(`الصوت كان واطي بـ${gap.toFixed(0)} ديسيبل.`);
  else if (gap <= -3) say.push(`الصوت كان عالي بـ${(-gap).toFixed(0)} ديسيبل.`);
  else say.push('مستوى الصوت كان كويس.');
  if (b.tp != null && b.tp > -1)
    say.push(`والقمم كانت لازقة في السقف (${b.tp.toFixed(1)} dBTP) — ` +
             'رفع مباشر كان هيكسرها.');
  if (b.lra != null && b.lra > 14)
    say.push(`والفرق بين الهمس والعالي كبير (${b.lra.toFixed(0)} LU).`);

  $('#snSum').textContent = r.out
    ? `خلص — المستوى بقى ${lv} LUFS`
    : (b.i == null ? 'مفيش صوت' : `الصوت دلوقتي ${b.i.toFixed(1)} LUFS`);
  $('#snSay').innerHTML = say.map(s => `<p class="note">${s}</p>`).join('') +
    (r.out ? `<p class="note">الملف: <code>${r.out}</code> ` +
             `(${r.mb} ميجا)</p>`
           : '<p class="note">ده قياس بس — دوس <b>نقي وارفع</b> للتنفيذ.</p>');
  $('#snOut').hidden = false;
}

function snGo(fix) {
  const src = $('#snSrc').value.trim();
  if (!src) return errNear($('#snRun'), 'اختار ملف الأول.');
  $('#snOut').hidden = true;
  $('#overlay').hidden = false;
  $('#jobLog').textContent = '';
  $('#jobClose').disabled = true;
  $('#jobTitle').textContent = fix ? 'بينقي ويرفع…' : 'بيقيس الصوت…';
  RENDER_KIND = 'sound';
  api('/api/sound', {method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({src, fix,
      level: +$('#snLevel').value, clean: +$('#snClean').value,
      audio_only: $('#snOnly').checked})})
    .then(j => poll(j.id))
    .catch(e => errNear($('#snRun'), 'ما بدأش: ' + e.message));
}

async function vcLoadResult() {
  try {
    VC = await api('/api/transcript');
    VC.src = $('#vcSrc').value.trim();
    vcDraw();
  } catch (e) { toast('التفريغ ما طلعش: ' + e.message, 6000); }
}

// ----------------------------------------------------------------- البداية
async function init() {
  CFG = await api('/api/config');
  if (!CFG.reels) CFG.reels = [];

  const sel = $('#form').template;
  PRESETS = await api('/api/presets');
  PRESETS.forEach(p => {
    const o = document.createElement('option');
    o.value = p.id; o.textContent = p.name;
    sel.appendChild(o);
  });
  drawTemplates();

  ['id', 'cta'].forEach(k => {
    $('#form')[k].oninput = e => { reel()[k] = e.target.value; queueSave(); drawList(); previewSoon(); };
  });

  ['vo', 'beat'].forEach(k => {
    $('#form')[k].oninput = e => {
      const r = reel(); if (!r) return;
      if (e.target.value.trim()) r[k] = e.target.value.trim(); else delete r[k];
      queueSave();
    };
  });
  ['vo_gain', 'beat_gain'].forEach(k => {
    $('#form')[k].oninput = e => {
      const r = reel(); if (!r) return;
      r[k] = parseFloat(e.target.value) || 0; queueSave();
    };
  });

  $('#prevGo').onclick = previewNow;
  $('#prevHook').onchange = previewNow;

  // ⏱ التوقيتات: بيفرّغ التعليق ويحط السطور في مواعيدها
  $('#voTimes').onclick = async () => {
    const r = reel();
    const src = ($('#form').vo.value || '').trim();
    if (!r) return;
    if (!src) return errNear($('#voTimes'), 'حط ملف التعليق الأول.');
    try {
      $('#overlay').hidden = false;
      $('#jobLog').textContent = '';
      $('#jobClose').disabled = true;
      $('#jobTitle').textContent = 'بيفرغ التعليق…';
      RENDER_KIND = 'times';
      const j = await api('/api/transcribe', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({src})});
      poll(j.id);
    } catch (e) { errNear($('#voTimes'), 'ما بدأش: ' + e.message); }
  };
  $('#form').duration.oninput = e => {
    reel().duration = parseInt(e.target.value) || 0; queueSave(); drawList();
  };
  $('#form').template.onchange = e => {
    if (e.target.value) reel().template = e.target.value; else delete reel().template;
    queueSave();
  };

  $$('[data-add]').forEach(b => b.onclick = () => {
    const r = reel(); if (!r) return;
    if (b.dataset.add === 'hook') (r.hooks ||= []).push('');
    else (r.beats ||= []).push({ t: 0, text: '' });
    drawForm(); drawList(); queueSave();
  });

  $('#addReel').onclick = () => {
    CFG.reels.push({ id: 'reel-' + (CFG.reels.length + 1), hooks: [''],
                     beats: [], cta: '', duration: 30 });
    SEL = CFG.reels.length - 1;
    drawList(); drawForm(); queueSave();
  };

  $('#delReel').onclick = () => {
    if (!confirm('تحذف الريل ده من الجيسون؟')) return;
    CFG.reels.splice(SEL, 1);
    SEL = Math.min(SEL, CFG.reels.length - 1);
    drawList(); drawForm(); queueSave();
  };

  $('#renderOne').onclick = async () => {
    if (!reel()) return;
    try { await render(reel().id); }
    catch (e) { errNear($('#renderOne'), 'ما بدأش: ' + e.message); }
  };
  $('#renderAll').onclick = () => render(null);
  $('#jobClose').onclick = () => { $('#overlay').hidden = true; };
  $('#jobStop').onclick = async () => {
    if (!JOB_ID) return;
    $('#jobStop').disabled = true;
    $('#jobStop').textContent = 'بيقف…';
    try {
      await api('/api/job-stop', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({id: JOB_ID})});
    } catch (e) {
      $('#jobStop').disabled = false;
      $('#jobStop').textContent = 'وقف';
    }
  };
  // فتح نافذة ويندوز كان بيغطّي الأداة ويوديك بعيد. الزرار ده بقى
  // بيوديك لتبويب «الناتج» جوه الأداة، وفتح ويندوز بقى اختيار هناك.
  $('#folder').onclick = () => openTool('out', 'الناتج');

  // من «فيديو خام» للمونتاج على طول — ده كان الطريق الناقص بينهم
  const r2e = $('#rawToEdit');
  if (r2e) r2e.onclick = async () => {
    const src = ($('#rawForm') && $('#rawForm').in ? $('#rawForm').in.value : '').trim();
    if (!src) return toast('اختار الفيديو الخام الأول.', 5000);
    try {
      closeTool();
      await new Promise(r => setTimeout(r, 120));
      const name = await window.vwNewEdit(src);
      toast('اتعمل مشروع مونتاج «' + name + '» فيه الفيديو ده.', 6000);
    } catch (e) { toast('ما اتعملش: ' + e.message, 6000); }
  };

  // ---- استورد وحوّل
  $('#gbGet').onclick = () => {
    const url = $('#gbUrl').value.trim();
    if (!/^https?:\/\//.test(url))
      return errNear($('#gbGet'), 'حط لينك يبدأ بـhttp.');
    gbJob('fetch', {url, audio: $('#gbAudio').checked}, 'بينزل الفيديو…')
      .catch(e => errNear($('#gbGet'), 'ما بدأش: ' + e.message));
  };
  $('#gbPick').onclick = async () => {
    const { path } = await api('/api/pick?kind=media');
    if (path) { $('#gbSrc').value = path; gbShow({src: path, name: path}); }
  };
  const conv = fmt => {
    const src = ($('#gbSrc').value || '').trim();
    if (!src) return errNear($('#gbConv'), 'اختار ملف الأول.');
    gbJob('convert', {src, fmt}, 'بيحول لـ' + fmt + '…')
      .catch(e => errNear($('#gbConv'), 'ما بدأش: ' + e.message));
  };
  $('#gbConv').onclick = () => conv($('#gbFmt').value);
  $('#gbSens').oninput = e =>
    $('#gbSensV').textContent = (+e.target.value).toFixed(2);
  $('#gbCuts').onclick = () => {
    const src = ($('#gbSrc').value || '').trim();
    if (!src) return errNear($('#gbCuts'), 'اختار فيديو الأول.');
    $('#overlay').hidden = false;
    $('#jobLog').textContent = '';
    $('#jobClose').disabled = true;
    $('#jobTitle').textContent = 'بيحلل المونتاج…';
    RENDER_KIND = 'analyze';
    api('/api/analyze', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({src, sens: +$('#gbSens').value})})
      .then(j => poll(j.id))
      .catch(e => errNear($('#gbCuts'), 'ما بدأش: ' + e.message));
  };
  $('#gbToMp3').onclick = () => conv('mp3');
  $('#gbToVoice').onclick = () => {
    if (!GB) return;
    $('#vcSrc').value = GB.src;
    openTool('voice', 'صوت ← نص');
    toast('اضغط «فرغ الصوت» — بياخد حوالي تلات أضعاف طول الصوت.', 7000);
  };
  $('#gbToEdit').onclick = async () => {
    if (!GB) return;
    try {
      closeTool();
      await new Promise(r => setTimeout(r, 120));
      const name = await window.vwNewEdit(GB.src);
      toast('مشروع «' + name + '» فيه الملف ده.', 6000);
    } catch (e) { toast('ما اتعملش: ' + e.message, 6000); }
  };

  // ---- صوت ← نص
  $('#vcPick').onclick = async () => {
    const { path } = await api('/api/pick?kind=audio');
    if (path) $('#vcSrc').value = path;
  };
  $('#vcUp').onclick = () => $('#vcFile').click();
  $('#vcFile').onchange = async e => {
    const f = e.target.files[0];
    e.target.value = '';
    if (!f) return;
    try {
      toast('بيرفع ' + f.name + '…', 60000);
      const info = await window.vwUpload(f);
      $('#vcSrc').value = info.src;
      toast('اترفع: ' + f.name);
    } catch (err) { toast('ما اترفعش: ' + err.message, 6000); }
  };
  $('#vcRun').onclick = async () => {
    const src = $('#vcSrc').value.trim();
    if (!src) return errNear($('#vcRun'), 'اختار ملف صوت الأول.');
    try {
      $('#overlay').hidden = false;
      $('#jobLog').textContent = '';
      $('#jobClose').disabled = true;
      $('#jobTitle').textContent = 'بيفرغ الصوت…';
      RENDER_KIND = 'transcribe';
      const j = await api('/api/transcribe', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({src, lang: $('#vcLang').value})});
      poll(j.id);
    } catch (e) { errNear($('#vcRun'), 'ما بدأش: ' + e.message); }
  };
  $('#vcToEdit').onclick = async () => {
    if (!VC || !VC.lines.length) return;
    try {
      closeTool();
      await new Promise(r => setTimeout(r, 120));
      const name = await window.vwFromTranscript(VC.src, VC.lines);
      toast('مشروع «' + name + '» فيه الصوت والكابشنز في مواعيدها.', 7000);
    } catch (e) { toast('ما اتعملش: ' + e.message, 6000); }
  };

  $('#vcToReel').onclick = () => {
    if (!VC || !VC.lines.length) return;
    const id = 'من-صوت-' + (CFG.reels.length + 1);
    CFG.reels.push({
      id,
      hooks: [VC.lines[0] ? VC.lines[0].text : ''],
      beats: VC.lines.slice(1).map(l => ({t: +l.t.toFixed(1), text: l.text})),
      cta: '',
      duration: Math.ceil(VC.seconds),
    });
    SEL = CFG.reels.length - 1;
    queueSave(); drawList(); select(SEL);
    openTool('reels', 'ريلز من نص');
    toast('اتعمل ريل «' + id + '» — ظبط القالب وبعدين صدر.', 7000);
  };

  $('#vcCopy').onclick = () => {
    if (!VC) return;
    navigator.clipboard.writeText(VC.lines.map(l => l.text).join('\n'))
      .then(() => toast('اتنسخ')).catch(() => toast('مانسخش'));
  };

  $('#playClose').onclick = closePlayer;
  $('#playOv').onclick = e => { if (e.target.id === 'playOv') closePlayer(); };
  $('#playReveal').onclick = () => $('#folderWin').click();
  /* Esc بيقفل أي لوحة مفتوحة — **آخر واحدة اتفتحت** الأول.
     قبل كده كان بيقفل المشغّل والسلة بس، فاللقطات والسكوب
     والمونتاجات كانوا محتاجين الماوس يوصل لزرار «اقفل». */
  const ESC_OV = ['#playOv', '#binOv', '#stillOv', '#scopeOv', '#pickOv'];
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    if (!$('#playOv').hidden) { closePlayer(); return; }
    // الأعلى في الشاشة = اللي `z-index` بتاعه أكبر، ولو اتساووا
    // يبقى اللي بعده في الصفحة
    const open = ESC_OV.map(s2 => $(s2)).filter(el => el && !el.hidden);
    if (!open.length) return;
    open[open.length - 1].hidden = true;
  });

  $('#folderWin').onclick = async () => {
    try {
      const r = await api('/api/reveal', {method: 'POST'});
      toast('فتحت ' + (r.path || 'الفولدر') + ' — الأداة لسه مفتوحة وراه');
    } catch (e) { /* api() بيقول السبب بنفسه */ }
  };

  // اللي داخل من الشبكة: نوافذ ويندوز بتفتح على جهاز السيرفر مش عنده
  fetch('/api/env').then(r => r.json()).then(env => {
    const op = $('#outPath');
    if (op && env.out) op.innerHTML = 'الملفات بتتحفظ في <code>' + env.out + '</code>';
    if (env.local) return;
    const b = $('#folderWin');
    b.disabled = true;
    b.title = 'الفولدر بيتفتح على جهاز السيرفر، مش على جهازك';
  }).catch(() => {});

  const fp = $('#flowPin');
  if (fp) fp.onclick = () => flowPin();

  $$('.tab[data-tool]').forEach(t => t.onclick = () => {
    openTool(t.dataset.tool, t.textContent.trim());
  });

  await initRaw();

  // المونتاج هو الشاشة الافتتاحية، فلازم يتجهّز من غير ضغطة
  if (window.initTimeline) window.initTimeline();

  if (CFG.reels.length) SEL = 0;
  drawList(); drawForm();
}

init().catch(e => toast('مشكلة في التشغيل: ' + e.message, 6000));


// نسخة الواجهة — تنبيه لو اتحدّثت والصفحة قديمة
checkVer();
setInterval(checkVer, 60000);
addEventListener('focus', checkVer);
addEventListener('DOMContentLoaded', () => {
  const b = document.getElementById('verNote');
  if (b) b.querySelector('button').onclick = () => location.reload();
});

/* ---------------------------------------------- بورد المراجعة
   الفريمات بتتعرض بالثواني. تضغط على فريم، تحوّط بالماوس
   وتكتب — والرسمة بتتحفظ **صورة مسطّحة** فوق الفريم، عشان
   اللي بيقرا الملاحظة يشوف الدايرة بعينه مش إحداثيات. */

let NB = null;          // {name, frames:[...], notes:{t -> {text, png}}}
let NBCUR = null;       // الفريم المفتوح
let NBPATHS = [];       // خطوط الرسمة الحالية

function nbKey(t) { return (+t).toFixed(2); }

async function nbLoad(path) {
  const board = document.getElementById('nbBoard');
  board.innerHTML = '<p class="muted">بيقطع الفريمات…</p>';
  let j;
  try {
    const r = await fetch('/api/board?p=' + encodeURIComponent(path)
      + '&step=1.5' + (location.search ? '&' + location.search.slice(1) : ''));
    j = await r.json();
  } catch (e) { board.innerHTML = '<p class="muted">ما قدرناش نقرا الملف.</p>'; return; }
  if (j.error) { board.innerHTML = '<p class="muted">' + j.error + '</p>'; return; }

  NB = {name: j.name, frames: j.frames, notes: {}};
  for (const n of (j.notes || [])) NB.notes[nbKey(n.t)] = {text: n.text || ''};

  board.innerHTML = '';
  for (const f of j.frames) {
    const fig = document.createElement('figure');
    fig.innerHTML = '<img loading="lazy" src="' + f.url + '" alt="">'
      + '<figcaption><span>' + f.t.toFixed(2) + 'ث</span>'
      + '<span class="mk"></span></figcaption>';
    fig.onclick = () => nbOpen(f);
    board.appendChild(fig);
    f._fig = fig;
  }
  nbPaint();
}

function nbPaint() {
  let n = 0;
  for (const f of NB.frames) {
    const got = NB.notes[nbKey(f.t)];
    const has = !!(got && (got.text || got.png));
    f._fig.classList.toggle('has', has);
    f._fig.querySelector('.mk').textContent = has ? '●' : '';
    if (has) n++;
  }
  document.getElementById('nbCount').textContent =
    n ? (n + ' ملاحظة — متنسيش تحفظ') : '';
}

function nbOpen(f) {
  NBCUR = f; NBPATHS = [];
  const got = NB.notes[nbKey(f.t)] || {};
  document.getElementById('nbT').textContent = 'عند ' + f.t.toFixed(2) + ' ثانية';
  document.getElementById('nbTxt').value = got.text || '';
  const img = document.getElementById('nbImg');
  img.onload = () => {
    const cv = document.getElementById('nbCv');
    cv.width = img.naturalWidth; cv.height = img.naturalHeight;
    nbDraw();
  };
  img.src = f.url;
  document.getElementById('nbPane').hidden = false;
}

function nbDraw() {
  const cv = document.getElementById('nbCv'), c = cv.getContext('2d');
  c.clearRect(0, 0, cv.width, cv.height);
  c.lineWidth = Math.max(3, cv.width / 110);
  c.strokeStyle = '#ED6F5C';
  c.lineCap = c.lineJoin = 'round';
  for (const path of NBPATHS) {
    if (path.length < 2) continue;
    c.beginPath();
    c.moveTo(path[0][0], path[0][1]);
    for (const [x, y] of path.slice(1)) c.lineTo(x, y);
    c.stroke();
  }
}

function nbBind() {
  const cv = document.getElementById('nbCv');
  let on = false;
  const at = e => {
    const r = cv.getBoundingClientRect();
    return [(e.clientX - r.left) / r.width * cv.width,
            (e.clientY - r.top) / r.height * cv.height];
  };
  cv.addEventListener('pointerdown', e => {
    on = true;
    // بيرمي لو المؤشر مش نشط — والرسم بيكمل عادي من غيره
    try { cv.setPointerCapture(e.pointerId); } catch (x) {}
    NBPATHS.push([at(e)]); nbDraw();
  });
  cv.addEventListener('pointermove', e => {
    if (!on) return;
    NBPATHS[NBPATHS.length - 1].push(at(e)); nbDraw();
  });
  cv.addEventListener('pointerup', () => { on = false; });

  document.getElementById('nbUndo').onclick = () => { NBPATHS.pop(); nbDraw(); };
  document.getElementById('nbClear').onclick = () => { NBPATHS = []; nbDraw(); };
  document.getElementById('nbDone').onclick = nbClose;
  document.getElementById('nbPane').addEventListener('click', e => {
    if (e.target.id === 'nbPane') nbClose();
  });

  const mb = document.getElementById('markBtn');
  if (mb) mb.onclick = markNow;
  document.getElementById('nbPick').onchange = e => {
    if (e.target.value) nbLoad(e.target.value);
  };
  document.getElementById('nbSave').onclick = nbSave;
}

/* الملاحظة اللي اتعملت من المونتاج بتتحفظ على طول — مفيش بورد
   مفتوح تجمّع فيه. {name, t} */
let NBONE = null;

/* --------------------------------------------- أدوات فوق المونتاج
   الشاشة ما بتتكرّرش: العنصر نفسه بيتنقل جوه اللوحة وبيرجع مكانه
   لما تقفل، فكل المعالجات بتفضل متربطة زي ما هي. */
let TOOL = null;   // {id, home, next}

function openTool(id, title) {
  closeTool();
  const el = document.getElementById('v-' + id);
  if (!el) return;
  TOOL = {id, home: el.parentNode, next: el.nextSibling, was: el.hidden,
          from: document.activeElement};
  document.getElementById('toolT').textContent = title;
  document.getElementById('toolBody').appendChild(el);
  el.hidden = false;
  document.getElementById('toolPane').hidden = false;
  /* «إنت هنا». `.tab.on` كانت معرّفة في app.css من زمان بس
     مفيش حاجة كانت بتحطّها — فالتبويب المفتوح مكانش بيبان. */
  $$('.tab[data-tool]').forEach(t =>
    t.classList.toggle('on', t.dataset.tool === id));
  $$('.tab[data-tool]').forEach(t =>
    t.setAttribute('aria-pressed', t.dataset.tool === id ? 'true' : 'false'));
  // التركيز يدخل اللوحة، وإلا تاب بيمشي على الصفحة اللي ورا
  const first = el.querySelector(
    'input:not([hidden]),select,textarea,button,[tabindex]');
  (first || document.getElementById('toolX')).focus({preventScroll: true});
  if (id === 'note' && typeof nbFill === 'function') nbFill();
  if (id === 'space' && typeof spaceFill === 'function') spaceFill();
  if (id === 'quran' && window.quranFill) window.quranFill();
  if (id === 'flow' && typeof flowFill === 'function') flowFill();
  if (id === 'out' && typeof drawOutputs === 'function') drawOutputs();
  if (id === 'cmp' && typeof cmpFill === 'function') cmpFill();
}

function closeTool() {
  if (!TOOL) return;
  const el = document.getElementById('v-' + TOOL.id);
  if (el) {
    el.hidden = TOOL.was;
    TOOL.home.insertBefore(el, TOOL.next);
  }
  document.getElementById('toolPane').hidden = true;
  $$('.tab[data-tool]').forEach(t => {
    t.classList.remove('on');
    t.setAttribute('aria-pressed', 'false');
  });
  // التركيز يرجع للزرار اللي فتح اللوحة، مش لأول حاجة في الصفحة
  const back = TOOL.from;
  TOOL = null;
  if (back && back.focus) back.focus({preventScroll: true});
}

/* شيل الهوا: بيعرض اللي لقاه الأول، والتنفيذ بضغطة منفصلة */
async function airScan() {
  const name = (document.getElementById('edPick') || {}).value || '';
  if (!name) return toast('اختار مونتاج الأول', 3000);
  const body = document.getElementById('airBody');
  body.innerHTML = 'بيحلل الصوت…';
  document.getElementById('airPane').hidden = false;
  let j;
  try {
    const r = await fetch('/api/air?name=' + encodeURIComponent(name)
      + (location.search ? '&' + location.search.slice(1) : ''));
    j = await r.json();
  } catch (e) { body.textContent = 'ما قدرناش نحلل الصوت'; return; }
  if (j.error) { body.textContent = j.error; return; }
  const items = (j.found || []).filter(x => x.cut[1] - x.cut[0] >= 0.2);
  if (!items.length) {
    body.innerHTML = 'مفيش هوا يتشال — الكلام متراص أصلا.';
    document.getElementById('airGo').disabled = true;
    return;
  }
  document.getElementById('airGo').disabled = false;
  let h = '<table><tr><th>النوع</th><th>عند</th><th>يتشال</th></tr>';
  for (const it of items)
    h += `<tr><td class="${it.kind === 'آآآه' ? 'uh' : ''}">${it.kind}</td>`
       + `<td class="n">${it.s.toFixed(2)}ث</td>`
       + `<td class="n">${(it.cut[1] - it.cut[0]).toFixed(2)}ث</td></tr>`;
  h += '</table>';
  const tot = items.reduce((a, x) => a + x.cut[1] - x.cut[0], 0);
  h += `<div id="airSum">المجموع ${tot.toFixed(2)}ث — `
     + `الطول ${j.duration.toFixed(2)} ← ${(j.duration - tot).toFixed(2)}ث</div>`;
  body.innerHTML = h;
}

async function airApply() {
  const name = (document.getElementById('edPick') || {}).value || '';
  const go = document.getElementById('airGo');
  go.disabled = true; go.textContent = 'بينفذ…';
  let j = {};
  try {
    const r = await fetch('/api/air' + location.search, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name})});
    j = await r.json();
  } catch (e) { j = {error: 'ما نفعش'}; }
  go.textContent = 'نفذ'; go.disabled = false;
  if (j.error) return toast(j.error, 5000);
  document.getElementById('airPane').hidden = true;
  toast('اتشال الهوا — المونتاج اتحدث', 4000);
  // المستند اتغيّر على السيرفر، فلازم يتقرا من أول وجديد
  if (window.openDoc) openDoc(name);
}

/* ------------------------------------------- غرفة مواد الريل
   البريف، سكرين شوتس الستايل اللي عايزينه، الفوتج، الأصول،
   والمراجعة. كله ملفات على الهارد في `_room/<اسم الريل>/` —
   فالمساعد بيقراها زي ما هي من غير ما يعدّي على الأداة. */
/* الفلتر كان ضيّق: «أصول» و«ريفرنس» صور بس. فالمستخدم بيفتح
   فولدر فيه ريفرنس فيديو أو ملصق WebM بخلفية شفافة — وهو اللي
   `cutout.py` بيطلّعه أصلا — ونافذة ويندوز بتقول «No items match
   your search» وهي شايفة الملفات. السيرفر مابيرفضش أي امتداد،
   فالمنع كان في الواجهة لوحدها. */
/* الفلتر كان ضيّق: «أصول» و«ريفرنس» صور بس. فالمستخدم بيفتح
   فولدر فيه ريفرنس فيديو أو ملصق WebM بخلفية شفافة — وهو اللي
   `cutout.py` بيطلّعه أصلا — ونافذة ويندوز بتقول «No items match
   your search» وهي شايفة الملفات. السيرفر مابيرفضش أي امتداد،
   فالمنع كان في الواجهة لوحدها.

   والامتدادات مكتوبة **صريحة** جنب الـMIME: `video/*` بتترجم في
   ويندوز للأنواع المسجّلة في الريجستري، و`.MOV` مش مضمونة تكون
   فيها على كل جهاز. الامتداد الصريح بيروح لنافذة ويندوز زي ما هو. */
const VID = '.mp4,.mov,.m4v,.webm,.mkv,.avi,.mts,.3gp';
const IMG = '.jpg,.jpeg,.png,.webp,.gif,.svg,.heic,.avif,.bmp,.tif';
const AUD = '.mp3,.wav,.m4a,.aac,.ogg,.flac,.opus';
const ROOM_SEC = [
  ['ref', 'ريفرنس — الستايل اللي عايزينه',
   'video/*,image/*,' + VID + ',' + IMG],
  ['footage', 'فوتج — لقطات وبي-رول',
   'video/*,image/*,audio/*,' + VID + ',' + IMG + ',' + AUD],
  ['assets', 'أصول — لوجوهات وأيقونات وملصقات',
   'image/*,video/*,' + IMG + ',' + VID],
  ['sfx', 'مؤثرات صوتية',
   'audio/*,video/*,' + AUD + ',' + VID],
];
let ROOM = null;
const ROOM_T = {};

function roomName() { return localStorage.getItem('vw.edit') || ''; }

async function roomShow() {
  if (!roomName()) return toast('افتح ريل الأول');
  $('#roomPane').hidden = false;
  $('#roomName').textContent = roomName();
  $('#roomBody').innerHTML = '<div class="rempty">بنحمل…</div>';
  await roomLoad();
}

async function roomLoad() {
  ROOM = await api('/api/room?name=' + encodeURIComponent(roomName()));
  if (!$('#roomPane').hidden) roomDraw();
  binDraw();
}

function roomPost(body) {
  return api('/api/room', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(Object.assign({name: roomName()}, body))});
}

// الحفظ بعد ما تسكت شويه، وكل خانة ليها مؤقتها — مؤقت واحد
// مشترك كان بيضيّع اللي اتكتب في الخانة التانية
function roomSoon(k, fn, ms = 700) {
  clearTimeout(ROOM_T[k]);
  ROOM_T[k] = setTimeout(fn, ms);
}

function roomDraw() {
  const d = ROOM; if (!d) return;
  const isImg = f => /\.(png|jpe?g|webp|gif|svg|avif)$/i.test(f);
  let h = `<label class="rlab" for="roomBrief">البريف — الهدف والجمهور والممنوعات</label>
<textarea id="roomBrief" data-rtext="brief" class="rtext" rows="4" placeholder="مثال: ريل لشركة ماكينات للخريجين. ممنوع أي أسعار غير اللي في البريف، ولا أي لينكات.">${esc(d.brief || '')}</textarea>
<label class="rlab" for="roomNotes">المراجعة — اكتب ملاحظاتك وأنا بقراها</label>
<textarea id="roomNotes" data-rtext="notes" class="rtext" rows="4" placeholder="مثال: الثانية ١٢ الخلفية باينة متركبة. آخر ٤ ثواني فيه قطع في وسط الصوت.">${esc(d.notes || '')}</textarea>`;

  for (const [key, label] of ROOM_SEC) {
    const items = ((d.sections || {})[key] || {}).items || [];
    h += `<section class="rsec"><div class="rhead">${label}
<span class="grow"></span>
<button type="button" class="mini" data-radd="${key}">＋ ضيف</button></div>
<div class="rdrop" data-rsec="${key}">اسحب الملفات هنا · أو دوس · أو الصق <b>Ctrl+V</b></div>
<div class="rgrid">`;
    h += items.length ? items.map(it => `<figure class="ritem">
${isImg(it.file)
  ? `<img src="/file?p=${encodeURIComponent(it.path)}" alt="" loading="lazy">`
  : `<div class="rno">${esc((it.file.split('.').pop() || '?').toUpperCase())}</div>`}
<figcaption>
<button type="button" class="rdel" data-rsec="${key}" data-rfile="${esc(it.file)}" title="امسح">×</button>
<div class="rfn" title="${esc(it.file)}">${esc(it.file)}</div>
<input class="rnote" data-rsec="${key}" data-rfile="${esc(it.file)}" value="${esc(it.note)}" placeholder="إيه المهم فيه؟">
</figcaption></figure>`).join('') : '<div class="rempty">فاضي</div>';
    h += `</div></section>`;
  }
  h += `<div class="rpath">${esc(d.dir || '')}</div>`;
  $('#roomBody').innerHTML = h;
  roomBind($('#roomBody'));
}

/* ===== لوحة المواد المثبّتة جوه المونتاج =====
   فولدرات بتتفتح زي بن المشروع في برامج المونتاج. العمود ضيّق
   فما ينفعش نرصّ كل الأقسام تحت بعض زي النافذة. */
const BIN_ALL = [['brief', 'البريف'], ['notes', 'المراجعة']]
  .concat(ROOM_SEC.map(s => [s[0], s[1].split(' — ')[0]]));
let BIN_AT = null;                       // الفولدر المفتوح

const FOLDER_SVG =
  '<svg width="38" height="38" viewBox="0 0 48 48" fill="none" ' +
  'stroke="#ED6F5C" stroke-width="3.4" stroke-linejoin="round">' +
  '<path d="M5 14a3 3 0 0 1 3-3h10l4 5h18a3 3 0 0 1 3 3v18a3 3 0 0 1-3 3' +
  'H8a3 3 0 0 1-3-3z"/></svg>';

function binCount(key) {
  const d = ROOM || {};
  if (key === 'brief' || key === 'notes')
    return (d[key] || '').trim() ? 'مكتوب' : 'فاضي';
  const n = (((d.sections || {})[key] || {}).items || []).length;
  return n ? n + (n === 1 ? ' ملف' : ' ملفات') : 'فاضي';
}

function binDraw() {
  const box = $('#binBody');
  if (!box) return;
  if (!roomName()) {
    box.innerHTML = '<div class="empty">افتح مستند مونتاج الأول.</div>';
    return;
  }
  if (!ROOM) { box.innerHTML = '<div class="rempty">بنحمل…</div>'; return; }

  if (BIN_AT === null) {
    box.innerHTML =
      `<div class="bin-h"><strong>${esc(roomName())}</strong>
<span class="grow"></span>
<button type="button" class="bin-b" id="binWide">وسع</button></div>
<div class="bin-g">` +
      BIN_ALL.map(([k, n]) => `<button type="button" class="bin-f" data-bk="${k}">
${FOLDER_SVG}<div class="bin-n">${esc(n)}</div>
<div class="bin-c">${esc(binCount(k))}</div></button>`).join('') +
      `</div><div class="rpath">${esc((ROOM || {}).dir || '')}</div>`;
    $$('[data-bk]', box).forEach(b =>
      b.onclick = () => { BIN_AT = b.dataset.bk; binDraw(); });
    $('#binWide', box).onclick = roomShow;
    return;
  }

  const key = BIN_AT;
  const name = (BIN_ALL.find(x => x[0] === key) || [, key])[1];
  let h = `<div class="bin-h">
<button type="button" class="bin-b" id="binBack">→ رجوع</button>
<strong>${esc(name)}</strong></div>`;

  if (key === 'brief' || key === 'notes') {
    h += `<textarea data-rtext="${key}" class="rtext" rows="16"
placeholder="${key === 'brief'
  ? 'الهدف والجمهور والممنوعات — أنا بقراه قبل ما أبدأ.'
  : 'ملاحظاتك على الريل — أنا بقراها.'}">${esc(ROOM[key] || '')}</textarea>`;
  } else {
    const isImg = f => /\.(png|jpe?g|webp|gif|svg|avif)$/i.test(f);
    const items = ((ROOM.sections || {})[key] || {}).items || [];
    h += `<div class="rdrop" data-rsec="${key}">اسحب الملفات هنا · أو دوس · أو الصق <b>Ctrl+V</b></div>
<div class="rgrid">` + (items.length ? items.map(it => `<figure class="ritem"
 data-rpath="${esc(it.path)}" data-rname="${esc(it.file)}">
${isImg(it.file)
  ? `<img src="/file?p=${encodeURIComponent(it.path)}" alt="" loading="lazy">`
  : `<div class="rno">${esc((it.file.split('.').pop() || '?').toUpperCase())}</div>`}
<figcaption>
<button type="button" class="rdel" data-rsec="${key}" data-rfile="${esc(it.file)}" title="امسح">×</button>
<div class="rfn" title="${esc(it.file)}">${esc(it.file)}</div>
<input class="rnote" data-rsec="${key}" data-rfile="${esc(it.file)}" value="${esc(it.note)}" placeholder="إيه المهم فيه؟">
</figcaption></figure>`).join('') : '<div class="rempty">فاضي</div>') + '</div>';
  }
  box.innerHTML = h;
  $('#binBack', box).onclick = () => { BIN_AT = null; binDraw(); };
  roomBind(box);
}

async function roomUp(sec, files) {
  const list = [...files];
  if (!list.length) return;
  for (const f of list) {
    const r = await fetch('/api/upload?name=' + encodeURIComponent(f.name) +
      '&room=' + encodeURIComponent(roomName()) +
      '&sec=' + encodeURIComponent(sec), {method: 'PUT', body: f});
    const j = await r.json().catch(() => ({}));
    if (j.error) return toast(j.error, 4000);
  }
  toast(list.length > 1 ? `${list.length} ملفات اتضافت` : 'اتضاف');
  await roomLoad();
}

function roomPick(sec) {
  const acc = (ROOM_SEC.find(s => s[0] === sec) || [])[2] || '';
  const i = document.createElement('input');
  i.type = 'file'; i.multiple = true; i.accept = acc;
  i.onchange = () => roomUp(sec, i.files);
  i.click();
}

// بتتنادى على اللوحة المثبّتة وعلى النافذة، فالمكان بيتبعت
/* ===== كليك يمين على ملف في المواد =====
   تلات بنود بالكتير. البنود اللي بتضيف للتايم لاين بتعدّي من
   `window.tlAddPath` — اللوحة دي برّه الـIIFE بتاع `timeline.js`
   فمابتشوفش `DOC` ولا `addInfo`.

   مفيش قايمة فرعية بتراكات زي المراجع: في RTL بتخرج برّه الشاشة،
   و«تراك جديد» بيغطّي الحالة اللي عشانها القايمة الفرعية. */
let BINCM = null;

function binCmClose() { if (BINCM) { BINCM.remove(); BINCM = null; } }

function binCmOpen(x, y, path, file) {
  binCmClose();
  const inEdit = !$('#v-edit').hidden && typeof window.tlAddPath === 'function';
  const m = document.createElement('div');
  m.id = 'cmenu';
  m.innerHTML = `<div class="cmh">${esc(file)}</div>
    <button type="button" data-fm="at"${inEdit ? '' : ' disabled'}
      >أضفه عند المؤشر</button>
    <button type="button" data-fm="new"${inEdit ? '' : ' disabled'}
      >أضفه في تراك جديد</button>
    <div class="cmsep"></div>
    <button type="button" data-fm="open">افتحه</button>
    <button type="button" data-fm="cp">انسخ المسار</button>`;
  document.body.appendChild(m);
  BINCM = m;
  const r = m.getBoundingClientRect();
  m.style.left = Math.max(6, Math.min(x, innerWidth - r.width - 6)) + 'px';
  m.style.top = Math.max(6, Math.min(y, innerHeight - r.height - 6)) + 'px';
  $$('[data-fm]', m).forEach(b => b.onclick = () => {
    const a = b.dataset.fm;
    binCmClose();
    if (a === 'at')  return window.tlAddPath(path, false);
    if (a === 'new') return window.tlAddPath(path, true);
    if (a === 'open') { open('/file?p=' + encodeURIComponent(path), '_blank'); return; }
    if (a === 'cp') navigator.clipboard.writeText(path)
      .then(() => toast('اتنسخ')).catch(() => toast('مانسخش'));
  });
}

addEventListener('pointerdown', e => {
  if (BINCM && !e.target.closest('#cmenu')) binCmClose();
}, true);
addEventListener('keydown', e => { if (e.key === 'Escape') binCmClose(); });


/* اللصق — المستخدم بينسخ صورة أو ملف ويلزقه على طول، من غير ما
   يفتح نافذة ويندوز ولا يسحب بالماوس. الحدث بيتسمع على النافذة
   كلها، فاللصقة بتروح للقسم **الظاهر** قدامه: لو فيه قسم واحد
   مفتوح هو اللي بياخدها، ولو اللوحة بتعرض الأقسام كلها بياخدها
   اللي الماوس فوقه.

   صورة متنسوخة من المتصفح بتيجي من غير اسم أو باسم `image.png`
   ثابت، فتاني لصقة كانت هتبقى `image-1.png` وهكذا — الوقت بيخلّي
   كل واحدة مميّزة وانت عارف جت إمتى. */
function roomPasteWire() {
  if (window._vwPasteOn) return;
  window._vwPasteOn = true;
  addEventListener('paste', async e => {
    const zones = $$('.rdrop').filter(z => z.offsetParent !== null);
    if (!zones.length) return;
    const dt = e.clipboardData;
    if (!dt) return;
    let files = [...(dt.files || [])];
    if (!files.length) {
      files = [...(dt.items || [])].filter(i => i.kind === 'file')
        .map(i => i.getAsFile()).filter(Boolean);
    }
    if (!files.length) return;
    e.preventDefault();
    const z = zones.find(x => x.classList.contains('over')) || zones[0];
    /* `toISOString` بتدّي توقيت جرينتش، فلصقة الساعة ١١:٣٩ بالليل
       بتطلع اسمها `213908` — الفرق ساعتين والمستخدم بيدوّر عليها
       بالوقت اللي شافه في الساعة. التوقيت المحلي هو المقصود. */
    const d = new Date();
    const st = [d.getHours(), d.getMinutes(), d.getSeconds()]
      .map(n => String(n).padStart(2, '0')).join('');
    files = files.map(f => (f.name && f.name !== 'image.png') ? f
      : new File([f], 'لصقة-' + st + '.' + ((f.type || '').split('/')[1] || 'png'),
                 {type: f.type}));
    z.classList.add('over');
    setTimeout(() => z.classList.remove('over'), 500);
    await roomUp(z.dataset.rsec, files);
  });
  /* القسم اللي الماوس فوقه بياخد اللصقة لما يبقى فيه أكتر من واحد */
  addEventListener('pointerover', e => {
    const z = e.target.closest && e.target.closest('.rdrop');
    if (!z) return;
    $$('.rdrop').forEach(x => { if (x !== z) x.classList.remove('over'); });
    z.classList.add('over');
  });
}

function roomBind(body) {
  if (!body) return;
  roomPasteWire();
  $$('.ritem[data-rpath]', body).forEach(f => f.oncontextmenu = e => {
    e.preventDefault();
    binCmOpen(e.clientX, e.clientY, f.dataset.rpath, f.dataset.rname);
  });
  $$('[data-radd]', body).forEach(b =>
    b.onclick = () => roomPick(b.dataset.radd));

  $$('.rdrop', body).forEach(z => {
    const sec = z.dataset.rsec;
    z.onclick = () => roomPick(sec);
    z.ondragover = e => { e.preventDefault(); z.classList.add('over'); };
    z.ondragleave = () => z.classList.remove('over');
    z.ondrop = e => {
      e.preventDefault(); z.classList.remove('over');
      roomUp(sec, e.dataTransfer.files);
    };
  });

  /* ده بيمسح الملف من `_room/` على القرص فعلا، ومفيش تراجع —
     وكان بيحصل من ضغطة واحدة على × صغيّرة. */
  $$('.rdel', body).forEach(b => b.onclick = async () => {
    if (!confirm(VW_T('del.file', {name: b.dataset.rfile}))) return;
    await roomPost({op: 'delete', sec: b.dataset.rsec, file: b.dataset.rfile});
    await roomLoad();
  });

  $$('.rnote', body).forEach(i => i.oninput = () =>
    roomSoon('n:' + i.dataset.rsec + i.dataset.rfile, () =>
      roomPost({op: 'note', sec: i.dataset.rsec,
                file: i.dataset.rfile, note: i.value})));

  // بالـdata مش بالـid: الاتنين (اللوحة والنافذة) ممكن يرسموا
  // نفس الخانة، والـid المكرّر بيخلّي الربط يمسك واحدة بس
  $$('[data-rtext]', body).forEach(el => {
    const key = el.dataset.rtext;
    /* التأكيد كان توست ٩٠٠ملي في أسفل الشاشة وانت بتكتب فوق —
       فالمستخدم كتب بريف كامل واتحفظ، وقال «مبيتحفظش». الحالة
       بقت لازقة في الخانة نفسها وبتفضل مكتوبة. */
    let st = el.previousElementSibling;
    if (!st || !st.classList.contains('rstate')) {
      st = document.createElement('span');
      st.className = 'rstate';
      el.parentNode.insertBefore(st, el);
    }
    const put = async () => {
      st.textContent = 'بيحفظ…';
      try {
        await roomPost({op: 'text', key, value: el.value});
        /* `roomPost` بتكتب على الديسك بس — و`ROOM` هي اللي اللوحة
           بترسم منها. من غير السطر ده البريف بيتحفظ صح وبيبان
           **فاضي** أول ما تفتح اللوحة تاني، وأول حرف تكتبه بيتحفظ
           فوق اللي اتكتب قبله ويمسحه. */
        if (ROOM) ROOM[key] = el.value;
        st.textContent = 'اتحفظ ✓';
      } catch (e) {
        st.textContent = 'مااتحفظش — ' + (e.message || '');
      }
    };
    el.oninput = () => { st.textContent = 'فيه تعديل…'; roomSoon(key, put); };
    /* الحفظ بيستنى ٧٠٠ملي بعد آخر حرف. لو سبت الخانة قبل كده —
       دوست «رجوع» أو قفلت اللوحة — آخر سطر كان بيروح من غير
       أي رسالة. الخروج من الخانة بينفّذ المعلّق على طول. */
    el.onblur = () => {
      if (ROOM_T[key]) { clearTimeout(ROOM_T[key]); ROOM_T[key] = 0; put(); }
    };
  });
}

function bindHome() {
  const on = (id, fn) => {
    const b = document.getElementById(id); if (b) b.onclick = fn; };
  on('toolGrab',  () => openTool('grab',  'استورد'));
  on('toolVoice', () => openTool('voice', 'صوت ← نص'));
  on('toolSound', () => openTool('sound', 'الصوت'));
  on('snCheck', () => snGo(false));
  on('snRun', () => snGo(true));
  on('snPick', async () => {
    const { path } = await api('/api/pick?kind=audio');
    if (path) $('#snSrc').value = path;
  });
  on('snUp', () => $('#snFile').click());
  $('#snFile').onchange = async e => {
    const f = e.target.files[0];
    e.target.value = '';
    if (!f) return;
    try {
      toast('بيرفع ' + f.name + '…', 60000);
      $('#snSrc').value = (await window.vwUpload(f)).src;
      toast('اترفع: ' + f.name);
    } catch (err) { toast('ما اترفعش: ' + err.message, 6000); }
  };
  on('toolBoard', () => openTool('note',  'مراجعة الفريمات'));
  on('toolX', closeTool);
  on('airBtn', airScan);
  // اللوحة ظاهرة على طول دلوقتي، فالزرار بيفتح النسخة الواسعة
  on('roomBtn', roomShow);
  // بينادى عليها من `timeline.js` بعد ما الاسم الجديد يتكتب
  window.binOnDoc = () => { BIN_AT = null; roomLoad(); };
  binDraw();
  on('roomX', () => { $('#roomPane').hidden = true; });
  on('airGo', airApply);
  on('airX', () => { document.getElementById('airPane').hidden = true; });
  const pane = document.getElementById('toolPane');
  if (pane) pane.addEventListener('click', e => {
    if (e.target.id === 'toolPane') closeTool(); });

  addEventListener('keydown', e => {
    if (e.key === 'Escape' && TOOL) closeTool(); });
}

function nbTime() {
  const m = /(\d+):(\d+)\.(\d+)/.exec(
    (document.getElementById('tc') || {}).textContent || '');
  return m ? (+m[1] * 60 + +m[2] + +m[3] / 100) : 0;
}

async function markNow() {
  const name = (document.getElementById('edPick') || {}).value || '';
  if (!name) return toast('اختار مونتاج الأول', 3000);
  const t = nbTime();
  let j;
  try {
    const r = await fetch('/api/shot?name=' + encodeURIComponent(name)
      + '&t=' + t + (location.search ? '&' + location.search.slice(1) : ''));
    j = await r.json();
  } catch (e) { return toast('ما قدرناش نجيب الفريم', 4000); }
  if (j.error) return toast(j.error, 5000);

  NBONE = {name: j.name, t: j.t};
  NBCUR = {t: j.t, url: j.url};
  NBPATHS = [];
  document.getElementById('nbT').textContent =
    'عند ' + j.t.toFixed(2) + ' ثانية — ' + j.name;
  document.getElementById('nbTxt').value = '';
  const img = document.getElementById('nbImg');
  img.onload = () => {
    const cv = document.getElementById('nbCv');
    cv.width = img.naturalWidth; cv.height = img.naturalHeight;
    nbDraw();
  };
  img.src = j.url;
  document.getElementById('nbPane').hidden = false;
}

async function nbSaveOne() {
  const txt = document.getElementById('nbTxt').value.trim();
  if (!NBPATHS.length && !txt) { NBONE = null; return; }
  let png = '';
  if (NBPATHS.length) {
    const img = document.getElementById('nbImg');
    const cv = document.getElementById('nbCv');
    const flat = document.createElement('canvas');
    flat.width = cv.width; flat.height = cv.height;
    const c = flat.getContext('2d');
    c.drawImage(img, 0, 0, flat.width, flat.height);
    c.drawImage(cv, 0, 0);
    png = flat.toDataURL('image/png');
  }
  // الموجود بيتقرا الأول عشان الحفظ ما يمسحش ملاحظة قديمة
  let old = [];
  try {
    const r = await fetch('/api/board?p=' + encodeURIComponent(
      'edits/' + NBONE.name + '.mp4')
      + (location.search ? '&' + location.search.slice(1) : ''));
    old = ((await r.json()).notes || []).filter(
      n => Math.abs(n.t - NBONE.t) > 0.01).map(
      n => ({t: n.t, text: n.text || '', png: ''}));
  } catch (e) { /* أول ملاحظة */ }
  // ملاحظة قديمة من غير png بترجع بنصّها بس — السيرفر بيسيب رسمتها
  const r2 = await fetch('/api/notes' + (location.search || ''), {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name: NBONE.name, keep: true,
      notes: old.concat([{t: NBONE.t, text: txt, png}])})});
  const j = await r2.json();
  toast(j.error ? j.error : 'اتحفظت عند ' + NBONE.t.toFixed(2) + 'ث', 4000);
  NBONE = null;
  if (window.reloadMarks) window.reloadMarks();
}

/* علامة على المسطرة اتضغطت: بيفتح الفريم برسمته لو ليها */
window.openMarkAt = async function (name, t, markUrl) {
  NBONE = {name, t};
  NBCUR = {t};
  NBPATHS = [];
  let url = markUrl, txt = '';
  try {
    const r = await fetch('/api/notes?name=' + encodeURIComponent(name)
      + (location.search ? '&' + location.search.slice(1) : ''));
    const n = (await r.json()).find(x => Math.abs(x.t - t) < 0.01);
    if (n) txt = n.text || '';
  } catch (e) { /* مفيش */ }
  if (!url) {
    try {
      const r = await fetch('/api/shot?name=' + encodeURIComponent(name)
        + '&t=' + t + (location.search ? '&' + location.search.slice(1) : ''));
      const j = await r.json();
      if (j.error) return toast(j.error, 5000);
      url = j.url;
    } catch (e) { return toast('ما قدرناش نجيب الفريم', 4000); }
  }
  document.getElementById('nbT').textContent =
    'عند ' + t.toFixed(2) + ' ثانية — ' + name;
  document.getElementById('nbTxt').value = txt;
  const img = document.getElementById('nbImg');
  img.onload = () => {
    const cv = document.getElementById('nbCv');
    cv.width = img.naturalWidth; cv.height = img.naturalHeight;
    nbDraw();
  };
  img.src = url + '&v=' + Date.now();
  document.getElementById('nbPane').hidden = false;
};

function nbClose() {
  if (NBONE) {
    const one = NBONE;
    nbSaveOne();
    NBCUR = null;
    document.getElementById('nbPane').hidden = true;
    return;
  }
  if (!NBCUR) { document.getElementById('nbPane').hidden = true; return; }
  const txt = document.getElementById('nbTxt').value.trim();
  const k = nbKey(NBCUR.t);
  if (NBPATHS.length) {
    // الرسمة والفريم في صورة واحدة — ده اللي بيتقري بعدين
    const img = document.getElementById('nbImg');
    const cv = document.getElementById('nbCv');
    const flat = document.createElement('canvas');
    flat.width = cv.width; flat.height = cv.height;
    const c = flat.getContext('2d');
    c.drawImage(img, 0, 0, flat.width, flat.height);
    c.drawImage(cv, 0, 0);
    NB.notes[k] = {text: txt, png: flat.toDataURL('image/png')};
  } else if (txt) {
    NB.notes[k] = Object.assign(NB.notes[k] || {}, {text: txt});
  } else {
    delete NB.notes[k];
  }
  NBCUR = null;
  document.getElementById('nbPane').hidden = true;
  nbPaint();
}

async function nbSave() {
  if (!NB) return;
  const notes = Object.keys(NB.notes).map(k => ({
    t: +k, text: NB.notes[k].text || '', png: NB.notes[k].png || ''}));
  const r = await fetch('/api/notes' + (location.search || ''), {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name: NB.name, notes})});
  const j = await r.json();
  toast(j.error ? j.error : ('اتحفظت ' + j.n + ' ملاحظة'), 4000);
  if (window.reloadMarks) window.reloadMarks();
}

async function nbFill() {
  const sel = document.getElementById('nbPick');
  if (!sel || sel.dataset.done) return;
  sel.dataset.done = '1';
  try {
    const r = await fetch('/api/outputs' + (location.search || ''));
    for (const o of await r.json()) {
      const op = document.createElement('option');
      op.value = o.path; op.textContent = o.name + ' · ' + o.mb + ' ميجا';
      sel.appendChild(op);
    }
  } catch (e) { /* مفيش ناتج لسه */ }
  try {
    const r = await fetch('/api/edits' + (location.search || ''));
    for (const e of await r.json()) {
      const name = (typeof e === 'string') ? e : (e.name || e.id);
      if (!name) continue;
      const op = document.createElement('option');
      op.value = 'edits/' + name + '.mp4';
      op.textContent = name + ' (مونتاج)';
      sel.appendChild(op);
    }
  } catch (e) { /* مفيش مونتاج */ }
}

addEventListener('DOMContentLoaded', () => { nbBind(); nbFill(); bindHome(); });


/* ----------------------------------------------------------- الفلو
   التمبلتس بتثبّت الشكل، والفلو بيثبّت الطريقة. الشاشة بتقرا
   `flows/<اسم>/flow.json` وبتعرض الخطوات والأرقام والفخاخ، وبتعمل
   مونتاج جديد بهيكل الفلو أو تحطّ تدريجه على مونتاج موجود. */

let FLOWS = [];
let FLOPEN = null;           // اسم الفلو المفتوح تفاصيله

/* الخطوات والفخاخ مكتوبة بماركداون بسيط — من غير التحويل ده
   الـ ` و ** بيطلعوا نص خام في الشاشة. `esc` الأول دايما. */
function mdi(t) {
  return esc(t || '')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
}

function flowDoc() {
  // اسم المونتاج المختار في شاشة المونتاج
  const el = document.getElementById('edPick');
  return (el && el.value) || '';
}

async function flowFill() {
  const box = document.getElementById('flowList');
  if (!box) return;
  box.innerHTML = '<p class="note">بيقرا…</p>';
  try {
    FLOWS = (await api('/api/flows')).flows || [];
  } catch (e) { box.innerHTML = ''; return; }
  if (!FLOWS.length) {
    box.innerHTML = '<div class="vw-empty"><p>' +
      esc(VW_T('empty.flows')) + '</p></div>';
    return;
  }
  box.innerHTML = FLOWS.map(f => {
    if (f.error) {
      return '<div class="flowcard"><h3>' + esc(f.name) + '</h3>'
        + '<p class="fnote">مكسور — ' + esc(f.error) + '</p></div>';
    }
    return '<div class="flowcard" data-f="' + esc(f.name) + '">'
      + '<h3>' + esc(f.title) + '</h3>'
      + (f.note ? '<p class="fnote">' + esc(f.note) + '</p>' : '')
      + '<p class="fmeta">' + f.tracks + ' تراك · ' + f.steps + ' خطوة · '
      + f.traps + ' فخ' + (f.from ? ' · من ' + esc(f.from) : '') + '</p>'
      + '<div class="frow">'
      + '<button type="button" class="mini" data-act="show">الخطوات</button>'
      + '<button type="button" class="mini" data-act="new">ابدأ مونتاج منه</button>'
      + '<button type="button" class="mini" data-act="grade">حط أرقامه على المونتاج المفتوح</button>'
      + '</div><div class="flowbody" hidden></div></div>';
  }).join('');

  box.querySelectorAll('.flowcard[data-f]').forEach(card => {
    const name = card.dataset.f;
    card.querySelectorAll('button[data-act]').forEach(b => {
      b.onclick = () => flowAct(b.dataset.act, name, card);
    });
  });
  if (FLOPEN) {
    const c = box.querySelector('.flowcard[data-f="' + FLOPEN + '"]');
    if (c) flowShow(FLOPEN, c);
  }
}

async function flowAct(act, name, card) {
  if (act === 'show') {
    const body = card.querySelector('.flowbody');
    if (!body.hidden) { body.hidden = true; FLOPEN = null; return; }
    return flowShow(name, card);
  }

  if (act === 'new') {
    const nm = prompt('اسم المونتاج الجديد:', name);
    if (!nm) return;
    const r = await api('/api/flow-new', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({flow: name, name: nm}),
    });
    let m = 'اتعمل مونتاج «' + r.name + '» بـ' + r.tracks + ' تراك';
    if ((r.missing || []).length) m += ' · ملفات براند ناقصة: ' + r.missing.length;
    toast(m, 5000);
    if (typeof loadEdits === 'function') loadEdits();
    return;
  }

  if (act === 'grade') {
    const doc = flowDoc();
    if (!doc) return toast('اختار مونتاج في شاشة المونتاج الأول', 3500);
    // معاينة الأول — مش هنكتب في مستند من غير ما نقول هيتغيّر إيه
    const pv = await api('/api/flow-grade', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({flow: name, name: doc}),
    });
    if (!pv.clips.length) return toast('أرقام الطريقة متحطة خلاص على كل الكليبات', 3500);
    const had = pv.clips.filter(c => c.had).length;
    let q = 'هيتحط شكل الطريقة على ' + pv.clips.length + ' كليب في «'
      + doc + '»';
    if (had) q += '، منهم ' + had + ' عليهم شكل تاني هيتمسح';
    if (!confirm(q + '.\nتكمل؟')) return;
    const r = await api('/api/flow-grade', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({flow: name, name: doc, apply: true}),
    });
    toast('اتحط على ' + r.clips.length + ' كليب — افتح المونتاج تاني عشان تشوفه', 5000);
  }
}

async function flowShow(name, card) {
  const body = card.querySelector('.flowbody');
  body.hidden = false;
  body.innerHTML = 'بيقرا…';
  FLOPEN = name;
  let f;
  try { f = await api('/api/flow?name=' + encodeURIComponent(name)); }
  catch (e) { body.hidden = true; FLOPEN = null; return; }

  const KZ = {video: 0, text: 1, sticker: 2};
  const layers = (f.tracks || []).slice().sort((a, b) =>
    (a.z != null ? a.z : (KZ[a.kind] != null ? KZ[a.kind] : 9)) -
    (b.z != null ? b.z : (KZ[b.kind] != null ? KZ[b.kind] : 9)));

  let h = '';
  h += '<h4>الطبقات من تحت لفوق</h4><div class="flowlayer">';
  for (const t of layers) {
    h += '<b>' + esc(t.id) + '</b>'
      + '<span>' + (t.z != null ? 'z=' + t.z : '—') + '</span>'
      + '<span>' + esc(t.name || t.kind) + '</span>'
      + '<span>' + (t.clips || 0) + ' كليب'
      + ((f.grades || {})[t.id] ? ' · تدريج' : '') + '</span>';
  }
  h += '</div>';

  if (f.separation) {
    h += '<p class="fnote">فصل الشخص عن الخلفية: <b>' + f.separation
      + '×</b></p>';
  }

  const gs = Object.keys(f.grades || {});
  if (gs.length) {
    h += '<h4>الأرقام المقيسة</h4><ul>';
    for (const tid of gs) {
      const b = f.grades[tid].basic || {};
      const bits = Object.keys(b).filter(k => k !== 'on')
        .map(k => k + ' ' + b[k]).join(' · ');
      h += '<li><b>' + esc(tid) + '</b> — ' + esc(bits);
      for (const alt of ((f.variants || {})[tid] || [])) {
        const ab = alt.grade.basic || {};
        const abits = Object.keys(ab).filter(k => k !== 'on')
          .map(k => k + ' ' + ab[k]).join(' · ');
        h += '<span class="why">تنويعة (' + alt.clips + ' كليب · '
          + esc((alt.srcs || []).join('، ')) + '): ' + esc(abits) + '</span>';
      }
      h += '</li>';
    }
    h += '</ul>';
  }

  const cps = Object.keys(f.captions || {});
  if (cps.length) {
    h += '<h4>شكل الكابشن</h4><ul>';
    for (const tid of cps) {
      const sh = f.captions[tid];
      h += '<li><b>' + esc(tid) + '</b> — '
        + esc(Object.keys(sh).map(k => k + ' ' + sh[k]).join(' · '));
      for (const alt of ((f.cap_variants || {})[tid] || [])) {
        const ab = alt.shape;
        h += '<span class="why">تنويعة (' + alt.clips + ' كليب · '
          + esc((alt.ids || []).join('، ')) + '): '
          + esc(Object.keys(ab).map(k => k + ' ' + ab[k]).join(' · '))
          + '</span>';
      }
      h += '</li>';
    }
    h += '</ul>';
  }

  if ((f.stickers || []).length) {
    h += '<h4>طبقات البراند</h4><ul>' + f.stickers.map(st =>
      '<li><b>' + esc(st.track) + '</b> — <code>' + esc(st.src)
      + '</code></li>').join('') + '</ul>';
  }

  if ((f.steps || []).length) {
    h += '<h4>الخطوات</h4><ol>' + f.steps.map(st => {
      const line = typeof st === 'string' ? st : (st.do || '');
      const tool = (st && st.tool) ? ' <code>' + esc(st.tool) + '</code>' : '';
      const why = (st && st.why)
        ? '<span class="why">ليه: ' + mdi(st.why) + '</span>' : '';
      return '<li>' + mdi(line) + tool + why + '</li>';
    }).join('') + '</ol>';
  }

  for (const [k, head] of [['checks', 'الفحص'], ['traps', 'فخاخ الطريقة دي']]) {
    if (!(f[k] || []).length) continue;
    h += '<h4>' + head + '</h4><ul>' + f[k].map(x =>
      '<li>' + mdi(typeof x === 'string' ? x : (x.do || '')) + '</li>'
    ).join('') + '</ul>';
  }

  for (const n of (f.pin_notes || [])) {
    h += '<p class="fnote">ملاحظة تثبيت: ' + esc(n) + '</p>';
  }
  body.innerHTML = h;
}

async function flowPin() {
  const doc = flowDoc();
  if (!doc) return toast('اختار مونتاج في شاشة المونتاج الأول', 3500);
  const nm = prompt('اسم الطريقة (إنجليزي، من غير مسافات):', doc);
  if (!nm) return;
  const title = prompt('عنوان عربي قصير:', '') || nm;
  const note = prompt('يتستعمل إمتى؟ سطر واحد:', '') || '';
  const r = await api('/api/flow-pin', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({flow: nm, name: doc, title: title, note: note}),
  });
  toast('اتثبت: ' + r.tracks + ' تراك · ' + r.grades + ' تدريج · '
    + r.stickers + ' طبقة براند'
    + (r.separation ? ' · فصل ' + r.separation + '×' : ''), 6000);
  flowFill();
}

/* ============================================== المساحة

   الفلو بيبصّ ورا (طريقة نجحت). المساحة بتبصّ قدّام: الريل مشهد
   مشهد قبل ما يتبني، وزرار بيحوّلها مونتاج.

   `ui/app.js` مش مغلّف في IIFE — الدوال دي عامة وبتتنادى من
   `openTool`. (عكس `ui/timeline.js` اللي كله جوه `(() => {`،
   واللي بيتكتب بعد قفلته بيبقى برّه ومابيشوفش حاجة.) */
let SP = null;            // المساحة المفتوحة
let SP_META = {kinds: {}, flows: [], trans: []};
let SP_THUMB = {};        // مسار الملف → صورة مصغّرة (بتتجاب مرة)

async function spaceFill() {
  const j = await api('/api/spaces');
  SP_META = {kinds: j.kinds || {}, flows: j.flows || [], trans: j.trans || []};
  const sel = $('#spPick');
  const want = SP ? SP.name : sel.value;
  sel.innerHTML = (j.spaces || []).map(s =>
    `<option value="${s.name}">${s.name} — ${s.dur}ث · ${s.beats} مشهد</option>`
  ).join('');
  if (!j.spaces || !j.spaces.length) {
    /* كانت بتفتح **فاضية تماما**: منسدلة من غير بنود ولوحة
       مخفية، فاللي دخل الشاشة ماكانش يعرف هي بتعمل إيه أصلا. */
    $('#spBody').hidden = true;
    const box = $('#spEmpty');
    if (box) {
      box.hidden = false;
      box.innerHTML = '<div class="vw-empty"><p>' +
        esc(VW_T('empty.spaces')) + '</p>' +
        '<button type="button" class="go" id="spFirst">' +
        esc(VW_T('empty.spacesCta')) + '</button></div>';
      const f = $('#spFirst');
      if (f) f.onclick = () => { const n = $('#spNew'); if (n) n.click(); };
    }
    return;
  }
  { const box = $('#spEmpty'); if (box) { box.hidden = true; box.innerHTML = ''; } }
  sel.value = (j.spaces.some(s => s.name === want) ? want : j.spaces[0].name);
  await spaceOpen(sel.value);
}

async function spaceOpen(name) {
  const j = await api('/api/space?name=' + encodeURIComponent(name));
  SP = j.space;
  $('#spBody').hidden = false;
  $('#spGoal').value = SP.goal || '';
  $('#spWho').value = SP.who || '';
  $('#spNever').value = SP.never || '';
  $('#spFlow').innerHTML = '<option value="">من غير طريقة محفوظة</option>' +
    SP_META.flows.map(f =>
      `<option value="${f}"${f === SP.flow ? ' selected' : ''}>${f}</option>`
    ).join('');
  spaceDraw(j);
}

function spaceDraw(j) {
  $('#spTotal').textContent = (j.total ?? 0) + 'ث';
  const ws = [...(j.bad || []).map(w => ['✗', w]),
              ...(j.warn || []).map(w => ['⚠', w])];
  $('#spWarn').innerHTML = ws.map(([s, w]) =>
    `<div class="w">${s} ${w}</div>`).join('');

  let t = 0;
  const esc = v => String(v == null ? '' : v).replace(/"/g, '&quot;');
  $('#spBeats').innerHTML = (SP.beats || []).map((b, i) => {
    const at = t; t += +b.dur || 0;
    const kinds = Object.entries(SP_META.kinds).map(([k, n]) =>
      `<option value="${k}"${k === b.kind ? ' selected' : ''}>${n}</option>`
    ).join('');
    const trs = SP_META.trans.map(([k, n]) =>
      `<option value="${k}"${k === b.trans ? ' selected' : ''}>${n}</option>`
    ).join('');
    const th = SP_THUMB[b.src];
    return `<div class="beat${b.src ? '' : ' nosrc'}" data-i="${i}"
                 draggable="true">
      <div class="bgrip" title="اسحب عشان ترتب">⠿</div>
      <div class="bthumb">${th ? `<img src="${th}">` :
        (b.src ? '<span>…</span>' : '<span>مفيش مادة</span>')}</div>
      <div class="bmain">
        <div class="bhead">
          <span class="bt">${at.toFixed(1)}ث</span>
          <select data-bk="kind">${kinds}</select>
          <input type="number" data-bk="dur" step="0.1" style="width:72px"
                 value="${+b.dur || 0}">
          <select data-bk="trans" title="الانتقال الداخل على المشهد ده">
            ${trs}</select>
          <button type="button" class="mini bdel" data-bdel="${i}">احذف</button>
        </div>
        <div class="brow"><label>بيحصل إيه</label>
          <input data-bk="shot" value="${esc(b.shot)}"
                 placeholder="وصف اللقطة"></div>
        <div class="brow"><label>الكابشن</label>
          <input data-bk="says" value="${esc(b.says)}"
                 placeholder="الكلام · *كلمة* بلون البراند"></div>
        <div class="brow"><label>المادة</label>
          <input data-bk="src" value="${esc(b.src)}"
                 placeholder="مسار الملف — سيبه فاضي لو لسه ما صورتش"></div>
        <textarea class="bnote" data-bk="note" rows="2"
          placeholder="كومنت: اعمل إيه في المشهد ده">${esc(b.note)}</textarea>
      </div>
    </div>`;
  }).join('');

  $$('#spBeats [data-bk]').forEach(el => el.addEventListener('change', () => {
    const i = +el.closest('.beat').dataset.i;
    const k = el.dataset.bk;
    SP.beats[i][k] = (k === 'dur') ? (+el.value || 0) : el.value;
    spaceSave();
  }));
  $$('#spBeats [data-bdel]').forEach(el => el.addEventListener('click', () => {
    SP.beats.splice(+el.dataset.bdel, 1);
    spaceSave();
  }));
  spaceDrag();
  spaceThumbs();
}

/* الصور المصغّرة بتتجاب مرة واحدة لكل ملف وبتتخزّن: البورد
   بيتبني من أول وجديد مع كل تعديل، فمن غير التخزين كل حرف
   بتكتبه كان هيطلّع ffmpeg. */
async function spaceThumbs() {
  for (const b of (SP.beats || [])) {
    if (!b.src || SP_THUMB[b.src] !== undefined) continue;
    SP_THUMB[b.src] = null;            // علشان ما نطلبهاش مرتين
    try {
      const r = await api('/api/strip?n=1&src=' + encodeURIComponent(b.src));
      if (r.frames && r.frames[0]) {
        SP_THUMB[b.src] = r.frames[0];
        $$('#spBeats .beat').forEach(el => {
          if ((SP.beats[+el.dataset.i] || {}).src === b.src) {
            const t = el.querySelector('.bthumb');
            if (t) t.innerHTML = `<img src="${SP_THUMB[b.src]}">`;
          }
        });
      }
    } catch (e) { /* ملف مش موجود — الكارت بيفضل مخطّط */ }
  }
}

/* السحب للترتيب. HTML5 drag بيكفي هنا: الكروت عمود واحد
   والترتيب بالفهرس، فمفيش داعي لحساب إحداثيات. */
function spaceDrag() {
  let from = null;
  $$('#spBeats .beat').forEach(el => {
    el.addEventListener('dragstart', e => {
      from = +el.dataset.i;
      el.classList.add('drag');
      e.dataTransfer.effectAllowed = 'move';
      // فايرفوكس مابيبدأش السحب من غير بيانات
      e.dataTransfer.setData('text/plain', String(from));
    });
    el.addEventListener('dragend', () => {
      el.classList.remove('drag');
      $$('#spBeats .beat').forEach(x => x.classList.remove('over'));
    });
    el.addEventListener('dragover', e => {
      e.preventDefault();
      e.dataTransfer.dropEffect = 'move';
      if (+el.dataset.i !== from) el.classList.add('over');
    });
    el.addEventListener('dragleave', () => el.classList.remove('over'));
    el.addEventListener('drop', e => {
      e.preventDefault();
      const to = +el.dataset.i;
      if (from === null || to === from) return;
      const [m] = SP.beats.splice(from, 1);
      SP.beats.splice(to, 0, m);
      from = null;
      spaceSave();
    });
  });
}

async function spaceSave() {
  SP.goal = $('#spGoal').value;
  SP.who = $('#spWho').value;
  SP.never = $('#spNever').value;
  SP.flow = $('#spFlow').value;
  const j = await api('/api/space', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({space: SP})});
  SP = j.space;
  spaceDraw(j);
}

function spaceWire() {
  const on = (sel, ev, fn) => { const e = $(sel); if (e) e.addEventListener(ev, fn); };
  on('#spPick', 'change', e => spaceOpen(e.target.value));
  ['#spGoal', '#spWho', '#spNever', '#spFlow'].forEach(s =>
    on(s, 'change', spaceSave));
  on('#spNew', 'click', async () => {
    const name = prompt('اسم المساحة؟');
    if (!name) return;
    const j = await api('/api/space', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({new: true, name, flow: $('#spFlow').value || ''})});
    SP = j.space;
    await spaceFill();
  });
  on('#spAdd', 'click', () => {
    const n = (SP.beats || []).length + 1;
    SP.beats.push({id: 'b' + Date.now().toString(36), kind: 'say',
                   dur: 2.5, shot: '', says: '', src: '', note: ''});
    spaceSave();
  });
  on('#spBuild', 'click', async () => {
    if (!SP) return;
    const r = await api('/api/space/build', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name: SP.name})});
    toast(`اتعمل مونتاج «${r.name}» — ${r.duration}ث · ${r.shots} لقطة · ` +
          `${r.caps} كابشن` +
          (r.missing ? ` · ⚠ ${r.missing} مشهد من غير مادة` : ''), 8000);
  });
}
spaceWire();

/* ---------------------------------------------- قبل / بعد
   نسختين بنفس المؤشر. التشغيل بيشغّل الاتنين والسحب بيسحبهم
   سوا — ولو اتفرّقوا في النص، التصحيح بيرجّعهم.

   والأهم: تحت الصور **أرقام**. الفرق في السطوع والتشبّع والدفا
   وحياد الأبيض، لكل علامة وللريل كله. «حاسس إنها أدفى» مش حكم،
   و«أدفى بـ8.3» حكم.                                          */
let CMP = null, CMPi = -1, CMPwipe = false, CMPtimer = 0;

async function cmpFill() {
  const a = $('#cmpA'), b = $('#cmpB');
  if (!a || !b || a.dataset.on) return;
  a.dataset.on = '1';
  // الزراير بتتربط **قبل** الجلب: الليستة بتاخد ثانية، وفي الثانية
  // دي الضغطة كانت بتروح في الهوا من غير أي رسالة.
  $('#cmpGo').onclick = cmpRun;
  $('#cmpMode').onclick = () => {
    // الوقت لازم يتاخد **قبل** التبديل: `cmpV` بترجّع فيديو
    // النمط الحالي، فبعد التبديل بتقرا من فيديو لسه على صفر
    const t = cmpNow();
    CMPwipe = !CMPwipe;
    cmpDraw();
    const go = () => cmpSeek(t);
    const v = cmpV('a');
    if (v.readyState >= 2) go(); else v.addEventListener('loadeddata', go, {once: true});
  };
  $('#cmpPlay').onclick = cmpPlay;
  $('#cmpPrev').onclick = () => cmpSeek(cmpNow() - 1 / 30);
  $('#cmpNext').onclick = () => cmpSeek(cmpNow() + 1 / 30);
  $('#cmpSeek').oninput = e => {
    const d = Math.max(cmpV('a').duration || 0, cmpV('b').duration || 0);
    cmpSeek(d * e.target.value / 1000);
  };
  cmpBarWire();

  let vs = [];
  try {
    vs = await (await fetch('/api/videos')).json();
  } catch (e) {
    $('#cmpMsg').textContent = 'ماقدرتش أجيب ليستة الفيديوهات';
    return;
  }
  const opt = v => `<option value="${v.path.replace(/"/g, '&quot;')}">`
    + `${v.where} · ${v.name} · ${v.dur}ث</option>`;
  if (vs.length < 2) {
    $('#cmpMsg').textContent = VW_T('empty.compare');
    return;
  }
  a.innerHTML = b.innerHTML = vs.map(opt).join('');
  if (vs.length > 1) b.selectedIndex = 1;
  a.dataset.ready = '1';
}

const cmpV = s => $(CMPwipe ? (s === 'a' ? '#cmpWa' : '#cmpWb')
                            : (s === 'a' ? '#cmpVa' : '#cmpVb'));
const cmpNow = () => cmpV('a').currentTime || 0;

async function cmpRun() {
  const a = $('#cmpA').value, b = $('#cmpB').value;
  if (!a || !b) { $('#cmpMsg').textContent = 'الليستة لسه بتحمل — ثانية'; return; }
  if (a === b) return toast('النسختين نفس الملف', 3000);
  $('#cmpMsg').textContent = 'بيقيس…';
  $('#cmpGo').disabled = true;
  try {
    const r = await fetch('/api/compare', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({a, b})});
    const j = await r.json();
    if (j.error) { $('#cmpMsg').textContent = j.error; return; }
    CMP = j; CMPi = -1;
    $('#cmpMsg').textContent =
      `${j.nameA} (${j.durA}ث) ←→ ${j.nameB} (${j.durB}ث) · ${j.marks.length} علامة`;
    cmpDraw();
  } catch (e) {
    $('#cmpMsg').textContent = 'مشكلة: ' + e.message;
  } finally { $('#cmpGo').disabled = false; }
}

function cmpDraw() {
  if (!CMP) return;
  $('#cmpStage').hidden = false;
  $('#cmpCtl').hidden = false;
  $('#cmpPair').hidden = CMPwipe;
  $('#cmpWipe').hidden = !CMPwipe;
  $('#cmpMode').textContent = CMPwipe ? '▭ جنب بعض' : '🪄 مساحة';
  $('#cmpLa').textContent = 'قبل · ' + CMP.nameA;
  $('#cmpLb').textContent = 'بعد · ' + CMP.nameB;
  const t = cmpNow();
  for (const [id, url] of [['#cmpVa', CMP.urlA], ['#cmpVb', CMP.urlB],
                           ['#cmpWa', CMP.urlA], ['#cmpWb', CMP.urlB]]) {
    const v = $(id);
    if (v.dataset.src !== url) { v.src = url; v.dataset.src = url; delete v.dataset.want; }
  }

  $('#cmpMarks').innerHTML = CMP.marks.map((m, i) =>
    `<button type="button" class="cmpMark" data-i="${i}">${m.t}s</button>`).join('');
  $$('#cmpMarks .cmpMark').forEach(b => b.onclick = () => cmpPick(+b.dataset.i));

  const LBL = {lum: 'السطوع', sat: 'التشبع', warm: 'الدفا', white: 'حياد الأبيض'};
  $('#cmpAvg').innerHTML = Object.keys(LBL).map(k => {
    const v = CMP.avg[k]; if (!v) return '';
    const cls = v.d > 0 ? 'cmpUp' : v.d < 0 ? 'cmpDn' : '';
    return `<div class="cmpStat"><i>${LBL[k]} — المتوسط</i>`
      + `<b class="${cls}">${v.d > 0 ? '+' : ''}${v.d}</b> `
      + `<s>${v.a} ← ${v.b}</s></div>`;
  }).join('');

  $('#cmpStrip').innerHTML = CMP.marks.map((m, i) => {
    const d = m.d, sg = x => (x > 0 ? '+' : '') + x;
    return `<div class="cmpCell" data-i="${i}">
      <div class="two"><img src="${m.ua || ''}" alt=""><img src="${m.ub || ''}" alt=""></div>
      <div class="tt">${m.t}s</div>
      <div class="dd">سطوع ${sg(d.lum)} · تشبع ${sg(d.sat)}<br>
        دفا ${sg(d.warm)} · أبيض ${sg(d.white)}</div></div>`;
  }).join('');
  $$('#cmpStrip .cmpCell').forEach(c => c.onclick = () => cmpPick(+c.dataset.i));
  if (t > 0) cmpSeek(t);
}

function cmpPick(i) {
  CMPi = i;
  $$('#cmpMarks .cmpMark').forEach((b, j) => b.classList.toggle('on', j === i));
  $$('#cmpStrip .cmpCell').forEach((c, j) => c.classList.toggle('on', j === i));
  cmpSeek(CMP.marks[i].t);
}

function cmpSeek(t) {
  t = Math.max(0, t);
  for (const s of ['a', 'b']) {
    const v = cmpV(s);
    if (!v) continue;
    // الفيديو ممكن يكون لسه بيحمّل — الضغطة على علامة بعد «قارن»
    // على طول كانت بتروح في الهوا. الوقت بيتسجّل وبيتنفّذ لما يجهز.
    v.dataset.want = t;
    if (v.readyState >= 1) {
      v.currentTime = Math.min(t, (v.duration || t) - 0.001);
    } else if (!v.dataset.wired) {
      v.dataset.wired = '1';
      v.addEventListener('loadedmetadata', () => {
        const w = parseFloat(v.dataset.want || '0');
        if (w > 0) v.currentTime = Math.min(w, (v.duration || w) - 0.001);
      });
    }
  }
  $('#cmpT').textContent = t.toFixed(2);
  const d = Math.max(cmpV('a').duration || 0, cmpV('b').duration || 0);
  if (d) $('#cmpSeek').value = Math.round(t / d * 1000);
}

function cmpPlay() {
  const a = cmpV('a'), b = cmpV('b');
  if (a.paused) {
    a.play(); b.play();
    $('#cmpPlay').textContent = '⏸ وقف';
    clearInterval(CMPtimer);
    CMPtimer = setInterval(() => {
      // الاتنين بيتفرّقوا مع الوقت — فوق نص فريم رجّعهم
      if (Math.abs(b.currentTime - a.currentTime) > 0.02) b.currentTime = a.currentTime;
      $('#cmpT').textContent = a.currentTime.toFixed(2);
      const d = Math.max(a.duration || 0, b.duration || 0);
      if (d) $('#cmpSeek').value = Math.round(a.currentTime / d * 1000);
      if (a.paused) { clearInterval(CMPtimer); $('#cmpPlay').textContent = '▶ تشغيل'; }
    }, 100);
  } else {
    a.pause(); b.pause();
    clearInterval(CMPtimer);
    $('#cmpPlay').textContent = '▶ تشغيل';
  }
}

function cmpBarWire() {
  const bar = $('#cmpBar'), box = $('#cmpWipe'), clip = $('#cmpWclip');
  if (!bar) return;
  let on = false;
  const move = e => {
    if (!on) return;
    const r = box.getBoundingClientRect();
    // RTL: «بعد» بتتكشف من اليمين
    let f = (r.right - e.clientX) / r.width;
    f = Math.max(0.02, Math.min(0.98, f));
    clip.style.width = (f * 100) + '%';
    bar.style.right = (f * 100) + '%';
  };
  bar.addEventListener('pointerdown', e => {
    on = true;
    try { bar.setPointerCapture(e.pointerId); } catch (_) {}  // بيرمي في السحب المصطنع
  });
  addEventListener('pointermove', move);
  addEventListener('pointerup', () => { on = false; });
}


/* ==================================================================
   تقسيم المساحة بين المعاينة والتايم لاين

   `timeline.js` كله IIFE من سطر ١٠، فاللي بيتكتب بعد قفلته
   مابيشوفش `fitStage` ولا `draw`. الجسر الموجود أصلا هو
   `window.vwFit` — لو مش موجود بنعتمد على حدث `resize` اللي
   `initTimeline` رابطه على `fitStage`.
   ================================================================== */
(function () {
  const GRIP = document.getElementById('tlGrip');
  if (!GRIP) return;
  const KEY = 'vw.tlh';
  const MIN = 120;

  function cap() {
    // المعاينة مالهاش تنزل تحت ٢٦٠px، فالتايم لاين سقفه الباقي
    const ed = document.getElementById('v-edit');
    const mid = document.querySelector('.ed-mid');
    if (!ed || !mid) return 420;
    return Math.max(MIN, mid.getBoundingClientRect().height +
      parse() - 260);
  }
  function parse() {
    const v = parseInt(getComputedStyle(document.documentElement)
      .getPropertyValue('--tlh'), 10);
    return isNaN(v) ? 260 : v;
  }
  function put(px, remember = true) {
    px = Math.max(MIN, Math.min(px, cap()));
    document.documentElement.style.setProperty('--tlh', px + 'px');
    if (remember) try { localStorage.setItem(KEY, px); } catch (e) {}
    // المعاينة بتتقاس من ارتفاع المنطقة، فلازم تتحسب تاني
    dispatchEvent(new Event('resize'));
    return px;
  }

  /* الافتراضي بيتحسب من النافذة مش رقم ثابت: على ٨٠٠px ارتفاع،
     تايم لاين ٢٦٠ بيسيب للمعاينة ٢٩٧ يعني صورة عرضها ١٦٧px —
     ٩:١٦ أطول من عرضه ١.٧٨ مرة، فالارتفاع هو اللي بيحكم دايما.
     المقبض موجود، بس الافتتاحية المفروض تبقى معقولة من غيره. */
  function fit() {
    const h = innerHeight;
    const most = Math.max(170, Math.min(280, h * 0.29));
    /* مشروع بتلات تراكات مش محتاج ٢٨٠: على ١٩٢٠×١٠٨٠ كان فيه
       ١٠٠px فاضيين تحت آخر تراك والمعاينة أولى بيهم. */
    const inner = document.getElementById('tlInner');
    const need = inner ? inner.offsetHeight : 0;
    return Math.round(need > 60 ? Math.max(120, Math.min(most, need + 20)) : most);
  }
  // بتتنادى لما مشروع يتفتح أو تراك يتضاف — ومقاس المستخدم بيغلب
  window.vwFitTl = () => {
    if (!(parseInt(localStorage.getItem(KEY) || '', 10) > 0)) put(fit(), false);
  };
  const saved = parseInt(localStorage.getItem(KEY) || '', 10);
  if (saved > 0) put(saved, false);
  else put(fit(), false);

  let drag = null;
  GRIP.addEventListener('pointerdown', e => {
    drag = {y: e.clientY, h: parse()};
    GRIP.classList.add('on');
    document.body.classList.add('tl-drag');
    try { GRIP.setPointerCapture(e.pointerId); } catch (x) {}
    e.preventDefault();
  });
  addEventListener('pointermove', e => {
    if (!drag) return;
    // المقبض فوق التايم لاين: السحب لفوق بيكبّره
    put(drag.h + (drag.y - e.clientY));
  });
  addEventListener('pointerup', () => {
    if (!drag) return;
    drag = null;
    GRIP.classList.remove('on');
    document.body.classList.remove('tl-drag');
  });
  GRIP.addEventListener('dblclick', () => {
    put(fit());
    toast('رجع للتقسيم الافتراضي');
  });
  GRIP.addEventListener('keydown', e => {
    const step = e.shiftKey ? 48 : 12;
    if (e.key === 'ArrowUp')   { put(parse() + step); e.preventDefault(); }
    if (e.key === 'ArrowDown') { put(parse() - step); e.preventDefault(); }
    if (e.key === 'Home')      { put(300); e.preventDefault(); }
  });
})();


/* ==================================================================
   الريل الرأسي — أسماء الأدوات والتوسيع

   الاسم بيتحطّ على `data-tool-name` عشان الـCSS يرسمه في بالون
   جنب الأيقونة: `title` بتاعة النظام بتتأخّر ثانية وبتطلع تحت
   المؤشر، والريل ضيّق فالأيقونة لوحدها مش كفاية للتعرّف.
   ================================================================== */
(function () {
  const rail = document.getElementById('tools');
  if (!rail) return;
  $$('.tab[data-tool]', rail).forEach(t => {
    const sp = t.querySelector('span');
    t.dataset.toolName = sp ? sp.textContent.trim() : (t.title || '');
    t.setAttribute('aria-pressed', 'false');
  });

  const tog = document.getElementById('railWide');
  const KEY = 'vw.rail';
  const put = on => {
    rail.classList.toggle('wide', on);
    tog.title = on ? 'ضيق الريل' : 'وسع الريل عشان تشوف أسماء الأدوات';
    tog.setAttribute('aria-label', tog.title);
    tog.setAttribute('aria-expanded', on ? 'true' : 'false');
    const sp = tog.querySelector('span');
    if (sp) sp.textContent = on ? 'ضيق' : 'وسع';
    try { localStorage.setItem(KEY, on ? '1' : '0'); } catch (e) {}
  };
  put(localStorage.getItem(KEY) === '1');
  if (tog) tog.onclick = () => put(!rail.classList.contains('wide'));
})();
