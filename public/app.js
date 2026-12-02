/* Tag History – HKW3 · vanilla JS, no dependencies */
'use strict';
(() => {
const APP_VERSION = '1.0.0';
const PAGE = 30;
const PH = /LATER|TBD|XXX|_TEMP|_$|^ELIM:|¿/i;
const EXAMPLES = ['30MBJ10W0001', '10UBA17RO101W8001', 'W8001'];
const DISCIPLINES = ['Electrical', 'I&C', 'Process', 'Mechanical', 'Other'];

const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = s => String(s).replace(/[&<>"']/g, c => ESC[c]);
const norm = s => String(s).replace(/[\s\-_]/g, '').replace(/[a-z]/g, c => c.toUpperCase());
const normPass = s => String(s).replace(/[\s-]/g, '').toUpperCase();
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
const coarse = matchMedia('(pointer:coarse)').matches;
const ls = {
  get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode */ } },
  del(k) { try { localStorage.removeItem(k); } catch (e) { /* ignore */ } }
};

/* ---------------- data + index ---------------- */
let D = null, O = [], EX = new Map(), IDS = new Map(), TBL = {};
let curKey = null, curDigest = '', curBytes = null;
const S = { q: '', mode: 'smart', disc: '', table: '', shown: PAGE, res: null };

function buildIndex(data) {
  D = data; TBL = data.tables || {}; O = data.objects;
  EX = new Map(); IDS = new Map();
  for (let i = 0; i < O.length; i++) {
    const o = O[i], k = o.h.map(norm), info = TBL[o.t] || {};
    o.k = k; o.lk = k[k.length - 1]; o.j = '\u0001' + k.join('\u0001') + '\u0001';
    o.d = info.discipline || 'Other'; o.ty = info.type || o.t;
    IDS.set(o.id.toUpperCase(), i);
    const seen = new Set();
    for (const x of k) {
      if (seen.has(x)) continue;
      seen.add(x);
      const a = EX.get(x);
      if (a) a.push(i); else EX.set(x, [i]);
    }
  }
}

function search(raw, mode) {
  const qk = norm(raw);
  if (!qk) return null;
  const hits = [], inEx = new Set();
  for (const i of (EX.get(qk) || [])) {
    const o = O[i], pos = o.k.lastIndexOf(qk);
    hits.push({ i, g: o.lk === qk ? 0 : 1, back: o.k.length - 1 - pos });
    inEx.add(i);
  }
  const exactN = inEx.size;
  const idi = IDS.get(qk);
  if (idi !== undefined && !inEx.has(idi)) { hits.push({ i: idi, g: 0, back: 0, byId: true }); inEx.add(idi); }
  let capped = false, partial = 0;
  const wantPartial = mode === 'contains' || (mode === 'smart' && inEx.size < 5);
  if (wantPartial && qk.length >= 3) {
    for (let i = 0; i < O.length; i++) {
      if (inEx.has(i) || O[i].j.indexOf(qk) === -1) continue;
      if (partial >= 200) { capped = true; break; }
      hits.push({ i, g: 2, back: 0 }); partial++;
    }
  }
  hits.sort((a, b) => a.g - b.g || (a.g === 1 ? a.back - b.back : 0) ||
    cmp(O[a.i].t, O[b.i].t) || cmp(O[a.i].lk, O[b.i].lk));
  return { raw: raw.trim(), qk, mode, hits, exactN, partial, capped, short: wantPartial && qk.length < 3 };
}

/* ---------------- rendering ---------------- */
const latestOf = o => o.h[o.h.length - 1];

function markSub(tag, qk) {
  const map = []; let nk = '';
  for (let i = 0; i < tag.length; i++) {
    const c = tag[i];
    if (/[\s\-_]/.test(c)) continue;
    nk += (c >= 'a' && c <= 'z') ? c.toUpperCase() : c;
    map.push(i);
  }
  const p = nk.indexOf(qk);
  if (p < 0) return esc(tag);
  const s = map[p], e = map[p + qk.length - 1] + 1;
  return esc(tag.slice(0, s)) + '<mark>' + esc(tag.slice(s, e)) + '</mark>' + esc(tag.slice(e));
}

const idLink = i => {
  const o = O[i];
  return `<a href="?q=${encodeURIComponent(o.id)}" data-q="${esc(o.id)}">${esc(o.id)}</a> (now <span class="mono">${esc(latestOf(o))}</span>)`;
};
const linkIds = html => html.replace(/\b([A-Z]{3}\d{5})\b/g, (m) =>
  IDS.has(m) ? `<a href="?q=${m}" data-q="${m}">${m}</a>` : m);

function card(h, r) {
  const o = O[h.i], n = o.h.length, latest = latestOf(o), qk = r.qk;
  const badge = h.byId ? '<span class="b id">OBJECT ID</span>'
    : h.g === 0 ? '<span class="b cur">CURRENT NAME</span>'
    : h.g === 1 ? '<span class="b old">OLD NAME → renamed</span>'
    : '<span class="b part">PARTIAL MATCH</span>';
  const collapse = n > 5, hideBelow = n - 4;
  let li = collapse ? `<li class="x"><button type="button" class="exp" data-act="exp" data-n="${n}">Show all ${n} names</button></li>` : '';
  for (let p = 0; p < n; p++) {
    const t = o.h[p], k = o.k[p], ph = PH.test(t);
    const cls = ['s'];
    if (p === n - 1) cls.push('now');
    if (k === qk) cls.push('hit');
    if (ph) cls.push('ph');
    if (collapse && p < hideBelow) cls.push('hid');
    const lbl = p === n - 1 ? 'Now' : p === 0 ? 'First' : 'Prev ' + (n - 1 - p);
    const txt = (k !== qk && r.mode !== 'exact' && qk.length >= 3 && k.indexOf(qk) !== -1) ? markSub(t, qk) : esc(t);
    li += `<li class="${cls.join(' ')}"><span class="lbl">${lbl}</span><span class="tg">${txt}${ph ? '<em class="tmp">temp</em>' : ''}</span></li>`;
  }
  let warn = '';
  const others = h.g < 2 && !h.byId ? (EX.get(qk) || []).filter(i => i !== h.i) : [];
  if (others.length) {
    warn = `<div class="warn"><b>Same name also used by ${others.length} other object${others.length > 1 ? 's' : ''}:</b> ` +
      others.slice(0, 5).map(idLink).join(', ') + (others.length > 5 ? ' …' : '') + '</div>';
  } else if (o.w) {
    warn = `<div class="warn"><b>Name reuse:</b> ${linkIds(esc(o.w))}</div>`;
  }
  return `<article class="card">
<div class="lrow"><div class="latest">${esc(latest)}</div><button type="button" class="cp" data-copy="${esc(latest)}" aria-label="Copy latest tag ${esc(latest)}">Copy</button></div>
<div class="brow">${badge}<span class="meta">${esc(o.ty)} · ${esc(o.d)} · <span class="mono">${esc(o.id)}</span> · renamed ${n - 1}×</span></div>
<ol class="tl${collapse ? ' col' : ''}">${li}</ol>${warn}</article>`;
}

function renderFilters(r) {
  const side = $('#side');
  if (!r || r.hits.length < 2) { side.innerHTML = ''; return; }
  const dc = {}, tc = {};
  for (const h of r.hits) { const o = O[h.i]; dc[o.d] = (dc[o.d] || 0) + 1; tc[o.t] = (tc[o.t] || 0) + 1; }
  let html = `<div class="filters"><button type="button" class="chip${S.disc ? '' : ' on'}" data-d="">All<span>${r.hits.length}</span></button>`;
  for (const d of DISCIPLINES) if (dc[d]) html += `<button type="button" class="chip${S.disc === d ? ' on' : ''}" data-d="${esc(d)}">${esc(d)}<span>${dc[d]}</span></button>`;
  const tabs = Object.keys(tc).sort((a, b) => tc[b] - tc[a]);
  if (tabs.length > 1) {
    html += `<select class="tsel" id="tsel" aria-label="Filter by table"><option value="">All tables</option>` +
      tabs.map(t => `<option value="${esc(t)}"${S.table === t ? ' selected' : ''}>${esc((TBL[t] || {}).type || t)} (${tc[t]})</option>`).join('') + '</select>';
  }
  side.innerHTML = html + '</div>';
}

function renderEmpty() {
  const rec = ls.get('th_recent', []);
  let html = hintHTML();
  if (rec.length) {
    html += `<h3>Recent searches</h3><div class="chips">${rec.map(x => `<button type="button" class="chip" data-q="${esc(x)}">${esc(x)}</button>`).join('')}</div>
<button type="button" class="linkbtn" data-act="clear-recent">Clear recent</button>`;
  }
  html += `<h3>Try</h3><div class="chips">${EXAMPLES.map(x => `<button type="button" class="chip" data-q="${esc(x)}">${esc(x)}</button>`).join('')}</div>
<p class="howto">Type any tag – old or current. Case, spaces, “-” and “_” are ignored, so 10cbe01 w8001 = 10CBE01-W8001. The green tag on each card is the latest name.</p>`;
  $('#empty').innerHTML = html;
}

function render() {
  const r = S.res;
  const t0 = performance.now();
  $('#empty').hidden = !!r;
  if (!r) {
    $('#cards').innerHTML = ''; $('#status').textContent = ''; $('#summary').innerHTML = '';
    $('#more').hidden = true; renderFilters(null); renderEmpty(); return;
  }
  renderFilters(r);
  const list = r.hits.filter(h => (!S.disc || O[h.i].d === S.disc) && (!S.table || O[h.i].t === S.table));
  let st;
  if (!r.hits.length) {
    st = r.short ? 'Type at least 3 characters for a partial search.'
      : `No object found for “${r.qk}”.` + (r.mode === 'exact' ? ' Try Contains.' : '');
  } else {
    const exact = r.hits.length - r.partial;
    st = `${exact} exact match${exact === 1 ? '' : 'es'}` + (r.partial ? ` · ${r.capped ? '200+' : r.partial} partial${r.capped ? ' – type more' : ''}` : '') +
      (list.length !== r.hits.length ? ` · showing ${list.length} after filter` : '');
  }
  $('#status').textContent = st;
  // summary when the exact name belongs to several objects
  const ex = EX.get(r.qk) || [];
  if (ex.length > 1) {
    const cur = ex.filter(i => O[i].lk === r.qk), old = ex.filter(i => O[i].lk !== r.qk);
    const part = [];
    if (cur.length) part.push('current name of ' + cur.map(i => `<a href="?q=${O[i].id}" data-q="${O[i].id}">${O[i].id}</a>`).join(', '));
    if (old.length) part.push('old name of ' + old.slice(0, 6).map(i => `<a href="?q=${O[i].id}" data-q="${O[i].id}">${O[i].id}</a>`).join(', ') + (old.length > 6 ? ' …' : ''));
    $('#summary').innerHTML = `<div class="summary">⚠ <b>${esc(r.raw)}</b> → ${ex.length} objects: ${part.join('; ')}. Check which one you mean.</div>`;
  } else $('#summary').innerHTML = '';
  let html = '', divDone = false;
  const slice = list.slice(0, S.shown);
  slice.forEach((h, idx) => {
    if (h.g === 2 && !divDone) { if (idx > 0) html += '<div class="divider">Partial matches</div>'; divDone = true; }
    html += card(h, r);
  });
  $('#cards').innerHTML = html;
  $('#more').hidden = list.length <= S.shown;
  $('#more').textContent = `Show more (${list.length - S.shown} left)`;
  document.body.dataset.renderMs = (performance.now() - t0).toFixed(1);
}

/* ---------------- search flow ---------------- */
let tIn = 0, tRec = 0;
function run() {
  const v = $('#q').value;
  S.q = v; S.shown = PAGE; S.disc = ''; S.table = '';
  const t0 = performance.now();
  S.res = v.trim() ? search(v, S.mode) : null;
  document.body.dataset.searchMs = (performance.now() - t0).toFixed(1);
  render();
  $('#clear').hidden = !v;
  updateURL();
  clearTimeout(tRec);
  if (S.res && S.res.hits.length) tRec = setTimeout(() => addRecent(v), 1800);
}
function setQuery(v, mode) {
  if (mode) setMode(mode, false);
  $('#q').value = v; showTab('search'); run();
  if (!coarse) $('#q').focus();
  window.scrollTo(0, 0);
}
function setMode(m, rerun = true) {
  S.mode = m;
  $$('.modes button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === m)));
  if (rerun) run();
}
function updateURL() {
  try {
    const u = new URL(location.href);
    if (S.q.trim()) u.searchParams.set('q', S.q.trim()); else u.searchParams.delete('q');
    if (S.mode !== 'smart') u.searchParams.set('m', S.mode); else u.searchParams.delete('m');
    history.replaceState(null, '', u.pathname + u.search);
  } catch (e) { /* file:// */ }
}
function addRecent(v) {
  v = v.trim(); if (!v) return;
  const k = norm(v);
  const a = ls.get('th_recent', []).filter(x => norm(x) !== k);
  a.unshift(v); ls.set('th_recent', a.slice(0, 10));
}

/* ---------------- copy / toast ---------------- */
let tToast = 0;
function toast(msg, action) {
  const el = $('#toast');
  el.innerHTML = esc(msg) + (action ? `<button type="button">${esc(action.label)}</button>` : '');
  if (action) el.querySelector('button').onclick = action.fn;
  el.classList.add('on'); clearTimeout(tToast);
  tToast = setTimeout(() => el.classList.remove('on'), action ? 8000 : 1800);
}
async function copy(text) {
  try { await navigator.clipboard.writeText(text); }
  catch (e) {
    const ta = document.createElement('textarea'); ta.value = text; ta.setAttribute('readonly', '');
    ta.style.position = 'fixed'; ta.style.opacity = '0'; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } catch (e2) { /* ignore */ } ta.remove();
  }
  if (navigator.vibrate) try { navigator.vibrate(10); } catch (e) { /* ignore */ }
  toast('Copied ' + text);
}

/* ---------------- tabs ---------------- */
function showTab(name) {
  $$('.view').forEach(v => v.classList.toggle('on', v.id === 'v-' + name));
  $$('[data-tab]').forEach(b => { if (b.dataset.tab === name) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current'); });
  $('#searchwrap').hidden = name !== 'search';
  if (name === 'info') renderInfo();
  if (name === 'bulk' && !coarse) $('#bulkIn').focus();
}

/* ---------------- bulk ---------------- */
let bulkRows = [], tBulk = 0;
function runBulk() {
  const lines = $('#bulkIn').value.split(/\r?\n/).map(s => s.trim()).filter(Boolean).slice(0, 3000);
  bulkRows = lines.map(line => {
    const k = norm(line), ex = EX.get(k) || [];
    let i = ex.find(j => O[j].lk === k), st;
    if (i !== undefined) st = 'Already latest';
    else if (ex.length) { i = ex[0]; st = 'Old → renamed'; }
    else if (IDS.has(k)) { i = IDS.get(k); st = 'Object ID'; }
    else st = 'Not found';
    const o = i !== undefined ? O[i] : null;
    return { input: line, latest: o ? latestOf(o) : '', status: st, id: o ? o.id : '', table: o ? o.t : '',
      amb: ex.length > 1 ? `Yes (${ex.length} objects)` : '' };
  });
  const c = { old: 0, ok: 0, nf: 0, amb: 0 };
  for (const r of bulkRows) { if (r.status === 'Old → renamed') c.old++; else if (r.status === 'Not found') c.nf++; else c.ok++; if (r.amb) c.amb++; }
  $('#bulkSum').textContent = bulkRows.length ? `${bulkRows.length} lines · ${c.old} renamed · ${c.ok} already latest · ${c.nf} not found` + (c.amb ? ` · ${c.amb} ambiguous` : '') : '';
  const cls = s => s === 'Old → renamed' ? 'st-old' : s === 'Not found' ? 'st-nf' : 'st-ok';
  const show = bulkRows.slice(0, 500);
  $('#bulkOut').innerHTML = bulkRows.length ? `<table class="btable"><thead><tr><th>Input</th><th>Latest tag</th><th>Status</th><th>Object</th><th>Table</th><th>Ambiguous</th></tr></thead><tbody>` +
    show.map(r => `<tr><td class="m" data-l="Input">${esc(r.input)}</td><td class="m lt" data-l="Latest">${esc(r.latest || '–')}</td><td class="${cls(r.status)}" data-l="Status">${esc(r.status)}</td><td class="m" data-l="Object">${esc(r.id || '–')}</td><td data-l="Table">${esc(r.table || '–')}</td><td class="${r.amb ? 'amb' : ''}" data-l="Ambiguous">${esc(r.amb || '–')}</td></tr>`).join('') +
    '</tbody></table>' + (bulkRows.length > 500 ? `<p class="status">Showing first 500 of ${bulkRows.length} – Copy/Download include all.</p>` : '') : '';
  const has = bulkRows.length > 0;
  $('#bulkCopy').disabled = $('#bulkCsv').disabled = $('#bulkShare').disabled = !has;
}
const HEAD = ['Input', 'Latest tag', 'Status', 'Object Id', 'Table', 'Ambiguous'];
const rowVals = r => [r.input, r.latest, r.status, r.id, r.table, r.amb];
const tsv = () => [HEAD, ...bulkRows.map(rowVals)].map(a => a.join('\t')).join('\n');

/* ---------------- info ---------------- */
let infoDone = false;
function renderInfo() {
  if (!D || infoDone) return;
  infoDone = true;
  const byT = {}, dist = {};
  let versions = 0;
  for (const o of O) { byT[o.t] = (byT[o.t] || 0) + 1; const r = o.h.length - 1; dist[r] = (dist[r] || 0) + 1; versions += o.h.length; }
  const ts = Object.keys(byT).sort((a, b) => byT[b] - byT[a]);
  const top = ts.slice(0, 10), rest = ts.slice(10).reduce((s, t) => s + byT[t], 0);
  const mx = byT[ts[0]];
  const bars = (rows, max) => `<div class="bars">${rows.map(([l, n]) => `<span class="bl">${esc(l)}</span><span class="bt"><i style="width:${Math.max(1, Math.round(n / max * 100))}%"></i></span><span class="bn">${n.toLocaleString('en')}</span>`).join('')}</div>`;
  const tRows = top.map(t => [(TBL[t] || {}).type || t, byT[t]]); if (rest) tRows.push([`Other (${ts.length - 10} tables)`, rest]);
  const dk = Object.keys(dist).map(Number).sort((a, b) => a - b), dmax = Math.max(...dk.map(k => dist[k]));
  const iOS = isIOS();
  $('#v-info').innerHTML = `<h2>Info</h2>
<div class="infobox"><dl class="kv">
<dt>Data date</dt><dd>${esc(D.generated)}</dd><dt>Source</dt><dd>${esc(D.source)}</dd>
<dt>Objects</dt><dd>${O.length.toLocaleString('en')} in ${ts.length} DB tables</dd><dt>Tag versions</dt><dd>${versions.toLocaleString('en')}</dd>
<dt>App</dt><dd>v${APP_VERSION}</dd></dl>
<div class="row"><button type="button" class="btn" data-act="update">Check for data update</button></div></div>
<div class="infobox"><h3>How search works</h3><ul>
<li>Upper/lower case, spaces, “-” and “_” are ignored: <span class="mono">10cbe01 w8001</span> = <span class="mono">10CBE01-W8001</span>.</li>
<li><b>Smart</b>: exact matches first, partial matches added when there are few. <b>Exact</b>: whole tag only. <b>Contains</b>: any part (min. 3 characters).</li>
<li>The green tag is the <b>latest name</b> in the engineering database. Yellow = the name you searched.</li>
<li>A red box means the same name belonged to more than one object – check which one is meant before acting on a label.</li>
<li>Object ID (e.g. ECA00683) is the permanent DB identity and never changes; you can search for it too.</li></ul></div>
<div class="infobox"><h3>Objects per table</h3>${bars(tRows, mx)}</div>
<div class="infobox"><h3>How often objects were renamed</h3>${bars(dk.map(k => [k + '×', dist[k]]), dmax)}</div>
<div class="infobox"><h3>Install on your phone (works offline)</h3><ul>
<li><b>iPhone (Safari)</b>: Share button → “Add to Home Screen”.</li>
<li><b>Android (Chrome)</b>: menu ⋮ → “Install app” / “Add to Home screen”.</li></ul>
<p>After the first start it works without signal – handy in cable cellars.</p>${iOS ? '' : '<div class="row"><button type="button" class="btn" data-act="install" ' + (deferredInstall ? '' : 'hidden') + '>Install app</button></div>'}</div>
<div class="infobox"><h3>This device</h3><p>The passcode is remembered on this device. Lock it if the phone is shared.</p>
<div class="row"><button type="button" class="btn" data-act="lock">Lock this device</button></div></div>`;
}

/* ---------------- install hint ---------------- */
let deferredInstall = null;
const isIOS = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const standalone = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
function hintHTML() {
  if (!coarse || standalone() || ls.get('th_hint_off', false)) return '';
  const how = isIOS() ? 'Tap Share, then “Add to Home Screen”.'
    : deferredInstall ? '<button type="button" class="btn primary" data-act="install">Install app</button>'
    : 'Browser menu ⋮ → “Install app”.';
  return `<div class="hint"><b>Add to Home Screen for offline use</b>${how}<button type="button" class="x" data-act="hint-off" aria-label="Dismiss">×</button></div>`;
}
addEventListener('beforeinstallprompt', e => { e.preventDefault(); deferredInstall = e; if (!S.res) renderEmpty(); });

/* ---------------- crypto + storage ---------------- */
function idb() {
  return new Promise((res, rej) => {
    const r = indexedDB.open('taghist', 1);
    r.onupgradeneeded = () => r.result.createObjectStore('kv');
    r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error);
  });
}
async function kv(op, k, v) {
  const db = await idb();
  return new Promise((res, rej) => {
    const st = db.transaction('kv', op === 'get' ? 'readonly' : 'readwrite').objectStore('kv');
    const rq = op === 'get' ? st.get(k) : op === 'del' ? st.delete(k) : st.put(v, k);
    rq.onsuccess = () => res(rq.result); rq.onerror = () => rej(rq.error);
  });
}
const kvGet = k => kv('get', k).catch(() => undefined);
const kvSet = (k, v) => kv('put', k, v).catch(() => false);
const kvDel = k => kv('del', k).catch(() => false);
const hex = b => Array.from(b, x => x.toString(16).padStart(2, '0')).join('');

function parseHdr(b) {
  if (b.length < 40 || String.fromCharCode(b[0], b[1], b[2], b[3]) !== 'THS1') throw new Error('Bad data file');
  const iter = new DataView(b.buffer, b.byteOffset + 4, 4).getUint32(0);
  return { iter, salt: b.slice(8, 24), iv: b.slice(24, 36), ct: b.slice(36) };
}
async function deriveKey(pass, hdr) {
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(normPass(pass)), 'PBKDF2', false, ['deriveKey']);
  return crypto.subtle.deriveKey({ name: 'PBKDF2', salt: hdr.salt, iterations: hdr.iter, hash: 'SHA-256' },
    base, { name: 'AES-GCM', length: 256 }, false, ['decrypt']);
}
async function decrypt(key, bytes) {
  const hdr = parseHdr(bytes);
  const pt = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: hdr.iv }, key, hdr.ct);
  const stream = new Blob([pt]).stream().pipeThrough(new DecompressionStream('gzip'));
  return JSON.parse(await new Response(stream).text());
}
async function digest(bytes) { return hex(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))); }
async function fetchBytes(opts) {
  const r = await fetch('data.bin', opts);
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return new Uint8Array(await r.arrayBuffer());
}

/* ---------------- boot ---------------- */
async function boot() {
  if (!window.crypto || !crypto.subtle || typeof DecompressionStream === 'undefined') {
    return fatal('This browser is too old. Please update iOS / Chrome.');
  }
  const NO_DATA = 'No connection and no saved data yet. Open the app once with internet.';
  const bytesP = fetchBytes().then(b => { cacheData(b); return b; }).catch(() => kvGet('bytes'));
  const saved = await kvGet('key');
  const p = ls.get('th_pc', null); // fallback for browsers that cannot store CryptoKey
  if (!saved && !p) {                // first visit: show passcode screen while data downloads
    showLock(bytesP);
    if (!(await bytesP)) { $('#lockMsg').textContent = NO_DATA; }
    return;
  }
  const bytes = await bytesP;
  if (!bytes) return fatal(NO_DATA);
  const hdr = parseHdr(bytes);
  if (saved && saved.salt === hex(hdr.salt) && saved.key) {
    try { const data = await decrypt(saved.key, bytes); curKey = saved.key; return ready(data, bytes); } catch (e) { /* wrong/changed passcode */ }
  }
  if (p) {
    try { const key = await deriveKey(p, hdr); const data = await decrypt(key, bytes); curKey = key; return ready(data, bytes); } catch (e) { ls.del('th_pc'); }
  }
  showLock(Promise.resolve(bytes));
}
function cacheData(b) {
  // first visit: no service worker yet, so store the downloaded file for offline use ourselves
  if (!('caches' in window) || (navigator.serviceWorker && navigator.serviceWorker.controller)) return;
  caches.open('th-data').then(c => c.put('data.bin', new Response(b, { headers: { 'Content-Type': 'application/octet-stream' } }))).catch(() => {});
}
function fatal(msg) {
  $('#cards').innerHTML = `<p class="fatal">${esc(msg)}</p>`;
  $('#q').placeholder = 'Unavailable';
}
function showLock(bytesP) {
  $('#lock').hidden = false;
  const pass = $('#pass');
  setTimeout(() => pass.focus(), 50);
  $('#lockForm').onsubmit = async e => {
    e.preventDefault();
    const v = pass.value;
    if (normPass(v).length < 4) { $('#lockMsg').textContent = 'Enter the passcode.'; return; }
    $('#unlock').disabled = true; $('#lockMsg').textContent = ''; $('#unlock').textContent = 'Unlocking…';
    const bytes = await bytesP;
    if (!bytes) {
      $('#lockMsg').textContent = 'No data downloaded – check the connection and reload.';
      $('#unlock').disabled = false; $('#unlock').textContent = 'Unlock'; return;
    }
    try {
      const hdr = parseHdr(bytes);
      const key = await deriveKey(v, hdr);
      const data = await decrypt(key, bytes);
      curKey = key;
      const ok = await kvSet('key', { key, salt: hex(hdr.salt) });
      if (ok === false) ls.set('th_pc', normPass(v));
      $('#lock').hidden = true; pass.value = '';
      ready(data, bytes);
    } catch (err) {
      $('#lockMsg').textContent = 'Wrong passcode – try again.';
      pass.select();
    } finally { $('#unlock').disabled = false; $('#unlock').textContent = 'Unlock'; }
  };
}
async function ready(data, bytes) {
  buildIndex(data);
  curBytes = bytes; curDigest = await digest(bytes);
  kvSet('bytes', bytes);
  $('#dsdate').innerHTML = `Data ${esc(data.generated)}<br>${O.length.toLocaleString('en')} objects`;
  const q = $('#q'); q.disabled = false; q.placeholder = 'Type a tag – old or current';
  const u = new URLSearchParams(location.search);
  if (u.get('m') && ['exact', 'contains', 'smart'].includes(u.get('m'))) setMode(u.get('m'), false);
  if (u.get('q')) { q.value = u.get('q'); }
  run();
  if (!coarse) q.focus();
  infoDone = false;
  setTimeout(registerSW, 1500);          // after first paint: don't compete for bandwidth on first visit
  setTimeout(() => checkUpdate(false), 2500);
}
async function checkUpdate(manual) {
  if (!curKey) return;
  if (!manual) {
    const last = ls.get('th_upd', 0);
    if (Date.now() - last < 10 * 60 * 1000) return;
  }
  if (!navigator.onLine) { if (manual) toast('Offline – using saved data'); return; }
  ls.set('th_upd', Date.now());
  try {
    const b = await fetchBytes({ cache: 'no-store' });
    const d = await digest(b);
    if (d === curDigest) { if (manual) toast('Data is up to date'); return; }
    let data;
    try { data = await decrypt(curKey, b); }
    catch (e) { await kvDel('key'); ls.del('th_pc'); toast('New data needs the new passcode'); return showLock(Promise.resolve(b)); }
    const q = $('#q').value;
    buildIndex(data); curBytes = b; curDigest = d; kvSet('bytes', b); infoDone = false;
    $('#dsdate').innerHTML = `Data ${esc(data.generated)}<br>${O.length.toLocaleString('en')} objects`;
    $('#q').value = q; run();
    if ($('#v-info').classList.contains('on')) renderInfo();
    toast('Data updated to ' + data.generated);
  } catch (e) { if (manual) toast('Update check failed – offline?'); }
}

/* ---------------- events ---------------- */
function wire() {
  const q = $('#q');
  q.addEventListener('input', () => { $('#clear').hidden = !q.value; clearTimeout(tIn); tIn = setTimeout(run, 90); });
  q.addEventListener('keydown', e => {
    if (e.key === 'Escape') { q.value = ''; run(); }
    else if (e.key === 'Enter') {
      e.preventDefault(); clearTimeout(tIn); run(); addRecent(q.value);
      if (coarse) q.blur();
      else if (S.res && S.res.hits.length) copy(latestOf(O[S.res.hits[0].i]));
    }
  });
  $('#clear').addEventListener('click', () => { q.value = ''; run(); q.focus(); });
  $$('.modes button').forEach(b => b.addEventListener('click', () => setMode(b.dataset.mode)));
  $$('[data-tab]').forEach(b => b.addEventListener('click', () => showTab(b.dataset.tab)));
  $('#more').addEventListener('click', () => { S.shown += PAGE; render(); });

  document.addEventListener('click', e => {
    const t = e.target.closest('button,a');
    if (!t) return;
    if (t.dataset.copy) { copy(t.dataset.copy); addRecent(q.value); return; }
    if (t.dataset.q !== undefined && (t.tagName === 'A' || t.classList.contains('chip'))) { e.preventDefault(); setQuery(t.dataset.q); return; }
    if (t.dataset.d !== undefined) { S.disc = t.dataset.d; S.shown = PAGE; render(); return; }
    const act = t.dataset.act;
    if (act === 'exp') {
      const c = t.closest('.card'); const on = c.classList.toggle('exp-on');
      t.textContent = on ? 'Show fewer' : `Show all ${t.dataset.n} names`;
    } else if (act === 'clear-recent') { ls.del('th_recent'); renderEmpty(); }
    else if (act === 'hint-off') { ls.set('th_hint_off', true); renderEmpty(); }
    else if (act === 'install' && deferredInstall) { deferredInstall.prompt(); deferredInstall = null; renderEmpty(); }
    else if (act === 'update') checkUpdate(true);
    else if (act === 'lock') { kvDel('key').then(() => { ls.del('th_pc'); location.reload(); }); }
  });
  document.addEventListener('change', e => {
    if (e.target.id === 'tsel') { S.table = e.target.value; S.shown = PAGE; render(); }
  });
  document.addEventListener('keydown', e => {
    if (e.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); showTab('search'); q.focus(); q.select(); }
  });
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') checkUpdate(false); });

  const bi = $('#bulkIn');
  bi.addEventListener('input', () => { clearTimeout(tBulk); tBulk = setTimeout(runBulk, 200); });
  $('#bulkClear').addEventListener('click', () => { bi.value = ''; runBulk(); });
  $('#bulkCopy').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(tsv()); toast(`Copied ${bulkRows.length} rows – paste into Excel`); }
    catch (e) { toast('Copy failed'); }
  });
  $('#bulkCsv').addEventListener('click', () => {
    const q2 = s => '"' + String(s).replace(/"/g, '""') + '"';
    const csv = '﻿' + [HEAD, ...bulkRows.map(rowVals)].map(a => a.map(q2).join(';')).join('\r\n');
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a'); a.href = url; a.download = `tag-convert-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000);
  });
  if (navigator.share) {
    $('#bulkShare').hidden = false;
    $('#bulkShare').addEventListener('click', () => navigator.share({ title: 'Tag conversion', text: tsv() }).catch(() => {}));
  }
}

/* ---------------- service worker ---------------- */
let swDone = false;
function registerSW() {
  if (swDone || !('serviceWorker' in navigator) || !/^https:|^http:\/\/(localhost|127\.0\.0\.1)/.test(location.href)) return;
  swDone = true;
  const hadController = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.register('sw.js').catch(() => {});
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (hadController) toast('App updated', { label: 'Reload', fn: () => location.reload() });
  });
}

wire();
renderEmpty();
if (navigator.serviceWorker && navigator.serviceWorker.controller) registerSW(); // returning visit: check for app update
boot();
})();
