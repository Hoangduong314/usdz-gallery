# -*- coding: utf-8 -*-
"""localize_r2_bulk.py — chuyen MOI thumb con tro Telegram CDN (cdn*.telesco.pe,
link het han -> 404 -> trang mat preview) sang R2.

Khac refresh_and_upload.py:
  * crawl toan kenh theo SHARD song song (nhieu moc `?before=` cung luc) => nhanh ~6-8x
  * nhan dien anh theo ca 2 cach: id bai = id msg photo, HOAC msg photo reply vao
    bai glb (glb_msg) => cuu duoc ca nhom truoc day bi danh 'no_url'
  * tai + up R2 NGAY khi URL tuoi vua lot ve (URL Telegram chi song vai gio)
  * state file de chay lai tiep, khong lam lai viec da xong

Chay: python localize_r2_bulk.py --workers 6 --dry
      python localize_r2_bulk.py            # lam that
"""
import importlib, importlib.util, json, os, queue, sys, threading, time, io, urllib.request
from concurrent.futures import ThreadPoolExecutor

REPO = r'C:/tools/usdz-gallery'
spec = importlib.util.spec_from_file_location('sync', os.path.join(REPO, 'sync.py'))
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)
sys.path.insert(0, REPO)
import r2_upload_thumbs as R

GAL = R.GAL
CH = 'hd_usdz'
PAGES_PER_SHARD = 400
STATE = os.path.join(REPO, '_localize_state.json')


def arg(name, default=None):
    for i, a in enumerate(sys.argv):
        if a == name and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
        if a.startswith(name + '='):
            return a.split('=', 1)[1]
    return default


def rebuild_thumbs():
    """thumb -> URL R2 cho entry da co file trong cache local (da up thanh cong)."""
    n = 0
    for path in (GAL, R.SIDE):
        if not os.path.exists(path):
            continue
        d = json.load(open(path, encoding='utf-8'))
        for e in d['entries']:
            key = R.key_of(e)
            lp = os.path.join(R.CACHE, key.replace('/', os.sep))
            if os.path.exists(lp) and os.path.getsize(lp) > 200:
                e['thumb'] = R.url_of(key)
                n += 1
        d['updated'] = int(time.time())
        with open(path, 'w', encoding='utf-8') as f:
            meta = {k: d[k] for k in ('updated', 'count', 'tabs', 'tab_labels') if k in d}
            f.write(json.dumps(meta, ensure_ascii=False)[:-1].rstrip() + ',"entries":[\n')
            f.write(',\n'.join(json.dumps(x, ensure_ascii=False) for x in d['entries']))
            f.write('\n]}')
        print('%s: %d thumb -> R2' % (os.path.basename(path), n), flush=True)
    return n


def main():
    dry = '--dry' in sys.argv
    nshard = int(arg('--workers', '6') or 6)
    gal = json.load(open(GAL, encoding='utf-8'))
    targets = {}
    for e in gal['entries']:
        if e.get('ch') != CH:
            continue
        if (e.get('thumb') or '').startswith(R.PUB):
            continue
        key = R.key_of(e)
        if os.path.exists(os.path.join(R.CACHE, key.replace('/', os.sep))):
            continue  # da co anh tren R2, chi can rebuild
        targets[e['id']] = e
    print('entry can lay anh tuoi:', len(targets), flush=True)
    if not targets:
        rebuild_thumbs()
        return

    ids = sorted(int(i.split(':')[1]) for i in targets)
    glb_ids = {}
    for e in targets.values():
        g = e.get('glb_msg')
        if g:
            glb_ids.setdefault(int(g), e['id'])
    lo_all = min(min(ids), min(glb_ids) if glb_ids else min(ids))
    hi_all = max(max(ids), max(glb_ids) if glb_ids else max(ids))
    span = hi_all - lo_all
    print('dai id %d..%d (%d) | shard=%d' % (lo_all, hi_all, span, nshard), flush=True)

    todo_ids = set(ids) | set(glb_ids)
    url_by_msg = {}       # msg id -> url anh tuoi
    reply_url = {}        # glb msg id -> url anh reply
    lock = threading.Lock()
    found = {}            # entry id -> url
    q = queue.Queue()
    stats = {'ok': 0, 'fail': 0, 'bytes': 0}
    stop = threading.Event()

    def resolve():
        """Tu url_by_msg/reply_url tim ra url cho entry con thieu."""
        with lock:
            for eid, e in targets.items():
                if eid in found:
                    continue
                mid = int(eid.split(':')[1])
                u = url_by_msg.get(mid)
                if not u:
                    g = e.get('glb_msg')
                    if g:
                        u = reply_url.get(int(g))
                if u:
                    found[eid] = u
                    q.put((e, u))

    def uploader():
        s3, bucket = R.s3_client()
        while True:
            item = q.get()
            if item is None:
                q.task_done()
                return
            e, url = item
            key = R.key_of(e)
            lp = os.path.join(R.CACHE, key.replace('/', os.sep))
            try:
                data = None
                if os.path.exists(lp) and os.path.getsize(lp) > 200:
                    data = open(lp, 'rb').read()
                else:
                    data = R.make_webp(url.replace('http://', 'https://'))
                if not data:
                    stats['fail'] += 1
                else:
                    s3.put_object(Bucket=bucket, Key=key, Body=data,
                                  ContentType='image/webp',
                                  CacheControl='public, max-age=31536000, immutable')
                    try:
                        os.makedirs(os.path.dirname(lp), exist_ok=True)
                        open(lp, 'wb').write(data)
                    except OSError:
                        pass
                    stats['ok'] += 1
                    stats['bytes'] += len(data)
            except Exception as ex:
                stats['fail'] += 1
                print('  up err', e['id'], str(ex)[:60], flush=True)
            if (stats['ok'] + stats['fail']) % 200 == 0:
                print('[up] ok=%d fail=%d %.1fMB' % (stats['ok'], stats['fail'],
                                                     stats['bytes'] / 1e6), flush=True)
            q.task_done()

    def shard(k):
        step = max(1, span // nshard + 1)
        hi = min(hi_all, lo_all + (k + 1) * step)
        lo = max(lo_all, lo_all + k * step)
        before = hi + 20
        pages = 0
        got = 0
        while pages < PAGES_PER_SHARD and not stop.is_set():
            url = 'https://t.me/s/%s?before=%d' % (CH, before)
            try:
                page = sync.parse_page(CH, sync.fetch(url))
            except Exception as ex:
                print('  shard%d page err %s' % (k, str(ex)[:50]), flush=True)
                time.sleep(3)
                continue
            if not page:
                break
            for m in page:
                if not m.get('thumb'):
                    continue
                if m['id'] in todo_ids:
                    with lock:
                        url_by_msg.setdefault(m['id'], m['thumb'])
                    got += 1
                if m.get('reply'):
                    with lock:
                        reply_url.setdefault(m['reply'], m['thumb'])
            resolve()
            before = min(m['id'] for m in page)
            pages += 1
            if pages % 25 == 0:
                print('  shard%d %d pages, before=%d, found=%d' % (k, pages, before, len(found)), flush=True)
            if before <= lo:
                break
            time.sleep(0.1)
        print('  shard%d xong: %d pages, url moi=%d' % (k, pages, got), flush=True)

    if dry:
        print('DRY: khong tai/up')
        return

    up = [threading.Thread(target=uploader, daemon=True) for _ in range(R.WORKERS)]
    for t in up:
        t.start()
    crawlers = [threading.Thread(target=shard, args=(k,), daemon=True) for k in range(nshard)]
    t0 = time.time()
    for t in crawlers:
        t.start()
    for t in crawlers:
        t.join()
    resolve()
    print('crawl xong %.0fs | entry co url=%d/%d' % (time.time() - t0, len(found), len(targets)), flush=True)
    q.join()
    stop.set()
    for _ in up:
        q.put(None)
    for t in up:
        t.join(timeout=60)
    print('XONG %.0fs | up ok=%d fail=%d | %.1fMB' % (time.time() - t0, stats['ok'],
                                                     stats['fail'], stats['bytes'] / 1e6), flush=True)
    left = len(targets) - len(found)
    print('khong tim duoc url tuoi:', left, flush=True)
    rebuild_thumbs()


if __name__ == '__main__':
    main()
