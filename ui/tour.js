/* ===================================== جولة أول تشغيل
   الأداة فيها اتناشر شاشة ومحرّر كامل، واللي بيفتحها أول مرة
   بيلاقي تايم لاين فاضي ويقفل. ست خطوات بتقول: ده البيت،
   والمعاينة دي هي اللي هتتصدّر، وده التايم لاين، واضغط كليب،
   وده مكان المواد، وده التصدير.

   الكلام كله في `ui/i18n/ar.js` تحت `tour.*` — هنا الحركة بس.

   الكشف بأربع لوحات داكنة حوالين العنصر، مش `clip-path`: الحساب
   واضح ومفيش فيه مفاجأة (مكتوبة في CLAUDE.md على `mask-image`).

   الافتتاحية حاجة تانية خالص (`intro.js`) وبتشتغل قبلها — دي
   بتستنى لحد ما تخلص. */

(() => {
  const $ = s => document.querySelector(s);
  const T = (k, v) => (window.VW_T ? window.VW_T(k, v) : k);
  const KEY = 'vw.tour';

  /* الخطوة: العنصر اللي بتأشّر عليه، ومفتاح كلامها. العنصر
     اللي مش موجود (شاشة تانية مفتوحة) بتتعدّى. */
  const STEPS = [
    {el: null,           k: 1},
    {el: '#stageWrap',   k: 2},
    {el: '#tl',          k: 3},
    {el: '#insp',        k: 4},
    {el: '#roomBin',     k: 5},
    {el: '#renderEdit',  k: 6}
  ];

  let i = 0, live = null, steps = [];

  function box(el) {
    const r = el.getBoundingClientRect();
    const pad = 6;
    return {x: Math.max(0, r.left - pad), y: Math.max(0, r.top - pad),
            w: r.width + pad * 2, h: r.height + pad * 2};
  }

  /* العنصر جوه الشاشة ولا لأ. في نافذة ٨٨٦×٦٩٤ لوحة الخصائص
     بتبدأ عند ٥٧٤ ولوحة المواد عند ٨٤٤ — يعني تحت الحافة. كان
     الفحص `width > 0` بس، فالخطوة كانت بتتعرض والحلقة والفقاعة
     بيقعوا برّه الشاشة ومحدش شايف الزراير. */
  function onScreen(el) {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 &&
           r.bottom > 24 && r.top < innerHeight - 24;
  }

  function paint() {
    const st = steps[i];
    let el = st.el ? $(st.el) : null;
    /* برّه الشاشة؟ نجيبه الأول. ولو فضل برّه (مفيش سكرول) نعدّي
       الخطوة بدل ما نأشّر على حتة مش موجودة. */
    if (el && !onScreen(el)) {
      try { el.scrollIntoView({block: 'center', behavior: 'instant'}); }
      catch (e) { el.scrollIntoView(); }
      if (!onScreen(el)) el = null;
    }
    const W = innerWidth, H = innerHeight;
    const b = el ? box(el) : {x: W / 2, y: H / 2, w: 0, h: 0};

    /* أربع لوحات: فوق · تحت · يمين · شمال.
       `left` صريح مش `inset-inline-start`: الصفحة RTL فالمنطقي
       بيتقلب لليمين، والأرقام دي من `getBoundingClientRect` يعني
       من الشمال — أول قياس اللوحة وقعت عند ‎−15‎. */
    const put = (n, x, y, w, h) => {
      const d = live.querySelector('.tdim.' + n);
      d.style.cssText = `left:${x}px; top:${y}px;` +
        `width:${Math.max(0, w)}px; height:${Math.max(0, h)}px`;
    };
    put('t', 0, 0, W, b.y);
    put('b', 0, b.y + b.h, W, H - (b.y + b.h));
    put('s', 0, b.y, b.x, b.h);
    put('e', b.x + b.w, b.y, W - (b.x + b.w), b.h);

    const ring = live.querySelector('.tring');
    ring.hidden = !el;
    if (el) ring.style.cssText =
      `left:${b.x}px; top:${b.y}px; width:${b.w}px; height:${b.h}px`;

    const tip = live.querySelector('.ttip');
    tip.style.maxHeight = Math.max(120, H - 24) + 'px';
    tip.querySelector('h3').textContent = T('tour.' + st.k + '.t');
    tip.querySelector('p').textContent  = T('tour.' + st.k + '.b');
    tip.querySelector('.tnum').textContent = (i + 1) + ' / ' + steps.length;
    tip.querySelector('.tback').disabled = i === 0;
    tip.querySelector('.tnext').textContent =
      i === steps.length - 1 ? 'يلا نبدأ' : 'اللي بعده';

    // مكان الفقاعة: تحت العنصر، وفوقه لو مفيش مكان
    tip.style.cssText = '';
    const th = tip.offsetHeight || 170, tw = tip.offsetWidth || 330;
    if (!el) {
      tip.style.top = Math.round((H - th) / 2) + 'px';
      tip.style.left = Math.round((W - tw) / 2) + 'px';
    } else {
      const under = b.y + b.h + 12;
      /* `Math.max(12, …)` لوحدها مابتمنعش الخروج من **تحت**:
         عنصر قاعه تحت الحافة بيدّي قمّة ٦٤٢ وفقاعة ١٩٠ = ٨٣٢
         في شاشة ٦٩٤ — الزراير بتختفي والمستخدم بيفضل على Enter. */
      const top = under + th < H ? under : b.y - th - 12;
      tip.style.top = Math.round(
        Math.min(Math.max(12, top), Math.max(12, H - th - 12))) + 'px';
      const x = Math.min(Math.max(12, b.x + b.w / 2 - tw / 2), W - tw - 12);
      tip.style.left = Math.round(x) + 'px';
    }
  }

  function go(n) {
    if (n < 0 || n >= steps.length) return end();
    i = n;
    paint();
  }

  function end() {
    if (!live) return;
    removeEventListener('resize', paint);
    removeEventListener('keydown', key, true);
    live.remove();
    live = null;
    try { localStorage.setItem(KEY, '1'); } catch (e) { /* خاص */ }
  }

  function key(e) {
    if (!live) return;
    if (e.key === 'Escape') { e.stopPropagation(); end(); }
    else if (e.key === 'ArrowLeft') go(i + 1);   // RTL: شمال = قدّام
    else if (e.key === 'ArrowRight') go(i - 1);
    else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(i + 1); }
  }

  function start() {
    if (live) return;
    // المونتاج لازم يكون هو الظاهر، وإلا بنأشّر على عناصر مخفية
    const home = $('#v-home');
    if (home && !home.hidden && window.hmClose) window.hmClose();
    const x = $('#toolX');
    if (x && !$('#toolPane').hidden) x.click();

    steps = STEPS.filter(s => {
      if (!s.el) return true;
      const el = $(s.el);
      return el && el.getBoundingClientRect().width > 0;
      // مكان العنصر بيتفحص في `paint` كمان: الشاشة بتتغيّر
      // بين الخطوة والتانية (لوحة بتتفتح، سكرول بيتحرّك).
    });
    if (steps.length < 2) return;             // الصفحة مش جاهزة

    live = document.createElement('div');
    live.id = 'tourOv';
    live.setAttribute('role', 'dialog');
    live.setAttribute('aria-modal', 'true');
    live.setAttribute('aria-label', 'جولة سريعة في الأداة');
    live.innerHTML =
      '<div class="tdim t"></div><div class="tdim b"></div>' +
      '<div class="tdim s"></div><div class="tdim e"></div>' +
      '<div class="tring" hidden></div>' +
      '<div class="ttip"><span class="tnum"></span>' +
      '<h3></h3><p></p><div class="trow">' +
      '<button type="button" class="mini tskip">تخطي</button>' +
      '<span class="grow"></span>' +
      '<button type="button" class="mini tback">اللي قبله</button>' +
      '<button type="button" class="go tnext">اللي بعده</button>' +
      '</div></div>';
    document.body.appendChild(live);

    live.querySelector('.tskip').onclick = end;
    live.querySelector('.tback').onclick = () => go(i - 1);
    live.querySelector('.tnext').onclick = () => go(i + 1);
    live.querySelectorAll('.tdim').forEach(d => d.onclick = () => go(i + 1));
    addEventListener('resize', paint);
    addEventListener('keydown', key, true);
    go(0);
    live.querySelector('.tnext').focus({preventScroll: true});
  }

  function panelOpen() {
    return [...document.querySelectorAll('[role="dialog"]')]
      .some(d => d.id !== 'intro' && d.getClientRects().length > 0);
  }

  function maybeFirstRun() {
    let seen = '1';
    try { seen = localStorage.getItem(KEY); } catch (e) { /* خاص */ }
    if (seen) return;
    /* الافتتاحية تسع ثواني وبتغطّي الشاشة. الجولة بتستنى لحد ما
       تمشي — بتسأل كل نص ثانية بدل ما تتعلّق بحدث منها. */
    let tries = 0;
    const t = setInterval(() => {
      const intro = document.getElementById('intro');
      if (!intro || intro.hidden || !intro.isConnected) {
        /* فيه لوحة مفتوحة؟ استنى. الجولة كانت بتنزل فوق «مشروع
           جديد» وتبلع كل الضغطات من تحتها. */
        if (panelOpen()) return;
        clearInterval(t);
        setTimeout(() => panelOpen() ? maybeFirstRun() : start(), 700);
      } else if (++tries > 40) clearInterval(t);
    }, 500);
  }

  function bind() {
    const b = $('#tourBtn');
    if (b) b.onclick = () => {
      try { localStorage.removeItem(KEY); } catch (e) { /* خاص */ }
      start();
    };
    maybeFirstRun();
  }

  if (document.readyState === 'loading')
    document.addEventListener('DOMContentLoaded', bind);
  else bind();

  window.vwTour = start;
})();
