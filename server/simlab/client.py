"""One interface to SimMEIOU for the command line, the MCP server and your own Python scripts:

    from simlab.client import connect, Lab
    lab = Lab(connect(server='https://sim.example.org', token='smt_...'))       # or connect(): the server on this machine, else direct
    a = lab.run('v3.0-dev', seeds=4, wait=True)
    print(lab.api.get(f"/runs/{a['id']}/query", scope='region', keys='Class_Total'))

Http talks to a server. Direct is the same server code inside this process, without a port: it takes the data folder for itself until it is
closed, and simulations run while it is open. Both give the same answers to the same calls. The Http part needs only the standard library."""
import asyncio, contextlib, http.client, json, os, re, sys, threading, time
from urllib.parse import quote, urlencode, urlsplit

PRODUCT = 'SimMEIOU 2000'
SOURCE_ID = re.compile(r'(remote|tag|pr|commit|run|local|folder):.')
ENDED = ('done', 'failed', 'cancelled')
MOST, SECONDS = 400 << 20, 900              # bytes of one answer (a table of everything has 100 MB), and the time for it


class ApiError(Exception):
    """a refusal: HTTP status (0 = nobody answered), text, hint"""

    def __init__(self, status, error, hint=None, **extra):
        super().__init__(error)
        self.status, self.error, self.hint, self.extra = status, error, hint, extra

    def body(self):
        return {'error': self.error, **({'hint': self.hint} if self.hint else {}), 'status': self.status, **self.extra}


class Api:
    """calls of docs/API.md; `mock` turns true as soon as an answer was made of made-up numbers"""
    mock, direct, where, patience = False, False, '', 120

    def call(self, method, path, params=None, body=None):
        """(status, headers in lower case, bytes)"""
        raise NotImplementedError

    def raw(self, method, path, params=None, body=None):
        params = {k: v for k, v in (params or {}).items() if v is not None}
        end = time.monotonic() + self.patience
        while True:
            status, headers, data = self.call(method, path, params, body)
            if status != 429 or not (m := re.search(rb'try again in (\d+) s', data)) or time.monotonic() + int(m[1]) > end:
                break
            time.sleep(int(m[1]) + 0.1)
        if headers.get('x-mock') == 'true':
            self.mock = True
        if status >= 400:
            try:
                b = json.loads(data)
                b = b if isinstance(b, dict) else {}
            except ValueError:
                b = {}
            raise ApiError(status, str(b.pop('error', f'the server answered {status}')), b.pop('hint', None), **b)
        return headers, data

    def json(self, method, path, params=None, body=None):
        headers, data = self.raw(method, path, params, body)
        if not headers.get('content-type', '').startswith('application/json'):
            raise ApiError(0, f'{self.where} is no SimMEIOU server', 'the address needs no /api at its end')
        try:
            out = json.loads(data)
        except (ValueError, RecursionError):
            raise ApiError(0, f'{self.where} sent something that is no JSON') from None
        if isinstance(out, dict) and out.get('mock') is True:
            self.mock = True
        return out

    def get(self, path, **params):
        return self.json('GET', path, {k.rstrip('_'): v for k, v in params.items()})

    def post(self, path, body=None, **params):
        return self.json('POST', path, params, {} if body is None else body)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class Http(Api):
    def __init__(self, url, token=None, timeout=90):
        u = urlsplit(url if '://' in url else 'http://' + url)
        if u.scheme not in ('http', 'https') or not u.hostname or u.username:
            raise ApiError(0, f'"{url}" is no address', 'it looks like https://sim.example.org or http://127.0.0.1:8900')
        if u.scheme == 'http' and token and u.hostname not in ('localhost', '127.0.0.1', '::1'):
            raise ApiError(0, 'a token is never sent without encryption', 'use the https:// address')
        self.url, self.token, self.timeout, self.cookie = u, token, timeout, None
        self.where, self.base = f'{u.scheme}://{u.netloc}', u.path.rstrip('/').removesuffix('/api')
        self.local = threading.local()                          # one connection per thread

    def call(self, method, path, params=None, body=None):
        head = {'Accept': '*/*', 'User-Agent': 'simmeiou-cli', **({'Authorization': f'Bearer {self.token}'} if self.token else {}), **({'Cookie': self.cookie} if self.cookie else {})}
        data = None
        if method != 'GET':
            data, head['Content-Type'] = json.dumps(body or {}).encode(), 'application/json'
        target = self.base + '/api' + quote(path, safe='/:@,') + ('?' + urlencode(params) if params else '')
        for attempt in (0, 1):
            con = getattr(self.local, 'con', None)
            fresh = con is None
            if fresh:
                kind = http.client.HTTPSConnection if self.url.scheme == 'https' else http.client.HTTPConnection
                con = self.local.con = kind(self.url.hostname, self.url.port, timeout=self.timeout)
            try:
                con.request(method, target, data, head)
                r = con.getresponse()
                out = self.read(r, con)
                self.set_cookie = r.getheader('set-cookie')
                return r.status, {k.lower(): v for k, v in r.getheaders()}, out
            except (OSError, http.client.HTTPException) as e:
                con.close()
                self.local.con = None
                if fresh or attempt or isinstance(e, TimeoutError):         # a kept connection may simply have ended
                    raise ApiError(0, f'{self.where} does not answer ({e or type(e).__name__})', 'is the server running? --direct works without one') from None

    def read(self, r, con):
        parts, n, end = [], 0, time.monotonic() + SECONDS
        while part := r.read1(1 << 20):
            parts.append(part)
            n += len(part)
            if n > MOST or time.monotonic() > end:
                con.close()
                self.local.con = None
                raise ApiError(0, f'{self.where} sent too much, or too slowly', 'ask for less: fewer keys, rows or iterations')
        if r.length:
            raise http.client.IncompleteRead(b'', r.length)
        return b''.join(parts)

    def login(self, name, code):
        """for making a token with a personal code; the session is only for this program"""
        self.json('POST', '/login', None, {'name': name, 'code': code})
        self.cookie = (self.set_cookie or '').split(';')[0]


class Direct(Api):
    """the server's own code in this process. Simulations start only after something was queued here"""
    direct, where = True, 'this program (--direct)'

    def __init__(self, data=None, eu4=None, wait=10, cfg=None, core=None):
        from . import setup
        from .app import Core, make_app
        from .config import load
        from .files import InUse
        found = None
        if cfg is None:
            with contextlib.redirect_stdout(sys.stderr):            # what the first start says is not part of an answer
                found = setup.first_start(False)
                cfg = load(**{k: v for k, v in (('data', data), ('eu4', eu4)) if v})
        end = time.monotonic() + wait
        while True:
            try:
                self.core = core or Core(cfg)
                break
            except InUse as e:
                if time.monotonic() > end:
                    raise ApiError(0, str(e), 'leave out --direct to use the running server, wait for the other program, or use another folder with --data') from None
                time.sleep(0.3)
        with contextlib.redirect_stdout(sys.stderr):
            setup.register(self.core.sources, found, cfg.checkouts)
        self.core.jobs.idle = True
        self.cfg, self.host = cfg, f'127.0.0.1:{cfg.port}'
        self.app, self.begun = make_app(self.core, True), time.time()
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True, name='simmeiou')
        self.thread.start()
        self.on(self.core.jobs.start())

    def on(self, work):
        return asyncio.run_coroutine_threadsafe(work, self.loop).result()

    def call(self, method, path, params=None, body=None):
        data = b'' if method == 'GET' else json.dumps(body or {}).encode()
        head = [(b'host', self.host.encode()), (b'content-type', b'application/json'), (b'content-length', str(len(data)).encode())]
        scope = {'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1', 'method': method, 'scheme': 'http', 'path': '/api' + path, 'raw_path': quote('/api' + path).encode(),
                 'query_string': urlencode(params or {}).encode(), 'root_path': '', 'headers': head, 'client': ('127.0.0.1', 0), 'server': ('127.0.0.1', self.cfg.port), 'state': {}}
        out, parts, asked = {}, [], False

        async def receive():
            nonlocal asked
            if asked:                                           # the caller never hangs up before the end
                await asyncio.Event().wait()
            asked = True
            return {'type': 'http.request', 'body': data, 'more_body': False}

        async def send(m):
            if m['type'] == 'http.response.start':
                out.update(status=m['status'], headers={k.decode('latin-1').lower(): v.decode('latin-1') for k, v in m['headers']})
            elif m['type'] == 'http.response.body':
                parts.append(m.get('body', b''))

        async def go():
            try:
                await self.app(scope, receive, send)
            except Exception:                                   # it was answered with "internal error" and logged
                if not out:
                    raise
        self.on(go())
        if method == 'POST' and path in ('/runs', '/sweeps') and out['status'] < 400 and self.core.jobs.idle:
            self.loop.call_soon_threadsafe(self.open_queue)
        return out['status'], out['headers'], b''.join(parts)

    def open_queue(self):
        self.core.jobs.idle = False
        self.core.jobs.wake.set()

    def drop(self):
        """cancels what was queued through this connection and has not ended"""
        async def go():
            for r in self.core.db.all("select id from runs where created>=? and ensemble is null and state in ('queued', 'running', 'ensemble')", self.begun):
                await self.core.jobs.cancel(r['id'])
        self.on(go())

    async def end(self):
        await self.core.jobs.stop()
        rest = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]         # maps still being drawn for a source
        for t in rest:
            t.cancel()
        await asyncio.gather(*rest, return_exceptions=True)

    def close(self):
        """ends running simulations; they go on with the next start of a server or a run in this folder"""
        if self.loop.is_closed():
            return
        self.on(self.end())
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(10)
        self.loop.close()
        self.core.close()


def local_server(data=None):
    """address of the SimMEIOU server that runs on this machine, or None"""
    from .config import load
    ports = []
    with contextlib.suppress(SystemExit, OSError, ValueError):
        cfg = load(**({'data': data} if data else {}))
        with contextlib.suppress(OSError, ValueError, AttributeError):
            ports.append(json.loads((cfg.data / 'launcher.json').read_text(encoding='utf-8')).get('port'))
        ports.append(cfg.port)
    for p in dict.fromkeys(p for p in ports if isinstance(p, int)):
        with contextlib.suppress(ApiError, ValueError):
            if Http(f'http://127.0.0.1:{p}', timeout=3).get('/status').get('product') == PRODUCT:
                return f'http://127.0.0.1:{p}'
    return None


def connect(server=None, token=None, direct=False, data=None, eu4=None, say=lambda text: None):
    """Http or Direct. Without a wish: $SIMMEIOU_SERVER, the server on this machine, else direct"""
    token = token or os.environ.get('SIMMEIOU_TOKEN') or None
    if direct:
        return Direct(data, eu4)
    server = server or os.environ.get('SIMMEIOU_SERVER')
    if server:
        return Http(server, token)
    if not data and (server := local_server()):
        return Http(server, token)
    if data:                                                    # a folder was named: a server counts only when it is the one that holds it
        try:
            return Direct(data, eu4, wait=1)
        except ApiError:
            if server := local_server(data):
                return Http(server, token)
            raise
    say('no server is running here: working directly (--direct)')
    return Direct(data, eu4)


# ------------------------------------------------------------------------------------------------ steps that take several calls
def values(spec):
    """numbers of "1,2,3" or "0.1:0.3:5" (from, to, how many)"""
    try:
        if ':' in spec:
            lo, hi, n = spec.split(':')
            lo, hi, n = float(lo), float(hi), int(n)
            if n < 2 or n > 50:
                raise ValueError
            return [float(f'{lo + (hi - lo) * i / (n - 1):.6g}') for i in range(n)]
        return [float(x) for x in spec.split(',') if x.strip()]
    except ValueError:
        raise ApiError(422, f'"{spec}" is no list of values', 'write 0.1,0.2,0.3 or from:to:count, for example 0.1:0.3:5') from None


class Lab:
    """what a person would do with a few clicks. `say` gets progress texts. register=False: a folder can only be named when it is a source
    already, for callers that act on what they read somewhere"""

    def __init__(self, api, say=lambda text, done=False: None, register=True):
        self.api, self.say, self.register = api, say, register

    # ---- sources
    def source(self, text, ready=False):
        """Source of an id, branch, "#12", commit, link or (on this machine) folder. With ^ at the end: what it is based on, the commit
        before a commit, the branch point of a branch or pull request"""
        if text.endswith('^') and len(text) > 1:
            s = self.source(text[:-1])
            if not s.get('base_sha'):
                raise ApiError(422, f'the version before {text[:-1]} is unknown')
            text = f"commit:{s['base_sha']}"
        s = self.api.get(f'/sources/{text}') if SOURCE_ID.match(text) else self.api.post('/sources/resolve', {'input': text, **({} if self.register else {'register': False})})
        return self.prepared(s) if ready and not s.get('prepared') else s

    def prepared(self, s):
        self.say(f"reading {s['label']}")
        end = time.monotonic() + 3600
        while not s['prepared']:
            if time.monotonic() > end:
                raise ApiError(0, f"{s['label']} could not be read within an hour")
            s = self.api.post(f"/sources/{s['id']}/prepare", wait=20)
        self.say('', True)
        return s

    def ref(self, text):
        """id of a source that is ready for knobs, keys and numbers"""
        return self.source(text, True)['id']

    # ---- runs
    def find(self, text):
        """id of a run by id, start of an id, name (the newest), or "last" """
        if re.fullmatch(r'[0-9a-f]{16}|sim[0-9a-f]{13}|save[0-9a-f]{14}', text):
            return text
        rows = self.api.get('/runs', limit=300, fields='id,name', mine=1 if text == 'last' else None)
        hit = rows[:1] if text == 'last' else [r for r in rows if r['name'] == text] or ([r for r in rows if r['id'].startswith(text)] if len(text) >= 4 else [])
        if not hit:
            raise ApiError(404, f'there is no run "{text}"', '`runs` lists them; use the id, the exact name, or last')
        if hit[0]['name'] != text and len(hit) > 1:
            raise ApiError(422, f'"{text}" fits {len(hit)} runs', 'use more of the id')
        if not re.fullmatch(r'[0-9a-z]{8,40}', str(hit[0]['id'])):              # it becomes part of addresses and file names
            raise ApiError(0, f'{self.api.where} sent a run without a proper id')
        return hit[0]['id']

    def target(self, ref, text):
        """id of a knob or number from what somebody typed"""
        if '#' in text:
            return text
        try:
            return self.api.get('/knob', ref=ref, id=text, fields='id')['id']
        except ApiError as e:
            if e.status != 404:
                raise
            e.hint = f'{e.hint or ""}. `knobs list` and `literals search` find ids'.lstrip('. ')
            raise

    def spec(self, source, sets=(), scales=(), **more):
        """RunSpec from what was typed; sets, scales = [(id, value)]"""
        s = self.source(source)
        over = [(t, 'set', v) for t, v in sets] + [(t, 'scale', v) for t, v in scales]
        if over:
            s = s if s.get('prepared') else self.prepared(s)        # wrong ids are found before anything is queued
            over = [{'target': self.target(s['id'], t), 'op': op, 'value': v} for t, op, v in over]
        return {'ref': s['id'], **({'overrides': over} if over else {}), **{k: v for k, v in more.items() if v is not None}}

    def run(self, source, sets=(), scales=(), wait=False, **more):
        r = self.api.post('/runs', self.spec(source, sets, scales, **more))
        return self.wait(r['id']) if wait and r['state'] not in ENDED else r

    def wait(self, id, seconds=None):
        """the Run when it has ended, or as it is after that many seconds"""
        end = None if seconds is None else time.monotonic() + seconds
        while True:
            left = 5 if end is None else min(5, end - time.monotonic())
            r = self.api.get(f'/runs/{id}', wait=max(0, int(left)))
            if r['state'] in ENDED or end is not None and time.monotonic() >= end - 0.5:
                self.say('', True)
                return r
            m = r.get('members')
            self.say(f"{r['name'] or id}: {r['state']}" + (f", {r['phase']}" if r.get('phase') else '') + f", iteration {r['iter']} of {r['iters']}" + (f", {m['done']} of {m['total']} seeds done" if m else ''))
