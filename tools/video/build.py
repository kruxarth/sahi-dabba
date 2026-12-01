"""Turn record.py's frames + timeline into sahi-dabba-demo.mp4, with captions and chapters.

Video: the screencast frames, each held for its real duration, resampled to 30 fps.
Audio: each narration take placed where record.py started it, and every answer clip the app
actually played (logged by stage.html) placed at the moment the app started it.
Captions: the narration as written (numbers as digits), plus the app's spoken answers.
"""
import json, os, re, subprocess, wave
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SR = 48000
OUT = os.path.join(HERE, 'sahi-dabba-demo.mp4')

os.chdir(HERE)
tl = json.load(open('timeline.json'))
log = tl['log']
VOICE = {f"/assets/voice/{m['lang']}/{m['id']}.mp3": (m['lang'], m['text']) for m in json.load(open(os.path.join(ROOT, 'raw', 'voice_manifest.json')))}
t0 = next(e['t'] for e in log if e['type'] == 'start') / 1000
t1 = next(e['t'] for e in log if e['type'] == 'end') / 1000
dur = t1 - t0
print(f'length {dur:.1f}s')

# ------------------------------------------------------------------ video
frames = sorted((ts, n) for ts, n in tl['frames'])
sel, before = [], None
for ts, n in frames:
    if ts < t0:
        before = n
        continue
    if ts > t1:
        break
    if not sel and before:
        sel.append((t0, before))
    sel.append((ts, n))
lines = []
for i, (ts, n) in enumerate(sel):
    nxt = sel[i + 1][0] if i + 1 < len(sel) else t1
    lines.append(f"file 'frames/{n}'\nduration {max(0.001, nxt - ts):.4f}")
lines.append(f"file 'frames/{sel[-1][1]}'")
open('frames.txt', 'w').write('\n'.join(lines) + '\n')
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', 'frames.txt',
                '-vf', 'fps=30,format=yuv420p', '-c:v', 'libx264', '-preset', 'slow', '-crf', '17',
                '-movflags', '+faststart', 'video.mp4'], check=True)


# ------------------------------------------------------------------ audio
def load(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '1', '-ar', str(SR), '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def active_rms(x):
    a = np.abs(x)
    m = a > (a.max() * 0.03)
    return float(np.sqrt(np.mean(x[m] ** 2))) if m.any() else 1e-6


TARGET = 0.11            # narrator, speech RMS while talking
APP = TARGET * 0.95      # the app's own voice sits just under the narrator
mix = np.zeros(int((dur + 2) * SR), dtype=np.float32)


def place(sig, at):
    i = int(round(at * SR))
    if i < 0:
        sig, i = sig[-i:], 0
    end = min(len(mix), i + len(sig))
    mix[i:end] += sig[:end - i]


cues = []
for e in log:
    t = e['t'] / 1000 - t0
    if e['type'] == 'narr':
        s = load(f"{e['key']}.wav")
        s *= TARGET / active_rms(s)
        place(s, t)
        for a, b, text in json.load(open(f"{e['key']}.json")):
            cues.append((t + a, t + b, text))
    elif e['type'] == 'speak':
        path = os.path.join(ROOT, e['src'].lstrip('/'))
        s = load(path)
        clip_len_full = len(s) / SR
        s *= APP / active_rms(s)
        # Closing the card stops the voice: cut the clip where the app stopped it, with a short fade.
        stop = next((x['t'] / 1000 - t0 for x in log if x['type'] == 'stop' and x['src'] == e['src'] and x['t'] > e['t']), None)
        if stop is not None and stop - t < len(s) / SR:
            k = max(0, int((stop - t) * SR))
            f = min(k, int(0.06 * SR))
            s = s[:k].copy()
            if f:
                s[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
        place(s, t)
        lang, text = VOICE.get(e['src'], ('', ''))
        name = {'hi': 'Hindi', 'mr': 'Marathi', 'en': 'English'}.get(lang, '')
        if text:
            if stop is not None and stop - t < clip_len_full - 0.05:
                text = ' '.join(re.split(r'(?<=[.।])\s+', text)[:2])   # item, then bin and stream
            cues.append((t, t + len(s) / SR, f'[Sahi Dabba, in {name}] {text}'))
mix = mix[:int(dur * SR)]
peak = float(np.abs(mix).max())
if peak > 0.89:          # soft safety: scale down rather than clip
    mix *= 0.89 / peak
pcm = (np.clip(mix, -1, 1) * 32767).astype('<i2')
with wave.open('mix.wav', 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())

subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', 'video.mp4', '-i', 'mix.wav',
                '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000', '-ac', '2',
                '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', OUT], check=True)


# ------------------------------------------------------------------ captions
def stamp(s):
    h, s = divmod(s, 3600); m, s = divmod(s, 60)
    return f'{int(h):02d}:{int(m):02d}:{s:06.3f}'.replace('.', ',')


def split_long(a, b, text, limit=78):
    """Long sentences become two captions, split at the comma nearest the middle."""
    if len(text) <= limit:
        return [(a, b, text)]
    mid = len(text) / 2
    cuts = [m.end() for m in re.finditer(r'[,:;] ', text)] or [m.end() for m in re.finditer(r' ', text)]
    c = min(cuts, key=lambda x: abs(x - mid))
    x = a + (b - a) * c / len(text)
    return split_long(a, x, text[:c].strip(), limit) + split_long(x, b, text[c:].strip(), limit)


srt, n = [], 1
for a, b, text in sorted(cues):
    for x, y, part in split_long(a, b, text):
        srt.append(f'{n}\n{stamp(x)} --> {stamp(y)}\n{part}\n')
        n += 1
open(OUT.replace('.mp4', '.srt'), 'w').write('\n'.join(srt))
vtt = 'WEBVTT\n\n' + '\n'.join(re.sub(r'(\d\d:\d\d:\d\d),(\d\d\d)', r'\1.\2', c) for c in srt)
open(OUT.replace('.mp4', '.vtt'), 'w').write(vtt)

# chapters for the YouTube description, from when each panel appeared
marks = [(0.0, 'title')] + [(e['t'] / 1000 - t0, e.get('name') or e.get('id')) for e in log if e['type'] in ('panel', 'show') and (e.get('name') or e.get('id')) not in ('title', 'appLayer')]
json.dump({'duration': dur, 'marks': marks}, open('chapters.json', 'w'), indent=1)
print('wrote', OUT)
