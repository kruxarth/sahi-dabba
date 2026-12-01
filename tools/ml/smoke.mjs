import { textEncoder, imageEncoder, dot } from './clip.mjs';
const t0 = Date.now();
const enc = await imageEncoder(process.argv[2] || 'q8');
const txt = await textEncoder();
console.log('loaded in', Date.now() - t0, 'ms');
const labels = ['a banana peel', 'a plastic bottle', 'a cardboard box', 'a battery', 'a sanitary pad', 'a pile of flowers'];
const T = await txt(labels);
for (const f of process.argv.slice(3)) {
  const t1 = Date.now(); const v = await enc(f); const ms = Date.now() - t1;
  const s = T.map((t, i) => [labels[i], dot(v, t).toFixed(3)]).sort((a, b) => b[1] - a[1]);
  console.log(f, ms + 'ms', s.slice(0, 3).map((x) => x.join(' ')).join(' | '));
}
