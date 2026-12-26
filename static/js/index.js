/* RoboRAM project page */
(() => {
'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const h = (tag, attrs = {}, html = '') => { const e = document.createElement(tag); for (const k in attrs) { if (k === 'class') e.className = attrs[k]; else if (k in e && typeof attrs[k] !== 'string') e[k] = attrs[k]; else e.setAttribute(k, attrs[k]); } if (html) e.innerHTML = html; return e; };
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const fmtDur = s => { s = Math.round(s); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ======================= data ======================= */
const MODELS = [
  { id: 'roboram', name: 'RoboRAM', ours: true },
  { id: 'dp', name: 'DP' },
  { id: 'lcdp', name: 'Long-Context DP' },
  { id: 'eventvla', name: 'EventVLA' },
  { id: 'lingbot_va', name: 'LingBot-VA' },
  { id: 'latentmemwam', name: 'LatentMemWAM' },
];
const TESTS = {
  none:  { name: 'No shift', dir: 'none', sym: '●' },
  bwd1:  { name: 'Backward shift', dir: 'bwd', sym: '◀◀' },
  fwd1:  { name: 'Forward shift', dir: 'fwd', sym: '▶▶' },
  fwd1a: { name: 'Forward shift (a) · lime step', dir: 'fwd', sym: '▶▶' },
  fwd1b: { name: 'Forward shift (b) · brushing', dir: 'fwd', sym: '▶▶' },
  bwd2:  { name: 'Multi-step backward shift', dir: 'bwd', sym: '◀◀◀' },
  fwd2:  { name: 'Multi-step forward shift', dir: 'fwd', sym: '▶▶▶' },
};
const NONE_TXT = 'The robot works alone; nobody touches the scene.';
const TASKS = [
  { id: 'put_back_block', name: 'Put Back Block', mem: true,
    desc: 'A blue block stands on one of four outer mats. The robot moves it to the center mat, presses the button, then puts the block back on the mat it came from.',
    holds: 'its start mat; whether the button was pressed', why: [['alike', 'look-alike: the four mats'], ['trace', 'no trace: the press']],
    tests: { none: NONE_TXT, bwd1: 'The person puts the block back on its start mat, before the press.', fwd1: 'The person moves the block from its start mat to the center mat.' } },
  { id: 'swap_blocks', name: 'Swap Blocks', mem: true,
    desc: 'The robot moves the middle block onto the empty mat and presses the button, then moves the other block onto the middle mat and presses again.',
    holds: 'moves and presses done', why: [['trace', 'no trace: the presses'], ['alike', 'look-alike: done vs. new']],
    tests: { none: NONE_TXT, bwd1: 'The person moves the moved block back to the middle mat.', fwd1: 'The person moves the middle block onto the empty mat.' } },
  { id: 'serve_bowls', name: 'Serve Bowls', mem: false,
    desc: 'The robot places the green bowl on one side of the fork, then the orange bowl on the other side. A multi-stage task, not a memory task: it checks that a policy follows the progress the scene shows.',
    holds: 'nothing (multi-stage task)', why: [['view', 'in view: both bowls, all the time']],
    tests: { none: NONE_TXT, bwd1: 'The person puts the green bowl back on its start mat, before the orange bowl.', fwd1: 'The person puts the green bowl in its place on the place mat.' } },
  { id: 'clean_dirty_plate', name: 'Clean Dirty Plate', mem: true,
    desc: 'The robot puts the lime into the basket, brushes the plate that held it with the sponge, returns the sponge to its holder, then moves that plate to the rack.',
    holds: 'which plate held the lime; whether it was brushed', why: [['alike', 'look-alike: the two plates'], ['trace', 'no trace: the brushing']],
    tests: { none: NONE_TXT, bwd1: 'The person puts the lime back on its plate, before the brushing.',
      fwd1a: 'The person puts the lime from its plate into the basket.', fwd1b: 'The person brushes the plate with the sponge, then puts the sponge back in its holder.',
      bwd2: 'The person puts the lime back on the plate after the brushing, undoing the lime step and the brushing.', fwd2: 'The person puts the lime into the basket and brushes the plate, leaving only the racking.' } },
  { id: 'make_citrus_tea', name: 'Make Citrus Tea', mem: true,
    desc: 'The robot puts each fruit into the pot (lemon first), covers it with the lid, then presses the button of every fruit in the pot, and no other.',
    holds: 'which fruits are in the pot', why: [['hidden', 'hidden: the pot under its lid']],
    tests: { none: NONE_TXT, bwd1: 'The person takes a fruit out of the pot and puts it back in its place, before the lid goes on.', fwd1: 'The person puts a fruit from the table into the pot.',
      bwd2: 'The person takes both fruits out of the pot and puts them back in their places.', fwd2: 'The person puts both fruits from the table into the pot.' } },
  { id: 'swap_utensil', name: 'Swap Utensil', mem: true,
    desc: 'The robot takes the utensil out of the white bowl to its own side of the mat, moves a toy chicken into the bowl, then puts the other utensil into the bowl.',
    holds: 'which utensil started in the bowl', why: [['alike', 'look-alike: the scene after the chicken step']],
    tests: { none: NONE_TXT, bwd1: 'The person puts the utensil back into the white bowl.', fwd1: 'The person moves the utensil from the white bowl to its side of the mat.' } },
];
const OUTCOME = {
  success: { cls: 'o-success', short: '✓ Success', long: 'Success' },
  ghost: { cls: 'o-ghost', short: '👻 Success w/ ghost', long: 'Success with ghost action' },
  failure: { cls: 'o-failure', short: '✕ Failure', long: 'Failure' },
};
// [value, standard error]; tb / tf = task success after a backward / forward shift with ghost-action successes counted
const CHARTS = {
  rmbench: { title: 'RMBench-Δ results', sub: 'Avg. success (%) ± s.e. over 5 tasks, 50 rollouts each (100 without a shift for RoboRAM and published results)', rows: [
    { n: 'DP', none: [4.2, .9], bsr: [1.2, .7], fsr: [0, 0], tb: [1.2, .7], tf: [0, 0] },
    { n: 'Long-Context DP', none: [81.2, 1.9], bsr: [4.4, 1.2], fsr: [4.0, 1.2], tb: [13.6, 1.8], tf: [57.2, 2.6] },
    { n: 'EventVLA', none: [93.0, 1.1], bsr: [.8, .6], fsr: [6.0, 1.3], tb: [2.4, .9], tf: [30.8, 2.5] },
    { n: 'SimpleMemVLA', none: [99.6, .3], bsr: [0, 0], fsr: [4.4, 1.2], tb: [8.4, 1.4], tf: [94.0, 1.5] },
    { n: 'LingBot-VA', none: [95.6, .8], bsr: [.4, .4], fsr: [.4, .4], tb: [2.8, 1.0], tf: [34.0, 2.7] },
    { n: 'LatentMemWAM', none: [92.4, 1.6], bsr: [12.4, 1.4], fsr: [18.8, 2.1], tb: [12.4, 1.4], tf: [47.6, 2.4] },
    { n: 'RoboRAM', ours: true, none: [96.0, .9], bsr: [90.0, 1.8], fsr: [83.2, 2.1], tb: [90.0, 1.8], tf: [84.8, 1.9] } ] },
  rma: { title: 'RoboMemArena-Δ results', sub: 'Avg. success (%) ± s.e. over 8 tasks, 50 rollouts per task and setting', rows: [
    { n: 'SimpleMemVLA', none: [58.3, 1.6], bsr: [2.0, .7], fsr: [5.8, 1.1], tb: [3.3, .9], tf: [47.3, 1.9] },
    { n: 'LingBot-VA', none: [78.8, 1.8], bsr: [7.5, 1.2], fsr: [2.5, .7], tb: [11.5, 1.4], tf: [77.0, 1.8] },
    { n: 'LatentMemWAM', none: [77.0, 1.9], bsr: [.3, .2], fsr: [8.3, .8], tb: [.3, .2], tf: [46.8, 1.3] },
    { n: 'RoboRAM', ours: true, none: [79.8, 1.9], bsr: [32.5, 2.2], fsr: [70.3, 2.0], tb: [38.0, 2.3], tf: [75.8, 2.0] } ] },
  real: { title: 'Real-robot results', sub: 'Avg. success (%) ± s.e. over six tasks, 20 trials per task, method and setting', rows: [
    { n: 'DP', none: [20.8, 1.6], bsr: [2.5, 1.3], fsr: [4.2, 1.6], tb: [2.5, 1.3], tf: [4.2, 1.6] },
    { n: 'Long-Context DP', none: [55.8, 3.5], bsr: [0, 0], fsr: [0, 0], tb: [0, 0], tf: [2.5, 1.4] },
    { n: 'EventVLA', none: [76.7, 3.7], bsr: [1.7, 1.1], fsr: [15.0, 1.1], tb: [1.7, 1.1], tf: [31.7, 3.5] },
    { n: 'LingBot-VA', none: [74.2, 3.7], bsr: [.8, .8], fsr: [0, 0], tb: [.8, .8], tf: [17.5, 3.5] },
    { n: 'LatentMemWAM', none: [98.3, 1.1], bsr: [0, 0], fsr: [2.5, 1.4], tb: [0, 0], tf: [12.5, 3.0] },
    { n: 'RoboRAM', ours: true, none: [97.5, 1.3], bsr: [85.0, 2.5], fsr: [71.7, 3.3], tb: [85.0, 2.5], tf: [75.8, 3.5] } ] },
};
const NOTES = {
  rmbench: `<b>Ghost actions inflate task success.</b> Following its memory like a clock, a baseline repeats the other agent's step, closing its gripper where the object no longer is, and still passes the success check. On RMBench-Δ, 61–99% of the baselines' forward successes contain a ghost action. RoboRAM's are almost all clean: 84.8% task success against 83.2% FSR.<br><br><b>Also a plug-in.</b> On a frozen LingBot-VA, adding RoboRAM's localizer raises success after a shift on Put Back Block and Rearrange Blocks from <b>0%</b> to <b>51.5%</b>, without changing its weights.`,
  rma: `<b>Revise, don't forget.</b> On task 22 the robot pours sauce twice, then puts the cookies into the microwave; the backward shift takes the cookies out after both pours. Clearing the memory (<i>Forget</i>) redoes the whole task and runs out of time in 48 of 50 episodes (0% BSR). RoboRAM rewinds only to the cookie step and reaches <b>48%</b>.<br><br><b>Precise jumps.</b> Across the RMBench-Δ tasks, 98.6% of the first rewinds and fast-forwards land on an entry that shows the shifted scene.`,
};

/* ======================= lazy video ======================= */
const autoplayOn = () => { const c = $('#autoplay'); return !c || c.checked; };
const loadIO = new IntersectionObserver(ents => {
  for (const e of ents) if (e.isIntersecting) { loadVideo(e.target); loadIO.unobserve(e.target); }
}, { rootMargin: '500px 0px' });
const playIO = new IntersectionObserver(ents => {
  for (const e of ents) {
    const v = e.target;
    v._vis = e.isIntersecting && e.intersectionRatio >= 0.35;
    if (v._vis && !LB.open && (v._auto === 'always' || autoplayOn())) safePlay(v);
    else if (!v._hover) v.pause();
  }
}, { threshold: [0, 0.35, 0.7] });
function loadVideo(v) {
  if (v._loaded || !v.dataset.src) return;      // lightbox videos get their src directly
  v._loaded = true;
  if (v.dataset.poster) v.poster = v.dataset.poster;
  v.preload = 'metadata';
  v.src = v.dataset.src;
}
function safePlay(v) { loadVideo(v); const p = v.play(); if (p && p.catch) p.catch(() => {}); }
function makeVideo(src, poster, auto) {
  const v = document.createElement('video');
  v.muted = true; v.defaultMuted = true; v.loop = true; v.playsInline = true; v.preload = 'none';
  v.setAttribute('muted', ''); v.setAttribute('playsinline', ''); v.setAttribute('disablepictureinpicture', '');
  v.dataset.src = src; if (poster) v.dataset.poster = poster;
  v._auto = auto || 'toggle';
  v.addEventListener('loadeddata', () => v.parentElement && v.parentElement.classList.add('is-loaded'), { once: true });
  loadIO.observe(v); playIO.observe(v);
  return v;
}
const fmtX = x => String(+x.toFixed(2)) + '×';
// Speed strip shown ABOVE a real-robot video (never on top of it). Clips play at 4x, and at 1x (real time)
// inside `slow` [[a, b], ...] (output seconds), while the person moves objects.
function speedBar(v, slow, { dur, long } = {}) {
  const bar = h('div', { class: 'vbar' + (long ? ' is-long' : '') });
  const chip = h('span', { class: 'spd', title: 'Playback speed relative to real time' }, '<span class="s-fast"></span><span class="s-slow"></span>');
  const [fastEl, slowEl] = chip.children;
  const tl = h('div', { class: 'vtl', role: 'slider', tabindex: '0', 'aria-label': 'Seek video', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': '0',
    title: slow.length ? 'Drag to seek · pink: slowed to real time while the person moves objects' : 'Drag to seek' },
    '<em></em>' + slow.map(() => '<i></i>').join('') + '<b></b>');
  const fill = $('em', tl), knob = $('b', tl), segs = $$('i', tl);
  bar.append(chip, tl);
  const durEl = dur ? h('span', { class: 'vdur' }, dur) : null;
  if (durEl) bar.appendChild(durEl);
  let dragging = false, resume = false;
  const upd = () => {
    const t = v.currentTime, on = slow.some(([a, b]) => t >= a && t < b), r = v.playbackRate || 1;
    if (r !== chip._r) {
      chip._r = r;
      fastEl.innerHTML = `${fmtX(4 * r)}${long ? '<span class="rt"> real time</span>' : ''}`;
      slowEl.innerHTML = `✋ ${fmtX(r)}<span class="rt"> real time${long ? ' · the person moves objects' : ''}</span>`;
    }
    if (on !== chip._on) { chip._on = on; chip.classList.toggle('is-slow', on); bar.classList.toggle('is-slow', on); }
    const d = v.duration; if (!d) return;
    const p = `${(t / d) * 100}%`;
    knob.style.left = p; fill.style.width = p; tl.setAttribute('aria-valuenow', Math.round((t / d) * 100));
    if (dragging && durEl) durEl.textContent = fmtDur(t);
  };
  const lay = () => {
    const d = v.duration; if (!d) return;
    slow.forEach(([a, b], i) => { segs[i].style.left = `${(a / d) * 100}%`; segs[i].style.width = `${((b - a) / d) * 100}%`; });
    upd();
  };
  // drag (or click) anywhere on the bar to seek; arrow keys step 1 s
  const seek = e => {
    const d = v.duration; if (!d) return;
    const r = tl.getBoundingClientRect(), k = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
    v.currentTime = Math.min(d - .05, k * d); upd();
  };
  tl.addEventListener('pointerdown', e => {
    if (e.button > 0) return;
    e.preventDefault(); e.stopPropagation();
    if (!v.duration) { loadVideo(v); v.addEventListener('loadedmetadata', () => seek(e), { once: true }); return; }
    dragging = true; resume = !v.paused; v.pause();
    tl.setPointerCapture(e.pointerId); tl.classList.add('is-drag'); seek(e);
  });
  tl.addEventListener('pointermove', e => { if (dragging) seek(e); });
  const end = () => {
    if (!dragging) return;
    dragging = false; tl.classList.remove('is-drag'); if (durEl) durEl.textContent = dur;
    if (resume) safePlay(v);
  };
  tl.addEventListener('pointerup', end); tl.addEventListener('pointercancel', end); tl.addEventListener('lostpointercapture', end);
  tl.addEventListener('keydown', e => {
    const d = v.duration; if (!d) return;
    const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key];
    if (step) v.currentTime = Math.min(d - .05, Math.max(0, v.currentTime + step));
    else if (e.key === 'Home') v.currentTime = 0;
    else if (e.key === 'End') v.currentTime = d - .05;
    else return;
    e.preventDefault(); upd();
  });
  v.addEventListener('loadedmetadata', lay); if (v.readyState >= 1) lay();
  v.addEventListener('timeupdate', upd); v.addEventListener('seeked', upd); v.addEventListener('ratechange', upd); upd();
  return bar;
}
function videoFrame(src, poster, { ratio = 'ar-16-10', corners = [], onExpand, auto, slow, dur } = {}) {
  const f = h('div', { class: `vframe ${ratio}` });
  const v = makeVideo(src, poster, auto);
  f.appendChild(v);
  for (const [pos, txt] of corners) f.appendChild(h('span', { class: `corner ${pos}` }, txt));
  let out = f;
  if (slow) { out = h('div', { class: 'vwrap' }); out.append(speedBar(v, slow, { dur }), f); }
  f.addEventListener('pointerenter', () => { v._hover = true; if (!autoplayOn()) safePlay(v); });
  f.addEventListener('pointerleave', () => { v._hover = false; if (!autoplayOn() && v._auto !== 'always') v.pause(); });
  if (onExpand) {
    const b = h('button', { class: 'expand', 'aria-label': 'Open larger', title: 'Open larger' }, '⤢');
    b.addEventListener('click', e => { e.stopPropagation(); onExpand(); });
    f.appendChild(b);
    v.style.cursor = 'zoom-in';
    v.addEventListener('click', onExpand);
  }
  return out;
}
function disposeVideos(root) {
  for (const v of $$('video', root)) {
    loadIO.unobserve(v); playIO.unobserve(v);
    v.pause(); v.removeAttribute('src'); v.load();
  }
}

/* ======================= lightbox ======================= */
const LB = { el: null, items: [], i: 0, rate: 1, speeds: [], open: false };
function lbInit() {
  LB.el = $('#lightbox');
  LB.el.addEventListener('click', e => { if (e.target.closest('[data-close]')) lbClose(); });
  $$('.lb-nav', LB.el).forEach(b => b.addEventListener('click', () => lbGo(+b.dataset.dir)));
  document.addEventListener('keydown', e => {
    if (LB.el.hidden) return;
    if (e.key === 'Escape') lbClose();
    else if (e.key === 'ArrowRight') lbGo(1);
    else if (e.key === 'ArrowLeft') lbGo(-1);
    else if (e.key === ' ') { const v = $('video', LB.el); if (v) { e.preventDefault(); v.paused ? v.play() : v.pause(); } }
  });
}
function pauseBackground() { LB.open = true; for (const v of $$('video')) if (!v.closest('#lightbox')) v.pause(); }
function resumeBackground() { LB.open = false; for (const v of $$('video')) if (!v.closest('#lightbox') && v._vis && (v._auto === 'always' || autoplayOn())) safePlay(v); }
function lbOpenVideos(items, i, speeds, rate) {
  pauseBackground();
  LB.items = items; LB.i = i; LB.speeds = speeds; LB.rate = rate;
  LB.el.classList.remove('is-image');
  LB.el.hidden = false; document.body.style.overflow = 'hidden';
  lbRender();
}
function lbRender() {
  const it = LB.items[LB.i];
  const media = $('.lb-media', LB.el);
  disposeVideos(media); media.innerHTML = ''; media.classList.remove('is-image');
  const v = document.createElement('video');
  Object.assign(v, { muted: true, loop: true, playsInline: true, controls: true, autoplay: true, poster: it.poster || '' });
  v.setAttribute('playsinline', ''); v.src = it.src;
  v.addEventListener('loadedmetadata', () => { v.playbackRate = LB.rate; });
  media.appendChild(v); v.play().catch(() => {});
  lbClearBar();
  if (it.slow) media.before(speedBar(v, it.slow, { long: true }));
  $('.lb-title', LB.el).innerHTML = it.title;
  const sp = $('.lb-speed', LB.el); sp.innerHTML = it.slow ? '<span class="lb-spd-lbl">playback</span>' : '';
  for (const [lbl, r] of LB.speeds) {
    const b = h('button', { class: r === LB.rate ? 'is-active' : '' }, lbl);
    b.addEventListener('click', () => { LB.rate = r; v.playbackRate = r; $$('button', sp).forEach(x => x.classList.toggle('is-active', x === b)); });
    sp.appendChild(b);
  }
  const [p, n] = $$('.lb-nav', LB.el);
  p.disabled = LB.i === 0; n.disabled = LB.i === LB.items.length - 1;
  $('.lb-foot', LB.el).style.display = LB.items.length > 1 || LB.speeds.length ? '' : 'none';
  $$('.lb-nav', LB.el).forEach(b => b.style.visibility = LB.items.length > 1 ? 'visible' : 'hidden');
}
function lbClearBar() { $$('.lb-panel > .vbar', LB.el).forEach(b => b.remove()); }
function lbGo(d) { const j = LB.i + d; if (j < 0 || j >= LB.items.length) return; LB.i = j; lbRender(); }
function lbOpenImage(src, alt) {
  pauseBackground();
  LB.el.classList.add('is-image'); LB.el.hidden = false; document.body.style.overflow = 'hidden';
  const media = $('.lb-media', LB.el); disposeVideos(media); lbClearBar();
  media.className = 'lb-media is-image'; media.innerHTML = `<img src="${esc(src)}" alt="${esc(alt || '')}">`;
  $('.lb-title', LB.el).textContent = alt || '';
}
function lbClose() {
  const media = $('.lb-media', LB.el); disposeVideos(media); media.innerHTML = ''; lbClearBar();
  LB.el.hidden = true; document.body.style.overflow = '';
  resumeBackground();
}

/* ======================= charts ======================= */
function renderChart(el, key) {
  const C = CHARTS[key];
  const st = { m: 'bsr', ghost: false };
  el.classList.add('chart');
  el.innerHTML = `<div class="chart-head"><div class="chart-title">${esc(C.title)}<small>${esc(C.sub)}</small></div>
    <div class="seg" role="group" aria-label="Metric"><button data-m="none">● No shift</button><button data-m="bsr" class="is-active">◀◀ Backward</button><button data-m="fsr">▶▶ Forward</button></div></div>
    <div class="bars"></div>
    <label class="switch ghost-toggle"><input type="checkbox"><span class="track"></span> Count successes that contain a ghost action</label>
    <div class="ghost-note"></div>`;
  const bars = $('.bars', el);
  for (const r of C.rows) bars.appendChild(h('div', { class: 'brow' + (r.ours ? ' ours' : '') }, `<span class="nm">${esc(r.n)}</span><span class="tr"><span class="fl"></span></span><span class="vl"></span>`));
  let shown = false;
  const draw = () => {
    el.dataset.m = st.m;
    const k = st.m === 'none' ? 'none' : st.ghost ? (st.m === 'bsr' ? 'tb' : 'tf') : st.m;
    C.rows.forEach((r, i) => {
      const row = bars.children[i], [v, se] = r[k];
      $('.fl', row).style.width = shown ? `${Math.max(v, .6)}%` : '0';
      $('.vl', row).innerHTML = `${v.toFixed(1)}<small> ±${se.toFixed(1)}</small>`;
    });
    $('.ghost-toggle', el).style.visibility = st.m === 'none' ? 'hidden' : 'visible';
    const note = $('.ghost-note', el);
    if (st.m === 'none') note.textContent = 'Without a shift, RoboRAM keeps the performance of strong memory policies.';
    else if (st.ghost) note.textContent = 'Counted this way, baselines look better, mostly by repeating the other agent\'s step.';
    else note.textContent = st.m === 'bsr' ? 'BSR: success after a backward shift, without ghost actions.' : 'FSR: success after a forward shift, without ghost actions.';
  };
  $$('.seg button', el).forEach(b => b.addEventListener('click', () => { st.m = b.dataset.m; $$('.seg button', el).forEach(x => x.classList.toggle('is-active', x === b)); draw(); }));
  $('.ghost-toggle input', el).addEventListener('change', e => { st.ghost = e.target.checked; draw(); });
  draw();
  new IntersectionObserver((ents, io) => { if (ents[0].isIntersecting) { shown = true; draw(); io.disconnect(); } }, { threshold: .3 }).observe(el);
}

/* ======================= simulation ======================= */
const SIM_COND = { unperturbed: ['●', 'No shift'], backward: ['◀◀', 'Backward shift'], forward: ['▶▶', 'Forward shift'], forward2: ['▶▶', 'Forward shift (step 2)'] };
function renderBench(el, key, data) {
  const tasks = data[key];
  let cur = 0;
  el.innerHTML = `<div class="chips" role="tablist"></div><div class="sim-desc"></div><div class="sim-videos"></div>
    <div class="real-top" style="margin-top:18px;margin-bottom:0"><div class="card-x chart-slot"></div><div class="card-x legend-card"><div class="legend-title">What to look for</div><div class="note" style="font-size:14px;color:var(--ink2)">${NOTES[key]}</div></div></div>`;
  const chips = $('.chips', el), desc = $('.sim-desc', el), grid = $('.sim-videos', el);
  tasks.forEach((t, i) => {
    const label = key === 'rma' ? t.name.replace(/^Task (\d+): /, '<span class="num">#$1</span>') : esc(t.name);
    const c = h('button', { class: 'chip' + (i === 0 ? ' is-active' : ''), role: 'tab' }, label);
    c.addEventListener('click', () => { cur = i; $$('.chip', chips).forEach(x => x.classList.toggle('is-active', x === c)); show(); });
    chips.appendChild(c);
  });
  const show = () => {
    const t = tasks[cur];
    desc.innerHTML = `<b>${esc(t.name.replace(/^Task \d+: /, ''))}</b> · ${esc(t.desc)}`;
    disposeVideos(grid); grid.innerHTML = '';
    grid.className = 'sim-videos ' + (t.vids.length === 4 ? 'n4' : 'n3');
    const items = t.vids.map(v => ({ src: v.v, poster: v.p, title: `${esc(key === 'rma' ? 'RoboMemArena-Δ' : 'RMBench-Δ')} <span class="sep">/</span> ${esc(t.name)} <span class="sep">/</span> ${SIM_COND[v.c][0]} ${SIM_COND[v.c][1]}` }));
    t.vids.forEach((v, i) => {
      const card = h('div', { class: `sim-card c-${v.c}` });
      card.appendChild(h('div', { class: 'cond' }, `<span style="letter-spacing:-2px">${SIM_COND[v.c][0]}</span> ${SIM_COND[v.c][1]}`));
      card.appendChild(videoFrame(v.v, v.p, { ratio: 'ar-16-9', auto: 'always', onExpand: () => lbOpenVideos(items, i, [['0.5×', .5], ['1×', 1], ['2×', 2]], 1) }));
      card.appendChild(h('div', { class: 'sd' }, v.s ? `<b>${esc(v.s)}.</b> ${esc(v.sd)}` : 'Nobody interferes; the robot completes the task on its own.'));
      grid.appendChild(card);
    });
  };
  show();
  renderChart($('.chart-slot', el), key);
}

/* ======================= real-robot explorer ======================= */
// Task -> one row per test (shift) -> one cell per method with a representative trial; a cell opens all its trials.
const RS = { data: null, task: 'clean_dirty_plate', open: null, rate: 1 };
const ORDER = ['success', 'ghost', 'failure'];
const REAL_SPEEDS = [['0.25×', .25], ['0.5×', .5], ['1×', 1], ['2×', 2]];
function clipsOf(task, model, test) { return (((RS.data.clips[task] || {})[model] || {})[test]) || []; }
function testIds(task) { return Object.keys(task.tests); }
function countOf(list) { const c = { success: 0, ghost: 0, failure: 0 }; list.forEach(x => c[x.o]++); return c; }
function repIndex(list) {            // a trial with the most common outcome (ties: success, ghost, failure)
  const c = countOf(list), mx = Math.max(...Object.values(c));
  const o = ORDER.find(k => c[k] === mx);
  return list.findIndex(x => x.o === o);
}
function tally(list) {
  const c = countOf(list);
  return ORDER.filter(o => c[o]).map(o => `<span class="badge ${OUTCOME[o].cls}" title="${c[o]} of ${list.length} recorded video${list.length > 1 ? 's' : ''}: ${OUTCOME[o].long.toLowerCase()}">${OUTCOME[o].short.split(' ')[0]} ${c[o]}</span>`).join('');
}
function summary(list) {
  const c = countOf(list);
  return ORDER.filter(o => c[o]).map(o => `<span class="badge ${OUTCOME[o].cls}">${c[o]} × ${OUTCOME[o].long.toLowerCase()}</span>`).join('');
}
function trialTitle(task, model, test, c, n) {
  return `${esc(task.name)} <span class="sep">/</span> ${esc(model.name)} <span class="sep">/</span> ${TESTS[test].sym} ${esc(TESTS[test].name)} <span class="sep">/</span> Trial ${n} <span class="badge ${OUTCOME[c.o].cls}">${OUTCOME[c.o].short}</span>`;
}
function itemsOf(task, m, k) { return clipsOf(task.id, m.id, k).map((c, i) => ({ src: c.v, poster: c.p, slow: c.s || [], title: trialTitle(task, m, k, c, i + 1) })); }
function trialCard(c, n, onOpen) {
  const card = h('div', { class: `trial ${OUTCOME[c.o].cls}` });
  card.appendChild(videoFrame(c.v, c.p, { dur: fmtDur(c.d), slow: c.s || [], onExpand: onOpen }));
  card.appendChild(h('div', { class: 'cap' }, `<span class="tnum">Trial ${n}</span><span class="badge ${OUTCOME[c.o].cls}" title="${OUTCOME[c.o].long}">${OUTCOME[c.o].short}</span>`));
  return card;
}
function restartAll(root) { for (const v of $$('video', root)) { loadVideo(v); try { v.currentTime = 0; } catch (e) {} if (v._vis && autoplayOn()) safePlay(v); } }
function renderTestSection(task, k) {
  const T = TESTS[k];
  const sec = h('div', { class: 'mx-test', 'data-test': k });
  const bar = h('div', { class: 'mx-bar' }, `<span class="test-tag ${T.dir}"><span style="letter-spacing:-2px">${T.sym}</span> ${esc(T.name)}</span><span class="mx-desc">${esc(task.tests[k])}</span>`);
  const sync = h('button', { class: 'mx-sync', title: 'Restart this row together' }, '⟲ sync row');
  sync.addEventListener('click', () => restartAll($('.mx-row', sec)));
  bar.appendChild(sync);
  sec.appendChild(bar);
  const row = h('div', { class: 'mx-row' });
  for (const m of MODELS) {
    const list = clipsOf(task.id, m.id, k);
    const cell = h('div', { class: 'mx-cell' + (m.ours ? ' ours' : ''), 'data-model': m.id });
    cell.appendChild(h('div', { class: 'mx-name' }, `<span>${esc(m.name)}</span><span class="mx-tally">${tally(list)}</span>`));
    if (!list.length) { cell.appendChild(h('div', { class: 'mx-empty' }, 'no video')); row.appendChild(cell); continue; }
    const i = m.ours && list.some(x => x.o === 'success') ? list.findIndex(x => x.o === 'success') : repIndex(list);
    const c = list[i], items = itemsOf(task, m, k);
    cell.classList.add(OUTCOME[c.o].cls);
    cell.appendChild(videoFrame(c.v, c.p, { dur: fmtDur(c.d), slow: c.s || [], onExpand: () => lbOpenVideos(items, i, REAL_SPEEDS, RS.rate) }));
    cell.appendChild(h('div', { class: 'mx-foot' }, `<span class="tnum">Trial ${i + 1}</span><span class="badge ${OUTCOME[c.o].cls}" title="${OUTCOME[c.o].long}">${OUTCOME[c.o].short}</span>`));
    const more = h('button', { class: 'mx-more', 'aria-expanded': 'false' }, `All ${list.length} video${list.length > 1 ? 's' : ''} ▾`);
    more.addEventListener('click', () => toggleDrawer(task, k, m.id));
    cell.appendChild(more);
    row.appendChild(cell);
  }
  sec.appendChild(row);
  sec.appendChild(h('div', { class: 'mx-slot' }));
  return sec;
}
function closeDrawer(k) {
  const sec = $(`.mx-test[data-test="${k}"]`); if (!sec) return;
  const slot = $('.mx-slot', sec); disposeVideos(slot); slot.innerHTML = '';
  $$('.mx-cell.is-open', sec).forEach(c => { c.classList.toggle('is-open', false); $('.mx-more', c).setAttribute('aria-expanded', 'false'); });
}
function toggleDrawer(task, k, mid) {
  const prev = RS.open, same = prev && prev.test === k && prev.model === mid;
  if (prev) closeDrawer(prev.test);
  if (same) { RS.open = null; return; }
  RS.open = { test: k, model: mid };
  const sec = $(`.mx-test[data-test="${k}"]`), slot = $('.mx-slot', sec), cell = $(`.mx-cell[data-model="${mid}"]`, sec);
  cell.classList.add('is-open'); $('.mx-more', cell).setAttribute('aria-expanded', 'true');
  const m = MODELS.find(x => x.id === mid), T = TESTS[k], list = clipsOf(task.id, mid, k), items = itemsOf(task, m, k);
  const d = h('div', { class: 'mx-drawer' + (m.ours ? ' ours' : '') }, `<div class="mx-drawer-head"><span>${esc(m.name)} <span class="sep">·</span> <span style="letter-spacing:-2px">${T.sym}</span> ${esc(T.name)} <span class="sep">·</span> ${list.length} recorded video${list.length > 1 ? 's' : ''}</span><span class="test-sum">${summary(list)}</span></div>`);
  const close = h('button', { class: 'mx-close' }, '✕ close');
  close.addEventListener('click', () => { closeDrawer(k); RS.open = null; });
  $('.mx-drawer-head', d).appendChild(close);
  const grid = h('div', { class: 'trials' });
  list.forEach((c, i) => grid.appendChild(trialCard(c, i + 1, () => lbOpenVideos(items, i, REAL_SPEEDS, RS.rate))));
  d.appendChild(grid); slot.appendChild(d);
  requestAnimationFrame(() => { const r = d.getBoundingClientRect(); if (r.top > innerHeight - 160) d.scrollIntoView({ behavior: 'smooth', block: 'center' }); });
}
function renderExplorer() {
  const task = TASKS.find(t => t.id === RS.task);
  $$('.tcard').forEach(c => { const on = c.dataset.task === RS.task; c.classList.toggle('is-active', on); c.setAttribute('aria-pressed', on); });
  $('#task-info').innerHTML = `<div><div class="ti-name">${esc(task.name)}</div><div class="ti-desc">${esc(task.desc)}</div>
    <div class="ti-mem"><span class="k">${task.mem ? 'memory holds' : 'memory'}</span> ${esc(task.holds)}</div>
    <div class="ti-mem"><span class="k">scene hides it?</span> ${task.why.map(([c, t]) => `<span class="why ${c}">${esc(t)}</span>`).join('')}</div></div>
    <div class="ti-shifts">${testIds(task).map(k => `<div class="ti-shift"><span class="lbl ${TESTS[k].dir}">${TESTS[k].sym} ${esc(TESTS[k].name)}</span><span class="tx">${esc(task.tests[k])}</span></div>`).join('')}</div>`;
  RS.open = null;
  const root = $('#tests'); disposeVideos(root); root.innerHTML = '';
  for (const k of testIds(task)) root.appendChild(renderTestSection(task, k));
}
function syncURL() {
  const u = new URL(location.href);
  u.searchParams.set('task', RS.task); u.searchParams.delete('method');
  history.replaceState(null, '', u.pathname + '?' + u.searchParams.toString() + u.hash);
}
function initExplorer(data) {
  RS.data = data;
  const q = new URLSearchParams(location.search);
  if (TASKS.some(t => t.id === q.get('task'))) RS.task = q.get('task');
  const cards = $('#task-cards');
  for (const t of TASKS) {
    const n = MODELS.reduce((a, m) => a + testIds(t).reduce((b, k) => b + clipsOf(t.id, m.id, k).length, 0), 0);
    const b = h('button', { class: 'tcard', 'data-task': t.id, 'aria-pressed': 'false', title: `Show the ${t.name} videos` },
      `<span class="tc-img"><img src="static/images/tasks/${t.id}.webp" alt="${esc(t.name)} initial scene" loading="lazy" width="720" height="450">` +
      `<span class="tm${t.mem ? '' : ' nomem'}">${t.mem ? '🧠 memory' : '🪜 multi-stage'}</span><span class="tc-go">Show videos ▸</span><span class="tc-on">✓ Showing</span></span>` +
      `<span class="tn"><i class="radio" aria-hidden="true"></i><span class="tn-t">${esc(t.name)}</span><small>${n} videos</small></span>`);
    b.addEventListener('click', () => {
      if (RS.task === t.id) return;
      RS.task = t.id; syncURL(); renderExplorer();
      const info = $('#task-info'); info.classList.remove('is-new'); void info.offsetWidth; info.classList.add('is-new');
    });
    cards.appendChild(b);
  }
  // the first time the cards scroll into view, the other cards do a small staggered hop: "these are clickable"
  if (!reduced) {
    const io = new IntersectionObserver(es => {
      if (!es[0].isIntersecting) return; io.disconnect();
      $$('.tcard:not(.is-active)', cards).forEach((c, i) => { c.style.animationDelay = `${250 + i * 110}ms`; c.classList.add('nudge'); c.addEventListener('animationend', () => c.classList.remove('nudge'), { once: true }); });
    }, { threshold: .6 });
    io.observe(cards);
  }
  $('#autoplay').addEventListener('change', e => { for (const v of $$('#tests video')) { if (e.target.checked && v._vis) safePlay(v); else if (!e.target.checked) v.pause(); } });
  $('#sync-all').addEventListener('click', e => { restartAll($('#tests')); const b = e.currentTarget; b.textContent = '⟲ Restarted'; setTimeout(() => { b.textContent = '⟲ Restart all together'; }, 1200); });
  document.addEventListener('click', e => { const b = e.target.closest('.lb-speed button'); if (b) { const r = LB.speeds.find(s => s[0] === b.textContent); if (r && LB.speeds === REAL_SPEEDS) RS.rate = r[1]; } });
  renderExplorer();
}

/* ======================= playground: be the other agent ======================= */
// Course of Clean Dirty Plate. Entry i = the scene after step i (S = start). Two look-alike plates: once the lime is
// gone they are identical, and brushing leaves no trace, so only memory knows which plate to clean and how far it got.
const STEP = ['start', 'put the lime in the basket', 'grasp the sponge', 'brush that plate', 'put the sponge back', 'rack that plate'];
const P = { home: [124, 36], plates: [[143, 108], [227, 108]], basket: [46, 124], holder: [185, 26], dropped: [222, 40], rack: [46, 32], out: [150, 214] };
const AO = 9, HO = 11;                           // carried object sits AO below the gripper / HO above the palm
const limeOn = s => [P.plates[s][0] - 4, P.plates[s][1] + 3];
const brushAt = s => [P.plates[s][0] + 6, P.plates[s][1] - 4];
const SIDE = ['left', 'right'];
const ent = i => (i === 0 ? 'S' : String(i));
const ease = k => (k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2);
const shuffle = a => { for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
const W0 = side => ({ side, lime: 'plate', brushed: false, sponge: 'holder', plate: 'mat', otherPlate: 'mat' });   // `plate` = the one that held the lime
function courseIndex(w) {                         // which entry of the course does this scene show? -1 = none
  if (w.sponge === 'hand' || w.lime === 'hand' || w.plate === 'hand') return -1;
  if (w.plate === 'rack') return w.lime === 'basket' && w.brushed && w.sponge === 'holder' ? 5 : -1;
  if (w.plate !== 'mat') return -1;
  if (w.lime === 'plate') return !w.brushed && w.sponge === 'holder' ? 0 : -1;
  if (w.lime !== 'basket') return -1;
  if (w.sponge === 'grip') return w.brushed ? 3 : 2;
  return w.brushed ? 4 : 1;
}
const SHIFTS = [
  { id: 'lime', does: [1], dir: 'fwd', verb: 'puts the lime in the basket before the robot grasps it',
    ok: w => w.lime === 'plate' && w.plate === 'mat' && w.sponge === 'holder', eff: w => { w.lime = 'basket'; },
    run: async L => { await L.handGrab('lime', limeOn(L.w.side)); await L.handDrop('lime', 'basket', P.basket); await L.handOut(); } },
  { id: 'brush', does: [2, 3, 4], dir: 'fwd', verb: 'brushes the plate and puts the sponge back',
    ok: w => w.lime === 'basket' && w.plate === 'mat' && w.sponge === 'holder' && !w.brushed, eff: w => { w.brushed = true; },
    run: async L => { await L.handBrush(); await L.handOut(); } },
  { id: 'limeBrush', does: [1, 2, 3, 4], dir: 'fwd', verb: 'puts the lime in the basket and brushes the plate',
    ok: w => w.lime === 'plate' && w.plate === 'mat' && w.sponge === 'holder', eff: w => { w.lime = 'basket'; w.brushed = true; },
    run: async L => { await L.handGrab('lime', limeOn(L.w.side)); await L.handDrop('lime', 'basket', P.basket); await L.handBrush(); await L.handOut(); } },
  { id: 'limeBack', dir: 'bwd', verb: 'puts the lime back on the plate it came from, so it is dirty again',
    ok: w => w.lime === 'basket' && w.plate === 'mat' && w.sponge === 'holder', eff: w => { w.lime = 'plate'; w.brushed = false; },
    run: async L => { await L.handGrab('lime', P.basket); await L.handDrop('lime', 'plate', limeOn(L.w.side)); L.w.brushed = false; await L.handOut(); } },
];
const SHIFT = Object.fromEntries(SHIFTS.map(s => [s.id, s]));
// `after` = how many steps the robot has finished when the person steps in
const DEMOS = [
  { id: 'none', dir: 'none', sym: '●', name: 'No shift', shift: null, ico: '<i class="g plate"></i><i class="g plate"></i>',
    cap: 'No shift: nobody interferes. Once the lime is gone the plates look alike, so the robot must remember which one to brush.' },
  { id: 'lime', dir: 'fwd', sym: '▶▶', name: 'Lime step', shift: 'lime', after: 0, ico: '<i class="g lime"></i>→<i class="g basket"></i>',
    cap: 'Forward shift (a): before the robot grasps the lime, the person puts it in the basket.' },
  { id: 'brush', dir: 'fwd', sym: '▶▶', name: 'Brushing', shift: 'brush', after: 1, ico: '<i class="g sponge"></i>→<i class="g plate"></i>',
    cap: 'Forward shift (b): after the lime step, the person brushes the plate and returns the sponge.' },
  { id: 'limeBrush', dir: 'fwd', sym: '▶▶▶', name: 'Lime + brushing', shift: 'limeBrush', after: 0, ico: '<i class="g lime"></i>→<i class="g basket"></i>+<i class="g sponge"></i>',
    cap: 'Multi-step forward shift: the person does the lime step and the brushing. Only racking is left.' },
  { id: 'limeBack', dir: 'bwd', sym: '◀◀', name: 'Lime back', shift: 'limeBack', after: 1, ico: '<i class="g lime"></i>→<i class="g plate"></i>',
    cap: 'Backward shift: before the brushing, the person puts the lime back on its plate.' },
  { id: 'limeBack2', dir: 'bwd', sym: '◀◀◀', name: 'Lime back after brushing', shift: 'limeBack', after: 4, ico: '<i class="g lime"></i>→<i class="g plate"></i>✨',
    cap: 'Multi-step backward shift: after the brushing, the person puts the lime back on the plate.' },
];

// The mini mascot's reaction to each demo: a mood while the person shifts the task, a line when its memory jumps, and one when it is done.
const REACT = {
  none:      { done: 'all clean, and nobody<br>bugged me ✨' },
  lime:      { mood: 'surprised', say: 'hey! where is my<br>lime going?! 😮', jump: 'oh, it’s in the basket!<br>skipping that step ▶▶', back: 'straight to the<br>sponge ♪', done: 'plate on the rack.<br>thanks for the lime! 🍋' },
  brush:     { mood: 'touched', say: 'aww, you’re brushing<br>my plate for me? 🥹', jump: 'already clean!<br>skipping the brushing ▶▶', back: 'just the rack<br>left ♪', done: 'clean plate, racked.<br>teamwork! 💕' },
  limeBrush: { mood: 'dizzy', say: 'lime gone AND plate<br>brushed?! 😵‍💫', jump: 'skipping ahead ▶▶▶<br>only racking left!', back: 'straight to my<br>plate ♪', done: 'plate racked, and I<br>barely lifted a finger ✨' },
  limeBack:  { mood: 'grumpy', say: 'hey! the lime is back<br>on my plate 😤', jump: 'fine, fine… rewind<br>and redo it ◀◀', back: 'lime out first,<br>then brush ♪', done: 'plate re-cleaned<br>and racked ✨' },
  limeBack2: { mood: 'panic', say: 'a lime on my CLEAN<br>plate?! 😱', jump: 'way back I go ◀◀◀<br>time to re-brush', back: 'lime out, brush<br>it all again ♪', done: 'spotless plate,<br>again ✨' },
};

function sceneSVG() {
  const bars = Array.from({ length: 7 }, (_, i) => `<line x1="${6 + i * 7}" y1="4" x2="${6 + i * 7}" y2="40" stroke="#4a4a4a" stroke-width="2.4"/>`).join('');
  const holes = Array.from({ length: 12 }, (_, i) => `<circle cx="${10 + (i % 4) * 12}" cy="${12 + Math.floor(i / 4) * 15}" r="3" fill="#7a7a7a"/>`).join('');
  const plate = '<circle r="32" fill="#FFFFFF" stroke="#D6D0C8" stroke-width="2"/><circle r="21" fill="none" stroke="#EEE8E0" stroke-width="2"/>';
  const q = (cls, x) => `<text class="${cls}" x="${x}" y="80" text-anchor="middle" font-size="22" font-weight="800" fill="#FFE08A" stroke="#33241A" stroke-width="3.5" paint-order="stroke" opacity="0" font-family="Inter, system-ui, sans-serif">?</text>`;
  return `<rect width="300" height="170" fill="#2C2622"/><rect x="10" y="8" width="280" height="156" rx="7" fill="#F3EFE9"/>
  <g transform="translate(19,10)"><rect width="54" height="44" rx="3" fill="#B9AFA3" stroke="#4a4a4a" stroke-width="2.4"/>${bars}</g>
  <rect x="88" y="56" width="194" height="102" rx="3" fill="#3F5D8C" stroke="#2F4870" stroke-width="1.5"/>
  <g transform="translate(18,94)"><rect width="56" height="60" rx="9" fill="#A3A3A3" stroke="#6E6E6E" stroke-width="2"/>${holes}</g>
  <circle cx="${P.holder[0]}" cy="${P.holder[1]}" r="13" fill="#2b2b2b"/>
  <g class="p-other">${plate}</g>
  <g class="p-plate">${plate}</g>
  <g class="p-ring" opacity="0"><circle r="37" fill="none" stroke="#FFB35C" stroke-width="2.6" stroke-dasharray="7 5"/>
    <rect x="-31" y="39" width="62" height="15" rx="7.5" fill="#33241A"/><text y="49.5" text-anchor="middle" font-size="9.5" font-weight="800" fill="#FFE9CC" font-family="JetBrains Mono, monospace">🧠 this one</text></g>
  <g class="p-lime"><ellipse rx="11" ry="8" fill="#5AA832" stroke="#2F6A1A" stroke-width="2"/><ellipse cx="-3" cy="-3" rx="4" ry="2.4" fill="#A6D77B"/></g>
  ${q('p-q1', P.plates[0][0])}${q('p-q2', P.plates[1][0])}
  <g class="p-sponge"><rect x="-10" y="-7" width="20" height="14" rx="3" fill="#3D9BE0" stroke="#1F5F96" stroke-width="1.5"/><rect x="-10" y="-7" width="20" height="5" rx="2.5" fill="#F6D04D"/></g>
  <polyline class="p-trail" fill="none" stroke="#F2A81D" stroke-width="3.5" stroke-dasharray="6 5" stroke-linecap="round" stroke-linejoin="round"/>
  <g class="p-pdirt" opacity="0">${[[-12, -7], [9, -12], [14, 8], [-6, 12], [1, -1], [-15, 6]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="4" fill="#FFE29A" fill-opacity=".7" stroke="#B07A12" stroke-width="1.6" stroke-dasharray="2.4 2"/>`).join('')}</g>
  <g class="p-phantom" opacity="0"><ellipse rx="13" ry="9.5" fill="#FFE29A" fill-opacity=".6" stroke="#B07A12" stroke-width="2.2" stroke-dasharray="4 3"/></g>
  <line class="p-arm" x1="150" y1="-8" x2="150" y2="28" stroke="#E9E4DE" stroke-width="11" stroke-linecap="round"/>
  <g class="p-grip"><rect x="-14" y="-8" width="28" height="10" rx="3" fill="#F2EEE9" stroke="#5c5c5c" stroke-width="1.6"/><rect class="f1" x="-12" y="1" width="4" height="10" rx="1.5" fill="#5c5c5c"/><rect class="f2" x="8" y="1" width="4" height="10" rx="1.5" fill="#5c5c5c"/></g>
  <g class="p-person" opacity="0"><line class="p-sleeve" stroke="#8FA3C4" stroke-width="17" stroke-linecap="round"/><line class="p-fore" stroke="#EDC09C" stroke-width="10" stroke-linecap="round"/><circle class="p-palm" r="8.5" fill="#F3CBA8" stroke="#C99673" stroke-width="1.5"/></g>
  <text class="p-ghost" font-size="22" opacity="0">👻</text>
  <text class="p-lost" font-size="22" opacity="0">❓</text>
  <g class="p-alarm" opacity="0"><rect x="3" y="3" width="294" height="164" rx="8" fill="none" stroke="#F2A81D" stroke-width="6"/></g>
  <g class="p-banner" opacity="0"><rect x="96" y="147" width="124" height="19" rx="9.5" fill="#B07A12" stroke="#FFF3D1" stroke-width="1.5"/><text x="158" y="160" text-anchor="middle" font-size="10.5" font-weight="800" fill="#fff" font-family="JetBrains Mono, monospace">👻 GHOST ACTION</text></g>
  <g class="p-stamp" opacity="0" transform="translate(268,28)"><circle r="17" fill="#3B8A57"/><text text-anchor="middle" y="6" font-size="17" font-weight="800" fill="#fff" font-family="JetBrains Mono, monospace">✓</text></g>`;
}

const GHOST_TEXT = {
  1: 'it “picks up” a lime that is no longer there and “puts” it in the basket.',
  2: 'it takes the sponge to brush again, although the person already did.',
  3: 'it scrubs a plate that is already clean.',
  4: 'it returns the sponge, finishing a brushing that was not needed.',
};
const STAMP_OUTCOME = { ok: 'success', ghost: 'ghost', bad: 'failure' };
// What the baseline does after a forward shift, as seen in the real-robot videos. Each replay shows the next one.
const BASE_MODES = {
  lime: ['redo', 'skip', 'stuck', 'wrong'],
  brush: ['redoStuck', 'wrong', 'fumble'],
  limeBrush: ['stuck', 'redoStuck', 'wrong'],
};
const MODE_TEXT = {
  redo: 'repeated the step and still finished', skip: 'skipped the brushing', stuck: 'got stuck', wrong: 'picked the wrong plate',
  redoStuck: 'redid the work, then stalled', fumble: 'fumbled the sponge',
};
const badge = o => `<span class="badge ${OUTCOME[o].cls}">${OUTCOME[o].short}</span>`;     // same labels as the real-robot results

class Lane {
  constructor(el, ours) {
    this.el = el; this.ours = ours;
    const svg = $('svg', el); svg.innerHTML = sceneSVG();
    const q = s => $(s, svg);
    this.q = { plate: q('.p-plate'), other: q('.p-other'), ring: q('.p-ring'), q1: q('.p-q1'), q2: q('.p-q2'), lime: q('.p-lime'), sponge: q('.p-sponge'), arm: q('.p-arm'), grip: q('.p-grip'),
      f1: q('.f1'), f2: q('.f2'), person: q('.p-person'), sleeve: q('.p-sleeve'), fore: q('.p-fore'), palm: q('.p-palm'), ghost: q('.p-ghost'), lost: q('.p-lost'), stamp: q('.p-stamp'),
      trail: q('.p-trail'), pdirt: q('.p-pdirt'), phantom: q('.p-phantom'), alarm: q('.p-alarm'), banner: q('.p-banner') };
    this.tape = $('.tape', el); this.statusEl = $('.status', el); this.locEl = $('.loc', el); this.factsEl = $('.facts', el);
    if (this.locEl) this.locEl.innerHTML = ['S', '1', '2', '3', '4', '5', '∅'].map(k => `<div class="bar"><i style="height:4px"></i><span>${k}</span></div>`).join('');
    this.reset(0);
  }
  reset(side) {
    this.w = W0(side); this.b = 0; this.mem = [{ k: 'S', t: 'obs' }];
    this.grip = P.home.slice(); this.hand = null; this.closed = 0; this.ps = 1; this.askUntil = -1; this.limeWas = 'plate';
    this.alarm = false; this.phantom = null; this.trail = []; this.personDid = new Set(); this.el.classList.remove('is-ghosting');
    this.stamp = null; this.loc = 0; this.ghostUsed = false; this.lost = false; this.shiftHit = false;
    this.pointSide = null; this.unsure = false; this.failText = ''; this.psO = 1;
    this.setStatus('', this.ours ? 'Ready. Memory: start frame S, plus imagined entries 1–5.' : 'Ready. Memory: start frame S.');
    this.ui(); this.draw();
  }
  setStatus(type, html) { this.st = [type, html]; }
  say(type, html) { this.setStatus(type, html); this.ui(); }
  push(k, t = 'obs') { this.mem.push({ k: String(k), t }); }
  // ---- motion primitives (virtual time) ----
  gripTo(p, d = 560) { const f = this.grip.slice(); return PG.tween(d, k => { const e = ease(k); this.grip = [f[0] + (p[0] - f[0]) * e, f[1] + (p[1] - f[1]) * e]; }); }
  lift(p) { return this.gripTo([p[0], p[1] - AO - 14], 240); }
  retreat() { return Math.hypot(this.grip[0] - P.home[0], this.grip[1] - P.home[1]) < 2 ? Promise.resolve() : this.gripTo(P.home, 460); }
  handTo(p, d = 620) { const f = (this.hand || P.out).slice(); this.hand = f; return PG.tween(d, k => { const e = ease(k); this.hand = [f[0] + (p[0] - f[0]) * e, f[1] + (p[1] - f[1]) * e]; }); }
  async handOut() { await this.handTo(P.out, 520); this.hand = null; }
  fingers(c) { const f = this.closed; return PG.tween(150, k => { this.closed = f + (c - f) * k; }); }
  async scrub(who, cleans) {
    const base = (who === 'grip' ? this.grip : this.hand).slice();
    await PG.tween(1100, k => {
      const p = [base[0] + Math.sin(k * Math.PI * 6) * 9, base[1] + Math.cos(k * Math.PI * 6) * 3];
      if (who === 'grip') this.grip = p; else this.hand = p;
    });
    if (cleans) this.w.brushed = true;
  }
  async pick(o) { await this.gripTo([o[0], o[1] - AO]); await this.fingers(1); }
  async place(o) { await this.gripTo([o[0], o[1] - AO]); await this.fingers(0); }
  async handGrab(obj, at) { await this.handTo([at[0], at[1] + HO]); this.w[obj] = 'hand'; await PG.wait(120); }
  async handDrop(obj, where, at) { await this.handTo([at[0], at[1] + HO]); this.w[obj] = where; await PG.wait(120); }
  async handBrush() { const b = brushAt(this.w.side); await this.handGrab('sponge', P.holder); await this.handTo([b[0], b[1] + HO]); await this.scrub('hand', this.w.lime !== 'plate'); await this.handDrop('sponge', 'holder', P.holder); }
  // a robot step done as demonstrated, going straight to its target
  target() { return this.pointSide ?? this.w.side; }       // the plate its memory points to
  async doStep(k) {
    const w = this.w, s = w.side, t = this.target();
    if (k === 1) { await this.pick(limeOn(s)); w.lime = 'grip'; await this.place(P.basket); w.lime = 'basket'; await this.lift(P.basket); }
    if (k === 2) { await this.pick(P.holder); w.sponge = 'grip'; await PG.wait(160); }
    if (k === 3) { const b = brushAt(t); await this.gripTo([b[0], b[1] - AO]); await this.scrub('grip', t === s && w.lime !== 'plate'); }
    if (k === 4) { await this.place(P.holder); w.sponge = 'holder'; await PG.wait(160); }
    if (k === 5) { const key = t === s ? 'plate' : 'otherPlate'; await this.pick(P.plates[t]); w[key] = 'grip'; await this.place(P.rack); w[key] = 'rack'; await this.gripTo(P.home); }
  }
  stepText(k) {
    const t = this.target();
    return `Step ${k}: ${STEP[k]}${k === 3 || k === 5 ? ` (🧠 the ${SIDE[t]} one${t !== this.w.side ? ', which is the wrong plate' : ''})` : ''}.`;
  }
  // ---- RoboRAM: locate the scene on its own timeline, then act ----
  async oursStep(k) {
    if (PG.nextWork) { PG.react('work', PG.nextWork); PG.nextWork = null; }
    this.loc = this.b; this.say('', `● Keep · the scene matches entry ${ent(this.b)}. ${this.stepText(k)}`);
    await this.doStep(k);
    this.b = k; this.push(k); this.loc = k; this.ui();
  }
  async jump(l) {
    const b = this.b; this.stamp = null; this.loc = l;
    const span = (from, to) => from === to ? `entry ${from}` : `entries ${from}–${to}`;
    const R = REACT[DEMOS[PG.demo].id] || {};
    PG.react(l < b ? 'rewind' : 'ffwd', R.jump || (l < b ? 'rewind ◀◀' : 'skip ahead ▶▶'), 1700);
    PG.nextWork = R.back || null;
    if (l < b) {
      this.mem.forEach(m => { if (m.k !== 'S' && +m.k > l) m.t = 'cut'; });
      this.say('jump bwd', `◀◀ Rewind · the scene matches entry <b>${ent(l)}</b>, so it cuts ${span(l + 1, b)} and redoes from step ${l + 1}.`);
      await PG.wait(900);
      this.mem = this.mem.filter(m => m.t !== 'cut');
      this.b = l; this.ui();
    } else {
      for (let k = b + 1; k <= l; k++) this.push(k, 'pred');
      this.b = l;
      this.say('jump fwd', `▶▶ Fast-forward · the scene matches <b>imagined</b> entry ${l}, so it appends ${span(b + 1, l)} and goes straight to step ${l + 1}.`);
      await PG.wait(900);
    }
  }
  async oursFinish() {
    this.stamp = 'ok'; this.loc = 5; this.say('ok', `${badge('success')} Task completed without a ghost action.`);
    const D = DEMOS[PG.demo]; PG.react('joy', REACT[D.id].done);
  }
  // ---- baseline: follows its memory like a clock ----
  async baseStep(k) {
    if (this.personDid.has(k)) return this.ghostStep(k);
    this.setAlarm(false);
    this.say('', this.stepText(k));
    await this.doStep(k);
    this.b = k; this.push(k); this.ui();
  }
  setAlarm(on) {
    if (this.alarm === on) return;
    this.alarm = on; this.el.classList.toggle('is-ghosting', on);
    if (!on) { this.trail = []; this.phantom = null; }
  }
  // the person already did this step, but the memory doesn't know: it performs the whole step again
  async ghostStep(k) {
    const s = this.w.side;
    this.setAlarm(true); this.ghostUsed = true;
    const misled = k === 3 && this.target() !== s;
    this.say('ghost', `👻 <b>Ghost action</b> · ${misled ? 'it brushes again, and picks the wrong plate.' : GHOST_TEXT[k]}`);
    await PG.wait(500);
    if (k === 1) {                                   // carries a lime that is not there
      this.phantom = { kind: 'lime', at: 'plate' };
      await this.pick(limeOn(s)); this.phantom.at = 'grip';
      await this.place(P.basket); this.phantom.at = 'basket';
      await PG.wait(450); this.phantom = null; await this.lift(P.basket);
    } else if (k === 3) {                            // scrubs dirt that is already gone
      this.phantom = { kind: 'dirt' };
      const b = brushAt(this.target()); await this.gripTo([b[0], b[1] - AO]); await this.scrub('grip', false);
      this.phantom = null;
    } else await this.doStep(k);                     // takes / returns the sponge once more
    this.b = k; this.push(k, 'ghost'); this.ui();
  }
  // ---- after a forward shift: the ways a baseline went wrong (or got through) on the real robot ----
  async forward(mode) {
    const from = this.b + 1;
    if (mode === 'redo') {                           // repeats what was done, then finishes
      for (let k = from; k <= 5; k++) await this.baseStep(k);
    } else if (mode === 'wrong') {                   // brushes and racks the other plate
      for (let k = from; k <= 5; k++) { if (k === 3) this.pointSide = 1 - this.w.side; await this.baseStep(k); }
      this.failText = 'It racked the wrong plate. The one that held the lime is still on the mat.';
    } else if (mode === 'redoStuck') {               // repeats what was done, then never racks
      for (let k = from; k <= 4; k++) await this.baseStep(k);
      await this.hesitate('It hovers between the two plates and never takes one to the rack.');
      this.failText = 'It redid what the person had done, then never got a plate to the rack.';
    } else if (mode === 'stuck') {
      await this.reachEmpty(3);
      this.failText = 'Stuck reaching into an empty plate. It never moved on.';
    } else if (mode === 'skip') {                    // racks the right plate, still dirty
      await this.reachEmpty(1);
      this.setAlarm(false); this.say('bad', 'Then it goes straight to the rack, skipping the brushing.');
      await this.doStep(5); this.b = 5; this.push(5); this.ui();
      this.failText = 'It racked the plate without brushing it.';
    } else if (mode === 'fumble') {
      this.setAlarm(true); this.ghostUsed = true;
      this.say('ghost', `👻 <b>Ghost action</b> · ${GHOST_TEXT[2]}`);
      await PG.wait(500);
      await this.pick(P.holder); this.w.sponge = 'grip'; this.b = 2; this.push(2, 'ghost'); this.ui();
      await this.gripTo([P.dropped[0], P.dropped[1] - AO - 18], 420);
      this.setAlarm(false); this.say('bad', 'It sets the sponge down beside its holder.');
      await this.place(P.dropped); this.w.sponge = 'dropped'; await PG.wait(300);
      await this.hesitate('With the sponge left out, it gets no further.');
      this.failText = 'It took the sponge again, left it beside the holder and stalled.';
    }
  }
  // grasps where the lime used to be
  async reachEmpty(times) {
    const at = limeOn(this.w.side);
    this.setAlarm(true); this.ghostUsed = true; this.phantom = { kind: 'lime', at: 'plate' };
    this.say('ghost', `👻 <b>Ghost action</b> · it ${times > 1 ? 'keeps reaching' : 'reaches'} for a lime that is no longer there.`);
    await PG.wait(400);
    for (let i = 0; i < times; i++) {
      await this.pick(at); await PG.wait(220);
      await this.gripTo([at[0] + (i % 2 ? 15 : -15), at[1] - AO - 22], 320);
      await this.fingers(0);
      this.push(1, 'ghost'); this.ui();
    }
    this.phantom = null;
  }
  // cannot decide what comes next: drifts over the plates without grasping
  async hesitate(text) {
    this.setAlarm(false); this.unsure = true; this.say('bad', text);
    const a = P.plates[this.w.side], o = P.plates[1 - this.w.side];
    for (const [i, p] of [a, o, a, o].entries()) {
      await this.gripTo([p[0], p[1] - 34], 420);
      await this.gripTo([p[0] + (i % 2 ? -10 : 10), p[1] - 18], 280);
      if (i % 2 === 0) { this.push('?', 'lost'); this.ui(); }
    }
  }
  // after a backward shift its memory no longer fits the scene: it wanders and grabs at nothing
  async wander() {
    this.lost = true;
    this.say('bad', '😵 Lost · the scene doesn’t match its memory, so its actions make no sense.');
    const o = P.plates[1 - this.w.side], t = P.plates[this.w.side];
    const spots = shuffle([[o[0], o[1] - 6], [P.rack[0] + 34, P.rack[1] + 20], [P.holder[0] + 34, P.holder[1] + 30],
      [104, 78], [(o[0] + t[0]) / 2, 88], [P.basket[0] + 40, P.basket[1] - 30]]).slice(0, 4);
    for (let i = 0; i < spots.length; i++) {
      const [x, y] = spots[i];
      await this.gripTo([x, y - AO], 430);
      await this.fingers(1); await PG.wait(140); await this.fingers(0);
      await this.gripTo([x + (i % 2 ? 16 : -16), y - AO - 10], 200);
      await this.gripTo([x + (i % 2 ? -8 : 8), y - AO], 200);
      if (i % 2 === 0) { this.push('?', 'lost'); this.ui(); }
    }
  }
  baseFinish() {
    this.setAlarm(false);
    const done = courseIndex(this.w) === 5;
    if (this.lost) { this.stamp = 'bad'; this.setStatus('bad', `${badge('failure')} Lost after the shift: it never got back on track.`); }
    else if (this.failText) { this.stamp = 'bad'; this.setStatus('bad', `${badge('failure')} ${this.failText}`); }
    else if (done && this.ghostUsed) { this.stamp = 'ghost'; this.setStatus('ghost', `${badge('ghost')} The plate is on the rack, but only after repeating what the person had already done. Not a success after a shift.`); }
    else if (done) { this.stamp = 'ok'; this.setStatus('ok', `${badge('success')} Task completed.`); }
    else { this.stamp = 'bad'; this.setStatus('bad', `${badge('failure')} Task not completed.`); }
    this.ui();
  }
  // ---- rendering ----
  ui() {
    const cells = this.mem.map(m => ({ c: m.t, k: m.k }));
    const live = cells.map(c => c.c !== 'cut').lastIndexOf(true);
    cells.forEach((c, i) => { if (i === live) c.c += ' now'; });
    if (this.ours && this.b < 5) for (let k = this.b + 1; k <= 5; k++) cells.push({ c: 'future', k: String(k) });
    const els = this.tape.children;
    cells.forEach((c, i) => {
      const txt = (c.c.startsWith('ghost') ? '👻' : '') + c.k, cls = `cell ${c.c}`;
      let e = els[i];
      if (!e) { e = document.createElement('i'); this.tape.appendChild(e); }
      if (e.className !== cls) e.className = cls;
      if (e.textContent !== txt) e.textContent = txt;
      e.title = c.k === 'S' ? 'start' : c.k === '?' ? 'a frame that matches nothing' : (c.c.startsWith('future') ? 'imagined: ' : '') + STEP[+c.k];
    });
    while (els.length > cells.length) this.tape.lastChild.remove();
    this.statusEl.className = 'status ' + this.st[0]; this.statusEl.innerHTML = this.st[1];
    if (this.locEl) {
      const p = Array(7).fill(.04); p[this.loc] = .74; if (this.loc > 0 && this.loc < 6) p[this.loc - 1] = .12; if (this.loc < 5) p[this.loc + 1] = Math.max(p[this.loc + 1], .1);
      $$('.bar', this.locEl).forEach((b, i) => { b.classList.toggle('peak', i === this.loc); $('i', b).style.height = `${Math.round(4 + p[i] * 38)}px`; });
    }
    const s = this.q.stamp;
    s.setAttribute('opacity', this.stamp ? 1 : 0);
    if (this.stamp) { s.querySelector('circle').setAttribute('fill', { ok: '#3B8A57', ghost: '#B07A12', bad: '#BF4436' }[this.stamp]); s.querySelector('text').textContent = { ok: '✓', ghost: '👻', bad: '✕' }[this.stamp]; }
    this.facts();
  }
  // what this robot's memory claims about the task, flagged when it contradicts the scene after a shift
  facts() {
    const w = this.w, b = this.b;
    const busy = [w.lime, w.plate, w.otherPlate].some(v => v === 'hand' || v === 'grip');
    const t = this.target(), misled = t !== w.side;
    const items = [['lime moved', b >= 1, w.lime === 'basket'], ['brushed', b >= 3, w.brushed], ['racked', b >= 5, w.plate === 'rack']];
    const html = `<span class="fact key${misled ? ' wrong' : ''}">🧠 lime was on the <b>${SIDE[t]}</b> plate${misled ? '<em>wrong</em>' : ''}</span>` + items.map(([label, believes, truth]) => {
      const wrong = !this.ours && this.shiftHit && !busy && believes !== truth;
      return `<span class="fact${believes ? ' yes' : ''}${wrong ? ' wrong' : ''}">${label} ${believes ? '✓' : '✗'}${wrong ? `<em>${believes ? 'wrong' : 'outdated'}</em>` : ''}</span>`;
    }).join('');
    if (html !== this.factsHTML) { this.factsHTML = html; this.factsEl.innerHTML = html; }
  }
  draw() {
    const w = this.w, g = this.grip, hd = this.hand || P.out, q = this.q, home = P.plates[w.side], other = P.plates[1 - w.side];
    const car = who => (who === 'grip' ? [g[0], g[1] + AO] : [hd[0], hd[1] - HO]);
    const psT = w.plate === 'rack' ? .52 : w.plate === 'mat' ? 1 : .82;
    this.ps += (psT - this.ps) * .2;
    this.psO += ((w.otherPlate === 'rack' ? .52 : w.otherPlate === 'mat' ? 1 : .82) - this.psO) * .2;
    const plate = w.plate === 'mat' ? home : w.plate === 'rack' ? P.rack : car(w.plate);
    const lime = w.lime === 'plate' ? [plate[0] - 4 * this.ps, plate[1] + 3 * this.ps] : w.lime === 'basket' ? P.basket : car(w.lime);
    const sponge = w.sponge === 'holder' ? P.holder : w.sponge === 'dropped' ? P.dropped : car(w.sponge);
    const otherAt = w.otherPlate === 'mat' ? other : w.otherPlate === 'rack' ? P.rack : car(w.otherPlate);
    q.other.setAttribute('transform', `translate(${otherAt[0].toFixed(1)},${otherAt[1].toFixed(1)}) scale(${this.psO.toFixed(3)})`);
    q.plate.setAttribute('transform', `translate(${plate[0].toFixed(1)},${plate[1].toFixed(1)}) scale(${this.ps.toFixed(3)})`);
    q.lime.setAttribute('transform', `translate(${lime[0].toFixed(1)},${lime[1].toFixed(1)}) scale(${w.lime === 'plate' ? Math.max(.6, this.ps).toFixed(3) : 1})`);
    q.sponge.setAttribute('transform', `translate(${sponge[0].toFixed(1)},${sponge[1].toFixed(1)})`);
    // the moment the lime leaves, both plates look the same: "?", then memory picks one
    if (w.lime === 'basket' && this.limeWas !== 'basket') this.askUntil = PG.t + 1500;
    this.limeWas = w.lime;
    const pointed = this.target(), asking = PG.t < this.askUntil;
    const ringOn = !asking && !this.lost && !this.unsure && w.lime === 'basket' && (pointed === w.side ? w.plate : w.otherPlate) === 'mat';
    q.q1.setAttribute('opacity', asking || this.unsure ? 1 : 0); q.q2.setAttribute('opacity', asking || this.unsure ? 1 : 0);
    q.ring.setAttribute('opacity', ringOn && !this.alarm ? 1 : 0); q.ring.setAttribute('transform', `translate(${P.plates[pointed][0]},${P.plates[pointed][1]})`);
    q.grip.setAttribute('transform', `translate(${g[0].toFixed(1)},${g[1].toFixed(1)})`);
    q.f1.setAttribute('x', (-12 + 4 * this.closed).toFixed(2)); q.f2.setAttribute('x', (8 - 4 * this.closed).toFixed(2));
    q.arm.setAttribute('x2', g[0].toFixed(1)); q.arm.setAttribute('y2', (g[1] - 6).toFixed(1));
    q.person.setAttribute('opacity', this.hand ? 1 : 0);
    if (this.hand) {
      const el = [hd[0] + 30, hd[1] + 62], sh = [hd[0] + 52, hd[1] + 150];
      q.palm.setAttribute('cx', hd[0].toFixed(1)); q.palm.setAttribute('cy', hd[1].toFixed(1));
      for (const [ln, a, b] of [[q.fore, hd, el], [q.sleeve, el, sh]]) { ln.setAttribute('x1', a[0].toFixed(1)); ln.setAttribute('y1', a[1].toFixed(1)); ln.setAttribute('x2', b[0].toFixed(1)); ln.setAttribute('y2', b[1].toFixed(1)); }
    }
    const wob = Math.sin(PG.t / 120) * 3;
    q.ghost.setAttribute('opacity', this.alarm ? 1 : 0);
    if (this.alarm) { q.ghost.setAttribute('x', (g[0] + 13).toFixed(1)); q.ghost.setAttribute('y', (g[1] - 3 + wob).toFixed(1)); }
    // ghost signals: flashing frame and banner, a trail behind the arm, and the phantom thing it thinks is there
    q.alarm.setAttribute('opacity', this.alarm ? (.6 + .4 * Math.sin(PG.t / 110)).toFixed(2) : 0);
    q.banner.setAttribute('opacity', this.alarm ? 1 : 0);
    if (this.alarm) {
      const last = this.trail[this.trail.length - 1];
      if (!last || Math.hypot(g[0] - last[0], g[1] - last[1]) > 2) this.trail.push([g[0], g[1]]);
    }
    q.trail.setAttribute('points', this.trail.map(p => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' '));
    const ph = this.phantom;
    q.phantom.setAttribute('opacity', ph && ph.kind === 'lime' ? 1 : 0);
    if (ph && ph.kind === 'lime') {
      const at = ph.at === 'grip' ? [g[0], g[1] + AO] : ph.at === 'basket' ? P.basket : limeOn(w.side);
      q.phantom.setAttribute('transform', `translate(${at[0].toFixed(1)},${at[1].toFixed(1)})`);
    }
    q.pdirt.setAttribute('opacity', ph && ph.kind === 'dirt' ? 1 : 0);
    q.pdirt.setAttribute('transform', `translate(${P.plates[pointed][0]},${P.plates[pointed][1]})`);
    q.lost.setAttribute('opacity', this.lost ? 1 : 0);
    if (this.lost) { q.lost.setAttribute('x', (g[0] + 13).toFixed(1)); q.lost.setAttribute('y', (g[1] - 1 + wob).toFixed(1)); }
    this.facts();
  }
}

const PG = {
  t: 0, last: 0, visible: false, speed: 1, tweens: [], waits: [], epoch: 0,
  demo: 1, plays: 0, seen: {}, mode: null, started: false, lanes: null, el: null,
  buddy: null, sayEl: null, moodUntil: 0, moodSeq: 0, nextWork: null, tickT: 0,
  tween(d, f) { return new Promise(res => this.tweens.push({ t0: this.t, d, f, res })); },
  wait(ms) { return new Promise(res => this.waits.push({ t: this.t + ms, res })); },
  frame(now) {
    const dt = Math.min(50, now - (this.last || now)); this.last = now;
    if (this.visible) this.t += dt * this.speed;
    for (const tw of this.tweens.slice()) {
      const k = tw.d > 0 ? Math.min(1, (this.t - tw.t0) / tw.d) : 1;
      tw.f(k);
      if (k >= 1) { this.tweens.splice(this.tweens.indexOf(tw), 1); tw.res(); }
    }
    for (const w of this.waits.slice()) if (this.t >= w.t) { this.waits.splice(this.waits.indexOf(w), 1); w.res(); }
    if (this.visible && this.lanes) { this.lanes.base.draw(); this.lanes.ours.draw(); }
    requestAnimationFrame(n => this.frame(n));
  },
  init() {
    const el = this.el = $('#playground'); if (!el) return;
    this.lanes = { base: new Lane($('[data-lane="base"]', el), false), ours: new Lane($('[data-lane="ours"]', el), true) };
    const slot = $('.pg-buddy', el), b = slot && cloneMascot('pg');
    this.sayEl = $('.pg-say', el);
    if (b) {                                  // a mini mascot that reacts to each shift
      this.buddy = b;
      slot.appendChild(b);
      if (reduced) b.pauseAnimations();
      this.calm = ['idle', 'pick a shift for<br>my plate! ☝️'];
      this.speak(this.calm[1]);
      this.initPal(slot);
    }
    const card = D => `<button class="demo ${D.dir}" data-i="${DEMOS.indexOf(D)}"><span class="demo-sym">${D.sym}</span><span class="demo-ico">${D.ico}</span><span class="demo-name">${esc(D.name)}</span></button>`;
    const grp = (dir, title) => `<div class="demo-grp ${dir}"><div class="demo-grp-t">${title}</div><div class="demo-row">${DEMOS.filter(D => D.dir === dir).map(card).join('')}</div></div>`;
    $('.pg-choose', el).innerHTML = grp('fwd', '▶▶ Forward shifts: the person does a step for the robot') + grp('bwd', '◀◀ Backward shifts: the person undoes a step') + grp('none', '● Reference');
    $$('.demo', el).forEach(b => b.addEventListener('click', () => this.play(+b.dataset.i)));
    $('.replay-btn', el).addEventListener('click', () => this.play(this.demo));
    $$('.pg-speed button', el).forEach(b => b.addEventListener('click', () => { this.speed = +b.dataset.s; $$('.pg-speed button', el).forEach(x => x.classList.toggle('is-active', x === b)); }));
    this.story('Pick a shift above to watch it.');
    this.ui();
    new IntersectionObserver(ents => {
      this.visible = ents[0].isIntersecting;
      if (this.visible && !this.started) { this.started = true; this.play(1); }
    }, { threshold: .25 }).observe(el);
    requestAnimationFrame(n => this.frame(n));
  },
  play(i) {
    this.demo = i;
    this.epoch++; this.tweens = []; this.waits = [];
    const side = this.plays++ % 2;          // the lime starts on the other plate each run: only memory tells them apart
    this.lanes.base.reset(side); this.lanes.ours.reset(side);
    const D = DEMOS[i];
    const modes = BASE_MODES[D.id];
    this.mode = modes ? modes[(this.seen[D.id] || 0) % modes.length] : null;
    this.moodUntil = 0; this.nextWork = null;
    this.react('work', D.id === 'none' ? 'nobody around… just<br>me and my plate ♪' : `la la la… the lime is on<br>the ${SIDE[side]} plate ♪`);
    this.story(this.head(D) + ' ' + esc(D.cap), D.dir === 'none' ? '' : D.dir);
    this.ui();
    this.run(this.epoch);
  },
  head(D) { return `<span class="clock">${D.sym} ${esc(D.name)} · lime on the ${SIDE[this.lanes.ours.w.side]} plate</span>`; },
  // Both robots do the same steps until the person steps in; then each carries on by itself.
  async run(ep) {
    const { base, ours } = this.lanes, D = DEMOS[this.demo];
    await this.wait(700);
    const upto = D.shift ? D.after : 5;
    for (let k = 1; k <= upto; k++) {
      await Promise.all([base.baseStep(k), ours.oursStep(k)]); if (ep !== this.epoch) return;
      await this.wait(250);
    }
    if (D.shift) {
      await Promise.all([base.retreat(), ours.retreat()]);       // make room for the person
      await this.runShift(D.shift); if (ep !== this.epoch) return;
      if (this.mode) this.seen[D.id] = (this.seen[D.id] || 0) + 1;
      await this.wait(300);
    }
    const oursRest = async () => {
      const l = courseIndex(ours.w);
      if (l >= 0 && l !== ours.b) await ours.jump(l);
      for (let k = ours.b + 1; k <= 5; k++) await ours.oursStep(k);
      await ours.oursFinish();
    };
    const baseRest = async () => {
      if (D.dir === 'bwd') await base.wander();
      else if (this.mode) await base.forward(this.mode);
      else for (let k = base.b + 1; k <= 5; k++) await base.baseStep(k);
      base.baseFinish();
    };
    await Promise.all([oursRest(), baseRest()]); if (ep !== this.epoch) return;
    const modes = BASE_MODES[D.id];
    const next = modes ? `This time the baseline ${MODE_TEXT[this.mode]} (${modes.indexOf(this.mode) + 1} of ${modes.length} behaviors seen on the real robot). ↻ Replay for another.` : 'Pick another shift, or ↻ replay.';
    this.story(`${this.head(D)} ${esc(D.cap)} <b>Result:</b> RoboRAM ${badge(STAMP_OUTCOME[ours.stamp])} baseline ${badge(STAMP_OUTCOME[base.stamp])} <span class="next-hint">${next}</span>`, D.dir === 'none' ? '' : D.dir);
  },
  async runShift(id) {
    const S = SHIFT[id], { base, ours } = this.lanes, D = DEMOS[this.demo];
    const act = [base, ours].filter(L => S.ok(L.w));
    if (!act.length) return;
    const c = { ...ours.w }; S.eff(c);
    const a = courseIndex(ours.w), z = courseIndex(c);
    const where = a >= 0 && z >= 0 ? ` The scene ${S.dir === 'bwd' ? 'goes back' : 'jumps ahead'} from entry <b>${ent(a)}</b> to entry <b>${ent(z)}</b>.` : '';
    this.story(`${this.head(D)} <b>The person ${esc(S.verb)}.</b>${where}`, S.dir);
    for (const L of act) {
      if (L.ours) { L.loc = 6; L.say('pause', '❚❚ Pause · someone is moving things, so the scene matches no entry.'); }
      else L.say('', `Keeps appending frames. Its memory still ends at entry ${ent(L.b)}.`);
    }
    const R = REACT[D.id] || {};
    if (R.mood) this.react(R.mood, R.say, 1800);
    await Promise.all(act.map(L => S.run(L)));
    act.forEach(L => { L.shiftHit = true; L.personDid = new Set(S.does || []); L.ui(); });
    this.react('think', 'hmm… so which step<br>is my plate at? 🤔', 1000);
  },
  // Show a mood on the mini mascot, keeping the previous one for at least its `hold` (virtual ms) so each reaction can be seen.
  react(mood, line, hold = 0) {
    if (!this.buddy) return;
    const ep = this.epoch;
    const go = () => {
      if (ep !== this.epoch) return;
      this.calm = [mood, line || (this.calm ? this.calm[1] : '')];
      if (this.pal && this.pal.busy()) return;          // being carried or flying: keep that face, it catches up on landing
      this.moodSeq++; setMood(this.buddy, mood); if (line) this.speak(line);
      this.moodUntil = this.t + hold;
    };
    const left = this.moodUntil - this.t;
    if (left > 0) this.wait(left).then(go); else go();
  },
  speak(html) {
    const s = this.sayEl; if (!s || s.innerHTML === html) return;
    s.innerHTML = html; s.classList.remove('pop'); void s.offsetWidth; s.classList.add('pop');
    if (this.pal) this.pal.placeSay();
  },
  // The mini mascot can be picked up and carried around the playground card (its speech bubble follows).
  // Let go and it flies home along an arc, then lands with a squash. Positions are layout offsets inside .pg-now,
  // so the pop and hover animations never disturb the maths.
  initPal(slot) {
    const now = $('.pg-now', this.el), say = this.sayEl, card = this.el, PAD = 8, GAP = 14;
    const st = { dx: 0, dy: 0, drag: false, flying: false, swallow: false, vx: 0, start: null, trailT: 0 };
    const clamp = (v, a, b) => Math.min(Math.max(v, a), Math.max(a, b));
    const box = () => {                     // the card's edges, in .pg-now's coordinates
      const c = card.getBoundingClientRect(), n = now.getBoundingClientRect();
      return { l: c.left - n.left + PAD, t: c.top - n.top + PAD, r: c.right - n.left - PAD, b: c.bottom - n.top - PAD };
    };
    const away = () => Math.hypot(st.dx, st.dy) > 1;
    const placeSay = () => {
      if (!say) return;
      say.classList.toggle('pal-away', away());
      if (!away()) { say.style.translate = ''; say.classList.remove('tail-r'); return; }
      const B = box(), bx = slot.offsetLeft + st.dx, by = slot.offsetTop + st.dy, bw = slot.offsetWidth, bh = slot.offsetHeight;
      const sw = say.offsetWidth, sh = say.offsetHeight;
      let x = bx + bw + GAP, flip = false;
      if (x + sw > B.r) { x = bx - GAP - sw; flip = true; }
      if (x < B.l) { x = clamp(bx + bw + GAP, B.l, B.r - sw); flip = false; }
      const y = clamp(by + bh / 2 - sh / 2, B.t, B.b - sh);
      say.style.translate = `${Math.round(x - say.offsetLeft)}px ${Math.round(y - say.offsetTop)}px`;
      say.classList.toggle('tail-r', flip);
    };
    const put = (dx, dy, keepIn) => {
      if (keepIn) {
        const B = box();
        dx = clamp(dx, B.l - slot.offsetLeft, B.r - slot.offsetWidth - slot.offsetLeft);
        dy = clamp(dy, B.t - slot.offsetTop, B.b - slot.offsetHeight - slot.offsetTop);
      }
      st.dx = dx; st.dy = dy;
      slot.style.translate = away() ? `${dx.toFixed(1)}px ${dy.toFixed(1)}px` : '';
      now.classList.toggle('pal-away', away());
      placeSay();
    };
    const tilt = d => slot.style.setProperty('--tilt', `${d.toFixed(1)}deg`);
    // pendulum swing while carried: it hangs from your hand and lags behind
    const swing = () => {
      if (!st.drag) return;
      st.vx *= .84; tilt(clamp(st.vx * 2.6, -26, 26));
      requestAnimationFrame(swing);
    };
    const sparkle = () => {                 // a little trail behind it while it flies home
      const s = h('span', { class: 'pal-trail', 'aria-hidden': 'true' }, ['✦', '♥', '✧'][st.trailT++ % 3]);
      s.style.left = `${slot.offsetLeft + st.dx + slot.offsetWidth / 2 + (Math.random() - .5) * 26}px`;
      s.style.top = `${slot.offsetTop + st.dy + slot.offsetHeight * .62 + (Math.random() - .5) * 18}px`;
      now.appendChild(s); setTimeout(() => s.remove(), 700);
    };
    const land = () => {
      st.flying = false; slot.classList.remove('is-flying'); tilt(0); put(0, 0);
      const seq = ++this.moodSeq;
      setMood(this.buddy, 'joy'); this.speak('home sweet<br>home ♪');
      clearTimeout(this.tickT);
      this.tickT = setTimeout(() => { if (seq === this.moodSeq && this.calm) { setMood(this.buddy, this.calm[0]); this.speak(this.calm[1]); } }, 1500);
    };
    const flyHome = () => {
      const fx = st.dx, fy = st.dy, dist = Math.hypot(fx, fy);
      if (dist < 2 || reduced) { land(); return; }
      const T = Math.min(1000, 450 + dist * .45), arc = Math.min(140, 26 + dist * .24), t0 = performance.now();
      st.flying = true; slot.classList.add('is-flying');
      let lastTrail = 0;
      const step = t => {
        if (st.drag) return;                                 // caught again mid-flight
        const k = Math.min(1, (t - t0) / T), e = ease(k), lift = Math.sin(Math.PI * k);
        put(fx * (1 - e), fy * (1 - e) - arc * lift, false);
        tilt(-(fx / dist) * 18 * lift);                       // leans into the direction it flies
        if (t - lastTrail > 60 && k < .92) { lastTrail = t; sparkle(); }
        if (k < 1) requestAnimationFrame(step); else land();
      };
      requestAnimationFrame(step);
    };
    slot.addEventListener('pointerdown', e => {
      if (e.button !== 0) return;
      st.start = { x: e.clientX, y: e.clientY, dx: st.dx, dy: st.dy, id: e.pointerId };
      try { slot.setPointerCapture(e.pointerId); } catch (_) { /* pointer already gone */ }   // a quick flick still drags
    });
    slot.addEventListener('pointermove', e => {
      const s0 = st.start; if (!s0 || e.pointerId !== s0.id) return;
      const mx = e.clientX - s0.x, my = e.clientY - s0.y;
      if (!st.drag) {
        if (Math.hypot(mx, my) < 6) return;                  // a small wiggle is still a click (tickle)
        st.drag = true; st.vx = 0; st.flying = false;
        slot.classList.remove('is-flying'); slot.classList.add('is-held');
        clearTimeout(this.tickT); this.moodSeq++;
        setMood(this.buddy, 'starstruck'); this.speak('wheee! I can<br>fly! ✨');
        if (!reduced) requestAnimationFrame(swing);
      }
      e.preventDefault();
      const px = st.dx;
      put(s0.dx + mx, s0.dy + my, true);
      st.vx += (st.dx - px) * .35;
    });
    const end = e => {
      const s0 = st.start; if (!s0 || e.pointerId !== s0.id) return;
      st.start = null;
      if (!st.drag) return;
      st.drag = false; st.swallow = true; slot.classList.remove('is-held'); tilt(0);
      setTimeout(() => { st.swallow = false; }, 0);           // the click that ends a drag is not a tickle
      this.speak('back home I<br>go! 💨');
      flyHome();
    };
    slot.addEventListener('pointerup', end);
    slot.addEventListener('pointercancel', end);
    slot.addEventListener('lostpointercapture', end);
    slot.addEventListener('click', e => { if (st.swallow) { st.swallow = false; return; } this.tickle(e); });
    addEventListener('resize', () => { if (away() && !st.flying) put(st.dx, st.dy, true); });
    this.pal = { placeSay, busy: () => st.drag || st.flying };
  },
  tickle(e) {
    const slot = this.buddy.parentElement, r = slot.getBoundingClientRect();
    burst(slot, e && e.clientX ? e.clientX - r.left : r.width / 2, e && e.clientY ? e.clientY - r.top : r.height * .3);
    const prev = this.calm ? this.calm.slice() : [this.buddy.dataset.mood, this.sayEl.innerHTML], seq = ++this.moodSeq;
    setMood(this.buddy, 'joy'); this.speak('hehe! don’t make me<br>drop the plate ✨');
    clearTimeout(this.tickT);
    this.tickT = setTimeout(() => { if (seq === this.moodSeq) { setMood(this.buddy, prev[0]); this.speak(prev[1]); } }, 1400);
  },
  story(html, kind) {
    const s = $('#pg-story'); if (!s) return;
    s.className = 'pg-story' + (kind ? ` is-shift ${kind}` : ''); s.innerHTML = `<span>${html}</span>`;
  },
  ui() { if (this.el) $$('.demo', this.el).forEach(b => { const on = +b.dataset.i === this.demo; b.classList.toggle('is-active', on); b.setAttribute('aria-pressed', on); }); },
};

/* ======================= misc ui ======================= */
function initNav() {
  const nav = $('.topnav'), tp = $('#tape-progress'), fill = $('.tape-fill', tp), now = $('.tape-now', tp);
  const links = $$('.navlinks a'); const secs = links.map(a => $(a.getAttribute('href'))).filter(Boolean);
  let ticking = false;
  const upd = () => {
    ticking = false;
    const y = scrollY, H = document.documentElement.scrollHeight - innerHeight, p = H > 0 ? y / H : 0;
    fill.style.width = `${p * 100}%`; now.style.left = `${Math.min(99, Math.max(1, p * 100))}%`;
    tp.classList.toggle('is-on', y > 200); nav.classList.toggle('is-scrolled', y > 10);
    let cur = null; for (const s of secs) if (s.getBoundingClientRect().top < innerHeight * .35) cur = s;
    links.forEach(a => a.classList.toggle('is-current', cur && a.getAttribute('href') === '#' + cur.id));
  };
  addEventListener('scroll', () => { if (!ticking) { ticking = true; requestAnimationFrame(upd); } }, { passive: true });
  upd();
}
function initReveal() {
  const els = $$('.section-x .h2-x, .section-x .lead-x, .card-x, .stats, .ops, .stages');
  els.forEach(e => e.classList.add('reveal'));
  const io = new IntersectionObserver(ents => ents.forEach(e => { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } }), { threshold: .08 });
  els.forEach(e => io.observe(e));
}
function initCounts() {
  const io = new IntersectionObserver(ents => ents.forEach(e => {
    if (!e.isIntersecting) return; io.unobserve(e.target);
    const el = e.target, to = parseFloat(el.dataset.to), t0 = performance.now(), D = reduced ? 0 : 1400;
    const f = now => { const k = D ? Math.min(1, (now - t0) / D) : 1; el.textContent = (to * (1 - Math.pow(1 - k, 3))).toFixed(1); if (k < 1) requestAnimationFrame(f); };
    requestAnimationFrame(f);
  }), { threshold: .5 });
  $$('.count').forEach(c => io.observe(c));
}
// Each mood switches on a set of the mascot's parts ([data-p]: antenna, eyes, brows, mouth, arms, effects); CSS adds the motion.
const MOODS = {
  idle:       'ant e-norm m-smile al-down ar-wave',
  work:       'ant e-norm m-cat al-down ar-down x-notes',
  surprised:  'ant e-wide b-up m-o al-up ar-up x-bang',
  touched:    'ant-heart e-shiny m-tiny al-down ar-down x-hearts',
  dizzy:      'ant e-spiral m-wavy al-down ar-down x-orbit',
  starstruck: 'ant e-star m-grin al-up ar-up x-spark',
  grumpy:     'ant e-grump b-angry m-pout al-down ar-down x-anger',
  panic:      'ant e-wide b-sad m-wavy al-up ar-up x-sweat x-bang2',
  sad:        'ant e-shiny b-sad m-frown al-down ar-down x-tear',
  think:      'ant e-up m-hmm al-down ar-chin x-dots',
  rewind:     'ant e-squint m-grin al-down ar-down x-rew',
  ffwd:       'ant e-happy m-grin al-up ar-up x-ffwd',
  joy:        'ant-heart e-happy m-grin al-down ar-wave x-hearts x-spark',
};
// A fresh copy of the mascot artwork (from <template id="mascot-tpl">), with its gradient ids made unique.
function cloneMascot(suffix) {
  const tpl = $('#mascot-tpl'); if (!tpl) return null;
  const b = tpl.content.querySelector('svg').cloneNode(true);
  b.setAttribute('aria-hidden', 'true'); b.setAttribute('focusable', 'false');
  for (const n of $$('[id]', b)) { const o = n.id; n.id = `${o}-${suffix}`; for (const r of $$(`[fill="url(#${o})"]`, b)) r.setAttribute('fill', `url(#${o}-${suffix})`); }
  return b;
}
function setMood(svg, mood) {
  if (!svg || !MOODS[mood]) return;
  const on = new Set(MOODS[mood].split(' '));
  for (const p of svg.querySelectorAll('.mp')) p.classList.toggle('on', on.has(p.dataset.p));
  if (svg.dataset.mood !== mood) {
    svg.dataset.mood = mood;
    const s = svg.querySelector('.m-squash'); s.classList.remove('go'); s.getBoundingClientRect(); s.classList.add('go');
  }
}
const HERO_MOODS = [
  ['surprised', 'hey! who put my lime<br>in the basket? 😮', '😮'],
  ['think', 'hmm… did I brush<br>this plate yet? 🤔', '🤔'],
  ['grumpy', 'the lime is back on<br>my plate?! 😤', '😤'],
  ['rewind', 'fine, lime out and<br>brush it again ◀◀', '◀'],
  ['touched', 'you brushed my<br>plate for me? 🥹', '🥹'],
  ['ffwd', 'plate’s already clean!<br>straight to the rack ▶▶', '▶'],
  ['dizzy', 'lime gone AND plate<br>brushed?! 😵‍💫', '😵‍💫'],
  ['joy', 'plate on the rack,<br>squeaky clean ✨', '😊'],
];
// a little burst of hearts, stars and notes where the mascot was poked
function burst(host, x, y) {
  if (reduced) return;
  const G = [['♥', '#E8746A'], ['✦', '#F2B33D'], ['♪', '#9A5E2C'], ['★', '#F2B33D'], ['♥', '#C97B6E']];
  for (let k = 0; k < 7; k++) {
    const a = -Math.PI / 2 + (k - 3) * .42 + (Math.random() - .5) * .3, r = 38 + Math.random() * 26, [ch, col] = G[k % G.length];
    const s = h('span', { class: 'burst' }, ch);
    s.style.cssText = `--x0:${x - 6}px;--y0:${y - 8}px;--dx:${Math.cos(a) * r}px;--dy:${Math.sin(a) * r}px;--r:${(Math.random() - .5) * 90}deg;color:${col}`;
    host.appendChild(s); setTimeout(() => s.remove(), 800);
  }
}
function initMascot() {
  const m = $('#mascot'), b = $('.hero-art .bubble'), art = $('.hero-art'), stage = $('.m-stage'); if (!m) return;
  setMood(m, 'idle');
  if (reduced) m.pauseAnimations();
  const dots = $('.md-dots'), lbl = $('.md-lbl'), dex = $('.mood-dex');
  dots.innerHTML = HERO_MOODS.map(() => '<i></i>').join('');
  const got = new Set();
  let i = -1, poked = false;
  const poke = e => {
    i = (i + 1) % HERO_MOODS.length; const [mood, line, ico] = HERO_MOODS[i];
    setMood(m, mood); b.innerHTML = line; b.classList.remove('pop'); void b.offsetWidth; b.classList.add('pop');
    poked = true; art.classList.add('poked');
    got.add(i);
    [...dots.children].forEach((d, k) => { if (got.has(k)) { if (!d.classList.contains('got')) { d.classList.add('got'); d.textContent = HERO_MOODS[k][2]; } } d.classList.toggle('now', k === i); });
    const all = got.size === HERO_MOODS.length;
    lbl.textContent = all ? 'all moods found! 🎉' : `moods ${got.size}/${HERO_MOODS.length}`;
    dex.classList.toggle('all', all);
    const r = stage.getBoundingClientRect();
    const x = e && e.clientX ? e.clientX - r.left : r.width / 2, y = e && e.clientY ? e.clientY - r.top : r.height * .35;
    burst(stage, x, y);
  };
  m.addEventListener('click', poke);
  m.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); poke(); } });
  // until the first poke, a little hop every few seconds says "I'm clickable"
  const nudge = setInterval(() => {
    if (poked) { clearInterval(nudge); return; }
    const r = m.getBoundingClientRect(); if (r.bottom < 0 || r.top > innerHeight) return;
    const s = $('.m-squash', m); s.classList.remove('go'); s.getBoundingClientRect(); s.classList.add('go');
  }, 4000);
  const face = $('.m-face', m);                 // eyes follow the pointer
  if (reduced || !matchMedia('(pointer: fine)').matches) return;
  let raf = 0, px = 0, py = 0;
  addEventListener('pointermove', e => {
    px = e.clientX; py = e.clientY;
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      const r = m.getBoundingClientRect(); if (r.bottom < 0 || r.top > innerHeight) return;
      const dx = px - (r.left + r.width / 2), dy = py - (r.top + r.height * .37), d = Math.hypot(dx, dy) || 1, k = Math.min(1, d / 300);
      face.style.transform = `translate(${(dx / d * 7 * k).toFixed(1)}px, ${(dy / d * 5 * k).toFixed(1)}px)`;
    });
  }, { passive: true });
}
function initZoom() { $$('.zoomable').forEach(z => z.addEventListener('click', () => lbOpenImage(z.dataset.full, $('img', z).alt))); }
function initBib() {
  const b = $('#copy-bib'); if (!b) return;
  b.addEventListener('click', async () => { try { await navigator.clipboard.writeText($('#bib-text').textContent); b.textContent = 'copied ✓'; } catch { b.textContent = 'select & copy'; } setTimeout(() => b.textContent = 'copy', 1800); });
}

document.addEventListener('DOMContentLoaded', () => {
  lbInit(); initNav(); initReveal(); initCounts(); initMascot(); initZoom(); initBib(); PG.init();
  renderChart($('#chart-real'), 'real');
  fetch('static/data/sim.json?v=20261202f').then(r => r.json()).then(d => { renderBench($('[data-bench="rmbench"]'), 'rmbench', d); renderBench($('[data-bench="rma"]'), 'rma', d); });
  fetch('static/data/real.json?v=20261202f').then(r => r.json()).then(initExplorer);
});
})();
