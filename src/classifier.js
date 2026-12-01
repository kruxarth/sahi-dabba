// On-device recognition. The camera frame goes through OpenAI's CLIP ViT-B/32 image encoder
// (ONNX, run by transformers.js in WebAssembly) and is compared with one prototype vector per item,
// built offline by tools/ml/build_index.mjs. Nothing is uploaded.
import { ITEMS } from './items.js';

const STREAM = Object.fromEntries(ITEMS.map((i) => [i.id, i.s]));
let T = null, proc = null, model = null, P = null, meta = null, loading = null;

export const ready = () => !!model;
export const info = () => meta;

export async function loadMeta() {
  if (!meta) meta = await (await fetch('assets/model/protos.json')).json();
  return meta;
}

// onProgress(fraction) while the model downloads (first visit only; then it comes from the cache).
export function load(onProgress = () => {}) {
  if (!loading) loading = (async () => {
    await loadMeta();
    T = await import('../vendor/transformers.min.js');
    T.env.allowLocalModels = false;
    T.env.useBrowserCache = true;
    // The plain CPU build of ONNX Runtime (13.6 MB) instead of the WebGPU-ready one the bundle asks for (25.6 MB).
    const ort = (f) => new URL(`../vendor/ort/${f}`, import.meta.url).href;
    T.env.backends.onnx.wasm.wasmPaths = { mjs: ort('ort-wasm-simd-threaded.mjs'), wasm: ort('ort-wasm-simd-threaded.wasm') };
    T.env.backends.onnx.wasm.numThreads = self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 2) : 1;
    const files = {};
    const progress = (e) => {
      if (e.status !== 'progress' || !e.total) return;
      files[e.file] = [e.loaded, e.total];
      const [a, b] = Object.values(files).reduce(([x, y], [l, tt]) => [x + l, y + tt], [0, 0]);
      onProgress(b ? a / b : 0);
    };
    const [p, m, buf] = await Promise.all([
      T.AutoProcessor.from_pretrained(meta.model),
      T.CLIPVisionModelWithProjection.from_pretrained(meta.model, { dtype: meta.dtype, device: 'wasm', progress_callback: progress }),
      fetch('assets/model/protos.bin').then((r) => r.arrayBuffer()),
    ]);
    proc = p; model = m; P = new Float32Array(buf);
    onProgress(1);
    const warm = document.createElement('canvas'); warm.width = warm.height = 64;
    await classify(warm);
    return meta;
  })().catch((e) => { loading = null; throw e; });
  return loading;
}

// canvas: any size; the processor resizes and centre-crops to 224×224 like CLIP's training.
export async function classify(canvas) {
  const t0 = performance.now();
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  const { width: w, height: h } = canvas;
  const img = new T.RawImage(new Uint8ClampedArray(ctx.getImageData(0, 0, w, h).data), w, h, 4).rgb();
  const inputs = await proc(img);
  const { image_embeds } = await model(inputs);
  const v = image_embeds.data;
  let n2 = 0; for (let j = 0; j < v.length; j++) n2 += v[j] * v[j];
  const inv = 1 / Math.sqrt(n2 || 1), D = meta.dim;
  const rows = meta.items.length + meta.notItems;
  const logits = new Float64Array(rows);
  for (let i = 0; i < rows; i++) {
    let s = 0; const o = i * D;
    for (let j = 0; j < D; j++) s += v[j] * P[o + j];
    logits[i] = s * inv * meta.scale;
  }
  let mx = -Infinity; for (const x of logits) mx = Math.max(mx, x);
  let z = 0; const e = logits.map((x) => { const y = Math.exp(x - mx); z += y; return y; });
  const items = meta.items.map((id, i) => ({ id, p: e[i] / z })).sort((a, b) => b.p - a.p);
  const streams = { wet: 0, dry: 0, sanitary: 0, special: 0 };
  for (const { id, p } of items) streams[STREAM[id]] += p;
  let notItem = 0; for (let i = meta.items.length; i < rows; i++) notItem += e[i] / z;
  return { items, streams, notItem, ms: Math.round(performance.now() - t0) };
}

// Turn probabilities into what the app says. Thresholds come from the evaluation in protos.json.
export function decide(r) {
  const g = meta.gates || {};
  const top = r.items[0];
  const [stream, sp] = Object.entries(r.streams).sort((a, b) => b[1] - a[1])[0];
  if (r.notItem > (g.notItem ?? 0.5)) return { mode: 'none' };
  // Only offer other items that had a real chance; a long tail of 1% guesses reads as nonsense.
  if (top.p >= (g.item ?? 0.5) && STREAM[top.id] === stream) return { mode: 'sure', item: top.id, stream, p: top.p, alts: r.items.slice(1, 8).filter((x) => x.p >= 0.03).slice(0, 3).map((x) => x.id) };
  if (sp >= (g.stream ?? 0.7)) return { mode: 'probably', stream, p: sp, alts: r.items.filter((x) => STREAM[x.id] === stream).slice(0, 4).map((x) => x.id) };
  return { mode: 'unsure', alts: r.items.slice(0, 4).map((x) => x.id) };
}
