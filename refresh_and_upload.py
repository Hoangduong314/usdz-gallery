# -*- coding: utf-8 -*-
"""refresh_and_upload.py — crawl lai kenh de LAM MOI URL thumb (Telegram cap link tam,
link cu 404 theo nhom thoi gian) roi tai ngay len R2.

Van de goc: 20.176 entry con lai co thumb la URL cdn*.telesco.pe da het han. Phai
crawl lai trang t.me/s/<kenh> de lay URL tuoi, tai NGAY (URL chi song vai gio), roi up R2.

Chay: python refresh_and_upload.py --lo 300      (300 anh/luot)
      python refresh_and_upload.py --lo 0        (tat ca, co the rat lau)
"""
import io, importlib, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

REPO = r'C:/tools/usdz-gallery'
spec = importlib.util.spec_from_file_location('sync', os.path.join(REPO, 'sync.py'))
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)
sys.path.insert(0, REPO)
import r2_upload_thumbs as R

UA = R.UA
gal_path = os.path.join(REPO, 'gallery.json')
dead_path = os.path.join(REPO, '_thumb_dead.json')
PUB = R.PUB


def arg(name, default=None):
    for i, a in enumerate(sys.argv):
        if a == name and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return default


def main():
    lo = int(arg('--lo', '300') or 300)
    gal = json.load(open(gal_path, encoding='utf-8'))
    dead = {}
    if os.path.exists(dead_path):
        try:
            dead = json.load(open(dead_path, encoding='utf-8'))
        except Exception:
            dead = {}
    todo = [e for e in gal['entries']
            if not (e.get('thumb') or '').startswith(PUB) and e['id'] not in dead]
    print('can tai:', len(todo), '| dead da ghi:', len(dead))
    if not todo:
        print('HOAN TAT')
        return
    batch = todo if lo <= 0 else todo[:lo]
    by_ch = {}
    for e in batch:
        by_ch.setdefault(e.get('ch'), set()).add(int(str(e['id']).rsplit(':', 1)[1]))

    fresh = {}
    for ch, ids in by_ch.items():
        lo_id, hi_id = min(ids), max(ids)
        print('crawl %s: %d ids (%d..%d)' % (ch, len(ids), lo_id, hi_id), flush=True)
        got = {}
        before = hi_id + 20
        for _ in range(200):
            try:
                page = sync.parse_page(ch, sync.fetch('https://t.me/s/%s?before=%d' % (ch, before)))
            except Exception as ex:
                print('  page err', str(ex)[:50]); time.sleep(3); continue
            if not page:
                break
            for m in page:
                if m.get('thumb') and m['id'] in ids:
                    got.setdefault(m['id'], m)
            before = min(m['id'] for m in page)
            if before <= lo_id:
                break
            time.sleep(0.25)
        for k, v in got.items():
            fresh['%s:%d' % (ch, k)] = v['thumb']
        print('  lay duoc URL tuoi:', len(got), '/', len(ids), flush=True)

    s3, bucket = R.s3_client()
    ok = fail = 0
    tout = 0
    t0 = time.time()

    def work(e):
        url = fresh.get(e['id'])
        if not url:
            return e['id'], 'no_fresh_url', 0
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
            return e['id'], str(ex)[:40], 0

    with ThreadPoolExecutor(max_workers=R.WORKERS) as ex:
        for i, (eid, st, n) in enumerate(ex.map(work, batch), 1):
            if st == 'ok':
                ok += 1; tout += n
            else:
                fail += 1
                dead[eid] = st
            if i % 100 == 0:
                print('[%d/%d] ok=%d fail=%d | %.1f/s | %.1fMB'
                      % (i, len(batch), ok, fail, i / (time.time() - t0), tout / 1e6), flush=True)
    json.dump(dead, open(dead_path, 'w', encoding='utf-8'), indent=0)
    print('XONG %.0fs ok=%d fail=%d | %.1fMB' % (time.time() - t0, ok, fail, tout / 1e6))
    R.rebuild()


if __name__ == '__main__':
    main()
