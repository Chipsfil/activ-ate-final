/**
 * motion.js – interface behaviour that is purely visual.
 *
 * It never calls the API, never changes data and does not depend on any page
 * script: it only watches the DOM (clicks, toasts, dialogs, loading states) and
 * adds classes/animations. Removing this file leaves the app fully working.
 *
 *  1. Light/dark toggle (stored per browser, circular reveal via View Transitions)
 *  2. Icon swaps with a blurred crossfade (menu ☰ ↔ ✕, theme ☾ ↔ ☀)
 *  3. Pulse to confirm – the button you pressed pulses when the save succeeded,
 *     and shakes briefly on an error
 *  4. Expand the same element – dialogs grow out of the button that opened them
 *  5. Doherty threshold – a thin progress bar appears immediately while anything
 *     is loading, and links are prefetched on hover
 *  6. Horizontal scrollers – soft edge masks and a rubber band past the edge
 *  7. ASCII heartbeat on the waiting page
 *  8. Gliding indicators – the selected tab and the sidebar hover glide between items
 *  9. Spotlight – card edges light up under the pointer (desktop)
 * 10. Number ticker – KPI digits rise one after another; loaded content
 *     crossfades in where a skeleton was
 */

const root = document.documentElement;
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
const systemDark = matchMedia('(prefers-color-scheme: dark)');

const svg = (paths, cls) =>
  `<svg class="${cls}" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
const MOON = '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>';
const SUN = '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4"/>';
const CLOSE = '<path d="M6 6l12 12M18 6L6 18"/>';
const phone = matchMedia('(max-width: 640px)');
const finePointer = matchMedia('(hover: hover) and (pointer: fine)');

/* ------------------------------------------------------------ 1. Theme */
const isDark = () => (root.dataset.theme ? root.dataset.theme === 'dark' : systemDark.matches);

function syncTheme() {
  const dark = isDark();
  document.querySelectorAll('[data-theme-toggle]').forEach((b) => {
    b.dataset.swap = dark ? 'b' : 'a';
    b.setAttribute('aria-label', dark ? 'Switch to light mode' : 'Switch to dark mode');
    const label = b.querySelector('.label');
    if (label) label.textContent = dark ? 'Light mode' : 'Dark mode';
  });
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = dark ? '#14161f' : '#0B132B';
}

function setTheme(next, origin) {
  const apply = () => {
    root.dataset.theme = next;
    try { localStorage.setItem('activate.theme', next); } catch { /* storage blocked */ }
    syncTheme();
  };
  if (!document.startViewTransition || reduceMotion.matches) { apply(); return; }
  const r = origin?.getBoundingClientRect();
  const x = r ? r.left + r.width / 2 : innerWidth / 2;
  const y = r ? r.top + r.height / 2 : 0;
  const end = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  const vt = document.startViewTransition(apply);
  vt.ready.then(() => {
    root.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${end}px at ${x}px ${y}px)`] },
      { duration: 480, easing: 'cubic-bezier(.3,.7,.2,1)', pseudoElement: '::view-transition-new(root)' },
    );
  }).catch(() => {});
}

const toggleInner = `<span class="ic-swap">${svg(MOON, 'ic-a')}${svg(SUN, 'ic-b')}</span>`;

function enhanceSidebar() {
  const side = document.getElementById('sidebar');
  if (!side) return;
  const foot = side.querySelector('.sidebar-foot .nav');
  if (foot && !foot.querySelector('[data-theme-toggle]')) {
    foot.insertAdjacentHTML('afterbegin', `<button type="button" class="theme-toggle" data-theme-toggle>${toggleInner}<span class="label">Dark mode</span></button>`);
    syncTheme();
  }
  const menu = side.querySelector('.menu-toggle');
  if (menu && !menu.querySelector('.ic-close')) menu.insertAdjacentHTML('beforeend', svg(CLOSE, 'ic-close'));
  setupNavHover(side.querySelector('#nav-main'));
}

function setupTheme() {
  const side = document.getElementById('sidebar');
  if (side) {
    enhanceSidebar();
    new MutationObserver(enhanceSidebar).observe(side, { childList: true });
  } else {
    const fab = `<button type="button" class="theme-fab" data-theme-toggle>${toggleInner}</button>`;
    const topbar = document.querySelector('.topbar');
    if (topbar) topbar.insertAdjacentHTML('beforeend', fab);   // onboarding: sits in the top bar
    else document.body.insertAdjacentHTML('beforeend', fab);
  }
  syncTheme();
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-theme-toggle]');
    if (b) setTheme(isDark() ? 'light' : 'dark', b);
  });
  systemDark.addEventListener('change', syncTheme);
}

/* ------------------------------------------------- 3. Pulse to confirm */
let lastHit = null;
let lastHitAt = 0;
const remember = (el) => { if (el) { lastHit = el; lastHitAt = performance.now(); } };
document.addEventListener('pointerdown', (e) => remember(e.target.closest('button, .btn, .chip, .pill, [role="switch"], a')), true);
document.addEventListener('submit', (e) => remember(e.submitter || e.target.querySelector('[type="submit"]')), true);
document.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') remember(document.activeElement?.closest?.('button, .btn, [role="switch"]'));
}, true);

function recentTarget(maxAge = 8000) {
  return lastHit && lastHit.isConnected && performance.now() - lastHitAt < maxAge ? lastHit : null;
}

function play(el, cls) {
  if (!el || reduceMotion.matches) return;
  const pos = getComputedStyle(el).position;
  if (pos === 'static') el.style.position = 'relative';
  el.classList.remove(cls);
  void el.offsetWidth;                       // restart the animation
  el.classList.add(cls);
  el.addEventListener('animationend', function done(ev) {
    if (ev.target !== el) return;
    el.classList.remove(cls);
    if (pos === 'static') el.style.position = '';
    el.removeEventListener('animationend', done);
  });
}

/* ------------------------------------- 4. Expand the same element (dialogs) */
function onDialogOpen(dialog) {
  if (reduceMotion.matches) return;
  if (phone.matches) {                       // phones: the dialog is a bottom sheet that slides up
    dialog.animate([{ transform: 'translateY(100%)' }, { transform: 'none' }], { duration: 420, easing: 'cubic-bezier(.2,.9,.25,1)' });
    return;
  }
  const from = recentTarget(900);
  if (!from || dialog.contains(from)) return;
  const d = dialog.getBoundingClientRect();
  const t = from.getBoundingClientRect();
  if (!t.width || !d.width) return;
  dialog._from = from;
  from.classList.add('is-expanded-from');
  const ease = 'cubic-bezier(.2,.9,.25,1)';
  dialog.animate([
    { transformOrigin: 'top left', transform: `translate(${t.left - d.left}px, ${t.top - d.top}px) scale(${t.width / d.width}, ${t.height / d.height})`, opacity: 0.4 },
    { transformOrigin: 'top left', transform: 'none', opacity: 1 },
  ], { duration: 380, easing: ease });
  [...dialog.children].forEach((c) => c.animate([{ opacity: 0 }, { opacity: 0, offset: 0.35 }, { opacity: 1 }], { duration: 380, easing: 'ease-out' }));
}

function onDialogClose(dialog) {
  const from = dialog._from;
  if (from) {
    from.classList.remove('is-expanded-from');
    dialog._from = null;
    remember(from);                          // a save toast after closing pulses the opening button
  }
}

const dialogObserver = new MutationObserver((list) => {
  list.forEach((m) => {
    const d = m.target;
    if (d.tagName !== 'DIALOG') return;
    if (d.open) onDialogOpen(d); else onDialogClose(d);
  });
});
const watched = new WeakSet();
function watchDialogs() {
  document.querySelectorAll('dialog').forEach((d) => {
    if (watched.has(d)) return;
    watched.add(d);
    dialogObserver.observe(d, { attributes: true, attributeFilter: ['open'] });
  });
}

/* ------------------------------------------- 5. Doherty: instant feedback */
const bar = document.createElement('div');
bar.className = 'loadbar';
bar.setAttribute('aria-hidden', 'true');
let barOn = false;
let barTimer = 0;
const BUSY = '.main .skeleton, [aria-busy="true"], .spinner:not(.waiting-pulse > .spinner), .typing';

function setBar(on) {
  if (on === barOn) return;
  barOn = on;
  clearTimeout(barTimer);
  if (on) {
    bar.classList.remove('is-done');
    void bar.offsetWidth;
    bar.classList.add('is-on');
  } else {
    bar.classList.remove('is-on');
    bar.classList.add('is-done');
    barTimer = setTimeout(() => bar.classList.remove('is-done'), 450);
  }
}
const updateBar = () => setBar(!!document.querySelector(BUSY));

// Feedback right on click when leaving the page, and prefetch pages on hover.
const prefetched = new Set();
const internalPage = (a) => a && a.origin === location.origin && /\.html$/.test(a.pathname) && !a.target && !a.hasAttribute('download');
document.addEventListener('click', (e) => {
  const a = e.target.closest('a[href]');
  if (!internalPage(a) || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
  if (a.pathname === location.pathname && a.hash) return;
  setBar(true);
  document.body.classList.add('is-leaving');
});
['pointerenter', 'focusin'].forEach((type) => document.addEventListener(type, (e) => {
  const a = e.target.closest?.('a[href]');
  if (!internalPage(a) || prefetched.has(a.pathname)) return;
  prefetched.add(a.pathname);
  const link = document.createElement('link');
  link.rel = 'prefetch';
  link.href = a.pathname;
  document.head.appendChild(link);
}, true));
addEventListener('pageshow', () => { document.body.classList.remove('is-leaving'); setBar(!!document.querySelector(BUSY)); });

/* ----------------------------------- 6. Scrollers: edge masks + rubber band */
const scrollers = new WeakSet();
const scrollerList = [];
const rubber = (d, max = 56) => Math.sign(d) * max * (1 - Math.exp(-Math.abs(d) / (max * 1.6)));

function fades(el) {
  const max = el.scrollWidth - el.clientWidth;
  el.style.setProperty('--fade-l', el.scrollLeft > 2 ? '32px' : '0px');
  el.style.setProperty('--fade-r', el.scrollLeft < max - 2 ? '32px' : '0px');
}

function setupScroller(el) {
  if (scrollers.has(el)) return;
  scrollers.add(el);
  scrollerList.push(el);
  el.classList.add('rubber');
  el.addEventListener('scroll', () => fades(el), { passive: true });
  new ResizeObserver(() => fades(el)).observe(el);
  if (el.firstElementChild) new ResizeObserver(() => fades(el)).observe(el.firstElementChild);
  fades(el);

  let pull = 0;
  let release = 0;
  const atStart = () => el.scrollLeft <= 0;
  const atEnd = () => el.scrollLeft >= el.scrollWidth - el.clientWidth - 1;
  const show = (raw) => { el.classList.add('is-pulling'); el.style.translate = `${rubber(raw)}px 0`; };
  const reset = () => { pull = 0; el.classList.remove('is-pulling'); el.style.translate = ''; };

  el.addEventListener('wheel', (e) => {
    if (reduceMotion.matches || el.scrollWidth <= el.clientWidth) return;
    const dx = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : (e.shiftKey ? e.deltaY : 0);
    if (!dx) return;
    if ((dx < 0 && atStart()) || (dx > 0 && atEnd()) || pull) {
      pull -= dx;
      if ((pull > 0 && !atStart()) || (pull < 0 && !atEnd())) pull = 0;
      show(pull);
      clearTimeout(release);
      release = setTimeout(reset, 120);
    }
  }, { passive: true });

  let sx = 0; let sy = 0; let tracking = false;
  el.addEventListener('touchstart', (e) => { sx = e.touches[0].clientX; sy = e.touches[0].clientY; tracking = true; }, { passive: true });
  el.addEventListener('touchmove', (e) => {
    if (!tracking || reduceMotion.matches) return;
    const dx = e.touches[0].clientX - sx;
    const dy = e.touches[0].clientY - sy;
    if (Math.abs(dx) < Math.abs(dy)) return;
    if ((dx > 0 && atStart()) || (dx < 0 && atEnd())) show(dx * 0.8);
  }, { passive: true });
  const end = () => { tracking = false; reset(); };
  el.addEventListener('touchend', end, { passive: true });
  el.addEventListener('touchcancel', end, { passive: true });
}
const scanScrollers = () => {
  document.querySelectorAll('.scroller, .table-wrap').forEach(setupScroller);
  scrollerList.forEach((el) => { if (el.isConnected) fades(el); });   // content may have changed
};


/* --------------------------------------------- 8. Gliding indicators */
function setupSeg(seg) {
  if (seg.querySelector(':scope > .seg-thumb')) return;
  const thumb = document.createElement('span');
  thumb.className = 'seg-thumb';
  thumb.setAttribute('aria-hidden', 'true');
  seg.prepend(thumb);
  seg.classList.add('has-thumb');
  const place = () => {
    const on = seg.querySelector(':scope > button[aria-selected="true"]');
    if (!on) { thumb.style.opacity = '0'; return; }
    thumb.style.opacity = '';
    thumb.style.width = `${on.offsetWidth}px`;
    thumb.style.height = `${on.offsetHeight}px`;
    thumb.style.transform = `translate(${on.offsetLeft}px, ${on.offsetTop}px)`;
  };
  place();
  requestAnimationFrame(() => requestAnimationFrame(() => thumb.classList.add('is-ready')));
  new MutationObserver(place).observe(seg, { attributes: true, subtree: true, attributeFilter: ['aria-selected'] });
  new ResizeObserver(place).observe(seg);
}

function setupNavHover(nav) {
  if (!nav || nav.querySelector('.nav-hover')) return;
  const pill = document.createElement('span');
  pill.className = 'nav-hover';
  pill.setAttribute('aria-hidden', 'true');
  nav.prepend(pill);
  nav.classList.add('has-hover-pill');
  nav.addEventListener('pointerover', (e) => {
    const a = e.target.closest('a');
    if (!a || !nav.contains(a) || !finePointer.matches) return;
    const jump = !nav.classList.contains('is-hovering');   // first entry: appear in place, then glide
    if (jump) pill.style.transition = 'none';
    pill.style.transform = `translateY(${a.offsetTop}px)`;
    pill.style.height = `${a.offsetHeight}px`;
    if (jump) { void pill.offsetWidth; pill.style.transition = ''; }
    nav.classList.add('is-hovering');
  });
  nav.addEventListener('pointerleave', () => nav.classList.remove('is-hovering'));
}

/* ------------------------------------------------------ 9. Spotlight */
let litEl = null;
const unlit = () => { litEl?.classList.remove('is-lit'); litEl = null; };
document.addEventListener('pointermove', (e) => {
  if (!finePointer.matches || reduceMotion.matches) return;
  const el = e.target.closest?.('.card:not(.card--dark):not(.card--flush), .kpi') || null;
  if (el !== litEl) { unlit(); if (el) { litEl = el; el.classList.add('is-lit'); } }
  if (el) {
    const r = el.getBoundingClientRect();
    el.style.setProperty('--mx', `${e.clientX - r.left}px`);
    el.style.setProperty('--my', `${e.clientY - r.top}px`);
  }
}, { passive: true });
document.documentElement.addEventListener('pointerleave', unlit);

/* ------------------------------------- 10. Number ticker & crossfades */
function splitDigits(el) {
  if (el.dataset.split === el.textContent) return;          // already ours
  let i = 0;
  [...el.childNodes].forEach((n) => {
    if (n.nodeType !== 3 || !n.textContent.trim()) return;
    const frag = document.createDocumentFragment();
    for (const ch of n.textContent) {
      if (ch === ' ') { frag.append(' '); continue; }
      const span = document.createElement('span');
      span.className = 'digit';
      span.style.setProperty('--i', i++);
      span.textContent = ch;
      frag.append(span);
    }
    n.replaceWith(frag);
  });
  el.dataset.split = el.textContent;                           // the text itself never changes
}
const scanDigits = () => { if (!reduceMotion.matches) document.querySelectorAll('.kpi-value').forEach(splitDigits); };

function crossfade(m) {
  if (reduceMotion.matches) return;
  const hadSkeleton = [...m.removedNodes].some((n) => n.nodeType === 1 && (n.classList.contains('skeleton') || n.querySelector?.('.skeleton')));
  if (!hadSkeleton) return;
  let k = 0;
  m.addedNodes.forEach((n) => {
    if (n.nodeType !== 1 || n.classList.contains('kpi') || k > 10) return;
    n.animate([{ opacity: 0, transform: 'translateY(4px)' }, { opacity: 1, transform: 'none' }],
      { duration: 280, delay: k++ * 35, easing: 'cubic-bezier(.16,1,.3,1)', fill: 'backwards' });
  });
}
const scanSegs = () => document.querySelectorAll('.seg, .tabs-inline').forEach(setupSeg);

/* --------------------------------------------- 7. ASCII heartbeat (waiting) */
function asciiPulse(el) {
  const tile = [
    '             /\\             ',
    '______/\\____/  \\  ____/\\____',
    '                \\/          ',
  ];
  let offset = 0;
  const draw = () => {
    const cols = Math.max(20, Math.floor(el.clientWidth / 7.8));
    const reps = Math.ceil((cols + offset) / tile[0].length) + 1;
    el.textContent = tile.map((line) => line.repeat(reps).slice(offset, offset + cols)).join('\n');
  };
  draw();
  if (reduceMotion.matches) return;
  setInterval(() => {
    if (document.hidden) return;
    offset = (offset + 1) % tile[0].length;
    draw();
  }, 75);
  new ResizeObserver(draw).observe(el);
}

/* ------------------------------------------------------- DOM watching */
let queued = false;
function onDomChange(list) {
  for (const m of list) {
    for (const n of m.addedNodes) {
      if (n.nodeType !== 1) continue;
      if (n.classList.contains('toast')) {
        const target = recentTarget();
        play(target, n.classList.contains('toast--error') ? 'is-shaking' : 'is-confirmed');
      }
    }
    if (m.type === 'childList') crossfade(m);
    // an inline form error appeared → shake the submit button of that form
    if (m.type === 'attributes' && m.target.classList?.contains('form-error') && !m.target.hidden) {
      play(m.target.closest('form')?.querySelector('[type="submit"]'), 'is-shaking');
    }
  }
  if (queued) return;
  queued = true;
  requestAnimationFrame(() => { queued = false; updateBar(); scanScrollers(); watchDialogs(); scanSegs(); scanDigits(); });
}

function start() {
  document.body.prepend(bar);
  setupTheme();
  watchDialogs();
  scanScrollers();
  scanSegs();
  scanDigits();
  document.querySelectorAll('.ascii-pulse').forEach(asciiPulse);
  new MutationObserver(onDomChange).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden', 'aria-busy'] });
  updateBar();
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
else start();
