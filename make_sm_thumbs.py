# -*- coding: utf-8 -*-
"""make_sm_thumbs.py — sinh anh preview nho 240px (thumbs_sm/) tren R2 tu cache 480px.

Muc dich: luoi gallery tai anh nho (240px) cho nhanh, anh 480px chi dung khi bam zoom.
Index.html tu doi URL: thumbs/... -> thumbs_sm/..., onerror quay lai anh 480px.

Chay: python make_sm_thumbs.py            # lam het phan chua co
      python make_sm_thumbs.py --check    # chi bao cao
"""
import io, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor

REPO = r'C:/tools/usdz-gallery'
sys.path.insert(0, REPO)
import r2_upload_thumbs as R

DONE = os.path.join(REPO, '_sm_done.json')
W, Q, WORKERS = 240, 68, 16


def sm_key(e):
    return 'thumbs_sm/%s/%s.webp' % (e.get('ch'), str(e['id']).replace(':', '_'))


def main():
    check = '--check' in sys.argv
    gal = json.load(open(R.GAL, encoding='utf-8'))
    done = set()
    if os.path.exists(DONE):
        try:
            done = set(json.load(open(DONE, encoding='utf-8')))
        except Exception:
            done = set()
    todo = [e for e in gal['entries']
            if (e.get('thumb') or '').startswith(R.PUB) and e['id'] not in done]
    print('bai can anh nho:', len(todo), '| da co:', len(done), flush=True)
    if check or not todo:
        return
    s3, bucket = R.s3_client()
    lock = __import__('threading').Lock()
    st = {'ok': 0, 'skip': 0, 'fail': 0, 'bytes': 0}
    t0 = time.time()

    def work(e):
        lp = os.path.join(R.CACHE, R.key_of(e).replace('/', os.sep))
        if not os.path.exists(lp) or os.path.getsize(lp) < 200:
            return e['id'], 'nosrc', 0
        try:
            from PIL import Image
            im = Image.open(lp).convert('RGB')
            im.thumbnail((W, W), Image.LANCZOS)
            b = io.BytesIO(); im.save(b, 'WEBP', quality=Q, method=4)
            data = b.getvalue()
            s3.put_object(Bucket=bucket, Key=sm_key(e), Body=data, ContentType='image/webp',
                          CacheControl='public, max-age=31536000, immutable')
            return e['id'], 'ok', len(data)
        except Exception as ex:
            return e['id'], 'err:' + str(ex)[:30], 0

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for i, (eid, status, n) in enumerate(ex.map(work, todo), 1):
            if status == 'ok':
                st['ok'] += 1; st['bytes'] += n
                with lock:
                    done.add(eid)
            elif status == 'nosrc':
                st['skip'] += 1
            else:
                st['fail'] += 1
            if i % 500 == 0:
                print('[%d/%d] ok=%d skip=%d fail=%d | %.1fMB | %.0fs'
                      % (i, len(todo), st['ok'], st['skip'], st['fail'], st['bytes'] / 1e6,
                         time.time() - t0), flush=True)
                with lock:
                    json.dump(sorted(done), open(DONE, 'w', encoding='utf-8'))
    json.dump(sorted(done), open(DONE, 'w', encoding='utf-8'))
    print('XONG ok=%d skip=%d fail=%d %.1fMB (%.0fs)'
          % (st['ok'], st['skip'], st['fail'], st['bytes'] / 1e6, time.time() - t0), flush=True)


if __name__ == '__main__':
    main()
