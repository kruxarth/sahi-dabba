"""Re-render answer clips sentence by sentence, for the ones tools/check_voice.py flags.

The designed voice can drift into mumbling on a long, multi-sentence text. Short sentences rendered
one at a time and joined with a short pause come out clean. Usage:

    python3 tools/fix_voice.py hi:medicines mr:battery      # these clips
    python3 tools/fix_voice.py --below 0.6                   # every clip under 0.6 in raw/voice-check.json
    python3 tools/fix_voice.py --seed 23 hi:medicines         # another take

Then run tools/check_voice.py again: `node tools/build-sw.mjs` lists only clips that passed it.
"""
import json, os, pathlib, re, subprocess, sys, wave
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
API = os.environ.get("VS_API", "http://127.0.0.1:3900/generate")
PROFILE = os.environ.get("VS_PROFILE", "62a7d907")
STEPS = os.environ.get("VS_STEPS", "24")
SR = 24000
args = sys.argv[1:]
seed = args[args.index("--seed") + 1] if "--seed" in args else "7"
manifest = {(m["lang"], m["id"]): m for m in json.loads((ROOT / "raw/voice_manifest.json").read_text())}
if "--below" in args:
    limit = float(args[args.index("--below") + 1])
    todo = [(r["lang"], r["id"]) for r in json.loads((ROOT / "raw/voice-check.json").read_text()) if r["score"] < limit]
else:
    todo = [tuple(a.split(":", 1)) for a in args if ":" in a]


def sh(a):
    return subprocess.run(a, capture_output=True, text=True)


OR = {"hi": " या ", "mr": " किंवा ", "en": " or "}


def speakable(text, lang):
    """What the card shows is not always what should be read out: drop rule numbers, read brackets and slashes as words."""
    text = re.sub(r"\s*\((?:नियम|rule)\s+\d+(?:\(\w+\))*\)", "", text)    # "(नियम 5(1)(e))", "(rule 5(1)(e))"
    text = re.sub(r"\s*\(([^()]+)\)", r", \1,", text)                    # "डिब्बा (टेट्रा पैक)." -> "डिब्बा, टेट्रा पैक."
    text = re.sub(r"\s+/\s+", OR[lang], text)                             # "सैशे / पाउच" -> "सैशे या पाउच"
    return re.sub(r",\s*([.।,;])", r"\1", text)


TRIM = ("silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.05,"
        "areverse,silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.08,areverse")


def load(path):
    """One sentence as 16-bit mono samples, with the silence at both ends trimmed."""
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-af", TRIM,
                          "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True).stdout
    return np.frombuffer(pcm, dtype="<i2")


for lang, cid in todo:
    m = manifest[(lang, cid)]
    parts = [p.strip() for p in re.split(r"(?<=[.।?!])\s+", speakable(m["text"], lang)) if p.strip()]
    pieces = []
    for k, text in enumerate(parts):
        wav = ROOT / "raw/voice" / lang / f"{cid}_s{k}.wav"
        wav.parent.mkdir(parents=True, exist_ok=True)
        r = sh(["curl", "-s", "-m", "600", "-X", "POST", API, "--form-string", f"text={text}",
                "--form-string", f"language={lang}", "--form-string", f"profile_id={PROFILE}",
                "--form-string", f"num_step={STEPS}", "--form-string", f"seed={seed}", "-o", str(wav), "-w", "%{http_code}"])
        if r.stdout.strip() != "200" or not wav.exists() or wav.stat().st_size < 2000:
            print(f"failed {lang}/{cid} part {k}: http {r.stdout.strip()}", flush=True)
            break
        pieces.append(load(wav))
    else:
        gap = np.zeros(int(0.28 * SR), dtype="<i2")
        joined = np.concatenate([x for p in pieces for x in (p, gap)][:-1])
        out = ROOT / "raw/voice" / lang / f"{cid}.wav"
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(joined.tobytes())
        # same loudness and encoding as tools/gen_voice.py
        vd = sh(["ffmpeg", "-hide_banner", "-i", str(out), "-af", "volumedetect", "-f", "null", "-"]).stderr
        mx = re.search(r"max_volume: (-?[\d.]+) dB", vd)
        gain = -1.0 - float(mx.group(1)) if mx else 0.0
        mp3 = ROOT / "assets/voice" / lang / f"{cid}.mp3"
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-af", f"volume={gain:.2f}dB,afade=t=in:d=0.015",
            "-ar", "24000", "-ac", "1", "-codec:a", "libmp3lame", "-b:a", "48k", str(mp3)])
        print(f"fixed {lang}/{cid}: {len(parts)} sentences, {len(joined) / SR:.1f}s", flush=True)
