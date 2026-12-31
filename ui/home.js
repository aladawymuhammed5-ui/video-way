/* ================================================= شاشة المشاريع
   «المونتاج» كان بيفتح على آخر مستند على طول، فاللي عنده عشر
   مشاريع مكانش قدّامه أي مكان يشوفهم فيه — غير منسدلة `#edPick`،
   واللي مابتنزلش عند بعض الناس (مكتوبة في CLAUDE.md). الشاشة دي
   هي الطريق التاني: كروت بصورة ومدة وآخر لمسة.

   التبديل بيتعمل على `#v-edit` و`#v-home` بس — الأدوات التانية
   بتتفتح في `#toolPane` زي ما هي، فمفيش حاجة في `openTool`
   اتغيّرت.

   الملف ده برّه أي IIFE عشان `app.js` ينادي `hmOpen`، بس كل
   اللي بيتصدّر هو الدوال اللي محتاجينها من برّه. */

(() => {
  const $ = s => document.querySelector(s);
  const T = (k, v) => (window.VW_T ? window.VW_T(k, v) : k);
  const esc = s => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

  let LIST = [];
  const SHOT = {};        // src → رابط صورة (بيتجاب مرة بس)
  let FLOWS = [];

  /* «آخر لمسة» بالبني آدمي. الملف بيدّي mtime بالثواني. */
  function when(sec) {
    if (!sec) return '';
    const d = Math.floor((Date.now() / 1000 - sec) / 86400);
    if (d <= 0) return T('home.when.now');
    if (d === 1) return T('home.when.day');
    return T('home.when.days', {n: d});
  }

  /* ---------------------------------------------- رسم الكروت */
  function draw() {
    const g = $('#hmGrid');
    if (!g) return;
    if (!LIST.length) {
      g.innerHTML = '<div class="hm-empty">' +
        '<h3>' + esc(T('home.empty.t')) + '</h3>' +
        '<p>' + esc(T('home.empty.b')) + '</p>' +
        '<button type="button" class="go" id="hmFirst">' +
        esc(T('home.empty.cta')) + '</button></div>';
      const b = $('#hmFirst');
      if (b) b.onclick = () => newOpen();
      return;
    }
    g.innerHTML = LIST.map(d => {
      const img = SHOT[d.first];
      return '<button type="button" class="pcard" data-name="' +
        esc(d.name) + '">' +
        (d.exported ? '<span class="pb">اتصدر</span>' : '') +
        '<span class="sh">' + (img
          ? '<img alt="" src="' + esc(img) + '">'
          : (d.first ? '<span>…</span>' : '<span>لسه مفيش لقطات</span>')) +
        '</span><span class="pm">' +
        '<span class="pn">' + esc(d.name) + '</span>' +
        '<span class="pd">' + esc(T('home.meta', {
          dur: (+d.duration || 0).toFixed(1),
          clips: d.clips, tracks: d.tracks})) + '</span>' +
        '<span class="pw">' + esc(when(d.mtime)) + '</span>' +
        '</span></button>';
    }).join('');
    g.querySelectorAll('.pcard').forEach(c => {
      c.onclick = () => open(c.dataset.name);
    });
  }

  /* الصور واحدة ورا التانية مش كلهم مرة واحدة: كل واحدة ممكن
     تشغّل ffmpeg أول مرة (بعدها متخزّنة في `_strips/`)، فعشرين
     مشروع يبقوا عشرين عملية في نفس اللحظة. */
  async function shots() {
    for (const d of LIST) {
      if (!d.first || SHOT[d.first]) continue;
      try {
        const r = await fetch('/api/strip?n=1&src=' +
          encodeURIComponent(d.first) +
          (location.search ? '&' + location.search.slice(1) : ''));
        const j = await r.json();
        if (j.frames && j.frames[0]) { SHOT[d.first] = j.frames[0]; draw(); }
      } catch (e) { /* صورة ناقصة مش سبب نوقّف الشاشة */ }
    }
  }

  /* ---------------------------------------------- فتح وقفل */
  async function load() {
    try {
      const r = await fetch('/api/edits' +
        (location.search ? location.search : ''));
      LIST = await r.json();
    } catch (e) { LIST = []; }
    draw();
    shots();
  }

  function show(home) {
    const h = $('#v-home'), e = $('#v-edit');
    if (!h || !e) return;
    h.hidden = !home;
    e.hidden = !!home;
    // المعاينة بتتحسب من مقاس الحاوية، وهي كانت مخفية
    if (!home) dispatchEvent(new Event('resize'));
  }

  function hmOpen() { show(true); load(); }
  function hmClose() { show(false); }

  async function open(name) {
    hmClose();
    if (!window.openDoc) return;
    try {
      await window.openDoc(name);
      localStorage.setItem('vw.edit', name);
      const sel = $('#edPick');
      if (sel) sel.value = name;
    } catch (e) {
      if (window.toast) window.toast('ماتفتحش: ' + e.message, 6000);
    }
  }

  /* ---------------------------------------------- مشروع جديد */
  function mode() {
    const on = document.querySelector('#newFrom .nw.on');
    return on ? on.dataset.from : 'blank';
  }

  function modeDraw() {
    const m = mode();
    const fr = $('#newFileRow'), fl = $('#newFlowRow');
    if (fr) fr.hidden = m !== 'file';
    if (fl) fl.hidden = m !== 'flow';
  }

  async function flows() {
    const sel = $('#newFlow');
    if (!sel) return;
    try {
      const r = await fetch('/api/flows' +
        (location.search ? location.search : ''));
      FLOWS = (await r.json()).flows || [];
    } catch (e) { FLOWS = []; }
    sel.innerHTML = FLOWS.length
      ? FLOWS.map(f => '<option value="' + esc(f.name) + '">' +
          esc(f.name) + (f.title ? ' · ' + esc(f.title) : '') +
          '</option>').join('')
      : '<option value="">' + esc(T('new.noFlows')) + '</option>';
    // مفيش فلوهات؟ الاختيار بيتقفل بدل ما يدّي زرار بيفشل
    const btn = document.querySelector('#newFrom .nw[data-from="flow"]');
    if (btn) {
      btn.disabled = !FLOWS.length;
      btn.title = FLOWS.length ? '' : T('new.noFlows');
    }
  }

  function newOpen() {
    const ov = $('#newOv');
    if (!ov) return;
    ov.hidden = false;
    const n = $('#newName');
    if (n) { n.value = ''; n.focus(); }
    const f = $('#newFile');
    if (f) f.value = '';
    document.querySelectorAll('#newFrom .nw').forEach((b, i) =>
      b.classList.toggle('on', i === 0));
    modeDraw();
    flows();
  }

  function newClose() {
    const ov = $('#newOv');
    if (ov) ov.hidden = true;
  }

  async function newGo() {
    const btn = $('#newGo');
    const name = ($('#newName') || {}).value || '';
    const m = mode();
    if (m === 'file' && !(($('#newFile') || {}).value || '').trim())
      return window.toast && window.toast('اختار الملف الأول', 3000);
    if (m === 'flow' && !(($('#newFlow') || {}).value || ''))
      return window.toast && window.toast(T('new.noFlows'), 3000);
    if (btn) { btn.disabled = true; btn.textContent = 'بيعمله…'; }
    try {
      let made;
      if (m === 'flow') {
        /* `flow.new_doc` بيرفض اسم فاضي، فهنا الافتراضي بيتحسب
           قبل ما يتبعت — مش زي `/api/edit-new` اللي بيحطّه بنفسه. */
        const d = new Date();
        const auto = 'مونتاج-' + String(d.getMonth() + 1).padStart(2, '0') +
          '-' + String(d.getDate()).padStart(2, '0');
        const r = await post('/api/flow-new', {
          flow: $('#newFlow').value, name: name.trim() || auto});
        if (r.error) throw new Error(r.error);
        made = r.name || name.trim();
      } else {
        const body = {name: name.trim()};
        if (m === 'file') body.src = $('#newFile').value.trim();
        const r = await post('/api/edit-new', body);
        if (r.error) throw new Error(r.error);
        made = r.name;
      }
      newClose();
      if (window.vwRefreshEdits) await window.vwRefreshEdits();
      await open(made);
      if (window.toast) window.toast(T('new.made', {name: made}), 4000);
    } catch (e) {
      if (window.toast) window.toast('ما اتعملش: ' + e.message, 6000);
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = T('new.go'); }
    }
  }

  async function post(url, body) {
    const r = await fetch(url + (location.search ? location.search : ''), {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
    const j = await r.json().catch(() => ({}));
    if (!r.ok && !j.error) throw new Error('السيرفر رد ' + r.status);
    return j;
  }

  /* ---------------------------------------------- الربط */
  function bind() {
    const on = (id, fn) => { const e = $('#' + id); if (e) e.onclick = fn; };
    on('homeBtn', hmOpen);
    on('hmBack', hmClose);
    on('hmNew', newOpen);
    on('newX', newClose);
    on('newCancel', newClose);
    on('newGo', newGo);
    on('newPick', async () => {
      try {
        const r = await fetch('/api/pick?kind=video' +
          (location.search ? '&' + location.search.slice(1) : ''));
        const j = await r.json();
        if (j.path) $('#newFile').value = j.path;
      } catch (e) {
        if (window.toast) window.toast('ماتفتحش نافذة الاختيار', 4000);
      }
    });
    document.querySelectorAll('#newFrom .nw').forEach(b => {
      b.onclick = () => {
        if (b.disabled) return;
        document.querySelectorAll('#newFrom .nw')
          .forEach(x => x.classList.toggle('on', x === b));
        modeDraw();
      };
    });
    // Enter في خانة الاسم = اعمل المشروع، Esc = اقفل
    const n = $('#newName');
    if (n) n.onkeydown = e => {
      if (e.key === 'Enter') { e.preventDefault(); newGo(); }
    };
    document.addEventListener('keydown', e => {
      if (e.key !== 'Escape') return;
      const ov = $('#newOv');
      if (ov && !ov.hidden) { e.stopPropagation(); newClose(); }
    }, true);
  }

  if (document.readyState === 'loading')
    document.addEventListener('DOMContentLoaded', bind);
  else bind();

  /* المونتاج بينادي دي بعد كل حفظة: الكارت بيفضل على أرقام
     لحظة فتح الشاشة، فمشروع اتعمله لقطات دلوقتي كان بيفضل
     «٠.٠ث · ٠ كليب» لحد ما تعمل Refresh. */
  window.hmTouch = (name, su) => {
    const d = LIST.find(x => x.name === name);
    if (!d || !su) return;
    d.duration = su.dur; d.clips = su.clips;
    d.tracks = su.tracks; d.mtime = Date.now() / 1000;
    const card = document.querySelector('.pcard[data-name="' +
      (window.CSS && CSS.escape ? CSS.escape(name) : name) + '"]');
    if (!card) return;                      // الشاشة مش مفتوحة
    const pd = card.querySelector('.pd'), pw = card.querySelector('.pw');
    if (pd) pd.textContent = T('home.meta', {
      dur: (+d.duration || 0).toFixed(1), clips: d.clips, tracks: d.tracks});
    if (pw) pw.textContent = when(d.mtime);
  };

  window.hmOpen = hmOpen;
  window.hmClose = hmClose;
  window.vwNewProject = newOpen;
})();
