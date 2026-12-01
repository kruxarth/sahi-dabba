# Sahi Dabba: which bin does it go in?

**Sahi Dabba** (सही डब्बा, *the right bin*) tells you which of India's four waste bins an item goes in. Point your phone camera at a milk pouch, a tube light or a used diaper and it names the bin, says how to prepare the item, and reads the answer out in **Hindi, Marathi or English**. The AI runs on the phone: it works offline and never uploads a photo.

**Live app:** https://sahi-dabba.vercel.app · **Demo video (2 min):** https://youtu.be/LAf0LBn-7XY · **About:** https://sahi-dabba.vercel.app/about/ · **Code:** https://github.com/kruxarth/sahi-dabba

![The answer card for a banana peel scanned with the camera: wet waste, green bin](about/img/scan-banana.jpg)

## Why

India's **Solid Waste Management Rules, 2026** (Gazette notification S.O. 388(E), 27 January 2026, in force from 1 April 2026) ask every household to keep **four streams** apart: wet, dry, sanitary and special care. Most people learnt two bins. The mistakes are costly: a battery in the dry bin can start a fire at a sorting shed, a diaper in the dry bin ruins what waste pickers could have recycled, and mercury from a broken CFL ends up in compost.

## What it does

| | |
|---|---|
| **Point and know** | The camera frame goes through OpenAI's CLIP image model **in the browser** (transformers.js and ONNX Runtime in WebAssembly). 53 everyday items, from chai patti to power banks. |
| **Honest when unsure** | Four kinds of answer: *sure* (item and bin), *probably* (the bin, with the likely items), *not sure* (a short list or search), and *not waste* (a person, a room or the dog). "Not this?" is always one tap away. |
| **What to do, not just where** | "Cut it open, rinse and dry it." "Never with the rest: hand it to an authorised collector." The rule text behind each bin is quoted. |
| **Three languages, with voice** | Every answer is pre-recorded in Hindi, Marathi and English with a designed voice, so it speaks even on phones without a Marathi voice. |
| **Type it instead** | Offline search that understands Hindi, Marathi, English and Hinglish and forgives typos: "doodh ki thaili", "tubelight", "cardbord". |
| **Check a bin** | For housing societies and green volunteers: scan what is in a bin and see what does not belong, and where it should go. |
| **Private and offline** | No server, no account, no tracking. The model (about 75 MB with the runtime) downloads once; after that everything works without internet. |

## How well it works

Measured with `tools/ml/build_index.mjs` on **509 photos of 53 items** from Wikimedia Commons, each reviewed by eye, leave-one-out (no photo helps build the reference it is tested against):

| | |
|---|---|
| Right bin | **89%** (86% with text descriptions alone) |
| Right bin when the app answers on its own (84% of photos) | **95%** |
| Exact item first time / in the top three | **74% / 93%** |
| Not-waste photos (people, rooms, streets, pets) turned away | **51 of 51** |

Caveats: these are mostly clean Commons photos, not phone photos from Indian kitchens; some item descriptions were adjusted after looking at mistakes on the same set; real use in poor light with clutter will be worse. It has not yet been tested with households, waste pickers or a municipality.

## How it works

```
camera frame ─► centre square 448 px ─► CLIP ViT-B/32 image encoder (4-bit ONNX, WebAssembly)
             ─► 512-d embedding ─► cosine vs 53 item prototypes + 5 "not waste" prototypes
             ─► softmax ─► item and bin probabilities ─► decide(): sure / probably / not sure / not waste
```

Each item's prototype blends the CLIP text embedding of a few descriptions (`look` in `src/items.js`, 75%) with the mean image embedding of its reviewed photos (25%). The thresholds for *sure* and *probably* are chosen so that confident answers pick the right bin at least 95% and 90% of the time on the test set.

## Run it

```bash
tools/vendor.sh                  # once: copies transformers.js and ONNX Runtime Web from the pinned npm packages into vendor/
python3 tools/serve.py 4174      # serves with the cross-origin isolation headers threaded WebAssembly needs
```

Open http://127.0.0.1:4174. No build step: plain HTML, CSS and ES modules.

Rebuild the model prototypes and the evaluation (needs Node 22+):

```bash
cd tools/ml && npm install && node build_index.mjs q4 --write
```

Other tools: `tools/ml/fetch_commons.py` (candidate photos and licences), `tools/gen_voice.py` (voice clips with a local VoiceStudio server), `tools/check_voice.py` (listens back to every clip with Whisper and scores it against its script; `build-sw.mjs` only lists clips that pass), `tools/fix_voice.py` (re-renders a failed clip one sentence at a time), `tools/e2e/test_e2e.py` (Playwright end-to-end test with a fake camera), `tools/build-sw.mjs` (offline service worker and the voice clip list), `tools/video/` (the demo video: narration with a designed VoiceStudio voice, the real app driven in headless Chrome inside `stage.html`, assembled with ffmpeg; see `record.py`), `tools/render_gallery.py` (gallery images).

## Files

- `index.html`, `styles/`, `src/` — the app (`items.js` holds the 53 items, their names, preparation tips and the four streams; `classifier.js` the on-device AI; `search.js` multilingual search)
- `assets/model/` — item prototypes (`protos.bin`) and the evaluation (`protos.json`)
- `assets/voice/` — pre-recorded answers in three languages
- `about/` — the project page
- `vendor/` — transformers.js and ONNX Runtime Web, self-hosted (not in git; `tools/vendor.sh` fetches the pinned versions)

## Credits

CLIP by OpenAI (MIT), ONNX conversion by Xenova; transformers.js by Hugging Face (Apache 2.0); ONNX Runtime Web by Microsoft (MIT); Mukta and Baloo 2 fonts (SIL OFL 1.1). Reference, test and sample photos from Wikimedia Commons under their own free licences (listed in the About page and in `assets/samples/credits.json`). Voice generated locally with VoiceStudio using a designed voice.

Code: MIT licence.
