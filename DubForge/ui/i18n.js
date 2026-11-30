'use strict';
/* DubForge in other languages. ui/lang/<code>.json maps each English text to its
   translation ("{0}" stands for a number or name filled in at runtime). Every
   text DubForge shows is translated as it appears on screen; what people typed
   or what comes from their videos (captions, character names, titles) never is.
   A missing translation simply stays English. */
const UI_LANGS = [['en', 'English'], ['ru', 'Русский'], ['de', 'Deutsch'], ['es', 'Español'],
  ['fr', 'Français'], ['it', 'Italiano'], ['pt-BR', 'Português (Brasil)']];
const I18N = { lang: 'en', exact: new Map(), pats: [], misses: new Set(), collect: false };

// user content: never translated
const I18N_SKIP = '.tx:not(.blank), #vsub, .cc-samples, .who:not(.empty), .card .title, .joblog, .plan b, [data-raw]';

function uiLangFor(pref) {
  if (pref && UI_LANGS.some(l => l[0] === pref)) return pref;
  const n = (navigator.language || 'en').toLowerCase();
  if (n.startsWith('pt')) return 'pt-BR';
  return UI_LANGS.some(l => l[0] === n.slice(0, 2)) ? n.slice(0, 2) : 'en';
}

async function loadUiLang(pref) {
  const code = uiLangFor(pref);
  I18N.lang = code; I18N.exact = new Map(); I18N.pats = [];
  document.documentElement.lang = code;
  if (code === 'en') return;
  let dict = {};
  try { dict = await (await fetch(`lang/${code}.json`, { cache: 'no-store' })).json(); } catch (e) { return; }
  for (const [en, tr] of Object.entries(dict)) {
    if (!tr || en.startsWith('//')) continue;
    if (/\{\d\}/.test(en)) {
      const re = new RegExp('^' + en.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\{(\d)\}/g, '(?<g$1>.+?)') + '$');
      I18N.pats.push([re, tr, en.length]);
    } else I18N.exact.set(en, tr);
  }
  I18N.pats.sort((a, b) => b[2] - a[2]);   // the most specific pattern wins
}

// translate one text; keeps the spaces around it
function T(s) {
  if (I18N.lang === 'en' || !s) return s;
  const m = /^(\s*)([\s\S]*?)(\s*)$/.exec(s), core = m[2];
  if (!core) return s;
  let out = I18N.exact.get(core);
  if (out === undefined) {
    for (const [re, tr] of I18N.pats) {
      const p = re.exec(core);
      if (p) { out = tr.replace(/\{(\d)\}/g, (_, i) => T(p.groups['g' + i] ?? '')); break; }
    }
  }
  if (out === undefined) {
    if (I18N.collect && /[A-Za-z]{2}/.test(core) && !/^[\d\s:.,·%–—()+-]+$/.test(core)) I18N.misses.add(core);
    return s;
  }
  return m[1] + out + m[3];
}

function i18nNode(n) {
  if (I18N.lang === 'en') return;
  if (n.nodeType === 3) {
    const p = n.parentElement;
    if (!p || p.closest(I18N_SKIP) || p.closest('script, style, textarea')) return;
    const t = T(n.data); if (t !== n.data) n.data = t;
    return;
  }
  if (n.nodeType !== 1 || n.closest(I18N_SKIP)) return;
  for (const a of ['title', 'placeholder', 'aria-label']) {
    if (n.hasAttribute(a)) { const v = n.getAttribute(a), t = T(v); if (t !== v) n.setAttribute(a, t); }
  }
  const w = document.createTreeWalker(n, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  for (let c = w.nextNode(); c; c = w.nextNode()) {
    if (c.nodeType === 1 && c.closest(I18N_SKIP)) continue;
    if (c.nodeType === 3) i18nNode(c);
    else for (const a of ['title', 'placeholder', 'aria-label']) {
      if (c.hasAttribute(a)) { const v = c.getAttribute(a), t = T(v); if (t !== v) c.setAttribute(a, t); }
    }
  }
}

const i18nWatch = new MutationObserver(list => {
  for (const r of list) {
    if (r.type === 'characterData') i18nNode(r.target);
    else if (r.type === 'attributes') i18nNode(r.target);
    else r.addedNodes.forEach(i18nNode);
  }
});
function startI18n() {
  i18nNode(document.body);
  i18nWatch.observe(document.body, { subtree: true, childList: true, characterData: true,
    attributes: true, attributeFilter: ['title', 'placeholder', 'aria-label'] });
}
