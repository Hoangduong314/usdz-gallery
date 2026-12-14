# -*- coding: utf-8 -*-
"""r2_upload_thumbs.py — tai thumbnail (WebP 480px) len Cloudflare R2 va doi `thumb`
trong gallery.json sang URL R2.

R2 thay jsDelivr vi jsDelivr ToS cam dung lam image host cho hang nghin anh.
R2 free 10GB, egress 0d -> chua duoc ~850k anh o 12KB/anh.

Chay:
  python r2_upload_thumbs.py --plan                # bao cao, khong tai
  python r2_upload_thumbs.py --limit 500           # tai 500 anh
  python r2_upload_thumbs.py                       # tat ca
  python r2_upload_thumbs.py --rebuild             # chi doi thumb sang URL R2 (khong tai)
"""
import io, json, os, sys, time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

REPO = r'C:/tools/usdz-gallery'
GAL = os.path.join(REPO, 'gallery.json')
SIDE = os.path.join(REPO, 'gallery_nothumb.json')
CRED = r'C:\Users\KCCSHOPVN\r2_credentials.json'
CACHE = os.path.join(REPO, 'thumbs')          # cache local, khong can commit
PUB = 'https://pub-b7404cc75b7a49a6b2066f5758c25962.r2.dev'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'}
W, Q, WORKERS = 480, 72, 12


def arg(name, default=None):
    for i, a in enumerate(sys.argv):
        if a == name and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
        if a.startswith(name + '='):
            return a.split('=', 1)[1]
    return default


def key_of(e):
    return 'thumbs/%s/%s.webp' % (e.get('ch'), str(e['id']).replace(':', '_'))


def url_of(key):
    return '%s/%s' % (PUB, key)


def s3_client():
    import boto3
    from botocore.config import Config
    c = json.load(open(CRED))
    return boto3.client('s3', endpoint_url=c['endpoint'],
                        aws_access_key_id=c['access_key_id'],
                        aws_secret_access_key=c['secret_access_key'],
                        region_name='auto',
                        config=Config(signature_version='s3v4',
                                      s3={'addressing_style': 'path'},
                                      max_pool_connections=WORKERS + 4,
                                      connect_timeout=20, read_timeout=40,
                                      retries={'max_attempts': 3})), c['bucket']


def make_webp(url):
    """Tai anh goc -> WebP 480px. Tra bytes hoac None."""
    for att in range(3):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=45).read()
            from PIL import Image
            im = Image.open(io.BytesIO(raw)).convert('RGB')
            im.thumbnail((W, W), Image.LANCZOS)
            b = io.BytesIO()
            im.save(b, 'WEBP', quality=Q, method=4)
            return b.getvalue()
        except Exception:
            if att == 2:
                return None
            time.sleep(2 * (att + 1))


def main():
    if '--rebuild' in sys.argv:
        rebuild()
        return
    gal = json.load(open(GAL, encoding='utf-8'))
    todo = [e for e in gal['entries'] if not (e.get('thumb') or '').startswith(PUB)]
    print('can tai len R2:', len(todo))
    if '--plan' in sys.argv:
        import collections
        c = collections.Counter(e.get('ch') for e in todo)
        for k, v in c.most_common(10):
            print('  %-22s %d' % (k, v))
        return
    limit = int(arg('--limit', '0') or 0)
    # BO QUA entry da biet 404/hong: neu khong, `todo[:limit]` luon lay dung nhung entry
    # dau tien (đa 404) -> lap vo han, khong bao gio tien (loi that 02/12/2026: 37 lo
    # lien tiep khong them duoc anh nao).
    dead_path = os.path.join(REPO, '_thumb_dead.json')
    dead = {}
    if os.path.exists(dead_path):
        try:
            dead = json.load(open(dead_path, encoding='utf-8'))
        except Exception:
            dead = {}
    before = len(todo)
    todo = [e for e in todo if e['id'] not in dead]
    if before != len(todo):
        print('bo qua %d entry da biet hong -> %d con lai' % (before - len(todo), len(todo)))
    if limit:
        todo = todo[:limit]
        print('luot nay:', len(todo))
    if not todo:
        print('khong con gi de tai')
        rebuild()
        return

    s3, bucket = s3_client()
    ok = fail = 0
    tin = tout = 0
    t0 = time.time()

    def work(e):
        key = key_of(e)
        url = (e.get('thumb') or '').replace('http://', 'https://')
        if not url.startswith('https://'):
            return e['id'], None, 'no_url', 0, 0
        # tai tu cache local neu co
        lp = os.path.join(CACHE, key.replace('/', os.sep))
        data = None
        if os.path.exists(lp) and os.path.getsize(lp) > 200:
            data = open(lp, 'rb').read()
        else:
            orig = make_webp(url)
            if not orig:
                return e['id'], None, 'fetch', 0, 0
            data = orig
            try:
                os.makedirs(os.path.dirname(lp), exist_ok=True)
                open(lp, 'wb').write(data)
            except OSError:
                pass
        try:
            s3.put_object(Bucket=bucket, Key=key, Body=data,
                          ContentType='image/webp',
                          CacheControl='public, max-age=31536000, immutable')
            return e['id'], url_of(key), 'ok', len(data), len(data)
        except Exception as ex:
            return e['id'], None, str(ex)[:40], 0, 0

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for i, (eid, newurl, st, bi, bo) in enumerate(ex.map(work, todo), 1):
            if st == 'ok':
                ok += 1; tin += bi; tout += bo
            else:
                fail += 1
                if st in ('fetch', 'no_url'):
                    dead[eid] = st
            if i % 100 == 0:
                el = time.time() - t0
                print('[%d/%d] ok=%d fail=%d | %.1f anh/s | %.1fMB'
                      % (i, len(todo), ok, fail, i / el, tout / 1e6), flush=True)
    if dead:
        try:
            json.dump(dead, open(dead_path, 'w', encoding='utf-8'), indent=0)
        except OSError:
            pass
    print('XONG %.0fs ok=%d fail=%d | %.1fMB | dead=%d'
          % (time.time() - t0, ok, fail, tout / 1e6, len(dead)))
    rebuild()


def rebuild():
    """Doi thumb -> URL R2 neu object da co tren R2 (kiem theo cache local)."""
    n = 0
    for path in (GAL, SIDE):
        if not os.path.exists(path):
            continue
        d = json.load(open(path, encoding='utf-8'))
        for e in d['entries']:
            key = key_of(e)
            lp = os.path.join(CACHE, key.replace('/', os.sep))
            if os.path.exists(lp) and os.path.getsize(lp) > 200:
                e['thumb'] = url_of(key)
                n += 1
        d['updated'] = int(time.time())
        with open(path, 'w', encoding='utf-8') as f:
            meta = {k: d[k] for k in ('updated', 'count', 'tabs', 'tab_labels') if k in d}
            f.write(json.dumps(meta, ensure_ascii=False)[:-1].rstrip() + ',"entries":[\n')
            f.write(',\n'.join(json.dumps(x, ensure_ascii=False) for x in d['entries']))
            f.write('\n]}')
        print('%s: %d thumb -> R2' % (os.path.basename(path), n))


if __name__ == '__main__':
    main()
