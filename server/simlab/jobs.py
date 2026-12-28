"""Runs: the shared queue, engine processes, progress streams, the result cache and the disk quota.

One result = one folder data/runs/<key>, key = hash of everything that decides the numbers (tree, literal values, iters,
seed, recording, engine version). Runs point to results: equal runs share one folder, and equal waiting or running ones
one process. Results that only hidden runs of this machine asked for have keys of their own (scope 'local' is part of the
hash), so a public run never attaches to them or ends early because of them.

An ensemble is a row of its own in `runs` (state 'ensemble') and one run per seed that names it; its state is worked out from
those. People see one entry, the queue sees single jobs.

A run waits (queued) until its source is prepared, which happens beside the queue, and a slot is free; `queueing` decides
whose turn it is."""
import asyncio, hashlib, json, logging, math, os, secrets, shutil, signal, subprocess, sys, time, zlib
from contextlib import suppress
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from . import ensembles, history, ingame, plugins, queueing, savegame, specs, winjob
from .config import ROOT
from .auth import Side
from .errors import Fail
from .files import replace
from .gitio import FLAGS, WINDOWS, GitError, redact
from .rundata import LiveData, RunData
from .sources import iso
from .threads import in_thread

log = logging.getLogger('simlab')
ROWS = 'select runs.*, users.name as author_name from runs join users on users.id=runs.author '
QUEUE_ROWS = ROWS.replace('runs.*', ', '.join('runs.' + x for x in (                # without the long texts: read every second
    'id', 'author', 'name', 'source', 'tree', 'result', 'state', 'phase', 'iter', 'created', 'sweep', 'visibility', 'ensemble')))
NOTABLE = ('Total Wealth', 'Global Food Price', 'Expected Wealth Change', 'Industry Sales', 'Pop Consumption', 'Total Wage', 'Trade Balance', 'Infra Funding')
MONTHS = 'January February March April May June July August September October November December'.split()
KEEP_SAVES = 12                                                                  # opened saves, 25 MB each
WORKER_MEMORY = {'index': 3 << 30, 'codemap': 3 << 30, 'cost': 3 << 30, 'static': 6 << 30, 'climate': 2 << 30, 'ingame': 4 << 30, 'save': 6 << 30}   # address space; MEIOU needs 0.3 and 4 GB
WORKER_SECONDS = 400


class Text(str):
    """JSON that is ready to be sent"""


class Work:
    """one engine process and the runs that want its result"""

    def __init__(self, key, author, iters):
        self.key, self.author, self.iters, self.runs = key, author, iters, set()
        self.task = None
        self.iter, self.phase, self.last = 0, 'start', None
        self.begun = time.time()
        self.first = self.latest = None         # time of the first and the last finished iteration
        self.per = None                         # smoothed seconds per iteration
        self.load = []                          # parallel jobs, one sample per iteration
        self.names, self.rows = [], []          # world values so far: [(iteration, values)]; kept in memory only


class Jobs:
    def __init__(self, cfg, db, trees, sources):
        self.cfg, self.db, self.trees, self.sources = cfg, db, trees, sources
        self.runs_dir = cfg.data / 'runs'
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.work, self.waiting = {}, {}                        # result key -> Work; run id -> Task that prepares it
        self.shared_tasks, self.prep_state, self.held = {}, {}, {}
        self.saving = asyncio.Lock()
        self.background, self.starting = set(), set()           # tasks: work nobody waits for; processes that are being started
        self.listeners = {}                                     # topic -> queues
        self.wake, self.ready = asyncio.Event(), asyncio.Event()
        self.engine = {'engine': 'unknown', 'version': '0', 'params': False}
        self.sandbox = None
        self.closing = False
        self.idle = False                       # True: nothing starts (a command line that only reads, client.Direct)
        self.changed, self.plan_cache = 0, None
        self.reader = plugins.reader(cfg.tools)
        self.dice = json.loads((Path(__file__).parent / 'seeds.json').read_text(encoding='utf-8'))['seeds']     # of committed sims
        self.group = {r['id']: r['ensemble'] for r in db.all('select id, ensemble from runs where ensemble is not null')}
        self.cleaning, self.trees_seen, self.problem = None, None, None
        self.briefs = {}                                        # run id -> (iterations, seed)
        self.hushed = None, set()                               # (state of the queue, authors of private runs in it)
        self.shots, self.texts = {}, {}                         # the queue as each listener, and each user, sees it
        self.gates = {}                                         # user id -> two sources at a time, the others wait behind them
        self.preparing, self.drawing = asyncio.Semaphore(3), asyncio.Semaphore(1)       # of everybody: sources, maps
        self.broken = {}                                        # what could not be read: (time, Fail); it stays that way
        sources.run_source = self.run_source

    # ---- start and stop
    async def start(self):
        # interrupted runs start again (the result is the same), at the front of their owner's list
        for r in self.db.all("select id, author from runs where state='running' order by pos desc"):
            low = self.db.one("select coalesce(min(pos), 0) as p from runs where author=? and state in ('queued', 'running')", r['author'])['p']
            self.db.run("update runs set state='queued', iter=0, started=null, phase=null, pos=? where id=?", low - 1, r['id'])
        known = {r['key'] for r in self.db.all('select key from results')}
        for d in self.runs_dir.iterdir():
            if d.name not in known:
                shutil.rmtree(d, ignore_errors=True)
                if d.is_file():                                     # a copy of a saved game
                    d.unlink(missing_ok=True)
        for r in self.db.all("select id from runs where state='queued' order by pos"):
            self.make_ready(r['id'])
        self.loop_task = asyncio.create_task(self.loop())
        self.reread_task = asyncio.create_task(self.read_again())

    async def ask_engine(self):
        """name and version of the engine, asked in its sandbox; nothing starts before they are known, because results are
        filed under them"""
        box = self.cfg.sandbox == 'auto' and not WINDOWS and shutil.which('bwrap')
        for self.sandbox in [box, None] if box else [None]:
            try:
                p = await self.spawn(self.command(['version'], self.trees.tmp, self.trees.src), self.memory(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, **FLAGS)
                try:
                    async with asyncio.timeout(60):
                        out, err = await p.communicate()
                finally:
                    await self.end(p)
                if self.sandbox and p.returncode:               # some systems do not allow it to normal users
                    log.warning('the engine runs without a sandbox: %s', err.decode('utf-8', 'replace').strip()[-300:])
                    continue
                self.engine = {**self.engine, **json.loads(out)}
                self.select_files(bool(self.engine.get('start_state')))
                if self.cfg.public and not self.sandbox:
                    log.warning('Script from other people is read without a sandbox here (Linux with bubblewrap has one): see "Safety" in server/README.md')
                break
            except (OSError, ValueError, asyncio.TimeoutError) as e:
                log.error('the engine does not answer: %s (%r)', self.cfg.engine, e)
        self.ready.set()

    def select_files(self, start_state):
        """the committed start state belongs to a tree only when the engine asks for it"""
        self.trees.start_state = start_state
        if self.db.cached('start-state', 1e12) != start_state:
            self.db.run('delete from shas')
            self.db.put('start-state', start_state)

    async def stop(self):
        """ends every process; interrupted runs stay "running" in the database, which start() turns into waiting ones"""
        self.close_streams()
        tasks = [self.loop_task, self.reread_task, *self.waiting.values(), *self.background, *self.shared_tasks.values(), *(w.task for w in self.work.values())]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if self.cleaning:
            await asyncio.gather(self.cleaning, return_exceptions=True)
        while self.starting:                                # who ends the event loop cancels all that is left, see spawn()
            await asyncio.wait(self.starting)

    def close_streams(self):
        self.closing = True
        for q in [q for s in self.listeners.values() for q in s]:
            with suppress(asyncio.QueueFull):
                q.put_nowait(None)

    # ---- events
    def subscribe(self, topic):
        q = asyncio.Queue(1000)
        self.listeners.setdefault(topic, set()).add(q)
        return q

    def unsubscribe(self, topic, q):
        s = self.listeners.get(topic, set())
        s.discard(q)
        if not s:
            self.listeners.pop(topic, None)

    def emit(self, topic, event, data):
        for q in self.listeners.get(topic, ()):
            with suppress(asyncio.QueueFull):
                q.put_nowait((event, data))

    def touch_queue(self):
        self.changed += 1
        self.plan_cache = None
        self.emit('queue', 'queue', None)

    def once(self, key, make):
        """one task per key, however many ask for it"""
        t = self.shared_tasks.get(key)
        if not t:
            t = self.shared_tasks[key] = asyncio.create_task(make())

            def end(t):
                self.shared_tasks.pop(key, None)
                if not t.cancelled():
                    t.exception()
            t.add_done_callback(end)
        return asyncio.shield(t)

    # ---- who may see what
    def row(self, id):
        return self.db.one(ROWS + 'where runs.id=?', id) if isinstance(id, str) else None

    @staticmethod
    def visible(r, side):
        """side: auth.Side, or False = what everybody sees"""
        return bool(r) and Side.of(side).sees(r)

    def see(self, id, local):
        r = self.row(id)
        if not self.visible(r, local):
            raise Fail(404, 'unknown run')
        return r

    def run_source(self, id, local):
        """(Source, tree key) of the files a run used, for source ids `run:<id>`"""
        r = self.row(id)
        return (self.source_view(r, local), r['tree']) if self.visible(r, local) and r['tree'] else None

    @staticmethod
    def source_label(r, local):
        s = json.loads(r['source'])
        return f"unpublished version of {r['author_name']}" if s.get('local') and not local else s['label']

    def source_view(self, r, local):
        s = json.loads(r['source'])
        if s.get('local') and not local:            # a published run: its numbers are public, where they came from is not
            return {'id': f"run:{r['id']}", 'kind': 'published', 'label': self.source_label(r, local), 'repo': None,
                    'sha': None, 'date': iso(r['created']), 'author': r['author_name'], 'subject': None, 'warnings': [],
                    'prepared': self.trees.has(r['tree']), 'local': True}
        return {**s, 'prepared': self.trees.has(r['tree']) and bool(local or self.trees.is_public(r['tree']))}

    def view(self, r, local):
        spec, src = json.loads(r['spec']), self.source_view(r, local)
        many = self.members(r['id']) if r['state'] == 'ensemble' else []
        r = self.together(r, many, spec['iters']) if many else self.live(r)
        out = {**spec, 'id': r['id'], 'ref': src['id'], 'name': r['name'], 'notes': r['notes'], 'tags': json.loads(r['tags']),
               'author': r['author_name'], 'created': iso(r['created']), 'started': r['started'] and iso(r['started']),
               'finished': r['finished'] and iso(r['finished']), 'state': r['state'], 'phase': r['phase'], 'iter': r['iter'],
               'seconds': r['seconds'], 'error': r['error'], 'pinned': bool(r['pinned']), 'summary': json.loads(r['summary']),
               'source': src, 'sha': src.get('sha'), 'cached': bool(r['cached']), 'sweep': r['sweep'], 'sweep_id': r['sweep'],
               'data': any(self.stored(m) for m in many or [r])}
        out['engine'] = next((m['engine'] for m in many or [r] if m['engine']), None) or self.engine_name()
        out['mock'] = self.is_mock(out['engine'])                           # made-up numbers
        if many:
            states = [m['state'] for m in many]
            out.update(ensemble=True, members={'total': len(many), **{x: states.count(x) for x in ('queued', 'running', 'done', 'failed', 'cancelled')}})
        elif r['ensemble']:
            out['ensemble_id'] = r['ensemble']
        if spec.get('ingame'):
            out['author'] = src.get('author') or out['author']                 # who ran it, not who looked at it first
        if spec['base_run'] and not self.visible(self.row(spec['base_run']), local):
            out['base_run'] = None
        who = Side.of(local)
        if who.here or who.owner or who.user == r['author']:
            out['visibility'] = r['visibility']
        if local:
            out['savable'] = json.loads(r['source']).get('kind') in ('folder', 'local_branch') and r['author_name'].lower() == self.cfg.owner.lower()    # apply.own_work
        return out

    def is_mock(self, engine):
        """also right in the first moments, before the engine has said its name"""
        return engine.startswith('mock') or engine.startswith('unknown') and any('mock_engine' in str(x) for x in self.cfg.engine)

    def stored(self, r):
        return bool(r['result']) and (self.runs_dir / r['result'] / 'done').exists()

    def members(self, id):
        return [self.live(r) for r in self.db.all(ROWS + 'where runs.ensemble=? order by runs.seq', id)]

    @staticmethod
    def together(r, many, iters):
        """an ensemble row with state, progress and summary of its members"""
        states = {m['state'] for m in many}
        state = 'running' if 'running' in states or {'queued', 'done'} <= states else next(
            (x for x in ('queued', 'failed', 'cancelled') if x in states), 'done')
        done = [json.loads(m['summary']) for m in many if m['state'] == 'done']
        begun, ended = [m['started'] for m in many if m['started']], [m['finished'] for m in many if m['finished']]
        summary = {k: ensembles.middle([[x.get(k, 0)] for x in done])[0].item() for k in done[0]} if done else {}
        return {**r, 'state': state, 'iter': sum(iters if m['state'] == 'done' else m['iter'] for m in many) // len(many),
                'phase': next((m['phase'] for m in many if m['state'] == 'running'), None), 'started': min(begun, default=None),
                'finished': None if state in ('queued', 'running') else max(ended, default=None),
                'seconds': sum(m['seconds'] or 0 for m in many) or None, 'error': next((m['error'] for m in many if m['error']), None),
                'summary': json.dumps(summary), 'cached': all(m['cached'] for m in many)}

    def live(self, r):
        """a run row with the progress of its simulation, which is not written to the database"""
        work = r['state'] == 'running' and self.work.get(r['result'])
        return {**r, 'iter': work.iter, 'phase': work.phase} if work else r

    def list(self, user, local, q='', mine=False, pinned=False, sweep=None, limit=500, offset=0):
        side = Side.of(local)
        cond, args = ['runs.ensemble is null', "runs.id not like 'sim%'", "runs.id not like 'save%'"], []       # sims and saves of the game have lists of their own
        if not side.here:                                                       # the same rule as Side.sees
            cond.append("(runs.visibility='shared' or runs.visibility='private' and (? or runs.author=?))")
            args += [side.owner, side.user]
        if mine:
            cond.append('runs.author=?')
            args.append(user['id'])
        if pinned:
            cond.append('runs.pinned=1')
        if sweep:
            cond.append('runs.sweep=?')
            args.append(sweep)
        sql, words = ROWS + 'where ' + ' and '.join(cond) + ' order by runs.created desc, runs.seq desc', q.lower().split()
        if not words:
            return [self.view(r, local) for r in self.db.all(sql + ' limit ? offset ?', *args, limit, offset)]
        rows = [self.view(r, local) for r in self.db.all(sql, *args)]
        for w in words:
            rows = [r for r in rows if w in ' '.join((r['name'], r['notes'], r['author'], r['id'], r['state'], *r['tags'],
                                                      str(r['source'].get('label')), str(r['sha']))).lower()]
        return rows[offset:offset + limit]

    # ---- new runs
    async def submit(self, user, body, local, sweep=None, frozen=None):
        wish, body = self.wish(body, local)
        spec = specs.check(body)
        if spec['base_run']:
            self.see(spec['base_run'], local)
        self.room(user, len(spec['seeds']), local)
        history.known_climate(self.cfg.tools, spec['climate'])
        source, tree = frozen or await in_thread(self.sources.freeze, spec['ref'], local)
        source = {k: v for k, v in source.items() if k not in ('alternatives', 'path', 'prepared', 'used')}
        ready = self.trees.has(tree)
        if ready:                                                               # wrong targets are refused at once
            await self.climate(spec, tree)
            await in_thread(specs.resolve, spec, self.trees.meta / tree)
        vis = wish or ('private' if self.private_default(user) else 'shared')
        if source.get('local') and wish != 'shared':                            # what this machine alone has is never seen outside unless it is published
            vis = 'local'
        self.room(user, len(spec['seeds']), local)                              # others of this user came in meanwhile
        name = spec['name'] or source['label'][:200]

        def add(spec, state, sweep=None, ensemble=None):
            id = secrets.token_hex(8)
            self.db.run('insert into runs(id, seq, pos, author, name, spec, source, tree, state, created, notes, tags, sweep, ensemble, '
                        'visibility) values(?, (select coalesce(max(seq), 0) + 1 from runs), (select coalesce(max(pos), 0) + 1 from runs), '
                        '?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', id, user['id'], name, json.dumps(spec), json.dumps(source), tree, state, time.time(),
                        spec['notes'], json.dumps(spec['tags']), sweep, ensemble, vis)
            return id
        if len(spec['seeds']) == 1:
            id = add(spec, 'queued', sweep)
            jobs = [id]
        else:
            id = add(spec, 'ensemble', sweep)
            jobs = [add({**spec, 'seed': x, 'seeds': [x]}, 'queued', ensemble=id) for x in spec['seeds']]
            self.group.update(dict.fromkeys(jobs, id))
        self.sources.used(user['id'], source)
        tasks = [self.make_ready(x) for x in jobs]
        if ready and not sweep:                                                 # a known result is there at once
            await asyncio.wait(tasks, timeout=2)
        return self.view(self.row(id), local)

    def wish(self, body, local):
        """(the visibility somebody asks for or None, the rest of the description)"""
        if not isinstance(body, dict) or 'visibility' not in body:
            return None, body
        body = dict(body)
        v = body.pop('visibility')
        if v is not None and v not in ('private', 'shared', *(['local'] if local else [])):
            raise Fail(422, 'visibility is "private" or "shared"' + (', or "local": only on this machine' if local else ''))
        return v, body

    def private_default(self, user):
        """new runs of the person at this machine are only for themselves when the settings say so"""
        return self.cfg.private_runs and user['name'].lower() == self.cfg.owner.lower()

    def room(self, user, jobs, local):
        n = self.db.one("select count(*) as n from runs where author=? and state='queued'", user['id'])['n']
        if n + jobs > self.cfg.user_queued:
            raise Fail(429, f'{jobs} more runs are too many: {n} of yours are waiting, {self.cfg.user_queued} are allowed')
        if not local:                                           # what one visitor may leave behind in the database
            r = self.db.one('select count(*) as n, coalesce(sum(length(spec) + length(notes)), 0) as b from runs where author=?', user['id'])
            if r['n'] + jobs > self.cfg.user_runs or r['b'] > 100 << 20:
                raise Fail(429, f"you have {r['n']} stored runs, {self.cfg.user_runs} are allowed", 'delete some that are not needed any more')

    async def sweep(self, user, body, local):
        if not isinstance(body, dict) or set(body) - {'base', 'knob', 'values', 'op'} or not isinstance(body.get('base'), dict) \
                or not isinstance(body.get('knob'), str) or not isinstance(body.get('values'), list) or not 1 <= len(body['values']) <= 50:
            raise Fail(422, 'a sweep is {base, knob, values} with 1 to 50 values')
        op, values = body.get('op', 'set'), [finite for finite in map(specs.finite, body['values'])]
        if op not in ('set', 'scale'):
            raise Fail(422, 'op is "set" or "scale"')
        base = body['base']
        spec = specs.check(self.wish(base, local)[1])
        others = [o for o in spec['overrides'] if o['target'] != body['knob']]
        self.room(user, len(values) * len(spec['seeds']), local)
        frozen = await in_thread(self.sources.freeze, spec['ref'], local)
        id, runs = secrets.token_hex(8), []
        self.db.run('insert into sweeps values(?,?,?,?,?,?)', id, user['id'], time.time(), body['knob'], json.dumps(spec), json.dumps(values))
        try:
            for v in values:
                runs.append(await self.submit(user, {
                    **base, 'name': f"{spec['name'] or body['knob']} = {v:g}"[:200],
                    'overrides': [*others, {'target': body['knob'], 'op': op, 'value': v}]}, local, id, frozen))
        except Fail:
            for r in runs:
                await self.delete(r['id'])
            self.db.run('delete from sweeps where id=?', id)
            raise
        return {'id': id, 'sweep_id': id, 'runs': runs}

    def sweep_view(self, id, user, local):
        s = self.db.one('select * from sweeps where id=?', id)
        runs = self.list(user, local, sweep=id)[::-1] if s else []
        if not runs:
            raise Fail(404, 'unknown sweep')
        values = [o['value'] for r in runs for o in r['overrides'] if o['target'] == s['knob']]
        base = {**json.loads(s['spec']), 'ref': runs[0]['ref'], 'base_run': runs[0]['base_run']}
        every = self.db.all("select author, visibility, json_extract(source, '$.local') as here from runs where sweep=?", id)
        if not local and any(r['here'] or not self.visible(r, local) for r in every):
            base.update(name=runs[0]['name'], notes=runs[0]['notes'], tags=runs[0]['tags'])     # single runs were published, not what it was called
        return {'id': id, 'sweep_id': id, 'knob': s['knob'], 'values': values, 'base': base, 'runs': runs}

    def ensemble(self, id, local):
        r = self.see(id, local)
        if r['state'] != 'ensemble':
            raise Fail(404, 'unknown run')
        return {'id': id, 'ensemble': self.view(r, local), 'runs': [self.view(m, local) for m in self.members(id)]}

    # ---- preparing
    async def prepare(self, source, tree):
        """brings a source to "prepared"; returns the tree key"""
        res = await self.once(f"prepare:{tree or source['sha']}", lambda: self._prepare(source, tree))
        if not source.get('local'):
            self.trees.publish(res)
        return res

    async def _prepare(self, source, tree):
        await self.ready.wait()
        topic = tree or source['sha']
        loop = asyncio.get_running_loop()

        def say(phase, progress=0.0, **kw):
            self.prep_state[topic] = {'phase': phase, 'progress': round(progress, 3), **kw}
            loop.call_soon_threadsafe(self.emit, f'prepare:{topic}', 'progress', self.prep_state[topic])
        try:
            if len(self.prep_state) > 500:
                self.prep_state.clear()
            say('resolve')
            async with self.preparing:
                if source['kind'] != 'folder':
                    tree = await in_thread(self.sources.fetch_tree, source['sha'], say)
                say('parse')
                await self.once(f'index:{tree}', lambda: self.once_broken(f'index:{tree}', lambda: self.index(tree)))
            say('done', 1.0)
            return tree
        except Fail as e:
            say('failed', error=e.error)
            raise
        except GitError as e:
            log.warning('git: %s', e)
            say('failed', error='GitHub could not be reached')
            raise Fail(502, 'GitHub could not be reached', 'try again in a minute') from None
        except Exception:
            log.exception('preparing a source failed')
            say('failed', error='this source could not be read')
            raise Fail(500, 'this source could not be read') from None

    def person(self, user):
        """`async with` around preparing something for a user: whoever asks for a hundred sources does not make the others wait for all"""
        return self.gates.setdefault(user, asyncio.Semaphore(2))

    async def once_broken(self, key, make):
        """make(), but what could not be read a short time ago is not tried again: it costs minutes and ends the same"""
        when, why = self.broken.get(key, (0, None))
        if time.time() - when < 600:
            raise Fail(why.status, why.error, why.hint)
        try:
            return await make()
        except Fail as e:
            if e.status == 422:
                if len(self.broken) > 1000:
                    self.broken.clear()
                self.broken[key] = time.time(), e
            raise

    async def read_again(self):
        """after an update: versions that the former program read get the new knobs and names. Until then, and if it fails, the old ones stay"""
        await self.ready.wait()
        if self.idle:
            return
        for tree in await in_thread(self.trees.outdated, self.reader):
            try:
                await self.once(f'index:{tree}', lambda: self.index(tree, again=True))
            except Exception as e:
                log.warning('reading version %s again failed: %s', tree, e)

    async def index(self, tree, again=False):
        if self.trees.has(tree) and not again:
            return
        if not self.trees.path(tree).is_dir():
            raise Fail(410, 'the files of this source are no longer stored')
        self.trees.hold(tree)
        src, meta = self.trees.path(tree), self.trees.meta / tree
        params = meta / 'params.jsonl'
        try:
            if self.engine.get('params'):
                await self.process(self.command(['params', '--src', str(src), '--out', str(params)], meta, src), 'engine params')
            await self.worker('index', src, meta, self.cfg.tools, params if self.engine.get('params') else '', write=meta)
            self.trees.ready(tree, self.reader)
        finally:
            params.unlink(missing_ok=True)
            self.trees.release(tree)

    async def climate(self, spec, tree):
        """the numbers that the climate scenarios change in a tree, worked out when a run first asks for one"""
        meta = self.trees.meta / tree
        if not spec.get('climate') or await in_thread(history.climate_ready, self.cfg.tools, meta):
            return

        async def make():
            self.trees.hold(tree)
            try:
                async with self.preparing:
                    await self.worker('climate', self.trees.path(tree), meta, self.cfg.tools, write=meta)
            finally:
                self.trees.release(tree)
        await self.once(f'climate:{tree}', lambda: self.once_broken(f'climate:{tree}', make))

    async def codemap(self, tree, name):
        """the map of the script (simlab.codemap), made when somebody first opens the code of a version"""
        async def make():
            self.trees.hold(tree)
            try:
                async with self.preparing:
                    if not (self.trees.meta / tree / name).is_file():
                        await self.worker('codemap', self.trees.path(tree), self.trees.meta / tree, name, write=self.trees.meta / tree)
            finally:
                self.trees.release(tree)
        await self.once(f'codemap:{tree}', lambda: self.once_broken(f'codemap:{tree}', make))

    async def cost(self, tree, name):
        """what every function costs, with the work counted by the engine (cost.json). The map brings a rougher answer that needs no engine (cost-rough.json)"""
        async def make():
            self.trees.hold(tree)
            src, meta = self.trees.path(tree), self.trees.meta / tree
            counted = meta / 'profile.json'
            try:
                async with self.preparing:
                    await self.process(self.command(['profile', '--src', str(src), '--eu4', str(self.cfg.eu4), '--iters', '14', '--skip', '10', '-o', str(counted)], meta, src), 'engine profile')
                    await self.worker('cost', src, meta, name, 'cost.json', counted, write=meta)
            finally:
                counted.unlink(missing_ok=True)
                self.trees.release(tree)
        await self.once(f'cost:{tree}', lambda: self.once_broken(f'cost:{tree}', make))

    async def static(self, tree):
        """folder with the static payload and the map images of a tree"""
        note = self.trees.meta / tree / 'static.json'

        def known():
            try:
                from .static_data import is_built
                d = self.trees.map_folder(tree)
                return d if d and is_built(d) else None
            except (OSError, ValueError, ImportError):
                return None

        async def make():
            self.trees.hold(tree)
            try:
                async with self.drawing:
                    if shutil.disk_usage(self.cfg.data).free < self.cfg.min_free:
                        raise Fail(507, 'the disk of the server is full')
                    self.trees.maps.mkdir(exist_ok=True)
                    out = await self.worker('static', self.trees.path(tree), self.trees.maps, self.cfg.eu4, write=self.trees.maps)
                note.write_text(json.dumps((out.strip().splitlines() or [''])[-1]), encoding='utf-8')
                if not (folder := self.trees.map_folder(tree)):
                    raise Fail(422, 'this source could not be read')
                return folder
            finally:
                self.trees.release(tree)
        return await in_thread(known) or await self.once(f'static:{tree}', lambda: self.once_broken(f'static:{tree}', make))

    async def worker(self, what, src, *args, write):
        """runs simlab.work, which reads untrusted files, in a process of its own that sees them read-only and can change nothing but
        the folder `write`"""
        await self.ready.wait()                                 # whether there is a sandbox
        return await self.process(self.boxed([sys.executable, '-m', 'simlab.work', what, *map(str, (src, *args))], [str(src)], write, ROOT / 'server',
                                             WORKER_MEMORY[what]), f'worker {what}')

    async def process(self, cmd, what, timeout=WORKER_SECONDS):
        p = await self.spawn(cmd, WORKER_MEMORY.get(what.split()[-1], self.memory()), stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(ROOT / 'server'), **FLAGS)
        try:
            async with asyncio.timeout(timeout):
                out, err = await p.communicate()
        except asyncio.TimeoutError:
            raise Fail(422, 'reading this source took too long') from None
        finally:
            await self.end(p)
        if p.returncode:
            msg = err.decode('utf-8', 'replace').strip()
            log.error('%s failed: %s', what, msg[-3000:])
            raise Fail(422, 'this source could not be read', redact(msg.splitlines()[-1] if msg else '')[:300])
        return out.decode()

    async def spawn(self, cmd, memory, creationflags=0, **kw):
        """a process that reads untrusted files; `memory` is for Windows, elsewhere the limits are part of the command. See end()"""
        kw = {'stdin': subprocess.DEVNULL, 'env': self.env(), **kw}
        job = None
        if WINDOWS:
            try:
                job = winjob.Job(memory)
            except (OSError, AttributeError) as e:
                log.warning('no memory limit for %s: %r', Path(cmd[0]).name, e)
            kw['creationflags'] = creationflags | (winjob.SUSPENDED if job else 0)
        else:                                               # a process group of its own, which end() can end as a whole
            kw['start_new_session'] = True
        start = asyncio.ensure_future(asyncio.create_subprocess_exec(*cmd, **kw))
        self.starting.add(start)                            # never cancelled, nor the tasks asyncio has for it: Python 3.11 waits for ever then
        start.add_done_callback(self.starting.discard)
        try:
            p = await asyncio.shield(start)
        except asyncio.CancelledError:                      # it runs already, and nobody else would end it
            with suppress(OSError):
                p = await start
                p.job = job
                await self.end(p)
            raise
        p.job = job
        if job:
            try:
                job.add(p._transport.get_extra_info('subprocess'))
            except (OSError, AttributeError) as e:
                log.warning('no memory limit for %s: %r', Path(cmd[0]).name, e)
        return p

    @staticmethod
    def env():
        """what a process that reads untrusted files gets to know of the server's environment: no tokens, no home"""
        env = {k: v for k, v in os.environ.items() if k in ('PATH', 'SYSTEMROOT', 'TEMP', 'TMP', 'LANG', 'LC_ALL', 'MOCK_ITER', 'SIMLAB_FIXES')}
        return {**env, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8', 'OPENBLAS_NUM_THREADS': '4'}

    def memory(self):
        """address space of one simulation: `max_memory`, or its share of three quarters of this machine's memory, 2.5 to 4 GB. Measured with
        engine 0.2: 1.1 GB for 350 iterations, 2 GB with the most that can be recorded"""
        if self.cfg.max_memory:
            return self.cfg.max_memory
        try:
            all = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
        except (AttributeError, ValueError, OSError):
            return 4 << 30
        return min(4 << 30, max(5 << 29, all * 3 // 4 // self.cfg.parallel))

    def limits(self, memory):
        """low priority, a memory limit and one for the size of a file, as far as the system has the tools"""
        if WINDOWS:                                 # Git for Windows brings a `nice` that does something else
            return []
        out = [t, '-n', str(self.cfg.nice)] if (t := shutil.which('nice')) else []
        return out + ([t, f'--as={memory}', f'--fsize={2 << 30}', '--core=0'] if (t := shutil.which('prlimit')) else [])

    # ---- results
    def result_key(self, r, tree):
        spec = json.loads(r['spec'])
        over = specs.resolve(spec, self.trees.meta / tree)
        what = {'tree': tree, 'overrides': [(o['id'], str(Decimal(o['value']).normalize())) for o in over], 'iters': spec['iters'],
                'seed': spec['seed'], 'rulers': spec['rulers'], 'finalise': spec['finalise'], 'every': spec['record']['province_every'],
                'keys': spec['record']['keys'] or specs.RECORD_KEYS, 'engine': [self.engine['engine'], self.engine['version']]}

        def key(scope):
            return hashlib.sha256(json.dumps([scope, what], sort_keys=True).encode()).hexdigest()[:40]
        # a result of hidden runs is their own: nobody else's equal run may end early because of it
        scope = 'local' if json.loads(r['source']).get('local') or r['visibility'] == 'local' else 'shared' if r['visibility'] == 'shared' else f"private:{r['author']}"
        return key('shared') if scope == 'shared' or self.finished(key('shared')) else key(scope)

    def finished(self, key):
        return bool(self.db.one('select 1 from results where key=?', key)) and (self.runs_dir / key / 'done').exists()

    def data(self, r):
        """RunData of a finished or running run"""
        key = r['result']
        if r['state'] == 'ensemble':
            many = self.members(r['id'])
            use = [m for m in many if m['state'] == 'done' and self.stored(m)] or [m for m in many if m['state'] == 'running' and m['iter']][:1]
            if use:
                return ensembles.EnsembleData([self.data(m) for m in use], [json.loads(m['spec'])['seed'] for m in use])
            r = next((m for m in many if m['state'] == 'done'), r)
        if key and (self.runs_dir / key / 'done').exists():
            now = time.time()
            self.db.run('update results set last_used=? where key=? and last_used<?', now, key, now - 3600)
            return RunData(self.runs_dir / key, json.loads(r['spec'])['seed'])
        if r['state'] == 'running' and (work := self.work.get(key)):
            return LiveData(work.names, list(work.rows), json.loads(r['spec'])['seed'])
        if r['state'] == 'done':
            raise Fail(410, 'the data of this run was removed to free space', 'run it again: the result is the same')
        raise Fail(409, 'this run has no results yet')

    # ---- one run: prepare, wait, finish
    def make_ready(self, id):
        t = self.waiting[id] = asyncio.create_task(self._make_ready(id))
        t.add_done_callback(lambda t: self.waiting.pop(id, None))
        return t

    async def _make_ready(self, id):
        r = self.row(id)
        try:
            await self.ready.wait()
            source = json.loads(r['source'])
            if r['tree']:
                self.hold(id, r['tree'])
            if not self.trees.has(r['tree']):
                self.db.run("update runs set phase='prepare' where id=?", id)
                self.touch_queue()
            async with self.person(r['author']):
                tree = await self.prepare(source, r['tree'] if source['kind'] == 'folder' else None)
            self.hold(id, tree)
            self.trees.touch(tree)
            if json.loads(self.row(id)['spec']).get('ingame'):
                return await self.import_sim(id, source, tree)
            await self.climate(json.loads(self.row(id)['spec']), tree)
            key = await in_thread(self.result_key, self.row(id), tree)
            self.db.run('update runs set tree=?, result=?, phase=null where id=?', tree, key, id)
            if id in self.group:
                self.db.run('update runs set tree=? where id=? and tree is not ?', tree, self.group[id], tree)
            if self.finished(key):
                self.db.run('update runs set cached=1 where id=?', id)
                self.complete(id, key)
            elif key in self.work and self.work[key].runs:
                self.attach(id, self.work[key])
        except asyncio.CancelledError:
            raise
        except Fail as e:
            self.fail(id, e.error + (f' ({e.hint})' if e.hint else ''))
        except Exception:
            log.exception('run %s', id)
            self.fail(id, 'internal error')
        self.touch_queue()
        self.wake.set()

    # ---- sims of the game (ingame.py)
    async def open_sim(self, sha, owner):
        """the run of a sim that was made in the game; its files are read when somebody wants to see it for the first time"""
        id, c = ingame.run_id(sha), next((c for c in await in_thread(self.sources.sims) if c['sha'] == sha), None)
        if not c:
            raise Fail(404, 'there is no such sim on GitHub')
        old = self.row(id)
        if old and (id in self.waiting or old['state'] == 'done' and self.stored(old)):
            return old
        known = next((s for s in self.dice if sha.startswith(s['sha'])), {})
        name = f"In-game sim {c['date'][:10]}"
        spec = {**specs.check({'ref': f'commit:{sha}', 'iters': known.get('iters', 350), 'seed': known.get('seed', 0), 'patches': []}), 'ingame': True}
        source, tree = await in_thread(self.sources.freeze, spec['ref'], False)
        if not self.row(id):
            source = {k: v for k, v in source.items() if k not in ('alternatives', 'path', 'prepared', 'used')}
            self.db.run('insert or ignore into runs(id, seq, pos, author, name, spec, source, tree, state, created, notes, tags, visibility) values(?, 0, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        id, owner['id'], name, json.dumps(spec), json.dumps(source), tree, 'running', datetime.fromisoformat(c['date']).timestamp(), '', '[]', 'shared')
        self.db.run("update runs set state='running', phase='prepare', error=null, finished=null, iter=0 where id=?", id)      # not in the queue: nothing is computed
        if id not in self.waiting:
            self.make_ready(id)
        return self.row(id)

    # ---- saved games (savegame.py)
    async def open_save(self, path, owner, name=None):
        """the run of a save, read when it is opened for the first time. Everything looks at a copy: the game writes over its autosaves"""
        async with self.saving:                                     # one after the other: the same save may be asked for twice
            copy = self.runs_dir / f'open-{secrets.token_hex(6)}.eu4'
            try:
                st = await in_thread(os.stat, path)
                if st.st_size > savegame.MOST_FILE:
                    raise Fail(413, 'this file is too large')
                await in_thread(shutil.copyfile, path, copy)
                head, id = await in_thread(savegame.peek, copy), await in_thread(savegame.run_id, copy)
                old = self.row(id)
                if old and (id in self.waiting or old['state'] == 'done' and self.stored(old)):
                    self.db.run('update runs set created=? where id=?', time.time(), id)
                    return self.row(id)
                ref = await in_thread(self.version_of, copy, head, st.st_mtime)
                year, month, d = (int(x) for x in head['date'].split('.'))
                spec = {**specs.check({'ref': ref, 'iters': 1, 'patches': []}), 'iters': year, 'ingame': True,
                        'save': {**{k: head[k] for k in ('date', 'player', 'country')}, 'file': (name or Path(path).name)[:200], 'bytes': st.st_size, 'time': round(st.st_mtime)}}
                source, tree = await in_thread(self.sources.freeze, ref, True)
                source = {k: v for k, v in source.items() if k not in ('alternatives', 'path', 'prepared', 'used')}
                title = f"{head['country'] or 'Save'}, {d} {MONTHS[month - 1]} {year}"
                await in_thread(replace, copy, self.runs_dir / f'{id}.eu4')
            except savegame.Unreadable as e:
                raise Fail(422, str(e)) from None
            except OSError as e:
                raise Fail(422, 'this file cannot be read', e.strerror) from None
            finally:
                await in_thread(copy.unlink, True)
            self.db.run('insert or ignore into runs(id, seq, pos, author, name, spec, source, tree, state, created, notes, tags, visibility) values(?, 0, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        id, owner['id'], title[:200], json.dumps(spec), json.dumps(source), tree, 'running', time.time(), '', '[]', 'local')
            self.db.run("update runs set spec=?, source=?, tree=?, state='running', phase='prepare', error=null, finished=null, iter=0, created=? where id=?",
                        json.dumps(spec), json.dumps(source), tree, time.time(), id)
            self.make_ready(id)
            for r in self.db.all("select id from runs where id like 'save%' and pinned=0 order by created desc limit -1 offset ?", KEEP_SAVES):
                await self.delete(r['id'])
            return self.row(id)

    def version_of(self, path, head, when):
        """the version of MEIOU a save belongs to: the one that fits best (savegame.fit). Of equal ones the first counts: a folder the game loads it
        from, then what v3.0-dev was when the file was written"""
        rows = savegame.sample(savegame.text_of(path, 'gamestate', savegame.START))
        read = plugins.tool(self.cfg.tools, 'popinit', 'parse_keys')
        if not rows or not read:
            raise savegame.Unreadable('this save is not from a campaign with MEIOU and Taxes')
        best, tried = (0.0, None), set()
        for ref, keys in self.sources.versions_for(savegame.mod_folders(head['mods']), when):
            if keys is None or keys in tried:
                continue
            tried.add(keys)
            how = savegame.fit(rows, read.parse_keys(keys))
            if how > best[0] + 1e-6:
                best = how, ref
        if best[0] < 0.9 and not self.sources.fetched():
            raise savegame.Unreadable('MEIOU could not be loaded from GitHub, and without it nobody knows what the numbers in a save mean. Try it again when GitHub can be reached')
        if best[0] < 0.9:
            raise savegame.Unreadable('no version of MEIOU fits this save. It may be from another mod')
        return best[1]

    async def import_sim(self, id, source, tree):
        save = json.loads(self.row(id)['spec']).get('save')
        what = ['save', savegame.FORMAT, id, tree] if save else ['ingame', ingame.FORMAT, source['sha']]
        key = hashlib.sha256(json.dumps(what).encode()).hexdigest()[:40]
        self.db.run("update runs set state='running', tree=?, phase='read' where id=?", tree, id)
        if not self.finished(key):
            part = self.runs_dir / f'{key}.part'
            await in_thread(shutil.rmtree, part, True)
            try:
                if save:
                    (part / 'raw').mkdir(parents=True)
                    try:
                        await in_thread(replace, self.runs_dir / f'{id}.eu4', part / 'raw' / 'save')
                    except FileNotFoundError:
                        raise Fail(410, 'this save has to be opened again') from None
                else:
                    await in_thread(self.sources.sim_files, source['sha'], part / 'raw')
                await self.worker(what[0], self.trees.path(tree), part, self.cfg.tools, write=part)
                await in_thread(shutil.rmtree, part / 'raw')
                d = await in_thread(RunData, part)
                await in_thread(d.check)
                size, now = sum(f.stat().st_size for f in part.iterdir()), time.time()
                (part / 'done').write_text(json.dumps({'iters': d.index['iters'], 'seconds': None, 'bytes': size, 'summary': {}, 'engine': d.index['engine']}), encoding='utf-8')
                shutil.rmtree(self.runs_dir / key, ignore_errors=True)
                await in_thread(replace, part, self.runs_dir / key)
                self.db.run('insert or replace into results values(?,?,?,?)', key, size, now, now)
            finally:
                await in_thread(shutil.rmtree, part, True)
                if save:
                    (self.runs_dir / f'{id}.eu4').unlink(missing_ok=True)
        n = json.loads((self.runs_dir / key / 'done').read_text(encoding='utf-8'))['iters']
        self.db.run('update runs set spec=? where id=?', json.dumps({**json.loads(self.row(id)['spec']), 'iters': n}), id)
        self.complete(id, key)

    def hold(self, id, tree):
        """keeps the files of an unfinished run"""
        if self.held.get(id) != tree:
            self.trees.hold(tree)
            self.let_go(id)
            self.held[id] = tree

    def let_go(self, id):
        if t := self.held.pop(id, None):
            self.trees.release(t)

    def attach(self, id, work):
        work.runs.add(id)
        self.db.run("update runs set state='running', started=? where id=? and state='queued'", time.time(), id)
        self.state(id)

    def complete(self, id, key):
        now = time.time()
        d = json.loads((self.runs_dir / key / 'done').read_text(encoding='utf-8'))
        self.db.run('update results set last_used=? where key=?', now, key)
        self.finish(id, 'done', result=key, iter=d['iters'], seconds=d['seconds'], summary=json.dumps(d['summary']), error=None, engine=d.get('engine'))

    def fail(self, id, msg, at=None):
        self.finish(id, 'failed', error=redact(msg)[:2000], **({'iter': at} if at else {}))

    def finish(self, id, state, **sets):
        now = time.time()
        if id.startswith('save'):                                    # the copy of a save, when it was not read
            with suppress(OSError):
                (self.runs_dir / f'{id}.eu4').unlink(missing_ok=True)
        sets = {'state': state, 'phase': None, 'finished': now, 'boost': 0, **sets}
        self.db.run(f"update runs set {', '.join(f'{k}=?' for k in sets)}, started=coalesce(started, ?) where id=?", *sets.values(), now, id)
        self.let_go(id)
        self.state(id)
        self.touch_queue()
        self.clean_soon()

    def state(self, id):
        if id in self.group:
            self.state(self.group[id])
        r = self.row(id)
        if r:
            r = self.together(r, self.members(id), json.loads(r['spec'])['iters']) if r['state'] == 'ensemble' else self.live(r)
            self.emit(f'run:{id}', 'state', {'state': r['state'], 'iter': r['iter'], 'error': r['error'], 'seconds': r['seconds'],
                                             'phase': r['phase'], 'summary': json.loads(r['summary'])})

    # ---- queue
    def paused(self):
        """None | 'shared' (by an admin from outside: hidden runs of this machine go on) | 'all' (on this machine)"""
        return 'all' if self.db.cached('queue-paused', 1e12) else 'shared' if self.db.cached('queue-paused-outside', 1e12) else None

    def pause(self, on, local):
        if not on or not local:
            self.db.put('queue-paused-outside', bool(on))
        if local:
            self.db.put('queue-paused', bool(on))
        self.touch_queue()
        self.wake.set()

    async def loop(self):
        await self.ask_engine()
        while not self.closing:
            self.wake.clear()
            try:
                while not self.idle and self.paused() != 'all' and len(self.work) < self.cfg.parallel and self.start_next():
                    pass
            except Exception:
                log.exception('queue')
            with suppress(asyncio.TimeoutError):            # asyncio.wait_for of Python 3.11 can lose a cancel(): stop() would wait for ever
                async with asyncio.timeout(30):
                    await self.wake.wait()

    def queued(self):
        """waiting runs as queue jobs"""
        return [queueing.Job(r['id'], r['author'], r['pos'], self.brief(r['id'])[0], r['result'], bool(r['boost']), hidden=r['visibility'] == 'local')
                for r in self.db.all("select id, author, pos, result, boost, visibility from runs where state='queued' order by pos")]

    def brief(self, id):
        """(iterations, seed) of a run. They never change, and its whole description can be long"""
        if id not in self.briefs:
            if len(self.briefs) > 50000:
                self.briefs.clear()
            r = self.db.one("select json_extract(spec, '$.iters') as i, json_extract(spec, '$.seed') as s from runs where id=?", id)
            if not r:
                return 0, 0
            self.briefs[id] = r['i'], r['s']
        return self.briefs[id]

    def spent(self):
        """{user: seconds of computing within the last 24 hours}, simulations that run now included"""
        now = time.time()
        out = {r['user']: r['s'] for r in self.db.all('select user, sum(seconds) as s from spent where time>? group by user', now - 86400)}
        for w in self.work.values():
            out[w.author] = out.get(w.author, 0) + now - w.begun
        return out

    def over(self):
        """(who is beyond the daily computing time, who is beyond twice of it). The person at this machine has no limit"""
        most, owner = self.cfg.user_core_hours * 3600, (self.db.one('select id from users where name=?', self.cfg.owner) or {}).get('id')
        s = {u: t for u, t in self.spent().items() if u != owner and t >= most}
        return set(s), {u for u, t in s.items() if t >= 2 * most}

    def allowance(self, user):
        """computing time of a user for the queue, None for the person at this machine"""
        if user['name'].lower() == self.cfg.owner.lower():
            return None
        used, most = self.spent().get(user['id'], 0) / 3600, self.cfg.user_core_hours
        return {'core_hours': most, 'used': round(used, 2), 'left': round(max(0, most - used), 2), 'state': 'free' if used < most else 'others first' if used < 2 * most else 'used up'}

    def turns(self):
        return {r['id']: r['turn'] for r in self.db.all('select id, turn from users')}

    def start_next(self):
        held = self.paused() == 'shared'
        over, out = self.over()
        waiting = [j for j in self.queued() if j.key and (j.hidden or not held) and (j.author not in out or j.boost)]        # its source is prepared
        j = queueing.pick(waiting, [w.author for w in self.work.values()], self.turns(), self.cfg.user_running, over)
        if not j:
            return False
        self.db.run('update users set turn=(select max(turn) + 1 from users) where id=?', j.author)
        old = self.work.get(j.key)
        if old:                                                                 # being cancelled: its folder is still in use
            old.key = None
        work = self.work[j.key] = Work(j.key, j.author, j.iters)
        for w in waiting:
            if w.key == j.key:
                self.attach(w.id, work)
        spec = json.loads(self.row(j.id)['spec'])
        work.task = asyncio.create_task(self.simulate(work, spec, self.row(j.id)['tree'], old.task if old else None))
        self.touch_queue()
        return True

    async def simulate(self, work, spec, tree, before):
        """one engine process from start to end, and the end of all runs that wait for it"""
        try:
            if before:
                await asyncio.gather(before, return_exceptions=True)
            await self.engine_run(work, spec, tree)
        except asyncio.CancelledError:
            if self.closing:
                raise
        except Fail as e:
            for id in list(work.runs):
                self.fail(id, e.error, work.iter)
        except Exception:
            log.exception('simulation')
            for id in list(work.runs):
                self.fail(id, 'internal error')
        else:
            for id in list(work.runs):
                self.complete(id, work.key)
        finally:
            now = time.time()
            self.db.run('insert into spent values(?,?,?)', work.author, now, now - work.begun)
            self.db.run('delete from spent where time<?', now - 2 * 86400)
            work.runs.clear()
            if self.work.get(work.key) is work:
                del self.work[work.key]
            if not self.closing:
                self.touch_queue()
                self.wake.set()

    def command(self, args, out, src):
        """command line of the engine: low priority, limited memory, and (Linux, if possible) a sandbox without network in which
        it sees only itself, the source tree, EU4 and its output folder"""
        engine = [*self.cfg.engine, *args]
        return self.boxed(engine, [str(Path(engine[0]).parent), str(src)], out, out, self.memory())

    def boxed(self, cmd, read, write, cwd, memory):
        if not self.sandbox:
            return [*self.limits(memory), *cmd]
        box = [self.sandbox, '--unshare-all', '--die-with-parent', '--new-session', '--proc', '/proc', '--dev', '/dev', '--dir', '/tmp']
        ro = ['/usr', '/etc/alternatives', '/etc/ld.so.cache']
        for d in ('bin', 'sbin', 'lib', 'lib64'):
            if os.path.islink(f'/{d}'):
                box += ['--symlink', os.readlink(f'/{d}'), f'/{d}']
            else:
                ro.append(f'/{d}')
        ro += [str(ROOT / 'server'), str(ROOT / 'tools'), str(ROOT / 'knobs'), str(ROOT / 'realworld'), sys.base_prefix, sys.prefix, *read, *([self.cfg.eu4] if self.cfg.eu4 else [])]
        for p in dict.fromkeys(ro):
            box += ['--ro-bind-try', p, p]
        # the folders in memory that bubblewrap makes (/, /tmp, /dev/shm) are closed: they count for no limit
        return [*self.limits(memory), *box, '--bind', str(write), str(write), '--remount-ro', '/dev', '--remount-ro', '/', '--chdir', str(cwd), *cmd]

    async def engine_run(self, work, spec, tree):
        key = work.key
        part, final = self.runs_dir / f'{key}.part', self.runs_dir / key
        if shutil.disk_usage(self.runs_dir).free < self.cfg.min_free:
            raise Fail(507, 'the disk of the server is full')
        shutil.rmtree(part, ignore_errors=True)
        part.mkdir()
        src, rec = self.trees.path(tree), spec['record']
        over = await in_thread(specs.resolve, spec, self.trees.meta / tree)
        (part / 'job.json').write_text(json.dumps({
            'format': 1, 'src': str(src), 'eu4': self.cfg.eu4 or None, 'out': str(part), 'iters': spec['iters'], 'seed': spec['seed'],
            'rulers': spec['rulers'], 'finalise': spec['finalise'], 'overrides': over,
            'record': {'province_every': rec['province_every'], 'keys': rec['keys'] or specs.RECORD_KEYS}}), encoding='utf-8')
        flags = {'creationflags': FLAGS['creationflags'] | subprocess.BELOW_NORMAL_PRIORITY_CLASS} if WINDOWS else {}
        error, done, code, logs = None, False, None, 0
        work.begun = time.time()
        with open(part / 'log.txt', 'w+b') as err:
            p = await self.spawn(self.command(['run', '--job', str(part / 'job.json')], part, src), self.memory(),
                                 stdout=subprocess.PIPE, stderr=err, cwd=str(part), limit=1 << 17, **flags)
            try:
                async with asyncio.timeout(self.cfg.max_seconds):
                    while True:
                        try:
                            line = await p.stdout.readline()
                        except ValueError:                          # longer than the limit: skipped
                            continue
                        if not line:
                            break
                        try:
                            m = json.loads(line)
                            kind = m['t']
                        except (ValueError, KeyError, TypeError):
                            continue
                        if kind == 'progress':
                            self.progress(work, m)
                        elif kind == 'phase':
                            work.phase = str(m.get('phase'))[:40]
                            self.each(work, 'progress', self.progress_data(work, {}))
                            self.changed_progress()
                        elif kind == 'start' and isinstance(m.get('world'), list):
                            work.names = [str(n)[:120] for n in m['world'][:2000]]
                        elif kind == 'log' and logs < 500:
                            logs += 1
                            self.each(work, 'log', {'level': str(m.get('level', 'info'))[:10], 'text': redact(m.get('msg', ''))[:1000]})
                        elif kind == 'error':
                            error = redact(m.get('msg', ''))[:1000]
                        elif kind == 'done':
                            done = True
                    code = await p.wait()
            except TimeoutError:
                error = 'the simulation took too long and was stopped'
            finally:
                await self.end(p)
            err.seek(max(0, err.seek(0, os.SEEK_END) - 4000))           # by its handle: the name may lead somewhere else by now
            tail = err.read().decode('utf-8', 'replace').strip().splitlines()
        if error or code or not done:
            log.error('engine failed (exit %s): %s %s', code, error, '\n'.join(tail[-20:]))
            shutil.rmtree(part, ignore_errors=True)
            ended = code in (-9, -15, 137, 143)
            raise Fail(500, error or (f'the engine was ended from outside, often because the memory ran out (exit code {code})' if ended else
                                      redact(tail[-1])[:500] if tail else f'the engine stopped (exit code {code})'))
        try:
            if any(f.is_symlink() or not f.is_file() for f in part.iterdir()):
                raise ValueError('something else than files')
            d = await in_thread(RunData, part)
            await in_thread(d.check)
        except (Fail, ValueError, KeyError, TypeError, OSError, zlib.error) as e:
            log.error('bad output of the engine: %r', e)
            shutil.rmtree(part, ignore_errors=True)
            raise Fail(500, 'the engine wrote incomplete data') from None
        summary = self.summary(d)
        now = time.time()
        (part / 'job.json').unlink()
        size = sum(f.stat().st_size for f in part.iterdir())
        (part / 'done').write_text(json.dumps({'iters': spec['iters'], 'seconds': round(now - work.begun, 1), 'bytes': size, 'summary': summary,
                                               'engine': str(d.index.get('engine') or self.engine_name())[:80]}), encoding='utf-8')
        shutil.rmtree(final, ignore_errors=True)
        await in_thread(replace, part, final)
        self.db.run('insert or replace into results values(?,?,?,?)', key, size, now, now)
        if work.first and work.iter >= 5:                           # what the next estimates are based on
            per = (work.latest - work.first) / (work.iter - 1)
            self.db.run('insert into speeds(engine, parallel, per_iter, around, iters, time) values(?,?,?,?,?,?)', self.engine_name(),
                        sum(work.load) / len(work.load), per, max(0.0, now - work.begun - per * work.iter), work.iter, now)

    @staticmethod
    def summary(d):
        """the few numbers a list of runs shows: world values that say most, else what the engine chose"""
        _, world = d.world()
        out = {k: round(world[k][-1], 3) for k in NOTABLE if world.get(k) and world[k][-1] is not None}
        return out or {str(k)[:80]: v for k, v in list(d.index.get('summary', {}).items())[:40] if isinstance(v, (int, float))}

    async def end(self, p):
        """makes sure a process is gone"""
        if p.returncode is None:
            with suppress(ProcessLookupError):
                p.terminate()
            try:
                async with asyncio.timeout(3):
                    await p.wait()
            except (asyncio.TimeoutError, asyncio.CancelledError):
                with suppress(ProcessLookupError):
                    p.kill()
                self.end_group(p)                           # before the wait: with Python 3.11 it lasts until nobody holds the pipes any more
                await p.wait()
        self.end_group(p)
        if job := getattr(p, 'job', None):
            job.close()

    @staticmethod
    def end_group(p):
        if not WINDOWS:                                     # bubblewrap ended while it sets up leaves its second process waiting for ever
            with suppress(OSError):
                os.killpg(p.pid, signal.SIGKILL)

    def each(self, work, event, data):
        if event == 'progress':
            work.last = data
        for id in work.runs:
            self.emit(f'run:{id}', event, data)
            group = self.group.get(id)
            if group and f'run:{group}' in self.listeners:
                self.emit(f'run:{group}', event, self.group_progress(group, data) if event == 'progress' else data)

    def group_progress(self, group, data):
        """progress of an ensemble: the average over its members, and the end of the last one"""
        many = self.members(group)
        r = self.together({'id': group}, many, data['iters'])
        *_, times, _ = self.plan()
        ends = [times.get(m['result'] if m['state'] == 'running' else m['id'], (None, None))[1] for m in many if m['state'] in ('queued', 'running')]
        return {**data, 'iter': r['iter'], 'eta_s': None if None in ends else round(max(ends, default=0), 1),
                'members': {'total': len(many), 'done': sum(m['state'] == 'done' for m in many)}}

    def changed_progress(self):
        self.plan_cache = None
        self.emit('queue', 'queue', None)

    def progress(self, work, m):
        i, now = m.get('iter'), time.time()
        if isinstance(i, bool) or not isinstance(i, int) or not work.iter < i <= work.iters:
            return
        if work.first is None:
            work.first = work.latest = now
        else:
            per = (now - work.latest) / (i - work.iter)
            work.per = per if work.per is None else work.per * 0.9 + per * 0.1
            work.latest = now
        work.iter = i
        work.load.append(len(self.work))
        sample = m.get('sample') if isinstance(m.get('sample'), dict) else {}
        self.each(work, 'progress', self.progress_data(work, {
            str(k)[:80]: v for k, v in list(sample.items())[:12] if isinstance(v, (int, float)) and math.isfinite(v)}))
        row = m.get('world')
        if isinstance(row, list) and row and len(row) == len(work.names):
            work.rows.append((i, [v if isinstance(v, (int, float)) else math.nan for v in row]))
        self.changed_progress()

    def progress_data(self, work, sample):
        left = self.left(work, self.speeds())
        return {'iter': work.iter, 'iters': work.iters, 'phase': work.phase, 'eta_s': left and round(left, 1), 'sample': sample}

    # ---- estimates
    def engine_name(self):
        return f"{self.engine['engine']} {self.engine['version']}"

    def speeds(self):
        rows = self.db.all('select parallel, per_iter, around from speeds where engine=? order by id desc limit 60', self.engine_name())
        return queueing.Speeds(rows, [w.per for w in self.work.values() if w.per is not None])

    def left(self, work, speeds):
        """seconds until a running job ends, None = unknown"""
        n = len(self.work)
        if work.per is not None:
            tail = 0 if work.iter else speeds.around or 0
            return max(0.0, work.per * (work.iters - work.iter) + tail - (time.time() - work.latest))
        d = speeds.duration(work.iters, n)
        return None if d is None else max(0.0, d - (time.time() - work.begun))

    def quality(self, work, left):
        return 'unknown' if left is None else 'measured' if work.per is not None and work.iter >= 5 else 'estimated'

    def plan(self, extra=()):
        """(running works with their seconds left, {run id: (start, end)}, waiting ids in order)"""
        if not extra and self.plan_cache and time.time() - self.plan_cache[0] < 1:
            return self.plan_cache[1]
        speeds, works = self.speeds(), list(self.work.values())
        left = {w.key: self.left(w, speeds) for w in works}
        running = [queueing.Job(w.key, w.author, left=left[w.key]) for w in works]
        waiting, held = self.queued() + list(extra), []
        if stop := self.paused():
            waiting, held = [j for j in waiting if j.hidden], [j.id for j in waiting if not j.hidden]
        over, out = self.over()
        if out:                                                                 # they wait for tomorrow, not for a slot
            waiting, held = [j for j in waiting if j.author not in out or j.boost], held + [j.id for j in waiting if j.author in out and not j.boost]
        times, order = queueing.plan(self.cfg.parallel, running, waiting, self.turns(), self.cfg.user_running, speeds, over)
        order = [*order, *held]
        times.update((id, (None, None)) for id in (order if stop == 'all' else held))
        res = works, left, times, order
        if not extra:
            self.plan_cache = (time.time(), res)
        return res

    def queue(self, user, local):
        """what a user sees of the queue"""
        s = self.snapshot(local)
        running, waiting = ([{**j, 'mine': author == user['id']} for author, j in s[x]] for x in ('running', 'waiting'))
        mine = [j for j in waiting if j['mine']]
        return {**s, 'running': running, 'waiting': waiting,
                'you': {'running': sum(j['mine'] for j in running), 'waiting': len(mine), 'next_start_s': mine[0]['eta_start_s'] if mine else None, 'allowance': self.allowance(user)}}

    def queue_text(self, user, local):
        """the same as JSON text, made once for all open pages of a user"""
        s = self.snapshot(local)
        old = self.texts.get((user['id'], local))
        if not old or old[0] is not s:
            if len(self.texts) > 1000:
                self.texts.clear()
            old = self.texts[user['id'], local] = s, Text(json.dumps(self.queue(user, local), ensure_ascii=False))
        return old[1]

    def snapshot(self, local):
        """the queue as one listener shows it, worked out at most once a second as long as only time passes; jobs as (author id, job)"""
        who = self.eyes(local)
        old = self.shots.get(who)
        if not old or old[0] != self.changed or time.time() - old[1] >= 1:
            if len(self.shots) > 200:
                self.shots.clear()
            old = self.shots[who] = self.changed, time.time(), self._snapshot(local)
        return old[2]

    def eyes(self, side):
        """people for whom the queue looks the same share one picture of it: only authors of private runs and the owner see more than the others"""
        side = Side.of(side)
        if side.here:
            return 'here'
        if self.hushed[0] != self.changed:
            self.hushed = self.changed, {r['author'] for r in self.db.all("select distinct author from runs where visibility='private' and state in ('queued', 'running')")}
        some = self.hushed[1]
        return 'owner' if some and side.owner else ('author', side.user) if side.user in some else 'all'

    def _snapshot(self, local):
        works, left, times, order = self.plan()
        rows = {r['id']: self.live(r) for r in self.db.all(QUEUE_ROWS + "where runs.state in ('queued', 'running')")}

        sweeps = {r['id']: r['sweep'] for r in self.db.all("select id, sweep from runs where state='ensemble' and sweep is not null")}

        def job(r, **kw):
            if not self.visible(r, local):
                return None, {'private': True, 'label': 'private sim', **kw}
            iters, seed = self.brief(r['id'])
            return r['author'], {'run_id': r['id'], 'name': r['name'], 'author': r['author_name'],
                    'source_label': self.source_label(r, local), 'sweep_id': r['sweep'] or sweeps.get(r['ensemble']), 'ensemble_id': r['ensemble'],
                    'seed': seed, 'iters': iters, 'iter': r['iter'],
                    'phase': r['phase'], **kw}
        running, waiting = [], []
        for w in works:
            seen = [rows[id] for id in sorted(w.runs) if id in rows]
            seen = [r for r in seen if self.visible(r, local)] or seen[:1]      # one sim, whoever shares it
            for n, r in enumerate(seen):
                running.append(job(r, state='running', pos=0, eta_start_s=0, eta_done_s=secs(times[w.key][1]),
                                   eta_quality=self.quality(w, left[w.key]), **({'attached': True} if n else {})))
        for n, id in enumerate(order):
            if id in rows and rows[id]['state'] == 'queued':
                a, b = times.get(id, (None, None))
                waiting.append(job(rows[id], state='queued', pos=n + 1, eta_start_s=secs(a), eta_done_s=secs(b),
                                   eta_quality='unknown' if b is None else 'estimated'))
        ends = [j['eta_done_s'] for _, j in running + waiting]
        return {'slots': self.cfg.parallel, 'paused': bool(self.paused()), 'running': running, 'waiting': waiting,
                'totals': {'running': len(works), 'waiting': len(waiting), 'eta_all_done_s': None if None in ends else max(ends, default=0)}}

    def estimate(self, user, iters, runs=1):
        """when the first of that many runs queued now would start, and the last one finish"""
        *_, times, _ = self.plan([queueing.Job(f'new{n}', user['id'], 1e12 + n, iters) for n in range(runs)])
        new = [times.get(f'new{n}', (None, None)) for n in range(runs)]
        ends = [b for _, b in new]
        end = None if None in ends else max(ends)
        return {'eta_start_s': secs(min((a for a, _ in new if a is not None), default=None)), 'eta_done_s': secs(end), 'eta_quality': 'unknown' if end is None else 'estimated'}

    def status(self, user, local):
        q = self.queue(user, local)
        return {'queue': q['waiting'], 'running': q['running'], 'engine': self.engine_name(), 'mock': self.is_mock(self.engine_name()),
                'cores': self.cfg.parallel, 'paused': q['paused']}

    def move(self, r, to, admin):
        """a new place among the owner's waiting jobs: "first", "last" or an index; "front" (admin) = before everybody"""
        mine = [x['id'] for x in self.db.all("select id from runs where author=? and state='queued' order by pos", r['author'])]
        move = [x for x in mine if x == r['id'] or self.group.get(x) == r['id']]
        if not move:
            raise Fail(409, 'only waiting runs can be moved')
        if to == 'front':
            if not admin:
                raise Fail(403, 'only an admin can do this')
            low = self.db.one("select min(pos) as p from runs where state='queued'")['p']
            for n, id in enumerate(move):
                self.db.run('update runs set boost=1, pos=? where id=?', low - len(move) + n, id)
            return self.touch_queue()
        rest = [x for x in mine if x not in move]
        if to in ('first', 'last'):
            to = 0 if to == 'first' else len(rest)
        if isinstance(to, bool) or not isinstance(to, int) or not 0 <= to <= len(rest):
            raise Fail(422, 'to must be "first", "last" or a place in your list')
        self.arrange(r['author'], [*rest[:to], *move, *rest[to:]])

    def order(self, user, ids, local):
        """one's own waiting jobs in a new order; those not named follow in their old order"""
        if not isinstance(ids, list) or len(ids) > 5000 or not all(isinstance(x, str) for x in ids):
            raise Fail(422, 'run_ids must be a list of runs')
        rows = self.db.all("select id, author, visibility from runs where author=? and state='queued' order by pos", user['id'])
        mine = [r['id'] for r in rows if self.visible(r, local)]
        want = [m for x in dict.fromkeys(ids) for m in mine if m == x or self.group.get(m) == x]
        want = list(dict.fromkeys(want))
        self.arrange(user['id'], [*want, *(r['id'] for r in rows if r['id'] not in want)])

    def arrange(self, author, ids):
        places = [x['pos'] for x in self.db.all("select pos from runs where author=? and state='queued' order by pos", author)]
        for pos, id in zip(places, ids):
            self.db.run('update runs set pos=? where id=?', pos, id)
        self.touch_queue()

    # ---- changes
    async def cancel(self, id):
        r = self.row(id)
        if r and r['state'] == 'ensemble':
            for m in self.members(id)[::-1]:                    # the waiting ones first: none of them starts meanwhile
                await self.cancel(m['id'])
        if not r or r['state'] not in ('queued', 'running'):
            return
        t = self.waiting.get(id)
        if t:
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)
        for w in list(self.work.values()):
            if id in w.runs:
                w.runs.discard(id)
                if not w.runs:
                    w.task.cancel()
                    await asyncio.gather(w.task, return_exceptions=True)
        if self.row(id)['state'] in ('queued', 'running'):
            self.finish(id, 'cancelled')

    async def delete(self, id):
        await self.cancel(id)
        for m in self.db.all('select id from runs where ensemble=?', id):
            self.group.pop(m['id'], None)
        self.db.run('delete from runs where id=? or ensemble=?', id, id)
        self.db.run('delete from sweeps where not exists (select 1 from runs where runs.sweep=sweeps.id)')
        self.emit(f'run:{id}', 'state', {'state': 'deleted'})
        self.clean_soon()

    def patch(self, r, body, local, admin=False):
        """changes the editable fields of a run"""
        if not isinstance(body, dict) or not body or set(body) - {'name', 'notes', 'pinned', 'tags', 'visibility'}:
            raise Fail(422, 'only name, notes, pinned, tags and visibility can be changed')
        sets = {}
        if 'name' in body:
            sets['name'] = specs.text(body['name'], 'name', 200) or r['name']
        if 'notes' in body:
            sets['notes'] = specs.text(body['notes'], 'notes', 20000)
        if 'pinned' in body:
            if not isinstance(body['pinned'], bool):
                raise Fail(422, 'pinned must be true or false')
            sets['pinned'] = int(body['pinned'])
            if body['pinned'] and not r['pinned'] and not local and not admin:      # pinned results are never cleaned up
                n = self.db.one("select count(*) as n from runs where author=? and pinned=1 and state<>'ensemble'", r['author'])['n']
                if n + (len(self.members(r['id'])) or 1) > self.cfg.user_pinned:
                    raise Fail(429, f'{n} of your runs are pinned, {self.cfg.user_pinned} are allowed', 'unpin some first')
        if 'tags' in body:
            sets['tags'] = json.dumps(specs.tags(body['tags']))
        if 'visibility' in body and r['id'].startswith('save'):
            raise Fail(422, 'a saved game stays on this machine')
        if 'visibility' in body:
            v, here = self.wish({'visibility': body['visibility'] or ''}, local)[0], json.loads(r['source']).get('local')
            if r['ensemble']:
                raise Fail(422, 'this is one seed of a run with several', 'change it for all of them')
            who = Side.of(local)
            if who.user != r['author'] and (not who.owner or r['visibility'] == 'private' and v == 'shared') or here and not who.here:
                raise Fail(403, 'only the person who made a run decides who sees it')
            sets['visibility'] = 'local' if v == 'private' and here else v
        self.db.run(f"update runs set {', '.join(f'{k}=?' for k in sets)} where id=? or ensemble=?", *sets.values(), r['id'], r['id'])
        self.touch_queue()
        return self.row(r['id'])

    # ---- disk space
    def clean_soon(self):
        if not self.closing and (not self.cleaning or self.cleaning.done()):
            self.cleaning = asyncio.create_task(asyncio.to_thread(self.clean))

    def clean(self):
        """removes results no run needs, then the least recently used ones of runs that are not pinned; the same for source
        trees when one was added since the last time"""
        self.problem = None
        try:
            now = time.time()
            rows = self.db.all('select results.*, (select count(*) from runs where result=key) as n, (select count(*) from runs where '
                               "result=key and (pinned=1 or state in ('queued', 'running'))) as keep from results order by last_used")
            total = sum(r['bytes'] for r in rows)
            for r in rows:
                orphan = not r['n'] and now - r['last_used'] > 60
                if not r['keep'] and (orphan or total > self.cfg.quota_runs) and r['key'] not in self.work:
                    self.db.run('delete from results where key=?', r['key'])
                    shutil.rmtree(self.runs_dir / r['key'], ignore_errors=True)
                    total -= r['bytes']
            count = self.db.one('select count(*) as n, max(created) as t from trees')
            if count != self.trees_seen:
                self.trees.clean(self.cfg.quota_sources)
                self.trees_seen = count
            if self.sources.mirror.size() > self.cfg.quota_mirror:
                self.problem = f"The copy of the GitHub repositories has reached its limit, nothing new is fetched. Delete {self.cfg.data / 'mirror.git'} " \
                               'while the server is stopped, or raise "quota_mirror".'
        except Exception as e:
            log.exception('cleaning up')
            self.problem = f'Old results and sources cannot be removed ({type(e).__name__}: {e}). The disk may fill up.'

    def disk(self):
        """what the results take, and what one run writes (all of it once, at its end)"""
        r = self.db.one('select count(*) as n, coalesce(sum(bytes), 0) as b from results')
        last = self.db.one('select bytes from results order by created desc limit 1')
        return {'results': r['n'], 'results_bytes': r['b'], 'results_quota': self.cfg.quota_runs, 'bytes_per_run': r['b'] // r['n'] if r['n'] else None,
                'last_run_bytes': last and last['bytes'], 'free': shutil.disk_usage(self.cfg.data).free}

    def usage(self):
        return {**self.disk(), 'sources_bytes': self.trees.usage(), 'sources_quota': self.cfg.quota_sources}


def secs(t):
    return None if t is None else round(t, 1)
