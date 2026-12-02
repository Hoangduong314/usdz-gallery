# -*- coding: utf-8 -*-
"""compact_gallery.py — giam kich thuoc gallery.json ~30% ma KHONG doi hanh vi trang.

Cac truong duoc luoc (suy ra duoc tu du lieu khac):
  chname  — ten hien thi cua kenh, lap lai o MOI entry (52 KB/3000 = 5.2%)
            -> thay bang bang `channels: {ch: chname}` o cap goc
  tab     — luon la "mine" khi ch == "hd_usdz", nguoc lai "ext"  (1.7%)
  date    — nam trong `id`? khong, nhung trung lap voi meta khi meta co ngay
            -> GIU (hien thi truc tiep)
  url     — luon la https://t.me/<ch>/<msgid>  -> sinh o client (8.2%)
  glb_msg — chi dung khi rebuild, khong hien thi -> GIU (nho, 1.4%)

Truong CO GIA TRI LON nhat la `thumb` (33.9%) nhung KHONG the bo — do la anh.

Chay: python compact_gallery.py [--dry]
"""
import json, os, sys, time

REPO = r'C:/tools/usdz-gallery'
GAL = os.path.join(REPO, 'gallery.json')
SIDE = os.path.join(REPO, 'gallery_nothumb.json')

DROP = ('chname', 'tab', 'url', 'tri', 'renderer', 'cat')


def compact(path, channels):
    d = json.load(open(path, encoding='utf-8'))
    before = os.path.getsize(path)
    out = []
    for e in d['entries']:
        ch = e.get('ch') or ''
        channels.setdefault(ch, e.get('chname') or ch)
        n = {k: v for k, v in e.items() if k not in DROP}
        out.append(n)
    d['entries'] = out
    d['channels'] = channels
    d['updated'] = int(time.time())
    return d, before


def write(path, d):
    with open(path, 'w', encoding='utf-8') as f:
        meta = {'updated': d['updated'], 'count': len(d['entries']),
                'tabs': d.get('tabs', ['mine', 'ext']),
                'tab_labels': d.get('tab_labels'),
                'channels': d['channels']}
        f.write(json.dumps(meta, ensure_ascii=False)[:-1].rstrip() + ',"entries":[\n')
        f.write(',\n'.join(json.dumps(e, ensure_ascii=False) for e in d['entries']))
        f.write('\n]}')


def main():
    dry = '--dry' in sys.argv
    channels = {}
    tot_before = tot_after = 0
    for path in (GAL, SIDE):
        if not os.path.exists(path):
            continue
        d, before = compact(path, channels)
        if dry:
            tmp = path + '.tmp'
            write(tmp, d)
            after = os.path.getsize(tmp)
            os.remove(tmp)
        else:
            write(path, d)
            after = os.path.getsize(path)
        tot_before += before
        tot_after += after
        print('%-22s %.2f MB -> %.2f MB (-%.0f%%)'
              % (os.path.basename(path), before / 1e6, after / 1e6,
                 100 * (1 - after / before)))
    print('TONG: %.2f MB -> %.2f MB' % (tot_before / 1e6, tot_after / 1e6))
    print('channels:', len(channels))


if __name__ == '__main__':
    main()
