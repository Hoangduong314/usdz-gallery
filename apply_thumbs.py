# -*- coding: utf-8 -*-
"""apply_thumbs.py — crawl cua so moi (anh gui bo sung nam o DUOI moi) va gan `thumb`
vao gallery.json LOCAL, roi ghi sidecar gallery_nothumb.json.

Chi lay ANH + TAG, khong dong gi den file glb/name cua entry da co.

Chay: python apply_thumbs.py [--pages 40]
"""
import json, os, sys, time, importlib.util

REPO = r'C:/tools/usdz-gallery'
GAL = os.path.join(REPO, 'gallery.json')
SIDE = os.path.join(REPO, 'gallery_nothumb.json')

spec = importlib.util.spec_from_file_location('sync', os.path.join(REPO, 'sync.py'))
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)

pages = 40
for i, a in enumerate(sys.argv):
    if a == '--pages' and i + 1 < len(sys.argv):
        pages = int(sys.argv[i + 1])

gal = json.load(open(GAL, encoding='utf-8'))
hd = {int(e['id'].split(':')[1]): e for e in gal['entries'] if e.get('ch') == 'hd_usdz'}
hid = [e for e in gal['entries'] if e.get('ch') != 'hd_usdz']
known_max = max(hd)
print('gallery hd:', len(hd), '| max:', known_max)

msgs = sync.crawl_channel('hd_usdz', stop_below=known_max - 60, pages=pages)
if not msgs:
    print('crawl rong — mang loi, thu lai sau')
    sys.exit(1)
by_id = {m['id']: m for m in msgs}
print('crawled:', len(msgs), min(by_id), '..', max(by_id))

# 1. cap (photo -> reply glb) : CHI lay thumb, khong can reply nam trong window
photo_by_glb = {}
for m in msgs:
    if m.get('thumb') and m.get('reply'):
        photo_by_glb.setdefault(m['reply'], m)

fixed = 0
for g, e in hd.items():
    if e.get('thumb'):
        continue
    ph = photo_by_glb.get(g)
    if not ph and by_id.get(g) and by_id[g].get('thumb'):
        ph = by_id[g]
    if ph:
        e['thumb'] = ph['thumb']
        fixed += 1
print('gan thumb:', fixed)

# 2. entry MOI trong window (bai vua dang sau known_max) — chi nhan bai CO anh
added = 0
by_id_sorted = sorted(msgs, key=lambda x: x['id'])
consumed = set()
fresh = {}
for m in by_id_sorted:
    if m['thumb'] and m['reply'] and m['reply'] in by_id and by_id[m['reply']].get('doc'):
        d = by_id[m['reply']]
        consumed.add(d['id'])
        fresh[m['id']] = sync.entry_hdusdz(m, d)
for m in by_id_sorted:
    if m.get('doc') and m['id'] not in consumed and m['thumb']:
        fresh[m['id']] = fresh.get(m['id']) or sync.entry_hdusdz(m, None)
for k, v in fresh.items():
    if k not in hd:
        hd[k] = v
        added += 1
print('entry moi (co anh):', added)

# 3. tach: trang chi co anh, con lai vao sidecar
shown = [e for e in hd.values() if e.get('thumb')]
hidden = [e for e in hd.values() if not e.get('thumb')]
print('trang:', len(shown), '| an (khong anh):', len(hidden))

entries = hid + shown
order = {'mine': 0, 'ext': 1}
entries.sort(key=lambda e: (order.get(e.get('tab'), 9),
                            -int(str(e['id']).rsplit(':', 1)[1])))
with open(GAL, 'w', encoding='utf-8') as f:
    meta = {'updated': int(time.time()), 'count': len(entries),
            'tabs': ['mine', 'ext'],
            'tab_labels': {'mine': '🗂 Thư viện của tôi', 'ext': '📺 Kênh khác'}}
    head = json.dumps(meta, ensure_ascii=False)[:-1].rstrip()
    f.write(head + ',"entries":[\n')
    f.write(',\n'.join(json.dumps(e, ensure_ascii=False) for e in entries))
    f.write('\n]}')
if hidden:
    with open(SIDE, 'w', encoding='utf-8') as sf:
        json.dump({'updated': int(time.time()), 'count': len(hidden), 'entries': hidden},
                  sf, ensure_ascii=False)

chk = json.load(open(GAL, encoding='utf-8'))
assert chk['count'] == len(chk['entries']), 'round-trip mismatch'
print('WROTE gallery.json:', chk['count'], 'entries | sidecar:', len(hidden))
