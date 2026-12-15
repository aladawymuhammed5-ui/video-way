const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

let CFG = null;
let SEL = -1;
let SAVE_T = null;

// ----------------------------------------------------------------- أدوات
async function api(path, opts) {
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({}));
  if (j && j.error) { toast(j.error); throw new Error(j.error); }
  return j;
}

function toast(msg, ms = 2600) {
  const t = $('#toast');
  t.textContent = msg;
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

  const hs = $('#hooks'); hs.innerHTML = '';
  (r.hooks || []).forEach((h, i) => hs.appendChild(lineRow('hook', h, i)));

  const bs = $('#beats'); bs.innerHTML = '';
  (r.beats || []).forEach((b, i) => bs.appendChild(lineRow('beat', b, i)));
}

// ----------------------------------------------------------------- الناتج
async function drawOutputs() {
  const g = $('#grid');
  g.innerHTML = '<div class="empty">بيحمّل…</div>';
  const list = await api('/api/outputs');
  if (!list.length) {
    g.innerHTML = '<div class="empty">لسه مفيش ملفات. اعمل رندر الأول.</div>';
    return;
  }
  g.innerHTML = '';
  list.forEach(o => {
    const c = document.createElement('div');
    c.className = 'card';
    c.innerHTML =
      (o.thumb ? `<img src="${o.thumb}" alt="">` : '<img alt="">') +
      `<div class="meta"><div class="nm">${o.name}</div>
       <div class="sub">${o.mb} ميجا · ${o.when}</div></div>`;
    g.appendChild(c);
  });
}

// ----------------------------------------------------------------- الرندر
const TITLES = { reels: 'بيرندر', polish: 'بيجهّز الفيديو',
                 matte: 'بيعزل الشخص', edit: 'بيرندر المونتاج' };

/* التايم لاين بيبعت رقم الشغل هنا عشان نفس نافذة السجل تشتغل */
window.watchJob = function (id) {
  $('#overlay').hidden = false;
  $('#jobLog').textContent = '';
  $('#jobClose').disabled = true;
  $('#jobTitle').textContent = 'بيرندر المونتاج…';
  RENDER_KIND = 'edit';
  poll(id);
};

async function render(target, kind = 'reels') {
  $('#overlay').hidden = false;
  $('#jobLog').textContent = '';
  $('#jobClose').disabled = true;
  $('#jobTitle').textContent =
    kind === 'reels' ? (target ? `بيرندر ${target}…` : 'بيرندر الكل…')
                     : TITLES[kind] + '…';

  RENDER_KIND = kind;
  const { id } = await api('/api/render', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ kind, target: target || null }),
  });

  poll(id);
}

/* بيتابع شغل شغّال ويملا نافذة السجل. بيستخدمه الرندر والتايم لاين. */
function poll(id) {
  const tick = setInterval(async () => {
    const j = await api('/api/jobs?id=' + id);
    const log = $('#jobLog');
    log.textContent = j.lines.join('\n');
    log.scrollTop = log.scrollHeight;
    if (j.done) {
      clearInterval(tick);
      $('#jobClose').disabled = false;
      $('#jobTitle').textContent = j.ok ? 'خلص ✓' : 'فشل — شوف السبب تحت';
      if (j.ok) { drawOutputs(); if (RENDER_KIND === 'matte') drawCut(); }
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
    const { path } = await api('/api/pick?kind=' + (which === 'out' ? 'save' : 'video'));
    if (path) { $('#rawForm').elements[which].value = path; readRaw(); }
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

// ----------------------------------------------------------------- البداية
async function init() {
  CFG = await api('/api/config');
  if (!CFG.reels) CFG.reels = [];

  const sel = $('#form').template;
  (await api('/api/presets')).forEach(p => {
    const o = document.createElement('option');
    o.value = p.id; o.textContent = p.name;
    sel.appendChild(o);
  });

  ['id', 'cta'].forEach(k => {
    $('#form')[k].oninput = e => { reel()[k] = e.target.value; queueSave(); drawList(); };
  });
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

  $('#renderOne').onclick = () => reel() && render(reel().id);
  $('#renderAll').onclick = () => render(null);
  $('#jobClose').onclick = () => { $('#overlay').hidden = true; };
  // الزرار ده كان ساكت تمامًا: لا بيقول نجح ولا بيقول فشل.
  $('#folder').onclick = async () => {
    try {
      const r = await api('/api/reveal', {method: 'POST'});
      toast('فتحت ' + (r.path || 'الفولدر'));
    } catch (e) { /* api() بيقول السبب بنفسه */ }
  };

  // اللي داخل من الشبكة: نوافذ ويندوز بتفتح على جهاز السيرفر مش عنده
  fetch('/api/env').then(r => r.json()).then(env => {
    if (env.local) return;
    const b = $('#folder');
    b.disabled = true;
    b.title = 'الفولدر بيتفتح على جهاز السيرفر — افتح تبويب «الناتج»';
    b.style.opacity = .45;
  }).catch(() => {});

  $$('.tab').forEach(t => t.onclick = () => {
    $$('.tab').forEach(x => x.classList.toggle('on', x === t));
    ['reels', 'raw', 'cut', 'edit', 'out'].forEach(v => {
      $('#v-' + v).hidden = t.dataset.view !== v;
    });
    if (t.dataset.view === 'out') drawOutputs();
    if (t.dataset.view === 'edit' && window.initTimeline) window.initTimeline();
  });

  await initRaw();

  if (CFG.reels.length) SEL = 0;
  drawList(); drawForm();
}

init().catch(e => toast('مشكلة في التشغيل: ' + e.message, 6000));
