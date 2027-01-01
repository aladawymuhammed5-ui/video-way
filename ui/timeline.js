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
let MARKS = [];        // ملاحظات المراجعة — بتترسم على المسطرة
let SELC = null;       // الكليب المختار
let T = 0;             // مكان المؤشر بالثواني
let PPS = 42;          // بكسل لكل ثانية (الزووم)
let SAVE_T = null;
let FRAME = null;      // الـiframe بتاع المحرّك
let READY = false;
let PLAYING = false;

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
  if (!r.ok) {
    const why = j.problems ? j.problems.slice(0, 2).join(' · ') : '';
    const err = new Error((j.error || r.statusText) + (why ? ' — ' + why : ''));
    err.code = r.status;
    if (j.rev !== undefined) err.rev = j.rev;   // تعارض النسخة محتاجه
    throw err;
  }
  return j;
}

/* المحرّك بيقرا الميديا عن طريق السيرفر، مش من مسار ويندوز.
   من غير ده أي ملف بتضيفه دلوقتي يفضل أسود لحد ما تعيد فتح المستند. */
function fileUrl(src) {
  return '/file?p=' + encodeURIComponent(src);
}

function clipsAll() {
  if (!DOC) return [];
  return DOC.tracks.flatMap(tr => tr.clips.map(c => ({tr, c})));
}
function findClip(id) { return clipsAll().find(x => x.c.id === id); }

/* نقط الالتصاق: حواف كل الكليبات التانية + المؤشر + الصفر */
function snapPoints(exceptId) {
  const pts = [0, T];
  for (const {c} of clipsAll()) {
    if (c.id === exceptId) continue;
    pts.push(c.t, snap(c.t + c.dur));
  }
  return pts;
}

/* الجيران على نفس التراك: أقرب حافة قبل الكليب وأقرب حافة بعده.
   الكليب عمره ما يركب على جاره — بنوقّفه عند الحد وهو بيتسحب. */
/* تختار لقطة والمؤشر برّاها = بتدرّج حاجة مش شايفها.

   ده كان بيقرا «الألوان مبتتغيرش»: المؤشر على الصفر، واللقطة
   المختارة من ٣.٣ لـ٤.٦، فالتدريج بيتحفظ صح والشاشة بتعرض لقطة
   تانية. دافنشي بيعمل نفس الحاجة — تدوس على نود فالفيور بينط
   عليها.

   المؤشر بيروح **نص** اللقطة مش بدايتها: البداية غالبا جوه
   الانتقال، فاللي بتشوفه مخلوط باللقطة اللي قبلها. */
function seekInto(c) {
  const a = +c.t, b = a + (+c.dur || 0);
  if (T >= a && T < b) return;            // جوّاها خلاص
  seek(a + (b - a) / 2);
}

function limits(tr, c) {
  let lo = 0, hi = Infinity;
  for (const x of tr.clips) {
    if (x.id === c.id) continue;
    const xe = x.t + x.dur;
    if (xe <= c.t + 1e-6) lo = Math.max(lo, xe);
    else if (x.t >= c.t + c.dur - 1e-6) hi = Math.min(hi, x.t);
  }
  return [lo, hi];
}

/* بيلزق لو قرّب أقل من ٨ بكسل */
function magnet(v, pts) {
  let best = v, d = 8 / PPS;
  for (const p of pts) {
    if (Math.abs(p - v) < d) { d = Math.abs(p - v); best = p; }
  }
  return snap(best);
}

// ------------------------------------------------------- البريفيو
function fitStage() {
  const wrap = $('#stageWrap');
  if (!DOC || !FRAME) return;
  setTimeout(() => { if (typeof drawGrab === 'function') drawGrab(); }, 30);
  const mid = wrap.parentElement;
  /* الأرضية كانت ٢٤٠: في نافذة ٨٨٦×٦٩٤ منطقة الوسط بتبقى
     ٢٢٢، فالمعاينة بتطلع ٢٤٠ وتخرج من الكادر وتزقّ لوحة
     الخصائص تحت الحافة. الأرضية الحقيقية هي اللي فاضل. */
  const availH = Math.max(140, mid.clientHeight - 28);
  /* سقف من العرض كمان: لوحة الخصائص ولوحة المواد محتاجين
     مساحتهم، فالمعاينة بتاخد لحد ٣٤٪ من العرض — وفي النافذة
     الواطية ده مابيأثّرش لأن الارتفاع بيبقى هو الأقل. */
  const availW = Math.max(150, (mid.clientWidth || 900) * 0.34);
  const k = Math.min(availH / DOC.h, availW / DOC.w);
  wrap.style.width  = Math.round(DOC.w * k) + 'px';
  wrap.style.height = Math.round(DOC.h * k) + 'px';
  FRAME.style.width = DOC.w + 'px';
  FRAME.style.height = DOC.h + 'px';
  FRAME.style.transform = `scale(${k})`;
}

function seek(t) {
  PLAYING = false;
  // العناصر بتظهر وتختفي مع الوقت، فالبوكس لازم يلحق
  setTimeout(() => { if (typeof drawGrab === 'function') drawGrab(); }, 60);
  playIcon(false);
  T = Math.max(0, Math.min(DOC ? DOC.duration : 0, t));
  $('#tc').textContent = tc(T);
  $('#head').style.transform = `translateX(${-T * PPS}px)`;
  if (READY && FRAME) FRAME.contentWindow.postMessage({vw: 'seek', t: T}, '*');
}

function playPause() {
  if (!DOC || !READY) return;
  PLAYING = !PLAYING;
  FRAME.contentWindow.postMessage(
    {vw: PLAYING ? 'play' : 'pause', t: T}, '*');
  playIcon(PLAYING);
}

/* الزرار بقى فيه <svg> مش حرف، فـ`textContent` كانت هتمسحه.
   بتبدّل الرمز المستعمل بس. */
function playIcon(on) {
  const b = $('#playBtn');
  if (!b) return;
  const u = b.querySelector('use');
  if (u) u.setAttribute('href', on ? '#i-pause' : '#i-play');
  b.setAttribute('aria-label', on ? 'وقف' : 'شغل');
  b.title = on ? 'وقف' : 'شغل — أو مسطرة';
  b.classList.toggle('on', !!on);
}

/* المحرّك بيقول المؤشر فين وهو شغّال */
function headAt(t, playing) {
  T = t;
  PLAYING = playing;
  playIcon(playing);
  $('#tc').textContent = tc(T);
  const h = $('#head');
  if (h) h.style.transform = `translateX(${-T * PPS}px)`;
}

// ------------------------------------------------------- إضافة كليبات
async function addClip(trackId) {
  const tr = DOC.tracks.find(t => t.id === trackId);
  if (!tr) return;
  const kind = tr.kind === 'audio' ? 'audio' : 'media';
  let path;
  try {
    path = (await api('/api/pick?kind=' + kind)).path;
  } catch (e) {
    if (e.code !== 403) throw e;              // داخل من الشبكة
    path = prompt('مسار الملف على جهاز السيرفر:', '');
  }
  if (!path) return;
  const info = await api('/api/probe?src=' + encodeURIComponent(path));
  if (info.error) return toast(info.error);

  const id = tr.id.toLowerCase() + '_' + Math.random().toString(36).slice(2, 6);
  const c = {id, src: info.src, _url: fileUrl(info.src),
             t: snap(T), dur: snap(info.dur || 4), in: 0};
  if (tr.kind === 'video') {
    c.srcW = info.srcW || DOC.w; c.srcH = info.srcH || DOC.h;
    c.fit = 'cover'; c.trans = 'fade'; c.transIn = 0.22;
    delete c.in;
    if (info.kind === 'video') c.in = 0;
  } else {
    c.gain = 1;
  }
  // ما يركبش على كليب تاني — ينزل بعد آخر واحد لو فيه تعارض
  const clash = tr.clips.find(x => c.t < x.t + x.dur && x.t < c.t + c.dur);
  if (clash) c.t = snap(Math.max(...tr.clips.map(x => x.t + x.dur)));
  tr.clips.push(c);
  tr.clips.sort((a, b) => a.t - b.t);
  SELC = id; draw(); inspect(); queueSave();
}

function addTextClip(trackId) {
  const tr = DOC.tracks.find(t => t.id === trackId);
  const id = 'tx_' + Math.random().toString(36).slice(2, 6);
  const c = {id, t: snap(T), dur: 3, text: 'نص جديد',
             place: 'bottom', y: 600, size: 76, trans: 'fade', transIn: 0.22};
  const clash = tr.clips.find(x => c.t < x.t + x.dur && x.t < c.t + c.dur);
  if (clash) c.t = snap(Math.max(...tr.clips.map(x => x.t + x.dur)));
  tr.clips.push(c);
  tr.clips.sort((a, b) => a.t - b.t);
  SELC = id; draw(); inspect(); queueSave();
}

async function addSticker(trackId) {
  const tr = DOC.tracks.find(t => t.id === trackId);
  if (!tr) return;
  const em = prompt('اكتب إيموچي للملصق، أو سيبها فاضية عشان تختار صورة:', '🔥');
  const c = {id: 's_' + Math.random().toString(36).slice(2, 6),
             t: snap(T), dur: 2, x: 0.5, y: 0.5, size: 220, rot: 0};
  if (em && em.trim()) {
    c.emoji = em.trim();
  } else {
    let path;
    try {
      path = (await api('/api/pick?kind=image')).path;
    } catch (e) {
      if (e.code !== 403) throw e;
      path = prompt('مسار الصورة على جهاز السيرفر:', '');
    }
    if (!path) return;
    const info = await api('/api/probe?src=' + encodeURIComponent(path));
    if (info.error) return toast(info.error);
    c.src = info.src;
    c._url = fileUrl(info.src);
    c.size = 320;
  }
  const clash = tr.clips.find(x => c.t < x.t + x.dur && x.t < c.t + c.dur);
  if (clash) c.t = snap(Math.max(...tr.clips.map(x => x.t + x.dur)));
  tr.clips.push(c);
  SELC = c.id; draw(); inspect(); queueSave();
}

function addTrack(kind) {
  const pre = {video: 'V', text: 'T', audio: 'A', sticker: 'S'}[kind];
  const n = DOC.tracks.filter(t => t.kind === kind).length + 1;
  DOC.tracks.push({id: pre + n, kind,
    name: {video: 'لقطات', text: 'كابشنز', audio: 'صوت',
           sticker: 'ملصقات'}[kind] + ' ' + n,
    clips: []});
  draw(); queueSave();
}

// ------------------------------------------------------- رسم التايم لاين
function draw() {
  const inner = $('#tlInner');
  if (!DOC) {
    inner.innerHTML = '<div class="tl-empty">اختار مستند مونتاج من فوق،' +
      ' وبعدين اضغط <b>＋ ضيف ملف</b> أو اسحب ملفاتك ورميها هنا.</div>';
    return;
  }

  const W = Math.max(600, DOC.duration * PPS + 160);
  let h = `<div class="tl-ruler" style="width:${W}px">`;
  const step = PPS > 70 ? 1 : PPS > 30 ? 2 : 5;
  for (let s = 0; s <= DOC.duration + step; s += step)
    h += `<div class="tick" style="right:${s*PPS}px">${s}ث</div>`;
    for (const m of MARKS) {
    const ttl = (m.text || 'ملاحظة').replace(/"/g, '');
    h += `<div class="mk" style="right:${m.t*PPS}px" data-t="${m.t}"`
       + ` data-mark="${m.url || ''}" title="${ttl}">◆</div>`;
  }
h += `</div>`;

  for (const tr of DOC.tracks) {
    const isA = tr.kind === 'audio';
    h += `<div class="tl-track${isA ? ' audio' : ''}">
      <div class="tl-name"><b>${tr.id}</b><span class="nm">${tr.name || ''}</span>
        <button type="button" class="addc" data-add="${tr.id}" title="ضيف كليب هنا">+</button></div>
      <div class="tl-lane" data-track="${tr.id}" style="width:${W}px">`;
    for (const c of tr.clips) {
      const lab = tr.kind === 'text' ? (c.text || '').split('\n')[0]
        : c.quran ? 'سورة ' + c.quran.surah
        : tr.kind === 'sticker' ? (c.emoji || (c.src || '').split(/[\\/]/).pop() || c.id)
        : (c.src || c.id).split(/[\\/]/).pop();
      h += `<div class="clip ${tr.kind}${SELC === c.id ? ' sel' : ''}${
             (c.cmt || c.ask) ? ' marked' : ''}"
             data-clip="${c.id}"
             style="right:${c.t*PPS}px;width:${Math.max(14, c.dur*PPS)}px">
             <div class="${tr.kind === 'audio' ? 'wave' : 'strip'}"
                  data-src="${c.src ? encodeURIComponent(c.src) : ''}"></div>
             <div class="lab">${lab.replace(/[<>&]/g, '')}</div>
             <div class="h start"></div><div class="h end"></div></div>`;
    }
    h += `</div></div>`;
  }
  h += `<div id="head" style="transform:translateX(${-T*PPS}px);right:0"></div>`;
  inner.innerHTML = h;
  inner.style.width = (W + 104) + 'px';
  loadStrips();
  loadWaves();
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

/* موجة الصوت: السيرفر بيحسب القمم مرة ويخزّنها، والرسم SVG خفيف */
async function loadWaves() {
  for (const el of $$('.clip .wave')) {
    const src = el.dataset.src;
    if (!src || el.dataset.done) continue;
    el.dataset.done = '1';
    const n = Math.max(30, Math.min(400,
      Math.round(el.parentElement.offsetWidth / 2)));
    try {
      const j = await api(`/api/wave?n=${n}&src=${src}`);
      const pk = j.peaks || [];
      if (!pk.length) continue;
      const w = pk.length, h = 40;
      const up = pk.map((v, i) => `${i},${(1 - v) * h / 2}`).join(' ');
      const dn = pk.map((v, i) => `${i},${(1 + v) * h / 2}`).reverse().join(' ');
      el.innerHTML = `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
        <polygon points="${up} ${dn}"></polygon></svg>`;
    } catch (e) { /* مفيش موجة — الكليب بيفضل بلونه */ }
  }
}

const KEYS = `<div class="keys">
  <b>مسطرة</b> تشغيل ووقف ·
  <b>أسهم</b> فريم فريم · <b>Shift+سهم</b> ثانية ·
  <b>Home</b> الأول<br>
  <b>S</b> قص عند المؤشر · <b>Delete</b> حذف ·
  <b>Alt</b> وانت بتسحب يوقف الالتصاق<br>
  <b>Ctrl+Z</b> تراجع · <b>Ctrl+Y</b> إعادة ·
  <b>Ctrl+C/V</b> نسخ ولصق · <b>Ctrl+D</b> تكرار<br>
  <b>+</b> جنب اسم التراك بيضيف كليب جديد
</div>`;

// ------------------------------------------------------- لوحة الخصائص
/* المؤثرات بتتخزّن في c.fx — صف لكل واحدة عشان ما تلغبطش
   مع الحقول العادية في data-k */
function fxRows(c) {
  const f = c.fx || {};
  const sl = (k, v, lo, hi, st) =>
    `<div class="row"><label>${FX[k]}</label>
     <input type="range" data-fx="${k}" min="${lo}" max="${hi}" step="${st}"
            value="${v}"><span class="fxv">${(+v).toFixed(2)}</span></div>`;
  const looks = LOOKS.map(([name], i) =>
    `<button type="button" class="mini look" data-look="${i}">${name}</button>`
  ).join('');
  return `<div class="fxbox"><b>اللوك</b>
    <div class="looks">${looks}</div>
    <div class="row" style="margin:8px 0 2px">
      <button type="button" class="mini" id="lookAll">على كل اللقطات</button>
    </div>
    </div>
    <div class="fxbox"><b>مؤثرات الصورة</b>
    ${sl('bw',       f.bw       ?? 0, 0, 1, 0.05)}
    ${sl('sepia',    f.sepia    ?? 0, 0, 1, 0.05)}
    ${sl('hue',      f.hue      ?? 0, -60, 60, 2)}
    ${sl('sat',      f.sat      ?? 1, 0, 3, 0.05)}
    ${sl('bright',   f.bright   ?? 1, 0.2, 2, 0.05)}
    ${sl('contrast', f.contrast ?? 1, 0.2, 2, 0.05)}
    ${sl('blur',     f.blur     ?? 0, 0, 24, 0.5)}
    ${sl('vignette', f.vignette ?? 0, 0, 1, 0.05)}
    <button type="button" class="mini" id="fxReset">رجعها زي ما كانت</button>
    </div>`;
}

/* نقط الكاميرا: نفس أرقام الزووم والإزاحة، بس مع الوقت.
   النقطة اللي المؤشر واقف عليها هي اللي السلايدرات بتعدّلها. */
function kfHere(c) {
  if (!c.camk || !c.camk.length) return null;
  const tol = 0.6 / (DOC ? DOC.fps : 30);
  const lt = T - c.t;
  return c.camk.find(p => Math.abs(p.t - lt) <= tol) || null;
}

function camRows(c) {
  if (!c.camk || !c.camk.length) {
    return `<div class="fxbox"><b>حركة الكاميرا</b>
      <div class="hint">زووم أو تمشية مع الوقت — تظبط الكادر وتثبته
        في لحظات، والباقي بيتحسب لوحده.</div>
      <button type="button" class="mini" id="camStart">ابدأ حركة</button>
      ${(c.cam || []).length ? `<button type="button" class="mini"
        id="camConv">حول الحركة القديمة (${c.cam.length} نقطة)</button>` : ''}
      </div>`;
  }
  const here = kfHere(c);
  const pts = [...c.camk].sort((a, b) => a.t - b.t).map(p => {
    const on = here === p;
    return `<div class="row kf${on ? ' on' : ''}">
      <button type="button" class="mini go" data-kf="${p.t}">${
        p.t.toFixed(2)}ث</button>
      <span class="fxv">×${(+p.zoom || 1).toFixed(2)}</span>
      <button type="button" class="mini del" data-kfdel="${p.t}">✖</button>
    </div>`;
  }).join('');
  return `<div class="fxbox"><b>حركة الكاميرا — ${c.camk.length} نقطة</b>
    ${pts}
    <button type="button" class="mini" id="camPin">📌 ثبت الكادر عند المؤشر</button>
    <button type="button" class="mini" id="camClear">امسح الحركة</button>
    <div class="hint">${here
      ? 'المؤشر على نقطة — الزووم والإزاحة فوق بيعدلوها.'
      : '<b>المؤشر مش على نقطة.</b> اظبط الكادر واضغط «ثبت» عشان تعمل واحدة، أو اضغط على وقت نقطة عشان تروح لها.'}</div>
    </div>`;
}

function camBind(c, tr) {
  const re = () => { draw(); inspect(); patchClip(c); queueSave(); };
  const st = $('#camStart');
  if (st) st.onclick = () => {
    c.camk = [{t: 0, zoom: +c.zoom || 1, panX: +c.panX || 0, panY: +c.panY || 0}];
    seek(c.t); re();
    toast('نقطة أولى عند بداية الكليب. روح لمكان تاني، اظبط الزووم، واضغط ثبت.', 6000);
  };
  const cv = $('#camConv');
  if (cv) cv.onclick = () => {
    const k = FRAME.contentWindow.VW.camkFromLegacy(c.id);
    if (!k || !k.length) return toast('مالقيتش حركة أحولها.');
    c.camk = k; delete c.cam;
    re(); toast(`اتحولت ${k.length} نقطة — دلوقتي تقدر تعدلها.`);
  };
  const pin = $('#camPin');
  if (pin) pin.onclick = () => {
    const lt = +(T - c.t).toFixed(3);
    if (lt < -0.001 || lt > c.dur + 0.001)
      return toast('حط المؤشر جوه الكليب الأول.');
    const tol = 0.6 / DOC.fps;
    const old = c.camk.find(p => Math.abs(p.t - lt) <= tol);
    const val = {t: Math.max(0, lt), zoom: +c.zoom || 1,
                 panX: +c.panX || 0, panY: +c.panY || 0};
    if (old) Object.assign(old, val); else c.camk.push(val);
    c.camk.sort((a, b) => a.t - b.t);
    re(); toast(old ? 'النقطة اتظبطت' : 'نقطة جديدة');
  };
  const cl = $('#camClear');
  if (cl) cl.onclick = () => {
    delete c.camk;
    re(); toast('الحركة اتمسحت — الكادر رجع ثابت.');
  };
  $$('#insp [data-kf]').forEach(b => b.onclick = () => {
    const p = c.camk.find(x => x.t === +b.dataset.kf);
    if (!p) return;
    c.zoom = p.zoom; c.panX = p.panX; c.panY = p.panY;
    seek(c.t + p.t); inspect();
  });
  $$('#insp [data-a]').forEach(b => b.onclick = () => {
    const a = b.dataset.a;
    pushUndo();
    if (a === 'flipH' || a === 'flipV') {
      if (c[a]) delete c[a]; else c[a] = true;
    } else if (a === 'frameReset') {
      delete c.crop; delete c.rot; delete c.flipH; delete c.flipV;
    } else return;
    patchClip(c); inspect(); queueSave();
  });

  $$('#insp [data-kfdel]').forEach(b => b.onclick = () => {
    c.camk = c.camk.filter(x => x.t !== +b.dataset.kfdel);
    if (!c.camk.length) delete c.camk;
    re();
  });
}

/* أسماء حقول التدريج. المسار `قسم.حقل` زي ما هو في ui/grade.js */
const GR = {
  'basic.temp': 'الحرارة', 'basic.tint': 'الصبغة',
  'basic.exposure': 'التعريض', 'basic.contrast': 'الكونتراست',
  'basic.highlights': 'الهايلايت', 'basic.shadows': 'الظلال',
  'basic.whites': 'الأبيض', 'basic.blacks': 'الأسود',
  'basic.sat': 'التشبع',
  'basic.gamma': 'جاما', 'basic.lift': 'رفع الظلال',
  'basic.blackPoint': 'نقطة السواد', 'basic.whitePoint': 'نقطة البياض',
  'out.black': 'أسود مرفوع', 'out.white': 'أبيض مقفول',
  'detail.vibrance': 'الحيوية', 'detail.sharpen': 'الحدة',
  'detail.skin': 'تنعيم البشرة'
};

/* نطاقات الـHSL. اللون للعين بس — القناع بيتحسب في grade.js
   من فروق القنوات، مش من الكود ده. */
const HSLB = [
  ['red', 'أحمر',   '#D7442F'], ['ylw', 'أصفر',   '#D9A21B'],
  ['grn', 'أخضر',   '#3F9A52'], ['cyn', 'سماوي',  '#2E9BA8'],
  ['blu', 'أزرق',   '#3360B8'], ['mgn', 'بنفسجي', '#8B49A8']
];
let HB = 'red';            // النطاق المفتوح في اللوحة

/* اللوكات بمسارات. اللاحقة `*` بتضرب و`+` بتزحلق — عشان اللوك
   يعدّل على نتيجة التوحيد ما يمسحهاش. */
/* لوك «فيلم»: أسود مرفوع وأبيض مقفول ودفا — مقيس من ريل شغّال */
const FILM = {'out.black': 0.045, 'out.white': 0.855,
              'basic.temp': 0.12, 'basic.tint': 0};
/* داكن سينمائي — مقيس من ريل تيك توك: أسود مقصوص، نص داكن،
   ميل أخضر خفيف، تشبّع واطي */
const NOIR = {'out.black': 0, 'out.white': 0.95, 'basic.sat': 0.72,
              'basic.gamma*': 0.72, 'basic.temp+': -0.20,
              'basic.tint+': 0.07};

/* بيطبّق لوك على نسخة مقروءة من التدريج ويرجّع الشكل المحفوظ */
function mergeLook(grade, look) {
  const gr = VW_GRADE.read(grade);
  for (const [key, v] of Object.entries(look)) {
    const m = /^(\w+)\.(\w+)([*+])?$/.exec(key);
    if (!m) continue;
    const [, sec, k, op] = m;
    if (op === '*') gr[sec][k] = +(gr[sec][k] * v).toFixed(4);
    else if (op === '+') gr[sec][k] = +(gr[sec][k] + v).toFixed(4);
    else gr[sec][k] = v;
  }
  return VW_GRADE.trim(gr);
}

/* التدريج: توازن أبيض وظلال حقيقية — مش فلاتر CSS. المحرّك بيحوّلها
   لـfeColorMatrix فبتشتغل في المعاينة وفي الرندر بنفس الكود. */
/* ---------------------------------------------------- قناع التدريج
   شكل واحد على اللقطة: التدريج بيشتغل جوّاه بس (أو برّه لو مقلوب).
   كل الأرقام نسب من الكادر، فالقناع ما بيتعلّقش بمقاس. */
const MK = {x: 'المكان الأفقي', y: 'المكان الرأسي',
            rx: 'العرض', ry: 'الارتفاع', angle: 'الزاوية',
            round: 'استدارة الأركان', feather: 'النعومة',
            expand: 'كبر/صغر', opacity: 'الشفافية'};

function maskGuide(c) {
  if (!FRAME || !FRAME.contentWindow) return;
  const m = (c ? gRead(c).mask : null) || null;
  FRAME.contentWindow.postMessage({vw: 'maskguide', mask: m}, '*');
}

function maskRows(c) {
  const m = gRead(c).mask;
  if (!m) {
    return `<div class="fxbox"><b>قناع التدريج</b>
      <div class="row"><button type="button" class="go" id="mkAdd">
        ⬭ حط قناع على التدريج</button></div>
      <div class="hint">التدريج هيشتغل جوه الشكل بس — تغمق الخلفية
        من غير ما تغمق الوش، أو تدفي ركن لوحده.</div>
      </div>`;
  }
  const sl = (k, lo, hi, st) =>
    `<div class="row"><label>${MK[k]}</label>
     <input type="range" data-mk="${k}" min="${lo}" max="${hi}" step="${st}"
            value="${m[k]}"><span class="fxv">${(+m[k]).toFixed(2)}</span></div>`;
  return `<div class="fxbox"><b>قناع التدريج</b>
    <div class="row" id="mkKind" style="gap:4px">
      <button type="button" class="mini${m.kind === 'ellipse' ? ' on' : ''}"
              data-mkk="ellipse">⬭ دايرة</button>
      <button type="button" class="mini${m.kind === 'rect' ? ' on' : ''}"
              data-mkk="rect">▭ مستطيل</button>
    </div>
    ${sl('x', 0, 1, 0.005)}
    ${sl('y', 0, 1, 0.005)}
    ${sl('rx', 0.02, 0.9, 0.005)}
    ${sl('ry', 0.02, 0.9, 0.005)}
    ${sl('angle', -90, 90, 1)}
    ${m.kind === 'rect' ? sl('round', 0, 1, 0.02) : ''}
    ${sl('feather', 0, 0.4, 0.005)}
    ${sl('expand', -0.3, 0.3, 0.005)}
    ${sl('opacity', 0, 1, 0.02)}
    <div class="row" style="gap:6px">
      <label style="flex:0 0 auto"><input type="checkbox" id="mkInv"
        ${m.inverted ? 'checked' : ''}> بره بدل جوه</label>
      <button type="button" class="mini" id="mkDel">شيل القناع</button>
    </div>
    <div class="hint">الخط المتقطع في المعاينة هو حدود القناع —
      مش بيظهر في الرندر. «بره بدل جوه» بتقلبه، فتقدر تغمق
      الخلفية وتسيب الوش.</div>
    </div>`;
}

function mkWrite(c, patch) {
  const gr = gRead(c);
  gr.mask = Object.assign({}, VW_GRADE.MASK_DEF, gr.mask || {}, patch);
  gPut(c, gr);
}

function wireMask(c) {
  const add = $('#mkAdd');
  if (add) add.onclick = () => {
    mkWrite(c, {}); inspect(); patchClip(c); maskGuide(c); queueSave();
  };
  const del = $('#mkDel');
  if (del) del.onclick = () => {
    const gr = gRead(c);
    delete gr.mask;
    gPut(c, gr);
    inspect(); patchClip(c); maskGuide(c); queueSave();
  };
  $$('#mkKind button').forEach(b => b.onclick = () => {
    mkWrite(c, {kind: b.dataset.mkk});
    inspect(); patchClip(c); maskGuide(c); queueSave();
  });
  $$('#insp [data-mk]').forEach(el => el.addEventListener('input', () => {
    mkWrite(c, {[el.dataset.mk]: parseFloat(el.value)});
    el.nextElementSibling.textContent = (+el.value).toFixed(2);
    patchClip(c); maskGuide(c); queueSave();
  }));
  const inv = $('#mkInv');
  if (inv) inv.onchange = () => {
    mkWrite(c, {inverted: inv.checked});
    patchClip(c); queueSave();
  };
  maskGuide(c);
}

/* ------------------------------------------------ محرّر المنحنيات
   القناة المفتوحة بتفضل بين إعادات الرسم. الرسمة بتتعمل بنفس
   curveTable بتاعة المحرّك، فاللي بتشوفه هو اللي بيترندر. */
let CV_CH = 'luma';
const CV_NAME = {luma: 'لوما', r: 'أحمر', g: 'أخضر', b: 'أزرق'};
const CV_COLOR = {luma: '#1F1E1D', r: '#E04B3C', g: '#2F9E44', b: '#3B7DD8'};

function cvPts(c, ch) {
  const pts = VW_GRADE.cleanPts((gRaw(c) || {}).curves ? (gRaw(c).curves || {})[ch] : null);
  return pts.length >= 2 ? pts : [[0, 0], [1, 1]];
}

/* بيرسم المسار والنقط — بيتنادى وقت السحب كمان فلازم يبقى سريع */
function cvPaint(c) {
  const box = $('#cvBox');
  if (!box) return;
  const pts = cvPts(c, CV_CH);
  const n = 49;
  const ys = VW_GRADE.curveTable(pts, n);
  let d = '';
  for (let i = 0; i < n; i++)
    d += (i ? 'L' : 'M') + (i / (n - 1) * 100).toFixed(2) + ' ' +
         ((1 - ys[i]) * 100).toFixed(2) + ' ';
  box.querySelector('#cvPath').setAttribute('d', d);
  box.querySelector('#cvPath').setAttribute('stroke', CV_COLOR[CV_CH]);
  box.querySelector('#cvDots').innerHTML = pts.map((pt, i) =>
    `<circle cx="${(pt[0] * 100).toFixed(2)}" cy="${((1 - pt[1]) * 100).toFixed(2)}"
             r="3.2" data-i="${i}" fill="#FAF7EF"
             stroke="${CV_COLOR[CV_CH]}" stroke-width="1.8"/>`).join('');
  $$('#cvTab button').forEach(b =>
    b.classList.toggle('on', b.dataset.cv === CV_CH));
}

function curveRows() {
  const g = ['luma', 'r', 'g', 'b'].map(ch =>
    `<button type="button" class="mini" data-cv="${ch}">${CV_NAME[ch]}</button>`
  ).join('');
  let grid = '';
  for (let i = 1; i < 4; i++) {
    const v = (i * 25).toFixed(0);
    grid += `<line x1="${v}" y1="0" x2="${v}" y2="100"/>` +
            `<line x1="0" y1="${v}" x2="100" y2="${v}"/>`;
  }
  return `<div class="fxbox"><b>المنحنيات</b>
    <div class="row" id="cvTab" style="gap:4px">${g}</div>
    <div id="cvBox" class="cvbox">
      <svg viewBox="0 0 100 100" preserveAspectRatio="none">
        <g class="cvgrid">${grid}</g>
        <line class="cvdiag" x1="0" y1="100" x2="100" y2="0"/>
        <path id="cvPath" fill="none" stroke-width="2"
              vector-effect="non-scaling-stroke"/>
        <g id="cvDots"></g>
      </svg>
    </div>
    <div class="row" style="gap:6px">
      <button type="button" class="mini" id="cvReset">صفر القناة</button>
      <button type="button" class="mini" id="cvFilm">منحنى فيلم</button>
    </div>
    <div class="hint">دوس على المنحنى عشان تزود نقطة، واسحبها.
      دوسة مزدوجة على نقطة بتشيلها. الشمال ظلال واليمين هايلايت.</div>
    </div>`;
}

/* بيكتب نقط القناة في المستند */
function cvWrite(c, ch, pts) {
  const gr = gRead(c);
  gr.curves[ch] = pts;
  gPut(c, gr);
}

function wireCurves(c) {
  const box = $('#cvBox');
  if (!box) return;
  const svg = box.querySelector('svg');
  cvPaint(c);

  $$('#cvTab button').forEach(b => b.onclick = () => {
    CV_CH = b.dataset.cv; cvPaint(c);
  });

  const xy = ev => {
    const r = svg.getBoundingClientRect();
    return [Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width)),
            Math.max(0, Math.min(1, 1 - (ev.clientY - r.top) / r.height))];
  };

  let drag = -1;
  svg.addEventListener('pointerdown', ev => {
    const pts = cvPts(c, CV_CH);
    const [x, y] = xy(ev);
    const dot = ev.target.closest('circle');
    if (dot) drag = +dot.dataset.i;
    else {
      // نقطة جديدة في مكان الدوسة
      let i = 0;
      while (i < pts.length && pts[i][0] < x) i++;
      pts.splice(i, 0, [x, y]);
      drag = i;
      cvWrite(c, CV_CH, pts); cvPaint(c); patchClip(c); queueSave();
    }
    svg.setPointerCapture(ev.pointerId);
    ev.preventDefault();
  });

  svg.addEventListener('pointermove', ev => {
    if (drag < 0) return;
    const pts = cvPts(c, CV_CH);
    const [x, y] = xy(ev);
    // الطرفان بيتحرّكوا رأسي بس، والنقط الوسطانية ما بتعدّيش جيرانها
    if (drag === 0) pts[0] = [0, y];
    else if (drag === pts.length - 1) pts[drag] = [1, y];
    else {
      const lo = pts[drag - 1][0] + 0.02, hi = pts[drag + 1][0] - 0.02;
      pts[drag] = [Math.max(lo, Math.min(hi, x)), y];
    }
    cvWrite(c, CV_CH, pts); cvPaint(c); patchClip(c);
  });

  const stop = ev => {
    if (drag < 0) return;
    drag = -1;
    try { svg.releasePointerCapture(ev.pointerId); } catch (e) {}
    queueSave();
  };
  svg.addEventListener('pointerup', stop);
  svg.addEventListener('pointercancel', stop);

  svg.addEventListener('dblclick', ev => {
    const dot = ev.target.closest('circle');
    if (!dot) return;
    const pts = cvPts(c, CV_CH), i = +dot.dataset.i;
    if (i === 0 || i === pts.length - 1 || pts.length <= 2) return;
    pts.splice(i, 1);
    cvWrite(c, CV_CH, pts); cvPaint(c); patchClip(c); queueSave();
  });

  const cr = $('#cvReset');
  if (cr) cr.onclick = () => {
    cvWrite(c, CV_CH, []); cvPaint(c); patchClip(c); queueSave();
  };
  const cf = $('#cvFilm');
  if (cf) cf.onclick = () => {
    // S خفيف على اللوما: أسود مرفوع شوية وهايلايت مقفول
    CV_CH = 'luma';
    cvWrite(c, 'luma', [[0, 0.03], [0.25, 0.20], [0.75, 0.80], [1, 0.97]]);
    cvPaint(c); patchClip(c); queueSave();
  };
}

/* عجلات الألوان. الزاوية = اللون، والمسافة من المركز = القوّة.
   `temp` العامة بتلوّن الكادر كله — دي بتخلّي الظلال زرقا
   والهايلايتس دافية في نفس اللقطة. */
const WH = [['lift', 'الظلال'], ['gamma', 'النص'],
            ['gain', 'الهايلايتس'], ['offset', 'الكادر كله']];
const WR = 34;                       // نص قطر العجلة بالبكسل

/* RGB ← إحداثيات. التلات قنوات على زوايا ١٢٠ درجة زي عجلة
   الألوان، فالسحب لفوق بيدّي أخضر ولتحت-شمال بيدّي أزرق. */
function whXY(o) {
  const ang = {r: -90, g: 30, b: 150};
  let x = 0, y = 0;
  for (const ch of ['r', 'g', 'b']) {
    const a = ang[ch] * Math.PI / 180;
    x += (o[ch] || 0) * Math.cos(a);
    y += (o[ch] || 0) * Math.sin(a);
  }
  return [x, y];
}

function whFrom(x, y) {
  const ang = {r: -90, g: 30, b: 150}, o = {};
  // الإسقاط العكسي: كل قناة = ضرب نقطي باتجاهها، ×٢/٣ عشان
  // الذهاب والعودة يرجّعوا نفس النقطة
  for (const ch of ['r', 'g', 'b']) {
    const a = ang[ch] * Math.PI / 180;
    o[ch] = +((x * Math.cos(a) + y * Math.sin(a)) * 2 / 3).toFixed(3);
  }
  return o;
}

function wheelRows(c) {
  const gr = gRead(c);
  const w = gr.wheels;
  return `<div class="fxbox"><b>عجلات الألوان</b>
    <div class="whs">${WH.map(([k, lab]) => {
      const [x, y] = whXY(w[k]);
      return `<div class="wh" data-wh="${k}">
        <div class="whdisc"><i style="transform:translate(${
          (x * WR).toFixed(1)}px,${(y * WR).toFixed(1)}px)"></i></div>
        <span>${lab}</span></div>`;
    }).join('')}</div>
    <div class="hint">اسحب النقطة. الزاوية هي اللون والمسافة هي
      القوة — دبل كليك بيصفر العجلة.</div>
    </div>`;
}

function wireWheels(c) {
  $$('#insp .wh').forEach(el => {
    const key = el.dataset.wh;
    const disc = el.querySelector('.whdisc');
    const dot = el.querySelector('i');
    const set = (o, save) => {
      const gr = gRead(c);
      gr.wheels[key] = o;
      const [x, y] = whXY(o);
      dot.style.transform =
        `translate(${(x * WR).toFixed(1)}px,${(y * WR).toFixed(1)}px)`;
      gPut(c, gr);
      patchClip(c);
      if (save) queueSave();
    };
    const at = e => {
      const r = disc.getBoundingClientRect();
      let x = (e.clientX - (r.left + r.width / 2)) / WR;
      let y = (e.clientY - (r.top + r.height / 2)) / WR;
      const d = Math.hypot(x, y);
      if (d > 1) { x /= d; y /= d; }     // جوّه الدايرة
      return whFrom(x, y);
    };
    disc.addEventListener('pointerdown', e => {
      e.preventDefault();
      // `setPointerCapture` بيرمي لو المؤشر مش نشط — من غير
      // الحماية المعالج بيقف والسحب بيضيع
      try { disc.setPointerCapture(e.pointerId); } catch (_) {}
      set(at(e), false);
      const mv = ev => set(at(ev), false);
      const up = () => {
        disc.removeEventListener('pointermove', mv);
        disc.removeEventListener('pointerup', up);
        queueSave();
      };
      disc.addEventListener('pointermove', mv);
      disc.addEventListener('pointerup', up);
    });
    disc.addEventListener('dblclick', () => set({r: 0, g: 0, b: 0}, true));
  });
}


/* ---------------------------------------- طبقات التدريج (النودز)
   `c.grade` هي الطبقة الأولى و`c.grade.more[]` اللي فوقها. كل
   طبقة بتشتغل على ناتج اللي تحتها وليها قناعها — تدرّج الخلفية
   في طبقة والوش في طبقة فوقها.

   اللوحة بتعدّل الطبقة المختارة بس، فكل القراية والكتابة بتعدّي
   من `gRead`/`gPut` بدل `c.grade` على طول. */
let GL = 0;                       // الطبقة اللي اللوحة بتعدّلها

function gRaw(c) {
  if (!GL) return c.grade;
  return ((c.grade || {}).more || [])[GL - 1];
}

function gRead(c) { return VW_GRADE.read(gRaw(c)); }  // لا تبدّل

function gPut(c, gr) {
  const t = VW_GRADE.trim(gr);
  if (!GL) {
    // الطبقات الزيادة بتتحفظ مهما كانت الطبقة الأولى
    const more = (c.grade || {}).more;
    if (t) { c.grade = t; if (more) c.grade.more = more; }
    else if (more) c.grade = {more: more};
    else delete c.grade;
    return;
  }
  const g = c.grade || (c.grade = {});
  const more = g.more || (g.more = []);
  more[GL - 1] = t || {};
}

function gCount(c) { return 1 + (((c.grade || {}).more || []).length); }

function layerRows(c) {
  const n = gCount(c);
  let h = '<div class="glrow">';
  for (let i = 0; i < n; i++) {
    const has = i === 0 ? !!c.grade : !!(VW_GRADE.trim(
      VW_GRADE.read(((c.grade || {}).more || [])[i - 1])));
    h += `<button type="button" class="gl${i === GL ? ' on' : ''}"
            data-gl="${i}" title="${i ? 'طبقة فوق اللي تحتها' : 'الطبقة الأساسية'}"
            >${i === 0 ? 'أساسي' : i}${has ? '<i>•</i>' : ''}</button>`;
  }
  h += `<button type="button" class="gl add" data-gladd title="طبقة جديدة فوق">＋</button>`;
  if (GL > 0) h += `<button type="button" class="gl del" data-gldel
      title="احذف الطبقة دي">✕</button>`;
  h += '</div>';
  return h;
}

function wireLayers(c) {
  $$('#insp [data-gl]').forEach(el => el.onclick = () => {
    GL = +el.dataset.gl; inspect();
  });
  const a = $('#insp [data-gladd]');
  if (a) a.onclick = () => {
    const g = c.grade || (c.grade = {});
    const more = g.more || (g.more = []);
    if (more.length >= 6) return toast('ست طبقات فوق الأساسية كفاية.');
    more.push({});
    GL = more.length;
    inspect(); queueSave();
  };
  const d = $('#insp [data-gldel]');
  if (d) d.onclick = () => {
    const more = ((c.grade || {}).more) || [];
    more.splice(GL - 1, 1);
    if (!more.length && c.grade) delete c.grade.more;
    if (c.grade && !Object.keys(c.grade).length) delete c.grade;
    GL = 0;
    inspect(); reloadEngine(); queueSave();
  };
}

/* سلايدر تدريج باسم صريح — `GR` مابيغطّيش نطاقات الـHSL
   لأن أسماءها بتتبني من اللون المختار. */
/* كام حاجة اتغيّرت عن المحايد — الرقم ده على زرار «صفّر الكل»
   عشان حد يعرف إنه هيمسح إيه قبل ما يضغط. بيعدّي على الأرقام
   اللي ليها مقابل في `DEF` بس، فالقناع والمنحنيات مش محسوبين. */
function grCount(gr) {
  let n = 0;
  const walk = (a, b) => {
    for (const k of Object.keys(b || {})) {
      if (k === 'on') continue;
      const x = a ? a[k] : undefined, y = b[k];
      if (typeof y === 'number') {
        if (typeof x === 'number' && Math.abs(x - y) > 1e-6) n++;
      } else if (y && typeof y === 'object' && !Array.isArray(y)) {
        walk(x, y);
      }
    }
  };
  walk(gr, VW_GRADE.DEF);
  return n;
}

/* المحايد لكل حقل جاي من `VW_GRADE.DEF` نفسه — مش من ليستة
   تانية هنا تسيح عنه مع أول حقل جديد. */
function grDef(path) {
  const [sec, k] = path.split('.');
  const d = (VW_GRADE.DEF[sec] || {})[k];
  return typeof d === 'number' ? d : 0;
}

/* سلايدر تدريج. المتغيّر عن المحايد بيبان: نقطة مرجانية على
   اسمه وزرار تصفير **لنفسه** — «صفّر» الكبير كان بيمسح اللوحة
   كلها، فاللي ظبّط ستة وعايز يرجّع واحد كان بيخسرهم. */
function grSl(gr, path, label, lo, hi, st) {
  const [sec, k] = path.split('.');
  const v = gr[sec][k];
  const d = grDef(path);
  const off = Math.abs(v - d) > 1e-6;
  return `<div class="row grow-row${off ? ' gset' : ''}">
   <label>${label}</label>
   <input type="range" data-gr="${path}" min="${lo}" max="${hi}" step="${st}"
          value="${v}"><span class="fxv">${(+v).toFixed(2)}</span>
   <button type="button" class="grz" data-grz="${path}"
     ${off ? '' : 'hidden'} title="رجع «${label}» للمحايد (${d})"
     aria-label="رجع ${label} للمحايد">↺</button></div>`;
}

/* ـــــــــــــــــــــــــــــــــــــــــــــــــــــ التفاصيل
   الحيوية مش التشبّع: التشبّع بيضرب كل لون بنفس الرقم فالبشرة
   بتحمرّ والسما بتتفرتك. الحيوية بتقيس كروما كل بكسل وبتدّي
   الباهت الزيادة كاملة والمشبّع ولا حاجة. */
function detailRows(gr) {
  const d = gr.detail;
  return `<div class="fxbox"><b>التفاصيل</b>
    ${grSl(gr, 'detail.vibrance', 'الحيوية', -1, 1, 0.02)}
    ${grSl(gr, 'detail.sharpen', 'الحدة', 0, 1, 0.02)}
    ${grSl(gr, 'detail.skin', 'تنعيم البشرة', 0, 1, 0.02)}
    <div class="row" style="gap:6px">
      <button type="button" class="mini${d.skinShow ? ' on' : ''}"
              id="skinShow">${d.skinShow ? '◉ القناع ظاهر' : '◯ وري قناع البشرة'}</button>
    </div>
    <div class="hint">التنعيم بيشتغل جوه قناع لون البشرة بس —
      العين والشعر بيفضلوا حادين. شوف القناع الأول قبل ما ترفعه.</div>
  </div>`;
}

/* ـــــــــــــــــــــــــــــــــــــــــــــــــــــ HSL
   ستّ نطاقات. بتختار نطاق وتظبّطه — ١٨ سلايدر مرة واحدة
   مفيش حد هيبصّ فيهم. */
function hslRows(gr) {
  const sw = HSLB.map(([k, nm, col]) =>
    `<button type="button" class="hsw${k === HB ? ' on' : ''}" data-hb="${k}"
       title="${nm}" style="background:${col}"></button>`).join('');
  const nm = (HSLB.find(x => x[0] === HB) || HSLB[0])[1];
  const live = HSLB.filter(([k]) =>
    gr.hsl[k + 'S'] || gr.hsl[k + 'L'] || gr.hsl[k + 'H']).length;
  return `<div class="fxbox"><b>HSL — لون لون</b>
    <div class="hswrap">${sw}</div>
    ${grSl(gr, 'hsl.' + HB + 'S', 'تشبع ' + nm, -1, 1, 0.02)}
    ${grSl(gr, 'hsl.' + HB + 'L', 'سطوع ' + nm, -1, 1, 0.02)}
    ${grSl(gr, 'hsl.' + HB + 'H', 'ميل ' + nm, -1, 1, 0.02)}
    <div class="hint">${live ? live + ' نطاق متظبط' :
      'مفيش نطاق متظبط'} — تهدي أصفر لافتة من غير ما تلمس وش حد.</div>
  </div>`;
}

function gradeRows(c) {
  const gr = gRead(c);
  // نفس السلايدر بالظبط — الاسم بيتجاب من `GR`
  const sl = (path, lo, hi, st) => grSl(gr, path, GR[path], lo, hi, st);
  return `${layerRows(c)}
    <div class="fxbox"><b>التصحيح الأساسي</b>
    ${sl('basic.temp',       -0.6, 0.6, 0.01)}
    ${sl('basic.tint',       -0.4, 0.4, 0.01)}
    ${sl('basic.exposure',    0.6, 1.6, 0.01)}
    ${sl('basic.contrast',     -1,   1, 0.02)}
    ${sl('basic.highlights',   -1,   1, 0.02)}
    ${sl('basic.shadows',      -1,   1, 0.02)}
    ${sl('basic.whites',       -1,   1, 0.02)}
    ${sl('basic.blacks',       -1,   1, 0.02)}
    ${sl('basic.sat',           0, 1.8, 0.02)}
    <details><summary class="hint" style="cursor:pointer">المقيس
      — اللي «وحد اللقطات» بيكتبه</summary>
      ${sl('basic.gamma',       0.6, 1.6, 0.01)}
      ${sl('basic.lift',       -0.1, 0.2, 0.005)}
      ${sl('basic.blackPoint',    0, 0.4, 0.005)}
      ${sl('basic.whitePoint',  0.6,   1, 0.005)}
    </details>
    </div>
    ${detailRows(gr)}
    ${hslRows(gr)}
    ${wheelRows(c)}
    ${curveRows()}
    ${maskRows(c)}
    <div class="fxbox"><b>نقط الإخراج</b>
    ${sl('out.black', 0, 0.18, 0.005)}
    ${sl('out.white', 0.72, 1, 0.005)}
    <div class="hint">دي آخر خطوة في التدريج — بتضغط المدى
      وبتدي إحساس الفيلم. اللوكات بتكتب هنا.</div>
    <div class="row" style="margin-top:8px; gap:6px">
      <button type="button" class="mini" id="grReset">صفر الكل${
        grCount(gr) ? ' (' + grCount(gr) + ')' : ''}</button>
      <button type="button" class="mini" id="grFilm">🎞 لوك فيلم</button>
      <button type="button" class="mini" id="grNoir">🌑 داكن سينمائي</button>
      <button type="button" class="go" id="grMatch">🎨 وحد اللقطات</button>
    </div>
    <div class="hint">«وحد اللقطات» بيقيس كل لقطة ويقربها من المتوسط —
      اللي من قاعة باردة واللي من صالة دافية يبقوا على نغمة واحدة.</div>
    </div>`;
}

const FX = {bw: 'أبيض وأسود', sepia: 'سيبيا', hue: 'ميل اللون',
            sat: 'التشبع', bright: 'السطوع', contrast: 'التباين',
            blur: 'البلور', vignette: 'تغميق الحواف'};
const FX_DEF = {bw: 0, sepia: 0, hue: 0, sat: 1, bright: 1, contrast: 1,
                blur: 0, vignette: 0};

/* لوكات جاهزة — ضغطة واحدة بدل ما تلعب في سبع سلايدرات */
const LOOKS = [
  ['زي ما هي',  null],
  ['سينمائي',   {contrast: 1.2, sat: 0.9, vignette: 0.45}],
  ['دافي',      {sepia: 0.25, bright: 1.06, sat: 1.12}],
  ['بارد',      {hue: -12, sat: 1.1, bright: 1.03, contrast: 1.08}],
  ['ناصع',      {bright: 1.1, contrast: 1.15, sat: 1.25}],
  ['خافت',      {sat: 0.72, contrast: 0.94, vignette: 0.3}],
  ['فيلم قديم', {sepia: 0.55, contrast: 1.18, vignette: 0.6, sat: 0.8}],
  ['أبيض وأسود', {bw: 1, contrast: 1.12}],
];

function applyLook(c, fx) {
  if (!fx) delete c.fx;
  else c.fx = JSON.parse(JSON.stringify(fx));
}

function inspect() {
  setTimeout(() => { if (typeof drawGrab === 'function') drawGrab(); }, 30);
  const box = $('#insp');
  const hit = SELC && findClip(SELC);
  if (!hit) {
    box.innerHTML = '<div class="empty">اضغط على كليب في التايم لاين عشان تعدله.</div>' + KEYS;
    maskGuide(null);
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
    h += row('الاصطفاف', `<select data-k="align">${
      [['center','نص'],['right','يمين'],['left','شمال']].map(([v,n]) =>
        `<option value="${v}"${(c.align||'center')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    h += bgSection(c);
    h += row('الحركة', `<select data-k="anim">${
      [['up','من تحت'],['down','من فوق'],['side','من الجنب'],
       ['pop','نطة'],['none','من غير']].map(([v,n]) =>
        `<option value="${v}"${(c.anim||'up')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    h += row('الميل', num('rot', c.rot ?? 0, '1'));
    /* التلات خطوط محمّلين محليا في `assets/fonts.css` — المحرّك
       بيحمّلها هي كمان، فاللي في المعاينة هو اللي هيترندر. */
    h += row('الخط', `<select data-k="font">${
      [['','بلكس (الافتراضي)'],['Cairo','كايرو'],
       ['JetBrains Mono','جيت براينز مونو']].map(([v,n]) =>
        `<option value="${v}"${(c.font||'')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    h += row('التخانة', `<select data-k="weight">${
      [['','عادي'],['600','نص تخين'],['700','تخين'],['800','تخين جدا']].map(([v,n]) =>
        `<option value="${v}"${String(c.weight||'')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    h += row('اللون', `<select data-k="color">${
      [['','بتاع القالب'],['#FAF7EF','كريمي'],['#1F1E1D','حبر'],
       ['#ED6F5C','مرجاني'],['#FFFFFF','أبيض']].map(([v,n]) =>
        `<option value="${v}"${(c.color||'')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    h += row('تباعد السطور', num('lh', c.lh ?? 1.34, '0.02'));
    h += row('غليان الرسمة', num('drawBoil', (c.draw||{}).boil ?? 0, '1'));
    h += row('رسمة باليد', `<select data-k="drawKind">${
      [['','من غير'],['circle','دايرة'],['underline','خط تحت']].map(([v,n]) =>
        `<option value="${v}"${((c.draw||{}).kind||'')===v?' selected':''}>${n}</option>`
      ).join('')}</select>`);
    h += `<div class="row" style="margin-top:8px">
      <button type="button" class="mini" id="capStack">➕ سطر يتراكم تحته</button>
      </div>`;
    h += `<div class="hint">*كلمة* بين نجمتين بتطلع بلون البراند.
      الخلفية بتخلي الكلام مقروء فوق أي لقطة. «سطر يتراكم» بيضيف سطر
      تاني يظهر بعده والأول يفضل مكانه.</div>`;
  } else if (tr.kind === 'video') {
    h += row('الملف', `<input data-k="src" value="${(c.src||'').replace(/"/g,'&quot;')}">`);
    h += row('الإطار', `<select data-k="fit">${
      [['device','جهاز'],['cover','ملى الكادر'],['contain','كامل'],
       ['pip','كارت طاير']].map(([v,n]) =>
        `<option value="${v}"${(c.fit||'cover')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    h += row('الانتقال', `<select data-k="trans">${
      [['fade','تلاشي'],['whip','سحب'],['pop','نطة'],['slide','زحلقة'],
       ['zoom','زووم'],['blur','بلور'],['punch','اختراق'],
       ['push','زقة'],['stack','تكديس'],['chop','قصة'],
       ['flow','انسياب'],['match','مطابقة'],['colour','مسحة لون'],
       ['wipe-r','كشف من اليمين'],['wipe-l','كشف من الشمال'],
       ['wipe-u','كشف من تحت'],['wipe-d','كشف من فوق'],
       ['wipe-dg','كشف قطري'],['wipe-c','كشف دايري'],
       ['wipe-bl','شرائح'],].map(([v,n]) =>
        `<option value="${v}"${(c.trans||'fade')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    h += row('طول الانتقال', num('transIn', c.transIn ?? 0.22, '0.02'));
    // الكشف بيتكشف فوق اللي قبله، فله حافة — والباقي مالوش
    if (String(c.trans || '').startsWith('wipe-'))
      h += row('نعومة الحافة', num('transSoft', c.transSoft ?? 0.08, '0.01'));
    // مسحة اللون لوحدها اللي ليها لون
    if (c.trans === 'colour')
      h += row('لون المسحة',
        `<input type="color" data-k="transColor" value="${
          c.transColor || '#ED6F5C'}">`);
    h += row('النسبة', `<select data-k="ratio">${
      [['','زي ما هي'],['9:16','٩:١٦ طولي'],['4:5','٤:٥'],['1:1','مربع'],
       ['4:3','٤:٣'],['3:4','٣:٤'],['16:9','١٦:٩ عرضي']].map(([v,n]) =>
        `<option value="${v}"${(c.ratio||'')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    h += row('الزووم',  num('zoom', c.zoom ?? 1, '0.05'));
    h += row('يمين/شمال', num('panX', c.panX ?? 0, '0.01'));
    h += row('فوق/تحت',  num('panY', c.panY ?? 0, '0.01'));
    const cr = c.crop || {};
    h += row('الزاوية', num('rot', c.rot ?? 0, '1'));
    h += row('القص ↑↓', `<span class="two">${
      num('crop.t', cr.t ?? 0, '0.01')}${num('crop.b', cr.b ?? 0, '0.01')}</span>`);
    h += row('القص ←→', `<span class="two">${
      num('crop.l', cr.l ?? 0, '0.01')}${num('crop.r', cr.r ?? 0, '0.01')}</span>`);
    h += row('اقلب', `<span class="two">` +
      `<button class="ghost" data-a="flipH">${c.flipH ? '◧ متقلوب' : '◧ أفقي'}</button>` +
      `<button class="ghost" data-a="flipV">${c.flipV ? '⬓ متقلوب' : '⬓ رأسي'}</button></span>`);
    if (cr.l || cr.r || cr.t || cr.b || c.rot || c.flipH || c.flipV)
      h += row('', `<button class="ghost" data-a="frameReset">صفر القص والزاوية</button>`);
    h += `<div class="hint">الزووم ١ = ملى الكادر. الإزاحة بالنسبة لعرض
      الكادر، يعني ٠.١ = عشر الكادر.${(c.cam || []).length && !(c.camk || []).length
        ? ` الكليب ده عليه حركة كاميرا قديمة (${c.cam.length} نقطة) —
            وهي بتغلب الزووم والإزاحة لحد ما تحولها.` : ''}</div>`;
    h += `<div class="fxbox"><b>عزل الشخص</b>
      <div class="hint">بيطلع نسخة من اللقطة فيها الشخص بس والخلفية
        شفافة، وبيحطها على تراك فوق — <b>اللقطة الأصلية بتفضل زي ما هي</b>.
        بياخد حوالي تلت طول اللقطة.</div>
      <div class="row" style="margin-top:8px; gap:6px; flex-wrap:wrap">
        <button type="button" class="mini" id="cutOne">✂ اعزل الشخص</button>
        <button type="button" class="mini" id="pickOn">🔲 حدد العنصر</button>
        <button type="button" class="go" id="cutObj">✂ اعزل العنصر</button>
        <button type="button" class="mini" id="bgBlur">🌫 موه الخلفية</button>
      </div>
      <div class="row" style="margin-top:6px">
        <button type="button" class="go" id="splitBg"
                style="width:100%">🎭 افصل الشخص عن الخلفية</button>
      </div>
      <div class="hint">«افصل» بينسخ اللقطة: النسخة الفوقانية بتتعزل
        فيبقى فيها الشخص بس، والتحتانية تفضل خلفية. بعدها كل واحدة
        ليها سلايدرات تدريج لوحدها — تغمق الخلفية من غير ما تغمق
        الراجل.</div>
      <div class="hint" id="boxNote">${BOX
        ? `العنصر محدد: ${BOX.split(',').map(x => (+x).toFixed(2)).join(' · ')}`
        : 'من غير تحديد بياخد العنصر الأبرز في الكادر.'}</div>
      </div>`;
    h += camRows(c);
    h += gradeRows(c);
    h += fxRows(c);
  } else if (c.quran) {
    h += qSection(c);
  } else if (tr.kind === 'sticker') {
    h += coSection(c);
    if (!c.callout) h += row(c.src ? 'الملف' : 'الإيموچي', c.src
      ? `<input data-k="src" value="${(c.src||'').replace(/"/g,'&quot;')}">`
      : `<input data-k="emoji" value="${(c.emoji||'').replace(/"/g,'&quot;')}">`);
    h += row('المقاس',   num('size', c.size ?? (c.callout ? 320 : 220), '4'));
    h += row('يمين/شمال', num('x', c.x ?? 0.5, '0.01'));
    h += row('فوق/تحت',  num('y', c.y ?? 0.5, '0.01'));
    h += row('الدوران',  num('rot', c.rot ?? 0, '1'));
    h += row('الشفافية', num('alpha', c.alpha ?? 1, '0.05'));
    h += row('النسبة', num('ar', c.ar ?? 0, '0.05'));
    h += row('الانتقال', `<select data-k="trans">${
      [['pop','نطة'],['fade','تلاشي'],['whip','سحب'],['slide','زحلقة'],
       ['wipe-r','كشف من اليمين'],['wipe-l','كشف من الشمال'],
       ['wipe-u','كشف من تحت'],['wipe-d','كشف من فوق'],
       ['wipe-dg','كشف قطري'],['wipe-c','كشف دايري'],
       ['wipe-bl','شرائح'],
       ['zoom','زووم']].map(([v,n]) =>
        `<option value="${v}"${(c.trans||'pop')===v?' selected':''}>${n}</option>`).join('')}</select>`);
    if (String(c.trans || '').startsWith('wipe-'))
      h += row('نعومة الحافة', num('transSoft', c.transSoft ?? 0.08, '0.01'));
    h += `<div class="hint">المكان من ٠ لـ١ — ٠.٥ يعني النص. الملصق
      بيتحط فوق كل حاجة. النسبة ٠ = زي ما هي، و١ = مربع، و٠.٥٦ = طولي.</div>`;
  } else {
    h += row('الملف', `<input data-k="src" value="${(c.src||'').replace(/"/g,'&quot;')}">`);
    h += row('الصوت', num('gain', c.gain ?? 1, '0.05'));
    h += row('من', num('in', c.in ?? 0));
  }
  if (tr.kind === 'video' && (c.fit === 'pip')) {
    const pp = c.pip || {};
    const pn = (k, d, st) =>
      `<input type="number" data-pipk="${k}" step="${st}" value="${pp[k] ?? d}">`;
    h += `<div class="bgsec">
      <div class="bghead">الكارت الطاير</div>
      <div class="row"><label>يمين/شمال</label>${pn('x', 0.63, '0.01')}</div>
      <div class="row"><label>فوق/تحت</label>${pn('y', 0.42, '0.01')}</div>
      <div class="row"><label>العرض</label>${pn('w', 0.64, '0.01')}</div>
      <div class="row"><label>الارتفاع</label>${pn('h', 0.52, '0.01')}</div>
      <div class="row"><label>الاستدارة</label>${pn('radius', 52, '2')}</div>
      <div class="hint">كسور من الكادر، و<code>x</code>/<code>y</code>
        مركز الكارت. قاعه لازم يفضل فوق ${1920 - 420} وإلا واجهة
        إنستجرام بتغطيه — <code>--check</code> بينبه.
        الزووم والحركة بيشتغلوا <b>جوه</b> الكارت.</div>
    </div>`;
  }
  if (tr.kind === 'video' && c.src)
    h += `<div class="row" style="margin-top:10px">
      <button type="button" class="mini" id="trackC">🎯 خلي الكاميرا تتبعه</button>
      <select id="trackM" style="margin-inline-start:8px">
        <option value="follow">لحاق مريح</option>
        <option value="lock">قفل صلب</option></select>
      </div><div class="hint">بيلاقي الشخص في كل فريم وبيكتب حركة
      كاميرا تفضل عليه — الخلفية هي اللي بتعدي. بياخد حوالي ٥ ثواني
      لكل ثانية لقطة. لو في الكادر أكتر من شخص، حط المؤشر على اللي
      عايزه الأول: بيتبع اللي أقرب لنص الكادر.</div>`;
  h += `<div class="row" style="margin-top:14px">
    <button type="button" class="mini" id="splitC">قص عند المؤشر</button>
    <button type="button" class="danger" id="delC">احذف</button></div>`;
  box.innerHTML = h + KEYS;

  if (tr.kind === 'text') wireBg(c);
  if (c.quran) wireQuran(c);
  else if (tr.kind === 'sticker') wireCo(c);
  $$('#insp [data-pipk]').forEach(el => el.addEventListener('input', () => {
    c.pip = Object.assign({}, c.pip);
    c.pip[el.dataset.pipk] = +el.value || 0;
    reloadEngine();            // الكارت بيتبني وقت التحميل مش كل فريم
    queueSave();
  }));
  const tb = $('#trackC');
  if (tb) tb.onclick = async () => {
    tb.disabled = true;
    const was = tb.textContent;
    tb.textContent = 'بيحلل…';
    try {
      const r = await fetch('/api/track', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: DOC.name, clip: c.id,
                              mode: ($('#trackM') || {}).value || 'follow'})
      }).then(x => x.json());
      if (r.error) throw new Error(r.error);
      toast(`بيتبع ${r.on === 'head' ? 'الراس' : 'الجسم'}: ` +
            `زووم ${(+r.zoom).toFixed(2)}× · ${r.camk.length} نقطة` +
            (r.clipped ? ` · ⚠ ${r.clipped} فريم عند الحافة` : ''), 6000);
      await openDoc(DOC.name);
    } catch (e) {
      toast(e.message, 7000);
    }
    tb.disabled = false;
    tb.textContent = was;
  };
  $$('#insp [data-k]').forEach(el => el.addEventListener('input', () => {
    const k = el.dataset.k;
    const v = el.type === 'number' ? (parseFloat(el.value) || 0) : el.value;
    if (k.includes('.')) {
      // مسار جوّه قسم زي `crop.l`
      const [sec, key] = k.split('.');
      c[sec] = Object.assign({}, c[sec]);
      c[sec][key] = v;
    }
    else if (el.type === 'number') c[k] = v;
    else if (el.tagName === 'SELECT' && el.value === '') delete c[k];
    else c[k] = v;
    if (k === 't' || k === 'dur') draw();
    if (k === 'text' || k === 'emoji' || k === 'src') relabel(c, tr);
    // فيه حركة كاميرا؟ يبقى الأرقام دي بتخص النقطة اللي المؤشر عليها
    if (['zoom', 'panX', 'panY'].includes(k)) {
      if (c.camk && c.camk.length) {
        const p = kfHere(c);
        if (p) p[k] = c[k];
        else toast('المؤشر مش على نقطة — اضغط «ثبت الكادر» عشان تعمل واحدة.', 4000);
      } else if (c.cam) {
        // الحركة القديمة بتتقرا بس — الرقم ده مش هيبان
        toast('اللقطة دي فيها حركة كاميرا قديمة، فالرقم ده مش هيبان. ' +
              'اضغط «حول الحركة القديمة» الأول.', 6000);
      }
    }
    // `trans` جوّه: المحرّك بيحسب مين اللقطة اللي الكشف هيعدّي
    // فوقها مرة واحدة وقت التحميل، مش كل فريم
    /* ستايل النص كله (اللون · التخانة · المحاذاة · التباعد ·
       الصندوق · الخط) كان هنا — يعني كل تغيير فيه كان بيستنى
       إعادة بناء المحرّك: ثانيتين، بعد الحفظ. `patch` بقت تعيد
       بناء لاير النص نفسه، فهما دلوقتي فوريين. اللي فاضل هنا
       بيغيّر **هيكل** المشهد مش شكل الكلام. */
    if (['src', 'emoji', 'trans', 'callout', 'fit', 'pip']
        .includes(k)) reloadEngine();
    else patchClip(c);
    // الكشف ليه صف «نعومة الحافة» والباقي لأ — لازم نعيد بناء
    // اللوحة عشان الصف يظهر ويختفي مع الاختيار
    if (k === 'trans') inspect();
    queueSave();
  }));
  $$('#insp [data-gr]').forEach(el => el.addEventListener('input', () => {
    // أول لمسة بتحوّل الشكل القديم المسطّح لأقسام وتسيبه كده
    const gr = gRead(c);
    const [sec, k] = el.dataset.gr.split('.');
    gr[sec][k] = parseFloat(el.value);
    el.nextElementSibling.textContent = (+el.value).toFixed(2);
    /* زرار ↺ كان بيتحسب وقت بناء اللوحة بس، فبعد ما تسحب
       المؤشر كان بيفضل مخفي لحد ما تختار اللقطة من جديد. */
    const row = el.closest('.grow-row');
    if (row) {
      const off = Math.abs(gr[sec][k] - grDef(el.dataset.gr)) > 1e-6;
      row.classList.toggle('gset', off);
      const z = row.querySelector('.grz');
      if (z) z.hidden = !off;
    }
    gPut(c, gr);
    patchClip(c); queueSave();
  }));
  /* تصفير حقل واحد. بعدها `inspect()` عشان الزرار نفسه يختفي
     والعدّاد ينزل — الصف مابيعرفش يحدّث نفسه. */
  $$('#insp [data-grz]').forEach(b => b.onclick = () => {
    const gr = gRead(c);
    const [sec, k] = b.dataset.grz.split('.');
    pushUndo();
    gr[sec][k] = grDef(b.dataset.grz);
    gPut(c, gr);
    // إعادة البناء بتقفل القسم المطوي اللي الزرار ده جواه
    const open = $$('#insp details').map(d => d.open);
    inspect();
    $$('#insp details').forEach((d, i) => { if (open[i]) d.open = true; });
    patchClip(c); queueSave();
  });
  /* النطاق بيغيّر **شكل** اللوحة (أسماء السلايدرات ومساراتها)،
     فلازم `inspect()` — السلايدر مابيتحدّثش لوحده. */
  $$('#insp [data-hb]').forEach(b => b.onclick = () => {
    HB = b.dataset.hb; inspect();
  });
  const ss = $('#insp #skinShow');
  if (ss) ss.onclick = () => {
    const gr = gRead(c);
    gr.detail.skinShow = gr.detail.skinShow ? 0 : 1;
    gPut(c, gr);
    inspect(); patchClip(c); queueSave();
  };
  wireLayers(c);
  wireCurves(c);
  wireWheels(c);
  wireMask(c);
  /* دول بيعيدوا كتابة تدريج **كل** لقطة فيديو في المونتاج،
     وكان بيحصل من ضغطة واحدة من غير ما حد يعرف العدد — ولا
     إن ده بيمسح التدريج اللي اتظبّط بالإيد. */
  const lookCount = () => {
    let n = 0;
    for (const tr2 of DOC.tracks) {
      if (tr2.kind !== 'video') continue;
      for (const x of tr2.clips) if (!x.nograde) n++;
    }
    return n;
  };
  const applyLookAll = (look, name) => {
    const n = lookCount();
    if (!n) return toast('مفيش لقطات فيديو في المونتاج.', 4000);
    if (!confirm(`«${name}» هيتكتب على ${n} لقطة ويمسح تدريجهم ` +
                 'الحالي. Ctrl+Z بيرجعه. تمام؟')) return;
    pushUndo();
    for (const tr2 of DOC.tracks) {
      if (tr2.kind !== 'video') continue;
      for (const x of tr2.clips) {
        if (x.nograde) continue;
        const t = mergeLook(x.grade, look);
        if (t) x.grade = t; else delete x.grade;
      }
    }
    inspect(); reloadEngine(); queueSave();
    toast(name + ' على كل اللقطات.', 6000);
  };
  const grn = $('#grNoir');
  if (grn) grn.onclick = () => applyLookAll(NOIR, 'داكن سينمائي');

  const grf = $('#grFilm');
  if (grf) grf.onclick = () =>
    applyLookAll(FILM, 'لوك فيلم — أسود مرفوع وأبيض مقفول ودفا');

  const grr = $('#grReset');
  if (grr) grr.onclick = () => {
    /* مفيش تراجع على التدريج غير `Ctrl+Z`، واللي ظبّط عشر حقول
       ودوس غلط كان بيخسرهم من غير سؤال. */
    const n = grCount(gRead(c));
    if (n > 2 && !confirm(`هيرجع ${n} حاجة للمحايد في اللقطة دي. تمام؟`))
      return;
    pushUndo();
    if (GL) gPut(c, VW_GRADE.read(null));
    else {
      const more = (c.grade || {}).more;
      if (more) c.grade = {more: more}; else delete c.grade;
    }
    inspect(); patchClip(c); queueSave();
  };

  const grm = $('#grMatch');
  if (grm) grm.onclick = async () => {
    if (!DOC) return;
    try {
      const j = await api('/api/match', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: DOC.name})});
      if (window.watchJob) window.watchJob(j.id, 'match', 'بيوحد اللقطات…');
    } catch (e) { toast('ما بدأش: ' + e.message, 6000); }
  };

  $$('#insp [data-fx]').forEach(el => el.addEventListener('input', () => {
    c.fx = c.fx || {};
    c.fx[el.dataset.fx] = parseFloat(el.value);
    el.nextElementSibling.textContent = (+el.value).toFixed(2);
    patchClip(c);
    // اللي زي الافتراضي ما يفضلش في الملف
    for (const [k, v] of Object.entries(FX_DEF))
      if (c.fx[k] === v) delete c.fx[k];
    if (!Object.keys(c.fx).length) delete c.fx;
    queueSave();
  }));
  $$('#insp [data-look]').forEach(b => b.onclick = () => {
    applyLook(c, LOOKS[+b.dataset.look][1]);
    inspect(); patchClip(c); queueSave();
    toast('اللوك: ' + LOOKS[+b.dataset.look][0]);
  });
  const la = $('#lookAll');
  if (la) la.onclick = () => {
    const fx = c.fx ? JSON.parse(JSON.stringify(c.fx)) : null;
    let n = 0;
    for (const tr2 of DOC.tracks) {
      if (tr2.kind !== 'video') continue;
      for (const x of tr2.clips) { applyLook(x, fx); n++; }
    }
    reloadEngine(); queueSave();
    toast(`نفس اللوك على ${n} لقطة`);
  };

  const fxr = $('#fxReset');
  if (fxr) fxr.onclick = () => { delete c.fx; inspect(); reloadEngine(); queueSave(); };

  const co = $('#cutOne');
  if (co) co.onclick = () => cutoutClip(c, tr);
  const po = $('#pickOn');
  if (po) po.onclick = pickMode;
  const cob = $('#cutObj');
  if (cob) cob.onclick = () => cutobjClip(c, tr);
  const bb = $('#bgBlur');
  if (bb) bb.onclick = () => blurBehind(c, tr);
  const sb = $('#splitBg');
  if (sb) sb.onclick = () => splitPerson(c, tr);

  const db = $('#insp [data-k=drawBoil]');
  if (db) db.oninput = () => {
    if (!c.draw) return;
    const v = parseFloat(db.value) || 0;
    if (v) c.draw.boil = v; else delete c.draw.boil;
    reloadEngine(); queueSave();
  };

  const dk = $('#insp [data-k=drawKind]');
  if (dk) dk.onchange = () => {
    if (dk.value) c.draw = Object.assign({kind: dk.value, color: '#BE0019',
                                          width: 9, delay: 0.25, span: 0.45},
                                         c.draw || {}, {kind: dk.value});
    else delete c.draw;
    reloadEngine(); queueSave();
  };

  const cs = $('#capStack');
  if (cs) cs.onclick = () => {
    // السطر الجديد على تراك نص تاني عشان الاتنين يبانوا مع بعض
    let t2 = DOC.tracks.find(x => x.kind === 'text' && x.id !== tr.id &&
      !x.clips.some(y => y.t < c.t + c.dur - 0.05 && c.t < y.t + y.dur - 0.05));
    if (!t2) {
      const n = DOC.tracks.filter(x => x.kind === 'text').length + 1;
      t2 = {id: 'T' + n, kind: 'text', name: 'سطر ' + n, clips: []};
      DOC.tracks.splice(DOC.tracks.indexOf(tr) + 1, 0, t2);
    }
    const start = Math.max(c.t + 0.4, Math.min(T, c.t + c.dur - 0.5));
    const n2 = JSON.parse(JSON.stringify(c));
    delete n2._url; delete n2.draw;
    n2.id = 'cap_' + Math.random().toString(36).slice(2, 6);
    n2.t = snap(start);
    n2.dur = snap(Math.max(0.5, c.t + c.dur - start));
    n2.text = 'السطر التاني';
    n2.size = Math.round((c.size || 76) * 0.86);
    n2.y = (c.y ?? 430) - Math.round((c.size || 76) * 1.5);
    t2.clips.push(n2);
    SELC = n2.id;
    draw(); inspect(); reloadEngine(); queueSave();
    toast('سطر تاني اتضاف تحت الأول — اكتب نصه.', 6000);
  };

  camBind(c, tr);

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

// ------------------------------------------------------- التراجع
/* لقطة من المستند قبل كل تعديل مستقر. الحفظ متأخّر ٤٢٠ملّي، فحركة
   السلايدر الواحدة بتتجمّع في خطوة تراجع واحدة بدل عشرين. */
const UNDO = [], REDO = [];
let SNAP = null;                 // آخر حالة مستقرة (نص JSON)
let REV = 0;                     // رقم نسخة السيرفر — لازم مع كل حفظ

function snapshot() { return JSON.stringify(stripDoc(DOC)); }

function stripDoc(d) {
  const x = JSON.parse(JSON.stringify(d));
  x.tracks.forEach(t => t.clips.forEach(c => delete c._url));
  delete x.rev;
  return x;
}

function pushUndo() {
  const now = snapshot();
  if (SNAP === null) { SNAP = now; return; }
  if (SNAP === now) return;
  UNDO.push(SNAP);
  if (UNDO.length > 60) UNDO.shift();
  REDO.length = 0;
  SNAP = now;
}

function applyDoc(txt) {
  const keep = DOC.name;
  DOC = JSON.parse(txt);
  DOC.name = keep;
  DOC.rev = REV;
  SNAP = txt;
  SELC = null;
  draw(); inspect(); reloadEngine();
  saveNow();
}

function undo() {
  if (!DOC) return;
  if (!UNDO.length) return toast('مفيش حاجة ترجع فيها.');
  REDO.push(snapshot());
  applyDoc(UNDO.pop());
  toast('رجعت خطوة · Ctrl+Y يعيدها');
}

function redo() {
  if (!DOC) return;
  if (!REDO.length) return toast('مفيش حاجة تعيدها.');
  UNDO.push(snapshot());
  applyDoc(REDO.pop());
  toast('عدت الخطوة');
}

// ------------------------------------------------------- نسخ ولصق
let CLIP = null;                 // الكليب المنسوخ

function copyClip() {
  const h = SELC && findClip(SELC);
  if (!h) return toast('اختار كليب الأول.');
  CLIP = {kind: h.tr.kind, c: JSON.parse(JSON.stringify(h.c))};
  delete CLIP.c._url;
  toast('اتنسخ · Ctrl+V يلزقه عند المؤشر');
}

/* بيحط نسخة من كليب على تراك، عند وقت معيّن، وبيزحزحها لو المكان مشغول */
function put(tr, src, at) {
  const c = JSON.parse(JSON.stringify(src));
  delete c._url;
  c.id = tr.id.toLowerCase() + '_' + Math.random().toString(36).slice(2, 6);
  c.t = snap(Math.max(0, at));
  const clash = tr.clips.find(x => c.t < x.t + x.dur && x.t < c.t + c.dur);
  if (clash) c.t = snap(Math.max(...tr.clips.map(x => x.t + x.dur)));
  tr.clips.push(c);
  SELC = c.id;
  draw(); inspect(); queueSave();
  return c;
}

function pasteClip() {
  if (!DOC) return;
  if (!CLIP) return toast('مفيش حاجة منسوخة.');
  // نفس التراك اللي واقف عليه لو نوعه مظبوط، وإلا أول تراك من نوعه
  const sel = SELC && findClip(SELC);
  let tr = sel && sel.tr.kind === CLIP.kind ? sel.tr
         : DOC.tracks.find(t => t.kind === CLIP.kind);
  if (!tr) return toast('مفيش تراك من النوع ده.');
  put(tr, CLIP.c, T);
}

function dupClip() {
  const h = SELC && findClip(SELC);
  if (!h) return toast('اختار كليب الأول.');
  put(h.tr, h.c, h.c.t + h.c.dur);
}

// ------------------------------------------------------- الحفظ
function queueSave() {
  clearTimeout(SAVE_T);
  $('#edState').textContent = 'بيحفظ…';
  SAVE_T = setTimeout(saveNow, 420);
}

/* ======================================= لوحة التصدير
   «رندر المونتاج» كان بيبدأ على طول من غير ما يسأل: الاسم
   `edits/<اسم المستند>.mp4` دايما، والمعدّل بتاع المستند، ومفيش
   أي فكرة هياخد قد إيه — فاللي عايز نسخة سريعة يتفرّج بيها كان
   لازم يستنى التصدير الكامل.

   الوقت المقيس: ريل ٣٠ث (٩٠٠ فريم) بياخد ~١٩٠ ثانية، يعني
   ~٠.٢١ ثانية للفريم. التقدير من الرقم ده. */
const EXRATE = 0.21;

function exEst(fps) {
  if (!DOC) return '';
  const secs = +DOC.duration || 0;
  // فتح كروم وتجهيز البروكسي ثابت تقريبا مهما كان الطول،
  // فمن غيره تقدير ريل ٣ ثواني بيطلع غلط بأضعاف
  const est = 18 + secs * fps * EXRATE;
  const t = est < 90 ? `${Math.round(est / 5) * 5} ثانية`
          : `${Math.round(est / 60)} دقيقة`;
  return `هياخد لحد ${t} تقريبا، لـ${secs.toFixed(0)} ثانية فيديو ` +
    `بـ${fps} فريم/ث.`;
}

function exFps() {
  const on = document.querySelector('#exQ .nw.on');
  return on ? +on.dataset.fps : (DOC ? DOC.fps : 30);
}

function exDraw() {
  const est = $('#exEst');
  if (est) est.textContent = exEst(exFps());
}

function exOpen() {
  if (!DOC) return toast('افتح مشروع الأول.');
  /* الفحص قبل اللوحة مش بعدها: المشروع الفاضي كان بيفتح لوحة
     بتقول «المتوقّع ٢٠ ثانية»، والشغل بيبدأ فعلا وبعدين يقع —
     يعني وعد بحاجة مستحيلة وتقدير لفيديو مالوش وجود. */
  const su = docSum();
  if (su && (su.clips === 0 || su.dur <= 0)) {
    toast('المشروع لسه فاضي — مفيش حاجة تتصدر. ضيف لقطة أو صورة ' +
          'على تراك اللقطات الأول (زرار «+ ضيف ملف»).', 7000);
    const add = $('#addMedia');
    if (add) { add.classList.add('pulse'); setTimeout(() => add.classList.remove('pulse'), 2400); }
    return;
  }
  const ov = $('#exOv');
  if (!ov) return exStart({});          // الصفحة قديمة — نفس اللي كان
  $('#exWhat').textContent =
    `بيصدر «${DOC.name}» — ${(+DOC.duration || 0).toFixed(1)}ث · ${DOC.w}×${DOC.h}.`;
  $('#exName').value = DOC.name + '.mp4';
  $('#exWhere').textContent = 'بيتحفظ في edits/ جنب المشروع.';
  // الافتراضي هو معدّل المستند لو موجود في الليستة
  const want = String(DOC.fps || 30);
  const all = [...document.querySelectorAll('#exQ .nw')];
  const hit = all.find(b => b.dataset.fps === want) || all[0];
  all.forEach(b => b.classList.toggle('on', b === hit));
  exDraw();
  ov.hidden = false;
  $('#exName').focus();
}

function exClose() { const o = $('#exOv'); if (o) o.hidden = true; }

async function exStart(opts) {
  if (!DOC) return toast('افتح مشروع الأول.');
  try {
    const body = {name: DOC.name};
    if (opts.fps) body.fps = opts.fps;
    if (opts.file) body.file = opts.file;
    const j = await api('/api/render-edit', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
    exClose();
    if (window.watchJob) window.watchJob(j.id, 'edit', 'بيصدر الفيديو…');
    else toast('التصدير بدأ.');
  } catch (e) {
    toast('التصدير مابدأش: ' + e.message, 6000);
  }
}

function bindExport() {
  const r = $('#renderEdit');
  if (r) r.onclick = exOpen;
  const x = $('#exX'), cl = $('#exCancel'), go = $('#exGo');
  if (x) x.onclick = exClose;
  if (cl) cl.onclick = exClose;
  if (go) go.onclick = () =>
    exStart({fps: exFps(), file: ($('#exName') || {}).value || ''});
  document.querySelectorAll('#exQ .nw').forEach(b => b.onclick = () => {
    document.querySelectorAll('#exQ .nw')
      .forEach(y => y.classList.toggle('on', y === b));
    exDraw();
  });
  const nm = $('#exName');
  if (nm) nm.onkeydown = e => {
    if (e.key === 'Enter') {
      e.preventDefault();
      exStart({fps: exFps(), file: nm.value});
    }
  };
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    const ov = $('#exOv');
    if (ov && !ov.hidden) { e.stopPropagation(); exClose(); }
  }, true);
}

/* الحفظات ورا بعض مش فوق بعض: لو واحدة أخدت أكتر من مهلة الانتظار،
   التانية كانت بتطلع بنفس الـ`rev` والسيرفر بيرفضها كتعارض. */
let SAVE_Q = Promise.resolve();
function saveNow() { return SAVE_Q = SAVE_Q.then(saveNow0); }
async function saveNow0() {
  clearTimeout(SAVE_T);
  {
    try {
      pushUndo();
      const clean = stripDoc(DOC);
      clean.rev = REV;
      const r = await api('/api/edit', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({doc: clean})});
      REV = DOC.rev = r.rev;
      DOC.duration = r.duration;
      $('#edState').textContent = 'اتحفظ ✓';
      sumNow();                      // «٠ث · ٠ كليب» في القايمة
      // الحفظ تلقائي، فما ينفعش ننبّه كل مرة — بننبّه لما
      // التنبيه نفسه يتغيّر بس.
      const notes = (r.notes || []).join('\n');
      if (notes && notes !== NOTES) toast('⚠ ' + (r.notes[0] || ''), 7000);
      NOTES = notes;
      reloadEngine();
    } catch (e) {
      $('#edState').textContent = '⚠ مااتحفظش';
      if (e.code === 409) {
        conflictBar(e.rev);
      } else {
        toast('التعديل مااتحفظش: ' + e.message, 5000);
      }
    }
  }
}

/* الملف اتغيّر من برّه — سكربت، نافذة تانية، أو أداة شغّالة على
   نفس المستند.

   كان بيعمل `openDoc` على طول: يعني **شغلك يتمسح** وانت ماقلتش
   حاجة، والاختيار والمؤشر يرجعوا صفر. ولو السبب سكربت عدّل الملف
   (نقل مسارات مثلا) الحلقة بتتكرّر وانت مش فاهم. شغلك لسه في
   الذاكرة — القرار قرارك. */
function conflictBar(diskRev) {
  if ($('#cflx')) return;                     // واحدة بس
  const b = document.createElement('div');
  b.id = 'cflx';
  b.innerHTML = `<span>الملف اتغير من بره النافذة دي
      (سكربت أو نافذة تانية). <b>شغلك لسه هنا.</b></span>
    <button type="button" class="go" id="cflKeep">اكتب شغلي فوقه</button>
    <button type="button" class="mini" id="cflDrop">افتح اللي على الديسك</button>`;
  $('#v-edit').appendChild(b);
  $('#cflKeep').onclick = () => {
    // رقم الديسك هو اللي بيخلّي الحفظ يعدّي
    if (diskRev !== undefined) REV = diskRev;
    b.remove();
    saveNow();
  };
  $('#cflDrop').onclick = () => { b.remove(); openDoc(DOC.name); };
}

/* تغيير رقم أو اختيار على كليب واحد — بنبعته للمحرّك على طول
   بدل ما نعيد تحميل الميديا كلها، عشان السلايدر يتحرّك مع إيدك */
/* اسم الكليب اللي بيتكتب على التايم لاين. الكلام بيتحط وقت
   الرسم بس، فتغيير نص كابشن مكانش بيبان في المسار غير بعد
   إعادة رسم كاملة — المستخدم بيكتب «اختبار فيديو واي ٢٠٢٧»
   والمقطع فاضل مكتوب عليه «نص جديد». `draw()` كاملة هنا بتضيّع
   التركيز من الخانة اللي بيكتب فيها، فبنكتب العقدة لوحدها. */
function relabel(c, tr) {
  const el = document.querySelector(`.clip[data-clip="${c.id}"] .lab`);
  if (!el) return;
  const lab = tr.kind === 'text' ? (c.text || '').split('\n')[0]
    : tr.kind === 'sticker' ? (c.emoji || (c.src || '').split(/[\\/]/).pop() || c.id)
    : (c.src || c.id).split(/[\\/]/).pop();
  el.textContent = lab;
}

function patchClip(c) {
  if (!FRAME || !READY) return;
  FRAME.contentWindow.postMessage(
    {vw: 'patch', id: c.id, clip: JSON.parse(JSON.stringify(c))}, '*');
}

/* التراجع والتكرار واللصق بيرجّعوا كليبات من غير `_url`، فالمحرّك كان
   بيطلب المسار الخام وياخد ٤٠٤ والمعاينة تسودّ. */
const URLS = new Map();
function reloadEngine() {
  if (!FRAME || !DOC) return;
  for (const {c} of clipsAll()) {
    if (!c.src) continue;
    if (c._url) URLS.set(c.src, c._url);
    else c._url = URLS.get(c.src) || fileUrl(c.src);
  }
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
    SELC = hit.c.id; draw(); inspect(); seekInto(hit.c);
    if (window.vwShowInsp) window.vwShowInsp();
    const mode = e.target.classList.contains('h')
      ? (e.target.classList.contains('start') ? 'trimL' : 'trimR') : 'move';
    drag = {mode, hit, x0: e.clientX, t0: hit.c.t, d0: hit.c.dur,
            in0: hit.c.in || 0, lim: limits(hit.tr, hit.c)};
    tl.setPointerCapture(e.pointerId);
    e.preventDefault();
  });

  tl.addEventListener('pointermove', e => {
    if (!drag) return;
    if (drag.mode === 'head') return moveHead(e);
    const dt = -(e.clientX - drag.x0) / PPS;        // اتجاه عكسي — الواجهة RTL
    const c = drag.hit.c;
    const pts = e.altKey ? [] : snapPoints(c.id);   // Alt بيوقّف الالتصاق
    const [lo, hi] = drag.lim;
    const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

    if (drag.mode === 'move') {
      const want = clamp(drag.t0 + dt, lo, hi - drag.d0);
      const a = magnet(want, pts), b = magnet(want + c.dur, pts) - c.dur;
      const pick = Math.abs(a - want) <= Math.abs(b - want) ? a : b;
      c.t = snap(clamp(pick, lo, hi - drag.d0));
    } else if (drag.mode === 'trimR') {
      const want = clamp(c.t + Math.max(0.1, drag.d0 + dt), c.t + 0.1, hi);
      c.dur = snap(clamp(magnet(want, pts), c.t + 0.1, hi) - c.t);
    } else {
      const want = clamp(drag.t0 + dt, lo, drag.t0 + drag.d0 - 0.1);
      c.t = snap(clamp(magnet(want, pts), lo, drag.t0 + drag.d0 - 0.1));
      c.dur = snap(drag.t0 + drag.d0 - c.t);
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

// ------------------------------------------------------- السحب والإفلات
/* المتصفح مابيديش مسار الملف المسحوب — بايتاته بس. فبنرفعه للسيرفر
   في _drops/ وبنستعمل المسار اللي راجع. ده كمان بيخلي اللي داخل من
   الشبكة يقدر يضيف ملفاته. */
/* بيحط ملف (بعد ما نعرف نوعه وطوله) على التراك المناسب */
function addInfo(info, trackId, at) {
  const want = info.kind === 'audio' ? 'audio' : 'video';
  let tr = trackId && DOC.tracks.find(t => t.id === trackId);
  if (!tr || (tr.kind !== want && tr.kind !== 'sticker'))
    tr = DOC.tracks.find(t => t.kind === want);
  if (!tr) {
    tr = {id: (want === 'audio' ? 'A' : 'V') +
              (DOC.tracks.filter(t => t.kind === want).length + 1),
          kind: want, name: want === 'audio' ? 'صوت' : 'لقطات', clips: []};
    DOC.tracks.push(tr);
  }
  const id = tr.id.toLowerCase() + '_' + Math.random().toString(36).slice(2, 6);
  const c = {id, src: info.src, _url: fileUrl(info.src),
             t: snap(Math.max(0, at)), dur: snap(info.dur || 4)};
  if (tr.kind === 'sticker') {
    Object.assign(c, {x: .5, y: .5, size: 320, rot: 0, dur: 2});
  } else if (tr.kind === 'video') {
    c.srcW = info.srcW || DOC.w; c.srcH = info.srcH || DOC.h;
    c.fit = 'cover'; c.trans = 'fade'; c.transIn = 0.22;
    if (info.kind === 'video') c.in = 0;
  } else {
    c.gain = 1; c.in = 0;
  }
  const clash = tr.clips.find(x => c.t < x.t + x.dur && x.t < c.t + c.dur);
  if (clash) c.t = snap(Math.max(...tr.clips.map(x => x.t + x.dur)));
  tr.clips.push(c);
  SELC = c.id;
  draw(); inspect(); queueSave();
  return c;
}

/* الجسر للوحة المواد: اللوحة في `app.js` برّه الـIIFE، فمابتشوفش
   `DOC` ولا `T` ولا `addInfo`. بدل ما ننقل اللوحة أو نكرّر الكود،
   بنطلّع دالة واحدة على `window`. */
window.tlAddPath = async function (path, fresh) {
  if (!DOC) return toast('افتح مستند مونتاج الأول.');
  let info;
  try {
    info = await api('/api/probe?src=' + encodeURIComponent(path));
  } catch (e) { return toast(e.message, 4000); }
  if (info.error) return toast(info.error, 5000);
  let tid = null;
  if (fresh) {
    // تراك جديد من نوع الملف، والكليب بينزل فيه هو — مش في الأول
    const kind = info.kind === 'audio' ? 'audio' : 'video';
    addTrack(kind);
    tid = DOC.tracks[DOC.tracks.length - 1].id;
  }
  const c = addInfo(info, tid, T);
  seek(c.t);
  toast(`اتضاف عند ${c.t.toFixed(1)}ث`);
};

/* زرار «ضيف ملف»: نافذة اختيار عادية، والأداة بتحط الملف في مكانه */
async function addMediaAuto() {
  let path;
  try {
    path = (await api('/api/pick?kind=media')).path;
  } catch (e) {
    if (e.code !== 403) throw e;
    path = prompt('مسار الملف على جهاز السيرفر:', '');
  }
  if (!path) return;
  const info = await api('/api/probe?src=' + encodeURIComponent(path));
  if (info.error) return toast(info.error, 5000);
  if (!DOC) { await newDoc(info.src); return toast('مشروع جديد بالملف ده.'); }
  const c = addInfo(info, null, T);
  seek(c.t);
  toast(`اتضاف عند ${c.t.toFixed(1)}ث — اسحبه لمكانه`);
}

function uploadFile(file) {
  return new Promise((res, rej) => {
    const x = new XMLHttpRequest();
    x.open('PUT', '/api/upload?name=' + encodeURIComponent(file.name));
    x.onload = () => {
      const j = JSON.parse(x.responseText || '{}');
      x.status === 200 && !j.error ? res(j)
                                   : rej(new Error(j.error || x.statusText));
    };
    x.onerror = () => rej(new Error('الرفع فشل'));
    x.upload.onprogress = e => e.lengthComputable &&
      toast(`${file.name} — ${Math.round(e.loaded / e.total * 100)}%`, 1200);
    x.send(file);
  });
}

async function dropFile(file, trackId, at) {
  return addInfo(await uploadFile(file), trackId, at);
}

// ------------------------------------------------------- ملفات المشروع
async function openBin() {
  $('#binOv').hidden = false;
  const box = $('#binList');
  box.innerHTML = '<div class="empty">بيحمل…</div>';
  let list;
  try { list = await api('/api/bin'); }
  catch (e) { box.innerHTML = '<div class="empty">ما عرفتش أقرا الملفات.</div>'; return; }
  if (!list.length) {
    box.innerHTML = '<div class="empty">مفيش ملفات لسه — اضغط «ارفع ملفات».</div>';
    return;
  }
  const icon = {video: '🎬', audio: '🔊', image: '🖼'};
  box.innerHTML = list.map((f, i) => `
    <div class="binrow">
      <span>${icon[f.kind] || '📄'}</span>
      <span class="nm" title="${f.src}">${f.name}</span>
      <span class="tag">${f.where}</span>
      <span class="sz">${f.mb} م</span>
      <button type="button" class="mini" data-bin="${i}">ضيف</button>
    </div>`).join('');
  box.querySelectorAll('[data-bin]').forEach(b => b.onclick = async () => {
    const f = list[+b.dataset.bin];
    try {
      const info = await api('/api/probe?src=' + encodeURIComponent(f.src));
      if (info.error) return toast(info.error, 5000);
      if (!DOC) {
        await newDoc(info.src);
        $('#binOv').hidden = true;
        return toast(`مشروع جديد فيه ${f.name}`);
      }
      const c = addInfo(info, null, T);
      $('#binOv').hidden = true;
      seek(c.t);
      toast(`${f.name} اتضاف عند ${c.t.toFixed(1)}ث`);
    } catch (e) { toast('ما اتضافش: ' + e.message, 6000); }
  });
}

function bindBin() {
  const btn = $('#binBtn');
  if (!btn) return;
  btn.onclick = () => openBin();
  $('#binClose').onclick = () => { $('#binOv').hidden = true; };
  $('#binOv').onclick = e => { if (e.target.id === 'binOv') $('#binOv').hidden = true; };
  $('#binUpload').onclick = () => $('#binFiles').click();
  $('#binFiles').onchange = async e => {
    const files = [...e.target.files];
    e.target.value = '';
    for (const f of files) {
      try { await uploadFile(f); toast('اترفع: ' + f.name); }
      catch (err) { toast('ما اترفعش ' + f.name + ': ' + err.message, 6000); }
    }
    openBin();
  };
}

function bindDrop() {
  const tl = $('#tl');
  const zone = $('#v-edit');          // الشاشة كلها، مش الشريط بس
  const show = on => zone.classList.toggle('dropping', on);

  zone.addEventListener('dragover', e => {
    if (!e.dataTransfer || ![...e.dataTransfer.types].includes('Files')) return;
    e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; show(true);
  });
  zone.addEventListener('dragleave', e => {
    if (!zone.contains(e.relatedTarget)) show(false);
  });
  zone.addEventListener('drop', async e => {
    e.preventDefault(); show(false);
    const files = [...(e.dataTransfer.files || [])];
    if (!files.length) return;
    if (!DOC) {
      try {
        toast('بيرفع ' + files[0].name + '…', 60000);
        const info = await uploadFile(files[0]);
        await newDoc(info.src);
        toast('مشروع جديد فيه ' + files[0].name);
        files.shift();
      } catch (err) { return toast('ما اتعملش: ' + err.message, 6000); }
      if (!files.length) return;
    }

    const lane = e.target.closest('.tl-lane');
    const trackId = lane && lane.dataset.track;
    // وقع على الشريط؟ ياخد مكانه بالظبط. وقع في أي مكان تاني؟ عند المؤشر.
    let at = T;
    if (lane) {
      const r = lane.getBoundingClientRect();
      at = snap(Math.max(0, (r.right - e.clientX) / PPS));     // الواجهة RTL
    }

    for (const f of files) {
      try {
        toast('بيرفع ' + f.name + '…', 60000);
        const c = await dropFile(f, trackId, at);
        at = c.t + c.dur;
        draw(); inspect(); queueSave();
        toast('اتضاف: ' + f.name);
      } catch (err) {
        toast('ما اتضافش ' + f.name + ': ' + err.message, 6000);
      }
    }
  });
}

// ------------------------------------------------------- مين معانا
function whoAmI() {
  let n = localStorage.getItem('vw.who');
  if (!n) {
    n = (prompt('اسمك إيه؟ (عشان التيم يعرف مين فاتح المونتاج)', '') || '').trim();
    if (n) localStorage.setItem('vw.who', n);
  }
  return n || 'حد';
}

async function beat() {
  if (!DOC) return;
  try {
    const r = await api('/api/who', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name: whoAmI(), doc: DOC.name})});
    const el = $('#edWho');
    if (el) el.textContent = r.others.length
      ? '👥 ' + r.others.join(' · ') +
        (r.others.length > 1 ? ' فاتحين ' : ' فاتح ') + 'نفس المونتاج'
      : '';
  } catch (e) { /* مش مهم لو فشل */ }
}

/* عزل الشخص من لقطة ← تراك جديد فوقها فيه الشخص بس.
   الأصلية ما بتتلمسش، فلو الناتج مش عاجبك امسح التراك وخلاص. */
/* تمويه الخلفية: بنعزل الشخص فوق، وبنموّه اللقطة الأصلية تحته.
   النتيجة أقرب حاجة لعدسة فاتحة — وده اللي بيفرق في الشكل. */
async function blurBehind(c, tr) {
  if (!c.src) return toast('اللقطة دي مالهاش ملف.', 5000);
  const secs = Math.round(c.dur);
  if (!confirm(`هعزل الشخص من ${secs} ثانية وأموه الخلفية وراه.\n` +
               `بياخد حوالي ${Math.max(10, secs * 8)} ثانية.`)) return;
  try {
    const j = await api('/api/cutout', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({src: c.src, start: +c.in || 0, dur: c.dur})});
    CUT_FOR = {t: c.t, dur: c.dur, after: tr.id, blur: c.id};
    if (window.watchJob) window.watchJob(j.id, 'cutout', 'بيعزل ويموه…');
  } catch (e) { toast('ما بدأش: ' + e.message, 6000); }
}

/* فصل الشخص عن الخلفية: نسخة فوق فيها الشخص معزول، والأصلية تحت
   بتبقى خلفية. ده اللي بيخلي التدريج يشتغل على الاتنين كل واحد
   لوحده — تغمّق الخلفية والشخص يفضل مولّع. */
async function splitPerson(c, tr) {
  if (!c.src) return toast('اللقطة دي مالهاش ملف.', 5000);
  const secs = Math.round(c.dur);
  if (!confirm(`هفصل الشخص عن الخلفية في ${secs} ثانية.\n` +
               `بياخد حوالي ${Math.max(10, secs * 8)} ثانية.\n\n` +
               `بعدها هتلاقي تراكين: الشخص فوق والخلفية تحت، ` +
               `وكل واحد ليه تدريج لوحده.`)) return;
  try {
    const j = await api('/api/cutout', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({src: c.src, start: +c.in || 0, dur: c.dur})});
    CUT_FOR = {t: c.t, dur: c.dur, after: tr.id, split: c.id};
    if (window.watchJob) window.watchJob(j.id, 'cutout', 'بيفصل الشخص…');
  } catch (e) { toast('ما بدأش: ' + e.message, 6000); }
}

async function cutoutClip(c, tr) {
  if (!c.src) return toast('اللقطة دي مالهاش ملف.', 5000);
  const secs = Math.round(c.dur);
  if (!confirm(`هعزل الشخص من ${secs} ثانية — بياخد حوالي ` +
               `${Math.max(10, Math.round(secs / 3 * 10))} ثانية.\n` +
               `اللقطة الأصلية هتفضل زي ما هي، والمعزول هينزل على تراك فوقها.`))
    return;
  try {
    const j = await api('/api/cutout', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({src: c.src, start: +c.in || 0, dur: c.dur})});
    CUT_FOR = {t: c.t, dur: c.dur, after: tr.id};
    if (window.watchJob) window.watchJob(j.id, 'cutout', 'بيعزل الشخص…');
  } catch (e) { toast('ما بدأش: ' + e.message, 6000); }
}

let CUT_FOR = null;
let BOX = null;              // x,y,w,h بالكسور — العنصر اللي المستخدم حدده


/* ---------------------------------------------- التحكّم المباشر
   سحب وتحجيم على المعاينة نفسها بدل كتابة أرقام.

   كل نوع وخصائصه — مفيش شكل موحّد في المستند فمفيش فايدة من
   تظاهر إن فيه:
     خلفية (فيديو/صورة) : السحب ← panX/panY · الركن ← zoom
     ملصق               : السحب ← x/y (كسور) · الركن ← size · دوران
     نص                 : السحب ← y بس (عرضه الكادر كله) ·
                          الركن ← size (حجم الخط) · الجنب ← x (الهامش)
   الأرقام في الإنسبكتور هي نفسها — ده مجرّد طريقة تانية تكتبها. */

let GRAB = null;        // السحب الشغّال
let BOXES = [];         // آخر مقاسات جات من المحرّك

function stageK() {
  const w = $('#stageWrap');
  return DOC ? (w.clientWidth / DOC.w) : 1;
}

function readBoxes() {
  if (!FRAME || !READY || !FRAME.contentWindow.VW) return [];
  try { BOXES = FRAME.contentWindow.VW.boxes() || []; }
  catch (e) { BOXES = []; }
  return BOXES;
}

/* بيرسم البوكس حوالين المختار. بيتنادى بعد أي تغيير. */
function drawGrab() {
  const box = $('#grabBox');
  if (!box) return;
  if (!DOC || !SELC || EDIT) { box.hidden = true; return; }
  const b = readBoxes().find(x => x.id === SELC);
  if (!b) { box.hidden = true; return; }
  const k = stageK();
  box.hidden = false;

  box.style.left   = (b.x * k) + 'px';
  box.style.top    = (b.y * k) + 'px';
  box.style.width  = (b.w * k) + 'px';
  box.style.height = (b.h * k) + 'px';
  box.style.transform = b.rot ? `rotate(${b.rot}deg)` : '';

  /* المقابض ١٢px ثابتة ونصّها جوّه الصندوق. على معاينة صغيرة
     (١٣٥px عرض في نافذة ٨٨٦) الصندوق نفسه بيبقى ٤٠px، فالمقابض
     بتغطّي الكلام اللي المفروض تشوفه وانت بتظبّطه. بتصغّر مع
     الصندوق، وبتخرج برّه خالص لما يبقى ضيّق. */
  const w = b.w * k, h = b.h * k;
  const hs = Math.max(7, Math.min(12, Math.round(Math.min(w, h) / 5)));
  const tiny = Math.min(w, h) < 46;
  box.style.setProperty('--hs', hs + 'px');
  box.style.setProperty('--ho', (tiny ? hs + 2 : hs / 2) + 'px');
  box.classList.toggle('tiny', tiny);
}

function clipById(id) {
  for (const {c, tr} of clipsAll()) if (c.id === id) return {c, tr};
  return null;
}

/* أصغر عنصر تحت الماوس — عشان النص اللي فوق الخلفية يتاخد هو
   مش الخلفية اللي ملية الكادر */
function hit(sx, sy) {
  const inside = readBoxes().filter(b =>
    sx >= b.x && sx <= b.x + b.w && sy >= b.y && sy <= b.y + b.h);
  if (!inside.length) return null;
  inside.sort((a, b) => (a.w * a.h) - (b.w * b.h));
  return inside[0];
}

function bindGrab() {
  const lay = $('#grab'), box = $('#grabBox');
  if (!lay) return;

  // إحداثيات الكادر (١٠٨٠×١٩٢٠) من حدث الماوس
  const at = e => {
    const r = lay.getBoundingClientRect();
    const k = stageK();
    return [(e.clientX - r.left) / k, (e.clientY - r.top) / k];
  };

  const start = (e, handle) => {
    const [sx, sy] = at(e);
    let id = SELC;
    if (!handle) {
      const b = hit(sx, sy);
      if (!b) { SELC = null; draw(); inspect(); drawGrab(); return; }
      id = b.id;
    }
    const got = clipById(id);
    if (!got) return;
    if (id !== SELC) { SELC = id; draw(); inspect(); drawGrab(); }
    // الاختيار بيعيد بناء اللوحة، واللوحة بتغيّر عرض المعاينة.
    // لو قسنا البداية قبل كده، أول سحبة بتنطّ. بنقيسها تاني
    // دلوقتي — قراية الـrect بتجبر المتصفح يحسب المقاس الجديد.
    const [ax2, ay2] = at(e);
    const b = BOXES.find(x => x.id === id);
    GRAB = {id, handle, sx: ax2, sy: ay2, c: got.c,
            kind: b ? b.kind : 'video',
            b0: b ? {...b} : null,
            o: JSON.parse(JSON.stringify(got.c)), moved: false};
    const [ux, uy] = unrot(GRAB, ax2, ay2);
    GRAB.sx = ux; GRAB.sy = uy;

    /* لقطة فيها حركة كاميرا: المحرّك بيقرا الكادر من الحركة
       ويتجاهل zoom/panX/panY خالص. يعني السحب كان بيكتب في
       أرقام ميتة والصورة ما بتتحركش — من غير أي رسالة.
       القص والدوران مالهمش علاقة بالحركة فبيفضلوا شغّالين. */
    lay.setPointerCapture(e.pointerId);
    e.preventDefault();
  };

  lay.addEventListener('pointerdown', e => {
    if (e.target.id === 'grabEdit') return;   // بيكتب
    const h = e.target.dataset ? e.target.dataset.h : null;
    if (EDIT) endEdit();
    start(e, h || null);
  });

  lay.addEventListener('pointermove', e => {
    if (!GRAB) return;
    const [sx, sy] = at(e);
    // العنصر ممكن يكون مدوّر، والمقابض بتلفّ معاه. بنفكّ الدوران
    // عن حركة الماوس عشان «اسحب لليمين» تفضل يمين الصندوق نفسه.
    const [x, y] = unrot(GRAB, sx, sy);
    const dx = x - GRAB.sx, dy = y - GRAB.sy;
    if (!GRAB.moved && Math.abs(dx) < 2 && Math.abs(dy) < 2) return;
    if (!GRAB.moved) {
      GRAB.moved = true;
      pushUndo();
      // التجهيز هنا مش وقت الضغطة: الضغطة لوحدها اختيار، وما
      // ينفعش نغيّر حركة الكاميرا لمجرّد إنه بصّ على اللقطة
      const mv = !GRAB.handle || GRAB.handle.length === 2;
      if (GRAB.kind === 'video' && mv) {
        GRAB.note = armCam(GRAB.c);
        if (!GRAB) return;
      }
    }
    apply(GRAB, dx, dy, x, y);
    patchClip(GRAB.c);
    drawGrab();
  });

  const end = () => {
    if (!GRAB) return;
    if (GRAB.moved) {
      if (GRAB.note) toast(GRAB.note, 7000);
      inspect(); queueSave();
    }
    GRAB = null;
  };
  lay.addEventListener('pointerup', end);
  lay.addEventListener('pointercancel', end);
}


/* ------------------------------------- الكتابة في مكانها على الكادر
   دبل كليك على نص = اكتبه هنا على طول، زي أي محرّر.

   الخانة بتتحط فوق صندوق النص بالظبط وبتاخد اصطفافه، بس حجم
   خطها مش حجم خط الريل: المعاينة ساعات بتبقى ١٥٠ بكسل عرض،
   فخط ٧٦ بيطلع ١٠ بكسل ومش هينقرا. فيه حد أدنى. */
let EDIT = null;        // {c, tr} اللي بنكتبه دلوقتي

function placeEdit(b) {
  const ta = $('#grabEdit'), k = stageK();
  const c = EDIT.c;
  ta.style.left   = (b.x * k) + 'px';
  ta.style.top    = (b.y * k) + 'px';
  ta.style.width  = (b.w * k) + 'px';
  ta.style.height = Math.max(26, b.h * k) + 'px';
  ta.style.fontSize = Math.max(12, (+c.size || 76) * k) + 'px';
  ta.style.textAlign = c.align || 'center';
  ta.style.fontWeight = c.weight || 700;
}

function startEdit(id) {
  const got = clipById(id);
  if (!got || got.tr.kind !== 'text') return false;
  const b = readBoxes().find(x => x.id === id);
  if (!b) return false;
  endEdit();                       // واحدة في المرة
  EDIT = {c: got.c, tr: got.tr, before: got.c.text || ''};
  const ta = $('#grabEdit');
  ta.value = got.c.text || '';
  ta.hidden = false;
  placeEdit(b);
  $('#grabBox').hidden = true;     // المقابض بتزحم الخانة
  ta.focus();
  ta.select();
  toast('اكتب على طول · Esc تخلص · Ctrl+Z يرجع', 4000);
  return true;
}

function endEdit() {
  if (!EDIT) return;
  const {c, before} = EDIT;
  const ta = $('#grabEdit');
  ta.hidden = true;
  EDIT = null;
  if ((c.text || '') !== before) { inspect(); queueSave(); }
  drawGrab();
}

function bindEdit() {
  const lay = $('#grab'), ta = $('#grabEdit');
  if (!lay || !ta) return;

  lay.addEventListener('dblclick', e => {
    if (e.target === ta) return;
    const r = lay.getBoundingClientRect(), k = stageK();
    const b = hit((e.clientX - r.left) / k, (e.clientY - r.top) / k);
    if (!b || b.kind !== 'text') return;
    e.preventDefault();
    if (b.id !== SELC) { SELC = b.id; draw(); inspect(); }
    startEdit(b.id);
  });

  ta.addEventListener('input', () => {
    if (!EDIT) return;
    // أول حرف بس بيدفع تراجع — مش كل ضغطة زرار
    if (!EDIT.pushed) { EDIT.pushed = true; pushUndo(); }
    EDIT.c.text = ta.value;
    patchClip(EDIT.c);
    relabel(EDIT.c, EDIT.tr);
    // الصندوق بيكبر ويصغر مع الكلام
    const b = readBoxes().find(x => x.id === EDIT.c.id);
    if (b) placeEdit(b);
  });

  ta.addEventListener('keydown', e => {
    if (e.key === 'Escape') { e.preventDefault(); endEdit(); }
    e.stopPropagation();           // مسطرة ومسافة وDelete للكتابة
  });

  ta.addEventListener('blur', endEdit);
}

/* بيجهّز اللقطة للسحب.

   اللقطة اللي فيها حركة كاميرا، المحرّك بيرسم كادرها من الحركة
   ويتجاهل zoom/panX/panY. فالسحب لازم يكتب في نقطة الحركة.
   وبدل ما نوقف المستخدم برسالة، بنجهّز له:

     حركة قديمة (cam)      ← بنحوّلها (التحويل مظبوط رياضيا
                             فالشكل ما بيتغيّرش ولا بكسل)
     مفيش نقطة عند المؤشر  ← بنعمل واحدة بنفس الكادر الظاهر
                             بالظبط، فمفيش نطّة

   الاتنين بيترجّعوا كرسالة تتقال بعد ما يسيب الماوس، و Ctrl+Z
   بيرجّع كل حاجة — السحب بيدفع التراجع قبل ما ينادي عليها. */
function armCam(c) {
  if (!GRAB) return null;
  const notes = [];

  if (c.cam && !(c.camk && c.camk.length)) {
    let k = null;
    try { k = FRAME.contentWindow.VW.camkFromLegacy(c.id); } catch (e) {}
    if (k && k.length) {
      c.camk = k;
      delete c.cam;
      notes.push(`حولت حركة الكاميرا القديمة (${k.length} نقطة)`);
    }
  }

  if (!(c.camk && c.camk.length)) return null;   // مفيش حركة أصلا

  let kf = kfHere(c);
  if (!kf) {
    const lt = +(T - c.t).toFixed(3);
    if (lt < -0.001 || lt > c.dur + 0.001) {
      GRAB = null;
      toast('حط المؤشر جوه اللقطة الأول.', 5000);
      return null;
    }
    let at = null;
    try { at = FRAME.contentWindow.VW.camkAt(c.id, Math.max(0, lt)); }
    catch (e) {}
    if (!at) {
      GRAB = null;
      toast('مش قادر أعمل نقطة حركة هنا.', 5000);
      return null;
    }
    at.t = Math.max(0, lt);
    c.camk.push(at);
    c.camk.sort((a, b) => a.t - b.t);
    kf = c.camk.find(p => p.t === at.t);
    notes.push(`عملت نقطة حركة عند ${at.t.toFixed(2)}ث`);
  }

  GRAB.kf = kf;
  GRAB.kf0 = Object.assign({}, kf);
  return notes.length ? notes.join(' · ') + ' — Ctrl+Z لو مش عايز' : null;
}

/* بيرجّع نقطة الماوس لإطار العنصر قبل ما يتدوّر. الدوران على
   اللاير، فالمقابض بتلفّ معاه — من غير الفك ده سحب المقبض
   الجنبي في لقطة مايلة ٩٠ درجة كان هيقص من فوق مش من الجنب. */
function unrot(g, x, y) {
  const b = g.b0, r = b ? (+b.rot || 0) : 0;
  if (!r) return [x, y];
  const cx = b.x + b.w / 2, cy = b.y + b.h / 2;
  const a = -r * Math.PI / 180, co = Math.cos(a), si = Math.sin(a);
  const px = x - cx, py = y - cy;
  return [cx + px * co - py * si, cy + px * si + py * co];
}

/* الركن المقابل للمقبض — هو اللي بيفضل ثابت وإنت بتحجّم.
   كان بيتحسب من مركز البوكس، وده بيتفجّر في العناصر القصيرة:
   كابشن ارتفاعه ١٥٨ يبقى نص ارتفاعه ٧٩، فأي سحب بسيط يبقى
   نسبته ضخمة. الركن المقابل بيدّي نسبة من مقاس العنصر نفسه. */
/* زاوية الماوس حوالين نص الصندوق، ٠–٣٥٩. بنضيف دوران العنصر
   لأن x,y اترجّعوا لإطاره قبل الدوران. Shift بيثبّت على ١٥. */
function turn(g, x, y) {
  const b = g.b0;
  const cx = b.x + b.w / 2, cy = b.y + b.h / 2;
  let a = Math.atan2(y - cy, x - cx) * 180 / Math.PI + 90 + (+b.rot || 0);
  if (SHIFT) a = Math.round(a / 15) * 15;
  return Math.round((a % 360 + 360) % 360);
}

let SHIFT = false;
addEventListener('keydown', e => { if (e.key === 'Shift') SHIFT = true; });
addEventListener('keyup',   e => { if (e.key === 'Shift') SHIFT = false; });

function anchorOf(b, h) {
  const r = b.x + b.w, bo = b.y + b.h;
  if (h === 'se' || h === 'e' || h === 's') return [b.x, b.y];
  if (h === 'sw' || h === 'w') return [r, b.y];
  if (h === 'ne' || h === 'n') return [b.x, bo];
  return [r, bo];                       // nw
}

/* بيكتب التغيير في الكليب. g.o هي النسخة الأصلية قبل السحب،
   فكل حركة بتتحسب من البداية مش بالتراكم — من غير كده الأخطاء
   الصغيرة بتتجمع والعنصر بيزحف. */
function apply(g, dx, dy, x, y) {
  const c = g.c, o = g.o, h = g.handle;
  // التحجيم محتاج مقاس العنصر وقت ما مسكته. لو المحرّك كان بيعيد
  // التحميل ساعتها مفيش مقاس — ما نحجّمش على الفاضي
  if (h && h !== 'rot' && !g.b0) return;
  const W = DOC.w, H = DOC.h;

  if (g.kind === 'video') {
    // فيه حركة كاميرا؟ يبقى اللي بيتكتب هو نقطة الحركة اللي
    // المؤشر عليها — هي اللي المحرّك بيرسم منها
    const dst = g.kf || c, src = g.kf0 || o;
    if (!h) {
      // النافذة مش الكادر: لقطة بإطار جهاز نافذتها ممكن تبقى
      // ٥٦٥ بكسل بس، فالقسمة على ١٩٢٠ كانت بتخلّي السحب بطيء ٣ مرات
      const win = (g.b0 && g.b0.win) || {w: W, h: H};
      dst.panX = +((+src.panX || 0) + dx / (win.w || W)).toFixed(4);
      dst.panY = +((+src.panY || 0) + dy / (win.h || H)).toFixed(4);
      if (g.kf) { c.panX = dst.panX; c.panY = dst.panY; }
    } else if (h === 'rot') {
      c.rot = turn(g, x, y);
    } else if (h.length === 1) {
      // مقبض جنبي = قص من الناحية دي. المقابل بيفضل مكانه،
      // فالصندوق بيصغر من ناحية واحدة بس زي أي محرّر.
      const cr = Object.assign({l: 0, r: 0, t: 0, b: 0}, o.crop || {});
      if (h === 'w') cr.l = (+cr.l || 0) + dx / W;
      if (h === 'e') cr.r = (+cr.r || 0) - dx / W;
      if (h === 'n') cr.t = (+cr.t || 0) + dy / H;
      if (h === 's') cr.b = (+cr.b || 0) - dy / H;
      for (const k2 of 'lrtb') cr[k2] = +Math.max(0, Math.min(0.9,
        cr[k2] || 0)).toFixed(4);
      if (cr.l + cr.r > 0.9 || cr.t + cr.b > 0.9) return;
      c.crop = cr;
    } else {
      const b = g.b0, [ax, ay] = anchorOf(b, h);
      const w0 = Math.abs(g.sx - ax) || 1;
      const r = Math.abs(x - ax) / w0;
      dst.zoom = +Math.max(0.1, Math.min(8,
        (+src.zoom || 1) * r)).toFixed(3);
      if (g.kf) c.zoom = dst.zoom;
    }
    return;
  }

  if (g.kind === 'sticker') {
    if (!h) {
      c.x = +Math.max(0, Math.min(1, (o.x ?? 0.5) + dx / W)).toFixed(4);
      c.y = +Math.max(0, Math.min(1, (o.y ?? 0.5) + dy / H)).toFixed(4);
    } else if (h === 'rot') {
      c.rot = turn(g, x, y);
    } else {
      const b = g.b0, [ax, ay] = anchorOf(b, h);
      const w0 = Math.abs(g.sx - ax) || 1;
      const r = Math.abs(x - ax) / w0;
      c.size = Math.round(Math.max(24, Math.min(2000,
        (+o.size || 220) * r)));
    }
    return;
  }

  // نص: عرضه الكادر ناقص هامشين، فالحركة الأفقية هي الهامش
  if (!h) {
    const place = o.place || 'bottom';
    const sign = place === 'bottom' ? -1 : 1;
    const base = o.y ?? (place === 'top' ? 220 : place === 'mid' ? 0 : 600);
    c.y = Math.round(base + sign * dy);
  } else if (h === 'rot') {
    c.rot = turn(g, x, y);
  } else if (h === 'w' || h === 'e') {
    const d = (h === 'w') ? dx : -dx;
    c.x = Math.round(Math.max(0, Math.min(W / 2 - 40, (o.x ?? 72) + d)));
  } else {
    // حجم الخط بيحرّك الارتفاع، فالنسبة من الارتفاع
    const b = g.b0, [ax, ay] = anchorOf(b, h);
    const h0 = Math.abs(g.sy - ay) || 1;
    const r = Math.abs(y - ay) / h0;
    c.size = Math.round(Math.max(18, Math.min(400,
      (+o.size || 76) * r)));
  }
}

/* تحديد العنصر بالسحب على المعاينة نفسها */
function bindPick() {
  const wrap = $('#stageWrap'), lay = $('#pickLayer'), box = $('#pickBox');
  if (!lay) return;
  let a = null;
  const at = e => {
    const r = lay.getBoundingClientRect();
    return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height];
  };
  lay.addEventListener('pointerdown', e => {
    a = at(e); box.style.display = 'block';
    lay.setPointerCapture(e.pointerId); e.preventDefault();
  });
  lay.addEventListener('pointermove', e => {
    if (!a) return;
    const b = at(e);
    const x = Math.min(a[0], b[0]), y = Math.min(a[1], b[1]);
    const w = Math.abs(b[0] - a[0]), h = Math.abs(b[1] - a[1]);
    box.style.left = x * 100 + '%';  box.style.top = y * 100 + '%';
    box.style.width = w * 100 + '%'; box.style.height = h * 100 + '%';
  });
  lay.addEventListener('pointerup', e => {
    if (!a) return;
    const b = at(e);
    const x = Math.min(a[0], b[0]), y = Math.min(a[1], b[1]);
    const w = Math.abs(b[0] - a[0]), h = Math.abs(b[1] - a[1]);
    a = null;
    if (w < 0.04 || h < 0.04) { BOX = null; box.style.display = 'none'; }
    else BOX = [x, y, w, h].map(v => v.toFixed(3)).join(',');
    lay.hidden = true; wrap.classList.remove('picking');
    inspect();
    toast(BOX ? 'العنصر اتحدد — اضغط «اعزل العنصر».'
              : 'التحديد اتلغى.', 5000);
  });
}

function pickMode() {
  const lay = $('#pickLayer');
  lay.hidden = false;
  $('#stageWrap').classList.add('picking');
  toast('ارسم مستطيل حوالين العنصر اللي عايز تعزله.', 6000);
}

/* عزل العنصر البارز (أو اللي إنت حدّدته) ← تراك فوق اللقطة */
async function cutobjClip(c, tr) {
  if (!c.src) return toast('اللقطة دي مالهاش ملف.', 5000);
  try {
    const j = await api('/api/cutobj', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({src: c.src, start: +c.in || 0, dur: c.dur,
                            box: BOX, feather: 3})});
    CUT_FOR = {t: c.t, dur: c.dur, after: tr.id};
    if (window.watchJob) window.watchJob(j.id, 'cutout', 'بيعزل العنصر…');
  } catch (e) { toast('ما بدأش: ' + e.message, 6000); }
}

/* بعد ما التوحيد يخلص، المستند على القرص اتغيّر — نفتحه تاني */
window.vwReopen = async function () {
  if (!DOC) return;
  const n = DOC.name;
  DOC = null;
  await openDoc(n);
  toast('اللقطات اتوحدت — بص على الفرق في المعاينة.', 7000);
};

/* الواجهة بتنادي عليها لما شغل العزل يخلص */
window.vwCutoutDone = async function () {
  if (!DOC || !CUT_FOR) return;
  let r;
  try { r = await api('/api/cutout-result'); }
  catch (e) { return toast('العزل ما طلعش ملف: ' + e.message, 6000); }

  const n = DOC.tracks.filter(t => t.kind === 'video').length + 1;
  const tr = {id: 'V' + n, kind: 'video', name: 'معزول ' + n, clips: []};
  // التراك الجديد بعد تراك اللقطة عشان يترسم فوقها
  const at = DOC.tracks.findIndex(t => t.id === CUT_FOR.after);
  DOC.tracks.splice(at < 0 ? DOC.tracks.length : at + 1, 0, tr);

  const isImg = r.kind === 'image';
  const c2 = {
    id: 'cut_' + Math.random().toString(36).slice(2, 6),
    src: r.src, _url: fileUrl(r.src),
    t: CUT_FOR.t, dur: isImg ? CUT_FOR.dur
                             : Math.min(CUT_FOR.dur, r.dur || CUT_FOR.dur),
    srcW: r.srcW, srcH: r.srcH, fit: 'contain', trans: 'fade',
  };
  if (!isImg) c2.in = 0;
  tr.clips.push(c2);
  if (CUT_FOR.split) {
    // الخلفية بتاخد اللوك الداكن، والشخص بيفضل من غير تدريج —
    // فتقدر تغمّق ورا الراجل من غير ما تغمّقه هو.
    const h = findClip(CUT_FOR.split);
    if (h) {
      c2.fit = 'cover';
      // الشخص محمي فوق، فنقدر نضرب على الخلفية أقوى من اللوك
      // العام من غير ما الراجل يضيع.
      const t = mergeLook(h.c.grade, {
        'basic.gamma*': 0.55, 'basic.sat*': 0.6,
        'basic.temp+': -0.18, 'out.white': 0.82});
      if (t) h.c.grade = t; else delete h.c.grade;
      tr.name = 'الشخص';
      const ot = DOC.tracks.find(t => t.id === CUT_FOR.after);
      if (ot) ot.name = 'الخلفية';
    }
  }
  if (CUT_FOR.blur) {
    // اللقطة الأصلية تحت بتتموّه — الشخص فوقها فاضل واضح
    const h = findClip(CUT_FOR.blur);
    if (h) {
      h.c.fx = Object.assign({}, h.c.fx || {}, {blur: 14});
      c2.fit = 'cover';
    }
  }
  const wasSplit = !!CUT_FOR.split;
  CUT_FOR = null;
  draw(); inspect(); reloadEngine(); queueSave();
  toast(wasSplit
    ? 'اتفصل. الخلفية اتغمقت والشخص زي ما هو. اضغط على أي واحد ' +
      'فيهم وظبط التدريج بتاعه لوحده.'
    : 'العزل خلص ونزل فوق اللقطة الأصلية. غير اللقطة اللي تحته ' +
      'عشان تشوف الفرق — دلوقتي هو واقف على خلفيته هو.', 9000);
};

// ------------------------------------------------------- مشروع جديد
/* أي حاجة بتضيفها وانت مش فاتح مشروع بتعمل واحد لوحدها بدل ما توقف. */
async function newDoc(src, name) {
  const j = await api('/api/edit-new', {method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({src: src || null, name: name || null})});
  await refreshList();
  $('#edPick').value = j.name;
  await openDoc(j.name);
  return j.name;
}

async function needDoc() {
  if (DOC) return true;
  toast('عملت لك مشروع مونتاج جديد.', 4000);
  await newDoc();
  return !!DOC;
}

function showStart() {
  const el = $('#edStart');
  if (el) el.hidden = !!DOC;
}

// ------------------------------------------------------- التحميل
/* بيجيب ملاحظات الريل ويرسمها. بيتنادى بعد التحميل وبعد كل حفظ. */
async function loadMarks() {
  const name = $('#edPick') ? $('#edPick').value : '';
  if (!name) { MARKS = []; return; }
  try {
    const r = await fetch('/api/notes?name=' + encodeURIComponent(name)
      + (location.search ? '&' + location.search.slice(1) : ''));
    MARKS = (await r.json()).map(n => ({
      t: +n.t, text: n.text || '',
      url: n.mark ? ('/file?p=' + encodeURIComponent(n.mark)) : ''}));
  } catch (e) { MARKS = []; }
}

window.reloadMarks = async function () { await loadMarks(); draw(); seek(T); };

function bindMarks() {
  document.addEventListener('click', e => {
    const m = e.target.closest && e.target.closest('.tl-ruler .mk');
    if (!m) return;
    e.preventDefault(); e.stopPropagation();
    const t = +m.dataset.t;
    seek(t);
    if (window.openMarkAt)
      window.openMarkAt($('#edPick').value, t, m.dataset.mark || '');
  }, true);
}

async function openDoc(name) {
  if (!name) { DOC = null; draw(); showStart(); return; }
  DOC = await api('/api/edit?name=' + encodeURIComponent(name));
  SELC = null; T = 0;
  REV = DOC.rev || 0;
  UNDO.length = REDO.length = 0;
  SNAP = snapshot();
  localStorage.setItem('vw.edit', name);
  // لوحة المواد بتقرا الاسم من هنا — ونداء من حدث `change` بتاع
  // القايمة بيسبق السطر ده، فكانت بتجيب مواد الريل القديم
  if (window.binOnDoc) window.binOnDoc();
  await loadMarks();
  draw(); inspect();
  if (window.vwFitTl) window.vwFitTl();
  fitStage(); reloadEngine();
  $('#edState').textContent = `${DOC.duration.toFixed(1)}ث`;
  // المستند ممكن يكون اتغيّر على السيرفر («شيل الهوا») — القايمة
  // كانت بتفضل على الطول القديم
  sumNow();
  showStart();
  beat();
}

/* ملخّص المشروع في القايمة (ومعاه كارت الشاشة الأولى).
   القايمة بتتبني من `/api/edits` وقت التحميل بس، فكانت بتفضل
   على «٠.٠ث · ٠ كليب» بعد ما تضيف لقطات وتحفظ — والتصدير جنبها
   بيقول ١١ ثانية. الرقمين من نفس المستند اللي في الذاكرة. */
function docSum() {
  if (!DOC) return null;
  let n = 0;
  for (const tr of DOC.tracks || []) n += (tr.clips || []).length;
  return {dur: +DOC.duration || 0, clips: n,
          tracks: (DOC.tracks || []).length};
}

function sumNow() {
  const su = docSum();
  if (!su) return;
  const sel = $('#edPick');
  const op = sel && [...sel.options].find(o => o.value === DOC.name);
  if (op) op.textContent =
    `${DOC.name} · ${su.dur.toFixed(1)}ث · ${su.clips} كليب`;
  // كارت المشروع في الشاشة الأولى بيقرا من نفس المصدر
  if (window.hmTouch) window.hmTouch(DOC.name, su);
  if (su.tracks !== sumNow.n) {
    sumNow.n = su.tracks;
    if (window.vwFitTl) window.vwFitTl();
  }
}

async function refreshList() {
  const list = await api('/api/edits');
  const sel = $('#edPick');
  sel.innerHTML = '<option value="">— اختار مستند —</option>' +
    list.map(d => `<option value="${d.name}">${d.name} · ${
      d.duration.toFixed(1)}ث · ${d.clips} كليب</option>`).join('');
  const want = localStorage.getItem('vw.edit');
  if (want && list.some(d => d.name === want)) { sel.value = want; await openDoc(want); }
  else if (!DOC && list.length) { sel.value = list[0].name; await openDoc(list[0].name); }
  showStart();
}

let NOTES = '';                    // آخر تنبيهات شفناها

function toast(m, ms = 2600) {
  const t = document.getElementById('toast');
  if (t) { t.textContent = VW_PLAIN(m); t.hidden = false; setTimeout(() => t.hidden = true, ms); }
  else console.warn(m);
}

// ------------------------------------------------------- البداية
window.addEventListener('message', e => {
  if (!e.data) return;
  if (e.data.vw === 'loaded') {
    READY = true; seek(T);
    // الحفظ بيعيد تحميل المحرّك، والمقاسات بتروح معاه —
    // فالبوكس لازم يترسم تاني بعد ما يرجع
    setTimeout(drawGrab, 80);
  }
  if (e.data.vw === 'at') headAt(e.data.t, e.data.playing);
});

window.vwUpload = f => uploadFile(f);

/* صوت + سطوره المفرّغة ← مشروع مونتاج كامل:
   الصوت على A1، وكل سطر كابشن في وقته على T1. */
window.vwFromTranscript = async function (src, lines, name) {
  if (!window._tlDone) window.initTimeline();
  await newDoc(src, name);                 // بيحط الصوت على تراك الصوت
  if (!DOC) throw new Error('ما اتعملش مشروع');
  const tr = DOC.tracks.find(t => t.kind === 'text');
  if (!tr) throw new Error('مفيش تراك كابشنز');
  const sorted = [...lines].sort((a, b) => a.t - b.t);
  sorted.forEach((l, i) => {
    const nxt = sorted[i + 1];
    // الكابشن بيفضل لحد ما اللي بعده يبدأ — من غير تداخل
    const end = nxt ? Math.min(l.t + (l.dur || 3), nxt.t) : l.t + (l.dur || 3);
    tr.clips.push({
      id: 'cap_' + i, t: snap(l.t), dur: snap(Math.max(0.4, end - l.t)),
      text: l.text, place: 'bottom', size: 72, y: 600,
    });
  });
  draw(); inspect(); reloadEngine(); queueSave();
  return DOC.name;
};

/* شاشة «فيديو خام» بتنادي عليها عشان تفتح نفس الفيديو في المونتاج */
window.vwNewEdit = async function (src, name) {
  if (!window._tlDone) window.initTimeline();
  return newDoc(src, name);
};

/* برّه محتاجينها لما المستند يتغيّر على السيرفر (شيل الهوا) */
window.openDoc = openDoc;

/* شاشة المشاريع برّه الـIIFE، فمحتاجة تحدّث منسدلة البار بعد ما
   تعمل مشروع جديد — من غير ما تعمل نسخة تانية من الكود. */
/* ===================================== لوحة واحدة في المرة
   في نافذة قصيرة (٨٨٦×٦٩٤) اللوحتين بيترصّوا تحت بعض، فلوحة
   المواد بتبدأ عند ٨٤٤ في شاشة ٦٩٤ — برّه الكادر خالص. الصفّين
   بيظهروا في الوضع ده بس، والـCSS هي اللي بتقرر إمتى. */
(() => {
  const tabs = document.getElementById('sideTabs');
  const pane = document.getElementById('sidePane');
  if (!tabs || !pane) return;
  const mq = matchMedia('(max-height:780px) and (max-width:1100px)');

  function pick(k) {
    pane.querySelector('.insp-pane').classList.toggle('show', k === 'insp');
    pane.querySelector('.room-pane').classList.toggle('show', k === 'room');
    tabs.querySelectorAll('.stb').forEach(b => {
      const on = b.dataset.sp === k;
      b.classList.toggle('on', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    // المعاينة بتاخد الباقي، فمقاسها بيتغيّر مع التبديل
    if (typeof fitStage === 'function') fitStage();
  }

  function apply() {
    const on = mq.matches;
    tabs.hidden = !on;
    pane.classList.toggle('one', on);
    if (on && !pane.querySelector('.spane.show')) pick('insp');
  }

  tabs.querySelectorAll('.stb').forEach(b =>
    b.onclick = () => pick(b.dataset.sp));
  /* اختيار كليب بيكتب في لوحة الخصائص — لو المواد هي الظاهرة
     المستخدم بيضغط كليب وما يشوفش حاجة بتحصل. */
  window.vwShowInsp = () => { if (mq.matches) pick('insp'); };
  mq.addEventListener('change', apply);
  apply();
})();

window.vwRefreshEdits = refreshList;

window.initTimeline = function () {
  if (window._tlDone) { refreshList(); return; }
  window._tlDone = true;
  FRAME = $('#stageFrame');
  bindLane();
  bindDrop();
  bindBin();
  bindPick();
  bindGrab();
  bindEdit();
  setInterval(beat, 10000);
  $('#edPick').addEventListener('change', e => openDoc(e.target.value));
  $('#playBtn').onclick = playPause;
  $('#addMedia').onclick = () => Promise.resolve(addMediaAuto())
    .catch(e => toast('ما اتضافش: ' + e.message, 6000));
  /* «مشروع جديد» بقى بيسأل الاسم ويبدأ منين. من غير المودال
     (ملف الشاشة ماتحمّلش) بيفضل بيعمل واحد فاضي زي الأول. */
  const mk = () => {
    if (window.vwNewProject) return window.vwNewProject();
    return Promise.resolve(newDoc())
      .then(() => toast('مشروع جديد جاهز — ضيف ملفاتك.'))
      .catch(e => toast('ما اتعملش: ' + e.message, 6000));
  };
  $('#edNew').onclick = mk;
  $('#edDel').onclick = async () => {
    if (!DOC) return;
    const n = DOC.name;
    if (!confirm(`أخبي «${n}»؟ الملف بيفضل على القرص باسم ${n}.deleted.json`))
      return;
    try {
      await api('/api/edit-del', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: n})});
      DOC = null; localStorage.removeItem('vw.edit');
      draw(); inspect(); showStart();
      await refreshList();
      toast(`«${n}» اتخبى`);
    } catch (e) { toast('ما اتخباش: ' + e.message, 6000); }
  };
  if ($('#startNew')) $('#startNew').onclick = mk;
  /* «من ملفات المشروع» محتاج مشروع موجود عشان يحط فيه، فده
     بيعمل واحد فاضي على طول — المودال كان هيفتح والسلة فوقه. */
  if ($('#startBin')) $('#startBin').onclick = async () => {
    if (!DOC) await newDoc();
    openBin();
  };
  $('#addV').onclick = () => DOC && addTrack('video');
  $('#addT').onclick = () => DOC && addTrack('text');
  $('#addA').onclick = () => DOC && addTrack('audio');
  const addS = $('#addS');
  if (addS) addS.onclick = () => DOC && addTrack('sticker');
  $('#tl').addEventListener('click', e => {
    const b = e.target.closest('[data-add]');
    if (!b || !DOC) return;
    const tr = DOC.tracks.find(t => t.id === b.dataset.add);
    const fn = tr.kind === 'text' ? addTextClip
             : tr.kind === 'sticker' ? addSticker : addClip;
    Promise.resolve(fn(tr.id))
      .catch(e => toast('ما اتضافش: ' + e.message, 5000));
  });
  bindMarks();
  $('#zoomIn').onclick  = () => { PPS = Math.min(260, PPS * 1.5); draw(); seek(T); };
  $('#zoomOut').onclick = () => { PPS = Math.max(8, PPS / 1.5); draw(); seek(T); };
  $('#safeT').onchange  = e =>
    FRAME.contentWindow.postMessage({vw: 'safe', on: e.target.checked}, '*');
  bindExport();
  document.addEventListener('keydown', e => {
    if ($('#v-edit').hidden) return;
    const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
    if (typing) return;
    const f = 1 / (DOC ? DOC.fps : 30);
    if (e.key === 'ArrowLeft')  { seek(T + (e.shiftKey ? 1 : f)); e.preventDefault(); }
    if (e.key === 'ArrowRight') { seek(T - (e.shiftKey ? 1 : f)); e.preventDefault(); }
    if (e.key === 'Home') seek(0);
    if (e.key === ' ') { playPause(); e.preventDefault(); }
    const ctrl = e.ctrlKey || e.metaKey;
    if (ctrl && e.key.toLowerCase() === 'z') {
      e.shiftKey ? redo() : undo(); e.preventDefault(); return; }
    if (ctrl && e.key.toLowerCase() === 'y') { redo(); e.preventDefault(); return; }
    if (ctrl && e.key.toLowerCase() === 'c') { copyClip(); e.preventDefault(); return; }
    if (ctrl && e.key.toLowerCase() === 'v') { pasteClip(); e.preventDefault(); return; }
    if (ctrl && e.key.toLowerCase() === 'd') { dupClip(); e.preventDefault(); return; }
    if (ctrl) return;
    if (e.key === 's' && SELC) { const h = findClip(SELC); if (h) splitAt(h.c, h.tr); }
    if ((e.key === 'Delete' || e.key === 'Backspace') && SELC) {
      const h = findClip(SELC);
      if (h) { h.tr.clips = h.tr.clips.filter(x => x.id !== SELC);
               SELC = null; draw(); inspect(); queueSave(); }
    }
  });
  window.addEventListener('resize', fitStage);
  draw();
  showStart();
  refreshList();
};

  /* ---- خلفية النص: جوه الـIIFE عشان تشوف reloadEngine و inspect و queueSave ---- */
  /* ===================== خلفية النص — لوحة الأشكال =====================
     كل الأشكال دي كانت موجودة في المحرّك من زمان بس مكتوبة في JSON
     بس، فمحدش كان يعرف إنها موجودة. اللوحة بتوريها بمعاينة صغيرة.

     الضغطة بتمسح **كل** مفاتيح الخلفية الأول: لو حطّينا الناقص بس،
     كابشن عليه `plate` كان هياخد `box` كمان ويبقى الاتنين فوق بعض —
     نفس فخ `--grade` بالظبط. */

  const BG_KEYS = ['box', 'torn', 'tornAmp', 'under', 'emColor', 'mark',
                   'scrim', 'plate', 'stroke', 'strokeW', 'shadow',
                   'pad', 'radius'];

  const BG_STYLES = [
    ['عادي',            {},                              'cap'],
    ['ستروك وظل',       {stroke: true, shadow: 'hard'},   'stroke'],
    ['حجاب تحت',        {scrim: 420},                    'scrim'],
    ['تغميق',           {box: 'dim'},                    'dim'],
    ['زجاج',            {box: 'glass'},                  'glass'],
    ['ورقة كريمي',      {box: 'paper'},                  'paper'],
    ['ورقة أحمر',       {box: 'red'},                    'red'],
    ['خط تحت الكلمة',   {under: '#D94938'},              'under'],
    ['شريط ورا الكلمة', {mark: '#BE0019'},               'markb'],
    ['لوحة كاملة',      {plate: '#FDFDFD', color: '#101722'}, 'plate'],
  ];

  /* الشكل الحالي = أول واحد كل مفاتيحه مطابقة اللي في الكليب */
  function bgCurrent(c) {
    let best = 0, bestN = -1;
    BG_STYLES.forEach(([, keys], i) => {
      const ks = Object.keys(keys);
      const ok = ks.every(k => JSON.stringify(c[k]) === JSON.stringify(keys[k]));
      const extra = BG_KEYS.some(k => c[k] !== undefined && !(k in keys));
      if (ok && !extra && ks.length > bestN) { best = i; bestN = ks.length; }
    });
    return bestN < 0 ? -1 : best;
  }

  function bgSection(c) {
    const cur = bgCurrent(c);
    const chips = BG_STYLES.map(([name, , cls], i) =>
      `<button type="button" class="bgchip${i === cur ? ' on' : ''}"
         data-bg="${i}" title="${name}">
         <span class="bgprev bg-${cls}">نص</span>
         <span class="bglab">${name}</span></button>`).join('');
    return `<div class="bgsec">
      <div class="bghead">خلفية النص</div>
      <div class="bggrid">${chips}</div>
      <div class="hint">الكلام يفضل مقروء فوق أي لقطة. الاختيار بيمسح
        الشكل اللي قبله — ما ينفعش شكلين فوق بعض. و<code>--look</code>
        بيقيس القراية الفعلية قبل التصدير.</div>
      ${cur < 0 ? '<div class="hint">الشكل الحالي مخصص بالإيد.</div>' : ''}
    </div>`;
  }

  /* ----------------------------------------- الإشارة المرسومة

     أشكال الرسم كانت موجودة في المحرّك من زمان بس **على كليب النص
     بس** (`draw`)، ومحدش كان يعرف بيها لأنها مش في الواجهة ولا في
     أي مستند. دلوقتي بقت ملصق مستقل ينفع يأشّر على أي حتة في
     الكادر — وليها لوحة. */
  const CO_KINDS = [
    ['مفيش',   null],
    ['سهم',    'arrow'],
    ['دايرة',  'circle'],
    ['خط',     'underline'],
    ['قوس',    'bracket'],
  ];

  function coSection(c) {
    const cur = c.callout ? (c.callout.kind || 'arrow') : null;
    const chips = CO_KINDS.map(([name, k], i) =>
      `<button type="button" class="bgchip${k === cur ? ' on' : ''}"
         data-co="${i}" title="${name}">
         <span class="coprev co-${k || 'off'}"></span>
         <span class="bglab">${name}</span></button>`).join('');
    const co = c.callout || {};
    const more = c.callout ? `
      <div class="row"><label>اللون</label>
        <input type="color" data-cok="color" value="${co.color || '#F6230F'}"></div>
      <div class="row"><label>السمك</label>
        <input type="number" data-cok="w" step="1" value="${co.w ?? 12}"></div>
      <div class="row"><label>زمن الرسم</label>
        <input type="number" data-cok="drawIn" step="0.05"
               value="${co.drawIn ?? 0.33}"></div>` : '';
    return `<div class="bgsec">
      <div class="bghead">إشارة مرسومة</div>
      <div class="bggrid">${chips}</div>
      ${more}
      <div class="hint">بتترسم مع الوقت زي القلم. مقيسة من ريفرنس:
        الرسم ٠.٣٣ث والإشارة كلها بتعيش ٠.٥٠ث — سيبها أطول من كده
        وهي بتبقى زحمة. كل إشارة تراك لوحدها.</div>
    </div>`;
  }

  /* كارت القرآن: الشكل والترجمة بيتعدّلوا هنا. نص القرآن للعرض بس —
     تغيير الآيات بيتعمل من «قرآن سيكشن». */
  function qSection(c) {
    const q = c.quran, e = s => String(s ?? '').replace(/&/g, '&amp;')
      .replace(/</g, '&lt;').replace(/"/g, '&quot;');
    const th = [['cream', 'كريمي'], ['night', 'ليلي'], ['green', 'أخضر']]
      .map(([k, n]) => `<option value="${k}"${k === q.theme ? ' selected' : ''}>${n}</option>`).join('');
    const ln = ['', 1, 2, 3, 4, 5].map(n =>
      `<option value="${n}"${String(q.lines || '') === String(n) ? ' selected' : ''}>${n || 'تلقائي'}</option>`).join('');
    return `<div class="bgsec"><div class="bghead">سورة ${e(q.surah)}</div>
      <div class="row"><label>الشكل</label><select data-q="theme">${th}</select></div>
      <div class="row"><label>حجم الآيات</label>
        <input type="number" data-q="scale" min="0.5" max="1.6" step="0.05" value="${q.scale ?? 1}"></div>
      <div class="row"><label>أقصى سطور</label><select data-q="lines">${ln}</select></div>
      <div class="row"><label>التوقيع</label>
        <input data-q="credit" maxlength="60" value="${e(q.credit)}"></div>
      <div class="row"><label>الترجمة</label>
        <input type="checkbox" data-q="showTr"${q.showTr !== false ? ' checked' : ''}></div>
      <div class="hint">نص الآيات ثابت. عشان تغير الآيات أو القارئ اعمل
        فيديو جديد من «قرآن سيكشن».</div></div>
      ${(q.tr || []).length ? `<div class="bgsec"><div class="bghead">الترجمة وتوقيتها</div>
      <div class="hint">كل جزء بيظهر من الثانية اللي جنبه لحد الجزء اللي بعده.
        راجع التوقيت مع التلاوة.</div>
      ${q.tr.map((x, i) => `<div class="qtr">
        <input type="number" step="0.1" min="0" data-qt="${i}" value="${x[0]}" aria-label="يبدأ عند الثانية">
        <textarea rows="2" dir="ltr" data-qx="${i}" aria-label="نص الترجمة">${e(x[1])}</textarea>
        </div>`).join('')}</div>` : ''}`;
  }

  function wireQuran(c) {
    const put = () => { patchClip(c); queueSave(); };
    $$('#insp [data-q]').forEach(el => el.addEventListener('input', () => {
      const k = el.dataset.q, q = c.quran;
      if (k === 'showTr') q.showTr = el.checked;
      else if (k === 'scale') q.scale = Math.min(1.6, Math.max(.5, +el.value || 1));
      else if (k === 'lines') { if (el.value) q.lines = +el.value; else delete q.lines; }
      else q[k] = el.value;
      put();
    }));
    $$('#insp [data-qt]').forEach(el => el.addEventListener('change', () => {
      c.quran.tr[+el.dataset.qt][0] = Math.max(0, +el.value || 0); put();
    }));
    $$('#insp [data-qx]').forEach(el => el.addEventListener('input', () => {
      c.quran.tr[+el.dataset.qx][1] = el.value; put();
    }));
  }

  function wireCo(c) {
    $$('#insp [data-co]').forEach(el => el.addEventListener('click', () => {
      const k = CO_KINDS[+el.dataset.co][1];
      if (!k) delete c.callout;
      else c.callout = Object.assign(
        {color: '#F6230F', w: 12, drawIn: 0.33}, c.callout || {}, {kind: k});
      reloadEngine(); inspect(); queueSave();
    }));
    $$('#insp [data-cok]').forEach(el => el.addEventListener('input', () => {
      if (!c.callout) return;
      const k = el.dataset.cok;
      c.callout[k] = k === 'color' ? el.value : (+el.value || 0);
      reloadEngine(); queueSave();
    }));
  }

  /* بتتنادى من `inspect()` بعد ما اللوحة تتبني */
  function wireBg(c) {
    $$('#insp [data-bg]').forEach(el => el.addEventListener('click', () => {
      const keys = BG_STYLES[+el.dataset.bg][1];
      BG_KEYS.forEach(k => delete c[k]);
      if (!('color' in keys)) delete c.color;
      Object.assign(c, JSON.parse(JSON.stringify(keys)));
      reloadEngine();            // الخلفية بتتبني وقت التحميل مش كل فريم
      inspect();                 // اللوحة بتتغيّر: الشكل المختار بيتعلّم
      queueSave();
    }));
  }

/* ===================================== قايمة الكليك اليمين

   الكود ده لازم يبقى **جوه** الـIIFE: الملف كله `(() => {` من
   سطر ١٠، واللي بعد القفلة مابيشوفش `draw` ولا `inspect` ولا
   `queueSave` وماحدش بيعرف غير لما يضغط. */
let CM = null;

function cmClose() {
  if (CM) { CM.remove(); CM = null; }
}

/* الصندوق نفسه — القايمتين (الكليب والفراغ) بيستعملوه، فالترجيع
   جوه الشاشة متكتوب مرة واحدة. */
function cmShell(x, y, html) {
  cmClose();
  const m = document.createElement('div');
  m.id = 'cmenu';
  m.innerHTML = html;
  document.body.appendChild(m);
  CM = m;
  // لو خرج برّه الشاشة ارجّعه جوّه
  const r = m.getBoundingClientRect();
  m.style.left = Math.max(6, Math.min(x, innerWidth - r.width - 6)) + 'px';
  m.style.top = Math.max(6, Math.min(y, innerHeight - r.height - 6)) + 'px';
  return m;
}

function cmOpen(x, y, c, tr) {
  cmShell(x, y, cmBody(c, tr));
  cmWire(c, tr);
}

function cmBody(c, tr) {
  const kind = {video: 'لقطة', text: 'كابشن', sticker: 'ملصق',
                audio: 'صوت'}[tr.kind] || 'كليب';
  const lab = (c.text || c.emoji || (c.src || '').split(/[\\/]/).pop()
               || c.id).slice(0, 34);
  return `<div class="cmh">${kind} · ${lab}</div>
    <button type="button" data-cm="split">قص عند المؤشر<i>S</i></button>
    <button type="button" data-cm="cp">انسخ الكليب<i>Ctrl+C</i></button>
    <button type="button" data-cm="dup">دوبليكيت<i>Ctrl+D</i></button>
    ${cmKind(c, tr)}
    <div class="cmsep"></div>
    <button type="button" data-cm="cmt">
      ✎ كومنت${c.cmt ? ' <b>•</b>' : ''}</button>
    <button type="button" data-cm="ask">
      ✦ طلب للـAI${c.ask ? ' <b>•</b>' : ''}</button>
    <div class="cmsep"></div>
    <button type="button" class="dang" data-cm="del">احذف<i>Del</i></button>
    <button type="button" class="dang" data-cm="ripple"
      title="يحذفه ويزحلق اللي بعده على نفس التراك">احذف واقفل الفراغ</button>`;
}

/* بند أو اتنين حسب نوع التراك — ده اللي بيخلّي القايمة فاهمة
   انت واقف على إيه. بنود الفيديو بتشتغل على المستند على طول،
   والأدوات اللي محتاجة بايثون مكانها الأزرار مش القايمة. */
function cmKind(c, tr) {
  if (tr.kind === 'video') {
    const moved = c.zoom || c.panX || c.panY || c.cam || c.camk;
    return `<div class="cmsep"></div>
      <button type="button" data-cm="zero"${moved ? '' : ' disabled'}
        >صفر القص والزووم</button>`;
  }
  if (tr.kind === 'text')
    return `<div class="cmsep"></div>
      <button type="button" data-cm="etext">تعديل النص</button>`;
  return '';
}

/* الكومنت والطلب بيتكتبوا في نفس القايمة: البرومبت بتاع المتصفح
   بيمسح اللي مكتوب ومابيسمحش بسطرين. */
function cmEdit(c, tr, key) {
  const t = key === 'cmt' ? 'كومنت على الكليب ده'
    : 'انت عايز الـAI يعمل فيه إيه';
  const ph = key === 'cmt' ? 'ملاحظتك — بتتحفظ ومابتظهرش في الفيديو'
    : 'مثلا: قصره لثانيتين وقرب على الماكينة';
  CM.innerHTML = `<div class="cmh">${t}</div>
    <textarea id="cmTx" rows="4" placeholder="${ph}">${
      (c[key] || '').replace(/[<>&]/g, '')}</textarea>
    <div class="cmact">
      <button type="button" class="go" id="cmOk">احفظ</button>
      <button type="button" class="mini" id="cmNo">سيبه</button>
    </div>`;
  const tx = CM.querySelector('#cmTx');
  tx.focus(); tx.setSelectionRange(tx.value.length, tx.value.length);
  CM.querySelector('#cmNo').onclick = cmClose;
  CM.querySelector('#cmOk').onclick = () => {
    const v = tx.value.trim();
    // مفتاح فاضي على كليب مالوش الخاصية بيغيّر رندر ملفات قديمة
    if (v) c[key] = v; else delete c[key];
    cmClose(); draw(); inspect(); queueSave();
    toast(v ? 'اتحفظ' : 'اتمسح');
  };
  tx.addEventListener('keydown', e => {
    if (e.key === 'Escape') cmClose();
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey))
      CM.querySelector('#cmOk').click();
  });
}

function cmWire(c, tr) {
  CM.querySelectorAll('[data-cm]').forEach(b => b.onclick = () => {
    const a = b.dataset.cm;
    if (a === 'cmt' || a === 'ask') return cmEdit(c, tr, a);
    cmClose();
    if (a === 'split') return splitAt(c, tr);
    if (a === 'dup') return dupClip();
    if (a === 'cp') return copyClip();
    if (a === 'etext') {
      // التعديل مكانه الإنسبكتور — القايمة بتوديك هناك
      const el = $('#insp [data-k="text"]');
      if (el) { el.focus(); el.select && el.select(); }
      else toast('افتح لوحة الكابشن.');
      return;
    }
    if (a === 'zero') {
      ['zoom', 'panX', 'panY', 'cam', 'camk'].forEach(k => delete c[k]);
      reloadEngine(); inspect(); queueSave();
      toast('اترجع للكادر الكامل');
      return;
    }
    if (a === 'del') {
      tr.clips = tr.clips.filter(x => x.id !== c.id);
      SELC = null; draw(); inspect(); queueSave();
      return;
    }
    if (a === 'ripple') return ripple(c, tr);
  });
}

/* احذف واقفل الفراغ: بيشيل الكليب وبيزحلق **اللي بعده على نفس
   التراك بس**. التراكات التانية ما بتتلمسش عن قصد — الصوت
   والكابشنز متزامنين مع الكلام، وزحلقتهم معاه بتبوّظ التزامن.

   الزحلقة بمدة الكليب نفسه مش بالفجوة اللي بعده: لو كان فيه
   فراغ أصلا بيفضل مكانه. */
function ripple(c, tr) {
  const t0 = +c.t, d = +c.dur;
  tr.clips = tr.clips.filter(x => x.id !== c.id);
  let n = 0;
  tr.clips.forEach(x => {
    if (+x.t >= t0 + d - 1e-6) { x.t = +(+x.t - d).toFixed(3); n++; }
  });
  SELC = null;
  draw(); inspect(); reloadEngine(); queueSave();
  toast(n ? `اتشال و${n} كليب اتزحلقوا` : 'اتشال');
}

/* قايمة الفراغ: تلات بنود بالكتير. «الصق هنا» بتنزّل المنسوخ
   على **التراك اللي تحت الماوس** عند المؤشر، و`put` بتزحلقه لآخر
   التراك لو المكان مشغول — فمفيش تداخل والفحص مابيرفضش الحفظ. */
function cmLane(x, y, tr) {
  const kind = {video: 'لقطات', text: 'كابشنز', sticker: 'ملصقات',
                audio: 'صوت'}[tr.kind] || '';
  const ok = CLIP && CLIP.kind === tr.kind;
  cmShell(x, y, `<div class="cmh">${tr.name || tr.id} · ${kind}</div>
    <button type="button" data-lm="paste"${ok ? '' : ' disabled'}
      >الصق هنا<i>Ctrl+V</i></button>
    <button type="button" data-lm="gap">شيل الفراغ ده</button>`);
  CM.querySelectorAll('[data-lm]').forEach(b => b.onclick = () => {
    const a = b.dataset.lm;
    cmClose();
    if (a === 'paste') return put(tr, CLIP.c, T);
    if (a === 'gap') return closeGap(tr, T);
  });
}

/* شيل الفراغ: بيلاقي الفجوة اللي المؤشر واقف فيها على التراك ده
   وبيزحلق اللي بعدها لحد ما يلزق في اللي قبلها. */
function closeGap(tr, t) {
  const cl = tr.clips.slice().sort((a, b) => a.t - b.t);
  if (!cl.length) return toast('التراك فاضي.');
  // آخر كليب خلص قبل المؤشر، وأول كليب بيبدأ بعده
  let end = 0, nxt = null;
  cl.forEach(c => {
    if (+c.t + +c.dur <= t + 1e-6) end = Math.max(end, +c.t + +c.dur);
    if (nxt === null && +c.t >= t - 1e-6) nxt = c;
  });
  if (!nxt) return toast('مفيش كليب بعد المؤشر.');
  const gap = +nxt.t - end;
  if (gap <= 0.001) return toast('مفيش فراغ هنا.');
  cl.forEach(c => {
    if (+c.t >= +nxt.t - 1e-6) c.t = +(+c.t - gap).toFixed(3);
  });
  draw(); inspect(); reloadEngine(); queueSave();
  toast(`الفراغ اتقفل — ${gap.toFixed(2)}ث`);
}

function bindMenu() {
  $('#tl').addEventListener('contextmenu', e => {
    const el = e.target.closest('.clip');
    if (!el) {
      // فراغ في تراك: قايمة صغيرة. برّه التراكات خالص: قايمة كروم
      const lane = e.target.closest('.tl-lane');
      if (!lane) return;
      const tr = DOC && DOC.tracks.find(x => x.id === lane.dataset.track);
      if (!tr) return;
      e.preventDefault();
      return cmLane(e.clientX, e.clientY, tr);
    }
    e.preventDefault();
    const hit = findClip(el.dataset.clip);
    if (!hit) return;
    // الاختيار لازم يسبق القايمة: «قص» و«دوبليكيت» بيقروا SELC
    SELC = hit.c.id; draw(); inspect(); seekInto(hit.c);
    if (window.vwShowInsp) window.vwShowInsp();
    cmOpen(e.clientX, e.clientY, hit.c, hit.tr);
  });
  addEventListener('pointerdown', e => {
    if (CM && !e.target.closest('#cmenu')) cmClose();
  }, true);
  addEventListener('keydown', e => { if (e.key === 'Escape') cmClose(); });
  addEventListener('blur', cmClose);
}
bindMenu();

/* ========================================= السكوب

   بيقيس الفريم من **محرّك الرندر** مش من المعاينة: المعاينة كروم
   تاني بإعدادات تانية — ملف HEVC بيبان فيها وبيترندر أسود، وده
   اتكشف مرة بعد رندر كامل.

   جوه الـIIFE: محتاج `T` و`DOC`. */
const SC_W = 168, SC_H = 150;      // عيّنة لكل قناة في الباريد

function scOpen() {
  if (!DOC) return toast('افتح مونتاج الأول.');
  $('#scopeOv').hidden = false;
  $('#scT').textContent = tc(T);
  scRun();
}

async function scRun() {
  const b = $('#scGo');
  b.disabled = true; b.textContent = 'بيقيس…';
  try {
    const r = await api(`/api/frame?name=${encodeURIComponent(DOC.name)}&t=${T}`);
    await scDraw(r.url);
    $('#scBody').hidden = false;
  } catch (e) { /* api بيعمل toast بالخطأ */ }
  b.disabled = false; b.textContent = 'قيس الفريم ده';
}

function scDraw(url) {
  return new Promise(res => {
    const im = new Image();
    im.onload = () => {
      $('#scImg').src = url;
      const off = document.createElement('canvas');
      off.width = SC_W; off.height = SC_H;
      const o = off.getContext('2d', {willReadFrequently: true});
      o.drawImage(im, 0, 0, SC_W, SC_H);
      const px = o.getImageData(0, 0, SC_W, SC_H).data;
      scParade(px); scHist(px); scNums(px);
      res();
    };
    im.onerror = () => res();
    im.src = url;
  });
}

function scParade(px) {
  const cv = $('#scPar'), c = cv.getContext('2d');
  const W = cv.width, Hh = cv.height, gap = 6;
  const pw = (W - gap * 2) / 3;
  c.fillStyle = '#141312'; c.fillRect(0, 0, W, Hh);
  // خطوط ٠ · ٢٥ · ٥٠ · ٧٥ · ١٠٠٪
  c.strokeStyle = '#FFFFFF1A'; c.lineWidth = 1;
  for (let k = 0; k <= 4; k++) {
    const y = Math.round(Hh - k / 4 * (Hh - 1)) + 0.5;
    c.beginPath(); c.moveTo(0, y); c.lineTo(W, y); c.stroke();
  }
  const cols = ['#FF4D4D', '#49E06B', '#4DA6FF'];
  for (let ch = 0; ch < 3; ch++) {
    const x0 = ch * (pw + gap);
    c.fillStyle = cols[ch];
    c.globalAlpha = 0.09;
    for (let y = 0; y < SC_H; y++) {
      for (let x = 0; x < SC_W; x++) {
        const v = px[(y * SC_W + x) * 4 + ch] / 255;
        c.fillRect(x0 + x / SC_W * pw, (1 - v) * (Hh - 2) + 1, 1.3, 1.3);
      }
    }
    c.globalAlpha = 1;
  }
}

function scHist(px) {
  const cv = $('#scHis'), c = cv.getContext('2d');
  const W = cv.width, Hh = cv.height;
  c.fillStyle = '#141312'; c.fillRect(0, 0, W, Hh);
  const h = [new Uint32Array(256), new Uint32Array(256), new Uint32Array(256)];
  for (let i = 0; i < px.length; i += 4)
    for (let ch = 0; ch < 3; ch++) h[ch][px[i + ch]]++;
  // القمة بتتاخد من غير الطرفين: لقطة فيها سما بيضا كبيرة قمّتها
  // عند ٢٥٥ فبتسطّح كل اللي تحتها
  let peak = 1;
  for (let ch = 0; ch < 3; ch++)
    for (let v = 1; v < 255; v++) peak = Math.max(peak, h[ch][v]);
  const cols = ['#FF4D4D', '#49E06B', '#4DA6FF'];
  c.globalCompositeOperation = 'lighter';
  for (let ch = 0; ch < 3; ch++) {
    c.fillStyle = cols[ch]; c.globalAlpha = 0.55;
    for (let v = 0; v < 256; v++) {
      const y = Math.min(1, h[ch][v] / peak) * (Hh - 2);
      c.fillRect(v / 256 * W, Hh - y, W / 256 + 0.6, y);
    }
  }
  c.globalAlpha = 1; c.globalCompositeOperation = 'source-over';
}

function scNums(px) {
  const n = px.length / 4;
  const st = [0, 1, 2].map(ch => {
    let lo = 255, hi = 0, sum = 0, clip = 0, crush = 0;
    for (let i = 0; i < px.length; i += 4) {
      const v = px[i + ch];
      if (v < lo) lo = v;
      if (v > hi) hi = v;
      sum += v;
      if (v >= 254) clip++;
      if (v <= 1) crush++;
    }
    return {lo, hi, mean: sum / n, clip: clip / n * 100, crush: crush / n * 100};
  });
  let lsum = 0;
  for (let i = 0; i < px.length; i += 4)
    lsum += 0.299 * px[i] + 0.587 * px[i + 1] + 0.114 * px[i + 2];
  const nm = ['أحمر', 'أخضر', 'أزرق'];
  const f = v => v.toFixed(1);
  let h = `<tr><th>القناة</th><th>أقل</th><th>أعلى</th><th>المتوسط</th>
    <th>محروق ٪</th><th>مسدود ٪</th></tr>`;
  for (let ch = 0; ch < 3; ch++) {
    const s = st[ch];
    h += `<tr><th>${nm[ch]}</th><td>${s.lo}</td><td>${s.hi}</td>
      <td>${f(s.mean)}</td>
      <td class="${s.clip > 1 ? 'warn' : ''}">${f(s.clip)}</td>
      <td class="${s.crush > 1 ? 'warn' : ''}">${f(s.crush)}</td></tr>`;
  }
  // الميل: فرق المتوسطات. ريل مصري مقيس أسوده مرفوع ودافي، وريل
  // تيك توك أسوده صفر ومايل أخضر — الاتنين شغّالين، فده وصف مش حكم
  const warm = st[0].mean - st[2].mean, grn = st[1].mean - (st[0].mean + st[2].mean) / 2;
  h += `<tr><th>السطوع</th><td colspan="5">متوسط اللوما
    <b>${f(lsum / n)}</b> · الدفا (أحمر−أزرق) <b>${f(warm)}</b>
    · الميل الأخضر <b>${f(grn)}</b></td></tr>`;
  $('#scNum').innerHTML = h;
}

function scWire() {
  const b = $('#scopeOv');
  if (!b) return;
  $('#scopeBtn').onclick = scOpen;
  $('#scClose').onclick = () => { b.hidden = true; };
  $('#scGo').onclick = () => {
    $('#scT').textContent = tc(T);
    scRun();
  };
  b.addEventListener('pointerdown', e => { if (e.target === b) b.hidden = true; });
  addEventListener('keydown', e => {
    if (e.key === 'Escape' && !b.hidden) b.hidden = true;
  });
}
scWire();

/* ========================================= معرض اللقطات

   لقطة = فريم من محرّك الرندر + **تدريج الكليب اللي عنده**.
   بتقارن بيها، وبتطبّق تدريجها على أي لقطة تانية. */
let ST = [], ST_ON = null;

async function stOpen() {
  if (!DOC) return toast('افتح مونتاج الأول.');
  $('#stillOv').hidden = false;
  $('#stCmp').hidden = true;
  await stLoad();
}

async function stLoad() {
  const r = await api('/api/stills?name=' + encodeURIComponent(DOC.name));
  ST = r.stills || [];
  stDraw();
}

function stDraw() {
  const box = $('#stList');
  if (!ST.length) {
    box.innerHTML = `<p class="note">مفيش لقطات محفوظة. حط المؤشر
      على الشكل اللي عاجبك واضغط «احفظ الفريم ده».</p>`;
    return;
  }
  box.innerHTML = ST.map(s => `<div class="stcard${
      ST_ON === s.id ? ' on' : ''}" data-st="${s.id}">
    <img src="${s.url}" title="اضغط للمقارنة">
    <div class="stm"><b>${(+s.t).toFixed(2)}ث</b>
      <button type="button" data-stdel="${s.id}" title="احذف">✕</button></div>
    <div class="stg">${s.grade ? 'معاها تدريج' : 'من غير تدريج'}</div>
  </div>`).join('');
  $$('#stList img').forEach(el => el.onclick =
    () => stCompare(el.closest('.stcard').dataset.st));
  $$('#stList [data-stdel]').forEach(el => el.onclick = async () => {
    // بتتشال من `_review/<اسم>/stills/` على القرص — مفيش تراجع
    const t = (el.closest('.stcard').querySelector('b') || {}).textContent || '';
    if (!confirm(window.VW_T ? window.VW_T('del.still', {t: t})
                             : `تحذف اللقطة ${t}؟`)) return;
    await api('/api/still/del', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name: DOC.name, id: el.dataset.stdel})});
    if (ST_ON === el.dataset.stdel) { ST_ON = null; $('#stCmp').hidden = true; }
    await stLoad();
  });
}

async function stGrab() {
  const b = $('#stGrab');
  b.disabled = true; b.textContent = 'بياخد…';
  try {
    const h = SELC && findClip(SELC);
    await api('/api/still', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name: DOC.name, t: T,
        clip: h ? h.c.id : '', grade: h ? (h.c.grade || null) : null})});
    await stLoad();
    toast('اتحفظت');
  } catch (e) { /* api بيعمل toast */ }
  b.disabled = false; b.textContent = 'احفظ الفريم ده';
}

/* المقارنة: اللقطة المحفوظة جنب الفريم اللي المؤشر عليه دلوقتي،
   وتحتيهم فرق الأرقام — مش بالعين. */
async function stCompare(id) {
  const s = ST.find(x => x.id === id);
  if (!s) return;
  ST_ON = id; stDraw();
  const box = $('#stCmp');
  box.hidden = false;
  box.innerHTML = `<p class="note">بياخد الفريم الحالي…</p>`;
  let now;
  try {
    now = await api(`/api/frame?name=${encodeURIComponent(DOC.name)}&t=${T}`);
  } catch (e) { box.innerHTML = ''; return; }
  box.innerHTML = `<div class="stpair">
      <figure><figcaption>اللقطة المحفوظة · ${(+s.t).toFixed(2)}ث</figcaption>
        <img id="stA" src="${s.url}"></figure>
      <figure><figcaption>اللي المؤشر عليه · ${tc(T)}</figcaption>
        <img id="stB" src="${now.url}"></figure>
    </div>
    <table class="stdiff" id="stD"></table>
    <div class="row" style="margin-top:12px">
      <button type="button" class="go" id="stApply"${
        s.grade ? '' : ' disabled'}>طبق تدريجها على اللقطة المختارة</button>
      <span class="hint">${s.grade ? '' : 'اللقطة دي اتحفظت من غير تدريج'}</span>
    </div>`;
  stDiff();
  $('#stApply').onclick = () => stApply(s);
}

function stStat(img) {
  const W = 128, Hh = 112;
  const cv = document.createElement('canvas');
  cv.width = W; cv.height = Hh;
  const c = cv.getContext('2d', {willReadFrequently: true});
  c.drawImage(img, 0, 0, W, Hh);
  const px = c.getImageData(0, 0, W, Hh).data, n = W * Hh;
  const m = [0, 0, 0];
  let lum = 0;
  for (let i = 0; i < px.length; i += 4) {
    m[0] += px[i]; m[1] += px[i + 1]; m[2] += px[i + 2];
    lum += 0.299 * px[i] + 0.587 * px[i + 1] + 0.114 * px[i + 2];
  }
  return {r: m[0] / n, g: m[1] / n, b: m[2] / n, lum: lum / n};
}

function stDiff() {
  const a = $('#stA'), b = $('#stB');
  // الصورتين لازم يكونوا محمّلين قبل القراية، وإلا الأرقام صفر
  const go = () => {
    if (!a.complete || !b.complete) return;
    const A = stStat(a), B = stStat(b);
    const row = (lab, x, y) => {
      const d = y - x;
      return `<tr><th>${lab}</th><td>${x.toFixed(1)}</td>
        <td>${y.toFixed(1)}</td>
        <td>${d > 0 ? '+' : ''}${d.toFixed(1)}</td></tr>`;
    };
    $('#stD').innerHTML =
      `<tr><th></th><th>المحفوظة</th><th>الحالية</th><th>الفرق</th></tr>`
      + row('السطوع', A.lum, B.lum) + row('أحمر', A.r, B.r)
      + row('أخضر', A.g, B.g) + row('أزرق', A.b, B.b)
      + row('الدفا (أحمر−أزرق)', A.r - A.b, B.r - B.b);
  };
  a.complete && b.complete ? go() : (a.onload = b.onload = go);
}

function stApply(s) {
  const h = SELC && findClip(SELC);
  if (!h) return toast('اختار لقطة في التايم لاين الأول.');
  if (h.tr.kind !== 'video') return toast('التدريج للقطات الفيديو بس.');
  if (!s.grade) return;
  h.c.grade = JSON.parse(JSON.stringify(s.grade));
  reloadEngine(); queueSave();
  toast(`التدريج اتطبق على ${h.c.id}`);
}

function stWire() {
  const b = $('#stillOv');
  if (!b) return;
  $('#stillBtn').onclick = stOpen;
  $('#stClose').onclick = () => { b.hidden = true; };
  $('#stGrab').onclick = stGrab;
  b.addEventListener('pointerdown', e => { if (e.target === b) b.hidden = true; });
  addEventListener('keydown', e => {
    if (e.key === 'Escape' && !b.hidden) b.hidden = true;
  });
}
stWire();

/* ليستة المونتاجات — بديل مرئي للقايمة المنسدلة.
   `<select>` بيعتمد على منسدلة النظام، ودي مابتنزلش في نافذة
   الأداة عند بعض الناس: التركيز بيشتغل والليستة مابتبانش، يعني
   المستخدم حابس على المستند المفتوح من غير أي طريق تاني.
   الكروت دي عناصر عادية في الصفحة فمابتعتمدش على حاجة في النظام. */
function pkOpen() {
  const ov = $('#pickOv'), box = $('#pkList'), sel = $('#edPick');
  if (!ov || !box || !sel) return;
  box.innerHTML = '';
  for (const o of sel.options) {
    if (!o.value) continue;
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'pkrow' + (o.value === sel.value ? ' on' : '');
    b.textContent = o.textContent;
    b.onclick = async () => {
      ov.hidden = true;
      sel.value = o.value;
      await openDoc(o.value);
    };
    box.appendChild(b);
  }
  ov.hidden = false;
}

function pkWire() {
  const ov = $('#pickOv');
  if (!ov) return;
  const btn = $('#edSwitch');
  if (btn) btn.onclick = pkOpen;
  $('#pkClose').onclick = () => { ov.hidden = true; };
  ov.addEventListener('pointerdown', e => { if (e.target === ov) ov.hidden = true; });
  addEventListener('keydown', e => {
    if (e.key === 'Escape' && !ov.hidden) ov.hidden = true;
  });
}
pkWire();

})();
