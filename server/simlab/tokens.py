"""Personal API tokens for scripts and agents: `Authorization: Bearer smt_...`.

A token acts for the user who made it, with less: it never has admin rights, cannot make or see tokens, publish a run or change
the setup of the machine, and what it may do is a short list (allowed), so that a new route is closed until somebody opens it.
On the public listener local sources do not exist for it, as for everybody. Only a keyed hash is stored; the text is shown once."""
import re, secrets, time

from . import specs
from .errors import Fail

SCOPES = ('read', 'run')
PREFIX = 'smt_'
MOST = 20                                       # tokens per person
PER_MINUTE = 300                                # requests per token
CLOSED = ('/login', '/logout', '/tokens', '/setup', '/disk', '/fs/')                            # for tokens, whatever the method
READ_POSTS = re.compile(r'/(sources/.+|refs/fetch|queue/estimate|changes(/patch|/files)?)\Z')                           # look something up, or fetch it
RUN_WRITES = re.compile(r'(POST /(runs|sweeps|queue/order|runs/[^/]+/(cancel|move))|(PATCH|DELETE) /runs/[^/]+)\Z')


def bearer(headers):
    """the token of a request, None when it sends none (other kinds of Authorization belong to a proxy)"""
    kind, _, raw = headers.get('authorization', '').partition(' ')
    return raw.strip() if kind.lower() == 'bearer' else None


def allowed(scopes, method, path):
    """raises unless a token with these scopes may do this. path without /api"""
    if path.startswith(CLOSED):
        raise Fail(403, 'a token cannot do this', 'use the web app, or the command line on the machine itself')
    if method in ('GET', 'HEAD') or method == 'POST' and READ_POSTS.match(path):
        return
    if not RUN_WRITES.match(f'{method} {path}'):
        raise Fail(403, 'a token cannot do this', 'use the web app, or the command line on the machine itself')
    if 'run' not in scopes:
        raise Fail(403, 'this token may only read', 'starting and changing runs needs a token with the scope "run"')


class Tokens:
    def __init__(self, cfg, db, auth):
        self.cfg, self.db, self.auth = cfg, db, auth
        db.run('delete from tokens where expires<?', time.time() - 30 * 86400)

    def view(self, r):
        return {'id': r['id'], 'name': r['name'], 'scopes': r['scopes'].split(), 'created': iso(r['created']), 'expires': iso(r['expires']),
                'last_used': iso(r['last_used']), 'expired': bool(r['expires'] and r['expires'] < time.time())}

    def list(self, user):
        return [self.view(r) for r in self.db.all('select * from tokens where user=? order by created desc, rowid desc', user['id'])]

    def create(self, user, body, here=False):
        """the new token with its text in `token`, which is never shown again. here: made on the machine itself"""
        if not isinstance(body, dict) or set(body) - {'name', 'scopes', 'expires_days'}:
            raise Fail(422, 'a token is {name, scopes, expires_days}')
        name = specs.text(body.get('name'), 'name', 60)
        if not name:
            raise Fail(422, 'give the token a name, for example what uses it')
        scopes = body.get('scopes', ['read'])
        if not isinstance(scopes, list) or not scopes or any(s not in SCOPES for s in scopes):
            raise Fail(422, 'scopes is a list of "read" and "run"')
        scopes = ' '.join(s for s in SCOPES if s in scopes or s == 'read')              # running without reading makes no sense
        days = specs.whole(body.get('expires_days'), 'expires_days', 1, 3650, None)
        if self.db.one('select count(*) as n from tokens where user=?', user['id'])['n'] >= MOST:
            raise Fail(409, f'{MOST} tokens are the most', 'revoke one you no longer need')
        raw, id, now = PREFIX + secrets.token_urlsafe(32), secrets.token_hex(6), time.time()
        self.db.run('insert into tokens(id, user, hash, name, scopes, created, expires, here) values(?,?,?,?,?,?,?,?)',
                    id, user['id'], self.auth.mac('token', raw), name, scopes, now, days and now + days * 86400, int(here))
        return {**self.view(self.db.one('select * from tokens where id=?', id)), 'token': raw}

    def revoke(self, user, id):
        if not self.db.run('delete from tokens where id=? and user=?', id, user['id']).rowcount:
            raise Fail(404, 'unknown token')

    def enter(self, raw, ip, local, method, path):
        """(user, token row) of a request with a token, or the refusal"""
        limits = self.auth.limits
        bad = f'token-bad:{ip}'
        if w := limits.hit(bad, 30, 600, count=False):
            raise Fail(429, 'too many attempts with wrong tokens', f'try again in {int(w) + 1} s')
        t = self.db.one('select * from tokens where hash=?', self.auth.mac('token', raw)) if raw.isascii() and 20 < len(raw) < 100 else None
        u = t and self.auth.welcome(self.db.one('select * from users where id=? and disabled=0', t['user']))
        now = time.time()
        if not u or t['expires'] and t['expires'] < now or local and u['name'].lower() != self.cfg.owner.lower():
            limits.hit(bad, 30, 600)
            raise Fail(401, 'this token does not work', 'it is wrong, expired, revoked, or belongs to another address')
        allowed(t['scopes'].split(), method, path)
        limits.need(f"token:{t['id']}", PER_MINUTE, 60)
        if now - (t['last_used'] or 0) > 300:                               # not at every request: it is a write to the disk
            self.db.run('update tokens set last_used=? where id=?', now, t['id'])
        return u, t


def iso(t):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t)) if t else None
