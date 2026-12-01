"""Photos that are not waste (people, rooms, streets, screens, pets) to test the "not an item" gate."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from fetch_commons import get, search  # noqa: E402
OUT = os.path.join(os.path.dirname(__file__), '..', '..', 'raw', 'negatives')
Q = ['portrait of a man', 'portrait of a woman smiling', 'living room interior', 'city street India', 'laptop on desk', 'cat sitting', 'kitchen interior', 'bedroom interior', 'person standing', 'office desk']
if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    meta, j = [], 0
    for q in Q:
        for c in search(q, 4)[:3]:
            fn = os.path.join(OUT, f'{j:02d}.jpg')
            try:
                open(fn, 'wb').write(get(c['thumb'])); time.sleep(0.2)
            except Exception as e:
                print('skip', q, e); continue
            c['file'] = f'{j:02d}.jpg'; c['query'] = q; meta.append(c); j += 1
        time.sleep(0.5)
    json.dump(meta, open(os.path.join(OUT, 'candidates.json'), 'w'), indent=1, ensure_ascii=False)
    print(j, 'negatives')
