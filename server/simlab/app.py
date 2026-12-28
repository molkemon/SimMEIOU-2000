"""The HTTP side: one Core (state), and one app per listener. `local` is fixed when an app is made, so nothing in a
request can move it to the other side.

local    only this machine: no login, the owner's rights, folders and local branches
public   what a tunnel or reverse proxy may point at: a name, or a personal code; local sources and their runs do not exist"""
import asyncio, json, logging, os, re, secrets, time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request, cookie_parser
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from . import __version__, exports, history, plugins, savegame, specs
from .aggregate import HOWS, Chooser
from .apply import Saves
from .auth import NAME, Auth, client
from .config import OFFICIAL_OWNER, ROOT, save
from .db import DB
from .ensembles import SIGNALS, EnsembleData, compare, lists, members_of, middle, numbers
from .errors import Fail, NotPrepared
from .files import hold
from .gitio import OURS, GitError, have_git
from .ingame import run_id
from .jobs import Jobs, Text
from .cache import Cache
from .literals import changes as number_changes, load as literals_of, skeleton
from .rundata import DUMMY, FOLDS, GROUPS, listed, pack
from .setup import GIT_HELP, drives, find_checkouts, find_eu4, folders as folders_in, has_src, is_dir, is_eu4, is_file
from .sources import Sources, iso, need_git, split_id
from .tokens import Tokens, bearer
from .threads import POOL, in_thread
from .trees import Trees

log = logging.getLogger('simlab')
MAX_BODY = 1 << 20
UPLOAD = '/api/saves/upload'                  # a saved game, only on the machine itself
# requests that cost something wait for a turn: (at once per person, at once of everybody), from outside and on the machine itself
TURNS = {'net': (3, 10), 'heavy': (2, 4), 'export': (1, 2), 'map': (3, 12)}
TURNS_HERE = {'net': (8, 10), 'heavy': (4, 4), 'export': (2, 2), 'map': (8, 12)}
MOST_AT_ONCE, MOST_STREAMS, PER_MINUTE = 80, 30, 1500           # requests and live connections per person from outside
STRANGER_AT_ONCE, STRANGER_PER_MINUTE = 40, 600                 # per address before the login: the pages of the web app, and the login itself
CSP = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self' data:; connect-src 'self'; worker-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'; "
       "frame-ancestors 'none'")
HEADERS = {'Content-Security-Policy': CSP, 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
           'X-Frame-Options': 'DENY', 'Cross-Origin-Opener-Policy': 'same-origin', 'Cross-Origin-Resource-Policy': 'same-origin',
           'Permissions-Policy': 'camera=(), microphone=(), geolocation=()'}


class Core:
    """everything both listeners share"""

    def __init__(self, cfg, github=None, base_url=None):
        cfg.data.mkdir(parents=True, exist_ok=True)
        self.cfg = cfg
        self.held = hold(cfg.data / 'in-use.lock')              # two programs must never share a data folder
        self.db = DB(cfg.data / 'simlab.sqlite')
        self.auth = Auth(cfg, self.db)
        OURS.update(data=str(cfg.data), eu4=cfg.eu4 or '', program=str(ROOT))
        self.tokens = Tokens(cfg, self.db, self.auth)
        self.trees = Trees(cfg.data, self.db)
        self.sources = Sources(cfg, self.db, self.trees, github, base_url)
        self.jobs = Jobs(cfg, self.db, self.trees, self.sources)
        self.json = Cache(6)                    # parsed static payloads
        self.saves = Saves(cfg.data)            # numbers written into folders of this machine
        self.users = 0
        self.asked = 0                          # time of the last request
        self.lock = asyncio.Lock()

    async def start(self):
        async with self.lock:
            self.users += 1
            if self.users == 1:
                await self.jobs.start()
                self.refresher = asyncio.create_task(self.refresh())

    async def stop(self):
        async with self.lock:
            self.users -= 1
            if not self.users:
                self.refresher.cancel()
                await self.jobs.stop()
                self.close()

    def close(self):
        self.db.close()
        self.held.close()

    async def refresh(self):
        """keeps the mirror fresh in the background; pasted links fetch what they need themselves"""
        while True:
            idle = time.time() - self.asked > 900 and self.asked        # nobody is looking: leave network and disk alone
            mirror = self.sources.mirror
            for owner in mirror.owners() if have_git() and not idle else ():
                if owner != OFFICIAL_OWNER and mirror.strikes.get(owner, 0) >= 3:       # until somebody asks for it again
                    continue
                with suppress(GitError, Fail):
                    if await in_thread(self.sources.mirror.refresh, owner, self.cfg.refresh_seconds / 2):
                        self.sources.forget()
            if not self.cfg.refresh_seconds:
                return
            await asyncio.sleep(self.cfg.refresh_seconds)

    def static(self, folder):
        path = folder / 'static.json'
        return self.json.get((str(path), path.stat().st_mtime_ns), lambda: json.loads(path.read_text(encoding='utf-8')))


# ------------------------------------------------------------------------------------------------ guards
def problem(status, body):
    return JSONResponse(body, status)


class Guard:
    """checks host, origin, size and login before anything else, and adds the security headers"""

    def __init__(self, app, core, local):
        self.app, self.core, self.local = app, core, local
        cfg = core.cfg
        self.port = cfg.port if local else cfg.public_port
        names = ('localhost', '127.0.0.1', '[::1]')
        self.origins = {f'http://{n}:{self.port}' for n in names}
        if not local and cfg.public_origin:
            self.origins = {cfg.public_origin}
        self.hosts = {urlsplit(o).netloc for o in self.origins}
        self.secure = not local and cfg.public_origin.startswith('https:')
        self.cookie = '__Host-simlab' if self.secure else 'simlab'
        self.dev = cfg.dev
        self.pool = ThreadPoolExecutor(24, thread_name_prefix='local' if local else 'public')
        self.turns, self.busy, self.streams = {}, {}, {}

    def turn(self, user, cost):
        """the two semaphores in front of an expensive request: his own, then that of all"""
        mine, all = (TURNS_HERE if self.local else TURNS)[cost]
        return [self.turns.setdefault(k, asyncio.Semaphore(n)) for k, n in (((user, cost), mine), ((None, cost), all))]

    def own(self, origin):
        if origin in self.origins:
            return True
        return self.dev and urlsplit(origin).hostname in ('localhost', '127.0.0.1', '::1')

    def refuse(self, scope, headers):
        host = headers.get('host', '').lower()
        if self.local and any(h.startswith(('cf-', 'x-forwarded-')) or h in ('forwarded', 'via', 'x-real-ip') for h in headers):
            return 421, 'this address is only for the machine itself'
        if host not in self.hosts and not (self.dev and self.own(f'http://{host}')):
            return 421, 'unknown host name'
        site, origin = headers.get('sec-fetch-site'), headers.get('origin')
        api = scope['path'].startswith('/api')
        if api and site not in (None, 'same-origin', 'none') and not self.dev:
            return 403, 'requests from other pages are not accepted'
        if scope['method'] not in ('GET', 'HEAD'):
            if origin is not None and not self.own(origin):
                return 403, 'requests from other pages are not accepted'
            upload = self.local and scope['path'] == UPLOAD
            kind = 'application/octet-stream' if upload else 'application/json'
            if headers.get('content-type', '').split(';')[0].strip().lower() != kind:
                return 415, f'send Content-Type: {kind}'
            if not headers.get('content-length', '0').isdigit() or int(headers.get('content-length', '0')) > (savegame.MOST_FILE if upload else MAX_BODY):
                return 413, 'too much data'
        return None

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'websocket':                        # there are none
            await receive()
            return await send({'type': 'websocket.close', 'code': 1008})
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        headers = {k.decode('latin-1').lower(): v.decode('latin-1') for k, v in scope['headers']}

        async def secured(msg):
            if msg['type'] == 'http.response.start':
                have = {k.lower() for k, _ in msg['headers']}
                extra = {**HEADERS, **({'Strict-Transport-Security': 'max-age=31536000'} if self.secure else {})}
                if not self.local:
                    extra['X-Robots-Tag'] = 'noindex, nofollow'
                if scope['path'].startswith('/api'):
                    extra['Cache-Control'] = 'no-store'
                msg['headers'] = [*msg['headers'], *((k.encode(), v.encode()) for k, v in extra.items() if k.lower().encode() not in have)]
            await send(msg)
        if no := self.refuse(scope, headers):
            return await problem(no[0], {'error': no[1]})(scope, receive, secured)
        user = grant = None
        api = scope['path'].startswith('/api')
        if api and (raw := bearer(headers)) is not None:                # a token counts alone: no cookie, no owner beside it
            ip = client(scope['client'][0] if scope.get('client') else '', headers)
            try:
                user, grant = self.core.tokens.enter(raw, ip, self.local, scope['method'], scope['path'].removeprefix('/api'))
            except Fail as e:
                return await problem(e.status, e.body())(scope, receive, secured)
        elif self.local:
            user = self.core.auth.owner()
        elif api:
            user = self.core.auth.session(Request(scope).cookies.get(self.cookie))
            if not user and scope['path'] != '/api/login':
                return await problem(401, {'error': 'please log in'})(scope, receive, secured)
        self.core.asked = time.time()
        scope['simlab'] = Ctx(self.core, self, user, grant, headers)
        POOL.set(self.pool)
        if self.local:
            return await self.app(scope, receive, secured)
        id, most, rate = (user['id'], MOST_AT_ONCE, PER_MINUTE) if user else (
            client(scope['client'][0] if scope.get('client') else '', headers), STRANGER_AT_ONCE, STRANGER_PER_MINUTE)
        if self.busy.get(id, 0) >= most or self.core.auth.limits.hit(f'all:{id}', rate, 60):
            return await problem(429, {'error': 'too many requests', 'hint': 'try again in a minute'})(scope, receive, secured)
        self.busy[id] = self.busy.get(id, 0) + 1
        try:
            await self.app(scope, receive, secured)
        finally:
            self.busy[id] -= 1
            if not self.busy[id]:
                del self.busy[id]


class Ctx:
    """who asks, and from which side"""

    def __init__(self, core, guard, user, grant=None, headers=None):
        self.headers = headers or {}
        self.core, self.guard, self.user, self.local = core, guard, user, guard.local
        self.grant = grant                      # the API token (its row) when one was sent
        self.mock = False
        self.may_run = not grant or 'run' in grant['scopes'].split()
        self.may_register = self.local and self.may_run and (not grant or bool(grant['here']))        # a folder of this machine
        self.jobs, self.sources, self.trees, self.cfg = core.jobs, core.sources, core.trees, core.cfg
        self.admin = bool(user and (user['admin'] or self.local)) and not grant
        self.side = core.auth.side(user, self.local)

    def alive(self):
        """False when the login or token of this request has ended meanwhile (long-lived answers ask now and then)"""
        if self.grant:
            return bool(self.core.db.one('select 1 from tokens where id=? and (expires is null or expires>?)', self.grant['id'], time.time()))
        return self.local or self.core.auth.session(cookie_parser(self.headers.get('cookie', '')).get(self.guard.cookie)) is not None

    @asynccontextmanager
    async def turn(self, cost):
        mine, all = self.guard.turn(self.user['id'], cost)
        async with mine, all:
            yield

    def seen(self, d):
        """notes whether data of the mock engine goes into this answer"""
        self.mock = self.mock or self.jobs.is_mock(str(d.index.get('engine') or self.jobs.engine_name()))
        return d

    def marked(self, r):
        """made-up numbers say so in every answer: header, file name, and "mock": true in JSON objects"""
        if self.mock:
            r.headers['X-Mock'] = 'true'
            if (name := r.headers.get('content-disposition')) and 'MOCK' not in name:
                r.headers['content-disposition'] = name.replace('simmeiou-', 'simmeiou-MOCK-')
        return r

    def limit(self, what, n, seconds):
        self.core.auth.limits.need(f"{what}:{self.user['id']}", n, seconds)

    def need_admin(self):
        if not self.admin:
            raise Fail(403, 'only an admin can do this')

    def no_publishing(self, b):
        """what others may see is decided by a person, not by a script with a token; hiding is allowed"""
        if self.grant and isinstance(b, dict) and b.get('visibility') not in (None, 'local', 'private'):
            raise Fail(403, 'a token cannot publish a run', 'publish it in the web app on the machine itself')
        return b

    async def tree(self, ref):
        return await in_thread(self.sources.tree, ref, self.side)

    def meta(self, tree, name):
        return self.trees.meta / tree / name

    def run(self, request):
        return self.jobs.see(request.path_params['id'], self.side)

    def own_run(self, request):
        r = self.run(request)
        if r['author'] != self.user['id'] and not self.admin:
            raise Fail(403, 'this is not your run')
        return r


async def body(request, most=MAX_BODY):
    chunks, n = [], 0
    try:
        async with asyncio.timeout(30):
            async for c in request.stream():
                n += len(c)
                if n > most:
                    raise Fail(413, 'too much data')
                chunks.append(c)
    except TimeoutError:
        raise Fail(408, 'the request took too long') from None
    try:
        return json.loads(b''.join(chunks) or b'{}', parse_constant=lambda c: float('nan'))
    except (ValueError, RecursionError):
        raise Fail(400, 'this is not valid JSON') from None


def number(request, name, lo, hi, default=None):
    v = request.query_params.get(name)
    if v in (None, ''):
        return default
    if not (v.isascii() and v.isdigit() and len(v) < 10 and lo <= int(v) <= hi):
        raise Fail(422, f'{name} must be a whole number from {lo} to {hi}')
    return int(v)


def words(request, name, most):
    """a comma-separated list; a comma with a blank behind it belongs to a name ("Exceeded Stockpile Size, Good 1")"""
    v = [x for x in re.split(r',(?! )', request.query_params.get(name, '')) if x]
    if len(v) > most or not all(specs.KEY.match(x) for x in v):
        raise Fail(422, f'{name} must be a list of at most {most} names')
    return list(dict.fromkeys(v))


def flag(request, name):
    return request.query_params.get(name, '') in ('1', 'true')


def ref_of(request):
    ref = request.query_params.get('ref', '')
    if not ref:
        raise Fail(422, 'ref (the source) is missing')
    return ref


class Live(StreamingResponse):
    """a connection that stays open; `end` is called when it is over, however that happens"""

    def __init__(self, lines, end):
        super().__init__(lines, media_type='text/event-stream', headers={'Cache-Control': 'no-cache, no-transform', 'X-Accel-Buffering': 'no'})
        self.end = end

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.end()


def stream(c, make):
    """server-sent events from an async generator of (event, data); None = keep the line open"""
    count, id = c.guard.streams, c.user['id']
    if not c.local and count.get(id, 0) >= MOST_STREAMS:
        raise Fail(429, 'too many live connections', 'close some tabs')

    def end():
        count[id] -= 1

    async def lines():
        end = time.time() + 1800                        # browsers reconnect by themselves, and log in again if they have to
        seen = time.time()
        try:
            async for item in make:
                now = time.time()
                if now - seen > 5:
                    seen = now
                    if now > end or not c.alive():
                        return
                if item is None:
                    yield ': \n\n'
                else:
                    yield f'event: {item[0]}\ndata: {item[1] if isinstance(item[1], Text) else json.dumps(item[1], ensure_ascii=False)}\n\n'
        finally:
            await make.aclose()
    count[id] = count.get(id, 0) + 1
    return Live(lines(), end)


async def listen(jobs, topic, wait=15):
    """events of a topic; None after `wait` quiet seconds; ends when the server stops"""
    q = jobs.subscribe(topic)
    try:
        while not jobs.closing:
            try:
                async with asyncio.timeout(wait):
                    item = await q.get()
            except asyncio.TimeoutError:
                yield None
                continue
            if item is None:
                return
            yield item
    finally:
        jobs.unsubscribe(topic, q)


# ------------------------------------------------------------------------------------------------ login and state
async def login(request, c):
    if c.local:
        return JSONResponse({'open': False} if request.method == 'GET' else {'name': c.user['name'], 'admin': True})
    if request.method == 'GET':                                             # what the login page asks for
        return JSONResponse({'open': c.cfg.open})
    b = await body(request, 1 << 15)
    b = b if isinstance(b, dict) else {}
    ip = client(request.client.host if request.client else '', request.headers)
    user, cookie = c.core.auth.login(b.get('name'), b.get('code'), ip) if b.get('code') or not c.cfg.open else c.core.auth.enter(b.get('name'), ip)
    r = JSONResponse({'name': user['name'], 'admin': bool(user['admin'])})
    r.set_cookie(c.guard.cookie, cookie, max_age=c.core.auth.days(user) * 86400, path='/', httponly=True, samesite='strict', secure=c.guard.secure)
    return r


async def logout(request, c):
    r = JSONResponse({'ok': True})
    if not c.local:
        c.core.auth.logout(request.cookies.get(c.guard.cookie))
        r.delete_cookie(c.guard.cookie, path='/', httponly=True, samesite='strict', secure=c.guard.secure)
    return r


async def me(request, c):
    out = {'name': c.user['name'], 'admin': c.admin, 'local': c.local, 'features': {'local_sources': c.local, 'publish': c.local and not c.grant, 'git': have_git(),
                        'tokens': not c.grant, 'history': history.ready(), **({'save': not c.grant, 'saves': not c.grant} if c.local else {})}}
    if c.local and c.cfg.public:
        out['public_address'] = c.cfg.public_origin or f'http://localhost:{c.cfg.public_port}'       # for links that others can open
    out['private_runs'] = c.jobs.private_default(c.user)                    # what a run without `visibility` gets
    return {**out, 'token': c.core.tokens.view(c.grant)} if c.grant else out


async def tokens(request, c):
    """API tokens of the user himself; a token cannot get here (tokens.allowed)"""
    if request.method == 'GET':
        return c.core.tokens.list(c.user)
    c.limit('tokens', 30, 3600)
    return c.core.tokens.create(c.user, await body(request), c.local)


async def token_delete(request, c):
    c.core.tokens.revoke(c.user, request.path_params['id'])
    return {'ok': True}


async def status(request, c):
    out = {**c.jobs.status(c.user, c.side), 'version': __version__, 'product': 'SimMEIOU 2000', 'ready': c.jobs.ready.is_set(), 'base_ref': f'remote:{OFFICIAL_OWNER}:{c.cfg.base_branch}'}
    if c.local:
        out.update(git=have_git(), eu4=bool(c.cfg.eu4), disk=c.jobs.disk(), problems=[c.jobs.problem] if c.jobs.problem else [])
    return out


# ------------------------------------------------------------------------------------------------ sources
async def sources(request, c):
    q = request.query_params
    return await in_thread(c.sources.listing, c.user['id'], c.side, q.get('q', '')[:200], q.get('kind', '')[:200])


async def refs(request, c):
    items = (await in_thread(c.sources.listing, c.user['id'], c.side))['items']
    return [{'ref': s['id'], 'label': s['label'], **{k: s.get(k) for k in ('sha', 'date', 'author', 'subject', 'prepared')}} for s in items]


async def resolve(request, c):
    c.limit('resolve', 60, 60)
    b = await body(request)
    b = b if isinstance(b, dict) else {}
    s = await in_thread(c.sources.resolve, b.get('input'), c.side, c.may_register and b.get('register') is not False)
    if c.may_run:
        c.sources.used(c.user['id'], s)
    return s


async def refresh(request, c):
    need_git()
    c.limit('refresh', 6, 60)
    b = await body(request)
    want = b.get('repo') if isinstance(b, dict) else None
    owners = c.sources.mirror.owners()
    if want is not None and want not in owners and not (c.local and want in c.sources.repos()):
        raise Fail(404, 'unknown repository')
    ok = True
    for o in owners if want is None else [want] if want in owners else []:
        try:
            await in_thread(c.sources.mirror.refresh, o, 5)
        except GitError:
            ok = False
    c.sources.forget()
    return {'ok': ok, **({} if ok else {'warning': 'could not refresh from GitHub: this is the last known state'})}


async def source(request, c):
    return await in_thread(c.sources.look, request.path_params['id'], c.side)


async def prepare(request, c):
    c.limit('prepare', 30, 60)
    id = request.path_params['id']
    async with c.turn('net'):                                       # not while it waits below
        s, tree = await in_thread(c.sources.freeze, id, c.side)

    done, wait, bad = asyncio.Event(), number(request, 'wait', 0, agents.MOST_WAIT, 0), []

    async def work():
        try:
            async with c.jobs.person(c.user['id']):
                key = await c.jobs.prepare(s, tree if s['kind'] == 'folder' or split_id(id)[0] == 'run' else None)
                done.set()
                await c.jobs.static(key)
        except Fail as e:
            bad.append(e)
        finally:
            done.set()
    ready = c.trees.has(tree) and (c.local or c.trees.is_public(tree))
    t = asyncio.create_task(work())
    c.jobs.background.add(t)
    t.add_done_callback(c.jobs.background.discard)
    if c.may_run:
        c.sources.used(c.user['id'], s)
    if wait and not ready:
        with suppress(asyncio.TimeoutError):
            async with asyncio.timeout(wait):
                await done.wait()
            ready = True                                            # what fails later is only the map
            if bad and not (await in_thread(c.sources.get, id, c.side))['prepared']:
                raise bad[0]
    return JSONResponse({**s, 'prepared': ready}, 202)


async def source_events(request, c):
    """phases until the source is ready; the map images follow as phase "map" """
    id = request.path_params['id']
    s = await in_thread(c.sources.get, id, c.side)
    topic = s.get('snapshot') if s['kind'] == 'folder' else s['sha']

    async def events():
        jobs = c.jobs
        last = None
        for _ in range(3600):
            key = s.get('snapshot') if s['kind'] == 'folder' else c.sources.tree_of_sha(s['sha'])
            if c.trees.has(key) and (c.local or c.trees.is_public(key)):
                yield 'progress', {'phase': 'map', 'progress': 0}
                try:
                    await jobs.static(key)
                except Fail as e:
                    yield 'progress', {'phase': 'done', 'progress': 1, 'warning': f'no map for this source: {e.error}'}
                    return
                yield 'progress', {'phase': 'done', 'progress': 1}
                return
            now = jobs.prep_state.get(topic)
            if now and now != last:
                if now['phase'] == 'failed':                    # of this try, when its task has ended; else of the one before
                    if f'prepare:{topic}' not in jobs.shared_tasks:
                        yield 'progress', now
                        return
                else:
                    last = now
                    if now['phase'] != 'done':
                        yield 'progress', {**now, 'progress': min(now['progress'], 0.99)}
            if jobs.closing:
                return
            if not c.alive():
                return
            await asyncio.sleep(0.25)
    return stream(c, events())


async def source_diff(request, c):
    a = await c.tree(request.path_params['id'])
    b = await c.tree(request.query_params.get('against', ''))
    if request.query_params.get('as') == 'patch':
        data = await in_thread(exports.between, c.trees, b, a)
        return Response(data, media_type='text/x-diff', headers={'Content-Disposition': 'attachment; filename="simmeiou-versions.patch"'})

    def work():
        fa, fb = c.trees.files(a), c.trees.files(b)
        files = sorted(f for f in fa.keys() | fb.keys() if fa.get(f) != fb.get(f))
        script = False
        out = number_changes(literals_of(c.trees.meta / a), literals_of(c.trees.meta / b), files)       # from = the other source, to = this one
        for f in files:
            if f.startswith(('common/', 'events/', 'decisions/')) and '/00-POP_Init' not in f and f.endswith('.txt'):
                if f not in fa or f not in fb or skeleton(c.trees.read(a, f)) != skeleton(c.trees.read(b, f)):
                    script = True
                    break
        n = {'changed': sum(x['from'] is not None and x['to'] is not None for x in out), 'new': sum(x['from'] is None for x in out), 'gone': sum(x['to'] is None for x in out)}
        return {'files': files, 'literals': out[:20000], 'counts': n, 'script_changes': script}
    return await in_thread(work)


# ---- this machine only
def local_only(f):
    async def g(request, c):
        if not c.local:
            raise Fail(404, 'not found')
        return await f(request, c)
    return g


@local_only
async def folders(request, c):
    if request.method == 'GET':
        return c.sources.folder_list()
    b = await body(request)
    return await in_thread(c.sources.add_folder, b.get('path') if isinstance(b, dict) else None, specs.text(b.get('label'), 'label', 80))


@local_only
async def folder_delete(request, c):
    c.sources.remove_folder(request.path_params['id'])
    return {'ok': True}


@local_only
async def folder_detect(request, c):
    have = {r['path'] for r in c.sources.folder_list()}
    found = await in_thread(find_checkouts)
    return {'items': [{'path': f['path'], 'label': f['label'], 'kind': 'repo' if f['git'] else 'folder', 'registered': f['path'] in have, 'ticked': f['ticked']} for f in found]}


@local_only
async def repos(request, c):
    if request.method == 'GET':
        return c.core.db.all('select id, label, path from repos order by id')
    b = await body(request)
    return await in_thread(c.sources.add_repo, b.get('path') if isinstance(b, dict) else None, specs.text(b.get('label'), 'label', 80))


@local_only
async def repo_delete(request, c):
    c.sources.remove_repo(request.path_params['id'])
    return {'ok': True}


@local_only
async def first_run(request, c):
    """what the first start found, and a place to correct it (the launcher asks the same with native dialogs)"""
    if request.method == 'POST':
        b = await body(request)
        if not isinstance(b, dict) or not b or set(b) - {'eu4', 'owner', 'seen', 'private_runs'} or not all(isinstance(v, bool if k in ('seen', 'private_runs') else str) for k, v in b.items()):
            raise Fail(422, 'send {eu4: folder}, {owner: name}, {private_runs: true or false} or {seen: true}')
        if 'seen' in b:
            c.core.db.put('setup-seen', b['seen'])
        if 'private_runs' in b:
            c.cfg.private_runs = b['private_runs']
            save(private_runs=b['private_runs'])
        if 'eu4' in b:
            eu4 = Path(b['eu4'].strip().strip('"')).expanduser()
            eu4 = eu4.parent if eu4.name.lower() in ('eu4.exe', 'eu4') and is_file(eu4) else eu4
            if '\0' in b['eu4'] or not is_eu4(eu4):
                raise Fail(422, 'that is not an EU4 folder', 'choose the folder that contains eu4.exe (or eu4), common and map')
            c.cfg.eu4 = OURS['eu4'] = str(eu4)
            save(eu4=c.cfg.eu4)
        if 'owner' in b:
            if not NAME.match(b['owner']):
                raise Fail(422, 'a name has 1 to 40 letters, digits, spaces and signs like _ - . [ ] !')
            c.core.auth.rename_owner(b['owner'])
            save(owner=b['owner'])
    ok, found = bool(c.cfg.eu4) and is_eu4(Path(c.cfg.eu4)), await in_thread(find_eu4)
    git = have_git()
    # folders found on the machine are proposed once: the page stays until the owner has seen them
    seen = c.core.db.cached('setup-seen', 1e12) or c.sources.folder_list() or c.sources.repos() or not await in_thread(find_checkouts)
    return {'done': ok and bool(seen), 'eu4': {'path': c.cfg.eu4, 'ok': ok} if c.cfg.eu4 else None, 'eu4_candidates': [found] if found else [],
            'git': {'ok': git, **({} if git else {'detail': 'git is missing', 'help': GIT_HELP})}, 'owner': c.cfg.owner, 'private_runs': c.cfg.private_runs, 'engine': c.jobs.engine_name()}


@local_only
async def disk(request, c):
    return await in_thread(c.jobs.usage)


@local_only
async def fs_list(request, c):
    """folders below a folder, for the picker"""
    want = request.query_params.get('path', '')

    def work():
        if not want and os.name == 'nt':
            return {'path': '', 'parent': None, 'dirs': [{'name': str(d), 'path': str(d), 'meiou': False} for d in drives()]}
        p = Path(want).expanduser() if want else Path.home()
        if '\0' in want or not p.is_absolute() or not is_dir(p):
            raise Fail(422, 'that folder does not exist')
        dirs = [{'name': d.name, 'path': str(d), 'meiou': has_src(d), 'eu4': is_eu4(d)} for d in folders_in(p) if d.name[0] != '.']
        up = str(p.parent) if p.parent != p else '' if os.name == 'nt' else None
        return {'path': str(p), 'parent': up, 'meiou': has_src(p), 'eu4': is_eu4(p), 'dirs': dirs[:2000]}
    return await in_thread(work)


# ------------------------------------------------------------------------------------------------ content of a source
def file_json(path):
    return Response(path.read_bytes(), media_type='application/json')


async def knobs(request, c):
    return file_json(c.meta(await c.tree(ref_of(request)), 'knobs.json'))


async def keys(request, c):
    path = c.meta(await c.tree(ref_of(request)), 'keys.json')
    return await in_thread(plugins.read_keys, path)


async def patches(request, c):
    rows = json.loads(c.meta(await c.tree(ref_of(request)), 'patches.json').read_text(encoding='utf-8'))
    return [{k: v for k, v in p.items() if k != 'edits'} for p in rows]


async def literals(request, c):
    q = request.query_params
    tree = await c.tree(ref_of(request))
    if request.query_params.get('id') and (ids := q.getlist('id')[:200]):                                # these numbers and no others
        return await in_thread(lambda: literals_of(c.trees.meta / tree).find(ids))
    args = (q.get('q', '')[:400], q.get('file', '')[:400], q.get('def', '')[:200], number(request, 'limit', 1, 1000, 100), number(request, 'offset', 0, 10 ** 8, 0))

    return await in_thread(lambda: literals_of(c.trees.meta / tree).search(*args))


async def source_text(request, c):
    tree = await c.tree(ref_of(request))
    a = number(request, 'from', 1, 10 ** 8, 1)
    b = number(request, 'to', 1, 10 ** 8, a + 199)
    if not a <= b < a + 2000:
        raise Fail(422, 'ask for 1 to 2000 lines')

    def work():
        rows, total = c.trees.lines(tree, request.query_params.get('file', ''), a, b)
        return {'lines': [x[:2000] for x in rows], 'from': a, 'total': total}
    return await in_thread(work)


async def static(request, c):
    folder = await c.jobs.static(await c.tree(ref_of(request)))
    return tagged(request, folder, 'static.json', 'application/json')


async def map_file(request, c):
    from .static_data import MAP_FILES
    name = request.path_params['name']
    if name not in MAP_FILES:
        raise Fail(404, 'not found')
    return tagged(request, await c.jobs.static(await c.tree(ref_of(request))), name, MAP_FILES[name])


def tagged(request, folder, name, kind):
    """a file with an ETag, compressed when a compressed copy lies next to it"""
    st = (folder / name).stat()
    head = {'ETag': f'"{st.st_mtime_ns:x}-{st.st_size:x}"', 'Cache-Control': 'private, no-cache', 'Vary': 'Accept-Encoding'}
    if request.headers.get('if-none-match', '').removeprefix('W/') == head['ETag']:
        return Response(status_code=304, headers=head)
    path = folder / name
    if 'gzip' in request.headers.get('accept-encoding', '') and (folder / f'{name}.gz').is_file():
        path = folder / f'{name}.gz'
        head['Content-Encoding'] = 'gzip'
    return FileResponse(path, media_type=kind, headers=head)


# ------------------------------------------------------------------------------------------------ runs
async def runs(request, c):
    if request.method == 'POST':
        c.limit('runs', 120, 3600)
        return await c.jobs.submit(c.user, c.no_publishing(await body(request)), c.side)
    q = request.query_params
    return await in_thread(c.jobs.list, c.user, c.side, q.get('q', '')[:200], flag(request, 'mine'), flag(request, 'pinned'),
                                   None, number(request, 'limit', 1, 1000, 500), number(request, 'offset', 0, 10 ** 6, 0))


async def run(request, c):
    if request.method == 'GET':
        if wait := number(request, 'wait', 0, agents.MOST_WAIT, 0):
            await agents.settle(c, c.run(request)['id'], wait)
        out = c.jobs.view(c.run(request), c.side)
        return {**out, 'moved': await in_thread(c.sources.moved, out['source'], c.side)}
    r = c.own_run(request)
    if request.method == 'PATCH':
        return c.jobs.view(c.jobs.patch(r, c.no_publishing(await body(request)), c.side, c.admin), c.side)
    await c.jobs.delete(r['id'])
    return {'ok': True}


async def run_cancel(request, c):
    r = c.own_run(request)
    await c.jobs.cancel(r['id'])
    return c.jobs.view(c.run(request), c.side)


async def run_move(request, c):
    r, b = c.own_run(request), await body(request)
    c.jobs.move(r, b.get('to') if isinstance(b, dict) else None, c.admin)
    return c.jobs.queue(c.user, c.side)


async def run_events(request, c):
    r, jobs = c.run(request), c.jobs

    async def events():
        feed = listen(jobs, f"run:{r['id']}")
        first = asyncio.ensure_future(anext(feed, None))            # subscribed before the first answer: nothing gets lost
        await asyncio.sleep(0)
        try:
            now = jobs.view(jobs.see(r['id'], c.side), c.side)
            yield 'state', {k: now[k] for k in ('state', 'iter', 'error', 'seconds', 'phase', 'summary')}
            work = next((w for w in jobs.work.values() if r['id'] in w.runs), None)
            if work and work.last:
                yield 'progress', work.last
            while now['state'] in ('queued', 'running'):
                item = await first
                if not jobs.visible(jobs.row(r['id']), c.side):    # unpublished or deleted meanwhile
                    return
                yield item
                if jobs.closing or item and item[0] == 'state' and item[1]['state'] not in ('queued', 'running'):
                    return
                first = asyncio.ensure_future(anext(feed, None))
        except Fail:
            return
        finally:
            first.cancel()
            with suppress(asyncio.CancelledError, StopAsyncIteration):
                await first
            await feed.aclose()
    return stream(c, events())


async def data_of(request, c):
    r = c.run(request)
    return r, c.seen(await in_thread(c.jobs.data, r))


async def static_of(r, c):
    folder = await c.jobs.static(r['tree'])
    st = await in_thread(c.core.static, folder)
    if not str(r['id']).startswith('save'):
        return st
    path = c.jobs.data(r).dir / 'politics.json'
    return await in_thread(c.core.json.get, (str(path), path.stat().st_mtime_ns), lambda: savegame.with_politics(st, json.loads(path.read_text(encoding='utf-8'))))


async def groups_of(request, r, c, land=None):
    """(static payload getter, aggregate.Chooser) for calls with a group of provinces as scope. land: the run whose countries count instead,
    when two worlds with other borders are compared"""
    st = await static_of(c.jobs.see(land, c.side) if land else r, c) if request.query_params.get('scope') in FOLDS else {}
    how = request.query_params.get('agg')
    if how not in (None, *HOWS):
        raise Fail(422, 'agg is one of ' + ', '.join(HOWS))
    return lambda: st, Chooser(how, await in_thread(known_keys, c, r) if st else None)


def known_keys(c, r):
    """names from keys.txt: such a key may be 0 everywhere, which the engine does not write"""
    try:
        return {k['key'] for k in plugins.read_keys(c.meta(r['tree'], 'keys.json'))}
    except OSError:
        return set()


async def run_index(request, c):
    _, d = await data_of(request, c)
    return d.overview()


async def run_series(request, c):
    r, d = await data_of(request, c)
    st, agg = await groups_of(request, r, c)
    args = request.query_params.get('scope', 'world'), words(request, 'ids', 500), words(request, 'keys', 500), st, agg
    if flag(request, 'band') or flag(request, 'seeds'):
        many, seeds = members_of(d)
        out = {**await in_thread(lambda: EnsembleData(many, seeds).series(*args, band=flag(request, 'band'), each=flag(request, 'seeds'))), 'seeds': seeds}
    else:
        out = await in_thread(d.series, *args)
    return {**out, **({'agg': agg.used} if agg.used else {})}


async def run_table(request, c):
    r, d = await data_of(request, c)
    st, agg = await groups_of(request, r, c, request.query_params.get('land'))
    ks = words(request, 'keys', 200)
    if not ks:
        raise Fail(422, 'keys are missing')
    scope = request.query_params.get('scope', 'province')
    many, seeds = members_of(d)

    async def packed(ids, v, **head):
        """names=1: the rows' ids (tags, names of areas ...) as a JSON list behind the numbers, because their places differ from version to version"""
        data = pack(await row_ids(r, c, scope, ids), v)
        if flag(request, 'names'):
            names = json.dumps([str(i) for i in ids]).encode()
            data, head['X-Names'] = data + names, str(len(names))
        if agg.used:
            head['X-Agg'] = ';'.join(agg.used[k] for k in ks)
        return Response(data, media_type='application/octet-stream', headers={'X-Keys': ','.join(ks), **head})
    if flag(request, 'seeds'):                                  # one block of columns per seed
        if len(ks) * len(many) > 400:
            raise Fail(422, 'too much at once', f'ask for at most {400 // len(many)} keys of {len(many)} seeds')
        ids, v = await in_thread(EnsembleData(many, seeds).each, scope, ks, iteration(request, r), st, agg, await in_thread(known_keys, c, r))
        return await packed(ids, v.reshape(-1, len(ids)), **{'X-Seeds': ','.join(map(str, seeds))})
    ids, _, mid, low, high = await in_thread(EnsembleData(many, seeds).bands, scope, ks, iteration(request, r), st, agg, await in_thread(known_keys, c, r))
    band = flag(request, 'band')
    return await packed(ids, np.concatenate([mid, low, high]) if band else mid, **({'X-Spread': 'low,high'} if band else {}))


def iteration(request, r):
    """the wanted recorded iteration; none, or the last one, = the final state"""
    it = number(request, 'iter', 0, 10000)
    return None if it == json.loads(r['spec'])['iters'] else it


async def row_ids(r, c, scope, ids):
    """row numbers of a table: province ids; else the place in `countries` or in the map group of the static payload"""
    if scope not in ('country', 'owner', *GROUPS):
        return ids
    try:
        st = await static_of(r, c)
        at = {k: n for n, k in enumerate(st['groups'][scope] if scope in GROUPS else [x['tag'] for x in st['countries']])}
        return [at.get(tag, len(at) + n) for n, tag in enumerate(ids)]
    except Fail:
        return list(range(len(ids)))


async def run_graphs(request, c):
    c.run(request)
    cat = plugins.catalogue('graphs', {'graphs': []})
    if request.query_params.get('full'):
        return cat
    return [{k: g.get(k) for k in ('id', 'title', 'page', 'doc', 'unit', 'group', 'what', 'look')} for g in cat['graphs']]


async def run_graph(request, c):
    _, d = await data_of(request, c)
    g = next((g for g in plugins.catalogue('graphs', {'graphs': []})['graphs'] if g['id'] == request.path_params['gid']), None)
    mod = plugins.tool(c.cfg.tools, 'simcheck', 'graph')
    if not g or not mod:
        raise Fail(404, 'unknown graph')

    band = flag(request, 'band')

    def work():
        parts = []                                          # the graph of every member: a median of ratios is no ratio of medians
        for m in members_of(d)[0]:
            iters, world = m.some(lambda x: numbers(listed(x)))
            parts.append((iters, mod.graph(g, world) if iters else []))
        n = min(len(p[0]) for p in parts)
        series = []
        for lines in zip(*(p[1] for p in parts)):
            mid, low, high = middle([numbers(x['values'][:n]) for x in lines])
            series.append({**lines[0], 'values': lists(mid), **({'low': lists(low), 'high': lists(high)} if band else {})})
        return {**{k: g.get(k) for k in ('id', 'title', 'unit', 'scale', 'format', 'what', 'look')}, 'x': parts[0][0][:n], 'series': series}
    return await in_thread(work)


async def run_checks(request, c):
    """sanity checks; for an ensemble the median value, and how many members got which mark"""
    r, d = await data_of(request, c)
    mod = plugins.tool(c.cfg.tools, 'simcheck', 'checks', 'World')
    if not mod:
        return []
    try:
        st = await static_of(r, c) if d.done else None
    except Fail:
        st = None

    def one(m):
        _, series = m.world()
        world = None
        if st and st.get('provinces'):
            ids, info = m.ids['province'], m.index['final']['province']
            owned = {p['id'] for p in st['provinces'] if p.get('owner')} - {DUMMY}
            cols = {k: n for n, k in enumerate(info['keys'])}

            def get(k):
                if k not in cols:
                    return np.zeros(len(ids), np.int64)
                a = m.raw(info, cols[k], len(ids))
                return np.where(a == np.iinfo(a.dtype).min, 0, a).astype(np.int64)
            groups = {s: {k: g['members'] for k, g in st['groups'].get(s, {}).items()} for s in ('continent', 'superregion', 'region', 'area')}
            world = mod.World(get, ids, np.isin(ids, list(owned)), groups)
        return ([m.script_check()] if m.index.get('final') else []) + (mod.checks({k: [0.0 if x is None else x for x in v] for k, v in series.items()}, world) if series else [])

    def work():
        parts = [one(m) for m in members_of(d)[0]]
        if len(parts) == 1:
            return parts[0]
        out = []
        for same in zip(*parts):
            ranked = sorted((x for x in same if x['value'] is not None), key=lambda x: x['value'])
            mid = ranked[len(ranked) // 2] if ranked else same[0]
            marks = [x['status'] for x in same]
            out.append({**mid, 'members': {m: marks.count(m) for m in ('ok', 'warn', 'bad', 'na')}})
        return out
    return early(await in_thread(work), json.loads(r['spec'])['iters'])


SETTLED = 300                                                   # iterations after which the expected ranges hold: the committed sims have 350


def early(rows, iters):
    """`early`: the expected range belongs to a sim that has settled, and this one is short and still moving. Then `wrong` says nothing about the script.
    Rules (basis: rule) hold at any time. Also what the web app needs to go from a check to its cause: names of the log, a key, and a filter for the places"""
    table = {x['id']: x for x in plugins.catalogue('checks', {'checks': []})['checks']}
    moving = iters < SETTLED and any(x['id'] in ('wealth_drift', 'price_settled') and x['status'] != 'ok' for x in rows)
    out = []
    for x in rows:
        t = table.get(x['id'], {})
        x = {**x, **({'early': True} if moving and t and t.get('basis') != 'rule' else {})}
        log = list(dict.fromkeys(re.findall(r'\b(?:last|change|mean|wobble)\("([^"]+)"', t.get('expr', ''))))
        where = re.findall(r'\bpshare\("(\w+)", "([<>])", ([\d.]+)', t.get('expr', ''))
        if log:
            x['log'] = log[:6]
        if where:
            x['where'] = {'key': where[0][0], 'filter': ' or '.join(f'{k} {op} {v}' for k, op, v in where)}
        out.append(x)
    return out


def download(data, name, kind):
    return Response(data, media_type=kind, headers={'Content-Disposition': f'attachment; filename="{name}"'})


async def export_csv(request, c):
    r, d = await data_of(request, c)
    scope = request.query_params.get('scope', 'province')
    st, agg = await groups_of(request, r, c)
    names = {}
    if scope in ('province', 'country'):
        with suppress(Fail):
            s = await static_of(r, c)
            names = {p['id']: p['name'] for p in s['provinces']} if scope == 'province' else {x['tag']: x['name'] for x in s['countries']}

    def work():
        ks = words(request, 'keys', 5000)
        if scope == 'world':
            iters, world = d.world()
            ks = ks or list(world)
            if missing := [k for k in ks if k not in world]:
                raise Fail(422, 'not recorded: ' + ', '.join(missing[:10])[:300])
            return exports.csv_text(iters, None, ks, np.array([numbers(world[k]) for k in ks]).reshape(len(ks), len(iters)))
        ks = ks or d.overview()['keys']['country' if scope == 'country' else 'province']
        ids, label, v = d.table(scope, ks, iteration(request, r), st, agg, known_keys(c, r))
        return exports.csv_text(ids, label or (names and [names.get(i, '') for i in ids]), ks, v)
    text = await in_thread(work)
    return download(text, f"simmeiou-{r['id']}-{scope}.csv", 'text/csv; charset=utf-8')


async def export_popinit(request, c):
    r, d = await data_of(request, c)
    c.limit('popinit', 10, 60)
    make = start_state(c, r, d)

    def work():
        seed, files = make()
        return seed, exports.zipped(files)
    seed, data = await in_thread(work)
    return download(data, f"simmeiou-{r['id']}-popinit-seed{seed}.zip", 'application/zip')


def start_state(c, r, d):
    """what makes (seed, {file name: bytes}) of a finished run; of an ensemble: those of its most typical member, because medians are no
    state of the world"""
    if json.loads(r['spec']).get('ingame'):
        raise Fail(422, 'this sim was made in the game: its files are in its commit', f"events/00-POP_Init-*.txt of {json.loads(r['source'])['sha'][:9]}")
    if not d.done:
        raise Fail(409, 'this run is not finished')
    if not c.trees.has(r['tree']):
        raise Fail(410, 'the source files of this run are no longer stored', 'prepare the source again')

    def work():
        many, seeds = members_of(d)
        n = d.typical() if len(many) > 1 else 0
        m = many[n]
        return seeds[n], exports.popinit(c.cfg.tools, m.dir, c.trees.path(r['tree']))
    return work


# ------------------------------------------------------------------------------------------------ ensembles and comparisons
async def ensemble(request, c):
    return c.jobs.ensemble(request.path_params['id'], c.side)


async def climates(request, c):
    """climate scenarios for `climate` in a run; none for a version that does not set the climate of its provinces in the script"""
    rows = history.climates(c.cfg.tools)
    ref = request.query_params.get('ref')
    if ref and rows:
        with suppress(NotPrepared):                                 # then nobody knows yet, and a run would say so
            tree = await c.tree(ref)
            if history.SETUP not in await in_thread(c.trees.files, tree):
                rows = []
    return {'items': rows}


async def seeds(request, c):
    """presets for `seed`: the dice of sims that MEIOU committed"""
    d = json.loads((Path(__file__).parent / 'seeds.json').read_text(encoding='utf-8'))
    return {'standard': specs.ensembles.seed_list(specs.ensembles.STANDARD, specs.ensembles.MOST), 'presets': d['seeds'], 'about': d['about']}


async def ingame(request, c):
    """GET: the sims people ran in the game and committed; `run` is there once somebody has opened it. POST {sha}: opens one as a run"""
    if request.method == 'POST':
        c.limit('prepare', 30, 60)
        b = await body(request)
        sha = b.get('sha') if isinstance(b, dict) else None
        if not isinstance(sha, str) or not re.fullmatch(r'[0-9a-f]{7,40}', sha):
            raise Fail(422, 'sha (the commit of the sim) is missing')
        full = [s['sha'] for s in await in_thread(c.sources.sims) if s['sha'].startswith(sha)]
        return c.jobs.view(await c.jobs.open_sim(full[0] if len(full) == 1 else sha, c.core.auth.owner()), c.side)
    have = {r['id']: r['state'] for r in c.core.db.all("select id, state from runs where id like 'sim%'")}
    return {'items': [{**s, 'run': run_id(s['sha']), 'state': have.get(run_id(s['sha']))} for s in await in_thread(c.sources.sims)]}


async def saves(request, c):
    """GET: the saved games of this machine that were played with MEIOU, the newest first; `run` is there for those that were opened; `installs` = the games they belong to, the default first.
    POST {path}, or {newest: "auto" | "any"} of the first game that has one: opens one"""
    if request.method == 'GET':
        open_ = [r for r in c.core.db.all("select id, spec, state, result from runs where id like 'save%' and state<>'failed' order by created desc") if r['state'] != 'done' or c.jobs.stored(r)]
        have = {tuple(json.loads(r['spec'])['save'][k] for k in ('file', 'bytes', 'time')): r['id'] for r in open_}
        rows = await in_thread(lambda: [{**s, 'run': have.get((Path(s['path']).name, s['bytes'], s['written']))} for s in map(seen_save, savegame.saves()) if s.get('meiou') or s.get('error')])
        return {'items': rows, 'installs': [{'name': k, 'path': str(p)} for k, p in (await in_thread(savegame.places)).items()], 'open': [c.jobs.view(c.jobs.row(r['id']), c.side) for r in open_]}
    c.limit('prepare', 30, 60)
    b = await body(request)
    if not isinstance(b, dict) or len(b) != 1 or not {'path', 'newest'} & set(b):
        raise Fail(422, 'send {path} or {newest: "auto" | "any"}')
    here = await in_thread(savegame.saves)
    if 'newest' in b:
        fit = (s for k in savegame.places() for s in here if s['install'] == k and (s['auto'] or b['newest'] == 'any') and seen_save(s).get('meiou'))
        hit = await in_thread(next, fit, None)
        if not hit:
            raise Fail(404, 'there is no autosave of a game with MEIOU' if here else 'no saved game was found on this machine', 'choose a file instead')
    else:                                                           # only what the list shows: a page cannot ask for any other file
        hit = next((s for s in here if s['path'] == b['path']), None)
        if not hit:
            raise Fail(404, 'this save is not there any more')
    return c.jobs.view(await c.jobs.open_save(hit['path'], c.core.auth.owner()), c.side)


async def save_upload(request, c):
    """a save somebody chose in the browser, as it is; ?name= its file name, ?time= when it was written, in seconds"""
    c.limit('prepare', 30, 60)
    name = re.split(r'[\\/]', request.query_params.get('name', ''))[-1][:200] or 'save.eu4'
    path, when = c.jobs.runs_dir / f'upload-{secrets.token_hex(6)}.eu4', number(request, 'time', 0, 10 ** 11, 0)      # its own name is only shown
    try:
        n = 0
        with open(path, 'wb') as f:
            async for x in request.stream():
                n += len(x)
                if n > savegame.MOST_FILE:
                    raise Fail(413, 'this file is too large')
                await in_thread(f.write, x)
        if when:
            os.utime(path, (when, when))
        return c.jobs.view(await c.jobs.open_save(path, c.core.auth.owner(), name), c.side)
    finally:
        await in_thread(path.unlink, True)


KNOWN_SAVES = {}


def seen_save(s):
    """a row of the list with date and country from the head of the file"""
    key = (s['path'], s['bytes'], s['time'])
    if key not in KNOWN_SAVES:
        if len(KNOWN_SAVES) > 1000:
            KNOWN_SAVES.clear()
        try:
            h = savegame.peek(s['path'])
            KNOWN_SAVES[key] = {'date': h['date'], 'country': h['country'], 'meiou': any('MEIOU' in m or 'M&T' in m for m in h['mod_names'])}
        except (savegame.Unreadable, OSError) as e:
            KNOWN_SAVES[key] = {'error': str(e)[:200]}
    return {**s, 'time': iso(s['time']), 'written': round(s['time']), **KNOWN_SAVES[key]}


async def politics(request, c):
    """who owns what in a saved game, and who owned it before"""
    r, d = await data_of(request, c)
    if not (d.dir / 'politics.json').is_file():
        raise Fail(404, 'only a saved game has this')
    return tagged(request, d.dir, 'politics.json', 'application/json')


async def baseline(request, c):
    """GET: the ensemble that says how large plain dice noise is. POST {id} or {id: null}: choose it (admin)"""
    if request.method == 'POST':
        c.need_admin()
        b = await body(request)
        id = b.get('id') if isinstance(b, dict) else None
        if id is not None:
            r = c.jobs.see(id, c.side)
            if r['state'] != 'ensemble' or r['visibility'] != 'shared' or c.jobs.view(r, c.side)['members']['done'] < 3:
                raise Fail(422, 'the baseline must be a shared ensemble with at least 3 finished seeds')
            c.core.db.run('update runs set pinned=1 where id=? or ensemble=?', id, id)
        c.core.db.put('baseline', id)
    r = base_run(c)
    return {'baseline': c.jobs.view(r, c.side) if r else None}


def base_run(c):
    r = c.jobs.row(c.core.db.cached('baseline', 1e12))
    return r if c.jobs.visible(r, c.side) and r['visibility'] == 'shared' else None


async def sides(request, c):
    """what a comparison needs: both sides and the baseline, each as (run row, data, static getter)"""
    out = []
    a, b = (c.jobs.see(request.query_params.get(x, ''), c.side) for x in ('a', 'b'))
    for r in (a, b, base_run(c)):
        if r is None:
            out.append(None)
            continue
        try:
            d = c.seen(await in_thread(c.jobs.data, r))
            st = await static_of(r, c) if request.query_params.get('scope') in FOLDS else {}
        except Fail:
            if len(out) < 2:
                raise
            out.append(None)
            continue
        out.append((r, d, lambda st=st: st))
    return out


def judged(request, c, parts, scope, ks, agg, it):
    """(row ids of side a, comparison) of one scope, a few keys at a time: up to 48 runs are in memory for each"""
    out = [judged_part(request, c, parts, scope, ks[n:n + 15], agg, it) for n in range(0, len(ks), 15)]
    return out[0][0], {**out[0][1], **{f: np.concatenate([d[f] for _, d in out]) for f in ('a', 'b', 'diff', 'spread', 'signal')}}


def judged_part(request, c, parts, scope, ks, agg, it):
    """the rows of b and the baseline are matched by id"""
    ids, stacks = None, []
    for n, p in enumerate(parts):
        if p is None:
            stacks.append((None, None))
            continue
        r, d, st = p
        many, dice = members_of(d)
        if n == 2 and it is not None:                   # another length: only its final state says something
            stacks.append((None, None))
            continue
        rows, _, v = EnsembleData(many, dice).stack(scope, ks, it, st, agg, known_keys(c, r) | set(ks) if n else known_keys(c, r))
        if ids is None:
            ids = rows
        elif rows != ids:
            at = {x: k for k, x in enumerate(rows)}
            pick = np.array([at.get(x, -1) for x in ids], int)
            v = np.where(pick >= 0, v[:, :, pick], np.nan)
        stacks.append((v, dice))
    (va, sa), (vb, sb), (base, _) = stacks
    return ids, compare(va, vb, sa, sb, base)


async def compare_table(request, c):
    """binary like /table with five blocks of columns: a, b, diff, spread, signal"""
    parts = await sides(request, c)
    scope, ks = request.query_params.get('scope', 'province'), words(request, 'keys', 60)
    if not ks:
        raise Fail(422, 'keys are missing')
    _, agg = await groups_of(request, parts[0][0], c)
    ids, d = await in_thread(judged, request, c, parts, scope, ks, agg, iteration(request, parts[0][0]))
    blocks = ('a', 'b', 'diff', 'spread', 'signal')
    return Response(pack(await row_ids(parts[0][0], c, scope, ids), np.concatenate([d[x] for x in blocks])), media_type='application/octet-stream',
                    headers={'X-Keys': ','.join(ks), 'X-Blocks': ','.join(blocks), 'X-Signals': ','.join(SIGNALS), 'X-Basis': f"{d['basis']};n={d['n']}"})


async def compare_world(request, c):
    """world values of both sides with signal, the last ones or those of `iter`; keys empty = all, the largest relative differences first"""
    parts = await sides(request, c)
    ks, it = words(request, 'keys', 1000), number(request, 'iter', 0, 10000)

    def at(iters, world):
        n = -1 if it is None else next((i for i in range(len(iters) - 1, -1, -1) if iters[i] <= it), 0)
        return {k: v[n] for k, v in world.items() if v and v[n] is not None}

    def work():
        ends = []
        for p in parts:
            if p is None:
                ends.append((None, None))
                continue
            many, dice = members_of(p[1])
            ends.append(([at(*m.world()) for m in many], dice))
        (ea, sa), (eb, sb), (e0, _) = ends
        names = [k for k in (ks or ea[0]) if all(k in x for x in ea + eb)]
        if not names:
            return {'basis': 'none', 'n': 0, 'items': []}

        def grid(e):
            return np.array([[x.get(k, np.nan) for k in names] for x in e], float)
        d = compare(grid(ea), grid(eb), sa, sb, grid(e0) if e0 else None)
        rows = [{'key': k, 'a': a, 'b': b, 'diff': x, 'rel': x / abs(a) if a else None, 'spread': None if s != s else s, 'signal': SIGNALS[g]}
                for k, a, b, x, s, g in zip(names, *(d[f].tolist() for f in ('a', 'b', 'diff', 'spread', 'signal')))]
        if not ks:
            rows.sort(key=lambda x: (SIGNALS.index(x['signal']) < 2, -abs(x['rel'] or 0)))
        return {'basis': d['basis'], 'n': d['n'], 'items': rows}
    return await in_thread(work)


async def compare_movers(request, c):
    """the rows of one key that differ most; `hide=noise` leaves out what dice explain"""
    parts = await sides(request, c)
    scope, ks = request.query_params.get('scope', 'province'), words(request, 'keys', 1)
    if not ks:
        raise Fail(422, 'keys must name one key')
    limit = number(request, 'limit', 1, 1000, 50)
    _, agg = await groups_of(request, parts[0][0], c)
    ids, d = await in_thread(judged, request, c, parts, scope, ks, agg, iteration(request, parts[0][0]))
    rows = [{'id': i, 'a': a, 'b': b, 'diff': x, 'spread': None if s != s else s, 'signal': SIGNALS[g]}
            for i, a, b, x, s, g in zip(ids, *(d[f][0].tolist() for f in ('a', 'b', 'diff', 'spread', 'signal'))) if x == x and x]
    if request.query_params.get('hide') == 'noise':
        rows = [r for r in rows if r['signal'] not in ('noise', 'unknown')]
    rows.sort(key=lambda r: -abs(r['diff']))
    return {'key': ks[0], 'scope': scope, 'basis': d['basis'], 'n': d['n'], 'total': len(rows), 'items': rows[:limit]}


# ------------------------------------------------------------------------------------------------ sweeps and queue
async def sweeps(request, c):
    c.limit('runs', 120, 3600)
    b = await body(request)
    c.no_publishing(b.get('base') if isinstance(b, dict) else None)
    return await c.jobs.sweep(c.user, b, c.side)


async def sweep(request, c):
    return c.jobs.sweep_view(request.path_params['id'], c.user, c.side)


async def queue(request, c):
    return c.jobs.queue(c.user, c.side)


async def queue_estimate(request, c):
    if request.method == 'GET':
        return c.jobs.estimate(c.user, number(request, 'iters', 1, 1000, 350), number(request, 'runs', 1, 800, 1))
    b = await body(request)
    b = b if isinstance(b, dict) else {}
    return c.jobs.estimate(c.user, specs.whole(b.get('iters'), 'iters', 1, 1000, 350), specs.whole(b.get('runs'), 'runs', 1, 800, 1))


async def queue_order(request, c):
    b = await body(request)
    c.jobs.order(c.user, b.get('run_ids') if isinstance(b, dict) else None, c.side)
    return c.jobs.queue(c.user, c.side)


async def queue_events(request, c):
    jobs = c.jobs

    async def events():
        last, sent = None, 0
        feed = listen(jobs, 'queue', 10)
        try:
            yield 'queue', jobs.queue_text(c.user, c.side)
            async for _ in feed:
                pause = max(1, len(jobs.snapshot(c.side)['waiting']) / 200)        # at most one a second, the newest state
                if time.time() - sent < pause:
                    await asyncio.sleep(pause - (time.time() - sent))
                    if jobs.closing:
                        return
                now = jobs.queue_text(c.user, c.side)
                sent = time.time()
                if now != last:
                    last = now
                    yield 'queue', now
                else:
                    yield None
        finally:
            await feed.aclose()
    return stream(c, events())


async def queue_pause(request, c):
    c.need_admin()
    b = await body(request)
    if not isinstance(b, dict) or not isinstance(b.get('paused'), bool):
        raise Fail(422, 'send {paused: true or false}')
    c.jobs.pause(b['paused'], c.side)
    return c.jobs.queue(c.user, c.side)


# ------------------------------------------------------------------------------------------------ web app
async def web(request):
    c = request.scope['simlab']
    root = c.cfg.web
    path = request.path_params.get('path', '')
    if path.startswith('api') and path[3:4] in ('', '/'):
        return problem(404, {'error': 'not found'})
    parts = path.split('/')
    f = root.joinpath(*parts) if all(p and p[0] != '.' and '\\' not in p and ':' not in p and p.isprintable() for p in parts) else root / 'index.html'
    if not f.is_file() or not f.resolve().is_relative_to(root.resolve()):
        if path.startswith('assets/'):
            return problem(404, {'error': 'not found'})
        f = root / 'index.html'
    if not f.is_file():
        return Response('The web app is not built: web/dist is missing.', 503, media_type='text/plain')
    hashed = path.startswith('assets/')
    return FileResponse(f, headers={'Cache-Control': 'public, max-age=31536000, immutable' if hashed else 'no-cache'})


# ------------------------------------------------------------------------------------------------ assembly
def answer(request, c, out):
    if isinstance(out, Response):
        return out
    return JSONResponse(agents.pick(request, {**out, 'mock': True} if c.mock and isinstance(out, dict) else out))


def api(path, f, *methods):
    async def call(request):
        c, cost = request.scope['simlab'], COST.get(f)
        if not cost:
            return c.marked(answer(request, c, await f(request, c)))
        async with c.turn(cost):
            out = await f(request, c)
            return c.marked(out if isinstance(out, Response) else await in_thread(answer, request, c, out))         # may be megabytes
    return Route('/api' + path, call, methods=list(methods) or ['GET'])


async def failed(request, e):
    return problem(e.status, e.body())


async def http_error(request, e):
    return problem(e.status_code, {'error': 'not found' if e.status_code == 404 else 'not allowed'})


async def git_error(request, e):
    log.warning('git: %s', e)
    return problem(502, {'error': 'GitHub could not be reached', 'hint': 'try again in a minute'})


async def crashed(request, e):
    ref = secrets.token_hex(4)
    log.error('error %s in %s %s', ref, request.method, request.url.path, exc_info=e)
    return problem(500, {'error': f'internal error {ref}'})


# what needs a turn (TURNS): git and GitHub, much memory and processor time, downloads, the map
from . import agents, apply, codepage  # noqa: E402    (they use the functions above)

COST = {**dict.fromkeys((sources, refs, resolve, refresh, source, runs, sweeps, ingame), 'net'),
        **dict.fromkeys((source_diff, source_text, literals, run_series, run_table, run_graph, run_checks, compare_table, compare_world, compare_movers,
                         agents.search, agents.knob, agents.run_query, agents.run_metric, agents.compare_query, agents.compare_metric,
                         politics, agents.run_history, agents.history_observations, agents.history_metrics, agents.history_sources, agents.history_places, climates), 'heavy'),
        **dict.fromkeys((export_csv, export_popinit), 'export'), **dict.fromkeys((static, map_file), 'map'), **apply.costs(), **codepage.costs()}
ROUTES = [
    api('/login', login, 'GET', 'POST'), api('/logout', logout, 'POST'), api('/me', me), api('/status', status),
    api('/tokens', tokens, 'GET', 'POST'), api('/tokens/{id}', token_delete, 'DELETE'),
    api('/refs', refs), api('/refs/fetch', refresh, 'POST'),
    api('/sources', sources), api('/sources/resolve', resolve, 'POST'), api('/sources/refresh', refresh, 'POST'),
    api('/sources/{id:path}/prepare', prepare, 'POST'), api('/sources/{id:path}/events', source_events),
    api('/sources/{id:path}/diff', source_diff), api('/sources/{id:path}', source),
    api('/folders', folders, 'GET', 'POST'), api('/folders/detect', folder_detect, 'POST'), api('/folders/{id:int}', folder_delete, 'DELETE'),
    api('/repos', repos, 'GET', 'POST'), api('/repos/{id}', repo_delete, 'DELETE'), api('/fs/list', fs_list),
    api('/setup', first_run, 'GET', 'POST'), api('/disk', disk),
    api('/knobs', knobs), api('/literals', literals), api('/source', source_text), api('/keys', keys), api('/patches', patches),
    api('/static', static), api('/map/{name}', map_file),
    api('/runs', runs, 'GET', 'POST'), api('/runs/{id}', run, 'GET', 'PATCH', 'DELETE'), api('/runs/{id}/cancel', run_cancel, 'POST'),
    api('/runs/{id}/move', run_move, 'POST'), api('/runs/{id}/events', run_events), api('/runs/{id}/index', run_index),
    api('/runs/{id}/series', run_series), api('/runs/{id}/table', run_table), api('/runs/{id}/graphs', run_graphs),
    api('/runs/{id}/graphs/{gid}', run_graph), api('/runs/{id}/checks', run_checks), api('/runs/{id}/export/csv', export_csv),
    api('/runs/{id}/export/popinit', export_popinit),
    api('/ensembles/{id}', ensemble), api('/history/climate', climates), api('/seeds', seeds), api('/ingame', ingame, 'GET', 'POST'),
    api('/saves', apply.hidden(saves), 'GET', 'POST'), api('/saves/upload', apply.hidden(save_upload), 'POST'), api('/runs/{id}/politics', politics), api('/baseline', baseline, 'GET', 'POST'),
    api('/compare', compare_table), api('/compare/world', compare_world), api('/compare/movers', compare_movers),
    api('/sweeps', sweeps, 'POST'), api('/sweeps/{id}', sweep),
    api('/queue', queue), api('/queue/events', queue_events), api('/queue/estimate', queue_estimate, 'GET', 'POST'), api('/queue/order', queue_order, 'POST'), api('/queue/pause', queue_pause, 'POST'),
    *agents.routes(api), *apply.routes(api), *codepage.routes(api),
    Route('/{path:path}', web, methods=['GET']),
]


def make_app(core, local):
    """the ASGI app of one listener"""
    @asynccontextmanager
    async def life(app):
        await core.start()
        try:
            yield
        finally:
            await core.stop()
    app = Starlette(routes=ROUTES, lifespan=life, exception_handlers={Fail: failed, HTTPException: http_error, GitError: git_error, Exception: crashed})
    return Guard(GZipMiddleware(app, minimum_size=1000, compresslevel=5), core, local)

