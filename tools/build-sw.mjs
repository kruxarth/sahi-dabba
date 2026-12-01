// Writes sw.js with the files every visitor gets offline on first load.
import { readdirSync, readFileSync, writeFileSync, statSync, existsSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join } from 'node:path';

const root = new URL('..', import.meta.url).pathname;
const list = (dir, re) => (existsSync(join(root, dir)) ? readdirSync(join(root, dir)).filter((f) => re.test(f)).map((f) => `${dir}/${f}`) : []);
const shell = [
  './', 'index.html', 'manifest.webmanifest', 'styles/app.css', 'styles/fonts.css',
  ...list('src', /\.js$/), ...list('assets/fonts', /\.woff2$/), ...list('assets/samples', /\.jpg$/),
  'assets/model/protos.json', 'assets/model/protos.bin', 'assets/icon.svg', 'assets/icon-192.png',
  'vendor/transformers.min.js', 'vendor/ort/ort-wasm-simd-threaded.mjs',
];
// Voice clips: assets/voice/index.json maps each clip to a hash of its file, which the app adds as ?v=, so a
// re-recorded clip is a new URL past every cache. When raw/voice-check.json exists (tools/check_voice.py),
// clips that failed the listen-back check or changed since it ran are held back: the app then uses the
// phone's own voice for them.
// A clip passes when it matches its whole answer (score) and most of its opening, the item and its bin (head).
// Whisper spells Marathi loosely (ळ as ल, आणि as अनी), so sound Marathi clips score lower.
const PASS = { hi: 0.85, mr: 0.78, en: 0.85 };
const HEAD = { hi: 0.8, mr: 0.65, en: 0.8 };
const passes = (r, lang) => r.score >= PASS[lang] && (r.head ?? 1) >= HEAD[lang];
const checkFile = join(root, 'raw/voice-check.json');
const checked = existsSync(checkFile) ? new Map(JSON.parse(readFileSync(checkFile, 'utf8')).map((r) => [`${r.lang}/${r.id}`, r])) : null;
const voice = {}, held = [];
for (const lang of ['en', 'hi', 'mr']) {
  voice[lang] = {};
  for (const f of list(`assets/voice/${lang}`, /\.mp3$/).sort()) {
    const id = f.split('/').pop().slice(0, -4), key = `${lang}/${id}`, r = checked?.get(key);
    const fresh = r && Math.abs(r.mtime * 1000 - statSync(join(root, f)).mtimeMs) < 10;
    if (checked && !(fresh && passes(r, lang))) { held.push(fresh ? `${key}(${r.score}/${r.head ?? '-'})` : key); continue; }
    voice[lang][id] = createHash('sha1').update(readFileSync(join(root, f))).digest('hex').slice(0, 8);
  }
}
writeFileSync(join(root, 'assets/voice/index.json'), JSON.stringify(voice));
console.log('voice clips:', Object.entries(voice).map(([l, v]) => `${l} ${Object.keys(v).length}`).join(', '));
if (held.length) console.log(`held back ${held.length}:`, held.join(' '));

const h = createHash('sha1');
for (const f of shell) { try { h.update(f + readFileSync(join(root, f === './' ? 'index.html' : f)).length + statSync(join(root, f === './' ? 'index.html' : f)).mtimeMs); } catch { console.warn('missing', f); } }
const version = `sahi-${h.digest('hex').slice(0, 10)}`;
const tpl = readFileSync(join(root, 'tools/sw.template.js'), 'utf8');
writeFileSync(join(root, 'sw.js'), tpl.replace('__VERSION__', version).replace('__SHELL__', JSON.stringify(shell, null, 1)));
console.log(version, shell.length, 'files');
