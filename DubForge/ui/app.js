'use strict';
/* DubForge UI. Talks to dubforge_app.py over /api (token from the URL). */

const TOKEN = new URLSearchParams(location.search).get('t') || '';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const el = html => { const t = document.createElement('template'); t.innerHTML = html.trim(); return t.content.firstElementChild; };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function api(path, body, opts = {}) {
  const r = await fetch('/api/' + path, {
    method: body !== undefined ? 'POST' : 'GET',
    headers: { 'X-Token': TOKEN, 'Content-Type': 'application/json' },
    body: body !== undefined ? JSON.stringify(body) : undefined, keepalive: !!opts.keepalive,
  });
  const j = await r.json().catch(() => ({ error: 'Unexpected answer from DubForge' }));
  if (!r.ok) throw new Error(j && j.error || r.statusText);
  return j;
}
const q = (path, params) => path + '?' + new URLSearchParams({ ...params, t: TOKEN });
const src = (path, params) => '/api/' + q(path, params);   // for img/video URLs

/* ------------------------------------------------------------------ icons */
const P = {
  play: '<path d="M7 4.5v15l12-7.5z" fill="currentColor" stroke="none"/>',
  pause: '<path d="M7 4h3.5v16H7zM13.5 4H17v16h-3.5z" fill="currentColor" stroke="none"/>',
  playline: '<path d="M4 6h9M4 12h6M4 18h9"/><path d="M15 9.5v9l7-4.5z" fill="currentColor" stroke="none"/>',
  loop: '<path d="M17 2l3 3-3 3"/><path d="M4 11V9a4 4 0 0 1 4-4h12"/><path d="M7 22l-3-3 3-3"/><path d="M20 13v2a4 4 0 0 1-4 4H4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  open: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1"/><path d="M3 19l2.5-7h16L19 19z"/>',
  back: '<path d="M15 18l-6-6 6-6"/>',
  framebk: '<path d="M6 5v14"/><path d="M18 6l-8 6 8 6z"/>',
  framefw: '<path d="M18 5v14"/><path d="M6 6l8 6-8 6z"/>',
  jumpbk: '<path d="M11 18l-6-6 6-6"/><path d="M19 18l-6-6 6-6"/>',
  jumpfw: '<path d="M13 18l6-6-6-6"/><path d="M5 18l6-6-6-6"/>',
  undo: '<path d="M9 14L4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/>',
  redo: '<path d="M15 14l5-5-5-5"/><path d="M20 9H9a5 5 0 0 0 0 10h3"/>',
  keys: '<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
  build: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 12l8-4.5M12 12v9M12 12L4 7.5"/>',
  more: '<circle cx="5" cy="12" r="1.6" fill="currentColor"/><circle cx="12" cy="12" r="1.6" fill="currentColor"/><circle cx="19" cy="12" r="1.6" fill="currentColor"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  scissors: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4L8.1 15.9M14.5 14.5L20 20M8.1 8.1L12 12"/>',
  merge: '<path d="M8 6l4 4 4-4M12 10v10M5 3h14"/>',
  zin: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3M11 8v6M8 11h6"/>',
  zout: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3M8 11h6"/>',
  fit: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  game: '<rect x="2" y="7" width="20" height="11" rx="5"/><path d="M7 11v3M5.5 12.5h3M15.5 12h.01M18 13.5h.01"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
  film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
  shortcut: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
  wand: '<path d="M15 4V2M15 10V8M11 6h2M17 6h2M4 20L14 10"/><path d="M19 13l.7 1.3L21 15l-1.3.7L19 17l-.7-1.3L17 15l1.3-.7z" fill="currentColor"/>',
};
const icon = (n, cls = 'svg') => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${P[n] || ''}</svg>`;
const setBtn = (id, ic, label) => { const b = $(id); if (b) b.innerHTML = icon(ic) + (label ? `<span>${label}</span>` : ''); };

/* ------------------------------------------------------------- formatting */
const nLines = n => `${n} ${n === 1 ? 'line' : 'lines'}`;
function fmt(t, dec = 1) {
  t = Math.max(0, t || 0);
  const h = Math.floor(t / 3600), m = Math.floor(t % 3600 / 60), s = t % 60;
  const ss = s.toFixed(dec).padStart(dec ? 3 + dec : 2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`;
}
const fmtDur = t => { t = Math.round(t || 0); const h = Math.floor(t / 3600), m = Math.floor(t % 3600 / 60), s = t % 60; return h ? `${h} h ${m} min` : m ? `${m} min ${String(s).padStart(2, '0')} s` : `${s} s`; };
const fmtSize = b => b > 1e9 ? (b / 1e9).toFixed(1) + ' GB' : b > 1e6 ? Math.round(b / 1e6) + ' MB' : Math.round(b / 1e3) + ' KB';
const ago = ts => { const d = (Date.now() / 1000 - ts); if (d < 90) return 'just now'; if (d < 3600) return Math.round(d / 60) + ' min ago'; if (d < 86400) return Math.round(d / 3600) + ' h ago'; return new Date(ts * 1000).toLocaleDateString(); };
function parseTime(s) {
  s = String(s).trim().replace(',', '.'); if (!s) return null;
  let v = 0; for (const p of s.split(':')) { const n = parseFloat(p); if (isNaN(n)) return null; v = v * 60 + n; }
  return v;
}
const LANG_NAMES = { de: 'Deutsch', en: 'English', es: 'Español', fr: 'Français', pt: 'Português', it: 'Italiano', ru: 'Русский', ar: 'العربية', zh: '中文', da: 'Dansk', fi: 'Suomi', el: 'Ελληνικά', id: 'Bahasa Indonesia', ja: '日本語', ko: '한국어', nl: 'Nederlands', no: 'Norsk', pl: 'Polski', ro: 'Română', sv: 'Svenska', cs: 'Čeština', tr: 'Türkçe', uk: 'Українська', hu: 'Magyar', vi: 'Tiếng Việt' };
const PACK_LANG_NAMES = { GER: 'German', ENG: 'English', SPA: 'Spanish', FRE: 'French', POR: 'Portuguese', ITA: 'Italian', RUS: 'Russian', ARA: 'Arabic', CHI: 'Chinese', DAN: 'Danish', FIN: 'Finnish', GRE: 'Greek', IND: 'Indonesian', JPN: 'Japanese', KOR: 'Korean', DUT: 'Dutch', NOR: 'Norwegian', POL: 'Polish', ROM: 'Romanian', SWE: 'Swedish', CZE: 'Czech', TUR: 'Turkish', UKR: 'Ukrainian', HUN: 'Hungarian', VIE: 'Vietnamese' };
const PALETTE = ['#ff8a5c', '#5cc8ff', '#b99bff', '#5ce0a0', '#ffd25c', '#ff70aa', '#8ce8ff', '#c6e35c', '#ffa26b', '#93a3ff', '#e88cff', '#5cffd6'];

/* ------------------------------------------------------- toasts / modals */
function toast(msg, kind = '') {
  const t = el(`<div class="toast ${kind}">${kind === 'bad' ? icon('x') : kind === 'good' ? icon('check') : ''}<span>${esc(msg)}</span></div>`);
  $('#toasts').append(t);
  setTimeout(() => { t.style.transition = 'opacity .3s'; t.style.opacity = 0; setTimeout(() => t.remove(), 320); }, kind === 'bad' ? 6500 : 3200);
}
const failToast = e => toast(e.message || String(e), 'bad');

let modalClose = null;
function openModal(html, { onClose, wide } = {}) {
  const box = $('#modalBox');
  box.innerHTML = html;
  box.style.width = wide ? 'min(760px,100%)' : '';
  $('#modal').classList.add('on');
  modalClose = onClose || null;
  const f = box.querySelector('[autofocus]');
  if (f) setTimeout(() => f.focus(), 30);
  return box;
}
function closeModal() {
  $('#modal').classList.remove('on');
  const c = modalClose; modalClose = null;
  if (c) c();
}
$('#modal').addEventListener('mousedown', e => { if (e.target.id === 'modal' && !S.jobModal) closeModal(); });

function confirmBox(title, text, okLabel = 'OK', danger = false) {
  return new Promise(res => {
    const b = openModal(`<h2>${esc(title)}</h2><p class="sub">${text}</p>
      <div class="actions"><button class="btn ghost" data-a="no">Cancel</button><button class="btn ${danger ? 'danger' : 'primary'}" data-a="ok" autofocus>${esc(okLabel)}</button></div>`,
    { onClose: () => res(false) });
    b.querySelector('[data-a=ok]').onclick = () => { modalClose = null; closeModal(); res(true); };
    b.querySelector('[data-a=no]').onclick = () => closeModal();
  });
}
function promptBox(title, text, value = '', okLabel = 'OK', datalist = []) {
  return new Promise(res => {
    const b = openModal(`<h2>${esc(title)}</h2><p class="sub">${text}</p>
      <input class="input" id="pbIn" value="${esc(value)}" list="pbList" autofocus><datalist id="pbList">${datalist.map(d => `<option value="${esc(d)}">`).join('')}</datalist>
      <div class="actions"><button class="btn ghost" data-a="no">Cancel</button><button class="btn primary" data-a="ok">${esc(okLabel)}</button></div>`,
    { onClose: () => res(null) });
    const inp = b.querySelector('#pbIn');
    setTimeout(() => inp.select(), 40);
    const ok = () => { modalClose = null; closeModal(); res(inp.value.trim()); };
    b.querySelector('[data-a=ok]').onclick = ok;
    b.querySelector('[data-a=no]').onclick = () => closeModal();
    inp.addEventListener('keydown', e => { if (e.key === 'Enter') ok(); });
  });
}

function buildMenu(items, level) {
  const m = el(`<div class="pop on" data-level="${level}"></div>`);
  for (const it of items) {
    if (it === '-') { m.append(el('<hr>')); continue; }
    if (it.node) { m.append(it.node); continue; }
    if (it.header) { m.append(el(`<div class="hdr">${esc(it.header)}</div>`)); continue; }
    const lead = it.color ? `<span class="mdot" style="background:${it.color}"></span>` : icon(it.icon || 'more');
    const b = el(`<button class="${it.danger ? 'danger' : ''}" ${it.disabled ? 'disabled' : ''}>${lead}<span class="lbl">${esc(it.label)}</span>
      ${it.checked ? icon('check', 'svg tick') : ''}${it.kbd ? `<span class="kbd">${esc(it.kbd)}</span>` : ''}${it.sub ? '<span class="arrow">›</span>' : ''}</button>`);
    if (it.sub) {
      const open = () => {
        closeMenus(level + 1);
        const r = b.getBoundingClientRect();
        placeMenu(buildMenu(it.sub, level + 1), r.right - 4, r.top - 6, r.left);
      };
      b.onmouseenter = open;
      b.onclick = e => { e.stopPropagation(); open(); };
    } else {
      b.onmouseenter = () => closeMenus(level + 1);
      b.onclick = e => { e.stopPropagation(); closeMenus(); it.fn(); };
    }
    m.append(b);
  }
  return m;
}
function placeMenu(m, x, y, flipX) {
  document.body.append(m);
  const w = m.offsetWidth, h = m.offsetHeight;
  if (x + w > innerWidth - 8) x = flipX !== undefined ? flipX - w + 4 : innerWidth - w - 8;
  m.style.left = Math.max(8, x) + 'px';
  m.style.top = clamp(y, 8, innerHeight - h - 8) + 'px';
}
function closeMenus(fromLevel = 0) {
  $$('.pop[data-level]').forEach(m => { if (+m.dataset.level >= fromLevel) m.remove(); });
  $('#pop').classList.remove('on');
}
function menuAt(x, y, items) { closeMenus(); placeMenu(buildMenu(items, 0), x, y); }
function popMenu(anchor, items) {
  const r = anchor.getBoundingClientRect();
  menuAt(r.right - 200, r.bottom + 6, items);
}
document.addEventListener('mousedown', e => { if (!e.target.closest('.pop')) closeMenus(); });
document.addEventListener('keydown', e => {
  const open = $$('.pop[data-level]');
  if (!open.length || !/^[1-9]$/.test(e.key)) return;
  const top = open[open.length - 1];
  const b = [...top.querySelectorAll('button')].find(x => !x.disabled && (x.querySelector('.kbd') || {}).textContent === e.key);
  if (b) { e.preventDefault(); e.stopImmediatePropagation(); b.click(); }
}, true);
addEventListener('blur', () => closeMenus());


/* --------------------------------------------------------------- app state */
const S = { state: null, view: 'home', job: null, jobModal: null, jobDone: {}, polling: false };

function show(view) {
  const inEditor = v => v === 'editor' || v === 'cast';
  if (inEditor(S.view) && !inEditor(view)) { $('#vbox').prepend(vid); leaveEditor(); }
  if (S.view === 'wizard' && view !== 'wizard') stopPreview();
  S.view = view;
  $$('.view').forEach(v => v.classList.toggle('on', v.id === view));
  $$('#nav button').forEach(b => b.classList.toggle('on', b.dataset.view === view));
  if (view === 'home') renderProjects();
  if (view === 'packs') renderPacks();
  if (view === 'settings') renderSettings();
}
$$('#nav button').forEach(b => b.onclick = () => show(b.dataset.view));

/* -------------------------------------------------------------------- jobs */
function watchJob(job, opts = {}) {
  S.job = job;
  if (opts.onDone) S.jobDone[job.id] = opts.onDone;
  if (opts.modal !== false) showJobModal(job, opts);
  pollJob();
}
async function pollJob() {
  if (S.polling) return;
  S.polling = true;
  try {
    while (S.job && S.job.state === 'running') {
      await sleep(600);
      try { S.job = await api('job'); } catch (e) { continue; }
      if (!S.job) break;
      updateJobUI();
    }
    if (S.job) {
      updateJobUI();
      const cb = S.jobDone[S.job.id];
      delete S.jobDone[S.job.id];
      const j = S.job;
      if (S.jobModal) { S.jobModal = null; closeModal(); }
      if (j.state === 'done') { if (cb) cb(j); else toast(j.title + ': finished', 'good'); }
      else if (j.state === 'error') errorModal(j);
      else if (j.state === 'cancelled') toast('Cancelled');
    }
  } finally { S.polling = false; }
}
function errorModal(j) {
  const b = openModal(`<h2>That didn't work</h2><p class="sub">${esc(j.error || 'Something went wrong.')}</p>
    ${j.log && j.log.length ? `<div class="joblog">${esc(j.log.join('\n'))}</div>` : ''}
    <div class="actions"><button class="btn primary" autofocus>OK</button></div>`);
  b.querySelector('.btn').onclick = closeModal;
}
const STEP_SETS = {
  prep: [['Preparing the video', 0], ['Recognising speech', .10], ['Finding the cast', .80]],
  build: null, proxy: null,
};
function showJobModal(job, opts = {}) {
  S.jobModal = { opts };
  const steps = STEP_SETS[job.kind];
  openModal(`<h2>${esc(opts.heading || job.title)}</h2>
    ${opts.sub ? `<p class="sub">${esc(opts.sub)}</p>` : ''}
    ${steps ? `<div class="steps" id="jSteps">${steps.map((s, i) => `<div class="s" data-i="${i}"><span class="d">${i + 1}</span>${esc(s[0])}</div>`).join('')}</div>` : ''}
    <div class="joblabel" id="jLabel"></div>
    <div class="bar"><i id="jBar"></i></div>
    <div class="jobstats"><span id="jPct">0%</span><span id="jTime"></span></div>
    <details style="margin-top:14px"><summary class="muted" style="cursor:pointer">Details</summary><div class="joblog" id="jLog"></div></details>
    <div class="actions"><button class="btn ghost" id="jHide">Hide</button><button class="btn danger" id="jCancel">Cancel</button></div>`);
  $('#jHide').onclick = () => { S.jobModal = null; closeModal(); };
  $('#jCancel').onclick = async () => { $('#jCancel').disabled = true; $('#jLabel').textContent = 'Stopping…'; try { await api('cancel', {}); } catch (e) { failToast(e); } };
  updateJobUI();
}
function updateJobUI() {
  const j = S.job;
  const pill = $('#jobpill');
  if (!j || j.state !== 'running') pill.classList.remove('show');
  else {
    pill.classList.add('show');
    $('#pilltext').textContent = `${j.label} · ${Math.round(j.progress * 100)}%`;
    $('#pillring').style.strokeDashoffset = 56.5 * (1 - j.progress);
  }
  if (!S.jobModal || !j) return;
  const lab = $('#jLabel'); if (!lab) return;
  lab.textContent = j.label;
  $('#jBar').style.width = (j.progress * 100).toFixed(1) + '%';
  $('#jPct').textContent = Math.round(j.progress * 100) + '%';
  let t = `${fmtDur(j.elapsed)} so far`;
  if (j.progress > 0.04 && j.progress < 1) t += ` · about ${fmtDur(j.elapsed / j.progress * (1 - j.progress))} left`;
  $('#jTime').textContent = t;
  const log = $('#jLog'); if (log) { log.textContent = (j.log || []).join('\n'); }
  const steps = STEP_SETS[j.kind];
  if (steps) $$('#jSteps .s').forEach((s, i) => {
    const a = steps[i][1], b = i + 1 < steps.length ? steps[i + 1][1] : 1.01;
    s.classList.toggle('ok', j.progress >= b);
    s.classList.toggle('now', j.progress >= a && j.progress < b);
    s.querySelector('.d').innerHTML = j.progress >= b ? '✓' : i + 1;
  });
}
$('#jobpill').onclick = () => { if (S.job && S.job.state === 'running') showJobModal(S.job, {}); };

/* ---------------------------------------------------------------- projects */
async function renderProjects() {
  const box = $('#projects');
  let items = [];
  try { items = await api('projects'); } catch (e) { return failToast(e); }
  box.innerHTML = '';
  const nw = el(`<div class="card new"><div class="plus">${icon('plus')}</div><b>New pack from a video</b><span class="muted">mp4, mkv, webm, mov …</span></div>`);
  nw.onclick = startNew;
  box.append(nw);
  for (const p of items) {
    const thumb = p.thumb ? `background-image:url('${src('thumb', { id: p.id })}')` : 'background-image:linear-gradient(135deg,#232838,#151821)';
    const c = el(`<div class="card ${p.exists ? 'click' : ''}" style="${p.exists ? '' : 'opacity:.55'}">
      <div class="thumb" style="${thumb}">${p.exists ? `<span class="badge">${fmtDur(p.duration)}</span>` : '<span class="badge warn">folder missing</span>'}</div>
      <div class="body"><div class="title">${esc(p.title || p.path)}</div>
        <div class="meta">${p.exists ? `<span>${nLines(p.lines)}</span><span>${p.characters} ${p.characters === 1 ? 'character' : 'characters'}</span>${p.built && p.built.length ? `<span style="color:var(--good)">● built</span>` : ''}` : esc(p.path)}</div>
        <div class="meta"><span>${ago(p.opened)}</span></div></div>
      <button class="icon-btn menu">${icon('more')}</button></div>`);
    if (p.exists) c.onclick = e => { if (!e.target.closest('.menu')) openEditor(p.id); };
    c.querySelector('.menu').onclick = e => {
      e.stopPropagation();
      popMenu(e.currentTarget, [
        ...(p.exists ? [{ label: 'Open', icon: 'edit', fn: () => openEditor(p.id) },
          { label: 'Show in Explorer', icon: 'folder', fn: () => api('open', { what: 'project', id: p.id }).catch(failToast) }, '-'] : []),
        { label: 'Remove from this list', icon: 'x', fn: async () => { await api('project/forget', { id: p.id }); renderProjects(); } },
        ...(p.exists ? [{ label: 'Delete project', icon: 'trash', danger: true, fn: async () => {
          if (!await confirmBox('Delete project?', `<b>${esc(p.title || '')}</b> will be moved to the Recycle Bin.`, 'Delete', true)) return;
          try { await api('project/trash', { id: p.id }); toast('Project deleted'); } catch (e2) { failToast(e2); }
          renderProjects();
        } }] : []),
      ]);
    };
    box.append(c);
  }
}

/* ------------------------------------------------------------------- packs */
async function renderPacks(quiet = false) {
  const box = $('#packlist');
  let items = [];
  try { items = await api('packs'); } catch (e) { if (!quiet) failToast(e); return; }
  // only redraw when something in the packs folder changed
  const sig = JSON.stringify(items);
  if (quiet && sig === S.packsSig) return;
  if (quiet && $('.pop[data-level], .pop.on')) return;
  S.packsSig = sig;
  box.innerHTML = '';
  if (!items.length) { box.innerHTML = '<div class="empty" style="grid-column:1/-1"><div class="big">📦</div>No packs yet</div>'; return; }
  for (const p of items) {
    const ic = p.icon ? `background-image:url('${src('packicon', { name: p.name, v: p.icon_v })}')` : 'background-image:linear-gradient(135deg,#232838,#151821)';
    const c = el(`<div class="card"><div class="pack-icon" style="${ic}"></div>
      <div class="body"><div class="title" title="${esc(p.title)}">${esc(p.title)}</div>
      <div class="meta"><span>${nLines(p.lines)}</span>${p.language ? `<span>${esc(PACK_LANG_NAMES[p.language] || p.language)}</span>` : ''}<span>${fmtSize(p.size)}</span></div>
      <div class="meta"><span>${esc(p.authors)}</span><span>${ago(p.modified)}</span></div></div>
      <button class="icon-btn menu">${icon('more')}</button></div>`);
    c.querySelector('.menu').onclick = e => popMenu(e.currentTarget, [
      { label: 'Show in Explorer', icon: 'folder', fn: () => api('open', { what: 'pack', name: p.name }).catch(failToast) },
      { label: 'Change icon…', icon: 'open', fn: async () => {
        try { const r = await api('pack/icon', { name: p.name }); if (r.ok) { toast('Icon changed. Upload the pack again to update the Workshop.', 'good'); renderPacks(); } } catch (e2) { failToast(e2); }
      } },
      '-',
      { label: 'Delete', icon: 'trash', danger: true, fn: async () => {
        if (!await confirmBox('Delete pack?', `<b>${esc(p.title)}</b> will be moved to the Recycle Bin.`, 'Delete', true)) return;
        try { await api('pack/trash', { name: p.name }); toast('Pack deleted'); } catch (e2) { failToast(e2); }
        renderPacks();
      } },
    ]);
    box.append(c);
  }
}

/* ---------------------------------------------------------------- settings */
function renderSettings() {
  const s = S.state.settings;
  $('#setAuthor').value = s.author || '';
  $('#setMinutes').value = s.split_minutes ?? 12;
  $('#setBacking').value = s.backing || 'lines';
  $('#setQuality').value = s.quality || 'standard';
  $('#setUiLang').innerHTML = `<option value="">Automatic (Windows language)</option>` +
    UI_LANGS.map(([c, n]) => `<option value="${c}" data-raw>${n}</option>`).join('');
  $('#setUiLang').value = s.ui_lang || '';
  $('#about').innerHTML = `<span>Version</span><span>${esc(S.state.version)}</span>
    <span>Dub Together</span><span>${esc(S.state.game)}</span><span>Packs folder</span><span>${esc(S.state.packs_dir)}</span>
    <span>Projects folder</span><span><span data-raw>${esc(S.state.projects_dir)}</span> <a href="#" id="openProjects">Open</a>
      <span class="projdir-tools"><button class="btn sm" id="projDirChange">Change…</button>${S.state.projects_dir !== S.state.projects_dir_default
        ? '<button class="btn sm ghost" id="projDirReset">Use the default</button>' : ''}</span>
      <span class="muted projdir-note">New projects are saved here. Existing projects stay where they are.</span></span>`;
  $('#openProjects').onclick = e => { e.preventDefault(); api('open', { what: 'projects' }).catch(failToast); };
  const setProjDir = async body => {
    try {
      const r = await api('projects_dir', body);
      if (!r.ok) return;
      S.state.projects_dir = r.projects_dir;
      renderSettings();
      toast('Projects folder changed', 'good');
    } catch (e) { failToast(e); }
  };
  $('#projDirChange').onclick = () => setProjDir({ title: T('Choose a folder for new projects') });
  const rs = $('#projDirReset'); if (rs) rs.onclick = () => setProjDir({ reset: true });
  renderAddons();
}
async function saveSettings() {
  const s = { author: $('#setAuthor').value.trim(), split_minutes: +$('#setMinutes').value || 0,
    backing: $('#setBacking').value, quality: $('#setQuality').value };
  try { S.state.settings = await api('settings', s); } catch (e) { failToast(e); }
}
['#setAuthor', '#setMinutes', '#setBacking', '#setQuality'].forEach(i => $(i).addEventListener('change', saveSettings));
$('#setUiLang').addEventListener('change', async () => {
  try { S.state.settings = await api('settings', { ui_lang: $('#setUiLang').value }); } catch (e) { return failToast(e); }
  location.reload();   // everything is drawn again in the new language
});
$('#btnShortcut').onclick = async () => { try { await api('shortcut', {}); toast('Desktop shortcut created', 'good'); } catch (e) { failToast(e); } };

/* ------------------------------------------------------------------ wizard */
const W = { video: null, info: null, spkMode: 'auto', speakers: 4, source: 'speech', subs: '', quality: 'auto', addons: null,
  a: 0, b: 0, mode: 'direct', base: 0 };
const wvid = $('#wizVid');
async function loadAddons() { try { W.addons = await api('addons'); } catch (e) { W.addons = null; } return W.addons; }
const RELEASE_JUNK = /\b(GERMAN|DUBBED|DL|WebHD|WEB|WEB-?DL|h264|h265|x264|x265|HEVC|480p|576p|720p|1080p|2160p|DD20|DD51|DD5\.1|AAC|AC3|BluRay|BDRip|WEBRip|HDTV)\b.*$/i;
async function startNew() {
  let r;
  try { r = await api('pick', { kind: 'video' }); } catch (e) { return failToast(e); }
  if (!r.path) return;
  let info;
  try { info = await api(q('probe', { path: r.path })); } catch (e) { return failToast(e); }
  if (!info.has_audio) return toast('No sound track in this video', 'bad');
  loadAddons().then(() => { if (S.view === 'wizard') syncWizard(); });
  Object.assign(W, { video: r.path, info, spkMode: 'auto', speakers: 4, source: 'speech', subs: '', quality: 'auto',
    track: chooseTrack(info.tracks || [], ''), trackManual: false, a: 0, b: info.duration, base: 0 });
  const base = info.name.replace(/\.[^.]+$/, '');
  $('#wizTitle').value = base.replace(/[._]+/g, ' ').replace(RELEASE_JUNK, '').trim() || base;
  $('#wizPrompt').value = ''; $('#wizSubs').value = ''; $('#wizLang').value = '';
  $('#wizMore').open = false;
  $('#wizForce').checked = false;
  syncWizard();
  show('wizard');
  requestAnimationFrame(fitWizVideo);
  loadPreview();
  loadStrip();
  checkExisting();
}

/* ---- preview: play the file itself if the window can, else a live-converted stream */
function loadPreview() {
  $('#wizOver').classList.remove('on');
  W.mode = 'direct'; W.base = 0; W.sideFailed = false;
  sideStop();
  wvid.muted = sideOn();
  wvid.src = src('source', { path: W.video });
}

/* ---- the chosen sound track next to the file itself: the window only ever
   plays a file's default track, so with several tracks the video runs muted
   and the chosen one comes from the server, started where the video is */
const waud = new Audio();
waud.preload = 'auto';
const sideOn = () => W.mode === 'direct' && !W.sideFailed && ((W.info && W.info.tracks) || []).length > 1;
// a sync step, not a seek: recognised by where it lands
const nudge = t => { W.nudgeTo = t; W.nudgeAt = performance.now(); wvid.currentTime = t; };
const nudging = () => W.nudgeTo != null && performance.now() - W.nudgeAt < 1500;
function sideStop() {
  W.sideReady = false; W.holding = false; clearTimeout(W.holdTimer); clearTimeout(W.noteTimer);
  sideNote(false);
  waud.pause(); waud.removeAttribute('src'); waud.load();
}
function sideNote(on) {
  let n = $('#wizWait');
  if (!n) { n = el('<div class="wizwait" id="wizWait">Loading sound…</div>'); $('#wizVbox').append(n); }
  n.classList.toggle('on', on);
}
// the chosen track doesn't come (a sleeping network drive, a stream error): never fall back
// to the file's own sound, that is the wrong language. The converted preview carries the chosen track.
function sideGiveUp() {
  const t = W.holding ? W.abase : wNow();
  sideStop(); W.sideFailed = true;
  wvid.muted = false;
  W.mode = 'stream'; streamFrom(t);
  wvid.play().catch(() => {});
}
function sideStart() {
  sideStop();
  if (!sideOn() || wvid.paused) return;
  W.holding = true;
  wvid.pause();  // hold the picture until the sound is there
  W.abase = wvid.currentTime || 0;
  waud.src = src('streamaudio', { path: W.video, at: W.abase.toFixed(2), track: W.track || 0 });
  waud.play().catch(() => {});
  W.noteTimer = setTimeout(() => { if (W.holding) sideNote(true); }, 700);
  W.holdTimer = setTimeout(() => { if (W.holding) sideGiveUp(); }, W.sideWait || 20000);
}
waud.addEventListener('error', () => { if (waud.getAttribute('src') && (W.holding || W.sideReady)) sideGiveUp(); });
waud.addEventListener('playing', () => {
  if (!W.holding) return;
  W.holding = false; clearTimeout(W.holdTimer); clearTimeout(W.noteTimer); sideNote(false); W.sideReady = true;
  wvid.muted = true;
  nudge(W.abase + waud.currentTime);
  wvid.play().catch(() => {});
});
wvid.addEventListener('play', () => { if (sideOn() && !W.holding && !W.sideReady) sideStart(); });
wvid.addEventListener('pause', () => { if (!W.holding) sideStop(); });
wvid.addEventListener('seeked', () => {
  const mine = nudging() && Math.abs(wvid.currentTime - W.nudgeTo) < 0.1;
  W.nudgeTo = null;
  if (mine) return;
  if (W.sideReady && !wvid.paused) sideStart();
});
wvid.addEventListener('timeupdate', () => {
  if (!W.sideReady || wvid.paused || wvid.seeking || nudging()) return;
  if (performance.now() - (W.userSeekAt || 0) < 1000) return;  // a seek: 'seeked' restarts the sound
  const drift = W.abase + waud.currentTime - wvid.currentTime;
  if (Math.abs(drift) > 1) sideStart();  // the picture jumped: the sound follows
  else if (Math.abs(drift) > 0.25) nudge(W.abase + waud.currentTime);
});
wvid.addEventListener('error', () => {
  if (S.view !== 'wizard' || !wvid.getAttribute('src')) return;
  if (W.mode === 'direct') { W.mode = 'stream'; streamFrom(W.a); return; }
  $('#wizOver').innerHTML = '<div><h3>No preview for this video</h3></div>';
  $('#wizOver').classList.add('on');
});
function streamFrom(t) {
  W.base = clamp(t, 0, W.info.duration - 0.5);
  wvid.src = src('stream', { path: W.video, at: W.base.toFixed(2), track: W.track || 0 });
}
const wNow = () => W.mode === 'direct' ? (wvid.currentTime || 0) : W.base + (wvid.currentTime || 0);
function wSeek(t, play) {
  t = clamp(t, 0, W.info.duration);
  const was = play ?? !wvid.paused;
  W.userSeekAt = performance.now();
  if (W.mode === 'direct') wvid.currentTime = t;
  else streamFrom(t);
  if (was) wvid.play().catch(() => {});
  drawTrim();
}
wvid.addEventListener('play', () => { $('#wPlay').innerHTML = icon('pause'); });
wvid.addEventListener('pause', () => { $('#wPlay').innerHTML = icon('play'); });
wvid.addEventListener('timeupdate', drawTrim);
$('#wPlay').innerHTML = icon('play');
$('#wPlay').onclick = () => { if (wvid.paused) wvid.play().catch(() => {}); else wvid.pause(); };

/* ---- filmstrip with two handles */
async function loadStrip() {
  const box = $('#trimStrip');
  const n = Math.max(12, Math.min(60, Math.round(($('#trimBar').clientWidth || 900) / 64)));
  box.innerHTML = '<i></i>'.repeat(n);
  try {
    const r = await api(q('strip', { path: W.video, n }));
    box.innerHTML = r.times.map((t, i) => `<img alt="" draggable="false" src="${src('stripimg', { key: r.key, i })}">`).join('');
  } catch (e) { /* no thumbnails, the bar still works */ }
}
function drawTrim() {
  if (!W.info) return;
  const d = W.info.duration, pa = W.a / d * 100, pb = W.b / d * 100, ph = clamp(wNow() / d * 100, 0, 100);
  $('#shadeA').style.cssText = `left:0;width:${pa}%`;
  $('#shadeB').style.cssText = `left:${pb}%;right:0`;
  $('#trimSel').style.cssText = `left:${pa}%;width:${pb - pa}%`;
  $('#handleA').style.left = pa + '%';
  $('#handleB').style.left = pb + '%';
  $('#trimHead').style.left = ph + '%';
  $('#wTime').textContent = `${fmt(wNow(), 2)} / ${fmt(d, 0)}`;
  const whole = W.a < 0.05 && W.b > d - 0.05;
  $('#trimSum').innerHTML = whole ? `<span>Whole video · <b>${fmtDur(d)}</b></span>`
    : `<span>Part <b>${fmt(W.a, 0)} – ${fmt(W.b, 0)}</b></span><span>Length <b>${fmtDur(W.b - W.a)}</b></span>`;
  $('#wWhole').disabled = whole;
}
function setRange(a, b) {
  const d = W.info.duration;
  W.a = clamp(a, 0, d - 1); W.b = clamp(b, W.a + 1, d);
  drawTrim();
  clearTimeout(W.exTimer); W.exTimer = setTimeout(checkExisting, 300);
}
(() => {
  const bar = $('#trimBar');
  let drag = null;
  const tAt = e => { const r = bar.getBoundingClientRect(); return clamp((e.clientX - r.left) / r.width, 0, 1) * W.info.duration; };
  bar.addEventListener('pointerdown', e => {
    if (!W.info) return;
    bar.setPointerCapture(e.pointerId);
    drag = e.target.id === 'handleA' ? 'a' : e.target.id === 'handleB' ? 'b' : 'seek';
    if (drag === 'seek') wSeek(tAt(e));
  });
  bar.addEventListener('pointermove', e => {
    if (!drag) return;
    const t = tAt(e);
    if (drag === 'a') setRange(t, W.b);
    else if (drag === 'b') setRange(W.a, t);
    else if (W.mode === 'direct') wSeek(t);
    if (drag !== 'seek' && W.mode === 'direct') { W.userSeekAt = performance.now(); wvid.currentTime = drag === 'a' ? W.a : W.b; }
  });
  bar.addEventListener('pointerup', e => {
    if (drag && drag !== 'seek' && W.mode === 'stream') streamFrom(drag === 'a' ? W.a : Math.max(W.a, W.b - 3));
    if (drag === 'seek' && W.mode === 'stream') wSeek(tAt(e));
    drag = null;
  });
})();
$('#wSetA').onclick = () => setRange(wNow(), Math.max(W.b, wNow() + 1));
$('#wSetB').onclick = () => setRange(Math.min(W.a, wNow() - 1), wNow());
$('#wWhole').onclick = () => setRange(0, W.info.duration);

/* ---- the preview box takes the video's shape; "fit" keeps it, the controls
   and the trim bar inside the window together */
let wFit = true;
try { wFit = localStorage.getItem('df.wfit') !== '0'; } catch (e) { /* ignore */ }
function fitWizVideo() {
  const player = $('.wizplayer'), box = $('#wizVbox');
  if (!player || S.view !== 'wizard') return;
  player.classList.toggle('fit', wFit);
  const ratio = wvid.videoWidth && wvid.videoHeight ? wvid.videoWidth / wvid.videoHeight : 16 / 9;
  box.style.setProperty('--var', String(ratio));
  if (!wFit) { box.style.width = box.style.height = ''; return; }
  // as big as the column allows, but everything under the video stays in the window
  const pr = player.getBoundingClientRect(), br = box.getBoundingClientRect();
  const below = pr.bottom - br.bottom;
  const room = Math.max(180, innerHeight - br.top - below - 24);
  const h = Math.min(player.clientWidth / ratio, room);
  box.style.width = Math.floor(h * ratio) + 'px';
  box.style.height = Math.floor(h) + 'px';
}
function toggleWizFit() {
  wFit = !wFit;
  try { localStorage.setItem('df.wfit', wFit ? '1' : '0'); } catch (e) { /* ignore */ }
  fitWizVideo();
}
// right-click on the video: view and trim options
$('#wizVbox').addEventListener('contextmenu', e => {
  e.preventDefault();
  menuAt(e.clientX, e.clientY, [
    { label: wvid.paused ? 'Play' : 'Pause', icon: wvid.paused ? 'play' : 'pause', kbd: 'Space', fn: () => $('#wPlay').click() },
    { label: 'Start here', icon: 'back', kbd: 'I', fn: () => $('#wSetA').click() },
    { label: 'End here', icon: 'back', kbd: 'O', fn: () => $('#wSetB').click() },
    '-',
    { label: 'Fit to window', icon: 'fit', checked: wFit, fn: toggleWizFit },
  ]);
});
wvid.addEventListener('loadedmetadata', fitWizVideo);
window.addEventListener('resize', () => requestAnimationFrame(fitWizVideo));

/* ---- frame steps and jumps */
const wStepSec = () => +$('#wStep').value || 5;
function wFrame(dir) {
  let fps = (W.info && W.info.fps) || 25;
  // "23.98" is really 24000/1001: the small difference adds up over a long film
  for (const n of [24, 30, 48, 60, 120]) if (Math.abs(fps - n * 1000 / 1001) < 0.01) fps = n * 1000 / 1001;
  wvid.pause();
  // the frame we are in, then the middle of its neighbour, so rounding never shows the same one again
  const f = Math.floor(wNow() * fps + 1e-6) + dir;
  wSeek((f + 0.5) / fps, false);
}
function wJumpLabels() {
  const s = wStepSec();
  $('#wJumpBack').innerHTML = `${icon('jumpbk')}<span>${s} s</span>`;
  $('#wJumpFwd').innerHTML = `<span>${s} s</span>${icon('jumpfw')}`;
}
$('#wFrameBack').innerHTML = icon('framebk');
$('#wFrameFwd').innerHTML = icon('framefw');
$('#wFrameBack').onclick = () => wFrame(-1);
$('#wFrameFwd').onclick = () => wFrame(1);
$('#wJumpBack').onclick = () => wSeek(wNow() - wStepSec());
$('#wJumpFwd').onclick = () => wSeek(wNow() + wStepSec());
try { const v = localStorage.getItem('df.wstep'); if (v) $('#wStep').value = v; } catch (e) { /* ignore */ }
$('#wStep').onchange = () => {
  try { localStorage.setItem('df.wstep', $('#wStep').value); } catch (e) { /* ignore */ }
  wJumpLabels();
  $('#wStep').blur();  // keep Space / arrows for the player
};
wJumpLabels();
document.addEventListener('keydown', e => {
  if (S.view !== 'wizard' || $('#modal').classList.contains('on')) return;
  if (e.target.closest && e.target.closest('input, textarea, select')) return;
  if (e.key === ' ') { e.preventDefault(); $('#wPlay').click(); }
  else if (e.key === 'i' || e.key === 'I') $('#wSetA').click();
  else if (e.key === 'o' || e.key === 'O') $('#wSetB').click();
  else if (e.key === ',') wFrame(-1);
  else if (e.key === '.') wFrame(1);
  else if (e.key === 'ArrowRight') wSeek(wNow() + (e.shiftKey ? 10 : 2));
  else if (e.key === 'ArrowLeft') wSeek(wNow() - (e.shiftKey ? 10 : 2));
});
new ResizeObserver(() => { if (S.view === 'wizard') drawTrim(); }).observe($('#trimBar'));
function stopPreview() { wvid.pause(); wvid.removeAttribute('src'); wvid.load(); sideStop(); }
async function checkExisting() {
  if (!W.video) return;
  const whole = W.a < 0.05 && W.b > W.info.duration - 0.05;
  try {
    const r = await api(q('existing', { path: W.video, from: whole ? '' : W.a.toFixed(2), to: whole ? '' : W.b.toFixed(2) }));
    $('#wizForceRow').style.display = r.exists ? '' : 'none';
  } catch (e) { /* not important */ }
}

// same rule as dubforge.choose_track: chosen language, else the file's default track, else the first
function chooseTrack(tracks, lang) {
  if (!tracks.length) return 0;
  if (lang) { const t = tracks.find(x => x.lang === lang); if (t) return t.n; }
  const d = tracks.find(x => x.default);
  return d ? d.n : 0;
}
function trackLabel(t) {
  const name = t.lang ? (LANG_NAMES[t.lang] || t.lang) : t.lang3 ? t.lang3.toUpperCase() : `Track ${t.n + 1}`;
  return `${name}${t.default ? ' (default)' : ''}${t.title ? ' · ' + t.title : ''}`;
}
function syncWizard() {
  const qs = [{ id: 'auto', name: 'Automatic', detail: '', ok: true }, ...((W.addons && W.addons.qualities) || [{ id: 'standard', name: 'Standard', detail: 'Whisper small', ok: true }])];
  const qcur = qs.find(x => x.id === W.quality) || qs[0];
  const langSel = $('#wizLang'), lang = langSel.value;
  const items = (W.addons && W.addons.items) || [];
  const tracks = (W.info && W.info.tracks) || [];
  const oldTrack = W.track;
  if (!W.trackManual) W.track = chooseTrack(tracks, lang);
  if (W.track !== oldTrack && W.mode === 'stream') streamFrom(wNow());
  else if (W.track !== oldTrack && W.sideReady) sideStart();
  const tr = tracks[W.track];
  const tLang = tr && tr.lang;
  $('#wizSummary').innerHTML = [
    ['wand', 'Language', lang ? (LANG_NAMES[lang] || lang) : tLang ? (LANG_NAMES[tLang] || tLang) : 'Automatic'],
    ['edit', 'Text', W.source === 'subs' ? 'Subtitle file' : `Speech recognition · ${qcur.name}`],
    ['eye', 'Characters', W.spkMode === 'auto' ? 'Automatic' : String(W.speakers)],
  ].map(([ic, b, s]) => `<div class="it"><div class="ic">${icon(ic)}</div><div><b>${esc(b)}</b><span>${esc(s)}</span></div></div>`).join('')
  + (tracks.length > 1 ? `<div class="it"><div class="ic">${icon('film')}</div><div style="flex:1;min-width:0"><b>Sound track</b>
      <select class="input" id="wizTrack" style="margin-top:6px">${tracks.map(t => `<option value="${t.n}" ${t.n === W.track ? 'selected' : ''}>${esc(trackLabel(t))}</option>`).join('')}</select></div></div>` : '');
  const ts = $('#wizTrack');
  if (ts) ts.onchange = () => { W.track = +ts.value; W.trackManual = true; if (W.mode === 'stream') streamFrom(wNow()); else if (W.sideReady) sideStart(); syncWizard(); };
  // suggest the add-ons when they would make a difference
  const missing = items.filter(i => !i.installed && i.available && i.id !== 'whisper-large' || (i.id === 'whisper-large' && !i.installed && W.addons.gpu));
  const nudge = $('#wizNudge');
  const dl = W.addons && W.addons.download;
  const running = dl && ['downloading', 'unpacking'].includes(dl.status);
  if (missing.length && W.source !== 'subs') {
    const size = missing.reduce((a, i) => a + i.size, 0);
    nudge.innerHTML = `<div class="nudge"><div class="txt"><b>Better results</b>${esc(missing.map(i => T(i.name)).join(', '))} · ${fmtSize(size)}
      ${running ? `<div class="bar"><i style="width:${(dl.done / dl.total * 100).toFixed(1)}%"></i></div>` : ''}</div>
      <button class="btn" id="wizGetAddons" ${running ? 'disabled' : ''}>${running ? 'Downloading…' : 'Download'}</button></div>`;
    $('#wizGetAddons').onclick = () => getAddons(missing.map(i => i.id), syncWizardAfterAddons);
  } else nudge.innerHTML = '';
  $$('#wizSpkMode button').forEach(b => b.classList.toggle('on', b.dataset.v === W.spkMode));
  $('#wizSpkStep').style.display = W.spkMode === 'fixed' ? '' : 'none';
  $('#spkVal').textContent = W.speakers;
  $('#wizQuality').innerHTML = qs.map(x => `<button data-v="${x.id}" class="${x.id === W.quality ? 'on' : ''}" ${x.ok ? '' : 'disabled style="opacity:.4"'} title="${esc(x.detail)}">${esc(x.name)}</button>`).join('');
  $$('#wizQuality button').forEach(b => b.onclick = () => { W.quality = b.dataset.v; syncWizard(); });
  $('#wizQualityHint').textContent = qs.some(x => !x.ok) ? 'Some options need an add-on.' : '';
  $$('#wizSource button').forEach(b => b.classList.toggle('on', b.dataset.v === W.source));
  $('#wizSubsRow').style.display = W.source === 'subs' ? '' : 'none';
  $('#wizSourceHint').textContent = W.source === 'subs' ? 'SRT or VTT' : '';
  const auto = langSel.querySelector('option[value=""]');
  if (auto) auto.textContent = W.source === 'subs' ? 'Choose the language…' : 'Detect automatically';
  drawTrim();
}
async function syncWizardAfterAddons() { await loadAddons(); if (S.view === 'wizard') syncWizard(); if (S.view === 'settings') renderAddons(); }
$('#wizLang').addEventListener('change', syncWizard);
$('#spkMinus').onclick = () => { W.speakers = Math.max(1, W.speakers - 1); syncWizard(); };
$('#spkPlus').onclick = () => { W.speakers = Math.min(15, W.speakers + 1); syncWizard(); };
$$('#wizSpkMode button').forEach(b => b.onclick = () => { W.spkMode = b.dataset.v; syncWizard(); });
$$('#wizSource button').forEach(b => b.onclick = () => { W.source = b.dataset.v; syncWizard(); });
$('#wizSubsPick').onclick = async () => {
  const r = await api('pick', { kind: 'subs' }).catch(failToast);
  if (r && r.path) { W.subs = r.path; $('#wizSubs').value = r.path; }
};
$('#wizOther').onclick = () => { stopPreview(); startNew(); };
$('#wizCancel').onclick = () => show('home');
$('#wizStart').onclick = async () => {
  const lang = $('#wizLang').value;
  const dl = W.addons && W.addons.download;
  if (dl && ['downloading', 'unpacking'].includes(dl.status)) return toast('Download still running', 'bad');
  if (W.source === 'subs' && !W.subs) return toast('Choose a subtitle file', 'bad');
  if (W.source === 'subs' && !lang) return toast('Choose the language', 'bad');
  const whole = W.a < 0.05 && W.b > W.info.duration - 0.05;
  const body = { video: W.video, title: $('#wizTitle').value.trim(), lang, track: W.track, speakers: W.spkMode === 'auto' ? 'auto' : W.speakers,
    subs: W.source === 'subs' ? W.subs : '', quality: W.quality,
    from: whole ? '' : W.a.toFixed(2), to: whole ? '' : W.b.toFixed(2), prompt: $('#wizPrompt').value.trim(), force: $('#wizForce').checked };
  try {
    stopPreview();
    const job = await api('prep', body);
    watchJob(job, { heading: 'Creating your pack', sub: `${$('#wizTitle').value.trim() || W.info.name} · ${fmtDur(whole ? W.info.duration : W.b - W.a)}`,
      onDone: j => openEditor(j.result.project) });
  } catch (e) { failToast(e); }
};
$('#btnNew').onclick = startNew;
$('#btnOpenProject').onclick = async () => { const r = await api('pick', { kind: 'project' }).catch(failToast); if (r && r.project) openEditor(r.project); };

/* ----------------------------------------------------------------- add-ons */
let addonQueue = [], addonDone = null, addonPolling = false;
function getAddons(ids, onDone) { addonQueue = ids.slice(); addonDone = onDone; nextAddon(); }
async function nextAddon() {
  const id = addonQueue.shift();
  if (!id) { toast('Add-ons are ready', 'good'); if (addonDone) addonDone(); return; }
  try { await api('addons/get', { id }); } catch (e) { failToast(e); addonQueue = []; return; }
  if (addonPolling) return;
  addonPolling = true;
  for (;;) {
    await sleep(800);
    const a = await loadAddons();
    if (!a) break;
    if (S.view === 'wizard') syncWizard();
    if (S.view === 'settings') renderAddons();
    const d = a.download;
    if (!d || d.status === 'done') { addonPolling = false; nextAddon(); return; }
    if (d.status === 'error') { addonPolling = false; addonQueue = []; toast(`Download failed: ${d.error}`, 'bad'); if (addonDone) addonDone(); return; }
  }
  addonPolling = false;
}
async function renderAddons() {
  const a = await loadAddons();
  const box = $('#addons');
  if (!a) { box.innerHTML = ''; return; }
  const d = a.download;
  box.innerHTML = a.items.map(i => {
    const running = d && d.id === i.id && ['downloading', 'unpacking'].includes(d.status);
    const right = running
      ? `<div class="bar"><i style="width:${(d.done / d.total * 100).toFixed(1)}%"></i></div><button class="btn sm ghost" data-cancel="1">Stop</button>`
      : i.installed ? `<span class="ok">${icon('check')}Installed</span><button class="btn sm ghost danger" data-rm="${i.id}">Remove</button>`
        : !i.available ? '<span class="muted">needs an NVIDIA graphics card</span>'
          : `<button class="btn sm" data-get="${i.id}">Download · ${fmtSize(i.size)}</button>`;
    return `<div class="addon"><div class="txt"><b>${esc(i.name)}</b><span>${esc(i.detail)}${i.id === 'whisper-gpu' && a.gpu ? ` · ${esc(a.gpu)}` : ''}</span></div>${right}</div>`;
  }).join('');
  box.querySelectorAll('[data-get]').forEach(b => b.onclick = () => getAddons([b.dataset.get], syncWizardAfterAddons));
  box.querySelectorAll('[data-rm]').forEach(b => b.onclick = async () => {
    if (!await confirmBox('Remove add-on?', '', 'Remove', true)) return;
    await api('addons/remove', { id: b.dataset.rm }).catch(failToast);
    renderAddons();
  });
  box.querySelectorAll('[data-cancel]').forEach(b => b.onclick = () => api('addons/cancel', {}).catch(failToast));
}

/* ---------------------------------------------------------- meet the cast */
function castStats() {
  const m = new Map();
  E.lines.forEach((l, i) => {
    const k = l.character || '';
    if (!m.has(k)) m.set(k, { name: k, idx: [], secs: 0 });
    const c = m.get(k); c.idx.push(i); c.secs += l.end - l.start;
  });
  return [...m.values()].sort((a, b) => (a.name === '') - (b.name === '') || b.idx.length - a.idx.length);
}
function openCast() {
  if (!E.on) return;
  $('#castVbox').append(vid);
  show('cast');
  renderCast();
}
function closeCast(to = 'editor') {
  $('#vbox').prepend(vid);
  show(to);
  if (to === 'editor') renderAll();
}
function sampleLines(c) {
  const good = c.idx.filter(i => { const d = E.lines[i].end - E.lines[i].start; return d >= 1.0 && d <= 7 && E.lines[i].text; });
  const pool = good.length >= 3 ? good : c.idx;
  const by = [...pool].sort((a, b) => E.lines[b].text.length - E.lines[a].text.length).slice(0, 8);
  // spread over the video: earliest, middle, latest of the candidates
  by.sort((a, b) => a - b);
  return by.length <= 3 ? by : [by[0], by[Math.floor(by.length / 2)], by[by.length - 1]];
}
function renderCast() {
  const cast = (E.meta && E.meta.cast) || {};
  const stats = castStats();
  const people = stats.filter(c => c.name);
  const named = cast.named || {};
  const autoNamed = Object.values(named);
  $('#castSub').innerHTML = people.length ? `${people.length} ${people.length === 1 ? 'voice' : 'voices'}` : 'No voices found';
  const heard = cast.heard || [];
  const used = new Set(people.map(c => c.name));
  const list = $('#castList');
  list.innerHTML = '';
  // main cast first; voices with only a few lines go into a folded section
  const minorMax = Math.max(2, Math.round(E.lines.length * 0.02));
  const minor = stats.filter(c => c.name && c.idx.length <= minorMax && people.length > 6);
  let minorBox = null;
  if (minor.length) {
    minorBox = el(`<details class="more" style="margin:6px 0 14px"><summary>Smaller parts: ${minor.length} more ${minor.length === 1 ? 'voice' : 'voices'} with ${minorMax} lines or fewer</summary><div style="margin-top:12px"></div></details>`);
  }
  for (const c of stats) {
    const isAuto = autoNamed.includes(c.name);
    const label = c.name || 'Nobody yet';
    const hintsFor = (cast.hints || {})[c.name] || [];
    const simE = (cast.similar || {})[c.name];
    const sim = simE && people.some(o => o.name === simE[0]) ? simE[0] : '';
    const sugg = [...hintsFor.map(h => h[0]), ...heard].filter((n, i, a) => a.indexOf(n) === i && !used.has(n)).slice(0, 6);
    const card = el(`<div class="castcard ${isAuto ? 'auto' : ''}">
      <div class="cc-head"><span class="dot${c.name ? ' pick' : ''}" ${c.name ? 'title="Color"' : ''} style="background:${c.name ? colorOf(c.name) : 'transparent;border:1.5px dashed #6f7690'}"></span>
        ${c.name ? `<input class="input cc-name" value="${esc(c.name)}" spellcheck="false">` : `<b>${label}</b>`}
        <span class="stat">${nLines(c.idx.length)} · ${fmtDur(c.secs)}</span>${isAuto ? '<span class="badge good">auto</span>' : ''}
        <div class="spacer"></div><button class="icon-btn cc-more" title="More">${icon('more')}</button></div>
      <div class="cc-samples">${sampleLines(c).map(i => `<button data-i="${i}">${icon('play')}<span>${esc(E.lines[i].text || '…')}</span></button>`).join('')}</div>
      ${sim ? `<div class="cc-similar">Sounds like <span class="dot" style="background:${colorOf(sim)}"></span><b>${esc(sim)}</b><button class="btn sm" data-same="${esc(sim)}">Same person</button></div>` : ''}
      ${c.name && sugg.length ? `<div class="cc-hints">Names heard: ${sugg.map(n => `<button data-n="${esc(n)}">${esc(n)}</button>`).join('')}</div>` : ''}
    </div>`);
    const inp = card.querySelector('.cc-name');
    if (inp) {
      const dot = card.querySelector('.cc-head .dot');
      dot.onclick = () => { const r = dot.getBoundingClientRect(); menuAt(r.left, r.bottom + 6, colorMenu(c.name)); };
      inp.addEventListener('keydown', e => { if (e.key === 'Enter') inp.blur(); });
      inp.addEventListener('change', () => castRename(c.name, inp.value.trim()));
      card.querySelectorAll('.cc-hints button').forEach(b => b.onclick = () => castRename(c.name, b.dataset.n));
    }
    card.querySelectorAll('.cc-samples button').forEach(b => b.onclick = () => castPlay(+b.dataset.i, b));
    const same = card.querySelector('[data-same]');
    if (same) same.onclick = () => castRename(c.name, same.dataset.same);
    card.querySelector('.cc-more').onclick = e => {
      const others = people.filter(o => o.name !== c.name);
      popMenu(e.currentTarget, [
        ...(c.name ? [{ label: 'Color', color: colorOf(c.name), sub: colorMenu(c.name) }] : []),
        ...others.slice(0, 10).map(o => ({ label: `Same person as ${o.name}`, icon: 'merge', fn: () => castRename(c.name, o.name) })),
        ...(others.length ? ['-'] : []),
        { label: 'Delete these lines', icon: 'trash', danger: true, fn: async () => {
          if (!await confirmBox(`Delete ${nLines(c.idx.length)}?`, `“${esc(label)}”`, 'Delete', true)) return;
          mutate(() => { E.lines = E.lines.filter(l => (l.character || '') !== c.name); });
          renderCast();
        } },
      ]);
    };
    if (minorBox && minor.includes(c)) minorBox.lastElementChild.append(card);
    else list.append(card);
  }
  if (minorBox) {
    const none = list.querySelector('.castcard:last-child');
    const noneIsNobody = stats.some(c => !c.name);
    if (noneIsNobody && none) list.insertBefore(minorBox, none); else list.append(minorBox);
  }
  const none = stats.find(c => !c.name);
  $('#castFootNote').textContent = none ? `${nLines(none.idx.length)} without a speaker` : '';
}
function castRename(from, to) {
  if (!to || to === from) return renderCast();
  const merge = E.lines.some(l => l.character === to);
  mutate(() => E.lines.forEach(l => { if (l.character === from) l.character = to; }));
  if (!merge && from) E.colors[to] = colorOf(from);
  if (E.meta.cast && E.meta.cast.named) for (const k in E.meta.cast.named) if (E.meta.cast.named[k] === from) E.meta.cast.named[k] = to;
  const simMap = (E.meta.cast && E.meta.cast.similar) || {};
  if (simMap[from]) { simMap[to] = simMap[from]; delete simMap[from]; }
  for (const k in simMap) if (simMap[k][0] === from) simMap[k][0] = to;
  for (const k in simMap) if (k === simMap[k][0]) delete simMap[k];
  if (merge) E.lines.forEach(l => { if (l.character === to) E.unsure.delete(ukey(l)); });
  toast(merge ? `Merged into ${to}` : `Named ${to}`, 'good');
  renderCast();
}
function castPlay(i, btn) {
  $$('.cc-samples button.playing').forEach(b => b.classList.remove('playing'));
  if (btn) btn.classList.add('playing');
  const l = E.lines[i];
  $('#castNow').innerHTML = (l.character ? `<span class="who" style="${whoStyle(l.character)}">${esc(l.character)}</span>` : '') + esc(l.text);
  E.sel = i;
  playLine(i);
}
$('#castEdit').onclick = () => closeCast('editor');
$('#castBuild').onclick = () => { closeCast('editor'); openBuild(); };

/* =================================================================== EDITOR */
const E = { on: false };
const vid = $('#vid');
const cv = $('#tl');
const ctx = cv.getContext('2d');

async function openEditor(id, opts = {}) {
  let d, peaks;
  try { [d, peaks] = await Promise.all([api(q('project', { id })), api(q('peaks', { id }))]); } catch (e) { return failToast(e); }
  api('project/opened', { id }).catch(() => {});
  Object.assign(E, {
    on: true, id, d, meta: d.meta, lines: d.lines, sel: d.lines.length ? 0 : -1, hist: [], fut: [], editSnap: null,
    dirty: false, saving: false, colors: { ...(d.meta.colors || {}) }, keepColors: !!d.meta.colors, extra: [], order: [], iconCustom: !!d.has_icon, filter: null, search: '', r0: d.meta.range[0], dur: d.meta.duration,
    peaks: Uint8Array.from(atob(peaks.b64), c => c.charCodeAt(0)), prate: peaks.rate, view: { t0: 0, pps: 40 },
    playUntil: null, sideFailed: false, loop: false, autoNext: true, drag: null, usingProxy: false, curLine: -1,
    multi: new Set(), unsure: new Set((d.meta.unsure || []).map(t => (+t).toFixed(2))),
  });
  $('#edTitle').value = d.meta.title || '';
  show('editor');
  loadVideo(d.has_proxy && !d.video_direct);
  renderBanner();
  requestAnimationFrame(() => { fitView(Math.min(E.dur, 90)); renderAll(); });
  if (opts.cast) openCast();
}
function leaveEditor() {
  if (!E.on) return;
  flushSave();
  vid.pause(); vid.removeAttribute('src'); vid.load();
  edSideOff();
  E.on = false;
}

/* ---- video */
function loadVideo(proxy) {
  E.usingProxy = proxy;
  hideOverlay();
  if (!E.d.video_exists) {
    return showOverlay(`<div><h3>Video not found</h3><p>${esc(E.meta.video)}</p>
      <button class="btn primary" id="ovRelink">${icon('link')}<span>Find video</span></button></div>`, () => {
      $('#ovRelink').onclick = async () => {
        const r = await api('pick', { kind: 'relink', id: E.id }).catch(failToast);
        if (r && r.path) { E.d = await api(q('project', { id: E.id })); E.meta = E.d.meta; loadVideo(false); }
      };
    });
  }
  vid.src = src('video', { id: E.id, v: proxy ? 'proxy' : 'src' });
  vid.playbackRate = +$('#tRate').value;
  edSideOn();
}

/* ---- the chosen sound track next to the picture: the window only plays a
   file's default track, so with several tracks the video runs muted and the
   project's own copy of the chosen track (audio.wav) plays along, following
   the video (the preview copy carries the chosen track itself) */
const eaud = new Audio();
eaud.preload = 'auto';
const edSide = () => E.on && !E.usingProxy && !E.sideFailed && (E.d.audio_tracks || 1) > 1;
function edSideOff() { eaud.pause(); eaud.removeAttribute('src'); eaud.load(); vid.muted = false; }
function edSideOn() {
  if (!edSide()) return edSideOff();
  eaud.src = src('projaudio', { id: E.id });
  eaud.playbackRate = vid.playbackRate;
  vid.muted = true;
}
const edFollow = () => { if (edSide()) { try { eaud.currentTime = Math.max(0, curT()); } catch (e) { /* not loaded yet */ } } };
vid.addEventListener('play', () => {
  if (!edSide()) return;
  edFollow(); eaud.playbackRate = vid.playbackRate;
  eaud.play().catch(() => {});
});
vid.addEventListener('pause', () => eaud.pause());
vid.addEventListener('seeked', edFollow);
vid.addEventListener('ratechange', () => { eaud.playbackRate = vid.playbackRate; });
vid.addEventListener('timeupdate', () => {
  if (edSide() && !vid.paused && !eaud.paused && Math.abs(eaud.currentTime - curT()) > 0.15) edFollow();
});
eaud.addEventListener('error', () => {  // no sound file: play the video's own sound
  if (!eaud.getAttribute('src')) return;
  E.sideFailed = true; edSideOff();
});
vid.addEventListener('loadedmetadata', () => { if (E.on) seek(curT() < 0.01 ? 0 : curT()); });
vid.addEventListener('error', () => {
  if (!E.on || !vid.getAttribute('src')) return;
  if (E.usingProxy) return videoNote('<h3>Video can\'t be played</h3>');
  if (E.d.has_proxy) return loadVideo(true);
  makePreview();
});
// The window can't play every format (Theora, some mkv/avi …). Make a small
// preview copy on its own instead of asking; the pack is always cut from the original.
async function makePreview() {
  if (E.previewing) return;
  if (S.job && S.job.state === 'running') {
    return videoNote(`<h3>Preview not available yet</h3>
      <button class="btn" id="ovProxy">${icon('film')}<span>Try again</span></button>`, () => { $('#ovProxy').onclick = makePreview; });
  }
  E.previewing = true;
  const id = E.id;
  videoNote(`<h3>Preparing preview…</h3><div class="bar" style="max-width:320px;margin:0 auto"><i id="pvBar"></i></div>
    <p class="muted" id="pvTime" style="margin-top:10px">Starting</p>`);
  const failed = msg => {
    E.previewing = false;
    if (!E.on || E.id !== id) return;
    videoNote(`<h3>No preview yet</h3><p>${esc(msg)}</p>
      <button class="btn" id="ovProxy">${icon('film')}<span>Try again</span></button>`, () => { $('#ovProxy').onclick = makePreview; });
  };
  let job;
  try { job = await api('proxy', { id }); } catch (e) { return failed(e.message || 'The preview copy could not be started.'); }
  watchJob(job, { modal: false, onDone: () => {
    E.previewing = false;
    if (!E.on || E.id !== id) return;
    E.d.has_proxy = true; videoNote(''); loadVideo(true);
  } });
  const tick = setInterval(() => {
    const j = S.job;
    if (!j || j.id !== job.id) { clearInterval(tick); return failed('The preview copy stopped.'); }
    if (j.state === 'done') { clearInterval(tick); return; }
    if (j.state !== 'running') { clearInterval(tick); return failed(j.state === 'cancelled' ? 'Cancelled.' : (j.error || 'The preview copy failed.')); }
    const b = $('#pvBar'), t = $('#pvTime');
    if (b) b.style.width = (j.progress * 100).toFixed(1) + '%';
    if (t) t.textContent = `${Math.round(j.progress * 100)} %` + (j.progress > 0.03 ? ` · about ${fmtDur(j.elapsed / j.progress * (1 - j.progress))} left` : '');
  }, 500);
}
function videoNote(html, mount) {
  // the video element may sit in the editor or on the cast screen
  if (!html) { hideOverlay(); if (S.view === 'cast') $('#castNow').innerHTML = ''; return; }
  showOverlay(`<div>${html}</div>`, mount);
  if (S.view === 'cast') { $('#castNow').innerHTML = html; if (mount) mount(); }
}
// backup for the frame loop (animation frames pause while the window is hidden)
vid.addEventListener('timeupdate', () => {
  if (!E.on || vid.paused || E.playUntil === null || nowT() < E.playUntil) return;
  const l = E.lines[E.sel];
  if (E.loop && l) seek(l.start); else { vid.pause(); E.playUntil = null; }
});
vid.addEventListener('play', () => { $('#tPlay').innerHTML = icon('pause'); });
vid.addEventListener('pause', () => { $('#tPlay').innerHTML = icon('play'); });
function showOverlay(html, mount) { const o = $('#vover'); o.innerHTML = html; o.classList.add('on'); if (mount) mount(); }
function hideOverlay() { $('#vover').classList.remove('on'); }
const curT = () => (vid.currentTime || 0) - E.r0;
function seek(t) {
  t = clamp(t, 0, E.dur);
  try { vid.currentTime = E.r0 + t; } catch (e) { /* not loaded yet */ }
  E.seekT = t;
  ensureVisible(t);
  scheduleDraw();
}
const nowT = () => (vid.readyState ? curT() : (E.seekT || 0));
function togglePlay() { if (vid.paused) { E.playUntil = null; vid.play().catch(() => {}); } else vid.pause(); }
function playLine(i = E.sel) {
  const l = E.lines[i]; if (!l) return;
  seek(l.start);
  E.playUntil = l.end;
  vid.play().catch(() => {});
}

/* ---- render loop */
function frame() {
  requestAnimationFrame(frame);
  if (!E.on) return;
  const t = nowT();
  if (!vid.paused && E.playUntil !== null && t >= E.playUntil) {
    const l = E.lines[E.sel];
    if (E.loop && l) { seek(l.start); } else { vid.pause(); E.playUntil = null; }
  }
  if (!vid.paused) {
    const v = E.view, w = cv.clientWidth / v.pps;
    if (t > v.t0 + w * 0.88 || t < v.t0) { v.t0 = clamp(t - w * 0.12, 0, Math.max(0, E.dur - w)); }
    E.needDraw = true;
  }
  $('#tTime').textContent = `${fmt(t)} / ${fmt(E.dur, 0)}`;
  const now = linesAt(t), li = now.length ? now[0] : -1, key = now.join(',');
  if (key !== E.curKey || E.curLine === -2) {
    E.curLine = li; E.curKey = key;
    $('#vsub').innerHTML = now.map(k => {
      const l = E.lines[k];
      return `<div class="sl">${l.character ? `<span class="who" style="${whoStyle(l.character)}">${esc(l.character)}</span>` : ''}${esc(l.text)}</div>`;
    }).join('');
    $$('#lines .lrow.playing').forEach(r => r.classList.remove('playing'));
    const row = $(`#lines .lrow[data-i="${li}"]`); if (row) row.classList.add('playing');
  }
  if (E.needDraw) { E.needDraw = false; drawTL(); }
}
requestAnimationFrame(frame);
const scheduleDraw = () => { E.needDraw = true; };
function lineAt(t) {
  const L = E.lines;
  for (let i = 0; i < L.length; i++) { if (L[i].start > t) break; if (t < L[i].end) return i; }
  return -1;
}
function linesAt(t) {
  const out = [];
  E.lines.forEach((l, i) => { if (l.start <= t && t < l.end) out.push(i); });
  return out;
}
function overlaps(l) {
  return E.lines.some(o => o !== l && o.character !== l.character && o.start < l.end - 0.05 && l.start < o.end - 0.05);
}

/* ---- characters */
function charOrder() {
  // keep the order (lanes, keys 1-9, colors) stable while lines change hands
  const count = new Map();
  for (const l of [...E.lines].sort((a, b) => a.start - b.start)) if (l.character) count.set(l.character, (count.get(l.character) || 0) + 1);
  for (const x of E.extra) if (!count.has(x)) count.set(x, 0);
  for (const n of count.keys()) if (!E.order.includes(n)) E.order.push(n);
  E.order = E.order.filter(n => count.has(n));
  return E.order.map(n => [n, count.get(n)]);
}
function colorOf(name) {
  if (!name) return '#59607a';
  if (!E.colors[name]) {
    const used = Object.values(E.colors);
    E.colors[name] = PALETTE.find(c => !used.includes(c)) || PALETTE[used.length % PALETTE.length];
  }
  return E.colors[name];
}
// black or white text, whichever reads better on the color
function inkOn(hex) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  return r * .299 + g * .587 + b * .114 > 120 ? '#111' : '#fff';
}
const whoStyle = name => `background:${colorOf(name)};color:${inkOn(colorOf(name))}`;
function setColor(name, hex) {
  E.colors[name] = hex.toLowerCase();
  E.keepColors = true;   // from now on the project remembers every speaker's color
  markDirty();
  if (S.view === 'cast') renderCast(); else renderAll();
}
function colorMenu(name) {
  const grid = el(`<div class="swatches">${PALETTE.map(c => `<button class="${c === colorOf(name) ? 'on' : ''}" data-c="${c}" style="background:${c}" aria-label="${c}"></button>`).join('')}</div>`);
  grid.querySelectorAll('button').forEach(b => b.onclick = e => { e.stopPropagation(); closeMenus(); setColor(name, b.dataset.c); });
  return [{ node: grid }, { label: 'Custom color…', icon: 'edit', fn: () => customColor(name) }];
}
const lastMouse = { x: 0, y: 0 };
document.addEventListener('mousedown', e => { lastMouse.x = e.clientX; lastMouse.y = e.clientY; }, true);
function customColor(name) {
  const id = E.id;
  $$('.colorpick').forEach(x => x.remove());
  const inp = el(`<input type="color" class="colorpick" value="${colorOf(name)}">`);
  inp.style.left = clamp(lastMouse.x, 8, innerWidth - 260) + 'px';
  inp.style.top = clamp(lastMouse.y, 8, innerHeight - 340) + 'px';
  document.body.append(inp);
  inp.oninput = () => { if (E.on && E.id === id) setColor(name, inp.value); };
  inp.onchange = () => inp.remove();
  inp.click();
}
const ukey = l => l.start.toFixed(2);
const isUnsure = l => E.unsure.has(ukey(l));
function renderChips() {
  const box = $('#chips');
  const order = charOrder();
  order.forEach(([n]) => colorOf(n));
  const none = E.lines.filter(l => !l.character).length;
  const unsure = E.lines.filter(isUnsure).length;
  const curNames = new Set(selLines().map(l => l.character));
  box.innerHTML = '';
  order.forEach(([name, n], i) => {
    const c = el(`<div class="chip ${curNames.has(name) ? 'active' : ''} ${E.filter === name ? 'filter' : ''}" title="${esc(name)}">
      <span class="dot" style="background:${colorOf(name)}"></span><span>${esc(name)}</span><span class="n">${n}</span>${i < 9 ? `<span class="k">${i + 1}</span>` : ''}
      <span class="more">${icon('more', 'svg" style="width:14px;height:14px')}</span></div>`);
    c.onclick = e => { if (e.target.closest('.more')) return; assignTo(name); };
    c.oncontextmenu = e => { e.preventDefault(); charMenuAt(e.clientX, e.clientY, name, n); };
    c.querySelector('.more').onclick = e => { e.stopPropagation(); const r = e.currentTarget.getBoundingClientRect(); charMenuAt(r.left, r.bottom + 4, name, n); };
    box.append(c);
  });
  if (none) {
    const c = el(`<div class="chip none ${E.filter === '' ? 'filter' : ''}"><span class="dot"></span><span>Nobody</span><span class="n">${none}</span></div>`);
    c.onclick = () => { E.filter = E.filter === '' ? null : ''; renderAll(); };
    box.append(c);
  }
  if (unsure) {
    const c = el(`<div class="chip unsure ${E.filter === '?' ? 'filter' : ''}"><span class="q">?</span><span>To check</span><span class="n">${unsure}</span></div>`);
    c.onclick = () => { E.filter = E.filter === '?' ? null : '?'; renderAll(); };
    box.append(c);
  }
  if (!order.length && !none) box.innerHTML = '<span class="muted">No characters yet</span>';
}
function charMenuAt(x, y, name, n) {
  menuAt(x, y, [
    { label: `Add a line for ${name} at the playhead`, icon: 'plus', fn: () => addLineAt(nowT(), name) },
    { label: n === 1 ? 'Select their line' : `Select all ${n} lines`, icon: 'check', fn: () => { E.multi = new Set(E.lines.filter(l => l.character === name)); E.sel = E.lines.findIndex(l => l.character === name); renderAll(); } },
    { label: 'Play one of their lines', icon: 'play', fn: () => { const i = E.lines.findIndex(l => l.character === name); if (i >= 0) { selectOnly(i); playLine(i); } } },
    { label: E.filter === name ? 'Show all lines' : 'Show only their lines', icon: 'eye', fn: () => { E.filter = E.filter === name ? null : name; renderAll(); } },
    '-',
    { label: 'Rename…', icon: 'edit', fn: () => renameChar(name) },
    { label: 'Color', color: colorOf(name), sub: colorMenu(name) },
    { label: 'Merge into…', icon: 'merge', sub: charOrder().map(c => c[0]).filter(o => o !== name).map(o => ({ label: o, color: colorOf(o), fn: () => renameChar(name, o) })) },
    { label: `Remove from ${nLines(n)}`, icon: 'x', danger: true, fn: () => { mutate(() => E.lines.forEach(l => { if (l.character === name) l.character = ''; })); E.extra = E.extra.filter(x => x !== name); renderAll(); } },
  ]);
}
async function renameChar(name, to) {
  const others = charOrder().map(x => x[0]).filter(x => x !== name);
  const nn = to || await promptBox(`Rename “${name}”`, '', name, 'Rename', others);
  if (!nn || nn === name) return;
  mutate(() => E.lines.forEach(l => { if (l.character === name) l.character = nn; }));
  if (!others.includes(nn)) E.colors[nn] = colorOf(name);
  E.extra = E.extra.map(x => x === name ? nn : x);
  if (!others.includes(nn)) E.order = E.order.map(x => x === name ? nn : x);
  if (E.filter === name) E.filter = nn;
  renderAll();
  toast(others.includes(nn) ? `Merged into ${nn}` : `Renamed to ${nn}`, 'good');
}
async function newCharacter(lines) {
  const n = await promptBox('New character', '', '', 'Add', charOrder().map(c => c[0]));
  if (!n) return;
  if (!E.extra.includes(n)) E.extra.push(n);
  colorOf(n);
  if (lines && lines.length) assignTo(n, lines, false); else renderAll();
}
$('#chAdd').onclick = () => newCharacter(E.sel >= 0 ? selLines() : null);

/* ---- selection (one primary line, optionally more) */
function selLines() {
  if (E.multi.size) return E.lines.filter(l => E.multi.has(l));
  return E.lines[E.sel] ? [E.lines[E.sel]] : [];
}
function selectOnly(i, scroll = true) { E.multi = new Set(); select(i, scroll); }
function clickSelect(i, e) {
  const l = E.lines[i];
  if (e && (e.ctrlKey || e.metaKey)) {
    if (!E.multi.size && E.lines[E.sel]) E.multi.add(E.lines[E.sel]);
    if (E.multi.has(l)) E.multi.delete(l); else E.multi.add(l);
    E.sel = i;
  } else if (e && e.shiftKey && E.sel >= 0) {
    const vis = visibleIdx(), a = vis.indexOf(E.sel), b = vis.indexOf(i);
    const [x, y] = a < b ? [a, b] : [b, a];
    E.multi = new Set(vis.slice(Math.max(0, x), y + 1).map(k => E.lines[k]));
    E.sel = i;
  } else { E.multi = new Set(); E.sel = i; }
  if (E.multi.size === 1) E.multi = new Set();
  renderLines(); renderCard(); renderChips(); scheduleDraw();
}
function assignTo(name, lines = selLines(), advance = true) {
  if (!lines.length) return toast('No line selected');
  const single = lines.length === 1;
  mutate(() => lines.forEach(l => { l.character = name; E.unsure.delete(ukey(l)); }));
  if (single && advance && E.autoNext) {
    const i = E.lines.indexOf(lines[0]);
    const nxt = visibleIdx().find(k => k > i);
    if (nxt !== undefined) { selectOnly(nxt); if (!vid.paused || E.playUntil !== null) playLine(nxt); }
  }
  renderAll();
}
const assignChar = (name, advance = true) => assignTo(name, selLines(), advance);

/* ---- context menus */
function speakerItems(lines) {
  const cur = new Set(lines.map(l => l.character));
  return [
    ...charOrder().map(([n], i) => ({ label: n, color: colorOf(n), kbd: i < 9 ? String(i + 1) : '', checked: cur.size === 1 && cur.has(n), fn: () => assignTo(n, lines, false) })),
    { label: 'New character…', icon: 'plus', fn: () => newCharacter(lines) },
  ];
}
function others(l) { return charOrder().map(c => c[0]).filter(n => n !== l.character); }
function lineMenu(x, y, i) {
  const l = E.lines[i];
  if (!E.multi.has(l)) selectOnly(i, false);
  const lines = selLines();
  if (lines.length > 1) {
    return menuAt(x, y, [
      { header: `${lines.length} lines` },
      { label: 'Give to', icon: 'eye', sub: speakerItems(lines) },
      { label: 'Join into one line', icon: 'merge', fn: joinSelected },
      { label: 'Mark as checked', icon: 'check', fn: () => { lines.forEach(k => E.unsure.delete(ukey(k))); markDirty(); renderAll(); } },
      '-',
      { label: `Delete ${lines.length} lines`, icon: 'trash', danger: true, kbd: 'Del', fn: deleteSelected },
    ]);
  }
  const t = nowT(), inside = t > l.start + 0.2 && t < l.end - 0.2;
  menuAt(x, y, [
    { label: 'Play', icon: 'play', kbd: 'Enter', fn: () => playLine(i) },
    { label: 'Give to', icon: 'eye', sub: speakerItems([l]) },
    { label: 'Edit text', icon: 'edit', kbd: 'E', fn: () => editInline(i) },
    '-',
    { label: 'Split at the playhead', icon: 'scissors', kbd: 'S', disabled: !inside, fn: splitLine },
    { label: 'Join with previous', icon: 'merge', disabled: i === 0, fn: () => { selectOnly(i - 1, false); mergeNext(); } },
    { label: 'Join with next', icon: 'merge', kbd: 'M', disabled: i >= E.lines.length - 1, fn: mergeNext },
    { label: 'Start at the playhead', icon: 'back', kbd: '[', fn: () => setTime(i, 'start', t) },
    { label: 'End at the playhead', icon: 'back', kbd: ']', fn: () => setTime(i, 'end', t) },
    { label: `Add a line for ${l.character || 'nobody'} after it`, icon: 'plus', fn: () => addLineAt(l.end + 0.05, l.character) },
    { label: 'Someone talks over this', icon: 'merge', sub: others(l).map(o => ({ label: o, color: colorOf(o),
      fn: () => addLineAt(inside ? t : l.start, o, l.end) })) },
    { label: 'Split here, rest goes to', icon: 'scissors', disabled: !inside, sub: others(l).map(o => ({ label: o, color: colorOf(o),
      fn: () => { splitLine(); const b = E.lines.find(k => Math.abs(k.start - t) < 0.002 && k.character === l.character); if (b) assignTo(o, [b], false); } })) },
    ...(isUnsure(l) ? [{ label: 'Mark as checked', icon: 'check', fn: () => { E.unsure.delete(ukey(l)); markDirty(); renderAll(); } }] : []),
    '-',
    { label: 'Delete', icon: 'trash', kbd: 'Del', danger: true, fn: deleteSelected },
  ]);
}
function laneMenu(x, y, name, t) {
  menuAt(x, y, [
    { header: name || 'Nobody' },
    { label: `Add a line ${name ? 'for ' + name : ''} here`, icon: 'plus', fn: () => addLineAt(t, name) },
    { label: `Add a line ${name ? 'for ' + name : ''} at the playhead`, icon: 'plus', fn: () => addLineAt(nowT(), name) },
    { label: 'Play from here', icon: 'play', fn: () => { seek(t); E.playUntil = null; vid.play().catch(() => {}); } },
    ...(name ? ['-', { label: 'Rename…', icon: 'edit', fn: () => renameChar(name) },
      { label: 'Color', color: colorOf(name), sub: colorMenu(name) },
      { label: 'Select all their lines', icon: 'check', fn: () => { E.multi = new Set(E.lines.filter(l => l.character === name)); renderAll(); } }] : []),
  ]);
}

/* ---- line list */
function visibleIdx() {
  const s = E.search.toLowerCase();
  const out = [];
  E.lines.forEach((l, i) => {
    if (E.filter === '?' ? !isUnsure(l) : E.filter !== null && l.character !== E.filter) return;
    if (s && !(l.text.toLowerCase().includes(s) || l.character.toLowerCase().includes(s))) return;
    out.push(i);
  });
  return out;
}
function renderLines() {
  const box = $('#lines');
  const idx = visibleIdx();
  const parts = idx.map(i => {
    const l = E.lines[i], long = l.end - l.start > 8, un = isUnsure(l);
    const sel = i === E.sel || E.multi.has(l);
    return `<div class="lrow ${sel ? 'sel' : ''} ${E.multi.has(l) ? 'multi' : ''} ${long ? 'long' : ''}" data-i="${i}">
      <span class="no">${i + 1}</span><span class="t">${fmt(l.start)}</span>
      <span class="who ${l.character ? '' : 'empty'}" style="${l.character ? whoStyle(l.character) : ''}">${esc(l.character || 'nobody')}${un ? ' <b class="q">?</b>' : ''}${overlaps(l) ? ' <b class="ov" title="Talks over someone">⇄</b>' : ''}</span>
      <span class="tx ${l.text ? '' : 'blank'}">${esc(l.text || 'no text')}</span></div>`;
  });
  box.innerHTML = parts.join('') || '<div class="empty">No lines match.</div>';
  const n = E.multi.size;
  $('#lCount').textContent = (n ? `${n} selected · ` : '') + (idx.length === E.lines.length ? `${E.lines.length} lines` : `${idx.length} of ${E.lines.length}`);
  E.curLine = -2;
}
$('#lines').addEventListener('click', e => {
  const r = e.target.closest('.lrow'); if (!r || e.target.closest('[contenteditable]')) return;
  const i = +r.dataset.i;
  if (e.target.closest('.who') && !e.ctrlKey && !e.shiftKey) {
    if (!E.multi.has(E.lines[i])) selectOnly(i, false);
    const b = e.target.closest('.who').getBoundingClientRect();
    return menuAt(b.left, b.bottom + 4, [{ header: 'Give to' }, ...speakerItems(selLines())]);
  }
  clickSelect(i, e);
  if (!e.ctrlKey && !e.shiftKey) seek(E.lines[i].start);
});
$('#lines').addEventListener('dblclick', e => {
  const r = e.target.closest('.lrow'); if (!r) return;
  if (e.target.closest('.tx')) editInline(+r.dataset.i); else playLine(+r.dataset.i);
});
$('#vbox').addEventListener('contextmenu', e => {
  e.preventDefault();
  const t = nowT();
  menuAt(e.clientX, e.clientY, [
    { label: `Use this frame as the pack icon`, icon: 'film', fn: async () => {
      try { const r = await api('icon', { id: E.id, at: t }); if (r.ok) { E.iconCustom = true; toast('Pack icon set', 'good'); } } catch (e2) { failToast(e2); }
    } },
    { label: 'Choose pack icon…', icon: 'open', fn: async () => {
      try { const r = await api('icon', { id: E.id }); if (r.ok) { E.iconCustom = true; toast('Pack icon set', 'good'); } } catch (e2) { failToast(e2); }
    } },
    '-',
    { label: 'Fit to window', icon: 'fit', checked: !$('#vbox').classList.contains('fill'), fn: () => {
      const fill = $('#vbox').classList.toggle('fill');
      try { localStorage.setItem('df.edfill', fill ? '1' : '0'); } catch (e2) { /* ignore */ }
    } },
  ]);
});
try { $('#vbox').classList.toggle('fill', localStorage.getItem('df.edfill') === '1'); } catch (e) { /* ignore */ }
$('#lines').addEventListener('contextmenu', e => {
  const r = e.target.closest('.lrow'); if (!r) return;
  e.preventDefault();
  lineMenu(e.clientX, e.clientY, +r.dataset.i);
});
$('#lSearch').addEventListener('input', e => { E.search = e.target.value; renderLines(); });
function editInline(i) {
  selectOnly(i);
  const row = $(`#lines .lrow[data-i="${i}"]`);
  if (!row) { if ($('#lcText')) $('#lcText').focus(); return; }
  const tx = row.querySelector('.tx');
  const l = E.lines[i], before = l.text;
  tx.classList.remove('blank');
  tx.textContent = before;
  tx.contentEditable = 'plaintext-only';
  tx.classList.add('editing');
  tx.focus();
  document.getSelection().selectAllChildren(tx);
  const done = commit => {
    tx.contentEditable = 'false'; tx.classList.remove('editing');
    const v = tx.textContent.replace(/\s+/g, ' ').trim();
    if (commit && v !== before) { mutate(() => { l.text = v; }); renderAll(); } else renderLines();
  };
  tx.onkeydown = e => {
    if (e.key === 'Enter') { e.preventDefault(); tx.onblur = null; done(true); }
    if (e.key === 'Escape') { e.preventDefault(); tx.onblur = null; done(false); }
    e.stopPropagation();
  };
  tx.onblur = () => done(true);
}

function select(i, scroll = true) {
  E.sel = clamp(i, -1, E.lines.length - 1);
  $$('#lines .lrow.sel').forEach(r => { if (!E.multi.has(E.lines[+r.dataset.i])) r.classList.remove('sel'); });
  const row = $(`#lines .lrow[data-i="${E.sel}"]`);
  if (row) { row.classList.add('sel'); if (scroll) row.scrollIntoView({ block: 'nearest' }); }
  const l = E.lines[E.sel];
  if (l) ensureVisible(l.start, l.end);
  renderCard(); renderChips(); scheduleDraw();
}

/* ---- selected line card */
function renderCard() {
  const box = $('#lineCard');
  const lines = selLines();
  if (lines.length > 1) {
    box.innerHTML = `<div class="linecard"><div class="head"><b>${lines.length} lines selected</b></div>
      <div class="givebar">${charOrder().map(([n], k) => `<button class="chip" data-n="${esc(n)}"><span class="dot" style="background:${colorOf(n)}"></span>${esc(n)}${k < 9 ? `<span class="k">${k + 1}</span>` : ''}</button>`).join('')}
      <button class="chip none" id="mcNew">+ New</button></div>
      <div class="tools"><button class="btn sm" id="mcJoin">${icon('merge')}Join into one</button><div style="flex:1"></div>
      <button class="btn sm danger" id="mcDel">${icon('trash')}Delete</button></div></div>`;
    box.querySelectorAll('.givebar [data-n]').forEach(b => b.onclick = () => assignTo(b.dataset.n, lines, false));
    $('#mcNew').onclick = () => newCharacter(lines);
    $('#mcJoin').onclick = joinSelected;
    $('#mcDel').onclick = deleteSelected;
    return;
  }
  const l = E.lines[E.sel];
  if (!l) { box.innerHTML = `<div class="linecard none">No line selected</div>`; return; }
  box.innerHTML = `<div class="linecard">
    <div class="head"><b>Line ${E.sel + 1} of ${E.lines.length}</b><span class="muted">${(l.end - l.start).toFixed(1)} s</span>${isUnsure(l) ? '<span class="badge warn">check speaker</span>' : ''}
      <div class="times">
        <span class="tfield"><button data-n="start" data-d="-0.1">‹</button><input id="lcStart" value="${fmt(l.start, 2)}" title="Start"><button data-n="start" data-d="0.1">›</button></span>
        <span class="muted">→</span>
        <span class="tfield"><button data-n="end" data-d="-0.1">‹</button><input id="lcEnd" value="${fmt(l.end, 2)}" title="End"><button data-n="end" data-d="0.1">›</button></span>
      </div></div>
    <div class="givebar">${charOrder().map(([n], k) => `<button class="chip ${n === l.character ? 'active' : ''}" data-n="${esc(n)}"><span class="dot" style="background:${colorOf(n)}"></span>${esc(n)}${k < 9 ? `<span class="k">${k + 1}</span>` : ''}</button>`).join('')}
      <button class="chip none" id="lcNew">+ New</button></div>
    <textarea class="input" id="lcText" rows="2" placeholder="Caption">${esc(l.text)}</textarea>
    <div class="tools">
      <button class="btn sm" id="lcPlay">${icon('play')}Play <span class="kbd">Enter</span></button>
      <button class="btn sm" id="lcSplit">${icon('scissors')}Split <span class="kbd">S</span></button>
      <button class="btn sm" id="lcMerge" ${E.sel >= E.lines.length - 1 ? 'disabled' : ''}>${icon('merge')}Join next <span class="kbd">M</span></button>
      <div style="flex:1"></div>
      <button class="btn sm danger" id="lcDel">${icon('trash')}Delete <span class="kbd">Del</span></button>
    </div></div>`;
  box.querySelectorAll('.givebar [data-n]').forEach(b => b.onclick = () => assignTo(b.dataset.n, [l]));
  $('#lcNew').onclick = () => newCharacter([l]);
  const txt = $('#lcText');
  txt.addEventListener('focus', () => { E.editSnap = JSON.stringify(E.lines); E.editPushed = false; });
  txt.addEventListener('input', () => { editField('text', txt.value); });
  txt.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); txt.blur(); renderLines(); } });
  for (const [id, key] of [['#lcStart', 'start'], ['#lcEnd', 'end']]) {
    const inp = $(id);
    inp.addEventListener('keydown', e => { if (e.key === 'Enter') inp.blur(); });
    inp.addEventListener('change', () => { const v = parseTime(inp.value); if (v === null) { renderCard(); return; } setTime(E.sel, key, v); });
  }
  box.querySelectorAll('.tfield button').forEach(b => b.onclick = () => setTime(E.sel, b.dataset.n, E.lines[E.sel][b.dataset.n] + +b.dataset.d));
  $('#lcPlay').onclick = () => playLine();
  $('#lcSplit').onclick = splitLine;
  $('#lcMerge').onclick = mergeNext;
  $('#lcDel').onclick = deleteSelected;
}
function editField(key, value) {
  const l = E.lines[E.sel]; if (!l) return;
  E.curKey = null;
  if (!E.editPushed && E.editSnap) { E.hist.push(E.editSnap); E.fut = []; E.editPushed = true; }
  l[key] = value;
  const row = $(`#lines .lrow[data-i="${E.sel}"]`);
  if (row && key === 'text') { const tx = row.querySelector('.tx'); tx.textContent = value || 'no text'; tx.classList.toggle('blank', !value); }
  E.curLine = -2;
  markDirty(); scheduleDraw(); updateHistBtns();
}
// neighbours on the same speaker's lane: lines of different speakers may overlap (interruptions)
function laneNeighbours(l) {
  const same = E.lines.filter(o => o !== l && o.character === l.character);
  const prev = same.filter(o => o.start < l.start).pop();
  const next = same.find(o => o.start >= l.start);
  return [prev ? prev.end : 0, next ? next.start : E.dur];
}
function setTime(i, key, v) {
  const l = E.lines[i]; if (!l) return;
  const [lo, hi] = laneNeighbours(l);
  mutate(() => {
    if (key === 'start') l.start = +clamp(v, lo, l.end - 0.2).toFixed(3);
    else l.end = +clamp(v, l.start + 0.2, hi).toFixed(3);
  });
  renderAll();
}

/* ---- edits with undo */
function snapshot() { return JSON.stringify(E.lines); }
function mutate(fn) {
  E.hist.push(snapshot()); if (E.hist.length > 300) E.hist.shift(); E.fut = [];
  const cur = E.lines[E.sel];
  fn();
  E.lines.sort((a, b) => a.start - b.start);
  if (cur) E.sel = E.lines.indexOf(cur);
  E.sel = clamp(E.sel, E.lines.length ? 0 : -1, E.lines.length - 1);
  for (const l of [...E.multi]) if (!E.lines.includes(l)) E.multi.delete(l);
  markDirty(); updateHistBtns();
}
function undo() {
  if (!E.hist.length) return;
  E.fut.push(snapshot()); E.lines = JSON.parse(E.hist.pop()); E.multi = new Set();
  E.sel = clamp(E.sel, E.lines.length ? 0 : -1, E.lines.length - 1);
  markDirty(); renderAll();
}
function redo() {
  if (!E.fut.length) return;
  E.hist.push(snapshot()); E.lines = JSON.parse(E.fut.pop()); E.multi = new Set();
  E.sel = clamp(E.sel, E.lines.length ? 0 : -1, E.lines.length - 1);
  markDirty(); renderAll();
}
function updateHistBtns() { $('#edUndo').disabled = !E.hist.length; $('#edRedo').disabled = !E.fut.length; }
function splitLine() {
  const l = E.lines[E.sel]; if (!l) return;
  const t = nowT();
  if (t <= l.start + 0.2 || t >= l.end - 0.2) return toast('Playhead is not inside the line');
  const words = l.text.split(/\s+/).filter(Boolean);
  const k = clamp(Math.round(words.length * (t - l.start) / (l.end - l.start)), words.length > 1 ? 1 : 0, Math.max(words.length - 1, 0));
  mutate(() => {
    const b = { start: +t.toFixed(3), end: l.end, character: l.character, text: words.slice(k).join(' ') };
    l.end = +t.toFixed(3); l.text = words.slice(0, k).join(' ');
    E.lines.push(b);
  });
  renderAll();
}
function mergeNext() {
  const l = E.lines[E.sel], n = E.lines[E.sel + 1]; if (!l || !n) return;
  mutate(() => { l.end = Math.max(l.end, n.end); l.text = (l.text + ' ' + n.text).trim(); if (!l.character) l.character = n.character; E.lines.splice(E.sel + 1, 1); });
  renderAll();
}
function joinSelected() {
  const lines = selLines(); if (lines.length < 2) return mergeNext();
  const first = lines[0];
  mutate(() => {
    first.end = Math.max(...lines.map(l => l.end));
    first.text = lines.map(l => l.text).filter(Boolean).join(' ');
    E.lines = E.lines.filter(l => l === first || !lines.includes(l));
  });
  E.multi = new Set(); E.sel = E.lines.indexOf(first);
  renderAll();
}
function deleteSelected() {
  const lines = selLines(); if (!lines.length) return;
  const i = E.sel;
  mutate(() => { E.lines = E.lines.filter(l => !lines.includes(l)); });
  E.multi = new Set();
  E.sel = clamp(i, E.lines.length ? 0 : -1, E.lines.length - 1);
  renderAll();
}
const deleteLine = deleteSelected;
function pickSpeakerAt(t, then) {
  const busy = new Set(linesAt(t).map(i => E.lines[i].character));
  const r = cv.getBoundingClientRect();
  const x = clamp(r.left + TL.label + (t - E.view.t0) * E.view.pps, r.left + 20, r.right - 260);
  menuAt(x, r.top + 40, [
    { header: `New line at ${fmt(t)} for` },
    ...charOrder().map(([n], i) => ({ label: n + (busy.has(n) ? ' (talking here)' : ''), color: colorOf(n), kbd: i < 9 ? String(i + 1) : '',
      disabled: busy.has(n), fn: () => then(n) })),
    { label: 'New character…', icon: 'plus', fn: async () => {
      const n = await promptBox('New character', '', '', 'Add', charOrder().map(c => c[0]));
      if (n) { if (!E.extra.includes(n)) E.extra.push(n); colorOf(n); then(n); }
    } },
  ]);
}
function addLineAt(t, who, end) {
  if (who === undefined) return pickSpeakerAt(clamp(t, 0, E.dur - 0.3), n => addLineAt(t, n, end));
  const name = who;
  t = clamp(t, 0, E.dur - 0.3);
  const same = E.lines.filter(l => l.character === name);
  if (same.some(l => l.start <= t && t < l.end)) return toast('That speaker already talks here');
  const next = same.find(l => l.start > t);
  const stop = Math.min(end ?? t + 2.0, next ? next.start : E.dur);
  const nl = { start: +t.toFixed(3), end: +stop.toFixed(3), character: name, text: '' };
  if (nl.end - nl.start < 0.3) return toast('No room for a line here');
  mutate(() => E.lines.push(nl));
  E.multi = new Set();
  E.sel = E.lines.indexOf(nl);
  renderAll();
  const tx = $('#lcText');
  if (tx && tx.offsetParent) tx.focus(); else setTimeout(() => editInline(E.sel), 30);
}

/* ---- saving */
function markDirty() {
  E.dirty = true;
  $('#edSave').textContent = 'Unsaved'; $('#edSave').className = 'savestate dirty';
  clearTimeout(E.saveTimer); E.saveTimer = setTimeout(saveNow, 700);
}
async function saveNow(keepalive = false) {
  if (!E.dirty || !E.id) return;
  E.dirty = false; E.saving = true;
  $('#edSave').textContent = 'Saving…';
  try {
    const unsure = E.lines.filter(isUnsure).map(l => +l.start.toFixed(3));
    await api('save', { id: E.id, lines: E.lines, unsure, colors: E.keepColors ? E.colors : undefined }, { keepalive });
    $('#edSave').textContent = 'Saved'; $('#edSave').className = 'savestate';
  } catch (e) { E.dirty = true; $('#edSave').textContent = 'Not saved!'; failToast(e); }
  E.saving = false;
}
function flushSave() { clearTimeout(E.saveTimer); if (E.dirty) saveNow(true); }
addEventListener('beforeunload', () => { if (E.on) flushSave(); });
$('#edTitle').addEventListener('change', async () => {
  const t = $('#edTitle').value.trim();
  try { await api('project/meta', { id: E.id, title: t }); E.meta.title = t; } catch (e) { failToast(e); }
});
$('#edTitle').addEventListener('keydown', e => { if (e.key === 'Enter') e.target.blur(); });

function renderBanner() {
  const b = $('#edBanner');
  b.innerHTML = '';
  if (E.d.has_new_suggestion) {
    const x = el(`<div class="banner">${icon('wand')}<span>New line suggestion available</span><div class="spacer"></div>
      <button class="btn sm" data-u="1">Use</button><button class="btn sm ghost" data-u="0">Discard</button></div>`);
    x.querySelectorAll('button').forEach(btn => btn.onclick = async () => {
      const use = btn.dataset.u === '1';
      if (use && !await confirmBox('Replace your lines?', '', 'Replace')) return;
      await api('project/suggestion', { id: E.id, use }).catch(failToast);
      flushSave();
      openEditor(E.id);
    });
    b.append(x);
  }
}
function renderAll() { renderChips(); renderLines(); renderCard(); updateHistBtns(); scheduleDraw(); const r = $(`#lines .lrow[data-i="${E.sel}"]`); if (r) r.scrollIntoView({ block: 'nearest' }); }

/* ---- timeline: one lane per speaker */
const TL = { ov: 16, ruler: 18, wave: 34, label: 118 };
const tlW = () => Math.max(50, cv.clientWidth - TL.label);
function lanes() {
  const names = charOrder().map(c => c[0]);
  if (!names.length || E.lines.some(l => !l.character)) names.push('');
  return names;
}
function laneGeom() {
  const H = cv.clientHeight, top = TL.ov + TL.ruler + TL.wave, ls = lanes();
  const lh = clamp((H - top) / Math.max(ls.length, 1), 18, 72);
  return { top, lh, ls };
}
function fitView(seconds) { E.view.pps = tlW() / Math.max(seconds || E.dur, 5); E.view.t0 = 0; clampView(); scheduleDraw(); }
function clampView() { const v = E.view, w = tlW() / v.pps; v.pps = clamp(v.pps, tlW() / Math.max(E.dur, 5), 600); v.t0 = clamp(v.t0, 0, Math.max(0, E.dur - w)); }
function zoom(f, aroundX) {
  const v = E.view, x = (aroundX ?? TL.label + tlW() / 2) - TL.label, t = v.t0 + x / v.pps;
  v.pps *= f; clampView(); v.t0 = t - x / v.pps; clampView(); scheduleDraw();
}
function ensureVisible(a, b = a) {
  const v = E.view, w = tlW() / v.pps;
  if (a < v.t0 || b > v.t0 + w) { v.t0 = clamp(a - w * 0.25, 0, Math.max(0, E.dur - w)); scheduleDraw(); }
}
function drawTL() {
  const dpr = devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
  if (!W || !H) return;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const v = E.view, L = TL.label, TW = W - L, X = t => L + (t - v.t0) * v.pps;
  const { top, lh, ls } = laneGeom();
  ctx.clearRect(0, 0, W, H);
  // overview of the whole video
  ctx.fillStyle = '#10131a'; ctx.fillRect(0, 0, W, TL.ov);
  const os = TW / Math.max(E.dur, 1);
  for (const l of E.lines) { ctx.fillStyle = colorOf(l.character); ctx.globalAlpha = .75; ctx.fillRect(L + l.start * os, 5, Math.max(1, (l.end - l.start) * os), TL.ov - 10); }
  ctx.globalAlpha = 1;
  ctx.strokeStyle = 'rgba(255,255,255,.55)'; ctx.lineWidth = 1;
  ctx.strokeRect(L + v.t0 * os + .5, 1.5, Math.max(4, TW / v.pps * os) - 1, TL.ov - 3);
  // ruler
  const y0 = TL.ov;
  ctx.fillStyle = '#141720'; ctx.fillRect(0, y0, W, TL.ruler);
  const steps = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1200];
  const step = steps.find(s => s * v.pps >= 70) || 1200;
  ctx.fillStyle = '#6f7690'; ctx.font = '11px Segoe UI'; ctx.textBaseline = 'middle';
  for (let t = Math.floor(v.t0 / step) * step; t < v.t0 + TW / v.pps; t += step) {
    const x = Math.round(X(t)) + .5;
    if (x < L) continue;
    ctx.fillRect(x, y0 + TL.ruler - 6, 1, 6);
    ctx.fillText(fmt(t, step < 1 ? 1 : 0), x + 4, y0 + TL.ruler / 2);
  }
  // waveform band
  const wy = TL.ov + TL.ruler, wmid = wy + TL.wave / 2;
  ctx.fillStyle = '#10131a'; ctx.fillRect(L, wy, TW, TL.wave);
  ctx.fillStyle = '#3a4157';
  const pk = E.peaks, pr = E.prate;
  for (let x = 0; x < TW; x++) {
    const a = Math.floor((v.t0 + x / v.pps) * pr), b = Math.max(a + 1, Math.floor((v.t0 + (x + 1) / v.pps) * pr));
    let m = 0; for (let i = a; i < b && i < pk.length; i++) if (pk[i] > m) m = pk[i];
    const hh = m / 255 * (TL.wave / 2 - 3);
    if (hh > .5) ctx.fillRect(L + x, wmid - hh, 1, hh * 2);
  }
  // lanes
  ls.forEach((name, k) => {
    const y = top + k * lh;
    ctx.fillStyle = k % 2 ? '#151822' : '#12151d'; ctx.fillRect(L, y, TW, lh);
    if (E.drag && E.drag.kind === 'move' && E.drag.lane === k) { ctx.fillStyle = 'rgba(255,106,61,.08)'; ctx.fillRect(L, y, TW, lh); }
    ctx.fillStyle = '#181b25'; ctx.fillRect(0, y, L, lh);
    ctx.fillStyle = '#232838'; ctx.fillRect(0, y + lh - 1, W, 1);
    ctx.fillStyle = colorOf(name); ctx.fillRect(8, y + lh / 2 - 5, 10, 10);
    ctx.fillStyle = name ? '#eceef5' : '#6f7690'; ctx.font = '600 12px Segoe UI'; ctx.textBaseline = 'middle';
    ctx.save(); ctx.beginPath(); ctx.rect(0, y, L - 6, lh); ctx.clip();
    ctx.fillText(name || T('Nobody'), 24, y + lh / 2);
    ctx.restore();
  });
  // lines in their speaker's lane
  ctx.save(); ctx.beginPath(); ctx.rect(L, top, TW, H - top); ctx.clip();
  E.lines.forEach((l, i) => {
    let k = ls.indexOf(l.character);
    if (E.drag && E.drag.kind === 'move' && E.drag.i === i && E.drag.lane !== undefined) k = E.drag.lane;
    const x1 = X(l.start), x2 = X(l.end);
    if (x2 < L || x1 > W || k < 0) return;
    const y = top + k * lh + 2, h = lh - 5;
    const c = colorOf(l.character), sel = i === E.sel || E.multi.has(l);
    ctx.globalAlpha = sel ? .55 : .32; ctx.fillStyle = c; ctx.fillRect(x1, y, x2 - x1, h);
    ctx.globalAlpha = 1; ctx.fillRect(x1, y, 3, h);
    if (inkOn(c) === '#fff') { ctx.strokeStyle = 'rgba(255,255,255,.35)'; ctx.lineWidth = 1; ctx.strokeRect(x1 + .5, y + .5, x2 - x1 - 1, h - 1); }
    if (isUnsure(l)) { ctx.setLineDash([3, 3]); ctx.strokeStyle = '#ffc24b'; ctx.lineWidth = 1; ctx.strokeRect(x1 + .5, y + .5, x2 - x1 - 1, h - 1); ctx.setLineDash([]); }
    if (sel) { ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5; ctx.strokeRect(x1 + .75, y + .75, x2 - x1 - 1.5, h - 1.5); }
    if (x2 - x1 > 26 && h >= 14) {
      ctx.save(); ctx.beginPath(); ctx.rect(x1 + 5, y, x2 - x1 - 8, h); ctx.clip();
      ctx.fillStyle = '#f2f3f8'; ctx.font = `${h > 30 ? 12.5 : 11.5}px Segoe UI`; ctx.textBaseline = 'middle';
      ctx.fillText((isUnsure(l) ? '? ' : '') + (l.text || '…'), x1 + 7, y + h / 2);
      ctx.restore();
    }
  });
  // a new line being drawn
  if (E.drag && E.drag.kind === 'create' && E.drag.moved) {
    const d = E.drag, a = Math.min(d.t0, d.t1), b = Math.max(d.t0, d.t1);
    ctx.fillStyle = colorOf(ls[d.lane]); ctx.globalAlpha = .45;
    ctx.fillRect(X(a), top + d.lane * lh + 2, (b - a) * v.pps, lh - 5); ctx.globalAlpha = 1;
  }
  ctx.restore();
  // playhead
  const px = Math.round(X(nowT())) + .5;
  if (px >= L) {
    ctx.fillStyle = '#ff6a3d'; ctx.fillRect(px - 1, y0, 2, H - y0);
    ctx.beginPath(); ctx.moveTo(px - 6, y0); ctx.lineTo(px + 6, y0); ctx.lineTo(px, y0 + 8); ctx.fill();
  }
}
new ResizeObserver(() => { if (E.on) { clampView(); drawTL(); } }).observe(cv);

function tlHit(x, y) {
  const { top, lh, ls } = laneGeom();
  if (y < TL.ov) return { kind: 'overview' };
  const t = E.view.t0 + (x - TL.label) / E.view.pps;
  if (y < top) return x < TL.label ? { kind: 'none' } : { kind: 'ruler', t };
  const k = Math.floor((y - top) / lh);
  if (k >= ls.length) return { kind: x < TL.label ? 'none' : 'ruler', t };
  if (x < TL.label) return { kind: 'label', lane: k, name: ls[k] };
  for (let i = E.lines.length - 1; i >= 0; i--) {
    const l = E.lines[i];
    if (ls.indexOf(l.character) !== k) continue;
    const x1 = TL.label + (l.start - E.view.t0) * E.view.pps, x2 = TL.label + (l.end - E.view.t0) * E.view.pps;
    if (x < x1 || x > x2) continue;          // edges grab from inside only: space next to a line stays free
    if (x - x1 <= 6 && x2 - x1 > 18) return { kind: 'start', i, t, lane: k };
    if (x2 - x <= 6 && x2 - x1 > 18) return { kind: 'end', i, t, lane: k };
    return { kind: 'move', i, t, lane: k };
  }
  return { kind: 'empty', t, lane: k, name: ls[k] };
}
function tlPos(e) { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
cv.addEventListener('pointermove', e => {
  const [x, y] = tlPos(e);
  if (!E.drag) {
    const h = tlHit(x, y);
    cv.style.cursor = h.kind === 'start' || h.kind === 'end' ? 'ew-resize' : h.kind === 'move' ? 'grab'
      : h.kind === 'overview' || h.kind === 'label' ? 'pointer' : h.kind === 'empty' ? 'crosshair' : 'text';
    return;
  }
  const d = E.drag, t = clamp(E.view.t0 + (x - TL.label) / E.view.pps, 0, E.dur);
  if (d.kind === 'overview') { const w = tlW() / E.view.pps; E.view.t0 = clamp((x - TL.label) / tlW() * E.dur - w / 2, 0, Math.max(0, E.dur - w)); scheduleDraw(); return; }
  if (d.kind === 'scrub') { seek(t); return; }
  if (!d.moved && Math.abs(e.clientX - d.x0) < 4 && Math.abs(e.clientY - d.y0) < 4) return;
  if (d.kind === 'create') { d.moved = true; d.t1 = t; scheduleDraw(); return; }
  const l = E.lines[d.i];
  if (!d.moved) { E.hist.push(d.snap); E.fut = []; d.moved = true; }
  const [lo, hi] = laneNeighbours(l);
  if (d.kind === 'start') l.start = +clamp(t, lo, l.end - 0.2).toFixed(3);
  else if (d.kind === 'end') l.end = +clamp(t, l.start + 0.2, hi).toFixed(3);
  else {
    const { top, lh, ls } = laneGeom();
    d.lane = clamp(Math.floor((y - top) / lh), 0, ls.length - 1);
    const s = clamp(d.s0 + (t - d.t0), 0, E.dur - d.len);
    l.start = +s.toFixed(3); l.end = +(s + d.len).toFixed(3);
  }
  cv.style.cursor = d.kind === 'move' ? 'grabbing' : 'ew-resize';
  scheduleDraw();
});
cv.addEventListener('pointerdown', e => {
  if (!E.on || e.button !== 0) return;
  cv.setPointerCapture(e.pointerId);
  const [x, y] = tlPos(e);
  const h = tlHit(x, y);
  if (h.kind === 'overview') { E.drag = { kind: 'overview' }; const w = tlW() / E.view.pps; E.view.t0 = clamp((x - TL.label) / tlW() * E.dur - w / 2, 0, Math.max(0, E.dur - w)); scheduleDraw(); return; }
  if (h.kind === 'ruler') { E.drag = { kind: 'scrub' }; seek(h.t); return; }
  if (h.kind === 'label') { E.filter = E.filter === h.name ? null : h.name; renderAll(); return; }
  if (h.kind === 'none') return;
  if (h.kind === 'empty') { E.drag = { kind: 'create', lane: h.lane, name: h.name, t0: h.t, t1: h.t, x0: e.clientX, y0: e.clientY, moved: false }; return; }
  const l = E.lines[h.i];
  if (e.ctrlKey || e.metaKey || e.shiftKey) { clickSelect(h.i, e); return; }
  if (!E.multi.has(l) || E.multi.size < 2) { if (h.i !== E.sel || E.multi.size) selectOnly(h.i, true); }
  E.drag = { kind: h.kind, i: E.lines.indexOf(l), x0: e.clientX, y0: e.clientY, t0: h.t, s0: l.start, len: l.end - l.start, snap: snapshot(), moved: false, lane: h.lane, startLane: h.lane };
});
addEventListener('pointerup', () => {
  if (!E.drag) return;
  const d = E.drag; E.drag = null;
  if (d.kind === 'create') {
    if (d.moved && Math.abs(d.t1 - d.t0) >= 0.3) addLineAt(Math.min(d.t0, d.t1), d.name, Math.max(d.t0, d.t1));
    else seek(d.t0);
    scheduleDraw();
    return;
  }
  if (!d.moved) { if (d.kind === 'move') seek(d.t0); return; }
  if (d.kind === 'move' && d.lane !== d.startLane) {
    // dropped on another speaker's lane: that speaker says it now
    const l = E.lines[d.i], name = lanes()[d.lane];
    l.character = name; E.unsure.delete(ukey(l));
  }
  E.lines.sort((a, b) => a.start - b.start);
  markDirty(); updateHistBtns(); renderAll();
});
cv.addEventListener('dblclick', e => {
  const h = tlHit(...tlPos(e));
  if (h.kind === 'empty') addLineAt(h.t, h.name);
  else if (h.kind === 'move') editInline(h.i);
  else if (h.kind === 'label' && h.name) renameChar(h.name);
});
cv.addEventListener('contextmenu', e => {
  e.preventDefault();
  const h = tlHit(...tlPos(e));
  if (h.kind === 'move' || h.kind === 'start' || h.kind === 'end') lineMenu(e.clientX, e.clientY, h.i);
  else if (h.kind === 'empty') laneMenu(e.clientX, e.clientY, h.name, h.t);
  else if (h.kind === 'label') { if (h.name) charMenuAt(e.clientX, e.clientY, h.name, E.lines.filter(l => l.character === h.name).length); else laneMenu(e.clientX, e.clientY, '', nowT()); }
});
cv.addEventListener('wheel', e => {
  e.preventDefault();
  const [x] = tlPos(e);
  if (e.ctrlKey || e.metaKey) zoom(e.deltaY < 0 ? 1.2 : 1 / 1.2, x);
  else { E.view.t0 += (e.deltaX || e.deltaY) / E.view.pps * 0.9; clampView(); scheduleDraw(); }
}, { passive: false });
// resizable timeline height
(() => {
  const grip = $('#tlGrip'), ed = $('#editor');
  let h = 0;
  try { h = +localStorage.getItem('df.tlh') || 0; } catch (e) { /* storage blocked */ }
  if (h) ed.style.setProperty('--tlh', h + 'px');
  let start = null;
  grip.addEventListener('pointerdown', e => { grip.setPointerCapture(e.pointerId); start = { y: e.clientY, h: $('.timeline').offsetHeight }; });
  grip.addEventListener('pointermove', e => {
    if (!start) return;
    h = clamp(start.h - (e.clientY - start.y), 140, innerHeight - 260);
    ed.style.setProperty('--tlh', h + 'px');
  });
  grip.addEventListener('pointerup', () => { start = null; try { localStorage.setItem('df.tlh', String(h)); } catch (e) { /* ignore */ } });
})();

/* ---- buttons & keys */
setBtn('#edCast', 'eye', 'Cast'); $('#edCast').onclick = () => openCast();
setBtn('#castEdit', 'edit', 'Fine-tune lines'); setBtn('#castBuild', 'build', 'Build pack');
setBtn('#edBack', 'back'); setBtn('#edUndo', 'undo'); setBtn('#edRedo', 'redo'); setBtn('#edKeys', 'keys'); setBtn('#edFolder', 'folder');
setBtn('#edBuild', 'build', 'Build pack'); setBtn('#tLine', 'playline'); setBtn('#tLoop', 'loop');
setBtn('#zIn', 'zin'); setBtn('#zOut', 'zout'); setBtn('#zFit', 'fit');
$('#tPlay').innerHTML = icon('play');
$('#edBack').onclick = () => show('home');
$('#edUndo').onclick = undo; $('#edRedo').onclick = redo;
$('#edFolder').onclick = () => api('open', { what: 'project', id: E.id }).catch(failToast);
$('#edKeys').onclick = showKeys;
$('#tPlay').onclick = togglePlay;
$('#tLine').onclick = () => playLine();
$('#tLoop').onclick = () => { E.loop = !E.loop; $('#tLoop').classList.toggle('on', E.loop); };
$('#tRate').onchange = () => { vid.playbackRate = +$('#tRate').value; };
$('#zIn').onclick = () => zoom(1.5); $('#zOut').onclick = () => zoom(1 / 1.5); $('#zFit').onclick = () => fitView();
$('#edBuild').onclick = openBuild;
setBtn('#edSide', 'keys');
$('#edSide').innerHTML = icon('fit');
$('#tAdd').onclick = () => addLineAt(nowT());
(() => {
  const ed = $('#editor');
  let side = 0, hidden = false;
  try { side = +localStorage.getItem('df.side') || 0; hidden = localStorage.getItem('df.noside') === '1'; } catch (e) { /* ignore */ }
  if (side) ed.style.setProperty('--side', side + 'px');
  ed.classList.toggle('noside', hidden);
  $('#edSide').onclick = () => {
    hidden = !ed.classList.toggle('noside') ? false : true;
    try { localStorage.setItem('df.noside', hidden ? '1' : '0'); } catch (e) { /* ignore */ }
    requestAnimationFrame(() => { clampView(); scheduleDraw(); });
  };
  const grip = $('#sideGrip');
  let start = null;
  grip.addEventListener('pointerdown', e => { grip.setPointerCapture(e.pointerId); start = { x: e.clientX, w: $('.eright').offsetWidth }; });
  grip.addEventListener('pointermove', e => {
    if (!start) return;
    side = clamp(start.w - (e.clientX - start.x), 280, Math.min(720, innerWidth - 480));
    ed.style.setProperty('--side', side + 'px');
  });
  grip.addEventListener('pointerup', () => { start = null; try { localStorage.setItem('df.side', String(side)); } catch (e) { /* ignore */ } });
})();

function showKeys() {
  const k = (a, b) => `<span>${a}</span><span>${b}</span>`;
  const b = openModal(`<h2>Editing</h2>
    <div class="keys">${[
    k('Right-click', 'Menu for a line, a lane or a character'),
    k('Drag in a lane', 'New line for that speaker'),
    k('Drag a line to another lane', 'Give it to that speaker'),
    k('Ctrl / Shift + click', 'Select several lines'),
    k('Double-click a caption', 'Edit it'),
    k('<span class="kbd">Space</span>', 'Play / pause'), k('<span class="kbd">Enter</span>', 'Play the selected line'),
    k('<span class="kbd">↑</span> <span class="kbd">↓</span>', 'Previous / next line'), k('<span class="kbd">1</span> … <span class="kbd">9</span>', 'Give the selection to character 1–9'),
    k('<span class="kbd">0</span>', 'Remove the character'), k('<span class="kbd">←</span> <span class="kbd">→</span>', 'Jump 1 s (Shift: 5 s)'),
    k('<span class="kbd">S</span>', 'Split at the playhead'), k('<span class="kbd">M</span>', 'Join with the next line'),
    k('<span class="kbd">N</span>', 'New line at the playhead'), k('<span class="kbd">[</span> <span class="kbd">]</span>', 'Start / end at the playhead'),
    k('<span class="kbd">Del</span>', 'Delete'), k('<span class="kbd">E</span>', 'Edit the caption'),
    k('<span class="kbd">Ctrl</span>+<span class="kbd">A</span>', 'Select all shown lines'), k('<span class="kbd">Esc</span>', 'Clear the selection'),
    k('<span class="kbd">Ctrl</span>+<span class="kbd">Z</span> / <span class="kbd">Y</span>', 'Undo / redo')].join('')}</div>
    <label class="check" style="margin-top:20px"><input type="checkbox" id="kAuto" ${E.autoNext ? 'checked' : ''}><span>Jump to the next line after assigning a character</span></label>
    <div class="actions"><button class="btn primary" autofocus>OK</button></div>`);
  b.querySelector('#kAuto').onchange = e => { E.autoNext = e.target.checked; };
  b.querySelector('.btn').onclick = closeModal;
}

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    if ($('#modal').classList.contains('on') && !S.jobModal) closeModal();
    closeMenus();
    if (document.activeElement) document.activeElement.blur();
    if (E.on && E.multi && E.multi.size) { E.multi = new Set(); renderAll(); }
    return;
  }
  if (!E.on || S.view !== 'editor' || $('#modal').classList.contains('on')) return;
  const typing = e.target.closest && e.target.closest('input, textarea, select, [contenteditable="plaintext-only"], [contenteditable="true"]');
  if ((e.ctrlKey || e.metaKey) && (e.key === 'z' || e.key === 'Z')) { if (typing) return; e.preventDefault(); e.shiftKey ? redo() : undo(); return; }
  if ((e.ctrlKey || e.metaKey) && e.key === 'y') { if (typing) return; e.preventDefault(); redo(); return; }
  if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); flushSave(); return; }
  if ((e.ctrlKey || e.metaKey) && (e.key === 'a' || e.key === 'A')) { if (typing) return; e.preventDefault(); E.multi = new Set(visibleIdx().map(i => E.lines[i])); renderAll(); return; }
  if (typing) return;
  const vis = visibleIdx(), pos = vis.indexOf(E.sel);
  const order = charOrder();
  switch (e.key) {
    case ' ': e.preventDefault(); togglePlay(); break;
    case 'Enter': e.preventDefault(); playLine(); break;
    case 'ArrowDown': e.preventDefault(); if (vis.length) { const i = vis[Math.min(vis.length - 1, pos + 1)]; if (e.shiftKey) clickSelect(i, e); else selectOnly(i); seek(E.lines[i].start); if (!vid.paused) playLine(i); } break;
    case 'ArrowUp': e.preventDefault(); if (vis.length) { const i = vis[Math.max(0, pos - 1)]; if (e.shiftKey) clickSelect(i, e); else selectOnly(i); seek(E.lines[i].start); if (!vid.paused) playLine(i); } break;
    case 'ArrowRight': e.preventDefault(); seek(nowT() + (e.shiftKey ? 5 : 1)); break;
    case 'ArrowLeft': e.preventDefault(); seek(nowT() - (e.shiftKey ? 5 : 1)); break;
    case 'Delete': case 'Backspace': e.preventDefault(); deleteSelected(); break;
    case 's': case 'S': splitLine(); break;
    case 'm': case 'M': if (E.multi.size > 1) joinSelected(); else mergeNext(); break;
    case 'n': case 'N': e.preventDefault(); addLineAt(nowT()); break;
    case 'l': case 'L': $('#tLoop').click(); break;
    case 'e': case 'E': e.preventDefault(); editInline(E.sel); break;
    case '[': setTime(E.sel, 'start', nowT()); break;
    case ']': setTime(E.sel, 'end', nowT()); break;
    case '+': case '=': zoom(1.5); break;
    case '-': zoom(1 / 1.5); break;
    case '?': showKeys(); break;
    case '0': if (E.sel >= 0) assignTo('', selLines(), false); break;
    default:
      if (/^[1-9]$/.test(e.key)) { const c = order[+e.key - 1]; if (c) assignTo(c[0]); else toast(`No character ${e.key}`); }
  }
});

/* ------------------------------------------------------------------- build */
async function openBuild() {
  flushSave();
  if (!E.lines.length) return toast('No lines', 'bad');
  const s = S.state.settings;
  const noChar = E.lines.filter(l => !l.character).length, noText = E.lines.filter(l => !l.text).length;
  const packLang = E.d.pack_lang || '';
  const b = openModal(`<h2>Build pack</h2>
    <div class="form">
      ${noChar || noText ? `<div class="banner">${[noChar ? `${noChar} ${noChar === 1 ? "line" : "lines"} without a character` : '', noText ? `${noText} ${noText === 1 ? "line" : "lines"} without a caption` : ''].filter(Boolean).join(' · ')}</div>` : ''}
      <div class="row"><div class="field"><label>Pack title</label><input class="input" id="bTitle" value="${esc(E.meta.title || $('#edTitle').value)}"></div>
        <div class="field" style="flex:.6"><label>Language</label><select class="input" id="bLang">${S.state.pack_langs.map(c => `<option value="${c}" ${c === packLang ? 'selected' : ''}>${PACK_LANG_NAMES[c] || c}</option>`).join('')}</select></div></div>
      <div class="field"><label>Author</label><input class="input" id="bAuthor" value="${esc(s.author || '')}" placeholder="shown in the game"></div>
      <div class="field"><label>Pack icon · also the Workshop picture</label>
        <div class="iconpick"><img id="bIcon" alt="">
          <div class="opts"><button class="btn sm" id="bIconFrame">${icon('film')}<span>Use the frame at ${fmt(nowT())}</span></button>
            <button class="btn sm" id="bIconFile">${icon('open')}<span>Choose image…</span></button>
            <button class="btn sm ghost" id="bIconAuto">Automatic</button></div></div></div>
      <div class="field"><label>Minutes of video per pack: <b id="bMinV"></b></label>
        <input type="range" class="slider" id="bMin" min="0" max="30" step="1" value="${E.dur < 600 ? 0 : (s.split_minutes ?? 12)}">
        <div class="plan" id="bPlan"></div></div>
      <div class="row">
        <div class="field"><label>Original voices</label><select class="input" id="bBack">
          <option value="lines">Remove around the lines (fast)</option><option value="full">Remove everywhere (like the game, slow)</option>
          <option value="duck">Just turn them down during lines</option><option value="none">Keep them</option></select></div>
        <div class="field"><label>Video quality</label><select class="input" id="bQ">
          <option value="small">Small · 360p</option><option value="standard">Standard · 480p</option><option value="high">High · 720p</option></select></div></div>
      <label class="check" id="bForceRow" style="display:none"><input type="checkbox" id="bForce"><span id="bForceText"></span></label>
    </div>
    <div class="actions"><button class="btn ghost" id="bCancel">Cancel</button><button class="btn primary lg" id="bGo">${icon('build')}<span>Build</span></button></div>`, { wide: true });
  $('#bBack').value = s.backing || 'lines'; $('#bQ').value = s.quality || 'standard';
  const showIcon = custom => {
    $('#bIcon').src = src('projicon', { id: E.id, v: Date.now() });
    if (custom !== undefined) E.iconCustom = custom;
    $('#bIconAuto').style.display = E.iconCustom ? '' : 'none';
  };
  const setIcon = async body => {
    try { const r = await api('icon', { id: E.id, ...body }); if (r.ok) showIcon(r.custom); } catch (e) { failToast(e); }
  };
  showIcon(E.iconCustom);
  $('#bIconFrame').onclick = () => setIcon({ at: nowT() });
  $('#bIconFile').onclick = () => setIcon({});
  $('#bIconAuto').onclick = () => setIcon({ reset: true });
  let exists = [];
  const plan = async () => {
    const m = +$('#bMin').value;
    $('#bMinV').textContent = m ? `${m} min` : 'one pack';
    try {
      const r = await api('build/check', { id: E.id, title: $('#bTitle').value.trim(), split_minutes: m });
      exists = r.exists;
      $('#bPlan').innerHTML = r.packs.map(p => `<div class="p ${r.exists.includes(p.name) ? 'exists' : ''}"><b>${esc(p.name)}</b><span>${p.lines} lines</span><span>${fmtDur(p.seconds)}</span>${r.exists.includes(p.name) ? '<span style="color:var(--warn)">exists</span>' : ''}</div>`).join('');
      $('#bForceRow').style.display = exists.length ? '' : 'none';
      $('#bForceText').innerHTML = `Replace ${exists.length === 1 ? 'the existing pack' : `the ${exists.length} existing packs`} with the same name`;
    } catch (e) { $('#bPlan').innerHTML = `<div class="p"><b>${esc(e.message)}</b></div>`; }
  };
  let pt; const replan = () => { clearTimeout(pt); pt = setTimeout(plan, 200); };
  $('#bMin').addEventListener('input', replan); $('#bTitle').addEventListener('input', replan);
  plan();
  $('#bCancel').onclick = closeModal;
  $('#bGo').onclick = async () => {
    if (exists.length && !$('#bForce').checked) return toast('A pack with this title exists', 'bad');
    const body = { id: E.id, title: $('#bTitle').value.trim(), author: $('#bAuthor').value.trim(), pack_lang: $('#bLang').value,
      backing: $('#bBack').value, quality: $('#bQ').value, split_minutes: +$('#bMin').value, force: $('#bForce').checked };
    if (body.author !== s.author) api('settings', { author: body.author }).then(x => S.state.settings = x).catch(() => {});
    await saveNow();
    closeModal();
    try {
      const job = await api('build', body);
      watchJob(job, { heading: 'Building your pack', sub: `${E.lines.length} lines · ${fmtDur(E.dur)} of video`, onDone: buildDone });
    } catch (e) { failToast(e); }
  };
}
function buildDone(j) {
  const packs = j.result.packs || [];
  const b = openModal(`<div class="done-icon">${icon('check')}</div><h2>${packs.length > 1 ? `${packs.length} packs are ready` : 'Your pack is ready'}</h2>
    <p class="sub">Built in ${fmtDur(j.elapsed)}</p>
    <div class="plan">${packs.map(p => `<div class="p"><b>${esc(p)}</b></div>`).join('')}</div>
    <div class="actions"><button class="btn ghost left" id="dFolder">${icon('folder')}<span>Open packs folder</span></button>
      <button class="btn" id="dClose">Close</button>${S.state.game ? `<button class="btn primary" id="dGame">${icon('game')}<span>Start Dub Together</span></button>` : ''}</div>`);
  b.querySelector('#dFolder').onclick = () => api('open', { what: 'packs' }).catch(failToast);
  b.querySelector('#dClose').onclick = closeModal;
  const g = b.querySelector('#dGame'); if (g) g.onclick = () => { api('open', { what: 'game' }).catch(failToast); closeModal(); };
}

/* -------------------------------------------------------------------- boot */
setBtn('#btnNew', 'plus', 'New pack'); setBtn('#btnOpenProject', 'open', 'Open project…');
setBtn('#btnPacksFolder', 'folder', 'Open packs folder'); setBtn('#btnGame', 'game', 'Start Dub Together');
setBtn('#btnShortcut', 'shortcut', 'Create desktop shortcut');
$('#btnPacksFolder').onclick = () => api('open', { what: 'packs' }).catch(failToast);
setBtn('#btnPacksRefresh', 'refresh', 'Refresh');
$('#btnPacksRefresh').onclick = async () => {
  const b = $('#btnPacksRefresh'); b.disabled = true;
  S.packsSig = null; await renderPacks();
  b.disabled = false;
};
// pick up changes made outside DubForge (a new icon, a pack built or deleted)
const packsVisible = () => S.view === 'packs' && !document.hidden;
setInterval(() => { if (packsVisible()) renderPacks(true); }, 3000);
window.addEventListener('focus', () => { if (packsVisible()) renderPacks(true); });
document.addEventListener('visibilitychange', () => { if (packsVisible()) renderPacks(true); });
$('#btnGame').onclick = () => api('open', { what: 'game' }).catch(failToast);
setBtn('#btnPacksTop', 'folder', 'Packs folder');
$('#btnPacksTop').onclick = () => api('open', { what: 'packs' }).catch(failToast);

async function boot() {
  try { S.state = await api('state'); } catch (e) {
    document.body.innerHTML = `<div class="empty" style="padding-top:20vh"><div class="big">🔌</div><h2>DubForge isn't running</h2><p>Start it again with DubForge.exe.</p></div>`;
    return;
  }
  $('#ver').textContent = 'v' + S.state.version;
  await loadUiLang(S.state.settings.ui_lang);
  startI18n();
  $('#wizLang').innerHTML = '<option value="">Detect automatically</option>' +
    S.state.langs.filter(([c]) => c !== 'nn').map(([c]) => `<option value="${c}">${LANG_NAMES[c] || c}</option>`).join('');
  show('home');
  if (S.state.job && S.state.job.state === 'running') { S.job = S.state.job; pollJob(); updateJobUI(); }
  const ping = () => api('ping', {}).catch(() => {});
  ping(); setInterval(ping, 15000);
}
boot();
