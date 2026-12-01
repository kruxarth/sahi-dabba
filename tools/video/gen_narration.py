"""Narration for the demo video in a designed narrator voice (VoiceStudio profile 5ca5a001:
male, middle-aged, low pitch, Indian accent; not a real person's voice).

narration.json rows are [key, caption, spoken?]: the spoken form spells numbers and names out
for the voice, the caption keeps them as written. Long lines make the model drift into silence,
so every sentence is rendered on its own (parts/<key>_<i>.wav), trimmed, and joined with a short
pause into <key>.wav; <key>.json keeps each sentence's start and end for the captions.

Re-runnable: finished parts are skipped. Usage: python3 gen_narration.py [--seed key_i=N ...] [key ...]
"""
import json, os, re, subprocess, sys, time, wave

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
os.makedirs('parts', exist_ok=True)
PROFILE = os.environ.get('VS_PROFILE', '5ca5a001')
GAP = 0.34          # pause between sentences, seconds
SR = 24000

seeds, only = {}, set()
args = sys.argv[1:]
while args:
    a = args.pop(0)
    if a == '--seed':
        k, v = args.pop(0).split('=')
        seeds[k] = int(v)
    else:
        only.add(a)


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.?!])\s+', text.strip()) if s.strip()]


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def render(text, out, seed):
    # Pace it explicitly: about 2.9 words a second plus room for each comma.
    words = len(text.split())
    pauses = sum(text.count(c) for c in ',:;')
    dur = round(words / 2.9 + 0.2 * pauses + 0.3, 2)
    t0 = time.time()
    r = sh(['curl', '-s', '-m', '600', '-X', 'POST', 'http://127.0.0.1:3900/generate',
            '--form-string', f'text={text}', '--form-string', 'language=en',
            '--form-string', f'profile_id={PROFILE}', '--form-string', 'num_step=24',
            '--form-string', f'duration={dur}', '--form-string', f'seed={seed}',
            '-o', out, '-w', '%{http_code}'])
    print(f'  {out} http={r.stdout} target {dur}s in {time.time() - t0:.0f}s', flush=True)


def trimmed(path):
    """The take with its leading and trailing silence cut, as mono float PCM at SR."""
    af = ('silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.04,'
          'areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.06,areverse')
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-af', af, '-f', 's16le', '-ac', '1', '-ar', str(SR), '-'],
                         capture_output=True, check=True).stdout
    return raw


rows = json.load(open('narration.json'))
for row in rows:
    key, caption = row[0], row[1]
    spoken = row[2] if len(row) > 2 else row[1]
    if only and key not in only:
        continue
    said, shown = sentences(spoken), sentences(caption)
    assert len(said) == len(shown), f'{key}: spoken and caption split differently'
    parts = []
    for i, s in enumerate(said):
        p = f'parts/{key}_{i}.wav'
        seed = seeds.get(f'{key}_{i}')
        if seed is not None or not (os.path.exists(p) and os.path.getsize(p) > 5000):
            render(s, p, seed if seed is not None else 11)
        parts.append(p)
    pcm, cues, t = b'', [], 0.0
    gap = b'\x00\x00' * int(GAP * SR)
    for i, p in enumerate(parts):
        a = trimmed(p)
        d = len(a) / 2 / SR
        cues.append([round(t, 3), round(t + d, 3), shown[i]])
        pcm += a
        t += d
        if i < len(parts) - 1:
            pcm += gap
            t += GAP
    with wave.open(f'{key}.wav', 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
    json.dump(cues, open(f'{key}.json', 'w'))
    print(f'{key}: {len(parts)} sentences, {t:.2f}s', flush=True)
print('NARRATION DONE')
