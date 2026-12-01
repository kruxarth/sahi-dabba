"""Listen back to the answer clips with Whisper and flag the ones that don't say what they should.

The designed voice sometimes drifts on long, multi-sentence texts and produces mumbling. This
transcribes each clip, compares it with the text in raw/voice_manifest.json and writes
raw/voice-check.json (worst first). Run it with the Python that has faster-whisper, e.g.:

    HF_HUB_OFFLINE=1 ~/.config/VoiceStudio/runtime/project/.venv/bin/python tools/check_voice.py hi mr en

Clips below the threshold can be re-rendered sentence by sentence with tools/fix_voice.py, and
`node tools/build-sw.mjs` leaves them out of assets/voice/index.json until they pass.
"""
import difflib, json, pathlib, re, sys, unicodedata
from faster_whisper import WhisperModel

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "raw/voice-check.json"
langs = [a for a in sys.argv[1:] if not a.startswith("-")] or ["hi", "mr", "en"]
manifest = [m for m in json.loads((ROOT / "raw/voice_manifest.json").read_text()) if m["lang"] in langs]


def norm(s):
    """Compare sounds, not spelling: drop punctuation, nukta and the vowel-length and nasal marks Whisper varies on."""
    s = unicodedata.normalize("NFD", s.lower())
    s = re.sub(r"[़ँंः्]", "", s)            # nukta, chandrabindu, anusvara, visarga, virama
    s = s.translate(str.maketrans("ीूेैोौ", "िुेेोो"))                 # long vowel signs -> short
    s = re.sub(r"[\s.,;:!?।॥'\"“”‘’()\[\]\-–—…/]", "", s)        # punctuation and spaces (keeps vowel signs)
    return s


model = WhisperModel("deepdml/faster-whisper-large-v3-turbo-ct2", device="cpu", compute_type="int8", cpu_threads=4)
old = {(r["lang"], r["id"]): r for r in json.loads(OUT.read_text())} if OUT.exists() else {}


def save():
    """Written after every clip, so a run that is stopped halfway keeps what it heard."""
    live = {k: r for k, r in results.items() if (ROOT / "assets/voice" / r["lang"] / f"{r['id']}.mp3").exists()}
    OUT.write_text(json.dumps(sorted(live.values(), key=lambda r: r["score"]), ensure_ascii=False, indent=1))


results = dict(old)
rows = []
for m in manifest:
    mp3 = ROOT / "assets/voice" / m["lang"] / f"{m['id']}.mp3"
    if not mp3.exists():
        continue
    key = (m["lang"], m["id"])
    if key in old and old[key].get("mtime") == mp3.stat().st_mtime and "--all" not in sys.argv:
        rows.append(old[key]); continue
    segs, _ = model.transcribe(str(mp3), language=m["lang"], beam_size=5)
    heard = " ".join(s.text.strip() for s in segs)
    score = difflib.SequenceMatcher(None, norm(m["text"]), norm(heard)).ratio()
    rows.append({"lang": m["lang"], "id": m["id"], "score": round(score, 3), "heard": heard, "mtime": mp3.stat().st_mtime})
    results[key] = rows[-1]
    save()
    print(f"{score:.2f} {m['lang']}/{m['id']}: {heard[:90]}", flush=True)
save()
bad = [r for r in rows if r["score"] < 0.6]
print(f"{len(rows)} clips checked, {len(bad)} below 0.6:", " ".join(f"{r['lang']}:{r['id']}" for r in bad))
