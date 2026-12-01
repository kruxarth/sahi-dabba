// Build Sahi Dabba's on-device classifier and measure it.
//
// Each item gets a prototype vector in CLIP space: the mean of text embeddings of its `look`
// descriptions, blended with the mean image embedding of reviewed reference photos. "Not waste"
// (people, rooms, streets, animals, blank frames) gets prototypes the same way from NOT_GROUPS
// and the reviewed photos in raw/negatives. On the phone, the app embeds the camera frame with
// the same CLIP vision model and compares (src/classifier.js).
//
//   node tools/ml/build_index.mjs [q8|q4|fp16] [--write] [--probe <dir>]
//
// Evaluation is leave-one-out: a photo never helps build the prototype it is tested against.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { ITEMS, NOT_GROUPS } from '../../src/items.js';
import { textEncoder, imageEncoder, dot } from './clip.mjs';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const DTYPE = process.argv[2] && !process.argv[2].startsWith('--') ? process.argv[2] : 'q8';
const WRITE = process.argv.includes('--write');
const COMMONS = path.join(ROOT, 'raw', 'commons');
const NEG = path.join(ROOT, 'raw', 'negatives');
const CACHE = path.join(ROOT, 'tools', 'ml', '.emb', DTYPE);
fs.mkdirSync(CACHE, { recursive: true });

// Folders in raw/commons that feed a merged item.
const MERGE = { toothpaste_tube: 'toothbrush', charger: 'cables', earphones: 'cables', button_cell: 'battery', tube_light: 'cfl', tampon: 'tampon_condom', condom: 'tampon_condom' };
const TEMPLATES = ['a photo of {}.', '{}', 'a close-up photo of {}.', 'a photo of {} held in a hand.', 'a photo of {} on a kitchen counter.'];
const NOT_TEMPLATES = ['a photo of {}.', '{}', 'a phone camera photo of {}.'];

const norm = (v) => { let s = 0; for (const x of v) s += x * x; s = Math.sqrt(s) || 1; return v.map((x) => x / s); };
const mean = (vs) => norm(vs[0].map((_, i) => vs.reduce((a, v) => a + v[i], 0) / vs.length));
const mix = (a, b, w) => norm(a.map((x, i) => w * x + (1 - w) * b[i]));
const pct = (x) => (x * 100).toFixed(1);
const r3 = (x) => +x.toFixed(3);

// ---------------------------------------------------------------- text prototypes
const embedText = await textEncoder();
const ids = ITEMS.map((i) => i.id);
const streamOf = Object.fromEntries(ITEMS.map((i) => [i.id, i.s]));
const textProto = {};
for (const it of ITEMS) textProto[it.id] = mean(await embedText(it.look.flatMap((l) => TEMPLATES.map((t) => t.replace('{}', l)))));
const groups = Object.keys(NOT_GROUPS);
const textNot = {};
for (const g of groups) textNot[g] = mean(await embedText(NOT_GROUPS[g].flatMap((l) => NOT_TEMPLATES.map((t) => t.replace('{}', l)))));

// ---------------------------------------------------------------- reviewed photos
const embedImage = await imageEncoder(DTYPE);
async function embedCached(file, key) {
  const c = path.join(CACHE, `${key}.json`);
  if (fs.existsSync(c)) return JSON.parse(fs.readFileSync(c, 'utf8'));
  const v = await embedImage(file);
  fs.writeFileSync(c, JSON.stringify(v));
  return v;
}
const review = JSON.parse(fs.readFileSync(path.join(COMMONS, 'review.json'), 'utf8'));
const photos = []; // { item, folder, file, v }
for (const [folder, keep] of Object.entries(review)) {
  const item = MERGE[folder] || folder;
  if (!textProto[item]) { console.warn('no item for', folder); continue; }
  for (const k of keep) {
    const file = path.join(COMMONS, folder, String(k).padStart(2, '0') + '.jpg');
    photos.push({ item, folder, file, v: await embedCached(file, `${folder}_${k}`) });
  }
}
const byItem = {};
for (const p of photos) (byItem[p.item] ||= []).push(p);
const negReview = JSON.parse(fs.readFileSync(path.join(NEG, 'groups.json'), 'utf8'));
const negs = []; // { group, file, v }
for (const [group, keep] of Object.entries(negReview)) {
  for (const k of keep) {
    const file = path.join(NEG, String(k).padStart(2, '0') + '.jpg');
    negs.push({ group, file, v: await embedCached(file, `neg_${k}`) });
  }
}
console.log(`${photos.length} reviewed photos of ${Object.keys(byItem).length} items, ${negs.length} not-waste photos (${DTYPE})`);
const missing = ids.filter((id) => !byItem[id]);
if (missing.length) console.log('items with no test photos:', missing.join(', '));

// ---------------------------------------------------------------- scoring (mirrors src/classifier.js)
function itemProtos(w, leaveOut) {
  return ids.map((id) => {
    const imgs = (byItem[id] || []).filter((p) => p !== leaveOut).map((p) => p.v);
    return imgs.length && w < 1 ? mix(textProto[id], mean(imgs), w) : textProto[id];
  });
}
function notProtos(w, leaveOut) {
  return groups.map((g) => {
    const imgs = negs.filter((p) => p.group === g && p !== leaveOut).map((p) => p.v);
    return imgs.length && w < 1 ? mix(textNot[g], mean(imgs), w) : textNot[g];
  });
}
function classify(v, P, N, scale) {
  const all = [...P, ...N].map((p) => dot(v, p) * scale);
  const m = Math.max(...all);
  const e = all.map((x) => Math.exp(x - m));
  const z = e.reduce((a, b) => a + b, 0);
  const pi = e.slice(0, P.length).map((x) => x / z);
  const order = pi.map((p, i) => [p, i]).sort((a, b) => b[0] - a[0]);
  const stream = {};
  pi.forEach((p, i) => { stream[streamOf[ids[i]]] = (stream[streamOf[ids[i]]] || 0) + p; });
  const [s, sp] = Object.entries(stream).sort((a, b) => b[1] - a[1])[0];
  return { top: order[0] ? ids[order[0][1]] : null, p: order[0][0], top3: order.slice(0, 3).map(([, i]) => ids[i]), stream: s, sp, notItem: e.slice(P.length).reduce((a, b) => a + b, 0) / z };
}

function evaluate(w, scale, verbose = false) {
  let t1 = 0, t3 = 0, st = 0;
  const per = {}, runs = [];
  const N = notProtos(w, null);
  for (const p of photos) {
    const r = classify(p.v, itemProtos(w, p), N, scale);
    const ok1 = r.top === p.item, ok3 = r.top3.includes(p.item), oks = r.stream === streamOf[p.item];
    t1 += ok1; t3 += ok3; st += oks;
    const e = (per[p.item] ||= { ok: 0, n: 0, bin: 0, miss: [] });
    e.ok += ok1; e.n++; e.bin += oks;
    if (!ok1) e.miss.push(`${p.folder}/${path.basename(p.file)}→${r.top}`);
    runs.push({ ...r, item: p.item });
  }
  const P = itemProtos(w, null);
  const negRuns = negs.map((q) => ({ ...classify(q.v, P, notProtos(w, q), scale), group: q.group, file: path.basename(q.file) }));
  const n = photos.length, its = Object.values(per);
  const res = { w, scale, n, top1: t1 / n, top3: t3 / n, stream: st / n,
    macroTop1: its.reduce((a, e) => a + e.ok / e.n, 0) / its.length, macroStream: its.reduce((a, e) => a + e.bin / e.n, 0) / its.length };
  if (verbose) Object.assign(res, { per, runs, negRuns });
  return res;
}

// The same rule as decide() in src/classifier.js.
function decideSim(r, g) {
  if (r.notItem > g.notItem) return 'none';
  if (r.p >= g.item && streamOf[r.top] === r.stream) return 'sure';
  if (r.sp >= g.stream) return 'probably';
  return 'unsure';
}
function outcome(runs, g) {
  const o = { sure: 0, sureBin: 0, sureItem: 0, probably: 0, probablyBin: 0, unsure: 0, none: 0 };
  for (const r of runs) {
    const m = decideSim(r, g);
    o[m]++;
    if (m === 'sure') { o.sureBin += r.stream === streamOf[r.item]; o.sureItem += r.top === r.item; }
    if (m === 'probably') o.probablyBin += r.stream === streamOf[r.item];
  }
  const n = runs.length, answered = o.sure + o.probably;
  return { n, sure: o.sure / n, sureBinAcc: o.sure ? o.sureBin / o.sure : 0, sureItemAcc: o.sure ? o.sureItem / o.sure : 0,
    probably: o.probably / n, probablyBinAcc: o.probably ? o.probablyBin / o.probably : 0, unsure: o.unsure / n, none: o.none / n,
    answered: answered / n, answeredBinAcc: answered ? (o.sureBin + o.probablyBin) / answered : 0 };
}
const steps = (a, b, d = 0.05) => Array.from({ length: Math.round((b - a) / d) + 1 }, (_, i) => +(a + i * d).toFixed(2));
// Lowest gates whose answers reach the target precision: a wrong bin said confidently is worse than "not sure".
// The not-waste gate is the lowest that turns away at most 1% of real items.
function pickGates(runs, negRuns, { binTarget = 0.95, streamTarget = 0.9, maxFalseReject = 0.01 } = {}) {
  let notItem = 0.9;
  for (const g of steps(0.1, 0.9)) { if (runs.filter((r) => r.notItem > g).length / runs.length <= maxFalseReject) { notItem = g; break; } }
  let item = 0.95;
  for (const gi of steps(0.25, 0.95)) { const o = outcome(runs, { notItem, item: gi, stream: 2 }); if (o.sure && o.sureBinAcc >= binTarget) { item = gi; break; } }
  let stream = 0.95;
  for (const gs of steps(0.5, 0.95)) { const o = outcome(runs, { notItem, item, stream: gs }); if (!o.probably || o.probablyBinAcc >= streamTarget) { stream = gs; break; } }
  return { notItem, item, stream };
}

const grid = [];
for (const w of [1, 0.75, 0.5, 0.25]) for (const scale of [50, 75, 100]) grid.push(evaluate(w, scale));
grid.sort((a, b) => b.macroTop1 - a.macroTop1 || b.stream - a.stream);
console.log('w (text share) | scale | top-1 | top-3 | bin | macro top-1 | macro bin');
for (const g of grid) console.log(`${g.w} | ${g.scale} | ${pct(g.top1)} | ${pct(g.top3)} | ${pct(g.stream)} | ${pct(g.macroTop1)} | ${pct(g.macroStream)}`);
const zero = grid.filter((g) => g.w === 1).sort((a, b) => b.macroTop1 - a.macroTop1)[0];
const best = evaluate(grid[0].w, grid[0].scale, true);
const gates = pickGates(best.runs, best.negRuns);
const out = outcome(best.runs, gates);
const negOut = { n: best.negRuns.length, none: best.negRuns.filter((r) => decideSim(r, gates) === 'none').length / best.negRuns.length,
  sure: best.negRuns.filter((r) => decideSim(r, gates) === 'sure').length / best.negRuns.length };
console.log('zero-shot (text only):', JSON.stringify({ top1: r3(zero.top1), macroTop1: r3(zero.macroTop1), stream: r3(zero.stream), scale: zero.scale }));
console.log('best:', JSON.stringify({ w: best.w, scale: best.scale, top1: r3(best.top1), top3: r3(best.top3), stream: r3(best.stream), macroTop1: r3(best.macroTop1), macroStream: r3(best.macroStream) }));
console.log('gates:', JSON.stringify(gates));
console.log('real items, what the app would say:', JSON.stringify(Object.fromEntries(Object.entries(out).map(([k, v]) => [k, k === 'n' ? v : r3(v)]))));
console.log('not waste, what the app would say:', JSON.stringify(Object.fromEntries(Object.entries(negOut).map(([k, v]) => [k, k === 'n' ? v : r3(v)]))));
for (const g of [0.2, 0.3, 0.4, 0.5, 0.6]) {
  console.log(`  not-waste gate ${g}: turns away ${pct(best.negRuns.filter((r) => r.notItem > g).length / best.negRuns.length)}% of not-waste photos and ${pct(best.runs.filter((r) => r.notItem > g).length / best.runs.length)}% of real items`);
}
for (const r of best.negRuns.filter((r) => decideSim(r, gates) !== 'none')) console.log(`  not-waste ${r.group}/${r.file}: notItem ${r.notItem.toFixed(2)} → ${decideSim(r, gates)} ${r.top} ${r.p.toFixed(2)}`);
for (const [id, e] of Object.entries(best.per).sort((a, b) => a[1].ok / a[1].n - b[1].ok / b[1].n)) {
  if (e.ok < e.n) console.log(`  ${id} ${e.ok}/${e.n}  ${e.miss.join(', ')}`);
}

// node build_index.mjs q8 --probe <dir> : how the final model treats any folder of photos.
const probeAt = process.argv.indexOf('--probe');
if (probeAt > 0) {
  const dir = path.resolve(ROOT, process.argv[probeAt + 1]);
  const P = itemProtos(best.w, null), N = notProtos(best.w, null);
  for (const f of fs.readdirSync(dir).filter((x) => x.endsWith('.jpg')).sort()) {
    const r = classify(await embedCached(path.join(dir, f), `probe_${path.basename(dir)}_${f}`), P, N, best.scale);
    console.log(`probe ${f} notItem ${r.notItem.toFixed(2)} top ${r.top} ${r.p.toFixed(2)} bin ${r.stream} ${r.sp.toFixed(2)} → ${decideSim(r, gates)}`);
  }
}

if (WRITE) {
  const P = itemProtos(best.w, null), N = notProtos(best.w, null);
  const dir = path.join(ROOT, 'assets', 'model');
  fs.mkdirSync(dir, { recursive: true });
  const buf = new Float32Array((P.length + N.length) * 512);
  [...P, ...N].forEach((v, i) => buf.set(v, i * 512));
  fs.writeFileSync(path.join(dir, 'protos.bin'), Buffer.from(buf.buffer));
  const onnx = path.join(ROOT, 'tools', 'ml', '.cache', 'Xenova', 'clip-vit-base-patch32', 'onnx', DTYPE === 'fp32' ? 'vision_model.onnx' : DTYPE === 'q8' ? 'vision_model_quantized.onnx' : `vision_model_${DTYPE}.onnx`);
  // What a visitor downloads once: the vision model plus the WebAssembly runtime and transformers.js.
  const size = (f) => (fs.existsSync(f) ? fs.statSync(f).size : 0);
  const mb = fs.existsSync(onnx) ? Math.round((size(onnx) + size(path.join(ROOT, 'vendor', 'ort', 'ort-wasm-simd-threaded.wasm')) + size(path.join(ROOT, 'vendor', 'transformers.min.js'))) / 1048576) : null;
  fs.writeFileSync(path.join(dir, 'protos.json'), JSON.stringify({
    model: 'Xenova/clip-vit-base-patch32', dtype: DTYPE, mb, dim: 512, items: ids, notItems: N.length, notGroups: groups,
    scale: best.scale, textShare: best.w, photos: photos.length, notWastePhotos: negs.length, gates,
    eval: { method: 'leave-one-out on reviewed Wikimedia Commons photos', n: best.n, items: Object.keys(best.per).length,
      top1: r3(best.top1), top3: r3(best.top3), stream: r3(best.stream), macroTop1: r3(best.macroTop1), macroStream: r3(best.macroStream),
      zeroShotTop1: r3(zero.top1), zeroShotStream: r3(zero.stream),
      app: Object.fromEntries(Object.entries(out).map(([k, v]) => [k, k === 'n' ? v : r3(v)])),
      notWaste: Object.fromEntries(Object.entries(negOut).map(([k, v]) => [k, k === 'n' ? v : r3(v)])) },
  }, null, 1));
  console.log('wrote assets/model/protos.bin and protos.json');
}
