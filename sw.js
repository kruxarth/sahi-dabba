// Sahi Dabba service worker: the app, the search and the item guide work without internet.
// The AI model itself is cached by transformers.js (Cache Storage "transformers-cache") on first use.
const VERSION = 'sahi-12e5610538';
const SHELL = [
 "./",
 "index.html",
 "manifest.webmanifest",
 "styles/app.css",
 "styles/fonts.css",
 "src/app.js",
 "src/classifier.js",
 "src/i18n.js",
 "src/icons.js",
 "src/items.js",
 "src/search.js",
 "src/store.js",
 "assets/fonts/Baloo2-500-devanagari.woff2",
 "assets/fonts/Baloo2-500-latin.woff2",
 "assets/fonts/Mukta-400-devanagari.woff2",
 "assets/fonts/Mukta-400-latin.woff2",
 "assets/fonts/Mukta-500-devanagari.woff2",
 "assets/fonts/Mukta-500-latin.woff2",
 "assets/fonts/Mukta-600-devanagari.woff2",
 "assets/fonts/Mukta-600-latin.woff2",
 "assets/fonts/Mukta-700-devanagari.woff2",
 "assets/fonts/Mukta-700-latin.woff2",
 "assets/samples/banana_peel.jpg",
 "assets/samples/battery.jpg",
 "assets/samples/cfl.jpg",
 "assets/samples/chips_packet.jpg",
 "assets/samples/flowers.jpg",
 "assets/samples/medicines.jpg",
 "assets/samples/milk_pouch.jpg",
 "assets/samples/tetra_pak.jpg",
 "assets/model/protos.json",
 "assets/model/protos.bin",
 "assets/icon.svg",
 "assets/icon-192.png",
 "vendor/transformers.min.js",
 "vendor/ort/ort-wasm-simd-threaded.mjs"
];
const RUNTIME = 'sahi-runtime';

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith('sahi-') && k !== VERSION && k !== RUNTIME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== location.origin) return;
  if (req.headers.has('range') || /\.(mp4|vtt)$/.test(url.pathname)) return;
  // Pages: network first so updates arrive, cache when offline.
  if (req.mode === 'navigate') {
    e.respondWith(fetch(req).then((r) => {
      if (r.ok) { const copy = r.clone(); caches.open(VERSION).then((c) => c.put(req, copy)); }
      return r;
    }).catch(() => caches.match(req, { ignoreSearch: true }).then((r) => r || caches.match('./'))));
    return;
  }
  // The list of voice clips changes when clips are re-recorded: network first, cache when offline.
  if (url.pathname.endsWith('/assets/voice/index.json')) {
    e.respondWith(fetch(req, { cache: 'no-cache' }).then((r) => {
      if (r.ok) { const copy = r.clone(); caches.open(RUNTIME).then((c) => c.put(req, copy)); }
      return r;
    }).catch(() => caches.match(req, { ignoreSearch: true })));
    return;
  }
  // Everything else (including the 28 MB WebAssembly runtime, fetched on first scan): cache first.
  // Voice clips carry ?v=<hash of the file>, so for them the query is part of the match.
  const exact = url.pathname.includes('/assets/voice/');
  e.respondWith(
    caches.match(req, { ignoreSearch: !exact }).then((hit) => hit || fetch(req).then((r) => {
      if (r.ok) { const copy = r.clone(); caches.open(RUNTIME).then((c) => c.put(req, copy)); }
      return r;
    })),
  );
});
