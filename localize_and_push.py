# -*- coding: utf-8 -*-
"""localize_and_push.py — job dinh ky: moi thumb con tro CDN Telegram duoc keo ve R2
va gallery.json duoc commit/push => trang GitHub Pages khong bao gio hien o anh trong.

Chay boi cron hermes (no_agent). Im lang khi khong co gi lam; in tom tat khi co thay doi
hoac khi loi (de watchdog/user thay).

  python localize_and_push.py            # lam that
  python localize_and_push.py --dry      # chi bao cao
"""
import json, os, shutil, subprocess, sys, time

REPO = r'C:/tools/usdz-gallery'
PUB = 'https://pub-b7404cc75b7a49a6b2066f5758c25962.r2.dev'
ENV_FILE = os.path.join(os.path.expanduser('~'), 'AppData', 'Local', 'hermes', '.env')
LOCK = os.path.join(REPO, '.localize.lock')
GIT = shutil.which('git') or 'C:/Program Files/Git/cmd/git.exe'


def pick_py():
    """Interpreter co boto3+PIL (cron co the chay bang python thieu thu vien)."""
    import glob
    cands = [sys.executable]
    cands += glob.glob(os.path.join(os.path.expanduser('~'), 'AppData', 'Local', 'hermes',
                                    'installs', '*', 'environments', '*', 'venv', 'Scripts',
                                    'python.exe'))
    for c in cands:
        try:
            r = subprocess.run([c, '-c', 'import boto3,PIL'], capture_output=True, timeout=60)
            if r.returncode == 0:
                return c
        except Exception:
            continue
    return sys.executable


PY = pick_py()


def run(cmd, cwd=REPO, timeout=1800, env=None):
    p = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True,
                       timeout=timeout, env=env)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def count_bad():
    g = json.load(open(os.path.join(REPO, 'gallery.json'), encoding='utf-8'))
    return sum(1 for e in g['entries'] if not (e.get('thumb') or '').startswith(PUB))


def token():
    try:
        for line in open(ENV_FILE, encoding='utf-8'):
            if line.strip().startswith('GITHUB_TOKEN='):
                return line.split('=', 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return os.environ.get('GITHUB_TOKEN')


def push():
    """Push bang token header truoc (GCM hay treo cho dang nhap => push treo 10+ phut)."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never')
    t = token()
    if t:
        import base64
        basic = base64.b64encode(('x-access-token:' + t).encode()).decode()
        auth = '%s -c credential.helper= -c "http.extraHeader=Authorization: Basic %s" ' % (GIT, basic)
        for _ in range(2):
            rc, out = run(auth + 'push origin HEAD:main', timeout=900, env=env)
            if rc == 0:
                return True, out
            run('%s pull --rebase --autostash origin main' % GIT, timeout=300, env=env)
    for attempt in range(2):
        rc, out = run('%s push origin HEAD:main' % GIT, timeout=600, env=env)
        if rc == 0:
            return True, out
        run('%s pull --rebase --autostash origin main' % GIT, timeout=300, env=env)
        time.sleep(5 * (attempt + 1))
    return False, out


def main():
    dry = '--dry' in sys.argv
    bad0 = count_bad()
    if dry:
        print('thumb chua o R2:', bad0)
        return 0
    if os.path.exists(LOCK):
        try:
            if time.time() - os.path.getmtime(LOCK) < 3600:
                return 0          # dang chay o tien trinh khac
        except OSError:
            pass
    open(LOCK, 'w').write(str(os.getpid()))
    try:
        # 1) dong bo voi remote truoc (GHA cung commit gallery.json hang ngay)
        nenv = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never')
        run('%s pull --rebase --autostash origin main' % GIT, timeout=300, env=nenv)
        bad1 = count_bad()
        if bad1:
            rc, out = run('%s "%s" --workers 6' % (PY, os.path.join(REPO, 'localize_r2_bulk.py')),
                          timeout=3600)
            if rc != 0:
                print('LOI localize (rc=%d): %s' % (rc, out.strip()[-300:]))
        bad2 = count_bad()
        # 6) sinh anh preview nho 240px cho bai moi (bo qua bai da co)
        run('%s "%s"' % (PY, os.path.join(REPO, 'make_sm_thumbs.py')), timeout=3600)
        # 2) commit + push neu gallery.json doi
        rc, out = run('%s status --porcelain gallery.json gallery_nothumb.json' % GIT)
        if out.strip():
            run('%s add gallery.json gallery_nothumb.json' % GIT)
            run('%s -c user.name=gallery-bot -c user.email=gallery-bot@users.noreply.github.com '
                'commit -m "thumbs: localize sang R2 (%d con lai)"' % (GIT, bad2), timeout=300)
            ok, pout = push()
            if not ok:
                print('LOI push:', pout.strip()[-400:])
                return 1
            print('da push: con %d bai chua co thumb R2 (truoc %d)' % (bad2, bad0))
        elif bad2:
            print('CANH BAO: %d bai chua co thumb R2 va khong tim duoc URL tuoi' % bad2)
        return 0
    finally:
        try:
            os.remove(LOCK)
        except OSError:
            pass



if __name__ == '__main__':
    sys.exit(main())
