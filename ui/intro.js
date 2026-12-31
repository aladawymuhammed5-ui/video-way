/* ===================================================================
   الافتتاحية — تسع ثواني، مرة واحدة في كل تشغيل للأداة.

   «مرة واحدة في كل تشغيل» مش معناها أول مرة في عمر الجهاز، ولا كل
   ريفرش. السيرفر بيولّد `boot` جديد كل مرة يشتغل، والصفحة بتفتكر
   آخر `boot` شافت فيه الافتتاحية. يعني:
     · تشغيل جديد للأداة (أو نسخة متنزّلة لسه)  ← بتشتغل
     · فتح مشروع، رجوع للمحرّر، تبديل تبويب      ← مابتشتغلش
     · ريفرش للصفحة والسيرفر زي ما هو            ← مابتشتغلش

   وهي محمّلة من `index.html` بس. `engine.html` مستند تاني بيترسم
   منه الرندر والمعاينة — فمستحيل تظهر في فيديو ناتج.

   أي حاجة تقع (ملف ناقص · JSON مكسور · مفيش نت) بتتبلع في صمت
   والمحرّر بيكمّل شغله: الافتتاحية مالهاش حق توقف الشغل.
   =================================================================== */

(() => {
  "use strict";

  const KEY = "vw.intro.boot";
  const SKEY = "vw.intro.sound";
  const SRC = "/assets/intro/intro.json";

  let CFG = null;        // محتوى intro.json
  let EL = null;         // جذر الافتتاحية
  let RAF = 0;           // رقم الفريم الجاري
  let T0 = 0;            // بداية الحساب
  let PAUSED = 0;        // لحظة التوقيف، أو صفر
  let LOST = 0;          // مجموع الوقت المتوقّف
  let DONE = false;
  let RUN = 0;           // رقم التشغيل الجاري — الحلقة القديمة ما تلمسش الجديد
  let AC = null;         // AudioContext — بيتعمل عند أول تشغيل بس
  const FIRED = new Set();

  const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let REDUX = false;     // التوقيتات المختصرة اتكتبت مرة واحدة

  /* ---------- أدوات صغيرة ---------- */

  const $ = (s, r) => (r || document).querySelector(s);

  function el(tag, cls, txt) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (txt != null) n.textContent = txt;
    return n;
  }

  /** الوقت الجاري بالثواني، ناقص اللي اتوقّف فيه. */
  function now() {
    const t = PAUSED || performance.now();
    return (t - T0 - LOST) / 1000;
  }

  /* ---------- الصوت: ضوضاء مفلترة، مفيش ولا نغمة ---------- */

  function cue() {
    const s = CFG && CFG.sound;
    if (!s || !s.on) return;
    try {
      if (!AC) AC = new (window.AudioContext || window.webkitAudioContext)();
      if (AC.state === "suspended") AC.resume();   // ممنوع autoplay؟ مايهمّش
      const dur = 0.5;
      const n = AC.sampleRate * dur;
      const buf = AC.createBuffer(1, n, AC.sampleRate);
      const d = buf.getChannelData(0);
      for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / n);
      const src = AC.createBufferSource();
      src.buffer = buf;
      // تمرير منخفض — بيدّي «هواء» مش صفير، ومفيش أي تردّد ثابت
      const f = AC.createBiquadFilter();
      f.type = "lowpass";
      f.frequency.value = 900;
      const g = AC.createGain();
      g.gain.value = s.gain || 0.05;
      g.gain.exponentialRampToValueAtTime(0.0001, AC.currentTime + dur);
      src.connect(f); f.connect(g); g.connect(AC.destination);
      src.start();
    } catch (_) { /* الصوت رفاهية — مايوقفش العرض */ }
  }

  /* ---------- البناء ---------- */

  function build() {
    const root = el("div");
    root.id = "intro";
    root.setAttribute("role", "dialog");
    root.setAttribute("aria-label", "افتتاحية فيديو واي");

    /* الأزرار — موجودة من أول لحظة */
    const bar = el("div"); bar.id = "inBar";
    const skip = el("button", null, (CFG.ui && CFG.ui.skip) || "تخطّي");
    skip.type = "button";
    skip.appendChild(Object.assign(el("kbd", null, "Esc"), {}));
    skip.addEventListener("click", () => end("skip", RUN));
    const snd = el("button"); snd.type = "button";
    const sndTxt = () => {
      snd.textContent = CFG.sound && CFG.sound.on
        ? (CFG.ui.soundOn || "الصوت") : (CFG.ui.soundOff || "مكتوم");
    };
    snd.addEventListener("click", () => {
      CFG.sound.on = !CFG.sound.on;
      try { localStorage.setItem(SKEY, CFG.sound.on ? "1" : "0"); } catch (_) {}
      sndTxt();
      if (CFG.sound.on) cue();
    });
    sndTxt();
    bar.append(skip, snd);
    root.appendChild(bar);

    /* الشاشات */
    for (const sc of CFG.scenes) {
      const d = el("section", "inSc");
      d.dataset.sc = sc.id;

      if (sc.id === "person") {
        const ph = el("div", "inPhoto");
        const im = el("img");
        im.src = sc.image; im.alt = sc.alt || ""; im.decoding = "async";
        ph.appendChild(im);
        d.appendChild(ph);
        d.appendChild(mkTitle(sc));
        d.appendChild(el("p", "inS", sc.sub));

      } else if (sc.id === "copyway") {
        const im = el("img", "inLogo");
        im.src = sc.image; im.alt = sc.alt || ""; im.decoding = "async";
        d.append(im, el("span", "inRule"), el("h2", "inT", sc.title),
                 el("p", "inS", sc.sub));

      } else {
        d.appendChild(el("h2", "inT", sc.title));
        const wrap = el("div", "inCards");
        for (const c of (CFG.courses || [])) wrap.appendChild(mkCard(c));
        d.appendChild(wrap);
      }
      root.appendChild(d);
    }

    const pr = el("div"); pr.id = "inProg"; pr.appendChild(el("i"));
    root.appendChild(pr);
    return root;
  }

  function mkTitle(sc) {
    if (!sc.href) return el("h2", "inT", sc.title);
    const a = el("a", "inT", sc.title);
    a.href = sc.href; a.target = "_blank"; a.rel = "noopener noreferrer";
    hold(a);
    return a;
  }

  function mkCard(c) {
    // لو مفيش رابط متحقّق منه: كارت بنفس التصميم من غير رابط مكسور
    const n = el(c.href ? "a" : "div", "inCard");
    if (c.href) {
      n.href = c.href; n.target = "_blank"; n.rel = "noopener noreferrer";
    } else {
      n.dataset.nolink = "1";
    }
    if (c.cover) {
      const im = el("img");
      im.src = c.cover; im.alt = ""; im.loading = "eager"; im.decoding = "async";
      im.addEventListener("error", () => im.remove());   // غلاف ناقص؟ الكارت يفضل
      n.appendChild(im);
    }
    n.append(el("b", null, c.title), el("i", null, c.en || ""));
    hold(n);
    return n;
  }

  /** الوقت بيقف طول ما المؤشر أو التركيز على العنصر. */
  function hold(n) {
    n.addEventListener("pointerenter", pause);
    n.addEventListener("pointerleave", resume);
    n.addEventListener("focus", pause);
    n.addEventListener("blur", resume);
  }

  function pause() { if (!PAUSED && !DONE) PAUSED = performance.now(); }
  function resume() {
    if (!PAUSED) return;
    LOST += performance.now() - PAUSED;
    PAUSED = 0;
  }

  /* ---------- التشغيل ---------- */

  function tick(run) {
    if (DONE || run !== RUN) return;
    const t = now();
    const total = CFG.total || 9;

    for (const sc of CFG.scenes) {
      const d = $(`.inSc[data-sc="${sc.id}"]`, EL);
      if (!d) continue;
      const on = t >= sc.from && t < sc.to;
      if (on !== d.classList.contains("on")) {
        d.classList.toggle("on", on);
        if (on) {
          EL.classList.toggle("lite", sc.id === "copyway");
          if (!FIRED.has(sc.id)) { FIRED.add(sc.id); cue(); }
        }
      }
      if (!on) continue;

      const lt = t - sc.from;                 // الوقت جوه الشاشة
      const at = sc.at || {};
      show(d, ".inT", lt >= (at.title || 0));
      show(d, ".inS", lt >= (at.sub != null ? at.sub : 99));
      show(d, ".inRule", lt >= (at.title || 0));

      if (sc.id === "courses" && lt >= (at.cards || 0)) {
        const cards = d.querySelectorAll(".inCard");
        const st = sc.stagger || 0.08;
        cards.forEach((c, i) => {
          if (lt >= (at.cards || 0) + i * st) c.classList.add("show");
        });
      }
    }

    const b = $("#inProg i", EL);
    if (b) b.style.width = Math.min(100, (t / total) * 100) + "%";

    if (t >= total) return end("done", run);
    RAF = requestAnimationFrame(() => tick(run));
  }

  function show(root, sel, yes) {
    const n = root.querySelector(sel);
    if (n && yes) n.classList.add("show");
  }

  function onKey(e) {
    if (e.key === "Escape") { e.preventDefault(); end("esc", RUN); }
  }

  function end(why, run) {
    if (DONE) return;
    if (run !== undefined && run !== RUN) return;   // حلقة قديمة — ما تلمسش الجديد
    DONE = true;
    cancelAnimationFrame(RAF);
    document.removeEventListener("keydown", onKey, true);
    try { if (AC) { AC.close(); AC = null; } } catch (_) {}
    if (EL) {
      EL.classList.add("out");
      setTimeout(() => { EL && EL.remove(); EL = null; }, 460);
    }
    // التركيز يرجع للمحرّر، مش ضايع في عنصر اتشال
    const back = document.querySelector("#tools .tab, header button") || document.body;
    try { back.focus({ preventScroll: true }); } catch (_) {}
    document.documentElement.classList.remove("introOn");
    void why;
  }

  /* ---------- البداية ---------- */

  async function play() {
    if (!CFG) CFG = await load();
    if (!CFG) return;
    // لو فيه واحدة شغّالة، أوقفها فورًا. من غير كده حلقتها بتكمّل
    // وتشيل العنصر الجديد عند الثانية التاسعة — والشاشة بتبقى سودا.
    RUN++;
    cancelAnimationFrame(RAF);
    document.removeEventListener("keydown", onKey, true);
    if (EL) { EL.remove(); EL = null; }
    const run = RUN;
    DONE = false; FIRED.clear(); LOST = 0; PAUSED = 0;
    EL = build();
    document.body.appendChild(EL);
    document.documentElement.classList.add("introOn");
    document.addEventListener("keydown", onKey, true);
    T0 = performance.now();
    if (REDUCED && !REDUX) {
      REDUX = true;
      // «قلّل الحركة»: نفس التلات شاشات، من غير حركة، وأقصر
      CFG.total = Math.min(CFG.total, 6);
      CFG.scenes.forEach((s, i) => { s.from = i * 2; s.to = i * 2 + 2; });
    }
    RAF = requestAnimationFrame(() => tick(run));
  }

  async function load() {
    try {
      const r = await fetch(SRC, { cache: "no-store" });
      if (!r.ok) return null;
      const j = await r.json();
      if (!j || !Array.isArray(j.scenes) || !j.scenes.length) return null;
      j.ui = j.ui || {};
      j.sound = j.sound || { on: false };
      try {
        const s = localStorage.getItem(SKEY);
        if (s !== null) j.sound.on = s === "1";
      } catch (_) {}
      return j;
    } catch (_) { return null; }   // مفيش ملف أو مكسور؟ الأداة تكمّل
  }

  /** التشغيل التلقائي: مرة واحدة لكل `boot` بيرجّعه السيرفر. */
  async function auto() {
    let boot = null;
    try {
      const r = await fetch("/api/ver", { cache: "no-store" });
      boot = (await r.json()).boot || null;
    } catch (_) { return; }        // السيرفر مش رادّ؟ ما نعرضش حاجة
    if (!boot) return;
    let seen = null;
    try { seen = localStorage.getItem(KEY); } catch (_) {}
    if (seen === boot) return;
    try { localStorage.setItem(KEY, boot); } catch (_) {}
    play();
  }

  window.vwIntro = play;           // «شغّل الافتتاحية» من قائمة المساعدة

  /* قائمة المساعدة — الطريق للافتتاحية بعد ما تعدّي */
  function help() {
    const btn = document.getElementById("helpBtn");
    if (!btn) return;
    let menu = null;
    const close = () => { if (menu) { menu.remove(); menu = null; } };
    document.addEventListener("click", (e) => {
      if (menu && !menu.contains(e.target) && e.target !== btn) close();
    });
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      if (menu) return close();
      if (!CFG) CFG = await load();
      menu = el("div"); menu.id = "helpMenu";
      const b = el("button", null, (CFG && CFG.ui.replay) || "شغّل الافتتاحية");
      b.type = "button";
      b.addEventListener("click", () => { close(); play(); });
      menu.appendChild(b);
      if (CFG && CFG.courses && CFG.courses.length) {
        menu.appendChild(el("hr"));
        menu.appendChild(el("div", "hm-h", "ترشيحاتنا لصنّاع المحتوى"));
        for (const c of CFG.courses) {
          if (!c.href) continue;
          const a = el("a", null, c.title);
          a.href = c.href; a.target = "_blank"; a.rel = "noopener noreferrer";
          menu.appendChild(a);
        }
      }
      btn.appendChild(menu);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => { help(); auto(); });
  } else { help(); auto(); }
})();
