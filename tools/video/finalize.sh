#!/bin/bash
# After record.py + build.py: put the demo on the About page and write the YouTube description.
set -e
cd "$(dirname "$0")"
ABOUT=../../about
# Web copy for the About page: smaller, still sharp.
ffmpeg -v error -y -i sahi-dabba-demo.mp4 -c:v libx264 -preset slow -crf 24 -c:a aac -b:a 128k -movflags +faststart $ABOUT/sahi-dabba-demo.mp4
cp sahi-dabba-demo.vtt $ABOUT/sahi-dabba-demo.vtt
ffmpeg -v error -y -ss 16.5 -i sahi-dabba-demo.mp4 -frames:v 1 -vf scale=1280:-1 -q:v 3 $ABOUT/img/video-poster.jpg
ls -la $ABOUT/sahi-dabba-demo.mp4 $ABOUT/sahi-dabba-demo.vtt $ABOUT/img/video-poster.jpg
python3 - <<'PY'
import json
c = json.load(open('chapters.json'))
at = {k: t for t, k in c['marks']}
# YouTube wants chapters of at least 10 s, so short scenes share one.
groups = [('The four-bin rule', 'title'), ('Point and know', 'scan'), ("Everyday items, and when it isn't sure", 'samples'),
          ('Hindi, Marathi, English', 'langs'), ("Search, and things that aren't waste", 'search'), ('Check a bin', 'audit'),
          ('On the phone, offline', 'private'), ('Measured accuracy', 'numbers')]
starts = [at[k] for _, k in groups] + [c['duration']]
for (name, _), a, b in zip(groups, starts, starts[1:]):
    if b - a < 10:
        print(f'warning: chapter "{name}" is only {b - a:.1f}s')
out = '\n'.join(f"{int(t // 60)}:{int(t % 60):02d} {name}" for (name, _), t in zip(groups, starts))
txt = open('youtube.md').read().replace('{CHAPTERS}', out)
open('youtube-final.md', 'w').write(txt)
print(out)
PY
