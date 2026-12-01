// Offline search across English, Hindi, Marathi and Hinglish names, forgiving small typos.
import { ITEMS } from './items.js';

const fold = (s) => s.toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '').replace(/[़]/g, '').replace(/[^\p{L}\p{M}\p{N} ]+/gu, ' ').replace(/\s+/g, ' ').trim();

const INDEX = ITEMS.map((it) => ({ id: it.id, terms: [it.name.en, it.name.hi, it.name.mr, ...it.alias].map(fold) }));

function lev(a, b, max) {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    let best = i;
    for (let j = 1; j <= b.length; j++) {
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      best = Math.min(best, cur[j]);
    }
    if (best > max) return max + 1;
    prev = cur;
  }
  return prev[b.length];
}

function score(q, term) {
  if (term === q) return 100;
  if (term.startsWith(q)) return 80 - Math.min(20, term.length - q.length);
  const words = term.split(' ');
  if (words.some((w) => w.startsWith(q))) return 70;
  if (term.includes(q)) return 55;
  if (q.length >= 4) {
    const max = q.length >= 7 ? 2 : 1;
    for (const w of words) {
      const d = lev(q, w.slice(0, q.length + 1), max);
      if (d <= max) return 40 - d * 10;
    }
  }
  return 0;
}

// Filler words people type around the thing itself ("doodh ki thaili", "old phone", "khali bottle").
const STOP = new Set(['ki', 'ka', 'ke', 'ko', 'the', 'a', 'an', 'of', 'for', 'my', 'wala', 'wali', 'wale', 'chi', 'cha', 'che', 'se', 'aur', 'and', 'me', 'mein',
  'used', 'old', 'empty', 'khali', 'purana', 'purani', 'jhootha', 'का', 'की', 'के', 'को', 'चा', 'ची', 'चे', 'और', 'खाली', 'पुराना', 'पुरानी']);

export function search(query, limit = 6) {
  const q = fold(query);
  if (!q) return [];
  const words = q.split(' ');
  const parts = words.filter((w) => !STOP.has(w));
  const use = parts.length ? parts : words;
  return INDEX.map(({ id, terms }) => {
    let whole = 0;
    for (const term of terms) whole = Math.max(whole, score(q, term));
    if (use.length === 1) {
      for (const term of terms) whole = Math.max(whole, score(use[0], term));
      return { id, s: whole };
    }
    // Several words: each word finds its best name of this item; the item scores their average.
    const each = use.map((p) => Math.max(...terms.map((term) => score(p, term))));
    return { id, s: Math.max(whole, each.reduce((a, b) => a + b, 0) / each.length - 5) };
  }).filter((x) => x.s > 0).sort((a, b) => b.s - a.s).slice(0, limit).map((x) => x.id);
}
