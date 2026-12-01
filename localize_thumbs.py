# -*- coding: utf-8 -*-
"""localize_thumbs.py — tai thumbnail ve repo duoi dang WebP nho, thay URL Telegram
(link tam, het han -> 404) bang duong dan noi bo => khong bao gio chet.

Vi sao: Telegram chi cap link cdn*.telesco.pe tam thoi. Gallery crawl tu nhieu ngay
truoc nen phan lon thumb da 404 (do that 01/12/2026: hd_usdz con 200, kenh khac 404).

Chay:
  python localize_thumbs.py --plan                    # chi bao cao so luong
  python localize_thumbs.py --limit 200               # lam 200 anh
  python localize_thumbs.py --ch hd_usdz              # chi 1 kenh
  python localize_thumbs.py --rebuild-index           # chi sinh lai gallery.json tu cache

Ghi ra:
  thumbs/<ch>/<id>.webp        anh da thu nho
  gallery.json                 thumb = "thumbs/<ch>/<id>.webp" (tuong doi)
"""
import io, json, os, sys, time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

REPO = r'C:/tools/usdz-gallery'
GAL = os.path.join(REPO, 'gallery.json')
SIDE = os.path.join(REPO, 'gallery_nothumb.json')
TDIR = os.path.join(REPO, 'thumbs')
UA = {'User-Agent': 'Mozilla/5.0'}
W, Q = 480, 72
WORKERS = 8
REPO_SLUG = 'Hoangduong314/usdz-gallery'


def arg(name, default=None):
    for i, a in enumerate(sys.argv):
        if a == name and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
        if a.startswith(name + '='):
            return a.split('=', 1)[1]
    return default


def relpath(ch, eid):
    return 'thumbs/%s/%s.webp' % (ch, str(eid).replace(':', '_'))


def fetch_one(job):
    """Tra (eid, relpath|None, bytes_in, bytes_out)."""
    e, ch = job
    eid = e['id']
    dst = os.path.join(REPO, relpath(ch, eid).replace('/', os.sep))
    if os.path.exists(dst) and os.path.getsize(dst) > 500:
        return eid, relpath(ch, eid), 0, 0, 'cached'
    url = (e.get('thumb') or '').replace('http://', 'https://')
    if not url.startswith('https://cdn'):
        return eid, None, 0, 0, 'not_tg'
    for attempt in range(3):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA),
                                         timeout=45).read()
            from PIL import Image
            im = Image.open(io.BytesIO(raw)).convert('RGB')
            im.thumbnail((W, W), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, 'WEBP', quality=Q, method=4)
            data = buf.getvalue()
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'wb') as f:
                f.write(data)
            return eid, relpath(ch, eid), len(raw), len(data), 'ok'
        except Exception as ex:
            if attempt == 2:
                return eid, None, 0, 0, str(ex)[:40]
            time.sleep(2 * (attempt + 1))


def cdn_url(rp):
    """jsDelivr phuc vu file tu repo GitHub: mien phi, KHONG gioi han bang thong va
    khong tinh vao han muc 100GB/thang cua GitHub Pages.
    Thay cho R2 (can the + token) — khong can dang ky gi them."""
    return 'https://cdn.jsdelivr.net/gh/%s@main/%s' % (REPO_SLUG, rp)


def rebuild_index():
    """Sinh lai gallery.json: thumb = URL jsDelivr neu file da tai, nguoc lai giu URL cu."""
    for path in (GAL, SIDE):
        if not os.path.exists(path):
            continue
        d = json.load(open(path, encoding='utf-8'))
        n = 0
        for e in d['entries']:
            rp = relpath(e.get('ch'), e['id'])
            if os.path.exists(os.path.join(REPO, rp.replace('/', os.sep))):
                e['thumb'] = cdn_url(rp)
                n += 1
        d['updated'] = int(time.time())
        with open(path, 'w', encoding='utf-8') as f:
            meta = {k: d[k] for k in ('updated', 'count', 'tabs', 'tab_labels') if k in d}
            f.write(json.dumps(meta, ensure_ascii=False)[:-1].rstrip() + ',"entries":[\n')
            f.write(',\n'.join(json.dumps(x, ensure_ascii=False) for x in d['entries']))
            f.write('\n]}')
        print('%s: %d entry tro ve jsDelivr' % (os.path.basename(path), n))


def main():
    if '--rebuild-index' in sys.argv:
        rebuild_index()
        return
    ch_filter = arg('--ch')
    limit = int(arg('--limit', '0') or 0)
    gal = json.load(open(GAL, encoding='utf-8'))
    ents = [e for e in gal['entries'] if (not ch_filter or e.get('ch') == ch_filter)]
    todo = [(e, e['ch']) for e in ents if (e.get('thumb') or '').startswith('http')]
    print('can tai:', len(todo))
    if '--plan' in sys.argv:
        import collections
        c = collections.Counter(ch for _, ch in todo)
        for k, v in c.most_common(12):
            print('  %-22s %d' % (k, v))
        return
    if limit:
        todo = todo[:limit]
        print('luot nay:', len(todo))

    ok = cached = fail = 0
    tin = tout = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for i, (eid, rp, bi, bo, st) in enumerate(ex.map(fetch_one, todo), 1):
            if st == 'ok':
                ok += 1; tin += bi; tout += bo
            elif st == 'cached':
                cached += 1
            else:
                fail += 1
            if i % 50 == 0:
                el = time.time() - t0
                print('[%d/%d] ok=%d cached=%d fail=%d | %.1f anh/s | giam %.0f%%'
                      % (i, len(todo), ok, cached, fail, i / el,
                         100 * (1 - tout / tin) if tin else 0), flush=True)
    print('XONG %.0fs ok=%d cached=%d fail=%d | tai %.1fMB -> luu %.1fMB'
          % (time.time() - t0, ok, cached, fail, tin / 1e6, tout / 1e6))
    rebuild_index()


if __name__ == '__main__':
    main()
