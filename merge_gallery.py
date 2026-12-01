# -*- coding: utf-8 -*-
"""merge_gallery.py — union gallery.json LOCAL + REMOTE (Actions) roi tach sidecar.

Dung khi push bi tu choi: runner GitHub Actions da commit truoc. KHONG duoc reset --hard
de lay remote (se mat entry chi co o local); phai union theo id, uu tien ban CO thumb.

Chay: python merge_gallery.py <remote_gallery.json> <local_gallery.json> [<local_sidecar.json>]
"""
import json, os, sys, time

REPO = r'C:/tools/usdz-gallery'
OUT = os.path.join(REPO, 'gallery.json')
SIDE = os.path.join(REPO, 'gallery_nothumb.json')

remote = json.load(open(sys.argv[1], encoding='utf-8'))
local = json.load(open(sys.argv[2], encoding='utf-8'))
side = None
if len(sys.argv) > 3 and os.path.exists(sys.argv[3]):
    side = json.load(open(sys.argv[3], encoding='utf-8'))

idx = {}
def key(e):
    return e['id']

def better(a, b):
    """Chon ban tot hon: co thumb, roi co glb, roi nhieu truong hon."""
    if not a: return b
    if not b: return a
    if bool(b.get('thumb')) != bool(a.get('thumb')):
        return b if b.get('thumb') else a
    if bool(b.get('glb')) != bool(a.get('glb')):
        return b if b.get('glb') else a
    return b if len(str(b)) > len(str(a)) else a

n_rem = n_loc = n_side = 0
for src, tag in ((remote.get('entries', []), 'rem'),
                 (local.get('entries', []), 'loc'),
                 (side.get('entries', []) if side else [], 'side')):
    for e in src:
        k = key(e)
        if k in idx:
            idx[k] = better(idx[k], e)
        else:
            idx[k] = e
        if tag == 'rem': n_rem += 1
        elif tag == 'loc': n_loc += 1
        else: n_side += 1
print('remote=%d local=%d sidecar=%d -> union=%d' % (n_rem, n_loc, n_side, len(idx)))

hd = [e for e in idx.values() if e.get('ch') == 'hd_usdz']
ext = [e for e in idx.values() if e.get('ch') != 'hd_usdz']
shown = [e for e in hd if e.get('thumb')]
hidden = [e for e in hd if not e.get('thumb')]
print('hd=%d (co anh %d, an %d) | ext=%d' % (len(hd), len(shown), len(hidden), len(ext)))

entries = ext + shown
order = {'mine': 0, 'ext': 1}
entries.sort(key=lambda e: (order.get(e.get('tab'), 9),
                            -int(str(e['id']).rsplit(':', 1)[1])))
with open(OUT, 'w', encoding='utf-8') as f:
    meta = {'updated': int(time.time()), 'count': len(entries),
            'tabs': ['mine', 'ext'],
            'tab_labels': {'mine': '🗂 Thư viện của tôi', 'ext': '📺 Kênh khác'}}
    f.write(json.dumps(meta, ensure_ascii=False)[:-1].rstrip() + ',"entries":[\n')
    f.write(',\n'.join(json.dumps(e, ensure_ascii=False) for e in entries))
    f.write('\n]}')
if hidden:
    with open(SIDE, 'w', encoding='utf-8') as sf:
        json.dump({'updated': int(time.time()), 'count': len(hidden), 'entries': hidden},
                  sf, ensure_ascii=False)
chk = json.load(open(OUT, encoding='utf-8'))
assert chk['count'] == len(chk['entries']), 'round-trip mismatch'
print('WROTE:', chk['count'], 'entries | sidecar:', len(hidden))
