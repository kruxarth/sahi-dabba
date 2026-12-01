"""Re-render answer clips a sentence or two at a time, for the ones tools/check_voice.py flags.

The designed voice can drift into mumbling on a long, multi-sentence text. Short sentences rendered
one at a time and joined with a short pause come out clean. Usage:

    python3 tools/fix_voice.py hi:medicines mr:battery      # these clips
    python3 tools/fix_voice.py --below 0.6                   # every clip under 0.6 in raw/voice-check.json
    python3 tools/fix_voice.py --seed 23 hi:medicines         # another take

Some takes of a chunk still come out faint and mumbled. With --listen (run it with the Python that has
faster-whisper, like tools/check_voice.py) each chunk is transcribed as soon as it is rendered and
re-rendered with another seed, up to five takes, until it is heard as written.

Then run tools/check_voice.py again: `node tools/build-sw.mjs` lists only clips that passed it.
"""
import json, os, pathlib, re, subprocess, sys, wave
import numpy as np
from voice_text import chunks, similarity, speakable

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
asr = None
if "--listen" in args:
    from faster_whisper import WhisperModel
    asr = WhisperModel("deepdml/faster-whisper-large-v3-turbo-ct2", device="cpu", compute_type="int8", cpu_threads=6)


def sh(a):
    return subprocess.run(a, capture_output=True, text=True)


TRIM = ("silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.05,"
        "areverse,silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.08,areverse")


def render(text, lang, wav, take_seed):
    r = sh(["curl", "-s", "-m", "600", "-X", "POST", API, "--form-string", f"text={text}",
            "--form-string", f"language={lang}", "--form-string", f"profile_id={PROFILE}",
            "--form-string", f"num_step={STEPS}", "--form-string", f"seed={take_seed}", "-o", str(wav), "-w", "%{http_code}"])
    return r.stdout.strip() == "200" and wav.exists() and wav.stat().st_size >= 2000


def heard_as(wav, text, lang):
    """How closely Whisper's transcript of one chunk matches its text (1.0 when not listening)."""
    if asr is None:
        return 1.0
    segs, _ = asr.transcribe(str(wav), language=lang, beam_size=5)
    return similarity(text, " ".join(x.text for x in segs))


def load(path):
    """One sentence as 16-bit mono samples, with the silence at both ends trimmed."""
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-af", TRIM,
                          "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True).stdout
    return np.frombuffer(pcm, dtype="<i2")


for lang, cid in todo:
    m = manifest[(lang, cid)]
    parts = chunks(speakable(m["text"], lang))
    pieces = []
    for k, text in enumerate(parts):
        wav = ROOT / "raw/voice" / lang / f"{cid}_s{k}.wav"
        wav.parent.mkdir(parents=True, exist_ok=True)
        best = None
        for take in range(5 if asr else 1):
            take_wav = wav.with_name(f"{wav.stem}_t{take}.wav")
            if not render(text, lang, take_wav, int(seed) + 17 * take):
                continue
            score = heard_as(take_wav, text, lang)
            if best is None or score > best[0]:
                best = (score, take_wav)
            if score >= 0.8:
                break
        if best is None:
            print(f"failed {lang}/{cid} part {k}: no audio from VoiceStudio", flush=True)
            break
        best[1].replace(wav)
        if asr:
            print(f"  {lang}/{cid} part {k}: heard {best[0]:.2f} after {take + 1} take(s)", flush=True)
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
