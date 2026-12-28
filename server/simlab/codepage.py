"""The code of a version for the page "Code": the map (codemap), the words (keyguide), the cost (cost) and every function told in sentences (explain).

GET /api/code?ref=                          everything at once, see `payload`
GET /api/code/diff?ref=&against=           what one version does differently from another
GET /api/code/about?ref=&name=              a key or a function in a few lines
GET /api/code/explain?ref=&name=&kind=&args=      one definition: its sentences and formulas, its script, the arguments it is called with"""
import asyncio, collections, contextlib, difflib, functools, json, re, threading

from . import app as web
from . import explain, keyguide, metric
from .codemap import PLAIN, VERSION
from .config import OFFICIAL_OWNER
from .cost import CALIBRATION
from .errors import Fail
from .pdxsource import read_loc

MAP = f'codemap-{VERSION}.json'
KINDS = {'effect', 'trigger', 'event', 'decision'}
making = threading.Lock()


# icons that stand for a word in a name: Statesman (£estate_city_burghers_icon_small£ Faction)
ICONS = (('burghers', 'Burghers'), ('nobles', 'Nobles'), ('nobility', 'Nobles'), ('clergy', 'Clergy'), ('church', 'Clergy'), ('bureau', 'State'), ('state_icon', 'State'), ('nomad', 'Clans'), ('tribal', 'Clans'), ('tribes', 'Clans'))


class Code:
    """the map of one tree, ready for questions"""

    def __init__(self, path, src):
        self.d, self.src = json.loads(path.read_text(encoding='utf-8')), src
        self.items, self.files = self.d['items'], self.d['files']
        self.keys = [k[0] for k in self.d['keys']]
        self.known = set(self.keys)
        self.defs = {x[0]: x[1] for x in self.items if x[1] in ('effect', 'trigger', 'event')}
        self.touches = explain.toucher(self.d)

    @functools.cached_property
    def loc(self):
        out = {}
        for p in sorted((self.src / 'localisation').rglob('*_l_english.yml')):
            if p.name != '00-locs_l_english.yml':
                read_loc(p.read_bytes(), out)
        return out

    def name_of(self, word):
        """what the game shows for a name, without colours and values"""
        t = self.loc.get(word)
        if not t or '[' in t or '$' in t or len(t) > 90:
            return None
        t = re.sub(r'£(\w+)£ (?=Faction\))', lambda m: next((v + ' ' for k, v in ICONS if k in m[1]), ''), t)
        t = re.sub(r'£[^£\s]*£?', '', t)
        return re.sub(r'\s+', ' ', re.sub(r'§.?', '', t)).strip() or None

    def explain(self, name, kind, args):
        n = next((n for n, x in enumerate(self.items) if x[0] == name and (not kind or x[1] == kind)), None)
        if n is None:
            raise Fail(404, f'there is no "{name[:80]}" in this version')
        x = self.items[n]
        calls = self.d.get('args', {}).get(str(n), [])
        args = args or (calls[0] if calls else {})
        path = self.src / self.files[x[2]]
        text = path.read_text('latin-1')
        body, line = explain.body_of(text, name, x[1])
        if body is None:
            raise Fail(404, 'its script was not found')
        lines = text.splitlines()
        e = explain.Explain(self.known, self.defs, self.touches, self.name_of, args, x[4], self.d.get('roots', {}).get(str(n), ''))
        try:
            told = explain.sections(e, body, x[1], name)
        except RecursionError:
            raise Fail(422, 'this script is too deeply nested to be told') from None
        end = last(lines, line)
        return {'item': n, 'args': args, 'calls': calls, 'left': sorted(e.left), 'sections': told, **({'about': explain.about(e, body)} if x[1] == 'event' else {}), 'file': self.files[x[2]], 'from': line + 1, 'to': end + 1, 'script': '\n'.join(lines[line:min(end + 1, line + 1500)])}


def last(lines, first):
    """the line in which the block that begins in line `first` ends"""
    deep = 0
    for i in range(first, len(lines)):
        for c in PLAIN.sub('', lines[i]):
            if c in '{}':
                deep += 1 if c == '{' else -1
                if deep == 0:
                    return i
    return len(lines) - 1


@functools.lru_cache(maxsize=3)
def _code(path, src, _stamp):
    return Code(path, src)


@functools.lru_cache(maxsize=2)
def _payload(path, src, cost, *_stamps):
    c = _code(path, src, _stamps[0])
    g = keyguide.guide(c.keys)
    system = keyguide.system_of(g)
    said, _ = keyguide.functions([x[0] for x in c.items])
    titles = {int(n): t for n, k in c.d['titles'].items() if (t := c.name_of(k))}
    many = collections.Counter(titles.values())
    titles = {n: t for n, t in titles.items() if many[t] < 6}                      # "AI-only event" and the like say nothing
    old, seen = [], keyguide.seen()
    for n, m in c.d['marks'].items():
        name = c.items[int(n)][0]
        if name in said and name in seen and c.items[int(n)][1] in ('effect', 'trigger') and m not in seen[name]:
            old.append(int(n))
    place, words = {}, g['words']
    classes = []
    for i, k in enumerate(g['classes']):
        for j, f in enumerate(k['fields']):
            for n, *_ in f['keys']:
                place[n] = [i, j]
        classes.append(k)
    return json.dumps({
        'systems': g['systems'], 'sets': g['sets'], 'year': g['year'], 'build': g['build'], 'classes': classes,
        'files': [[f, system(f), g['files'].get(f, {}).get('text', '')] for f in c.files],
        'items': [[x[0], x[1], x[2], x[3], x[4], said.get(x[0]) or comment(x[5]), *([titles[n]] if n in titles else [])] for n, x in enumerate(c.items)],
        'keys': [[*k, *place.get(n, [-1, -1]), *words.get(n, ['', ''])] for n, k in enumerate(c.d['keys'])],
        'moved': {n: g['moved'][x[0]] for n, x in enumerate(c.items) if x[0] in g['moved']},
        'calls': c.d['calls'], 'touch': c.d['touch'], 'old': old, 'via': c.d['via'], 'checks': c.d['checks'],
        'cost': json.loads(cost.read_text(encoding='utf-8')) if cost else None,
    }, ensure_ascii=False, separators=(',', ':'))


async def ready(ref, c):
    """(path of the map, path of the source), made when somebody first asks"""
    tree = await c.tree(ref)
    path = c.trees.meta / tree / MAP
    if not path.is_file():
        await c.jobs.codemap(tree, MAP)
    return path, c.trees.path(tree)


async def code(request, c):
    path, src = await ready(web.ref_of(request), c)

    def work():
        cost = priced(path)
        with making:
            return cost, _payload(path, src, cost, path.stat().st_mtime_ns, keyguide.stamp(), cost and cost.stat().st_mtime_ns)
    cost, body = await web.in_thread(work)
    if (cost is None or cost.name != 'cost.json') and c.jobs.engine.get('profile') and c.cfg.eu4:             # the page asks again after a while
        task = asyncio.create_task(c.jobs.cost(path.parent.name, path.name))
        counting.add(task)
        task.add_done_callback(lambda t: (counting.discard(t), t.cancelled() or t.exception()))
        body = body[:-1] + ',"counting":true}'
    if blob := await web.in_thread(on_github, c, web.ref_of(request)):
        body = body[:-1] + ',"blob":' + json.dumps(blob) + '}'
    return web.Response(body, media_type='application/json')


def on_github(c, ref):
    """the folder src of this version on GitHub, for links to a line"""
    with contextlib.suppress(Exception):
        s = c.sources.look(ref, c.side)
        if s.get('sha') and s['kind'] in ('remote_branch', 'commit', 'pr', 'tag') and not s.get('local'):
            owner = s['repo'] if re.fullmatch(r'[\w-]+', s.get('repo') or '') and s['repo'] != 'github' else OFFICIAL_OWNER
            return f'https://github.com/{owner}/MEIOUandTaxes/blob/{s["sha"]}/MEIOUandTaxes1/src/'


counting = set()


def comment(text):
    """what stands above a function in the script, when nobody has written a sentence: said to be that, and only if it says something"""
    return '' if len(text) < 25 or text.isupper() or re.search(r'TODO|#|=\s*\{|\$', text) else f'Comment in the script: {text}'


def priced(path):
    """the file with the cost of a version: counted by the engine if there, else the rough one"""
    return next((p for p in (path.with_name('cost.json'), path.with_name('cost-rough.json')) if p.is_file() and p.stat().st_mtime_ns >= max(CALIBRATION.stat().st_mtime_ns, path.stat().st_mtime_ns)), None)


async def told(request, c):
    q = request.query_params
    name, kind = q.get('name', ''), q.get('kind', '')
    if not name:
        raise Fail(422, 'name (an effect, trigger, event or decision) is missing')
    args = {}
    for a in filter(None, q.get('args', '')[:2000].split(',')):
        k, _, v = a.partition('=')
        if not re.fullmatch(r'\w{1,60}', k) or not re.fullmatch(r'[\w.:@$ -]{0,120}', v):
            raise Fail(422, 'args has the form name=value,name=value')
        args[k] = v
    path, src = await ready(web.ref_of(request), c)

    def work():
        with making:
            x = _code(path, src, path.stat().st_mtime_ns)
        return x.explain(name, kind, args)
    return await web.in_thread(work)


def lines_of(x, n):
    """a definition as lines of plain text, without line numbers: what two versions are compared by"""
    try:
        t = x.explain(x.items[n][0], x.items[n][1], {})
    except Fail:
        return []
    return [re.sub(r'^ *\d+  ', '', y) for s in t['sections'] for y in (*([f"{s['title']}{' ' + explain.parts([s['name']]) if s.get('name') else ''}{': ' + explain.condition(s['c']) if s.get('c') else ''}"] if s['title'] else []), *explain.lines(s.get('b', [])))]


def paired(was, now):
    """[[' ' | '-' | '+', line]] like a diff; long ones too"""
    out = []
    for op, i, j, k, n in difflib.SequenceMatcher(None, was, now, autojunk=False).get_opcodes():
        out += [[' ', x] for x in was[i:j]] if op == 'equal' else [['-', x] for x in was[i:j]] + [['+', x] for x in now[k:n]]
    return out


def bare_script(a, i, b, j):
    """what changed in the script itself, for a function that reads the same in words"""
    def text(x, n):
        lines = (x.src / x.files[x.items[n][2]]).read_text('latin-1').splitlines()
        first = x.items[n][3] - 1
        rows = [re.sub(r'\s+', ' ', PLAIN.sub(lambda m: '' if m[0][0] == '#' else m[0], y)).strip() for y in lines[first:last(lines, first) + 1]]
        return [y for y in rows if y and not re.match(r'log\b', y)]
    return [r for r in paired(text(a, i), text(b, j)) if r[0] != ' '][:60]


@functools.lru_cache(maxsize=8)
def _compared(new, old, *_stamps):
    a, b = _code(*old), _code(*new)
    at = [{(x.items[int(n)][1], x.items[int(n)][0]): (int(n), m) for n, m in x.d['marks'].items()} for x in (a, b)]
    changed = [k for k in at[1] if k in at[0] and at[0][k][1] != at[1][k][1]]
    out, bare = [], re.compile(r'\d+(\.\d+)?')
    for k in changed[:MOST]:
        was, now = lines_of(a, at[0][k][0]), lines_of(b, at[1][k][0])
        rows = paired(was, now)
        near = {j for i, r in enumerate(rows) if r[0] != ' ' for j in range(i - 2, i + 3)}
        cut = []
        for i, r in enumerate(rows):
            if i in near:
                cut.append(r)
            elif cut and cut[-1][0] != '…':
                cut.append(['…', ''])
        out.append({'name': k[1], 'kind': k[0], 'numbers': was != now and [bare.sub('#', x) for x in was] == [bare.sub('#', x) for x in now], 'same': was == now, **({'raw': bare_script(a, at[0][k][0], b, at[1][k][0])} if was == now else {}), 'lines': cut[:400], **({'cut': len(cut) - 400} if len(cut) > 400 else {})})
    return {'changed': out, 'more': max(0, len(changed) - MOST), **{t: [{'name': n, 'kind': k} for k, n in at[i] if (k, n) not in at[1 - i]] for t, i in (('new', 1), ('gone', 0))},
            'keys': {'new': sorted(b.known - a.known), 'gone': sorted(a.known - b.known)}}


async def compared(request, c):
    """what a version does differently from another one (`against`), function by function in words"""
    against = request.query_params.get('against', '')
    if not against:
        raise Fail(422, 'against (the source to compare with) is missing')
    base = await web.in_thread(forked, c, web.ref_of(request), against) if request.query_params.get('since') != 'tip' else None
    if base:                                                    # what this side did since both were one, not what the other one got meanwhile
        s, tree = await web.in_thread(c.sources.freeze, f'commit:{base}', c.side)
        await c.jobs.prepare(s, None)
        against = s['id']
    new, old = await ready(web.ref_of(request), c), await ready(against, c)

    def work():
        a, b = (c.trees.files(path.parent.name) for path, _ in (new, old))
        other = {}
        for f in sorted(f for f in a.keys() | b.keys() if a.get(f) != b.get(f)):                   # changed files that hold no functions
            if not f.startswith(TOLD) and '/00-POP_Init' not in f:
                other.setdefault('/'.join(f.split('/')[:2]) if f.startswith(('common/', 'history/')) else f.split('/')[0], []).append(f)
        with making:
            return {**_compared(*((path, src, path.stat().st_mtime_ns) for path, src in (new, old))), 'other': {k: v[:200] for k, v in other.items()}, **({'base': base} if base else {})}
    return await web.in_thread(work)


def forked(c, new, old):
    """the commit both versions come from, if the old one has gone on since. None: compare them as they are"""
    with contextlib.suppress(Exception):
        a, b = (c.sources.look(x, c.side).get('sha') for x in (new, old))
        base = c.sources.mirror.merge_base(b, a)
        return base if base not in (a, b) else None


TOLD = ('common/scripted_effects/', 'common/scripted_triggers/', 'events/', 'decisions/')


MOST = 600                  # changed functions that are told by `compared`
MANY = 40                   # names per list of `about`


async def about(request, c):
    """a key or a function in a few lines, for the command line and for agents"""
    name = request.query_params.get('name', '')
    path, src = await ready(web.ref_of(request), c)
    cost = priced(path)

    def cut(rows):
        rows = list(dict.fromkeys(rows))
        return rows[:MANY] + ([f'... and {len(rows) - MANY} more'] if len(rows) > MANY else [])

    def work():
        with making:
            x = _code(path, src, path.stat().st_mtime_ns)
        d, g = x.d, keyguide.guide(x.keys)
        said, _ = keyguide.functions([i[0] for i in x.items])
        spent = json.loads(cost.read_text(encoding='utf-8')).get('items', {}) if cost else {}
        at = lambda i: f'{x.items[i][0]} ({x.files[x.items[i][2]]}:{x.items[i][3]})'
        if name in x.known:
            n = x.keys.index(name)
            cls = next(((k, f) for k in g['classes'] for f in k['fields'] if any(q[0] == n for q in f['keys'])), None)
            label, text = g['words'].get(n, ('', ''))
            return {'kind': 'key', 'name': name, 'label': label, 'text': text, **({'class': cls[0]['name'], 'scope': cls[1].get('scope', cls[0]['scope'])} if cls else {}), 'code': d['keys'][n][1],
                    'written_by': cut(at(i) for i, k, op, _, _ in d['touch'] if k == n and op != 'r'), 'read_by': cut(at(i) for i, k, op, _, _ in d['touch'] if k == n and op == 'r'),
                    'named_in_a_call_by': cut(at(b) for k, _, b in d['via'] if k == n)}
        n = next((n for n, i in enumerate(x.items) if i[0] == name), None)
        if n is None:
            raise Fail(404, f'there is no key or function "{name[:80]}" in this version', metric.similar(name[:80], [*x.keys, *(i[0] for i in x.items)]))
        i = x.items[n]
        out = {'kind': i[1], 'name': name, 'text': said.get(name) or i[5], 'file': x.files[i[2]], 'line': i[3], 'called_by': cut(at(a) for a, b, _ in d['calls'] if b == n), 'calls': cut(at(b) for a, b, _ in d['calls'] if a == n),
               'writes': cut(x.keys[k] for q, k, op, _, _ in d['touch'] if q == n and op != 'r'), 'reads': cut(x.keys[k] for q, k, op, _, _ in d['touch'] if q == n and op == 'r')}
        if str(n) in spent:
            out['cost'] = spent[str(n)]
        if i[1] in KINDS:
            t = x.explain(name, i[1], {})
            out['arguments'], out['told'] = t['args'], [y for s in t['sections'] for y in (*([f"{s['title']}{' ' + explain.condition(s['c']) if s.get('c') else ''}:"] if s['title'] else []), *explain.lines(s.get('b', [])))][:400]
        return out
    return await web.in_thread(work)


def costs():
    return {code: 'heavy', told: 'heavy', about: 'heavy', compared: 'heavy'}


def routes(api):
    return [api('/code', code), api('/code/explain', told), api('/code/about', about), api('/code/diff', compared)]
