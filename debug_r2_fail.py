# -*- coding: utf-8 -*-
"""debug_r2_fail.py — in ly do that su khi tai thumb that bai (khong doan)."""
import json, os, urllib.request, collections
REPO = r'C:/tools/usdz-gallery'
PUB = 'https://pub-b7404cc75b7a49a6b2066f5758c25962.r2.dev'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'}

gal = json.load(open(os.path.join(REPO, 'gallery.json'), encoding='utf-8'))
dead = {}
p = os.path.join(REPO, '_thumb_dead.json')
if os.path.exists(p):
    dead = json.load(open(p, encoding='utf-8'))

todo = [e for e in gal['entries']
        if not (e.get('thumb') or '').startswith(PUB) and e['id'] not in dead]
print('con lai sau dead-list:', len(todo))
print('dead da ghi:', len(dead))
print()
c = collections.Counter()
for e in todo[:20]:
    u = (e.get('thumb') or '')
    host = u.split('/')[2] if '://' in u else '(none)'
    st = ''
    try:
        r = urllib.request.urlopen(urllib.request.Request(
            u.replace('http://', 'https://'), headers=UA), timeout=20)
        b = r.read()
        st = 'ok %d bytes' % len(b)
    except urllib.error.HTTPError as ex:
        st = 'HTTP %d' % ex.code
    except Exception as ex:
        st = type(ex).__name__ + ': ' + str(ex)[:40]
    c[st.split(' ')[0] + ' ' + (st.split(' ')[1] if ' ' in st else '')] += 1
    print('%-14s %-30s %s' % (host, e['id'], st))
print()
print(dict(c))
