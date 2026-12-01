"""Fetch more Commons candidates for folders that came out thin in review.

New files are numbered from 16 upward, so indices already in review.json keep pointing at the
same photos. Titles already fetched are skipped. Metadata is merged into candidates.json.
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from fetch_commons import OUT, get, search  # noqa: E402  (fetch_commons only runs its loop under __main__)

MORE = {
  'veg_peels': ['vegetable peelings', 'onion peel', 'carrot peelings', 'potato peelings'],
  'tea_leaves': ['tea leaves', 'loose leaf tea', 'brewed tea leaves'],
  'tea_bag': ['tea bag', 'teabag', 'used teabag'],
  'bones': ['chicken bone', 'fish bones', 'bone leftovers', 'meat bones'],
  'dry_leaves': ['fallen leaves', 'dead leaves', 'leaf litter', 'dried leaves'],
  'milk_pouch': ['milk sachet', 'bagged milk', 'milk bag', 'Amul milk'],
  'tin_can': ['empty tin can', 'food can', 'steel can', 'canned food can'],
  'tetra_pak': ['milk carton', 'juice box', 'drink carton', 'Tetra Brik'],
  'chips_packet': ['potato chips bag', 'snack packet', 'chips bag', 'crisps packet empty'],
  'disposable_plate': ['paper plate', 'areca leaf plate', 'plastic plate', 'disposable plates'],
  'clothes': ['pile of clothes', 'used clothing', 'folded clothes', 'old t-shirt'],
  'footwear': ['flip-flops', 'chappal', 'worn out shoes', 'pair of sneakers'],
  'ceramic': ['broken plate', 'broken mug', 'broken pottery', 'broken crockery'],
  'blister_pack': ['blister pack', 'pill blister', 'tablet strip'],
  'sachet': ['sachet', 'ketchup sachet', 'sachets', 'single-use sachet'],
  'phone': ['smartphone', 'broken smartphone', 'mobile phone', 'old cell phones'],
  'power_bank': ['power bank', 'USB battery pack', 'portable charger'],
  'cables': ['USB cable', 'charging cable', 'extension cord', 'electric cable coil'],
  'face_mask': ['discarded face mask', 'surgical mask on ground', 'face mask litter', 'N95 mask'],
  'pesticide': ['insecticide', 'mosquito spray', 'pesticide container', 'insect spray can'],
  'gadgets': ['TV remote control', 'computer mouse', 'calculator', 'old electronics'],
}

if __name__ == '__main__':
    only = sys.argv[1:]
    cpath = os.path.join(OUT, 'candidates.json')
    meta = json.load(open(cpath))
    for item, qs in MORE.items():
        if only and item not in only:
            continue
        have = meta.get(item, [])
        seen = {c['title'] for c in have}
        cands = []
        for q in qs:
            try:
                for c in search(q, 12):
                    if c['title'] not in seen and c['thumb']:
                        seen.add(c['title']); cands.append(c)
            except Exception as e:
                print('search failed', item, q, e)
            time.sleep(0.4)
        d = os.path.join(OUT, item); os.makedirs(d, exist_ok=True)
        start = max([16] + [int(c['file'].split('/')[1][:2]) + 1 for c in have if c.get('file')])
        added = 0
        for c in cands:
            if added >= 16:
                break
            j = start + added
            fn = os.path.join(d, f'{j:02d}.jpg')
            try:
                open(fn, 'wb').write(get(c['thumb'])); time.sleep(0.2)
            except Exception as e:
                print('skip', item, j, e); continue
            c['file'] = f'{item}/{j:02d}.jpg'; have.append(c); added += 1
        meta[item] = have
        print(item, '+', added, flush=True)
        json.dump(meta, open(cpath, 'w'), indent=1, ensure_ascii=False)
