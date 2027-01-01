/* ================================================= قرآن سيكشن
   تختار الآيات والقارئ، و`quran.py` بيجهّز المونتاج. الشاشة دي
   **مابتسمحش بكتابة نص القرآن**: الكلام بييجي من السيرفر وبس.

   تلاوة من عندك: التفريغ الآلي بيغلط في القرآن، فالتوقيت بيتسجّل
   بضغطة مسافة مع بداية كل كلمة. */
(() => {
  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? '').replace(/&/g, '&amp;')
    .replace(/</g, '&lt;').replace(/"/g, '&quot;');
  const say = (m, ms) => window.toast && window.toast(m, ms || 5000);
  let META = null, SEL = [], SEQ = 0, BUSY = false;
  let SRC = null, TAPS = [], THEME = 'cream', KEY = '';

  async function call(url, body) {
    const q = location.search ? (url.includes('?') ? '&' : '?') +
      location.search.slice(1) : '';
    const r = await fetch(url + q, body ? {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)} : undefined);
    const j = await r.json().catch(() => ({}));
    if (!r.ok || j.error) throw new Error(j.error || 'السيرفر رد ' + r.status);
    return j;
  }

  const own = () => $('#qrWho').value === 'own';
  const spec = () => ({
    surah: +$('#qrSurah').value, from: +$('#qrFrom').value,
    to: +$('#qrTo').value, fromWord: +$('#qrW1').value || 1,
    toWord: +$('#qrW2').value || 0, basmala: $('#qrBsm').checked,
  });

  /* الآيات المختارة بكلماتها. بتتنادى مع كل تغيير، فالرد القديم
     اللي بيوصل متأخّر بيترمي. */
  async function pull(keep) {
    const my = ++SEQ, sp = spec();
    if (!keep) { sp.fromWord = 1; sp.toWord = 0; }
    const s = META.surahs[sp.surah - 1];
    $('#qrBsmRow').hidden = !(sp.from === 1 && ![1, 9].includes(sp.surah));
    let j;
    try { j = await call('/api/quran/words', sp); }
    catch (e) {
      if (my === SEQ) {
        SEL = [];
        $('#qrText').innerHTML = `<p class="qr-bad">${esc(e.message)}</p>`;
        tapDraw();
      }
      return;
    }
    if (my !== SEQ) return;
    if (!keep) {
      const opt = (ws, on) => ws.map((w, i) =>
        `<option value="${i + 1}"${i === on ? ' selected' : ''}>${
          i + 1} — ${esc(w)}</option>`).join('');
      $('#qrW1').innerHTML = opt(j.first, 0);
      $('#qrW2').innerHTML = opt(j.last, j.last.length - 1);
    }
    SEL = j.words;
    const key = JSON.stringify([sp.surah, SEL.map(w => w[1] + w[0])]);
    if (key !== KEY) { KEY = key; TAPS = []; }
    $('#qrText').innerHTML = SEL.map((w, i) =>
      `<span data-w="${i}">${esc(w[0])}</span>` +
      (w[2] ? ` <b>\u06DD${w[2]}</b>` : '')).join(' ');
    $('#qrCount').textContent = `سورة ${s.ar} · ${SEL.length} كلمة`;
    tapDraw();
  }

  function surahPick() {
    const s = META.surahs[+$('#qrSurah').value - 1];
    const o = Array.from({length: s.ayat}, (_, i) =>
      `<option>${i + 1}</option>`).join('');
    $('#qrFrom').innerHTML = o;
    $('#qrTo').innerHTML = o;
    $('#qrTo').value = Math.min(s.ayat, s.ayat <= 8 ? s.ayat : 1);
    pull();
  }

  /* ------------------------------------------ توقيت بالضغط */
  function tapDraw() {
    const box = $('#qrOwn');
    box.hidden = !own();
    $('#qrTap').hidden = !SRC;
    const n = TAPS.length;
    document.querySelectorAll('#qrText [data-w]').forEach((e, i) => {
      e.classList.toggle('done', own() && i < n - 1);
      e.classList.toggle('now', own() && i === n - 1);
    });
    const now = $('#qrText .now');
    if (now) now.scrollIntoView({block: 'nearest'});
    $('#qrTapN').textContent = n >= SEL.length && SEL.length
      ? 'خلص، كل الكلمات اتسجلت' : `${n} من ${SEL.length} كلمة`;
    $('#qrHit').disabled = n >= SEL.length;
    $('#qrUndo').disabled = $('#qrZero').disabled = !n;
  }

  function hit() {
    const a = $('#qrAud');
    if (TAPS.length >= SEL.length) return;
    if (a.paused) { a.play(); if (!TAPS.length) return; }
    const t = +a.currentTime.toFixed(3);
    if (TAPS.length && t <= TAPS[TAPS.length - 1]) return;
    TAPS.push(t);
    tapDraw();
  }

  /* بيرجّع كلمة وبيرجع بالصوت ثانية ونص قبلها، فتلحق تسمع وتضغط */
  function undo() {
    TAPS.pop();
    $('#qrAud').currentTime = Math.max(0, (TAPS[TAPS.length - 1] || 0) - 1.5);
    /* الصوت رجع قبل آخر ضغطة محفوظة، فالضغطات اللي قبلها تفضل
       و`hit` بترفض أي ضغطة لحد ما الصوت يعدّيها تاني. */
    tapDraw();
  }

  async function up(f) {
    if (!f) return;
    const b = $('#qrFileBtn');
    b.disabled = true; b.textContent = 'بيترفع…';
    try {
      const r = await fetch('/api/upload?name=' + encodeURIComponent(f.name) +
        (location.search ? '&' + location.search.slice(1) : ''),
        {method: 'PUT', body: f});
      const j = await r.json();
      if (j.error) throw new Error(j.error);
      SRC = j.src; TAPS = [];
      $('#qrFileN').textContent = f.name;
      $('#qrAud').src = '/file?p=' + encodeURIComponent(j.src) +
        (location.search ? '&' + location.search.slice(1) : '');
    } catch (e) { say('الملف ماترفعش: ' + e.message); }
    b.disabled = false; b.textContent = 'اختار ملف التلاوة';
    tapDraw();
  }

  /* ------------------------------------------------- البناء */
  async function go() {
    if (BUSY || !SEL.length) return;
    if (own() && !SRC) return say('اختار ملف التلاوة الأول');
    if (own() && TAPS.length < SEL.length)
      return say(`اتسجل توقيت ${TAPS.length} كلمة من ${SEL.length}. ` +
                 'كمل لآخر كلمة الأول');
    BUSY = true;
    const b = $('#qrGo');
    b.disabled = true; b.textContent = 'بيجهز التلاوة…';
    $('#qrErr').hidden = true;
    try {
      const r = await call('/api/quran/build', Object.assign(spec(), {
        reciter: own() ? 0 : +$('#qrWho').value,
        src: own() ? SRC : '', times: own() ? TAPS : [],
        size: $('#qrSize').value, theme: THEME,
        translation: $('#qrTr').checked, credit: $('#qrCredit').value,
        name: $('#qrName').value}));
      try { localStorage.setItem('vw.qrCredit', $('#qrCredit').value); }
      catch (e) {}
      if (window.vwRefreshEdits) await window.vwRefreshEdits();
      window.closeTool();
      if (window.hmClose) window.hmClose();
      await window.openDoc(r.name);
      localStorage.setItem('vw.edit', r.name);
      $('#edPick').value = r.name;
      say((r.notes || []).length ? r.notes[0]
        : `«${r.name}» جاهز. اضغط تشغيل وراجعه قبل التصدير`, 7000);
    } catch (e) {
      const x = $('#qrErr');
      x.textContent = e.message; x.hidden = false;
    }
    BUSY = false;
    b.disabled = false; b.textContent = 'اعمل الفيديو';
  }

  let WIRED = false;
  window.quranFill = async function () {
    if (WIRED) return;
    WIRED = true;
    $('#qrSurah').onchange = surahPick;
    $('#qrFrom').onchange = () => {
      if (+$('#qrTo').value < +$('#qrFrom').value)
        $('#qrTo').value = $('#qrFrom').value;
      pull();
    };
    $('#qrTo').onchange = () => {
      if (+$('#qrTo').value < +$('#qrFrom').value)
        $('#qrFrom').value = $('#qrTo').value;
      pull();
    };
    $('#qrW1').onchange = $('#qrW2').onchange = $('#qrBsm').onchange =
      () => pull(true);
    $('#qrWho').onchange = tapDraw;
    $('#qrFileBtn').onclick = () => $('#qrFile').click();
    $('#qrFile').onchange = e => { up(e.target.files[0]); e.target.value = ''; };
    $('#qrHit').onclick = hit;
    $('#qrUndo').onclick = undo;
    $('#qrZero').onclick = () => {
      TAPS = []; $('#qrAud').pause(); $('#qrAud').currentTime = 0; tapDraw();
    };
    $('#qrGo').onclick = go;
    /* المسافة هنا للضغط مع القارئ. في مرحلة الالتقاط عشان اختصار
       تشغيل المونتاج مايسمعهاش كمان. */
    document.addEventListener('keydown', e => {
      if (e.code !== 'Space' && e.key !== 'Backspace') return;
      const v = $('#v-quran');
      if (v.hidden || !own() || !SRC || $('#toolPane').hidden) return;
      if (e.target.closest('input:not([type=checkbox]),select,textarea')) return;
      e.preventDefault(); e.stopPropagation();
      if (e.repeat) return;
      if (e.key === 'Backspace') undo(); else hit();
    }, true);
    /* زرار متركّز عليه بيتضغط مع رفع المسافة */
    document.addEventListener('keyup', e => {
      if (e.code === 'Space' && !$('#v-quran').hidden && own() && SRC &&
          !e.target.closest('input,select,textarea')) e.preventDefault();
    }, true);

    try { META = await call('/api/quran'); }
    catch (e) { WIRED = false; return say(e.message); }
    $('#qrSurah').innerHTML = META.surahs.map(s =>
      `<option value="${s.n}">${s.n} — ${esc(s.ar)}</option>`).join('');
    $('#qrWho').innerHTML = META.reciters.map(([i, n]) =>
      `<option value="${i}">${esc(n)}</option>`).join('') +
      '<option value="own">تلاوة من عندي</option>';
    $('#qrThemes').innerHTML = META.themes.map(([k, n]) =>
      `<button type="button" class="qr-th qr-${k}" data-th="${k}"
        aria-pressed="${k === THEME}"><i>بسم</i><span>${n}</span></button>`)
      .join('');
    document.querySelectorAll('#qrThemes [data-th]').forEach(b => {
      b.onclick = () => {
        THEME = b.dataset.th;
        document.querySelectorAll('#qrThemes [data-th]').forEach(x =>
          x.setAttribute('aria-pressed', x === b));
      };
    });
    $('#qrCredit').value = localStorage.getItem('vw.qrCredit') || '';
    $('#qrSurah').value = '112';
    surahPick();
  };
})();
