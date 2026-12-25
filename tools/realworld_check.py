#!/usr/bin/env python3
"""Check the real history data in realworld/ and work with it.

  realworld_check.py                        check everything, exit code 1 on errors
  realworld_check.py data/china.csv ...     check only these files (paths or batch names)
  realworld_check.py --coverage             also list which places of which priority have rows
  realworld_check.py --map static.json      also check places.json against a map (the server's static.json)
  realworld_check.py --sim RESULT.npz|sha --map static.json --out FILE.csv
                                            value of every metric at every place in a finished sim (tools/popinit.py layout)
  realworld_check.py --tables SRC --out FILE.csv
                                            MEIOU's own population tables (history/provinces of a source tree) per place
  realworld_check.py --selftest

Checking needs only Python; --sim needs numpy. The format is explained in realworld/README.md.
"""
import argparse
import ast
import csv
import io
import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
REAL = ROOT / 'realworld'
COLUMNS = ['id', 'metric', 'place_type', 'place', 'place_label', 'year', 'year_to', 'low', 'best', 'high', 'unit', 'source',
           'locator', 'method', 'confidence', 'basis', 'note']
NEEDED = ['id', 'metric', 'place_type', 'place', 'place_label', 'year', 'low', 'best', 'high', 'unit', 'source', 'locator', 'method',
          'confidence', 'basis']
PLACE_TYPES = ['group', 'province', 'area', 'region', 'country', 'world']
METHODS = ['count', 'record', 'reconstruction', 'estimate', 'model']
BATCHES = ['british-low', 'france-iberia', 'german-nordic', 'italy-balkans', 'east-europe-russia', 'ottoman-levant-egypt-maghreb',
           'persia-central-asia', 'india', 'china', 'japan-korea', 'southeast-asia-oceania', 'subsaharan-africa', 'americas', 'world']
FILES = BATCHES + ['prices-wages', 'commodities-states', 'climate']            # files that cover the whole world
PLAGUE = re.compile(r'\b(pre_plague|post_plague|no_plague|no_plague_shift|plague_unknown)\b')
SLUG = re.compile(r'[a-z0-9]+(-[a-z0-9]+)*$')
METRIC = re.compile(r'[a-z0-9]+(_[a-z0-9]+)*$')
YEARS = range(1300, 1851, 50)


class Report:
    def __init__(self):
        self.errors, self.warnings = [], []

    def error(self, where, text):
        self.errors.append(f'{where}: {text}')

    def warn(self, where, text):
        self.warnings.append(f'{where}: {text}')


# ---------------------------------------------------------------------------------------------- expressions of metrics.json

def parse_expr(text):
    """Python arithmetic over key names, slot(industry, 'suffix') and slots('suffix'); anything else is refused."""
    tree = ast.parse(text, mode='eval').body

    def check(n):
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            check(n.left), check(n.right)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords:
            a = [x.value if isinstance(x, ast.Constant) else None for x in n.args]
            if not (n.func.id == 'slot' and len(a) == 2 and type(a[0]) is int and type(a[1]) is str
                    or n.func.id == 'slots' and len(a) == 1 and type(a[0]) is str):
                raise ValueError(f'bad call {ast.unparse(n)}')
        elif not (isinstance(n, ast.Name) or isinstance(n, ast.Constant) and type(n.value) in (int, float)):
            raise ValueError(f'not allowed: {ast.unparse(n)}')
    check(tree)
    return tree


def evaluate(tree, key):
    """key(name) -> numpy array of a key; provinces where something is divided by 0 count as 0"""
    import numpy as np

    def ev(n):
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            return key(n.id)
        if isinstance(n, ast.Call):
            a = [x.value for x in n.args]
            if n.func.id == 'slots':
                return sum(key(f'Prod_S{i}{a[0]}') for i in range(16))
            return sum(np.where(key(f'Prod_S{i}') == a[0], key(f'Prod_S{i}{a[1]}'), 0) for i in range(16))
        x, y = ev(n.left), ev(n.right)
        if isinstance(n.op, ast.Add):
            return x + y
        if isinstance(n.op, ast.Sub):
            return x - y
        if isinstance(n.op, ast.Mult):
            return x * y
        y = np.asarray(y, float)
        return np.divide(x, y, out=np.zeros(np.broadcast(x, y).shape), where=y != 0)
    return ev(tree)


# --------------------------------------------------------------------------------------------------------- reading, checking

def read_json(path, rep):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        rep.error(path.name, 'missing')
    except ValueError as e:
        rep.error(path.name, f'not valid JSON: {e}')


def check_metrics(doc, rep):
    out = {}
    for m in doc.get('metrics', []):
        w = f'metrics.json {m.get("id")}'
        if not METRIC.match(m.get('id', '')) or m['id'] in out:
            rep.error(w, 'id missing, malformed or used twice')
            continue
        out[m['id']] = m
        for f in ('label', 'group', 'unit', 'description', 'collect'):
            if not m.get(f):
                rep.error(w, f'{f} missing')
        if m.get('comparability') not in ('direct', 'relative', 'context'):
            rep.error(w, 'comparability must be direct, relative or context')
        if m.get('comparability') == 'relative' and not m.get('basis_kinds'):
            rep.error(w, 'a relative metric needs basis_kinds')
        sim = m.get('sim') or {}
        try:
            parse_expr(sim['num'])
            if sim.get('den'):
                parse_expr(sim['den'])
        except (KeyError, SyntaxError, ValueError) as e:
            rep.error(w, f'sim expression: {e}')
        if sim.get('provinces') not in ('all', 'owned'):
            rep.error(w, 'sim.provinces must be all or owned')
    return out


def check_places(doc, rep):
    out = {}
    for p in doc.get('places', []):
        w = f'places.json {p.get("id")}'
        if not SLUG.match(p.get('id', '')) or p['id'] in out:
            rep.error(w, 'id missing, malformed or used twice')
            continue
        out[p['id']] = p
        if not p.get('label') or not p.get('provinces') or len(set(p['provinces'])) != len(p['provinces']):
            rep.error(w, 'label or provinces missing, or a province listed twice')
        if p.get('batch') not in BATCHES:
            rep.error(w, f'unknown batch {p.get("batch")}')
        if p.get('priority') not in (1, 2, 3):
            rep.error(w, 'priority must be 1, 2 or 3')
        if p.get('kind') == 'place':
            if not (-90 <= p.get('lat', 99) <= 90 and -180 <= p.get('lon', 999) <= 180 and p.get('roles')):
                rep.error(w, 'a place needs lat, lon and roles')
        elif p.get('fit') not in ('good', 'fair', 'poor') or not p.get('members'):
            rep.error(w, 'a group needs members and fit (good, fair, poor)')
    return out


def load_sources(rep, root=REAL):
    """realworld/sources.json, and realworld/sources/*.json of a batch that is still being collected"""
    out = {}
    files = [root / 'sources.json'] + sorted((root / 'sources').glob('*.json'))
    for f in files:
        doc = read_json(f, rep)
        rows = doc.get('sources', []) if isinstance(doc, dict) else doc or []
        for s in rows:
            w = f'{f.name} {s.get("id")}'
            if not SLUG.match(s.get('id') or ''):
                rep.error(w, 'id missing or malformed (like broadberry-2015)')
                continue
            for k in ('title', 'authors', 'year'):
                if not s.get(k):
                    rep.error(w, f'{k} missing')
            if not (s.get('url') or s.get('doi') or s.get('isbn') or s.get('publication')):
                rep.error(w, 'one of url, doi, isbn, publication is needed so that people can find it')
            if s['id'] in out and (out[s['id']].get('title'), out[s['id']].get('year')) != (s.get('title'), s.get('year')):
                rep.error(w, 'the same id stands for another title or year in another file')
            out.setdefault(s['id'], s)
    return out


def number(text):
    try:
        v = float(text)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def basis_of(text):
    """'abs:g Ag/hl wheat; Rouen market' -> ('abs', 'g Ag/hl wheat')"""
    m = re.match(r'(abs|rel|share):\s*([^;]+)', text or '')
    return (m[1], m[2].strip()) if m else (None, None)


def check_rows(name, text, metrics, places, sources, seen, rep, static=None):
    stem = pathlib.PurePath(name).stem
    reader = csv.DictReader(io.StringIO(text.lstrip('﻿')))
    if reader.fieldnames != COLUMNS:
        rep.error(name, f'the header must be exactly: {",".join(COLUMNS)}')
        return []
    if stem not in FILES:
        rep.warn(name, 'the file is not named after a batch')
    names = map_names(static) if static else None
    rows = []
    for r in reader:
        w = f'{name}:{reader.line_num} {r.get("id")}'
        if None in r or None in r.values():
            rep.error(w, 'wrong number of columns (a comma outside quotes?)')
            continue
        r = {k: v.strip() for k, v in r.items()}
        for k in NEEDED:
            if not r[k]:
                rep.error(w, f'{k} is empty')
        if not re.fullmatch(re.escape(stem) + r'-\d{3,5}', r['id']):
            rep.error(w, f'id must be {stem}-001 and so on')
        if r['id'] in seen['ids']:
            rep.error(w, f'id used before in {seen["ids"][r["id"]]}')
        seen['ids'][r['id']] = name
        m = metrics.get(r['metric'])
        if not m:
            rep.error(w, f'unknown metric {r["metric"]!r}')
        for k, allowed in (('place_type', PLACE_TYPES), ('method', METHODS), ('confidence', list('ABCD'))):
            if r[k] and r[k] not in allowed:
                rep.error(w, f'{k} {r[k]!r} is not one of {", ".join(allowed)}')
        if r['source'] and r['source'] not in sources:
            rep.error(w, f'unknown source {r["source"]!r}: add it to realworld/sources.json')
        p = None
        if r['place_type'] == 'group':
            p = places.get(r['place'])
            if r['place'] and not p:
                rep.error(w, f'place {r["place"]!r} is not in places.json')
        elif r['place_type'] == 'province' and not r['place'].isdigit():
            rep.error(w, 'place_type province needs a MEIOU province id')
        elif names and r['place_type'] in names and r['place'] not in names[r['place_type']]:
            rep.error(w, f'{r["place_type"]} {r["place"]!r} is not on the map')
        if m and p and m.get('scope') == 'place' and p['kind'] != 'place':
            rep.error(w, f'{r["metric"]} is for single cities, not for groups of provinces')
        y, y2 = number(r['year']), number(r['year_to']) if r['year_to'] else None
        if y is None or y != int(y) or r['year_to'] and (y2 is None or y2 != int(y2)):
            rep.error(w, 'year and year_to must be whole numbers')
        else:
            if y2 is not None and y2 < y:
                rep.error(w, 'year_to is before year')
            if m and not (m['years'][0] <= y and (y2 or y) <= m['years'][1]):
                rep.error(w, f'year outside {m["years"][0]}-{m["years"][1]}')
        low, best, high = (number(r[k]) for k in ('low', 'best', 'high'))
        if None in (low, best, high):
            rep.error(w, 'low, best and high must be numbers (no thousands separators)')
        else:
            if not low <= best <= high:
                rep.error(w, f'low <= best <= high does not hold: {low} {best} {high}')
            if r['confidence'] in ('C', 'D') and low == high:
                rep.error(w, 'confidence C and D need a range (low < high)')
            if m and m.get('range') and not (m['range'][0] <= low and high <= m['range'][1]):
                rep.error(w, f'{low}..{high} is outside the possible {m["range"][0]}..{m["range"][1]} {m["unit"]}: wrong unit?')
            if p and r['metric'] == 'city_population' and best > 2500:
                rep.error(w, 'city_population is in thousands')
        if m:
            check_basis(w, r, m, places, rep)
            k = (r['metric'], r['place_type'], r['place'], r['year'], r['year_to'], r['source'], r['basis'])
            if k in seen['rows']:
                rep.error(w, f'same metric, place, years, source and basis as {seen["rows"][k]}')
            seen['rows'].setdefault(k, r['id'])
            if r['metric'] in ('population', 'city_population', 'urban_population') and not r['year_to'] and y and 1340 <= y <= 1370 \
                    and not PLAGUE.search(r['basis']):
                rep.warn(w, 'people counted in 1340-1370: say pre_plague, post_plague, no_plague_shift or plague_unknown in basis')
        rows.append(r)
    return rows


def check_basis(w, r, m, places, rep):
    kind, arg = basis_of(r['basis'])
    if m['comparability'] != 'relative':
        if r['unit'] and r['unit'] != m['unit']:
            rep.error(w, f'unit must be {m["unit"]!r}, not {r["unit"]!r}')
        return
    if kind not in m['basis_kinds']:
        rep.error(w, f'basis must start with one of {", ".join(k + ":" for k in m["basis_kinds"])}')
    elif kind == 'abs':
        if r['unit'] and not arg.startswith(r['unit']):
            rep.error(w, f'unit {r["unit"]!r} must be the start of the basis {arg!r}')
    else:
        if arg not in places:
            rep.error(w, f'basis {kind}:{arg} does not name a place of places.json')
        if r['unit'] != ('ratio' if kind == 'rel' else '%'):
            rep.error(w, f'unit of a {kind} row is ' + ('ratio' if kind == 'rel' else '%'))


def lonely(rows, metrics):
    """abs rows can only be used in sets of at least three places (all sources together where metrics.json names a common unit)"""
    sets = {}
    for r in rows:
        m = metrics.get(r['metric'])
        kind, arg = basis_of(r['basis'])
        if m and m['comparability'] == 'relative' and kind == 'abs':
            common = m.get('across_sources', {}).get(arg)
            sets.setdefault((r['metric'], 'all sources' if common else r['source'], common or arg), set()).add(r['place'])
    return [(k, len(p)) for k, p in sets.items() if len(p) < 3]


def map_names(static):
    g = static['groups']
    return {'area': set(g['area']), 'region': set(g['region']) | set(g['superregion']) | set(g['continent']),
            'country': {c['tag'] for c in static['countries']}, 'world': {'world'}}


def resolve(places, static):
    """province ids of every place, rebuilt from members on this map"""
    land = {p['id'] for p in static['provinces'] if not (p['sea'] or p['lake'] or p['wasteland'])}
    done = {}

    def get(pid):
        if pid in done:
            return done[pid]
        p = places[pid]
        if p['kind'] == 'place':
            done[pid] = list(p['provinces'])
            return done[pid]
        ids = set()
        for t in p['members']:
            minus, t = t.startswith('-'), t.lstrip('-')
            if t == 'all':
                s = land
            elif t.startswith('@'):
                s = set(get(t[1:]))
            else:
                kind, name = t.split(':')
                s = {int(x) for x in name.split(',')} if kind == 'province' else set(static['groups'][kind][name]['members']) & land
            ids = ids - s if minus else ids | s
        done[pid] = sorted(ids)
        return done[pid]
    return {pid: get(pid) for pid in places}, land


def check_map(places, static, rep):
    try:
        ids, land = resolve(places, static)
    except KeyError as e:
        rep.error('places.json', f'{e} is not on this map')
        return
    for pid, p in places.items():
        if set(p['provinces']) - land:
            rep.error(f'places.json {pid}', f'not land provinces of this map: {sorted(set(p["provinces"]) - land)[:9]}')
        if set(ids[pid]) != set(p['provinces']):
            rep.warn(f'places.json {pid}', 'members give other provinces on this map than listed')
    by = {p['id']: p['name'] for p in static['provinces']}
    for pid, p in places.items():
        for i, n in zip(p['provinces'], p.get('names', [])):
            if by.get(i) != n:
                rep.warn(f'places.json {pid}', f'province {i} is called {by.get(i)!r} on this map, not {n!r}')


# ------------------------------------------------------------------------------------------------------------------- exports

def sim_values(result, metrics, places, static):
    import numpy as np
    sys.path.insert(0, str(ROOT / 'tools'))
    import popinit
    data = popinit.load(result)
    row = {int(i): n for n, i in enumerate(data.prov.ids)}
    km2 = np.zeros(len(row))
    owned = np.zeros(len(row), bool)
    for p in static['provinces']:
        if p['id'] in row:
            km2[row[p['id']]] = p['km2']
            owned[row[p['id']]] = bool(p['owner']) and p['id'] != 5154
    cache = {'km2': km2}

    def key(k):
        if k not in cache:
            if k not in data.prov.keys and not re.match(r'Prod_S\d+', k):
                raise SystemExit(f'the result has no key {k}')
            cache[k] = data.get('p', k) / 1000
        return cache[k]
    where, land = resolve(places, static)
    out = []
    for m in metrics.values():
        s = m['sim']
        num = np.broadcast_to(evaluate(parse_expr(s['num']), key), km2.shape).astype(float)
        den = np.broadcast_to(evaluate(parse_expr(s['den']), key), km2.shape) if s.get('den') else None
        for c in m.get('corrections', []):
            for t in c['members']:
                kind, name = t.split(':')
                num[[row[i] for i in static['groups'][kind][name]['members'] if i in row]] *= c['factor']
        for pid, ids in where.items():
            if m['scope'] == 'place' and places[pid]['kind'] != 'place':
                continue
            at = np.array([row[i] for i in ids if i in row], int)
            if s['provinces'] == 'owned':
                at = at[owned[at]]
            d = den[at].sum() if den is not None else 1
            if len(at) and d:
                out.append((m['id'], pid, float(s['scale'] * num[at].sum() / d)))
    return out


def population_tables(src):
    """{province: {('rural'|'urban', year): thousand people}} from history/provinces of a source tree"""
    rx = re.compile(r'lhs\s*=\s*starting_(rural|urban)_pop_(\d{4})\s+value\s*=\s*([\d.]+)')
    out = {}
    for f in (pathlib.Path(src) / 'history' / 'provinces').glob('*.txt'):
        m = re.match(r'\d+', f.name)
        if m:
            text = re.sub(r'#[^\n]*', '', f.read_text(encoding='latin-1'))
            out[int(m[0])] = {(k, int(y)): float(v) for k, y, v in rx.findall(text)}
    return out


def write_csv(path, head, rows):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', newline='', encoding='utf-8') as f:
        csv.writer(f, lineterminator='\n').writerows([head, *rows])
    print(f'{path}: {len(rows)} rows')


def tables_rows(src, places):
    t = population_tables(src)
    rows = []
    for pid, p in places.items():
        have = [i for i in p['provinces'] if ('rural', 1300) in t.get(i, {})]
        if have:
            rows.append([pid, len(p['provinces']), len(have)] +
                        [round(sum(t[i].get((k, y), 0) for i in have), 1) for k in ('rural', 'urban') for y in YEARS])
    return ['place', 'provinces', 'with_table'] + [f'{k}_{y}' for k in ('rural', 'urban') for y in YEARS], rows


def coverage(rows, places):
    have = {}
    for r in rows:
        have.setdefault(r['place'], set()).add(r['metric'])
    for b in BATCHES:
        mine = [p for p in places.values() if p['batch'] == b]
        n = [sum(1 for p in mine if p['priority'] == q) for q in (1, 2, 3)]
        h = [sum(1 for p in mine if p['priority'] == q and p['id'] in have) for q in (1, 2, 3)]
        gaps = [p['id'] for p in mine if p['priority'] == 1 and p['id'] not in have]
        print(f'{b:30} rows {sum(r["place"] in places and places[r["place"]]["batch"] == b for r in rows):5}  places with data '
              + '  '.join(f'prio {q}: {h[q - 1]}/{n[q - 1]}' for q in (1, 2, 3))
              + (f'  missing prio 1: {", ".join(gaps[:12])}{" ..." if len(gaps) > 12 else ""}' if gaps else ''))


# ----------------------------------------------------------------------------------------------------------------- self-test

def selftest(metrics, places):
    src = {'demo-2000': {}}
    good = 'china-001,city_population,group,{p},X,1300,,400,500,700,thousand,demo-2000,p. 1,estimate,C,city,'.format(p='hangzhou')
    price = 'china-002,grain_price,group,hangzhou,X,1350,1360,1,2,3,g Ag/hl,demo-2000,p. 2,record,B,abs:g Ag/hl rice,'
    share = 'china-003,silver_output,group,yunnan,X,1350,1360,1,2,3,%,demo-2000,p. 2,record,B,share:china-proper,'

    def errors(*lines, name='china.csv'):
        rep = Report()
        check_rows(name, '\n'.join([','.join(COLUMNS), *lines]), metrics, places, src, {'ids': {}, 'rows': {}}, rep)
        return rep.errors
    assert not errors(good, price, share), errors(good, price, share)
    bad = [('low <= best', good.replace('400,500', '600,500')), ('unknown metric', good.replace('city_population', 'cities')),
           ('not in places', good.replace('hangzhou', 'atlantis')), ('unknown source', good.replace('demo-2000', 'nobody-1')),
           ('unit must be', good.replace('thousand', 'people')), ('wrong unit', good.replace('400,500,700', '400000,500000,700000')),
           ('need a range', good.replace('400,500,700', '500,500,500')), ('year outside', good.replace('1300', '130')),
           ('id must be', good.replace('china-001', 'india-001')), ('basis must start', price.replace('abs:', '')),
           ('start of the basis', price.replace('3,g Ag/hl', '3,g Au/hl')), ('does not name a place', share.replace('share:china-proper', 'share:x')),
           ('single cities', good.replace('hangzhou', 'japan')), ('method', good.replace('estimate', 'guess')),
           ('must be numbers', good.replace('700', '7oo')), ('locator is empty', good.replace('p. 1', '')),
           ('wrong number of columns', good + ',more')]
    for want, line in bad:
        e = errors(line)
        assert any(want in x for x in e), (want, e)
    assert any('same metric' in x for x in errors(good, good.replace('001', '009')))
    assert any('id used before' in x for x in errors(good, price.replace('002', '001')))
    for text in ('__import__("os")', 'a.b', 'slot("x", 1)', 'a ** 2', '[a]'):
        try:
            parse_expr(text)
        except (ValueError, SyntaxError):
            continue
        raise AssertionError(text)
    print(f'selftest ok: {len(bad) + 2} kinds of mistakes found, good rows accepted')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('files', nargs='*')
    ap.add_argument('--coverage', action='store_true')
    ap.add_argument('--map')
    ap.add_argument('--sim')
    ap.add_argument('--tables')
    ap.add_argument('--out')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    rep = Report()
    metrics = check_metrics(read_json(REAL / 'metrics.json', rep) or {}, rep)
    places = check_places(read_json(REAL / 'places.json', rep) or {}, rep)
    static = json.loads(pathlib.Path(a.map).read_text(encoding='utf-8')) if a.map else None
    if static:
        check_map(places, static, rep)
    if a.selftest:
        selftest(metrics, places)
    if a.sim or a.tables:
        if not a.out or a.sim and not static:
            ap.error('--sim needs --map and --out, --tables needs --out')
        if a.sim:
            rows = sim_values(a.sim, metrics, places, static)
            write_csv(a.out, ['metric', 'place', 'sim'], [[m, p, f'{v:.6g}'] for m, p, v in rows])
        else:
            write_csv(a.out, *tables_rows(a.tables, places))
    sources = load_sources(rep)
    files = [pathlib.Path(f) if f.endswith('.csv') else REAL / 'data' / f'{f}.csv' for f in a.files] or sorted((REAL / 'data').glob('*.csv'))
    seen, rows = {'ids': {}, 'rows': {}}, []
    for f in files:
        try:
            rows += check_rows(f.name, f.read_text(encoding='utf-8'), metrics, places, sources, seen, rep, static)
        except (OSError, UnicodeDecodeError) as e:
            rep.error(f.name, str(e))
    alone = lonely(rows, metrics)
    used = {r['source'] for r in rows}
    if a.coverage:
        coverage(rows, places)
        for (metric, source, basis), n in alone:
            print(f'cannot be scored: {metric} / {source} / {basis}: {n} of the 3 places a relation needs')
    elif alone:
        print(f'{len(alone)} kinds of numbers (prices, output) exist for fewer than three places: shown, not scored (--coverage lists them)')
    for x in rep.warnings:
        print('warning:', x)
    for x in rep.errors:
        print('ERROR:', x)
    print(f'{len(metrics)} metrics, {len(places)} places, {len(sources)} sources ({len(used & set(sources))} used), {len(files)} files, '
          f'{len(rows)} rows: {len(rep.errors)} errors, {len(rep.warnings)} warnings')
    return 1 if rep.errors else 0


if __name__ == '__main__':
    sys.exit(main())
