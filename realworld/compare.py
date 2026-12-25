"""Hold numbers of the game against real history (docs/API.md, contract addition 7; rules in realworld/README.md).

    from realworld import compare
    h = compare.History()                                   # metrics.json, places.json, sources.json, data/*.csv
    m = compare.Map(static, h.places)                       # static = the server's static.json of the source tree
    d = compare.from_result('0e3c3aa4d', m)                 # POP_Init of a commit or folder, popinit.npz, an engine's output folder
    d = compare.from_tables(src, m)                         # MEIOU's own population tables 1300 to 1850
    d = compare.from_save('x.eu4', m, 'src/keys.txt')       # a save game of the same version
    r = compare.compare(h, m, d)                            # Result: r.rows, r.summary(), r.places(), r.json()

    python -m realworld.compare --map static.json --result 0e3c3aa4d [--metric population] [--places] [--json FILE]

A verdict says how the game stands against the range of the source: inside, near (just outside), low, high, or not_comparable with
the reason. There is no total score: every summary comes with what it covers. Needs numpy, nothing else outside this repository.
"""
import argparse, csv, json, math, os, pathlib, re, sys, zipfile
from collections import defaultdict

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
TOOLS = HERE.parent / 'tools'
if str(TOOLS) not in sys.path:
    sys.path.append(str(TOOLS))
import realworld_check as check                                                     # noqa: E402  one reader for the files and expressions

START = 1356.997                                                                    # 31 December 1356
VERDICTS = ('inside', 'near', 'low', 'high')
PEOPLE = ('population', 'rural_population', 'urban_population', 'city_population', 'urban_share', 'population_density')
PLAGUED = ('british-low', 'france-iberia', 'german-nordic', 'italy-balkans', 'east-europe-russia', 'ottoman-levant-egypt-maghreb')   # where the first wave is documented
REASONS = {
    'context': 'shown for orientation, never scored',
    'period': 'another time than the game',
    'before_plague': 'counted before the plague came, the start stands after it',
    'place': 'the place has no provinces on this map or nobody owned there',
    'no_value': 'the game has no such value here',
    'no_table': 'the script has no population table for this place',
    'between_tables': 'between two tables with the plague in the middle',
    'small_set': 'fewer than three places with the same kind of number: relations cannot be judged',
    'no_weight': 'the same evidence is scored under another metric',
}


# --------------------------------------------------------------------------------------------------------------------- history

class History:
    """the collected data. rows: dicts with the columns of the files, numbers as numbers, plus middle, plague, evidence, checked"""

    def __init__(self, folder=HERE):
        folder, rep = pathlib.Path(folder), check.Report()
        self.metrics = check.check_metrics(check.read_json(folder / 'metrics.json', rep) or {}, rep)
        self.rules = check.read_json(folder / 'metrics.json', rep)['scoring']
        self.places = check.check_places(check.read_json(folder / 'places.json', rep) or {}, rep)
        self.sources = check.load_sources(rep, folder)
        seen, self.rows = {'ids': {}, 'rows': {}}, []
        for f in sorted((folder / 'data').glob('*.csv')):
            self.rows += check.check_rows(f.name, f.read_text(encoding='utf-8'), self.metrics, self.places, self.sources, seen, rep)
        if rep.errors:
            raise ValueError('real history data: ' + '; '.join(rep.errors[:5]))
        self.rows = [self.row(r) for r in self.rows]

    def row(self, r):
        r = dict(r)
        for k in ('low', 'best', 'high'):
            r[k] = float(r[k])
        r['year'], r['year_to'] = int(r['year']), int(r['year_to']) if r['year_to'] else None
        r['middle'] = (r['year'] + (r['year_to'] or r['year'])) / 2
        tags = set(check.PLAGUE.findall(r['basis']))
        r['plague'] = tags.pop() if len(tags) == 1 else 'plague_unknown' if tags else None
        r['evidence'] = self.sources[r['source']].get('evidence') or r['source']
        r['checked'] = 'unchecked' not in r['note'].lower()
        return r

    def observations(self, metric=None, place=None, year_from=None, year_to=None, confidence=None):
        return [r for r in self.rows if (not metric or r['metric'] == metric) and (not place or r['place'] == str(place))
                and (year_from is None or (r['year_to'] or r['year']) >= year_from) and (year_to is None or r['year'] <= year_to)
                and (not confidence or r['confidence'] in confidence)]

    def metric_list(self):
        """for GET /history/metrics"""
        n = defaultdict(int)
        for r in self.rows:
            n[r['metric']] += 1
        return [{**{k: m[k] for k in ('id', 'label', 'group', 'unit', 'description', 'comparability', 'role')}, 'watch': m.get('watch'),
                 'expr': m['sim']['num'] + (f' / ({m["sim"]["den"]})' if m['sim'].get('den') else ''), 'n': n[m['id']]} for m in self.metrics.values()]


# ------------------------------------------------------------------------------------------------------------------------- map

class Map:
    """places as province ids on the map of one source tree"""

    def __init__(self, static, places):
        self.static, self.places = static, places
        self.groups, self.land = check.resolve(places, static)
        self.km2 = {p['id']: p['km2'] for p in static['provinces']}
        self.owner = {p['id']: p['owner'] for p in static['provinces'] if p['owner'] and p['id'] != 5154}    # 5154: a helper province
        small = {}
        for pid, p in places.items():
            for i in self.groups[pid]:
                if p['batch'] != 'world' and (i not in small or len(self.groups[pid]) < small[i][0]):
                    small[i] = len(self.groups[pid]), p['batch']
        self.batch = {i: b for i, (_, b) in small.items()}

    def provinces(self, kind, place, owner=None):
        if kind == 'group':
            return self.groups.get(place, [])
        if kind == 'province':
            return [int(place)] if int(place) in self.land else []
        if kind == 'country':
            return sorted(i for i, o in (owner or self.owner).items() if o == place)
        if kind == 'world':
            return sorted(self.land)
        for g in ('area', 'region', 'superregion', 'continent'):
            if place in self.static['groups'][g]:
                return sorted(set(self.static['groups'][g][place]['members']) & self.land)
        return []

    def region(self, row, ids):
        """part of the world (the batches of places.json)"""
        if row['place_type'] == 'group':
            return self.places[row['place']]['batch']
        count = defaultdict(int)
        for i in ids:
            count[self.batch.get(i, 'world')] += 1
        return max(count, key=count.get) if count else 'world'


# ------------------------------------------------------------------------------------------------------------------- the game's side

class Data:
    """one state of the game. ids: province ids; column(key) -> decimal values as the game shows them, or None if it has no such key"""
    kind = 'state'

    def __init__(self, ids, column, map, year=START, owner=None, label='', known=None):
        self.ids, self.map, self.year, self.label = [int(i) for i in ids], map, year, label
        self.at = {i: n for n, i in enumerate(self.ids)}
        self.owner = map.owner if owner is None else {i: o for i, o in owner.items() if i != 5154}
        self.owned = np.array([i in self.owner for i in self.ids], bool)
        self.column, self.known, self.cache = column, known, {'km2': np.array([map.km2.get(i, 0) for i in self.ids], float)}
        self.parts = {}

    def key(self, name):
        if name not in self.cache:
            v = self.column(name)
            if v is None and not re.match(r'Prod_S\d+', name):                      # an industry nobody runs may be left out
                raise KeyError(name)
            self.cache[name] = np.zeros(len(self.ids)) if v is None else np.nan_to_num(np.asarray(v, float))
        return self.cache[name]

    def expression(self, m):
        """(numerator, denominator or None) per province"""
        if m['id'] not in self.parts:
            s = m['sim']
            try:
                num, den = (np.broadcast_to(check.evaluate(check.parse_expr(x), self.key), len(self.ids)).astype(float) if x else None
                            for x in (s['num'], s.get('den')))
                for c in m.get('corrections', ()):
                    for t in c['members']:
                        kind, name = t.split(':')
                        num[[self.at[i] for i in self.map.static['groups'].get(kind, {}).get(name, {'members': ()})['members'] if i in self.at]] *= c['factor']
                self.parts[m['id']] = num, den
            except KeyError as e:
                self.parts[m['id']] = None, str(e)
        return self.parts[m['id']]

    def value(self, m, ids):
        """(value of a metric over these provinces, None) or (None, reason)"""
        num, den = self.expression(m)
        if num is None:
            return None, 'no_value'
        at = np.array([self.at[i] for i in ids if i in self.at], int)
        if m['sim']['provinces'] == 'owned':
            at = at[self.owned[at]]
        if not len(at):
            return None, 'place'
        d = den[at].sum() if den is not None else 1
        v = m['sim']['scale'] * num[at].sum() / d if d else 0
        return (float(v), None) if d and v > 0 or d and m['near']['kind'] == 'add' else (None, 'no_value')

    def observed(self, m, row, ids):
        """value for one observation -> (value, reason, closeness in time 0 to 1)"""
        v, why = self.value(m, ids)
        w, late = self.time(row, m)
        return v, why or late, w

    def time(self, row, m):
        if m['group'] == 'Climate':
            return 1, None                                                          # maps of 1961-1990 against measured means of 1961-1990
        y, near = row['middle'], abs(self.year - START) < 1
        if near:
            if row['plague'] == 'pre_plague' and m['id'] in PEOPLE:
                return 0, 'before_plague' if 1300 < y < 1375 else 'period'
            w = 1 if 1351 <= y <= 1365 else .7 if 1365 < y <= 1375 else .5 if 1375 < y <= 1380 else .3 if 1340 <= y < 1351 else 0
        else:                                                                       # a later state: what lies within 10 years, up to 25 for less
            d = abs(y - self.year)
            w = 1 if d <= 10 else .5 if d <= 25 else 0
        return w, None if w else 'period'

    def people(self):
        try:
            return self.key('Class_Total')
        except KeyError:
            return np.zeros(len(self.ids))


class Seeds(Data):
    """several runs of one description: every place is worked out for each run by itself, then the median counts"""

    def __init__(self, ids, columns, map, **more):
        def median(key):                                                            # single provinces, for the people of the coverage
            v = [c(key) for c in columns]
            return None if all(x is None for x in v) else np.median([np.zeros(len(ids)) if x is None else np.nan_to_num(np.asarray(x, float)) for x in v], 0)
        super().__init__(ids, median, map, **more)
        self.each = [Data(ids, c, map, **more) for c in columns]

    def value(self, m, ids):
        found = [d.value(m, ids) for d in self.each]
        good = [v for v, _ in found if v is not None]
        return (float(np.median(good)), None) if good else found[0]


class Tables(Data):
    """MEIOU's rural and urban people per province in steps of 50 years. They are the mod's reading of the literature, not a source"""
    kind = 'tables'

    def __init__(self, tables, map, label=''):
        self.tables = {i: t for i, t in tables.items() if ('rural', 1300) in t}
        self.years = sorted({y for t in self.tables.values() for _, y in t})
        super().__init__(sorted(map.land), lambda k: None, map, None, label=label)

    def total(self, ids, year):
        """(rural, urban)"""
        return [sum(self.tables[i].get((k, year), 0) for i in ids) for k in ('rural', 'urban')]

    def of(self, id, ids, year):
        rural, urban = self.total(ids, year)
        return {'population': rural + urban, 'rural_population': rural, 'urban_population': urban, 'city_population': urban,
                'urban_share': 100 * urban / (rural + urban) if rural + urban else 0,
                'population_density': 1000 * (rural + urban) / (sum(self.map.km2[i] for i in ids) or math.inf)}[id]

    def when(self, row):
        """[(table year, share)] of an observation, or a reason. No line is drawn through the plague years"""
        y, last = row['middle'], self.years[-1]
        if y < self.years[0] - 10 or y > last + 10:
            return 'period', 0
        if 1325 <= y <= 1390:                                                       # the table of 1350 is what the script thins out by the plague
            if row['plague'] == 'pre_plague' or y < 1346:
                return [(1350, 1)], 1 if y >= 1340 else .7
            return ('between_tables', 0) if y < 1375 else ([(1400, 1)], .7)
        a = max([t for t in self.years if t <= y], default=self.years[0])
        b = min([t for t in self.years if t >= y], default=last)
        for t in (a, b):
            if abs(y - t) <= 10:
                return [(t, 1)], 1
        if y < 1325 or a == 1350:
            t = 1300 if y < 1325 else 1400
            return [(t, 1)], .7
        return [(a, (b - y) / (b - a)), (b, (y - a) / (b - a))], .7

    def observed(self, m, row, ids):
        if m['id'] not in PEOPLE:
            return None, 'no_value', 0
        have = [i for i in ids if i in self.tables]
        if not ids:
            return None, 'place', 0
        km2 = sum(self.map.km2[i] for i in ids)
        if len(have) < .95 * len(ids) or sum(self.map.km2[i] for i in have) < .95 * km2:
            return None, 'no_table', 0
        at, w = self.when(row)
        if isinstance(at, str):
            return None, at, 0
        v = [(self.of(m['id'], have, t), s) for t, s in at]
        if min(x for x, _ in v) <= 0:
            return None, 'no_value', 0
        return math.exp(sum(s * math.log(x) for x, s in v)), None, w


# ---- readers
def from_columns(ids, column, map, year=START, owner=None, label=''):
    """any other holder of a finished state: column(key) -> decimal values in the order of ids, or None"""
    return Data(ids, column, map, year, owner, label)


def from_seeds(ids, columns, map, year=START, owner=None, label=''):
    """columns: one function (key -> values) per run"""
    return from_columns(ids, columns[0], map, year, owner, label) if len(columns) == 1 else Seeds(ids, columns, map, year=year, owner=owner, label=label)


def from_popinit(p, map, label=''):
    have = {str(k) for k in p.prov.keys}
    return Data(p.prov.ids, lambda k: p.get('p', k) / 1000 if k in have else None, map, label=label)


def from_result(source, map, label=''):
    """commit, folder or cached popinit.npz (tools/popinit.py), or the output folder of an engine run (index.json, data.bin)"""
    import popinit
    source = str(source)
    if os.path.isfile(os.path.join(source, 'index.json')):
        import engine_result
        return from_popinit(engine_result.load(source), map, label or source)
    return from_popinit(popinit.load(source), map, label or source)


def from_tables(src, map, label=''):
    """src: a folder with history/provinces (MEIOUandTaxes1/src)"""
    t = check.population_tables(src)
    if not any(('rural', 1300) in x for x in t.values()):
        raise ValueError('no population tables (starting_rural_pop_1300 ...) in history/provinces')
    return Tables(t, map, label or 'population tables')


PROVINCE = re.compile(rb'\n-(\d+)=\{\n')


def save_blocks(path):
    """the date of a save game, then (province id, text of its block) one by one: a late save has 700 MB of text"""
    with open(path, 'rb') as f:
        packed = f.read(2) == b'PK'
    z = zipfile.ZipFile(path) if packed else None
    f = z.open('gamestate') if z else open(path, 'rb')
    try:
        buf = f.read(1 << 22)
        if not buf.startswith(b'EU4txt'):
            raise ValueError('not a readable EU4 save (ironman saves are binary)')
        head = z.read('meta')[:4000] if z and 'meta' in z.namelist() else buf[:20000]
        date = re.search(rb'(?:^|\n)date=(\d+)\.(\d+)\.(\d+)', head)
        yield int(date[1]) + (int(date[2]) - 1) / 12 + int(date[3]) / 372 if date else None
        inside = False
        while True:
            if not inside:
                i = buf.find(b'\nprovinces={\n')
                if i >= 0:
                    buf, inside = buf[i + len(b'\nprovinces={'):], True
                    continue
                buf = buf[-32:]
            else:
                pos = 0
                while m := PROVINCE.match(buf, pos):
                    e = buf.find(b'\n\t}\n', m.end())
                    if e < 0:
                        break
                    yield int(m[1]), buf[m.end():e + 1].decode('latin-1')
                    pos = e + 3
                buf = buf[pos:]
                if buf.startswith(b'\n}'):
                    return
            more = f.read(1 << 22)
            if not more:
                if inside:
                    return
                raise ValueError('no provinces in this save')
            buf += more
    finally:
        f.close()
        if z:
            z.close()


def wanted_keys():
    """every key that metrics.json reads"""
    out = {f'{c}_Total' for c in ('Class', 'SF', 'NM', 'RE', 'NO', 'BG', 'CL')} | {f'Prod_S{i}' for i in range(16)}
    for m in json.loads((HERE / 'metrics.json').read_text(encoding='utf-8'))['metrics']:
        for x in (m['sim']['num'], m['sim'].get('den')):
            for n in check.ast.walk(check.parse_expr(x)) if x else ():
                if isinstance(n, check.ast.Call):
                    out |= {f'Prod_S{i}{n.args[-1].value}' for i in range(16)}
                elif isinstance(n, check.ast.Name):
                    out.add(n.id)
    return out - {'km2', 'slot', 'slots'}


def from_save(path, map, keys, label=''):
    """keys: keys.txt of the MEIOU version that wrote the save (path, or {code: name}). The codes change between versions"""
    import popinit
    names = keys if isinstance(keys, dict) else popinit.parse_keys(pathlib.Path(keys).read_text(encoding='latin-1'))
    wanted = wanted_keys()
    names = {c: n for c, n in names.items() if n in wanted}
    blocks = save_blocks(path)
    year, ids, owner, cols = next(blocks), [], {}, {n: [] for n in names.values()}
    for i, t in blocks:
        if i not in map.land:
            continue
        ids.append(i)
        if o := re.search(r'(?m)^\t\towner="(\w+)"', t):
            owner[i] = o[1]
        a = t.find('\n\t\tvariables={\n')
        have = dict(re.findall(r'(\w+)=(-?[\d.]+)', t[a + 14:t.find('}', a)])) if a >= 0 else {}
        for c, n in names.items():
            cols[n].append(float(have.get(c, 0)))
    if not ids:
        raise ValueError('no provinces of this map in the save')
    cols = {n: np.array(v) for n, v in cols.items()}
    d = Data(ids, cols.get, map, year or START, owner, label or pathlib.Path(path).stem)
    total, parts = d.people(), sum(cols.get(f'{c}_Total', 0) for c in ('SF', 'NM', 'RE', 'NO', 'BG', 'CL'))
    if not 1e5 < total.sum() < 3e6 or abs(np.sum(parts) / total.sum() - 1) > .02:
        raise ValueError('the people of this save do not add up: is this the keys.txt of the version that wrote it?')
    return d


# ----------------------------------------------------------------------------------------------------------------------- comparing

def judge(v, low, high, near):
    if low <= v <= high:
        return 'inside'
    a, b = (low - near['value'], high + near['value']) if near['kind'] == 'add' else (low / near['value'], high * near['value'])
    return 'near' if a <= v <= b else 'low' if v < low else 'high'


def distance(v, r, near):
    """how many of the source's own standard errors the game is away; low to high counts as four cases of five"""
    if near['kind'] == 'add':
        side = r['high'] - r['best'] if v > r['best'] else r['best'] - r['low']
        return (v - r['best']) / max(side / 1.28, .2)
    if min(v, r['best']) <= 0:
        return None
    side = math.log(r['high'] / r['best']) if v > r['best'] else math.log(r['best'] / r['low']) if r['low'] > 0 else math.inf
    return math.log(v / r['best']) / max(side / 1.28, .05)


def middle(pairs):
    """weighted median of (value, weight)"""
    pairs = sorted((v, w) for v, w in pairs if v is not None)
    half, s = sum(w for _, w in pairs) / 2, 0
    for v, w in pairs:
        s += w
        if s >= half:
            return v
    return None


def compare(history, map, data, metrics=None, places=None):
    """every observation with the game's value beside it. metrics, places: only these ids"""
    rows, sets, rules = [], defaultdict(list), history.rules
    for r in history.rows:
        m = history.metrics[r['metric']]
        if metrics and m['id'] not in metrics:
            continue
        ids = map.provinces(r['place_type'], r['place'], data.owner)
        x = {**r, 'comparability': m['comparability'], 'role': m['role'], 'region': map.region(r, ids), 'sim': None, 'sim_raw': None, 'ratio': None,
             'sigma': None, 'verdict': 'not_comparable', 'reason': None, 'weight': 0.0, 'set': None, 'factor': None, 'echo': False, 'provinces': ids}
        rows.append(x)
        v, why, near = data.observed(m, r, ids) if ids else (None, 'place', 0)
        kind, arg = check.basis_of(r['basis'])
        x['sim_raw'] = v
        if m['comparability'] == 'relative' and kind in ('rel', 'share') and v is not None:
            other = data.observed(m, r, map.groups.get(arg, []))[0]
            v = None if not other else v / other * (100 if kind == 'share' else 1)
            why = why or (None if v is not None else 'no_value')
        x['weight'] = rules['confidence_weight'][r['confidence']] * near * m['weight']
        if m['comparability'] == 'relative' and kind == 'abs':
            if v is not None and x['weight']:
                x['set'] = set_name(m, r, arg)
                sets[x['set']].append(x)
            why = why or 'small_set'
        elif v is not None:
            x['sim'] = v
            if r['best'] > 0 and m['near']['kind'] != 'add':
                x['ratio'] = v / r['best']
        x['reason'] = 'context' if m['comparability'] == 'context' else why or (None if m['weight'] else 'no_weight')
    for name, l in sets.items():                                                    # one common factor per set of like numbers
        n = len({x['place'] for x in l})
        if n < 3:
            continue
        share = defaultdict(float)
        for x in l:
            share[x['place']] += x['weight']
        w = [x['weight'] / max(1, share[x['place']] / max(share.values())) for x in l]
        f = math.exp(sum(a * math.log(x['sim_raw'] / x['best']) for a, x in zip(w, l)) / sum(w))
        for x in l:
            x.update(sim=x['sim_raw'] / f, ratio=x['sim_raw'] / f / x['best'], factor=f, reason=None, weight=x['weight'] * (n - 1) / n)
    vote = defaultdict(float)
    for x in rows:
        if x['reason']:
            x['weight'] = 0.0
            continue
        m = history.metrics[x['metric']]
        x['verdict'], x['sigma'] = judge(x['sim'], x['low'], x['high'], m['near']), distance(x['sim'], x, m['near'])
        x['echo'] = x['evidence'] == 'chandler' and .98 <= x['sim'] / x['best'] <= 1.04
        vote[slot(x, data)] += x['weight']
    for x in rows:
        if x['weight']:
            x['weight'] /= max(1, vote[slot(x, data)])
    parts_of_a_whole(rows)
    if places:
        rows = [x for x in rows if x['place'] in places]
    return Result(history, map, data, rows)


def parts_of_a_whole(rows):
    """26 English counties worked out from one national total are one witness: parts share the weight of one row"""
    like = defaultdict(list)
    for x in rows:
        if x['weight'] and x['comparability'] == 'direct':
            like[x['metric'], x['evidence'], x['year'], x['year_to']].append((frozenset(x['provinces']), x))
    for l in like.values():
        whole = max(l, key=lambda p: len(p[0]))[0]
        parts = [x for ids, x in l if ids < whole]
        for x in parts if len(parts) > 1 else ():
            x['weight'] /= len(parts)


def slot(x, data):
    """rows of one metric and place share one vote (with tables: per half century)"""
    return x['metric'], x['place_type'], x['place'], round(x['middle'] / 50) if data.kind == 'tables' else 0


def set_name(m, r, arg):
    """rows of one source and one kind of number; numbers in a common physical unit also across sources (metrics.json, across_sources)"""
    a = m.get('across_sources', {})
    return f'{m["id"]}: {a[arg]}' if arg in a else f'{m["id"]}: {r["evidence"]}, {arg}'


class Result:
    def __init__(self, history, map, data, rows):
        self.history, self.map, self.data, self.rows = history, map, data, rows

    def scored(self, metric=None):
        return [x for x in self.rows if x['verdict'] != 'not_comparable' and (not metric or x['metric'] == metric)]

    def summary(self, by_region=False):
        """one entry per metric (and part of the world): what was compared, how much of the world that is, how it came out"""
        groups, out = defaultdict(list), []
        for x in self.rows:
            groups[x['metric'], None].append(x)
            if by_region:
                groups[x['metric'], x['region']].append(x)
        people = self.data.people()
        for (id, region), l in sorted(groups.items(), key=lambda g: (list(self.history.metrics).index(g[0][0]), g[0][1] or '')):
            m, s = self.history.metrics[id], [x for x in l if x['verdict'] != 'not_comparable']
            w = sum(x['weight'] for x in s)
            share = {v: sum(x['weight'] for x in s if x['verdict'] == v) / w if w else None for v in VERDICTS}
            at = np.array(sorted({self.data.at[i] for x in s for i in x['provinces'] if i in self.data.at}), int)
            good = np.array(sorted({self.data.at[i] for x in s if x['confidence'] != 'D' for i in x['provinces'] if i in self.data.at}), int)
            all_ = np.array([n for n, i in enumerate(self.data.ids) if region is None or self.map.batch.get(i, 'world') == region], int)
            wanted = {p for p, q in self.history.places.items() if q['priority'] == 1 and (region is None or q['batch'] == region)
                      and (q['kind'] == 'place') == (m['scope'] == 'place')} if m['id'] in PEOPLE else set()
            ratios = [(x['ratio'], x['weight']) for x in s if x['ratio']]
            spread = middle([(abs(math.log(r)), k) for r, k in ratios]) if ratios else None
            off = [(x['sim'] - x['best'], x['weight']) for x in s] if m['near']['kind'] == 'add' else None
            reasons = defaultdict(int)
            for x in l:
                if x['reason']:
                    reasons[x['reason']] += 1
            out.append({
                'metric': id, 'region': region, 'label': m['label'], 'comparability': m['comparability'], 'role': m['role'],
                'observations': len(l), 'compared': len(s), 'places': len({(x['place_type'], x['place']) for x in s}),
                'witnesses': len({x['evidence'] for x in s}),
                'coverage': float(people[at].sum() / people[all_].sum()) if len(at) and people[all_].sum() else None,
                'coverage_solid': float(people[good].sum() / people[all_].sum()) if len(good) and people[all_].sum() else 0.0 if len(at) else None,
                'important_places': len(wanted), 'important_places_compared': len(wanted & {x['place'] for x in s}),
                **{v: sum(x['verdict'] == v for x in s) for v in VERDICTS}, 'weighted': share, 'weight': w,
                'confidence': {c: sum(x['confidence'] == c for x in s) for c in 'ABCD'},
                'median_ratio': middle(ratios) if ratios else None, 'typical_factor': math.exp(spread) if spread is not None else None,
                'median_difference': middle(off) if off else None,
                'echo': sum(x['echo'] for x in s), 'reasons': dict(reasons)})
        return out

    def places(self, metric=None):
        """the rows of one metric and place together, best supported and strongest deviation first. finding:
        off       the witnesses agree that the game is outside
        above     nothing to score, but more people than any figure of 1290 to 1347, before the plague, allows (Europe and the Near East)
        wider     a city: the game is higher, but it counts all towns of the province
        disputed  the witnesses do not agree with each other
        thin      outside, but only guesses of confidence D say so
        edge      just outside
        fits
        best, low, high and ratio are pooled over the rows; low and high are the outermost of the sources (without D if there is better).
        Witnesses that share an older work count once"""
        groups, out = defaultdict(list), []
        for x in self.rows:
            if (not metric or x['metric'] == metric) and x['sim_raw'] is not None:
                groups[slot(x, self.data)].append(x)
        for (id, kind, place, _), l in groups.items():
            s = [x for x in l if x['verdict'] != 'not_comparable']
            before = [x for x in l if self.data.kind != 'tables' and id in PEOPLE and 1290 <= x['middle'] < 1350 and x['plague'] != 'post_plague'
                      and x['region'] in PLAGUED and x['confidence'] != 'D' and x['id'] not in {y['id'] for y in s}] if abs((self.data.year or 0) - START) < 1 else []
            add = self.history.metrics[id]['near']['kind'] == 'add'
            if s:
                solid = [x for x in s if x['confidence'] != 'D']
                use = solid or s
                w = sum(x['weight'] for x in use)
                share = {v: sum(x['weight'] for x in use if x['verdict'] == v) / w for v in VERDICTS}
                side = 'high' if share['high'] >= share['low'] else 'low'
                if share[side] >= .75:
                    finding = 'thin' if not solid else 'wider' if id == 'city_population' and side == 'high' else 'off'
                elif share['low'] + share['high'] > .25:
                    finding = 'disputed'
                else:
                    sides = {x['sim'] > x['best'] for x in use if x['verdict'] != 'inside'}
                    finding = 'edge' if share['inside'] < share['near'] and len(sides) == 1 else 'fits'
            elif before and id.endswith('population') and id != 'city_population' and before[0]['sim'] > max(x['high'] for x in before):
                use, w, share, finding = before, len(before), None, 'above'
            else:
                continue
            k = (lambda x: x['weight'] or 1)
            like = len({(x['unit'], x['basis'].split(';')[0].split(':')[0] == 'rel') for x in use}) == 1
            sim = use[0]['sim'] if like else 1.0                                      # different kinds of numbers: in multiples of the game
            to = (lambda x, v: v) if add or like and not use[0]['set'] else (lambda x, v: v / x['sim'] * sim)
            low, high = min(to(x, x['low']) for x in use), max(to(x, x['high']) for x in use)
            if add or min(x['best'] for x in use) <= 0:
                best = sum(k(x) * to(x, x['best']) for x in use) / w
            else:
                best = math.exp(sum(k(x) * math.log(to(x, x['best'])) for x in use) / w)
            z = [(x['sigma'] if x['sigma'] is not None else distance(x['sim'], x, self.history.metrics[id]['near']), k(x)) for x in use]
            out.append({
                'metric': id, 'place_type': kind, 'place': place, 'label': use[0]['place_label'], 'region': use[0]['region'],
                'unit': use[0]['unit'] if like else 'game = 1', 'years': [min(x['year'] for x in use), max(x['year_to'] or x['year'] for x in use)],
                'sim': sim, 'low': low, 'best': best, 'high': high, 'ratio': sim / best if best > 0 and not add else None, 'finding': finding,
                'side': None if finding == 'fits' else 'high' if sim > best else 'low', 'agree': share,
                'witnesses': sorted({x['evidence'] for x in use}), 'confidence': min(x['confidence'] for x in use), 'echo': any(x['echo'] for x in s),
                'before_plague': [min(x['low'] for x in before), max(x['high'] for x in before)] if before else None, 'sigma': middle(z),
                'people': float(sum(self.data.people()[self.data.at[i]] for i in use[0]['provinces'] if i in self.data.at)),
                'provinces': len(use[0]['provinces']), 'rows': [x['id'] for x in use]})
        rank = {'off': 0, 'above': 1, 'disputed': 2, 'edge': 3, 'wider': 4, 'thin': 5, 'fits': 6}
        return sorted(out, key=lambda p: (rank[p['finding']], -abs(p['sigma'] or 0)))

    def around(self, metric=None):
        """places with nothing good to score for 1356, but with figures from both sides: 1290 to 1345 and 1376 to 1420. The start should lie
        somewhere between them, so only a value outside both ranges says something. Without confidence D. Never part of a summary"""
        groups, out = defaultdict(list), []
        if self.data.kind == 'tables' or abs(self.data.year - START) >= 1:
            return out
        for x in self.rows:
            if x['metric'] in PEOPLE and x['confidence'] != 'D' and x['sim'] is not None and (not metric or x['metric'] == metric):
                groups[x['metric'], x['place_type'], x['place']].append(x)
        for (id, kind, place), l in groups.items():
            early, late = [x for x in l if 1290 <= x['middle'] <= 1345], [x for x in l if 1376 <= x['middle'] <= 1420]
            if not early or not late or any(x['weight'] for x in l):
                continue
            low, high = min(x['low'] for x in early + late), max(x['high'] for x in early + late)
            out.append({'metric': id, 'place_type': kind, 'place': place, 'label': l[0]['place_label'], 'region': l[0]['region'], 'unit': l[0]['unit'],
                        'sim': l[0]['sim'], 'low': low, 'high': high, 'early': sorted(x['best'] for x in early), 'late': sorted(x['best'] for x in late),
                        'verdict': judge(l[0]['sim'], low, high, self.history.metrics[id]['near']), 'other_towns': id == 'city_population',
                        'witnesses': sorted({x['evidence'] for x in early + late}), 'rows': [x['id'] for x in early + late]})
        return sorted(out, key=lambda p: -abs(math.log(max(p['sim'], 1e-9) / (p['high'] if p['sim'] > p['high'] else p['low'] if p['sim'] < p['low'] else p['sim']))))

    def json(self, by_region=True):
        """plain numbers for a web answer: rows without the long lists, summary"""
        drop = {'provinces', 'middle', 'comparability', 'role'}
        return {'data': {'kind': self.data.kind, 'label': self.data.label, 'year': self.data.year},
                'rows': [{k: round_(v) for k, v in x.items() if k not in drop} for x in self.rows],
                'summary': [{k: round_(v) for k, v in s.items()} for s in self.summary(by_region)], 'reasons': REASONS}


def round_(v):
    if isinstance(v, dict):
        return {k: round_(x) for k, x in v.items()}
    return float(f'{v:.6g}') if isinstance(v, float) else v


# --------------------------------------------------------------------------------------------------------------------- command line

def show(v):
    return '-' if v is None else f'{v:,.0f}' if abs(v) >= 100 else f'{v:.3g}'


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m realworld.compare', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--map', required=True, help='static.json of the same source tree (the server keeps it in data/static)')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--result', help='commit, folder with POP_Init, popinit.npz or output folder of the engine')
    g.add_argument('--tables', metavar='SRC', help='the population tables of a source tree')
    g.add_argument('--save', help='save game (needs --keys)')
    ap.add_argument('--keys', help='keys.txt of the version that wrote the save')
    ap.add_argument('--metric', action='append')
    ap.add_argument('--place', action='append')
    ap.add_argument('--regions', action='store_true', help='summary also per part of the world')
    ap.add_argument('--places', action='store_true', help='places with their joint finding instead of the summary')
    ap.add_argument('--rows', action='store_true', help='every compared observation')
    ap.add_argument('--json', metavar='FILE')
    a = ap.parse_args(argv)
    if a.save and not a.keys:
        ap.error('--save needs --keys')
    h = History()
    for x in a.metric or ():
        if x not in h.metrics:
            ap.error(f'unknown metric {x}; there are {", ".join(h.metrics)}')
    m = Map(json.loads(pathlib.Path(a.map).read_text(encoding='utf-8')), h.places)
    d = from_save(a.save, m, a.keys) if a.save else from_tables(a.tables, m) if a.tables else from_result(a.result, m)
    r = compare(h, m, d, a.metric, a.place)
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(r.json(), ensure_ascii=False), encoding='utf-8')
    if a.rows:
        for x in r.scored():
            print(f'{x["id"]:34}{x["metric"]:22}{x["place_label"][:28]:30}{x["year"]:5} {x["verdict"]:7}{show(x["sim"]):>9}  {show(x["best"]):>9} '
                  f'[{show(x["low"])}, {show(x["high"])}] {x["confidence"]} {x["weight"]:.2f} {x["source"]}')
    if a.places:
        for p in r.places():
            print(f'{p["finding"]:9}{p["metric"]:22}{p["label"][:28]:30}{p["years"][0]:5} {show(p["sim"]):>9}  {show(p["best"]):>9} [{show(p["low"])}, {show(p["high"])}] '
                  f'{p["confidence"]} {p["sigma"] or 0:+5.1f}  {", ".join(p["witnesses"])}')
    elif not a.rows:
        print(f'{"metric":24}{"compared":>9}{"of":>6}{"places":>8}{"people":>8}{"no D":>7}{"inside":>8}{"near":>6}{"low":>6}{"high":>6}{"ratio":>8}   confidence A/B/C/D')
        for s in r.summary(a.regions):
            if s['region'] and not s['compared']:
                continue
            c, q = ('' if v is None else f'{100 * v:.0f} %' for v in (s['coverage'], s['coverage_solid']))
            print(f'{("  " + s["region"])[:23] if s["region"] else s["metric"]:24}{s["compared"]:9}{s["observations"]:6}{s["places"]:8}{c:>8}{q:>7}'
                  + ''.join(f'{s[v]:{8 if v == "inside" else 6}}' for v in VERDICTS) + f'{(show(s["median_ratio"]) if s["median_difference"] is None else format(s["median_difference"], "+.1f")):>8}   ' + '/'.join(str(n) for n in s['confidence'].values()))
        print('people: share of all people of the game who live in the compared places; no D: the same without guesses of confidence D.')
        print('No total: look at how little of the world and how few good sources stand behind a line (realworld/README.md).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
