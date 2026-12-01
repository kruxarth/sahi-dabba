"""Collect candidate reference photos per item from Wikimedia Commons (thumbnails + licence metadata).

Every candidate is reviewed by eye before it is used; see review.json.
"""
import json, os, re, sys, time, urllib.parse, urllib.request

OUT = os.path.join(os.path.dirname(__file__), '..', '..', 'raw', 'commons')
UA = {'User-Agent': 'SahiDabba-eval/0.1 (open-source student project; reference photos for accuracy tests)'}
Q = {
  'banana_peel': ['banana peel'], 'veg_peels': ['vegetable peels', 'potato peels'], 'leftover_food': ['leftover food', 'food waste plate'],
  'tea_leaves': ['used tea leaves'], 'tea_bag': ['used tea bag'], 'eggshells': ['egg shells'], 'flowers': ['marigold garland', 'wilted flowers'],
  'coconut_shell': ['coconut shell'], 'bones': ['chicken bones'], 'dry_leaves': ['dry leaves pile'],
  'milk_pouch': ['milk packet', 'milk pouch'], 'pet_bottle': ['plastic water bottle', 'PET bottle'], 'glass_bottle': ['empty glass bottle'],
  'broken_glass': ['broken glass'], 'alu_can': ['aluminium can', 'soda can'], 'tin_can': ['tin can'], 'newspaper': ['old newspapers', 'newspaper'],
  'cardboard': ['cardboard box'], 'paper': ['crumpled paper'], 'tetra_pak': ['tetra pak carton', 'juice carton'], 'chips_packet': ['crisp packet', 'chips packet'],
  'plastic_bag': ['plastic carry bag', 'plastic bag'], 'plastic_container': ['plastic food container'], 'thermocol': ['polystyrene foam packaging', 'styrofoam'],
  'paper_cup': ['paper cup'], 'disposable_plate': ['disposable plate'], 'pizza_box': ['pizza box'], 'clothes': ['old clothes pile'], 'footwear': ['old slippers', 'old shoes'],
  'foil': ['aluminium foil'], 'toothbrush': ['toothbrush'], 'toothpaste_tube': ['toothpaste tube'], 'ceramic': ['broken cup', 'broken ceramic'],
  'blister_pack': ['empty blister pack'], 'egg_tray': ['egg tray'], 'sachet': ['shampoo sachet'], 'straws': ['plastic straws'], 'bottle_caps': ['bottle caps'],
  'sanitary_pad': ['sanitary pad', 'sanitary napkin'], 'diaper': ['disposable diaper', 'nappy'], 'tampon': ['tampon'], 'condom': ['condom'], 'face_mask': ['used face mask', 'surgical mask'],
  'battery': ['AA batteries', 'used batteries'], 'cfl': ['compact fluorescent lamp'], 'tube_light': ['fluorescent tube'], 'led_bulb': ['LED light bulb'],
  'medicines': ['tablets pills', 'expired medicine'], 'thermometer': ['mercury thermometer'], 'paint_can': ['paint can'], 'pesticide': ['insecticide spray', 'pesticide bottle'],
  'syringe': ['syringe'], 'phone': ['old mobile phone'], 'charger': ['phone charger'], 'cables': ['electrical cables tangle'], 'earphones': ['earphones'],
  'power_bank': ['power bank'], 'button_cell': ['button cell'],
}

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

def search(q, n):
    p = {'action': 'query', 'format': 'json', 'generator': 'search', 'gsrsearch': q + ' filetype:bitmap', 'gsrnamespace': 6,
         'gsrlimit': n, 'prop': 'imageinfo', 'iiprop': 'url|extmetadata|mime', 'iiurlwidth': 448}
    d = json.loads(get('https://commons.wikimedia.org/w/api.php?' + urllib.parse.urlencode(p)))
    pages = sorted(d.get('query', {}).get('pages', {}).values(), key=lambda x: x.get('index', 0))
    out = []
    for pg in pages:
        ii = (pg.get('imageinfo') or [{}])[0]
        if ii.get('mime') not in ('image/jpeg', 'image/png', 'image/webp'):
            continue
        m = ii.get('extmetadata', {})
        val = lambda k: re.sub(r'<[^>]+>', '', (m.get(k) or {}).get('value', '')).strip()
        out.append({'title': pg['title'], 'thumb': ii.get('thumburl'), 'page': ii.get('descriptionurl'),
                    'license': val('LicenseShortName'), 'artist': val('Artist')[:120]})
    return out

if __name__ == '__main__':
    meta = {}
    os.makedirs(OUT, exist_ok=True)
    for item, qs in Q.items():
        seen, cands = set(), []
        for i, q in enumerate(qs):
            for c in search(q, 12 if i == 0 else 8):
                if c['title'] not in seen and c['thumb']:
                    seen.add(c['title']); cands.append(c)
            time.sleep(0.3)
        d = os.path.join(OUT, item); os.makedirs(d, exist_ok=True)
        keep = []
        for j, c in enumerate(cands[:16]):
            fn = os.path.join(d, f'{j:02d}.jpg')
            if not os.path.exists(fn):
                try:
                    open(fn, 'wb').write(get(c['thumb'])); time.sleep(0.15)
                except Exception as e:
                    print('skip', item, j, e); continue
            c['file'] = f'{item}/{j:02d}.jpg'; keep.append(c)
        meta[item] = keep
        print(item, len(keep), flush=True)
    json.dump(meta, open(os.path.join(OUT, 'candidates.json'), 'w'), indent=1, ensure_ascii=False)
