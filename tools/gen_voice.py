"""Pre-record every answer card (item, bin, what to do) in Hindi, Marathi and English with the
local VoiceStudio server, so the app speaks even on phones without a Marathi or Hindi voice.

Reads raw/voice_manifest.json (one entry per item and language), writes assets/voice/<lang>/<id>.mp3
and assets/voice/index.json. Re-runnable: finished clips are skipped.
"""
import json, os, re, subprocess, sys, time, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
API = os.environ.get("VS_API", "http://127.0.0.1:3900/generate")
PROFILE = os.environ.get("VS_PROFILE", "62a7d907")  # "Sahi Dabba guide voice": designed, female, young adult
STEPS = os.environ.get("VS_STEPS", "16")
manifest = json.loads((ROOT / "raw/voice_manifest.json").read_text())
# Optional filter, e.g. `python3 tools/gen_voice.py mr:milk_pouch hi:battery` renders just those first.
only = {tuple(a.split(":", 1)) for a in sys.argv[1:]}
if only:
    manifest = [m for m in manifest if (m["lang"], m["id"]) in only]


def sh(args):
    return subprocess.run(args, capture_output=True, text=True)


def finish(wav, mp3):
    trim = ("silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.05,"
            "areverse,silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.08,areverse")
    tmp = wav.with_suffix(".trim.wav")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-af", trim, str(tmp)])
    vd = sh(["ffmpeg", "-hide_banner", "-i", str(tmp), "-af", "volumedetect", "-f", "null", "-"]).stderr
    mx = re.search(r"max_volume: (-?[\d.]+) dB", vd)
    gain = -1.0 - float(mx.group(1)) if mx else 0.0
    mp3.parent.mkdir(parents=True, exist_ok=True)
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-af", f"volume={gain:.2f}dB,afade=t=in:d=0.015",
        "-ar", "24000", "-ac", "1", "-codec:a", "libmp3lame", "-b:a", "48k", str(mp3)])
    tmp.unlink(missing_ok=True)


def write_index():
    idx = {}
    for lang in ("en", "hi", "mr"):
        d = ROOT / "assets/voice" / lang
        idx[lang] = sorted(p.stem for p in d.glob("*.mp3")) if d.exists() else []
    (ROOT / "assets/voice/index.json").write_text(json.dumps(idx, separators=(",", ":")))


done, t0 = 0, time.time()
for i, m in enumerate(manifest):
    wav = ROOT / "raw/voice" / m["lang"] / f"{m['id']}.wav"
    mp3 = ROOT / "assets/voice" / m["lang"] / f"{m['id']}.mp3"
    if mp3.exists():
        continue
    if not wav.exists():
        wav.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(3):
            r = sh(["curl", "-s", "-m", "900", "-X", "POST", API,
                    "--form-string", f"text={m['text']}", "--form-string", f"language={m['lang']}",
                    "--form-string", f"profile_id={PROFILE}", "--form-string", f"num_step={STEPS}",
                    "--form-string", "seed=7", "-o", str(wav), "-w", "%{http_code}"])
            if r.stdout.strip() == "200" and wav.exists() and wav.stat().st_size > 2000:
                break
            print(f"retry {attempt} {m['lang']}/{m['id']} http={r.stdout.strip()}", flush=True)
            wav.unlink(missing_ok=True)
            time.sleep(3)
        else:
            continue
    finish(wav, mp3)
    done += 1
    print(f"[{i+1}/{len(manifest)}] {m['lang']} {m['id']} ({(time.time()-t0)/done:.1f}s/clip)", flush=True)
    if done % 10 == 0:
        write_index()
write_index()
print("ALL DONE", flush=True)
