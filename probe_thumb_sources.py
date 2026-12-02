# -*- coding: utf-8 -*-
"""probe_thumb_sources.py — do xem bao nhieu thumb con lai tai duoc that su.

Ket qua quyet dinh: tai tiep, hay phai crawl lai kenh de lam moi URL (Telegram cap
link tam, link cu 404).
"""
import json, os, random, urllib.request
from concurrent.futures import ThreadPoolExecutor

REPO = r'C:/tools/usdz-gallery'
PUB = 'https://pub-b7404cc75b7a49a6b2066f5758c25962.r2.dev'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'}

gal = json.load(open(os.path.join(REPO, 'gallery.json'), encoding='utf-8'))
todo = [e for e in gal['entries'] if not (e.get('thumb') or '').startswith(PUB)]
print('con lai:', len(todo))
random.seed(11)
smp = random.sample(todo, min(60, len(todo)))


def probe(e):
    u = (e.get('thumb') or '').replace('http://', 'https://')
    if not u.startswith('https://'):
        return 'no_url'
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=25)
        n = len(r.read())
        return 'ok_%s' % ('big' if n > 2000 else 'tiny')
    except urllib.error.HTTPError as ex:
        return 'http_%d' % ex.code
    except Exception:
        return 'err'


import collections
c = collections.Counter()
with ThreadPoolExecutor(max_workers=10) as ex:
    for st in ex.map(probe, smp):
        c[st] += 1
print('mau', len(smp), '->', dict(c))
ok = sum(v for k, v in c.items() if k.startswith('ok_'))
print('=> tai duoc: %d/%d (%.0f%%)' % (ok, len(smp), 100 * ok / len(smp)))
print('=> uoc con tai duoc tong: ~%d anh' % int(len(todo) * ok / len(smp)))
