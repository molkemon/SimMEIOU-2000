"""The part of the API made for scripts and language models: small JSON answers that say what was left out and how to get it.

  /search            knobs, numbers of the script and keys by words;  /knob  one knob with everything about it
  /runs/:id/query    values with names: top rows, filters, totals, courses over time
  /runs/:id/metric   one number from a formula (metric.py), also per seed
  /compare/query, /compare/metric      the same for two runs, with the signal of every difference
  /openapi.json, /guide.md             what the API can do (openapi.py, guide.md)
app.py adds the routes; every JSON answer also takes `fields=`, and `wait=` belongs to GET /runs/:id. Numbers of the mock engine carry
"mock": true everywhere."""
import asyncio, json, math, re, time

import numpy as np
from starlette.responses import Response

from . import history, metric, openapi, plugins
from .aggregate import HOWS, Chooser
from .ensembles import SIGNALS, EnsembleData, compare, lists, members_of, middle, numbers
from .errors import Fail
from .literals import load as literals_of
from .rundata import DUMMY, GROUPS, Course, Grouping
from .threads import in_thread

WHERE = re.compile(r'([\w.]{1,80})\s*(<=|>=|!=|=|<|>)\s*(-?\d{1,9}(?:\.\d{1,6})?)\Z')
TESTS = {'<': np.less, '<=': np.less_equal, '>': np.greater, '>=': np.greater_equal, '=': np.equal, '!=': np.not_equal}
SCOPES = ('province', 'country', *GROUPS)


class Web:
    """the functions of app.py, which imports this module itself"""

    def __getattr__(self, name):
        from . import app
        return getattr(app, name)


web = Web()
MOST_CELLS = 60_000_000                     # numbers behind one answer with `points`: keys x iterations x seeds x provinces
MOST_WAIT = 60                              # seconds one request may wait: proxies cut longer ones


def short(x):
    """a number with the digits that mean something: thousandths, as the game has them, more for small ones"""
    return None if x is None or not math.isfinite(x) else round(x, 3 if abs(x) >= 1 else 6)


# ---- for every answer
def pick(request, out):
    """`fields=a,b.c`: only these fields of an object, of the objects in a list, or of its `items`"""
    want = [f for f in request.query_params.get('fields', '').split(',') if f][:40]
    if not want:
        return out

    def one(x):
        if not isinstance(x, dict):
            return x
        got = {}
        for f in want:
            v, name = x, f
            for part in f.split('.')[:4]:
                v = v.get(part) if isinstance(v, dict) else None
            if v is not None or f in x:
                got[name] = v
        return got
    if isinstance(out, list):
        return [one(x) for x in out]
    if isinstance(out, dict) and isinstance(out.get('items'), list) and 'items' not in want:
        return {**out, 'items': [one(x) for x in out['items']]}
    return one(out)


async def settle(c, id, seconds):
    """returns when a run has ended, or after that many seconds"""
    end = time.monotonic() + seconds
    topic = f'run:{id}'
    q = c.jobs.subscribe(topic)
    try:
        while not c.jobs.closing and c.jobs.view(c.jobs.see(id, c.side), c.side)['state'] in ('queued', 'running'):
            while (left := end - time.monotonic()) > 0:
                try:
                    async with asyncio.timeout(left):
                        item = await q.get()
                except asyncio.TimeoutError:
                    return
                if item is None or item[0] == 'state':              # progress alone changes nothing
                    break
            else:
                return
    finally:
        c.jobs.unsubscribe(topic, q)


# ---- finding things
def words_of(text):
    return [w[:-1] if len(w) > 3 and w.endswith('s') else w for w in re.findall(r'[^\W_]+', text.lower())][:12]


def ranked(rows, text, fields):
    """[(matched words, row)] best first; fields = [(weight, function that gives the text)]"""
    want = words_of(text)
    if not want:
        return [(0, r) for r in rows], 0
    out = []
    for n, r in enumerate(rows):
        texts = [(w, f(r).lower()) for w, f in fields]
        hits = [max((w for w, t in texts if x in t), default=0) for x in want]
        if any(hits):
            out.append((sum(h > 0 for h in hits), sum(hits), -n, r))
    out.sort(key=lambda x: x[:3], reverse=True)
    best = out[0][0] if out else 0
    return [(x[0], x[3]) for x in out if x[0] == best], len(want)


CLASSES = {'SF': 'peasants', 'NM': 'nomads', 'RE': 'residents townspeople', 'NO': 'nobles', 'BG': 'burghers', 'CL': 'clergy', 'LT': 'literati', 'BU': 'state', 'TR': 'tribes clans', 'Class': 'everybody all people'}
GOODS = {1: 'food grain', 2: 'salt', 4: 'fibre fiber', 5: 'fuel', 6: 'raw materials', 9: 'exotics', 10: 'timber', 21: 'consumer products', 22: 'military products', 23: 'naval products', 24: 'industrial products', 25: 'luxury products', 41: 'knowledge'}
PARTS = {'Prc': 'price', 'Dmnd': 'demand', 'Sply': 'supply', 'Fill': 'needs met fulfilment', 'Total': 'population people number', 'Loy': 'loyalty', 'Pow': 'power', 'Lit': 'literacy', 'Edu': 'education', 'MP': 'manpower',
         'Temp': 'temperature climate', 'Infra': 'infrastructure', 'Prod': 'industry production', 'TaxD': 'taxes', 'Crpt': 'corruption', 'Prp': 'property share', 'SpendTax': 'taxes paid'}


def meaning(key):
    """plain words for the short forms in a key: NM_FillLifeC -> nomads needs met fulfilment"""
    out = [CLASSES[c] for c in CLASSES if re.search(rf'(?:^|_){c}(?=_|[A-Z][a-z]|$)', key)] + [w for p, w in PARTS.items() if p in key]
    if m := re.search(r'^TN_\w*?(\d+)$', key):
        out += [GOODS[int(m[1])]] if int(m[1]) in GOODS else []
    return ' '.join(out)


BRIEF = ('id', 'label', 'group', 'value', 'unit', 'min', 'max', 'mode', 'impact', 'available')


async def search(request, c):
    """what a question is about: knobs first, then single numbers of the script, then keys"""
    tree = await c.tree(web.ref_of(request))
    text, limit = request.query_params.get('q', '')[:200], web.number(request, 'limit', 1, 100, 10)
    kinds = [k for k in request.query_params.get('kinds', 'knobs,keys,numbers').split(',') if k]
    if bad := set(kinds) - {'knobs', 'keys', 'numbers'}:
        raise Fail(422, f'unknown kinds: {", ".join(sorted(bad))[:100]}', 'kinds is a list of knobs, keys, numbers')
    group = request.query_params.get('group', '')

    def load(name):
        path = c.meta(tree, name)
        return plugins.read_keys(path) if name == 'keys.json' else json.loads(path.read_text(encoding='utf-8'))

    def part(hits, words, of, view):
        out = {'total': len(hits), 'items': [view(r) for _, r in hits[:limit]]}
        if hits and words and hits[0][0] < words:
            out['note'] = f'no {of} has all words; these have {hits[0][0]} of {words}'
        elif len(hits) > limit:
            out['note'] = f'{len(hits) - limit} more: raise limit (up to 100) or add words'
        return out

    def work():
        out = {'q': text}
        if 'knobs' in kinds:
            table = load('knobs.json')
            rows = [k for k in table['knobs'] if not group or k['group'] == group]
            hits, n = ranked(rows, text, [(4, lambda k: k['label']), (3, lambda k: k['id']), (2, lambda k: ' '.join(k.get('affects') or ())), (1, lambda k: f"{k['description']} {k['group']}")])
            out['knobs'] = part(hits, n, 'knob', lambda k: {f: k[f] for f in BRIEF if k.get(f) is not None})
            if not text:
                out['groups'] = [{'id': g['id'], 'label': g['label'], 'knobs': sum(k['group'] == g['id'] for k in table['knobs'])} for g in table['groups']]
        if 'keys' in kinds and text:
            hits, n = ranked(load('keys.json'), text, [(4, lambda k: k['key'].replace('_', ' ') + ' ' + k['key']), (3, lambda k: f"{k.get('label') or ''} {meaning(k['key'])}"), (2, lambda k: k.get('description') or '')])
            out['keys'] = part(hits, n, 'key', lambda k: {**{f: k[f] for f in ('key', 'label', 'description', 'scopes', 'agg', 'weight') if k.get(f)}, **({'about': m} if (m := meaning(k['key'])) else {})})
        if 'numbers' in kinds and text:
            r = literals_of(c.trees.meta / tree).search(text, limit=limit)
            out['numbers'] = {'total': r['total'], 'items': [{f: x[f] for f in ('id', 'file', 'line', 'def', 'stmt', 'value')} for x in r['items']]}
            if r['total'] > limit:
                out['numbers']['note'] = f"{r['total'] - limit} more: raise limit, add words, or GET /api/literals with file= and def="
        return out
    return await in_thread(work)


async def knob(request, c):
    """one knob with its history and the places in the script it changes"""
    tree, id = await c.tree(web.ref_of(request)), request.query_params.get('id', '')

    def work():
        rows = json.loads(c.meta(tree, 'knobs.json').read_text(encoding='utf-8'))['knobs']
        k = next((k for k in rows if k['id'] == id), None)
        if not k:
            raise Fail(404, 'this version has no such knob', metric.similar(id[:80], [k['id'] for k in rows]))
        lits = literals_of(c.trees.meta / tree)
        found = [lits.item(r) for t in k['targets'] if (r := lits.by_id.get(t))]
        return {**k, 'targets': [{f: x[f] for f in ('id', 'file', 'line', 'def', 'stmt', 'value')} for x in found[:20]], 'targets_total': len(found)}
    return await in_thread(work)


# ---- values
def place_of(places, text):
    """{kind: name} of `in=France` or `in=region:Tibet` (several with ;)"""
    out = {}
    for part in filter(None, (p.strip() for p in text.split(';'))):
        kind, _, name = part.partition(':')
        if not name:
            kind, name = 'place', part
        if kind not in metric.PLACES:
            raise Fail(422, f'unknown kind of place "{kind[:40]}"', 'known: ' + ', '.join(metric.PLACES))
        if kind in out:
            raise Fail(422, f'two places of the kind "{kind}" have no province in common', 'ask for one after the other')
        out[kind] = name.strip()
    return out


def cells(d, scope, keys, it, st, agg, known, where=''):
    """(row ids, names, [member, key, row]) of a run or ensemble, for groups only from the provinces of `where`"""
    many, _ = members_of(d)
    base = 'country' if scope == 'country' else 'province'
    have = {k for m in many for k in m.index['final'].get(base, {}).get('keys', ())}
    if it is None and (bad := [k for k in keys if k not in known and k not in have]):
        raise Fail(422, 'unknown keys: ' + ', '.join(bad[:5])[:200], metric.similar(bad[0], list(known | have)))
    if it is not None and (bad := [k for k in keys if k not in many[0].recorded(base)['keys']]):
        now = many[0].recorded(base)['keys']
        raise Fail(422, 'not recorded over time: ' + ', '.join(bad[:5])[:200],
                   (f"recorded: {', '.join(now[:12])}{' ...' if len(now) > 12 else ''}. " if now else '') + 'Name the keys in record.keys when you start a run')

    def raw(m, ks):
        return m.final(base, ks, known | have) if it is None else m.at(base, ks, it)
    if scope == 'country':
        if where:
            raise Fail(422, 'in= works for provinces and groups of provinces', 'use ids=FRA,ENG for countries')
        return many[0].ids['country'], None, np.stack([raw(m, keys) for m in many])
    places = metric.Places(st, many[0].ids['province'])
    inside = places.mask(place_of(places, where)) if where else None
    if scope == 'province':
        v = np.stack([raw(m, keys) for m in many])
        return many[0].ids['province'], None, v if inside is None else np.where(inside, v, np.nan)
    g = Grouping(places.static(), scope, many[0].ids['province'])

    def folded(m):
        def load(k):
            try:
                return raw(m, [k])[0]
            except Fail:
                return None
        out = []
        for k, row in zip(keys, raw(m, keys)):
            how, w, only = agg.weights(k, load)
            if inside is not None:
                row, w = np.where(inside, row, np.nan), None if w is None else np.where(inside, w, 0.0)
            out.append(g.fold(row, how, w, only))
        return np.stack(out)
    return g.ids, g.names, np.stack([folded(m) for m in many])


def silent(sides, base, keys):
    """{key: sentence} for keys without a single value at the end of all these runs: an empty answer looks like a mistake of the reader otherwise"""
    have = {k for d in sides for m in members_of(d)[0] for k in m.index['final'].get(base, {}).get('keys', ())}
    if not have:                                                # still running
        return {}
    return {k: f'{k} has no value anywhere at the end: nothing sets it, or it is 0 everywhere' + (f'. With values: {", ".join(near)}' if (near := alike(k, have)) else '') for k in keys if k not in have}


def alike(key, have, most=6):
    """keys with values that measure the same for somebody else (NO_Income for Prov_Income), else those with a similar name"""
    head, _, tail = key.partition('_')
    same = sorted((k for k in have if tail and k.partition('_')[2] == tail and k != key), key=lambda k: (len(k), k))
    return (same or metric.difflib.get_close_matches(key, have, most, 0.75))[:most]


def with_note(out, *texts):
    """notes add up, one never replaces another"""
    all_ = [t for t in (out.get('note'), *texts) if t]
    return {**out, 'note': '. '.join(all_)} if all_ else out


def names_of(st, scope):
    """{id: extra fields} for the rows of a table"""
    if scope == 'province':
        return {p['id']: {'name': p.get('name'), **({'owner': p['owner']} if p.get('owner') else {}), **({'region': p['region']} if p.get('region') else {})} for p in st.get('provinces', ())}
    if scope == 'country':
        return {x['tag']: {'name': x.get('name')} for x in st.get('countries', ())}
    return {k: {'name': g.get('name', k)} for k, g in st.get('groups', {}).get(scope, {}).items()}


async def ground(request, c, r, scope):
    """(static payload or {} when it is only needed for names and cannot be made, Chooser, known key names)"""
    if scope not in SCOPES:
        raise Fail(422, f'unknown scope "{scope[:40]}"', 'known: world, ' + ', '.join(SCOPES))
    known = await in_thread(web.known_keys, c, r)
    how = request.query_params.get('agg')
    if how not in (None, *HOWS):
        raise Fail(422, 'agg is one of ' + ', '.join(HOWS))
    try:
        st = await web.static_of(r, c)
    except Fail:
        if scope in GROUPS or request.query_params.get('in'):
            raise
        st = {}
    return st, Chooser(how, known), known


def chosen_rows(request, ids, names, keys, mid, extra):
    """row numbers after ids, where and sort: (rows, note about what was asked)"""
    want = request.query_params.get('ids', '')
    ok = ~np.isnan(mid).all(0)
    if want:
        low = {str(i).lower(): n for n, i in enumerate(ids)}
        low |= {str(extra.get(i, {}).get('name', '')).lower(): n for n, i in enumerate(ids) if extra.get(i)} | low
        asked = [x.strip().lower() for x in want.split(',') if x.strip()][:200]
        if bad := [x for x in asked if x not in low]:
            raise Fail(422, 'unknown ids: ' + ', '.join(bad[:10])[:200], metric.similar(bad[0], [str(i) for i in ids] + [str(e.get('name')) for e in extra.values()]))
        pick = np.zeros(len(ids), bool)
        pick[[low[x] for x in asked]] = True
        ok = pick
    for cond in filter(None, (x.strip() for x in request.query_params.get('where', '').split(','))):
        m = WHERE.match(cond)
        if not m or m[1] not in keys:
            raise Fail(422, f'"{cond[:80]}" is no condition', f'write KEY>NUMBER with one of the keys asked for ({", ".join(keys)[:100]}); several with commas')
        ok &= TESTS[m[2]](np.nan_to_num(mid[keys.index(m[1])]), float(m[3]))
    rows = np.nonzero(ok)[0]
    sort = request.query_params.get('sort', '') or f'-{keys[0]}'
    if sort == 'name':
        return sorted(rows.tolist(), key=lambda n: str(extra.get(ids[n], {}).get('name') or ids[n]))
    if sort.lstrip('-') not in keys:
        raise Fail(422, f'sort is one of the keys, -KEY for the largest first, or name')
    v = np.nan_to_num(mid[keys.index(sort.lstrip('-'))], nan=-np.inf if sort[0] == '-' else np.inf)
    return rows[np.argsort(-v[rows] if sort[0] == '-' else v[rows], kind='stable')].tolist()


def cut(total, shown, more='raise top (up to 1000), or narrow it with in=, where= or ids='):
    return {'total': total, 'shown': shown, **({'cut': f'{total - shown} rows left out: {more}'} if total > shown else {})}


def thinned(iters, points):
    """that many iterations spread over all recorded ones, the first and the last always"""
    if len(iters) <= points:
        return iters
    return [iters[i] for i in sorted({round(n * (len(iters) - 1) / (points - 1)) for n in range(points)})]


async def run_query(request, c):
    r, d = await web.data_of(request, c)
    scope, top = request.query_params.get('scope', 'province'), web.number(request, 'top', 1, 1000, 20)
    points, band = web.number(request, 'points', 2, 100), web.flag(request, 'band')
    seeds = members_of(d)[1]
    head = {'run': r['id'], 'name': r['name'], 'state': 'done' if d.done else 'running', 'seeds': len(seeds)}
    if scope == 'world':
        return await in_thread(world_query, request, d, head, top, points, band)
    keys = web.words(request, 'keys', 20)
    if not keys:
        raise Fail(422, 'keys are missing', 'name up to 20 keys, for example keys=Class_Total,TN_ProvPrc1; GET /api/search?ref=run:<id>&q=... finds names')
    it = web.iteration(request, r)
    st, agg, known = await ground(request, c, r, scope)
    inside = request.query_params.get('in', '')[:300]

    def work():
        ids, names, v = cells(d, scope, keys, it, st, agg, known, inside)
        mid, low, high = middle(v)
        extra = names_of(st, scope)
        rows = chosen_rows(request, ids, names, keys, mid, extra)
        items = []
        for n in rows[:top]:
            x = {'id': ids[n], **extra.get(ids[n], {}), **{k: short(float(mid[m, n])) for m, k in enumerate(keys)}}
            if band:
                x['band'] = {k: [short(float(low[m, n])), short(float(high[m, n]))] for m, k in enumerate(keys)}
            items.append(x)
        out = {**head, 'scope': scope, 'keys': keys, 'iter': it or 'final', **cut(len(rows), len(items)), 'totals': totals(keys, mid[:, rows], agg if scope in GROUPS else None)}
        if agg.used:
            out['agg'] = agg.used
        if points:
            base, (many, seeds) = 'country' if scope == 'country' else 'province', members_of(d)
            at = thinned(many[0].recorded(base)['iters'], points)
            if (n := len(many[0].ids[base]) * len(keys) * len(at) * len(many)) > MOST_CELLS:
                raise Fail(422, 'too much at once', f'{len(keys)} keys at {len(at)} iterations of {len(many)} seeds: ask for {MOST_CELLS * 100 // n} % of that, with fewer keys or points')
            some = EnsembleData([Course(m, base, at) for m in many], seeds)
            course = np.stack([middle(cells(some, scope, keys, i, st, agg, known, inside)[2])[0] for i in at]) if at else np.empty((0, len(keys), len(ids)))
            out['iters'] = at
            for n, x in zip(rows, items):
                x['course'] = {k: [short(y) for y in course[:, m, n].tolist()] for m, k in enumerate(keys)}
        if gone := silent([d], 'country' if scope == 'country' else 'province', keys):
            out = {**with_note(out, *gone.values()), 'no_values': list(gone)}
        return {**out, 'items': items}
    return await in_thread(work)


def totals(keys, v, agg=None):
    """sum, mean ... over all rows that passed the filters, not only those shown"""
    out = {}
    for k, row in zip(keys, v):
        row = row[~np.isnan(row)]
        if len(row):
            out[k] = {'rows': len(row), 'sum': short(float(row.sum())), 'mean': short(float(row.mean())), 'median': short(float(np.median(row))), 'min': short(float(row.min())), 'max': short(float(row.max()))}
            if (Chooser() if agg is None else agg)(k).agg != 'sum':         # prices added up are no number
                del out[k]['sum']
    return out


def world_query(request, d, head, top, points, band):
    parts = [m.world() for m in members_of(d)[0]]
    n = min(len(p[0]) for p in parts)
    iters = parts[0][0][:n]
    if not iters:
        raise Fail(409, 'this run has no results yet', 'wait for it: GET /api/runs/<id>?wait=30')
    have = [k for k in parts[0][1] if all(k in p[1] for p in parts)]
    keys, q = web.words(request, 'keys', 200), request.query_params.get('q', '')[:200]
    if bad := [k for k in keys if k not in have]:
        raise Fail(422, f'there is no world value "{bad[0][:80]}"', metric.similar(bad[0], have))
    if not keys:
        hits, _ = ranked(have, q, [(1, str)])
        keys = [k for _, k in hits]
        keys.sort(key=lambda k: not any(p[1][k][n - 1] for p in parts))                     # MEIOU logs some values that are always 0
    it = web.number(request, 'iter', 1, 10000)
    if it is not None and it not in iters:
        raise Fail(422, f'iteration {it} is not there', f'this run has {iters[0]} to {iters[-1]}')
    at, items = iters.index(it) if it else n - 1, []
    some = thinned(iters, points) if points else []
    for k in keys[:top]:
        mid, low, high = middle([numbers(p[1][k][:n]) for p in parts])
        x = {'key': k, 'value': short(float(mid[at]))}
        if band:
            x['band'] = [short(float(low[at])), short(float(high[at]))]
        if points:
            x['course'] = [short(mid[iters.index(i)].item()) for i in some]
        items.append(x)
    return {**head, 'scope': 'world', 'iter': iters[at], **cut(len(keys), len(items), 'name them in keys=, search with q=, or raise top (up to 1000)'), **({'iters': some} if points else {}), 'items': items}


# ---- one number
def needs_places(tree):
    return any(k.arg in metric.PLACES for n in metric.ast.walk(tree) if isinstance(n, metric.ast.Call) for k in n.keywords)


async def measured(request, c, side):
    """(value per member, seeds) of the metric for one side: (run row, data)"""
    r, d = side
    tree = metric.parse(request.query_params.get('expr', ''))
    st = await web.static_of(r, c) if needs_places(tree) else {}
    known = await in_thread(web.known_keys, c, r)
    many, seeds = members_of(d)
    return await in_thread(lambda: [metric.value(tree, m, st, known) for m in many]), seeds


async def run_metric(request, c):
    r, d = await web.data_of(request, c)
    if not d.done:
        raise Fail(409, 'this run is not finished', 'wait for it: GET /api/runs/<id>?wait=30')
    v, seeds = await measured(request, c, (r, d))
    a = np.array(v)
    named = [n.args[0].value for n in metric.ast.walk(metric.parse(request.query_params['expr'])) if isinstance(n, metric.ast.Call) and n.func.id not in ('world', 'country', 'abs') and n.args]
    return with_note({'run': r['id'], 'metric': request.query_params['expr'], 'value': short(float(np.median(a))), 'mean': short(float(a.mean())), 'spread': short(float(a.std(ddof=1))) if len(a) > 1 else None,
            'members': [{'seed': s, 'value': short(x)} for s, x in zip(seeds, v)], **({} if len(a) > 1 else {'note': 'one seed is one roll of the dice: run it with seeds=4 or more to know the spread'})}, *silent([d], 'province', dict.fromkeys(named)).values())


async def compare_metric(request, c):
    parts = await web.sides(request, c)
    done = []
    for n, p in enumerate(parts):
        try:
            done.append(await measured(request, c, p[:2]) if p else (None, None))
        except Fail:
            if n < 2:
                raise
            done.append((None, None))                       # the baseline has no such value
    (a, sa), (b, sb), (base, _) = done
    col = lambda v: None if v is None else np.array(v, float)[:, None]
    x = compare(col(a), col(b), sa, sb, col(base))
    return {'a': parts[0][0]['id'], 'b': parts[1][0]['id'], 'metric': request.query_params['expr'], **verdict(x, 0), 'basis': x['basis'], 'n': x['n'],
            'members': {'a': [{'seed': s, 'value': short(v)} for s, v in zip(sa, a)], 'b': [{'seed': s, 'value': short(v)} for s, v in zip(sb, b)]}, 'differs': differs(c, parts)}


def verdict(x, *at):
    """one cell of a comparison, side values with their names out of the way"""
    a, b, diff, spread = (float(x[k][at]) for k in ('a', 'b', 'diff', 'spread'))
    return {'value_a': short(a), 'value_b': short(b), 'diff': short(diff), 'rel': short(diff / abs(a)) if a and math.isfinite(diff) else None, 'spread': short(spread), 'signal': SIGNALS[int(x['signal'][at])]}


def fixes(c, r):
    """ids of the fixes a run used, sorted; "the default ones" and the same ones named are no difference"""
    named = json.loads(r['spec'])['patches']
    if named is None:
        try:
            named = [p['id'] for p in json.loads(c.meta(r['tree'], 'patches.json').read_text(encoding='utf-8')) if p['default']]
        except (OSError, TypeError):                            # its files are gone, or it failed before it had any
            return None
    return sorted(named)


def differs(c, parts):
    """what was set differently on the two sides"""
    a, b = ({**json.loads(p[0]['spec']), 'patches': fixes(c, p[0]), 'tree': p[0]['tree'], 'source': c.jobs.source_view(p[0], c.side)['label']} for p in parts[:2])
    out = {k: [a.get(k), b.get(k)] for k in ('iters', 'finalise', 'rulers', 'patches', 'climate') if a.get(k) != b.get(k)}
    if a['tree'] != b['tree']:
        out['source'] = [a['source'], b['source']]
    if set(a['seeds']) != set(b['seeds']):
        out['seeds'] = [a['seeds'], b['seeds']]
    oa, ob = ({o['target']: f"{'x ' if o['op'] == 'scale' else ''}{o['value']:g}" for o in s['overrides']} for s in (a, b))
    if changed := [{'target': t, 'a': oa.get(t, 'as in the script'), 'b': ob.get(t, 'as in the script')} for t in dict.fromkeys([*oa, *ob]) if oa.get(t) != ob.get(t)]:
        out['numbers'] = changed[:40]
        if len(changed) > 40:
            out['numbers_total'] = len(changed)
    return out


async def compare_query(request, c):
    """per key: the whole, how many rows differ how surely, and the rows that differ most"""
    parts = await web.sides(request, c)
    scope, top = request.query_params.get('scope', 'world'), web.number(request, 'top', 1, 500, 10)
    hide = request.query_params.get('hide', 'noise')
    if hide not in ('noise', 'none'):
        raise Fail(422, 'hide is noise or none')
    head = {'a': parts[0][0]['id'], 'b': parts[1][0]['id'], 'scope': scope}

    def result(basis, n, rest):
        notes = {'none': 'one run per side and no baseline: nothing can tell a difference from dice. Run both sides with seeds=4 or more.',
                 'baseline': 'one run per side, judged by the usual spread between dice. Run both sides with seeds=4 or more to be sure.'}
        return {**head, 'basis': basis, 'n': n, **({'note': notes[basis]} if basis in notes else {}), 'differs': differs(c, parts), **rest}
    if scope == 'world':
        r = await web.compare_world(request, c)
        rows = [x for x in r['items'] if x['diff'] and x['signal'] in (('weak', 'clear') if hide == 'noise' and r['basis'] != 'none' else SIGNALS)]
        counts = {s: sum(x['signal'] == s for x in r['items']) for s in SIGNALS[::-1]}
        rows = [{'key': x['key'], 'value_a': short(x['a']), 'value_b': short(x['b']), 'diff': short(x['diff']), 'rel': short(x['rel']), 'signal': x['signal']} for x in rows]
        return result(r['basis'], r['n'], {'counts': counts, **cut(len(rows), min(top, len(rows)), 'raise top, or name them in keys='), 'items': rows[:top]})
    keys = web.words(request, 'keys', 10)
    if not keys:
        raise Fail(422, 'keys are missing', 'name up to 10 keys, or use scope=world')
    st, agg, known = await ground(request, c, parts[0][0], scope)
    it, inside = web.iteration(request, parts[0][0]), request.query_params.get('in', '')[:300]
    if scope not in GROUPS and scope != 'country' and not st:
        st = {}
    known |= await in_thread(web.known_keys, c, parts[1][0])

    def work():
        ids, stacks, wholes = None, [], []
        for n, p in enumerate(parts):
            if p is None or n == 2 and it is not None:
                stacks.append((None, None))
                wholes.append(None)
                continue
            dice = members_of(p[1])[1]
            try:
                rows, _, v = cells(p[1], scope, keys, it, st, agg, known, inside)
            except Fail:
                if n < 2:
                    raise
                stacks.append((None, None))
                wholes.append(None)
                continue
            if ids is None:
                ids = rows
            elif list(rows) != list(ids):
                at = {x: k for k, x in enumerate(rows)}
                pick = np.array([at.get(x, -1) for x in ids], int)
                v = np.where(pick >= 0, v[:, :, pick], np.nan)
            stacks.append((v, dice))
            wholes.append(whole(p[1], keys, it, st, known, inside) if scope != 'country' else None)
        (va, sa), (vb, sb), (base, _) = stacks
        x = compare(va, vb, sa, sb, base)
        w = compare(wholes[0], wholes[1], sa, sb, wholes[2]) if wholes[0] is not None and wholes[1] is not None else None
        extra, out, gone = names_of(st, scope), {}, silent([p[1] for p in parts[:2]], 'country' if scope == 'country' else 'province', keys)
        for m, k in enumerate(keys):
            sig, d = x['signal'][m], x['diff'][m]
            seen = ~np.isnan(d)
            use = seen & (d != 0) & ((sig >= 2) if hide == 'noise' and x['basis'] != 'none' else True)
            rows = np.nonzero(use)[0]
            rows = rows[np.argsort(-np.abs(d[rows]), kind='stable')]
            counts = {s: int((sig[seen] == SIGNALS.index(s)).sum()) for s in SIGNALS[::-1]}
            out[k] = {**({'whole': verdict(w, m)} if w is not None and not math.isnan(float(w['a'][m])) else {}), 'counts': counts, **cut(len(rows), min(top, len(rows)), 'raise top (up to 500) or narrow it with in='),
                      'items': [{'id': ids[n], **{f: e for f, e in extra.get(ids[n], {}).items() if f in ('name', 'region')}, **verdict(x, m, n)} for n in rows[:top].tolist()]}
            if k in gone:
                out[k]['note'] = gone[k]
            by_chance = round(0.01 * int(seen.sum()))
            if by_chance >= 3 and x['basis'] != 'none' and counts['clear'] <= 3 * by_chance:
                out[k]['caution'] = f"about {by_chance} rows would look clear by chance alone; {counts['clear']} do. Trust the whole and groups more than single rows"
        return result(x['basis'], x['n'], {**({'agg': agg.used} if agg.used else {}), 'keys': out})
    return await in_thread(work)


def whole(d, keys, it, st, known, inside):
    """[member, key]: each key over all provinces asked for, as one group"""
    many, _ = members_of(d)
    everything = {'groups': {'area': {'all': {'members': [i for i in many[0].ids['province'] if i != DUMMY]}}}}
    if inside:
        places = metric.Places(st, many[0].ids['province'])
        ok = places.mask(place_of(places, inside))
        everything['groups']['area']['all']['members'] = [i for i, y in zip(many[0].ids['province'], ok) if y]
    return cells(d, 'area', keys, it, everything, Chooser(None, known), known)[2][:, :, 0]


# ---- real history
async def history_metrics(request, c):
    return {'items': await in_thread(history.metrics)}


async def history_sources(request, c):
    return {'items': await in_thread(history.sources)}


async def history_places(request, c):
    folder = await c.jobs.static(await c.tree(web.ref_of(request)))
    return {'items': await in_thread(lambda: history.places(c.core.static(folder)))}


async def history_observations(request, c):
    q = request.query_params
    rows = await in_thread(history.observations, q.get('metric') or None, q.get('place') or None, web.number(request, 'from', 0, 3000), web.number(request, 'to', 0, 3000), q.get('confidence') or None)
    start, limit = web.number(request, 'offset', 0, 10 ** 6, 0), web.number(request, 'limit', 1, 10000, 10000)
    return {**cut(len(rows), len(rows[start:start + limit]), 'raise limit, or go on with offset'), 'items': rows[start:start + limit]}


async def run_history(request, c):
    """a finished run against real history. by=place: what the sources say together about each place, the strongest deviations first"""
    r, d = await web.data_of(request, c)
    if not d.done:
        raise Fail(409, 'this run is not finished', 'wait for it: GET /api/runs/<id>?wait=30')
    q = request.query_params
    metric_, scope, by, limit = q.get('metric') or None, q.get('scope') or None, q.get('by') or None, web.number(request, 'limit', 1, 10000)
    if by not in (None, 'place'):
        raise Fail(422, 'by is place or left out')
    if metric_ and metric_ not in (names := [m['id'] for m in await in_thread(history.metrics)]):
        raise Fail(422, f'unknown metric "{metric_[:60]}"', 'there are ' + ', '.join(names))
    known, st = await in_thread(web.known_keys, c, r), await web.static_of(r, c)

    def work():
        many = members_of(d)[0]
        have = {k for m in many for k in m.index['final'].get('province', {}).get('keys', ())}

        def column(m):
            return lambda key: m.final('province', [key], known | have)[0] if key in known or key in have else None
        x = history.compared((r['id'], len(many)), many[0].ids['province'], [column(m) for m in many], st, r['name'])
        if by:
            rows = mixed(x.places(metric_)) if not metric_ else x.places(metric_)
            total = len(rows)
            return {'places': [plain(p) for p in rows[:limit]], **(cut(total, min(total, limit or total), 'raise limit, or name a metric'))}
        out = x.json()
        texts = out.pop('reasons')
        rows = [{**y, 'reason': texts.get(y['reason'], y['reason'])} for y in out['rows'] if (not metric_ or y['metric'] == metric_) and (not scope or scope in (y['place_type'], y['region']))]
        if web.flag(request, 'compared'):
            rows = [y for y in rows if y['verdict'] != 'not_comparable']
        total, types = len(rows), {y['place_type'] for y in out['rows']}
        if limit:
            rows = mixed(sorted(rows, key=lambda y: -abs(y['sigma'] or 0) * min(1, 2 * y['weight'])))[:limit]
        return {**cut(total, len(rows), 'raise limit, or name a metric'), 'rows': rows, 'summary': [s for s in out['summary'] if (not metric_ or s['metric'] == metric_) and (not scope or s['region'] == scope or scope in types)]}
    return await in_thread(work)


def mixed(rows):
    """the first of every metric, then the second of every metric ...: thermometers are exact, so temperatures would fill any short list"""
    n, out = {}, []
    for x in rows:
        n[x['metric']] = n.get(x['metric'], 0) + 1
        out.append((n[x['metric']], len(out), x))
    return [x for _, _, x in sorted(out, key=lambda y: y[:2])]


def plain(v):
    """whole answers with few digits"""
    return {k: plain(x) for k, x in v.items()} if isinstance(v, dict) else [plain(x) for x in v] if isinstance(v, list) else float(f'{v:.5g}') if isinstance(v, float) else v


# ---- what there is
async def openapi_json(request, c):
    return openapi.document(web.ROUTES, c.local)


async def guide(request, c):
    return Response(openapi.guide(c.local), media_type='text/markdown; charset=utf-8')


def routes(api):
    return [api('/openapi.json', openapi_json), api('/guide.md', guide), api('/search', search), api('/knob', knob), api('/runs/{id}/query', run_query), api('/runs/{id}/metric', run_metric),
            api('/history/metrics', history_metrics), api('/history/sources', history_sources), api('/history/places', history_places), api('/history/observations', history_observations), api('/runs/{id}/history', run_history),
            api('/compare/query', compare_query), api('/compare/metric', compare_metric)]
