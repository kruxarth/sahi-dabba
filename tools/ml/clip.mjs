// Shared CLIP helpers for the offline tools. The browser runs the same ONNX vision model,
// so embeddings computed here match what the app computes on the phone.
import { env, AutoProcessor, AutoTokenizer, CLIPVisionModelWithProjection, CLIPTextModelWithProjection, RawImage } from '@huggingface/transformers';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

env.cacheDir = path.join(path.dirname(fileURLToPath(import.meta.url)), '.cache');
export const MODEL = 'Xenova/clip-vit-base-patch32';

const norm = (v) => { let s = 0; for (const x of v) s += x * x; s = Math.sqrt(s) || 1; return Array.from(v, (x) => x / s); };

export async function textEncoder() {
  const tok = await AutoTokenizer.from_pretrained(MODEL);
  const model = await CLIPTextModelWithProjection.from_pretrained(MODEL, { dtype: 'fp32' });
  return async (texts) => {
    const out = [];
    for (let i = 0; i < texts.length; i += 32) {
      const batch = texts.slice(i, i + 32);
      const inputs = tok(batch, { padding: true, truncation: true });
      const { text_embeds } = await model(inputs);
      const d = text_embeds.dims[1];
      for (let j = 0; j < batch.length; j++) out.push(norm(text_embeds.data.slice(j * d, (j + 1) * d)));
    }
    return out;
  };
}

export async function imageEncoder(dtype = 'q8') {
  const proc = await AutoProcessor.from_pretrained(MODEL);
  const model = await CLIPVisionModelWithProjection.from_pretrained(MODEL, { dtype });
  return async (file) => {
    const img = await RawImage.read(file);
    const inputs = await proc(img);
    const { image_embeds } = await model(inputs);
    return norm(image_embeds.data);
  };
}

export const dot = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; };
