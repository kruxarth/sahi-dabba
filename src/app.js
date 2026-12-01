import { ITEMS, STREAMS, STREAM_ORDER, spoken } from './items.js';
import { LANGS, t as tr } from './i18n.js';
import { search } from './search.js';
import * as store from './store.js';
import * as ai from './classifier.js';
import { icon, binSvg } from './icons.js';

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const BY_ID = Object.fromEntries(ITEMS.map((i) => [i.id, i]));
const SAMPLES = ['milk_pouch', 'banana_peel', 'battery', 'tetra_pak', 'cfl', 'flowers', 'chips_packet', 'medicines'];

let lang = store.get('lang') || (navigator.language?.startsWith('mr') ? 'mr' : navigator.language?.startsWith('hi') ? 'hi' : 'en');
const t = (k, v) => tr(lang, k, v);
const L = (o) => o[lang] || o.en;
let stream = null; // MediaStream
let audit = null; // { s, picks: [{id, s}] }
let liveTimer = 0, busy = false, lastResult = null, voiceIndex = null;

// ---------------------------------------------------------------- text and language
function paint() {
  document.documentElement.lang = lang;
  $$('[data-t]').forEach((el) => { el.textContent = t(el.dataset.t); });
  $$('[data-ph]').forEach((el) => { el.placeholder = t(el.dataset.ph); });
  $$('.langs button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.lang === lang)));
  renderGuide(); renderBins(); renderSearch();
  if (lastResult) openResult(lastResult, true);
  const m = ai.info();
  if (m) {
    $('#setup-body').textContent = t('setupBody', { mb: m.mb || 89 });
    $('#acc').textContent = t('accuracy', { stream: Math.round(m.eval.stream * 100) });
  }
}

function setLang(l) { lang = l; store.set('lang', l); paint(); }

// ---------------------------------------------------------------- tabs
function show(view) {
  $$('.view').forEach((v) => { v.hidden = v.id !== `view-${view}`; });
  $$('.tabs button').forEach((b) => b.setAttribute('aria-current', b.dataset.view === view ? 'page' : 'false'));
  if (view !== 'scan') stopLive();
  else if (stream) startLive();
  window.scrollTo({ top: 0 });
}

// ---------------------------------------------------------------- the AI model
async function ensureModel() {
  if (ai.ready()) return true;
  const card = $('#setup'), bar = $('#setup-bar'), msg = $('#setup-msg');
  card.hidden = false; card.classList.add('busy');
  try {
    await ai.load((f) => {
      bar.style.setProperty('--p', f);
      msg.textContent = f < 1 ? t('loading', { pct: Math.round(f * 100) }) : t('warming');
    });
    card.hidden = true;
    document.body.classList.add('model-ready');
    return true;
  } catch (e) {
    console.error(e);
    msg.textContent = String(e.message || e);
    card.classList.remove('busy');
    return false;
  }
}

async function modelCached() {
  try {
    const c = await caches.open('transformers-cache');
    return (await c.keys()).some((r) => r.url.includes('vision_model'));
  } catch { return false; }
}

// ---------------------------------------------------------------- camera and photos
const video = () => $('#finder video');
const still = () => $('#finder img');

async function startCamera() {
  if (!navigator.mediaDevices?.getUserMedia) { finderMsg(t('camOff')); return; }
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 960 } }, audio: false });
    const v = video();
    v.srcObject = stream; await v.play();
    still().hidden = true; v.hidden = false;
    $('#finder').classList.add('on');
    finderMsg(t('point'));
    if (await ensureModel()) startLive();
  } catch (e) {
    finderMsg(e.name === 'NotAllowedError' ? t('camDenied') : t('camOff'));
  }
}

function finderMsg(s) { $('#finder-msg').textContent = s; }

// The centre square of whatever is showing, as a canvas the model can read.
function grab() {
  const v = video(), img = still();
  const src = !img.hidden ? img : v;
  const w = src.videoWidth || src.naturalWidth, h = src.videoHeight || src.naturalHeight;
  if (!w || !h) return null;
  const side = Math.min(w, h), c = $('#grab');
  c.width = c.height = 448;
  c.getContext('2d', { willReadFrequently: true }).drawImage(src, (w - side) / 2, (h - side) / 2, side, side, 0, 0, 448, 448);
  return c;
}

async function scanNow(via = 'scan') {
  if (busy) return;
  if (!(await ensureModel())) return;
  const c = grab();
  if (!c) { if (!stream) startCamera(); return; }
  busy = true; $('#finder').classList.add('thinking'); finderMsg(t('looking'));
  try {
    const r = await ai.classify(c);
    const d = ai.decide(r);
    openResult({ ...d, via, ms: r.ms, top: r.items.slice(0, 4) });
  } finally {
    busy = false; $('#finder').classList.remove('thinking'); finderMsg(t('point'));
  }
}

function showStill(url) {
  const img = still();
  img.onload = () => { video().hidden = true; img.hidden = false; $('#finder').classList.add('on'); scanNow('photo'); };
  img.src = url;
  stopLive();
}

// Continuous scanning shows the current guess on the viewfinder without opening the card.
function startLive() {
  stopLive();
  if (!store.get('auto') || !ai.ready() || !stream) return;
  const tick = async () => {
    if (!busy && $('#sheet').hidden && !video().hidden) {
      busy = true;
      try {
        const c = grab();
        if (c) {
          const r = await ai.classify(c);
          const d = ai.decide(r);
          const chip = $('#live');
          if (d.mode === 'sure' || d.mode === 'probably') {
            const s = STREAMS[d.stream];
            chip.hidden = false;
            chip.style.setProperty('--c', s.colour);
            chip.innerHTML = `${icon(s.icon)}<b>${d.item ? L(BY_ID[d.item].name) : t('probably', { stream: L(s.name) })}</b><span>${L(s.bin)}</span>`;
            chip.onclick = () => openResult({ ...d, via: 'scan', ms: r.ms, top: r.items.slice(0, 4) });
          } else chip.hidden = true;
        }
      } finally { busy = false; }
    }
    liveTimer = setTimeout(tick, 900);
  };
  liveTimer = setTimeout(tick, 400);
}
function stopLive() { clearTimeout(liveTimer); liveTimer = 0; const c = $('#live'); if (c) c.hidden = true; }

// ---------------------------------------------------------------- the answer card
function openResult(res, repaint = false) {
  lastResult = res;
  const sheet = $('#sheet');
  const item = res.item ? BY_ID[res.item] : null;
  const s = res.stream ? STREAMS[res.stream] : null;
  sheet.style.setProperty('--c', s ? s.colour : '#495057');
  sheet.style.setProperty('--soft', s ? s.soft : '#f1f3f5');
  const chips = (ids, label, always = false) => ids?.length || always ? `<p class="alts-label">${label}</p><div class="chips">${(ids || []).map((id) => `<button class="chip" data-pick="${id}" style="--c:${STREAMS[BY_ID[id].s].colour}">${L(BY_ID[id].name)}</button>`).join('')}<button class="chip ghost" data-act="search" aria-label="${t('searchPh')}">${icon('search')}</button></div>` : '';
  let body = '';
  if (res.mode === 'none') {
    body = `<div class="ans plain"><p class="big">${t('noItem')}</p></div>${chips(res.alts, t('whichOne'))}`;
  } else if (res.mode === 'unsure') {
    body = `<div class="ans plain"><p class="big">${t('unsure')}</p></div>${chips(res.alts, '')}`;
  } else {
    const head = `<div class="ans">
        <div class="bin">${binSvg(s.colour)}</div>
        <div class="ans-text">
          <p class="stream">${res.mode === 'probably' ? t('probably', { stream: L(s.name) }) : L(s.name)}</p>
          <p class="binname">${L(s.bin)}${lang !== 'en' ? ` <small>${s.bin.en} · ${s.name.en}</small>` : ''}</p>
        </div>
      </div>`;
    if (item) {
      const tags = [item.r ? t('recyclable') : '', item.e ? t('ewaste') : ''].filter(Boolean).map((x) => `<span class="tag">${x}</span>`).join('');
      const conf = res.via === 'scan' || res.via === 'photo' ? `<span class="conf">${t('sure', { pct: Math.min(99, Math.round(res.p * 100)) })}</span>` : '';
      body = `${head}
        <div class="what"><h2>${L(item.name)}</h2>${conf}</div>
        <p class="prep">${L(item.prep)}</p>
        ${tags ? `<div class="tags">${tags}</div>` : ''}
        <div class="row">
          <button class="btn" data-act="speak">${icon('speaker')}<span>${t('listen')}</span></button>
          <button class="btn solid" data-act="sorted">${icon('check')}<span>${audit ? t('auditAdd') : t('sorted')}</span></button>
        </div>
        ${res.via === 'scan' || res.via === 'photo' ? chips(res.alts, t('notThis'), true) : ''}
        <details class="why"><summary>${t('why')}</summary><p>${L(s.what)}</p><p class="law">“${s.law}”<br><span>${t('law')}</span></p></details>`;
    } else {
      body = `${head}<p class="prep">${L(s.what)}</p>${chips(res.alts, t('whichOne'))}`;
    }
  }
  $('#sheet-body').innerHTML = body;
  sheet.hidden = false;
  requestAnimationFrame(() => sheet.classList.add('open'));
  stopLive();
  if (!repaint && item && store.get('voice') && res.via !== 'guide') speak(item.id);
}

function closeResult() {
  const sheet = $('#sheet');
  sheet.classList.remove('open');
  lastResult = null;
  setTimeout(() => { sheet.hidden = true; }, 200);
  speechSynthesis?.cancel?.(); audioEl?.pause();
  if (stream && !$('#view-scan').hidden) { still().hidden = true; video().hidden = false; startLive(); }
}

function pick(id, via) {
  const it = BY_ID[id];
  openResult({ mode: 'sure', item: id, stream: it.s, p: 1, via, alts: [] });
}

// ---------------------------------------------------------------- voice
let audioEl = null;
async function speak(id) {
  const it = BY_ID[id];
  speechSynthesis?.cancel?.(); audioEl?.pause();
  try {
    voiceIndex ||= await fetch('assets/voice/index.json').then((r) => (r.ok ? r.json() : {})).catch(() => ({}));
    // index.json maps each clip to a hash of its file, so a re-recorded clip gets a new URL past every cache.
    const clips = voiceIndex[lang];
    const v = Array.isArray(clips) ? (clips.includes(id) && '1') : clips?.[id];
    if (v) { audioEl = new Audio(`assets/voice/${lang}/${id}.mp3?v=${v}`); await audioEl.play(); return; }
  } catch { /* no clips: fall back to the phone's voice */ }
  if (!('speechSynthesis' in window)) return;
  const u = new SpeechSynthesisUtterance(spoken(it, lang));
  u.lang = LANGS.find((x) => x.id === lang).speech;
  const v = speechSynthesis.getVoices().find((x) => x.lang?.replace('_', '-').startsWith(u.lang.slice(0, 2)));
  if (v) u.voice = v;
  speechSynthesis.speak(u);
}

// ---------------------------------------------------------------- search and guide
function renderSearch() {
  const q = $('#q').value;
  const ul = $('#results');
  if (!q.trim()) { ul.innerHTML = ''; return; }
  const ids = search(q);
  ul.innerHTML = ids.length ? ids.map((id) => {
    const it = BY_ID[id], s = STREAMS[it.s];
    return `<li><button data-pick="${id}" style="--c:${s.colour};--soft:${s.soft}">${icon(s.icon)}<span class="n">${L(it.name)}</span><span class="b">${L(s.bin)}</span></button></li>`;
  }).join('') : `<li class="none">${t('noMatch')}</li>`;
}

function renderGuide() {
  $('#guide').innerHTML = STREAM_ORDER.map((k) => {
    const s = STREAMS[k];
    const items = ITEMS.filter((i) => i.s === k);
    return `<section class="stream-card" style="--c:${s.colour};--soft:${s.soft}">
      <header><div class="bin sm">${binSvg(s.colour)}</div><div><h2>${L(s.name)}</h2><p>${L(s.bin)}</p></div></header>
      <p class="what">${L(s.what)}</p>
      <div class="chips">${items.map((i) => `<button class="chip" data-pick="${i.id}">${L(i.name)}</button>`).join('')}</div>
    </section>`;
  }).join('');
}

// ---------------------------------------------------------------- my bins: week and bin checks
function renderBins() {
  const wk = store.week();
  const counts = Object.fromEntries(STREAM_ORDER.map((k) => [k, wk.filter((e) => e.s === k).length]));
  const max = Math.max(1, ...Object.values(counts));
  const rec = wk.filter((e) => BY_ID[e.id]?.r).length, sp = counts.special;
  $('#week').innerHTML = wk.length ? `
    <div class="stats"><p><b>${wk.length}</b> ${t('statItems')}</p><p><b>${rec}</b> ${t('statRecyclable')}</p><p><b>${sp}</b> ${t('statSpecial')}</p></div>
    <div class="bars">${STREAM_ORDER.map((k) => `<div class="bar" style="--c:${STREAMS[k].colour}"><span class="lbl">${L(STREAMS[k].name)}</span><span class="track"><span class="fill" style="width:${(counts[k] / max) * 100}%"></span></span><b>${counts[k]}</b></div>`).join('')}</div>`
    : `<p class="empty">${t('weekEmpty')}</p>`;

  const box = $('#audit');
  if (audit) {
    const s = STREAMS[audit.s];
    const bad = audit.picks.filter((p) => p.s !== audit.s);
    box.innerHTML = `<div class="audit-live" style="--c:${s.colour}">
      <p class="hint">${t('auditHint', { bin: L(s.bin) })}</p>
      <p class="score">${t('auditCount', { bad: `<b>${bad.length}</b>`, n: audit.picks.length })}</p>
      <ul class="picks">${audit.picks.map((p) => `<li class="${p.s === audit.s ? 'ok' : 'bad'}">${L(BY_ID[p.id].name)}${p.s === audit.s ? '' : ` <span>${t('auditWrong')} ${L(STREAMS[p.s].bin)}</span>`}</li>`).join('')}</ul>
      <div class="row"><button class="btn" data-act="goscan">${icon('camera')}<span>${t('tabScan')}</span></button><button class="btn solid" data-act="finish">${t('auditFinish')}</button></div>
    </div>`;
  } else {
    box.innerHTML = `<p class="lead">${t('auditBody')}</p><p class="pick-label">${t('auditPick')}</p>
      <div class="bin-pick">${STREAM_ORDER.map((k) => `<button data-audit="${k}" style="--c:${STREAMS[k].colour};--soft:${STREAMS[k].soft}"><span class="bin sm">${binSvg(STREAMS[k].colour)}</span><span>${L(STREAMS[k].bin)}</span></button>`).join('')}</div>
      ${store.get('audits').length ? `<h3>${t('auditPast')}</h3><ul class="past">${store.get('audits').map((a) => `<li><span class="dot" style="--c:${STREAMS[a.s].colour}"></span>${new Date(a.t).toLocaleDateString(lang === 'en' ? 'en-IN' : `${lang}-IN`)} · ${L(STREAMS[a.s].bin)} · ${t('auditCount', { bad: a.bad, n: a.n })}</li>`).join('')}</ul>` : ''}`;
  }
  const banner = $('#audit-banner');
  if (audit) {
    const s = STREAMS[audit.s], bad = audit.picks.filter((p) => p.s !== audit.s).length;
    banner.hidden = false; banner.style.setProperty('--c', s.colour);
    banner.innerHTML = `<span>${t('auditTitle')}: ${L(s.bin)}</span><b>${bad} / ${audit.picks.length}</b>`;
  } else banner.hidden = true;
}

async function finishAudit() {
  if (!audit) return;
  const bad = audit.picks.filter((p) => p.s !== audit.s).length, n = audit.picks.length;
  if (n) {
    store.saveAudit({ s: audit.s, n, bad, t: Date.now(), wrong: audit.picks.filter((p) => p.s !== audit.s).map((p) => p.id) });
    const text = t('shareText', { bin: L(STREAMS[audit.s].bin), bad, n, pct: Math.round((bad / n) * 100) });
    if (navigator.share) navigator.share({ text, url: location.origin }).catch(() => {});
  }
  audit = null; renderBins();
}

function toast(msg) {
  const el = $('#toast'); el.textContent = msg; el.classList.add('show');
  clearTimeout(el._t); el._t = setTimeout(() => el.classList.remove('show'), 1800);
}

// ---------------------------------------------------------------- wiring
function wire() {
  $('.langs').innerHTML = LANGS.map((l) => `<button data-lang="${l.id}" lang="${l.id}">${l.label}</button>`).join('');
  $('.langs').addEventListener('click', (e) => { const b = e.target.closest('[data-lang]'); if (b) setLang(b.dataset.lang); });
  $('.tabs').addEventListener('click', (e) => { const b = e.target.closest('[data-view]'); if (b) show(b.dataset.view); });
  $('#cam-start').addEventListener('click', startCamera);
  $('#btn-scan').addEventListener('click', () => (stream || !still().hidden ? scanNow() : startCamera()));
  $('#btn-photo').addEventListener('click', () => $('#file').click());
  $('#file').addEventListener('change', (e) => { const f = e.target.files?.[0]; if (f) showStill(URL.createObjectURL(f)); e.target.value = ''; });
  $('#btn-samples').addEventListener('click', () => {
    const g = $('#samples'); g.hidden = !g.hidden;
    if (!g.hidden) g.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });   // clear of the tab bar on short phones
  });
  $('#samples').innerHTML = SAMPLES.map((id) => `<button data-sample="${id}"><img src="assets/samples/${id}.jpg" alt="" loading="lazy"></button>`).join('');
  $('#samples').addEventListener('click', (e) => { const b = e.target.closest('[data-sample]'); if (b) { $('#samples').hidden = true; showStill(`assets/samples/${b.dataset.sample}.jpg`); } });
  $('#setup-go').addEventListener('click', () => { ensureModel().then((ok) => ok && !stream && startCamera()); });
  $('#setup-later').addEventListener('click', () => { $('#setup').hidden = true; $('#q').focus(); });
  $('#q').addEventListener('input', renderSearch);
  document.addEventListener('click', (e) => {
    const p = e.target.closest('[data-pick]');
    if (p) { pick(p.dataset.pick, p.closest('#guide') ? 'guide' : 'search'); return; }
    const a = e.target.closest('[data-audit]');
    if (a) { audit = { s: a.dataset.audit, picks: [] }; renderBins(); return; }
    const act = e.target.closest('[data-act]')?.dataset.act;
    if (act === 'speak' && lastResult?.item) speak(lastResult.item);
    if (act === 'search') { closeResult(); show('scan'); $('#q').focus(); }
    if (act === 'goscan') show('scan');
    if (act === 'finish') finishAudit();
    if (act === 'sorted' && lastResult?.item) {
      const it = BY_ID[lastResult.item];
      if (audit) { audit.picks.push({ id: it.id, s: it.s }); renderBins(); }
      else { store.logSorted(it.id, it.s, lastResult.via); renderBins(); toast(t('loggedToast')); }
      closeResult();
    }
  });
  $('#sheet-close').addEventListener('click', closeResult);
  $('#sheet').addEventListener('click', (e) => { if (e.target.id === 'sheet') closeResult(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('#sheet').hidden) closeResult(); });
  $('#set-voice').checked = store.get('voice');
  $('#set-auto').checked = store.get('auto');
  $('#set-voice').addEventListener('change', (e) => store.set('voice', e.target.checked));
  $('#set-auto').addEventListener('change', (e) => { store.set('auto', e.target.checked); e.target.checked ? startLive() : stopLive(); });
  $('#set-reset').addEventListener('click', () => { store.reset(); audit = null; renderBins(); });
}

async function boot() {
  wire();
  await ai.loadMeta().catch(() => null);
  paint();
  show(location.hash === '#guide' ? 'guide' : location.hash === '#bins' ? 'bins' : 'scan');
  if (await modelCached()) ensureModel();
  else $('#setup').hidden = false;
  if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('sw.js').catch(() => {});
}

boot();
