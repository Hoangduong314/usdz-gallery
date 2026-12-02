# -*- coding: utf-8 -*-
"""crawl_refresh_all.py — crawl TOAN BO kenh mot lan tu duoi len, luu URL thumb tuoi
vao _thumb_urls.json, roi tai + upload R2 theo dot.

Vi sao: URL Telegram chi song vai gio. Tai tung nhom nho (400 id) phai crawl lai tu dau
moi lan -> 215 trang cho 400 anh (loi that: 20 phut chua xong 400 anh).
Crawl MOT lan tu 22k msg (~1100 trang, ~25 phut) lay tat ca URL, roi upload song song.

Chay: python crawl_refresh_all.py --crawl      (chi crawl, luu _thumb_urls.json)
      python crawl_refresh_all.py --upload 500 (upload 500 anh tu cache URL)
"""
import io, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor

REPO = r'C:/tools/usdz-gallery'
sys.path.insert(0, REPO)
import importlib.util
spec = importlib.util.spec_from_file_location('sync', os.path.join(REPO, 'sync.py'))
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)
import r2_upload_thumbs as R

URLS = os.path.join(REPO, '_thumb_urls.json')
GAL = os.path.join(REPO, 'gallery.json')
DEAD = os.path.join(REPO, '_thumb_dead.json')
PUB = R.PUB


def arg(name, default=None):
    for i, a in enumerate(sys.argv):
        if a == name and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
        if a.startswith(name + '='):
            return a.split('=', 1)[1]
    return default


def crawl_all():
    gal = json.load(open(GAL, encoding='utf-8'))
    need = {e['id'] for e in gal['entries'] if not (e.get('thumb') or '').startswith(PUB)}
    print('can URL tuoi cho', len(need), 'entry')
    have = {}
    if os.path.exists(URLS):
        try:
            have = json.load(open(URLS, encoding='utf-8'))
        except Exception:
            have = {}
    # chi crawl khi con thieu
    missing = {i for i in need if i not in have}
    print('da co URL:', len(have), '| con thieu:', len(missing))
    if not missing:
        print('du URL roi'); return
    # Crawl TUNG KENH (38 kênh, không chỉ hd_usdz): mỗi kênh crawl từ id cao nhất
    # xuống thấp nhất của các entry còn thiếu URL trong chính kênh đó.
    by_ch = {}
    for i in missing:
        ch = i.split(':')[0]
        by_ch.setdefault(ch, []).append(int(i.split(':')[1]))
    print('so kenh can crawl:', len(by_ch))
    t0 = time.time()
    for ch in sorted(by_ch, key=lambda c: -len(by_ch[c])):
        ids_c = sorted(by_ch[ch])
        lo_id, hi_id = ids_c[0], ids_c[-1]
        need_c = {'%s:%d' % (ch, k) for k in ids_c}
        print('[%s] %d ids (%d..%d) ~%d trang'
              % (ch, len(ids_c), lo_id, hi_id, (hi_id - lo_id) // 20 + 2), flush=True)
        before = hi_id + 20
        pages = 0
        got = 0
        while before > lo_id and pages < 900:
            try:
                page = sync.parse_page(ch, sync.fetch(
                    'https://t.me/s/%s?before=%d' % (ch, before)))
            except Exception as ex:
                print('  err', str(ex)[:45]); time.sleep(3); continue
            if not page:
                break
            for m in page:
                if m.get('thumb'):
                    k = '%s:%d' % (ch, m['id'])
                    if k in need_c and k not in have:
                        have[k] = m['thumb']
                        got += 1
            before = min(m['id'] for m in page)
            pages += 1
            if pages % 30 == 0:
                json.dump(have, open(URLS, 'w', encoding='utf-8'))
            time.sleep(0.2)
        json.dump(have, open(URLS, 'w', encoding='utf-8'))
        print('  -> %d trang, +%d URL (tong %d) %.0fs'
              % (pages, got, len(have), time.time() - t0), flush=True)
    print('XONG crawl: %d URL, %.0fs' % (len(have), time.time() - t0))
    return


def upload(n):
    have = json.load(open(URLS, encoding='utf-8'))
    dead = {}
    if os.path.exists(DEAD):
        try: dead = json.load(open(DEAD, encoding='utf-8'))
        except Exception: dead = {}
    gal = json.load(open(GAL, encoding='utf-8'))
    todo = [e for e in gal['entries']
            if not (e.get('thumb') or '').startswith(PUB) and e['id'] not in dead
            and e['id'] in have]
    print('co the tai:', len(todo))
    if n > 0:
        todo = todo[:n]
    s3, bucket = R.s3_client()
    ok = fail = 0; tout = 0; t0 = time.time()

    def work(e):
        url = have.get(e['id'])
        data = R.make_webp(url.replace('http://', 'https://'))
        if not data:
            return e['id'], 'fetch', 0
        key = R.key_of(e)
        try:
            s3.put_object(Bucket=bucket, Key=key, Body=data, ContentType='image/webp',
                          CacheControl='public, max-age=31536000, immutable')
            lp = os.path.join(R.CACHE, key.replace('/', os.sep))
            try:
                os.makedirs(os.path.dirname(lp), exist_ok=True)
                open(lp, 'wb').write(data)
            except OSError:
                pass
            return e['id'], 'ok', len(data)
        except Exception as ex:
            return e['id'], str(ex)[:35], 0

    with ThreadPoolExecutor(max_workers=R.WORKERS) as ex:
        for i, (eid, st, nb) in enumerate(ex.map(work, todo), 1):
            if st == 'ok':
                ok += 1; tout += nb
            else:
                fail += 1; dead[eid] = st
            if i % 100 == 0:
                print('[%d/%d] ok=%d fail=%d | %.1f/s | %.1fMB'
                      % (i, len(todo), ok, fail, i / (time.time() - t0), tout / 1e6), flush=True)
    json.dump(dead, open(DEAD, 'w', encoding='utf-8'), indent=0)
    print('XONG %.0fs ok=%d fail=%d | %.1fMB' % (time.time() - t0, ok, fail, tout / 1e6))
    R.rebuild()


if __name__ == '__main__':
    if '--crawl' in sys.argv:
        crawl_all()
    else:
        upload(int(arg('--upload', '0') or 0))
