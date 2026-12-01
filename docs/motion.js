/* European IPO Tracker: motion.
   Follows the FANTASYWH app: numbers count up with an ease-out cubic when they first appear,
   blocks fade and rise into view with a short stagger, charts draw in, pages fade between each other.
   Safety: motion only switches on when the <head> script added html.motion (no reduced-motion
   preference, IntersectionObserver available). If the browser never paints a frame, or this file
   fails, CSS fallbacks reveal everything, and every count-up ends on the published text. */
(function () {
  var root = document.documentElement;
  if (!root.classList.contains('motion')) return;

  var REVEAL = '.hm-head > *, .kf li, .exh, .hm-cta, .hm-about, #overview > :not(.kpis), .kpi, .sec-h, .card';
  var COUNT = '.kf b, .kpi b, .stat b';
  var FIGS = '.fig, .hm-pic';

  function revealAll() {
    document.querySelectorAll(REVEAL).forEach(function (el) { el.classList.add('in'); });
    document.querySelectorAll(FIGS).forEach(function (el) { el.classList.add('go', 'done'); });
    root.classList.add('settled');
  }

  // If animation frames never run (hidden tab, some in-app browsers), show everything at once.
  var painted = false;
  requestAnimationFrame(function () { painted = true; });
  setTimeout(function () { if (!painted) revealAll(); }, 1200);

  // ---------- count-up: animate the first number in the text, keep everything else as published
  var MINUS = '−';
  function prepCount(el) {
    var text = el.textContent, m = text.match(/([+−-]?)(\d+(?:\.\d+)?)/);
    if (!m) return null;
    var dec = (m[2].split('.')[1] || '').length;
    var val = parseFloat(m[2]) * (m[1] === MINUS || m[1] === '-' ? -1 : 1);
    return { el: el, text: text, pre: text.slice(0, m.index), post: text.slice(m.index + m[0].length), val: val, dec: dec, plus: m[1] === '+' };
  }
  function fmt(c, v) {
    var s = Math.abs(v).toFixed(c.dec), zero = Number(s) === 0;
    var sign = zero ? '' : v < 0 ? MINUS : c.plus ? '+' : '';
    return c.pre + sign + s + c.post;
  }
  function countUp(c) {
    var D = 900, t0 = performance.now();
    c.el.setAttribute('aria-label', c.text);
    (function tick(now) {
      var k = Math.min(1, ((now || performance.now()) - t0) / D), e = 1 - Math.pow(1 - k, 3);
      c.el.textContent = k < 1 ? fmt(c, c.val * e) : c.text;
      if (k < 1) requestAnimationFrame(tick);
    })(t0);
    setTimeout(function () { c.el.textContent = c.text; }, D + 150);   // always land on the exact figure
  }

  // ---------- reveal and draw-in on first sight
  function stagger(list) {
    var groups = new Map();
    list.forEach(function (el) {
      var p = el.parentElement, i = groups.get(p) || 0;
      el.style.setProperty('--d', Math.min(i, 5) * 70 + 'ms');
      groups.set(p, i + 1);
    });
  }
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (en) {
      if (!en.isIntersecting) return;
      var el = en.target;
      io.unobserve(el);
      if (el._count) countUp(el._count);
      else if (el.matches(FIGS)) { el.classList.add('go'); setTimeout(function () { el.classList.add('done'); }, 1400); }
      else { el.classList.add('in'); setTimeout(function () { el.style.transition = 'none'; el.style.opacity = '1'; el.style.transform = 'none'; }, 1300); }  // hard stop if the animation clock is frozen
    });
  }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });

  function start() {
    var rev = Array.prototype.slice.call(document.querySelectorAll(REVEAL));
    stagger(rev);
    rev.forEach(function (el) { io.observe(el); });
    document.querySelectorAll(FIGS).forEach(function (el) { io.observe(el); });
    document.querySelectorAll(COUNT).forEach(function (el) {
      var c = prepCount(el); if (!c) return;
      el._count = c; io.observe(el);
    });
    setTimeout(function () { root.classList.add('settled'); }, 3000);
  }

  // ---------- sliding underline for the dashboard tabs
  function tabs() {
    var bar = document.querySelector('.tabs'); if (!bar) return;
    var ind = document.createElement('i'); ind.className = 'tab-ind'; ind.setAttribute('aria-hidden', 'true');
    bar.appendChild(ind); bar.classList.add('ind');
    var place = function () {
      var on = bar.querySelector('a.on'); if (!on) return;
      ind.style.transform = 'translateX(' + on.offsetLeft + 'px)';
      ind.style.width = on.offsetWidth + 'px';
    };
    new MutationObserver(place).observe(bar, { attributes: true, subtree: true, attributeFilter: ['class'] });
    addEventListener('resize', place);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(place);
    place();
  }

  // ---------- page fade between the note and the dashboard
  function pages() {
    document.addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('a[href]'); if (!a) return;
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0 || a.target === '_blank') return;
      var url = new URL(a.getAttribute('href'), location.href);
      if (url.origin !== location.origin || url.pathname === location.pathname) return;
      e.preventDefault();
      root.classList.add('leaving');
      setTimeout(function () { location.href = url.href; }, 200);
    });
    addEventListener('pageshow', function (e) { if (e.persisted) root.classList.remove('leaving'); });
  }

  root.classList.add('mo-js');
  start(); tabs(); pages();
})();
