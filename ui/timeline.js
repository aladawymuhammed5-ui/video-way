/* ------------------------------------------------------------------
   شاشة المونتاج — التايم لاين.

   المستند (edits/*.json) هو مصدر الحقيقة الوحيد.
   انت بتعدّله من هنا، والوكيل بيعدّله بالكود، والرندر بيقرا نفس الملف.

   البريفيو = نفس محرّك الرندر (ui/engine.html) في iframe.
   يعني اللي بتشوفه وانت بتسحب المؤشر هو اللي هيطلع في الـMP4.
------------------------------------------------------------------ */
(() => {
"use strict";

let DOC = null;        // المستند الحالي
let SELC = null;       // الكليب المختار
let T = 0;             // مكان المؤشر بالثواني
let PPS = 42;          // بكسل لكل ثانية (الزووم)
let SAVE_T = null;
let FRAME = null;      // الـiframe بتاع المحرّك
let READY = false;

const $  = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const snap = v => Math.round(v * 100) / 100;

function tc(t) {
  const m = Math.floor(t / 60), s = Math.floor(t % 60),
        f = Math.round((t % 1) * (DOC ? DOC.fps : 30));
  return `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}.${String(f).padStart(2,'0')}`;
}

async function api(path, opts) {
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}

function clipsAll() {
  if (!DOC) return [];
  return DOC.tracks.flatMap(tr => tr.clips.map(c => ({tr, c})));
}
function findClip(id) { return clipsAll().find(x => x.c.id === id); }

// ------------------------------------------------------- البريفيو
function fitStage() {
  const wrap = $('#stageWrap');
  if (!DOC || !FRAME) return;
  const avail = Math.max(240, wrap.parentElement.clientHeight - 28);
  const k = avail / DOC.h;
  wrap.style.width  = Math.round(DOC.w * k) + 'px';
  wrap.style.height = Math.round(DOC.h * k) + 'px';
  FRAME.style.width = DOC.w + 'px';
  FRAME.style.height = DOC.h + 'px';
  FRAME.style.transform = `scale(${k})`;
}

function seek(t) {
  T = Math.max(0, Math.min(DOC ? DOC.duration : 0, t));
  $('#tc').textContent = tc(T);
  $('#head').style.transform = `translateX(${-T * PPS}px)`;
  if (READY && FRAME) FRAME.contentWindow.postMessage({vw: 'seek', t: T}, '*');
}

// ------------------------------------------------------- رسم التايم لاين
function draw() {
  const inner = $('#tlInner');
  if (!DOC) { inner.innerHTML = '<div class="tl-empty">اختار مستند مونتاج من فوق.</div>'; return; }

  const W = Math.max(600, DOC.duration * PPS + 160);
  let h = `<div class="tl-ruler" style="width:${W}px">`;
  const step = PPS > 70 ? 1 : PPS > 30 ? 2 : 5;
  for (let s = 0; s <= DOC.duration + step; s += step)
    h += `<div class="tick" style="right:${s*PPS}px">${s}ث</div>`;
  h += `</div>`;

  for (const tr of DOC.tracks) {
    const isA = tr.kind === 'audio';
    h += `<div class="tl-track${isA ? ' audio' : ''}">
      <div class="tl-name"><b>${tr.id}</b>${tr.name || ''}</div>
      <div class="tl-lane" data-track="${tr.id}" style="width:${W}px">`;
    for (const c of tr.clips) {
      const lab = tr.kind === 'text' ? (c.text || '').split('\n')[0]
                                     : (c.src || c.id).split(/[\\/]/).pop();
      h += `<div class="clip ${tr.kind}${SELC === c.id ? ' sel' : ''}"
             data-clip="${c.id}"
             style="right:${c.t*PPS}px;width:${Math.max(14, c.dur*PPS)}px">
             <div class="strip" data-src="${c.src ? encodeURIComponent(c.src) : ''}"></div>
             <div class="lab">${lab.replace(/[<>&]/g, '')}</div>
             <div class="h l"></div><div class="h r"></div></div>`;
    }
    h += `</div></div>`;
  }
  h += `<div id="head" style="transform:translateX(${-T*PPS}px);right:0"></div>`;
  inner.innerHTML = h;
  inner.style.width = (W + 104) + 'px';
  loadStrips();
}

/* الصور المصغّرة بتتحمّل بعد الرسم عشان ما تأخّرش الواجهة */
async function loadStrips() {
  for (const el of $$('.clip .strip')) {
    const src = el.dataset.src;
    if (!src || el.dataset.done) continue;
    el.dataset.done = '1';
    const px = el.parentElement.offsetWidth;
    const n = Math.max(1, Math.min(14, Math.round(px / 70)));
    try {
      const j = await api(`/api/strip?n=${n}&src=${src}`);
      el.innerHTML = j.frames.map(f => `<img src="${f}">`).join('');
    } catch (e) { /* مفيش صورة — الكليب بيفضل بلونه */ }
  }
}

// ------------------------------------------------------- لوحة الخصائص
function inspect() {
  const box = $('#insp');
  const hit = SELC && findClip(SELC);
  if (!hit) {
    box.innerHTML = '<div class="empty">اضغط على كليب في التايم لاين عشان تعدّله.</div>';
    return;
  }
  const {tr, c} = hit;
  const row = (lab, html) => `<div class="row"><label>${lab}</label>${html}</div>`;
  const num = (k, v, st = '0.01') =>
    `<input type="number" step="${st}" data-k="${k}" value="${v ?? ''}">`;

  let h = `<h4>${tr.name || tr.id} · ${c.id}</h4>`;
  h += row('البداية', num('t', c.t));
  h += row('الطول',   num('dur', c.dur));

  if (tr.kind === 'text') {
    h += row('النص', `<textarea data-k="text" rows="3">${
      (c.text || '').replace(/[<>&]/g, m => ({'<':'&lt;','>':'&gt;','&':'&amp;'}[m]))}</textarea>`);
    h += row('الموضع', `<select data-k="place">${
      [['top','فوق'],['mid','وسط'],['bottom','تحت']].map(([v,n]) =>
        `<option value="${v}"${(c.place||'bottom')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    h += row('المقاس', num('size', c.size || 76, '1'));
    h += row('المسافة', num('y', c.y ?? 600, '1'));
    h += `<div class="hint">*كلمة* بين نجمتين بتطلع بلون البراند.</div>`;
  } else if (tr.kind === 'video') {
    h += row('الملف', `<input data-k="src" value="${(c.src||'').replace(/"/g,'&quot;')}">`);
    h += row('الإطار', `<select data-k="fit">${
      [['device','جهاز'],['cover','ملى الكادر'],['contain','كامل']].map(([v,n]) =>
        `<option value="${v}"${(c.fit||'cover')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    h += row('الانتقال', `<select data-k="trans">${
      [['whip','سحب'],['fade','تلاشي'],['pop','نطّة']].map(([v,n]) =>
        `<option value="${v}"${(c.trans||'fade')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    h += `<div class="hint">الكاميرا (cam) بتتظبط بالكود — ${
      (c.cam || []).length} نقطة.</div>`;
  } else {
    h += row('الملف', `<input data-k="src" value="${(c.src||'').replace(/"/g,'&quot;')}">`);
    h += row('الصوت', num('gain', c.gain ?? 1, '0.05'));
    h += row('من', num('in', c.in ?? 0));
  }
  h += `<div class="row" style="margin-top:14px">
    <button type="button" class="mini" id="splitC">قُص عند المؤشر</button>
    <button type="button" class="danger" id="delC">احذف</button></div>`;
  box.innerHTML = h;

  $$('#insp [data-k]').forEach(el => el.addEventListener('input', () => {
    const k = el.dataset.k;
    c[k] = el.type === 'number' ? parseFloat(el.value) || 0 : el.value;
    if (k === 't' || k === 'dur') draw();
    queueSave();
  }));
  $('#splitC').onclick = () => splitAt(c, tr);
  $('#delC').onclick = () => {
    tr.clips = tr.clips.filter(x => x.id !== c.id);
    SELC = null; draw(); inspect(); queueSave();
  };
}

function splitAt(c, tr) {
  if (T <= c.t + 0.05 || T >= c.t + c.dur - 0.05) {
    toast('حط المؤشر جوه الكليب الأول.'); return;
  }
  const right = JSON.parse(JSON.stringify(c));
  right.id = c.id + '_b' + Math.random().toString(36).slice(2, 5);
  right.dur = snap(c.t + c.dur - T);
  right.t = snap(T);
  if (tr.kind !== 'text') right.in = snap((c.in || 0) + (T - c.t));
  c.dur = snap(T - c.t);
  tr.clips.push(right);
  tr.clips.sort((a, b) => a.t - b.t);
  SELC = right.id; draw(); inspect(); queueSave();
}

// ------------------------------------------------------- الحفظ
function queueSave() {
  clearTimeout(SAVE_T);
  $('#edState').textContent = 'بيحفظ…';
  SAVE_T = setTimeout(async () => {
    try {
      const clean = JSON.parse(JSON.stringify(DOC));
      clean.tracks.forEach(t => t.clips.forEach(c => delete c._url));
      const r = await api('/api/edit', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({doc: clean})});
      DOC.duration = r.duration;
      $('#edState').textContent = 'اتحفظ ✓';
      reloadEngine();
    } catch (e) {
      $('#edState').textContent = 'مااتحفظش: ' + e.message;
    }
  }, 420);
}

function reloadEngine() {
  if (!FRAME || !DOC) return;
  READY = false;
  FRAME.contentWindow.postMessage({vw: 'load', doc: DOC}, '*');
}

// ------------------------------------------------------- السحب والقص
function bindLane() {
  const tl = $('#tl');
  let drag = null;

  tl.addEventListener('pointerdown', e => {
    const clipEl = e.target.closest('.clip');
    if (!clipEl) {                                  // سحب المؤشر
      const lane = e.target.closest('.tl-lane, .tl-ruler');
      if (!lane) return;
      drag = {mode: 'head'};
      moveHead(e);
      tl.setPointerCapture(e.pointerId);
      return;
    }
    const hit = findClip(clipEl.dataset.clip);
    if (!hit) return;
    SELC = hit.c.id; draw(); inspect();
    const mode = e.target.classList.contains('h')
      ? (e.target.classList.contains('l') ? 'trimL' : 'trimR') : 'move';
    drag = {mode, hit, x0: e.clientX, t0: hit.c.t, d0: hit.c.dur,
            in0: hit.c.in || 0};
    tl.setPointerCapture(e.pointerId);
    e.preventDefault();
  });

  tl.addEventListener('pointermove', e => {
    if (!drag) return;
    if (drag.mode === 'head') return moveHead(e);
    const dt = -(e.clientX - drag.x0) / PPS;        // اتجاه عكسي — الواجهة RTL
    const c = drag.hit.c;
    if (drag.mode === 'move') {
      c.t = snap(Math.max(0, drag.t0 + dt));
    } else if (drag.mode === 'trimR') {
      c.dur = snap(Math.max(0.1, drag.d0 + dt));
    } else {
      const shift = Math.min(dt, drag.d0 - 0.1);
      c.t = snap(Math.max(0, drag.t0 + shift));
      c.dur = snap(drag.d0 - (c.t - drag.t0));
      if (drag.hit.tr.kind !== 'text') c.in = snap(Math.max(0, drag.in0 + (c.t - drag.t0)));
    }
    draw();
  });

  const end = () => { if (drag && drag.mode !== 'head') { inspect(); queueSave(); } drag = null; };
  tl.addEventListener('pointerup', end);
  tl.addEventListener('pointercancel', end);

  function moveHead(e) {
    const lane = $('.tl-lane') || $('.tl-ruler');
    const r = lane.getBoundingClientRect();
    seek((r.right - e.clientX) / PPS);
  }
}

// ------------------------------------------------------- التحميل
async function openDoc(name) {
  if (!name) { DOC = null; draw(); return; }
  DOC = await api('/api/edit?name=' + encodeURIComponent(name));
  SELC = null; T = 0;
  localStorage.setItem('vw.edit', name);
  draw(); inspect(); fitStage(); reloadEngine();
  $('#edState').textContent = `${DOC.duration.toFixed(1)}ث`;
}

async function refreshList() {
  const list = await api('/api/edits');
  const sel = $('#edPick');
  sel.innerHTML = '<option value="">— اختار مستند —</option>' +
    list.map(d => `<option value="${d.name}">${d.name} · ${
      d.duration.toFixed(1)}ث · ${d.clips} كليب</option>`).join('');
  const want = localStorage.getItem('vw.edit');
  if (want && list.some(d => d.name === want)) { sel.value = want; await openDoc(want); }
}

function toast(m) {
  const t = document.getElementById('toast');
  if (t) { t.textContent = m; t.hidden = false; setTimeout(() => t.hidden = true, 2400); }
}

// ------------------------------------------------------- البداية
window.addEventListener('message', e => {
  if (e.data && e.data.vw === 'loaded') { READY = true; seek(T); }
});

window.initTimeline = function () {
  if (window._tlDone) { refreshList(); return; }
  window._tlDone = true;
  FRAME = $('#stageFrame');
  bindLane();
  $('#edPick').addEventListener('change', e => openDoc(e.target.value));
  $('#zoomIn').onclick  = () => { PPS = Math.min(260, PPS * 1.5); draw(); seek(T); };
  $('#zoomOut').onclick = () => { PPS = Math.max(8, PPS / 1.5); draw(); seek(T); };
  $('#safeT').onchange  = e =>
    FRAME.contentWindow.postMessage({vw: 'safe', on: e.target.checked}, '*');
  $('#renderEdit').onclick = async () => {
    if (!DOC) return toast('اختار مستند الأول.');
    try {
      const j = await api('/api/render-edit', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: DOC.name})});
      if (window.watchJob) window.watchJob(j.id);
      else toast('الرندر بدأ.');
    } catch (e) { toast(e.message); }
  };
  document.addEventListener('keydown', e => {
    if ($('#v-edit').hidden) return;
    const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
    if (typing) return;
    const f = 1 / (DOC ? DOC.fps : 30);
    if (e.key === 'ArrowLeft')  { seek(T + (e.shiftKey ? 1 : f)); e.preventDefault(); }
    if (e.key === 'ArrowRight') { seek(T - (e.shiftKey ? 1 : f)); e.preventDefault(); }
    if (e.key === 'Home') seek(0);
  });
  window.addEventListener('resize', fitStage);
  draw();
  refreshList();
};
})();
