// Everything stays in this browser: sorted items and bin checks, nothing sent anywhere.
const KEY = 'sahi-dabba:v1';
const blank = () => ({ lang: null, voice: true, auto: false, log: [], audits: [] });

let state;
try { state = { ...blank(), ...JSON.parse(localStorage.getItem(KEY) || '{}') }; } catch { state = blank(); }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch { /* private mode */ } };

export const get = (k) => state[k];
export const set = (k, v) => { state[k] = v; save(); };

export function logSorted(id, stream, via) {
  state.log.push({ id, s: stream, via, t: Date.now() });
  if (state.log.length > 2000) state.log = state.log.slice(-2000);
  save();
}

export function week(now = Date.now()) {
  return state.log.filter((e) => now - e.t < 7 * 864e5);
}

export function saveAudit(a) {
  state.audits.unshift(a);
  state.audits = state.audits.slice(0, 20);
  save();
}

export function reset() { const { lang, voice, auto } = state; state = { ...blank(), lang, voice, auto }; save(); }
