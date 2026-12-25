"""Personal codes, sessions and rate limits of the public listener. The local listener has no login: whoever sits at the
machine is the owner."""
import hashlib, hmac, ipaddress, os, re, secrets, sqlite3, threading, time
from dataclasses import dataclass

from .errors import Fail

GUEST = 'guest'                         # instead of the mac of a code: came in by name alone. No code matches it
GUEST_DAYS = 365                        # there is no code to come back with
NAMES_PER_ADDRESS, NAMES_PER_DAY = 3, 40        # new guests in 24 hours: a name is also a share of the queue
NAME = re.compile(r"(?=.*[^\W_])[\w\[(](?:[\w .'\[\]()!~|#&-]{0,38}[\w\])!.])?\Z")       # nicknames too; never what a table reads as a formula, or HTML


@dataclass(frozen=True)
class Side:
    """who looks, and from where. True on the machine itself, so it stands wherever only that matters; a plain False sees what everybody sees"""
    here: bool = False
    user: int = None
    owner: bool = False                 # the person at this machine, also when logged in from outside

    def __bool__(self):
        return self.here

    @classmethod
    def of(cls, x):
        return x if isinstance(x, cls) else cls(bool(x))

    def sees(self, run):
        """may this person know that a run exists? shared: everybody here, private: its author and the owner, local: only on the machine itself.
        Anything else is hidden"""
        v = run['visibility']
        return self.here or v == 'shared' or v == 'private' and (self.owner or run['author'] == self.user)


class Limits:
    """sliding windows in memory: at most n events per key in `seconds`"""

    def __init__(self):
        self.d, self.lock, self.tidied = {}, threading.Lock(), 0

    def hit(self, key, n, seconds, count=True):
        """seconds to wait, or 0 (and counts the event)"""
        now = time.time()
        with self.lock:
            q = [t for t in self.d.get(key, ()) if t > now - seconds]
            wait = q[0] + seconds - now if len(q) >= n else 0
            if not wait and count:
                q.append(now)
            if q:
                self.d[key] = q
            else:
                self.d.pop(key, None)
            if len(self.d) > 5000 and now - self.tidied > 60:           # many visitors: not at every request
                self.d, self.tidied = {k: v for k, v in self.d.items() if v[-1] > now - 3600}, now
            return wait

    def need(self, key, n, seconds, what='too many requests'):
        if w := self.hit(key, n, seconds):
            raise Fail(429, what, f'try again in {int(w) + 1} s')


def client(peer, headers):
    """address to count failures by. Cloudflare names the visitor, but only a loopback peer (cloudflared) is believed."""
    try:
        ip = ipaddress.ip_address(peer)
        if ip.is_loopback and headers.get('cf-connecting-ip'):
            ip = ipaddress.ip_address(headers['cf-connecting-ip'].strip())
        return str(ipaddress.ip_network(f'{ip}/64', strict=False)) if ip.version == 6 else str(ip)
    except ValueError:
        return 'unknown'


class Auth:
    def __init__(self, cfg, db):
        self.cfg, self.db, self.limits = cfg, db, Limits()
        path = cfg.data / 'secret.key'
        if not path.exists():
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with open(fd, 'wb') as f:
                f.write(secrets.token_bytes(32))
        self.secret = path.read_bytes()
        db.run('delete from sessions where expires<?', time.time())

    def mac(self, use, text):
        return hmac.new(self.secret, f'{use}\0{text}'.encode(), hashlib.sha256).hexdigest()

    # ---- users
    def owner(self):
        """the user row of the person at this machine"""
        u = self.db.one('select * from users where name=?', self.cfg.owner)
        if not u:
            self.db.run('insert or ignore into users(name, code, admin, created) values(?,?,1,?)', self.cfg.owner, '', time.time())
            u = self.db.one('select * from users where name=?', self.cfg.owner)
        return u

    def side(self, user, here):
        return Side(bool(here), user and user['id'], bool(user) and (bool(here) or user['name'].lower() == self.cfg.owner.lower()))

    def rename_owner(self, name):
        """a new name for the person at this machine; the runs come along"""
        u = self.owner()
        other = self.db.one('select id from users where name=? and id<>?', name, u['id'])
        if other:
            raise Fail(409, 'somebody else has this name')
        self.db.run('update users set name=? where id=?', name, u['id'])
        self.cfg.owner = name

    def admit(self, name, admin=False):
        """a new code for a new or known user; older codes, sessions and API tokens of that user stop working"""
        if not NAME.match(name):
            raise Fail(422, 'a name has 1 to 40 letters, digits, spaces and signs like _ - . [ ] !')
        raw = secrets.token_hex(16)
        self.db.run('insert into users(name, code, admin, created) values(?,?,?,?) on conflict(name) do update set '
                    'code=excluded.code, admin=excluded.admin, disabled=0', name, self.mac('code', raw), int(admin), time.time())
        self.end(name)
        return '-'.join(raw[i:i + 8] for i in range(0, 32, 8))

    def revoke(self, name):
        c = self.db.run("update users set disabled=1, code='' where name=?", name)
        self.end(name)
        return c.rowcount > 0

    def end(self, name):
        """sessions and API tokens of a user stop working"""
        for table in ('sessions', 'tokens'):
            self.db.run(f'delete from {table} where user=(select id from users where name=?)', name)

    # ---- login
    def login(self, name, code, ip):
        if not isinstance(name, str) or not isinstance(code, str) or len(name) > 100 or len(code) > 200:
            raise Fail(422, 'name and code are needed')
        for key, n, sec in ((f'login:{ip}', 10, 600), (f'login-day:{ip}', 50, 86400)):
            if w := self.limits.hit(key, n, sec, count=False):
                raise Fail(429, 'too many attempts', f'try again in {int(w) // 60 + 1} min')
        u = self.db.one('select * from users where name=?', name.strip())
        got = self.mac('code', re.sub(r'[\s-]', '', code).lower())
        want = u['code'] if u and u['code'] and not u['disabled'] else self.mac('nobody', secrets.token_hex(8))
        if not hmac.compare_digest(got, want):
            self.limits.hit(f'login:{ip}', 10, 600)
            self.limits.hit(f'login-day:{ip}', 50, 86400)
            raise Fail(401, 'name or code is wrong')
        return u, self.begin(u)

    def enter(self, name, ip):
        """a new guest, who needs no code while the owner keeps the door open"""
        if not self.cfg.open:
            raise Fail(403, 'a personal code is needed', 'ask the person who runs this SimMEIOU')
        name = name.strip() if isinstance(name, str) else ''
        if not NAME.match(name):
            raise Fail(422, 'a name has 1 to 40 letters, digits, spaces and signs like _ - . [ ] !')
        if name.lower() == self.cfg.owner.lower() or self.db.one('select 1 from users where name=?', name):
            raise Fail(409, 'this name is taken', 'take another one, or add something to it')
        for key, n in ((f'guest:{ip}', NAMES_PER_ADDRESS), ('guests', NAMES_PER_DAY)):
            if self.limits.hit(key, n, 86400, count=False):
                raise Fail(429, 'too many new names today', 'try again tomorrow')
        try:
            self.db.run('insert into users(name, code, admin, created) values(?,?,0,?)', name, GUEST, time.time())
        except sqlite3.IntegrityError:
            raise Fail(409, 'this name is taken', 'take another one, or add something to it') from None
        self.limits.hit(f'guest:{ip}', NAMES_PER_ADDRESS, 86400)
        self.limits.hit('guests', NAMES_PER_DAY, 86400)
        u = self.db.one('select * from users where name=?', name)
        return u, self.begin(u)

    def days(self, user):
        return GUEST_DAYS if user['code'] == GUEST else self.cfg.session_days

    def welcome(self, user):
        """guests only while the door is open"""
        return user if user and (self.cfg.open or user['code'] != GUEST) else None

    def begin(self, u):
        """a session; returns its cookie"""
        sid = secrets.token_urlsafe(32)
        now = time.time()
        self.db.run('insert into sessions values(?,?,?,?)', self.mac('session', sid), u['id'], now, now + self.days(u) * 86400)
        self.db.run('delete from sessions where user=? and token not in (select token from sessions where user=? order by created desc, rowid desc limit 20)', u['id'], u['id'])
        return f"{sid}.{self.mac('cookie', sid)[:32]}"

    def session(self, cookie):
        """the user of a cookie, or None"""
        sid, _, sig = (cookie or '').partition('.')
        if not sid or not cookie.isascii() or len(cookie) > 200 or not hmac.compare_digest(sig, self.mac('cookie', sid)[:32]):
            return None
        u = self.welcome(self.db.one('select users.* from sessions join users on users.id=sessions.user where token=? and expires>? and '
                                     'disabled=0', self.mac('session', sid), time.time()))
        if u and time.time() - (u['last_seen'] or 0) > 3600:
            self.db.run('update users set last_seen=? where id=?', time.time(), u['id'])
        return u

    def logout(self, cookie):
        self.db.run('delete from sessions where token=?', self.mac('session', (cookie or '').partition('.')[0]))
