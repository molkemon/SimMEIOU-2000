"""Users of the public listener, from the command line of the machine:

    python -m simlab.admin invite NAME [--admin]     prints a new personal code (an old one stops working)
    python -m simlab.admin list
    python -m simlab.admin revoke NAME               login and sessions end at once; the runs stay"""
import argparse, os, time

from .auth import GUEST, Auth
from .config import load
from .db import DB
from .errors import Fail


def main(argv=None):
    ap = argparse.ArgumentParser(prog='simlab.admin', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('invite')
    p.add_argument('name')
    p.add_argument('--admin', action='store_true')
    sub.add_parser('list')
    sub.add_parser('revoke').add_argument('name')
    a = ap.parse_args(argv)
    os.umask(0o077)
    cfg = load()
    cfg.data.mkdir(parents=True, exist_ok=True)
    db = DB(cfg.data / 'simlab.sqlite')
    auth = Auth(cfg, db)
    try:
        if a.cmd == 'invite':
            code = auth.invite(a.name, a.admin)
            print(f"{a.name}{' (admin)' if a.admin else ''}: {code}")
            print('This code is shown only once. Give it to that person alone' + (f', with the address {cfg.public_origin}' if cfg.public_origin else '') + '.')
        elif a.cmd == 'revoke':
            print('revoked' if auth.revoke(a.name) else 'there is no such user')
        else:
            for u in db.all('select * from users order by name'):
                seen = time.strftime('%Y-%m-%d %H:%M', time.localtime(u['last_seen'])) if u['last_seen'] else 'never'
                print(f"{u['name']:<24} {'admin' if u['admin'] else 'user':<6} {'off' if u['disabled'] else 'guest' if u['code'] == GUEST else 'on' if u['code'] else 'no code':<8} last seen {seen}")
    except Fail as e:
        raise SystemExit(e.error)
    finally:
        db.close()


if __name__ == '__main__':
    main()
