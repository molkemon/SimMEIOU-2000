#!/usr/bin/env python3
"""Evaluates MEIOU's sim log (knobs/logged.json), graphs (graphs.json) and sanity checks (checks.json).

    simcheck.py REF [REF ...]     last point of every logged name and the checks, from the POP_Init files committed at REF
                                  (values after "Finalise", see docs/recon/E-graphs.md for what that changes)
    --log game.log                read the series from a game.log / Sim Lab log instead (all iterations)
    --names / --graphs            print the logged values / the graphs' last points instead of the checks
    --reference [REF ...]         write knobs/reference.json from these sims (default: the healthy ones since June 2026)
    --compare                     compare with the totals the logging country AAA kept in the same files

As a module (server side): checks(series, world) with series = {logged name: [value per iteration]}, graph(g, series),
names_of(world) = one point of every logged name from province data. world is optional (checks marked "prov" need it).
Numbers are computed in EU4 fixed point (int64 thousandths, multiplication and division truncated toward zero)."""
import argparse, ast, json, os, re, sys

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'tools'))
KNOBS = os.path.join(HERE, 'knobs')


def load_json(name):
    with open(os.path.join(KNOBS, name), encoding='utf-8') as f:
        return json.load(f)


# ---- fixed point
def tdiv(a, b):
    """integer division truncated toward zero, x/0 = 0"""
    a, b = np.asarray(a, np.int64), np.asarray(b, np.int64)
    d = np.where(b == 0, 1, b)
    q = np.abs(a) // np.abs(d)
    return np.where(b == 0, 0, np.where((a < 0) != (d < 0), -q, q))


def fx(v):
    return int(round(v * 1000))


class World:
    """province columns: get(key) -> int64 thousandths; ids, valid (isValidProv), and the map groups for conditions"""
    def __init__(self, get, ids, valid, groups):
        self.get, self.ids, self.valid, self.groups = get, np.asarray(ids), valid, groups
        self.row = {int(i): n for n, i in enumerate(self.ids)}
        self._c = {}

    def key(self, k):
        if k not in self._c:
            self._c[k] = np.asarray(self.get(k), np.int64)
        return self._c[k]

    def cond(self, c):
        if c[0] == 'is':
            if c[1] == 'province_id':
                return self.ids == int(c[2])
            return np.isin(self.ids, list(self.groups[c[1]].get(c[2], ())))
        if c[0] == 'not':
            return ~self.cond(c[1])
        f = np.logical_and if c[0] == 'and' else np.logical_or
        return f.reduce([self.cond(x) for x in c[1:]])

    def ev(self, e, inner=False):
        k = e[0]
        if k == 'num':
            return fx(e[1])
        if k == 'key':
            return self.key(e[1])
        if k == 'ckey':
            return 0
        if k == '+':
            return sum(self.ev(x) for x in e[1:])
        if k == '-':
            return self.ev(e[1]) - self.ev(e[2])
        if k == '*':
            return tdiv(self.ev(e[1]) * self.ev(e[2]), 1000)
        if k == '/':
            return tdiv(self.ev(e[1]) * 1000, self.ev(e[2]))
        if k == 'when':
            return np.where(self.cond(e[1]), self.ev(e[2]), 0)
        if k == 'sum':
            return int((np.broadcast_to(self.ev(e[1]), self.ids.shape) * self.valid).sum())
        if k == 'at':
            v = self.ev(e[2])
            return int(np.broadcast_to(v, self.ids.shape)[self.row[e[1]]]) if e[1] in self.row else 0
        if k == 'last':
            return 0
        raise ValueError(e)


def map_groups(tree):
    """{continent|superregion|region|area: {name: [province ids]}} and the owned provinces at the start"""
    import pdxraw
    nums = lambda n: [int(x.key) for x in n.kids if x.key.isdigit()]
    f = lambda rel: pdxraw.parse(tree.read(rel))
    g = {'continent': {n.key: nums(n) for n in f('map/continent.txt') if n.kids},
         'area': {n.key: nums(n) for n in f('map/area.txt') if n.kids}, 'region': {}, 'superregion': {}}
    for n in f('map/region.txt'):
        a = n.child('areas') if n.kids else None
        if a is not None:
            g['region'][n.key] = [p for x in a.kids for p in g['area'].get(x.key, ())]
    for n in f('map/superregion.txt'):
        if n.kids:
            g['superregion'][n.key] = [p for x in n.kids for p in g['region'].get(x.key, ())]
    return g


def owned(ref):
    """ids of the provinces with an owner at the start (history files, dated blocks up to START)"""
    import subprocess, tarfile, io, pdxraw, srctree
    t = subprocess.run(['git', '-C', srctree.REPO, 'archive', ref, srctree.PRE + 'history/provinces'], capture_output=True, check=True).stdout
    out = set()
    for m in tarfile.open(fileobj=io.BytesIO(t)):
        i = re.match(r'\d+', os.path.basename(m.name))
        if not i or not m.isfile():
            continue
        tx = tarfile_read(t, m)
        if 'owner' not in tx:
            continue
        nodes, dated = pdxraw.parse(tx), []
        own = next((n.val for n in nodes if n.key == 'owner'), None)
        for n in nodes:
            d = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)', n.key)
            if d and n.kids and n.child('owner') is not None and tuple(map(int, d.groups())) <= START:
                dated.append((tuple(map(int, d.groups())), n.child('owner').val))
        if dated:
            own = max(dated, key=lambda x: x[0])[1]
        if own and own not in ('XXX', '---'):
            out.add(int(i[0]))
    return out


START = (1356, 12, 31)


def tarfile_read(raw, m):
    return raw[m.offset_data:m.offset_data + m.size].decode('latin-1')


def popinit_world(ref, groups=None):
    """World from the POP_Init files at a ref"""
    import popinit, srctree
    p = popinit.load(ref)
    groups = groups or map_groups(srctree.Tree(ref=ref))
    ids = p.prov.ids
    w = World(lambda k: p.get('prov', k), ids, None, groups)
    w.valid = np.isin(ids, list(owned(ref))) & (ids != 5154)
    w.country = {str(k): int(v) for k, v in zip(p.ctry.keys, p.ctry.val[list(p.ctry.ids).index('AAA')])}
    return w


def names_of(world, logged=None):
    logged = logged or load_json('logged.json')
    return {n: world.ev(d['ast']) / 1000 for n, d in logged['names'].items()}


# ---- series
def read_log(path, logged=None):
    """{name: [values]} from a game.log; every line "[..]: Name: value", icon spacers removed"""
    logged = logged or load_json('logged.json')
    names, out = set(logged['names']), {}
    with open(path, encoding='cp1252', errors='replace') as f:
        for line in f:
            line = line.rstrip()
            i = line.rfind(':')
            head = line[:i].rstrip()
            name = head if head in names else next((head[j:] for j in (m.end() for m in re.finditer(r': ?', head)) if head[j:] in names), None)
            if name:
                try:
                    out.setdefault(name, []).append(float(line[i + 1:].split('£')[-1].strip() or 0))
                except ValueError:
                    pass
    return out


def expr(e, series):
    """graph expression -> array over the iterations (nan where undefined)"""
    k = e[0]
    if k == 'num':
        return e[1]
    if k == 'log':
        return np.asarray(series[e[1]], float)
    if k == 'prev':
        v = np.asarray(series[e[1]], float)
        return np.concatenate([[np.nan], v[:-1]])
    a, b = expr(e[1], series), expr(e[2], series)
    if k == '+':
        return a + b
    if k == '-':
        return a - b
    if k == '*':
        return a * b
    with np.errstate(divide='ignore', invalid='ignore'):
        r = np.true_divide(a, b)
    return np.where(np.isfinite(r), r, np.nan)


def graph(g, series):
    """[{name, colour, style, values}] of one catalogue entry; series that were not logged are left out"""
    out = []
    for s in g['series']:
        try:
            v = expr(s['ast'], series)
        except KeyError:
            continue
        out.append({'name': s['name'], 'color': s['color'], 'style': s['style'], 'values': [None if x != x else round(float(x), 5) for x in v]})
    return out


# ---- checks
class Ctx:
    """functions a check expression may use. n counts iterations back from the end; None = cannot be judged"""
    def __init__(self, series, world=None):
        self.s, self.w = series, world

    def _v(self, name, need=1):
        v = self.s.get(name)
        if v is None or len(v) < need:
            raise NotEnough(f'"{name}" has {0 if v is None else len(v)} of {need} iterations')
        return np.asarray(v, float)

    def last(self, name):
        return float(self._v(name)[-1])

    def mean(self, name, n):
        return float(self._v(name, n)[-n:].mean())

    def change(self, name, n):
        """relative change over the last n iterations"""
        v = self._v(name, n + 1)
        return float(v[-1] / v[-1 - n] - 1) if v[-1 - n] else 0.0

    def wobble(self, name, n):
        """largest step between two iterations in the last n, relative to the mean"""
        v = self._v(name, n + 1)[-n - 1:]
        m = abs(v.mean())
        return float(np.abs(np.diff(v)).max() / m) if m else 0.0

    def total(self, *names):
        return sum(self.last(n) for n in names)

    def _p(self):
        if self.w is None:
            raise NotEnough('needs province data')
        return self.w

    def psum(self, key):
        w = self._p()
        return float(w.key(key)[w.valid].sum() / 1000)

    def pshare(self, key, op, value, weight=None):
        """share of the provinces (weighted) where key op value"""
        w = self._p()
        v, t = w.key(key)[w.valid] / 1000, w.key(weight)[w.valid] / 1000 if weight else np.ones(int(w.valid.sum()))
        m = {'<': v < value, '>': v > value, '==': v == value}[op]
        return float(t[m].sum() / t.sum()) if t.sum() else 0.0

    def pquant(self, key, q, weight=None):
        w = self._p()
        v = w.key(key)[w.valid] / 1000
        t = w.key(weight)[w.valid] / 1000 if weight else np.ones(len(v))
        v, t = v[t > 0], t[t > 0]
        o = np.argsort(v)
        c = np.cumsum(t[o])
        return float(v[o][min(np.searchsorted(c, q * c[-1]), len(v) - 1)])

    def pmax(self, key):
        w = self._p()
        return float(w.key(key)[w.valid].max() / 1000)

    def pnegative(self, *keys):
        """number of provinces with a negative value in any of the keys"""
        w = self._p()
        return float(np.logical_or.reduce([w.key(k)[w.valid] < 0 for k in keys]).sum())


class NotEnough(Exception):
    pass


FUNCS = ('last', 'mean', 'change', 'wobble', 'total', 'psum', 'pshare', 'pquant', 'pmax', 'pnegative')
PURE = {'abs': abs, 'max': max, 'min': min}


def calc(src, ctx):
    """evaluates a check expression: numbers, strings, + - * /, and the functions of Ctx only"""
    def go(n):
        if isinstance(n, ast.Expression):
            return go(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, str)):
            return n.value
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -go(n.operand)
        if isinstance(n, ast.BinOp):
            a, b = go(n.left), go(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div):
                if not b:
                    raise NotEnough('divides by 0')
                return a / b
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not any(k.arg != 'weight' for k in n.keywords):
            f = PURE.get(n.func.id) or (getattr(ctx, n.func.id) if n.func.id in FUNCS else None)
            if f:
                return f(*[go(x) for x in n.args], **{k.arg: go(k.value) for k in n.keywords})
        raise ValueError('not allowed in a check: ' + ast.dump(n)[:80])
    return go(ast.parse(src, mode='eval'))


def inside(v, r):
    return r is None or ((r[0] is None or v >= r[0]) and (r[1] is None or v <= r[1]))


def reference(refs, left_out):
    """[min, median, max] of every logged name over committed sims: the band "normal" of a graph's end point"""
    logged = load_json('logged.json')
    v = [names_of(popinit_world(r), logged) for r in refs]
    return {'about': 'Last point of each logged name over the healthy committed sims: [min, median, max]. Values after Finalise.', 'sims': refs, 'left_out': left_out,
            'names': {n: [round(float(f([x[n] for x in v])), 3) for f in (np.min, np.median, np.max)] for n in logged['names'] if n != 'Current Iteration'}}


HEALTHY = ('8733bdc2d b0612d745 a6f39c809 58d2163e7 1dbd1520d 957699ba8 067d5d1e1 4545b74db 2c42b6ff6 61aca7fda 489900775 405d2ebdd a478eb947 4dd16aba6 cdaaba517 '
           '86123c892 4e44be15d e8bb039d8 296a610e9 df78512ab a251532e4 2d0b8b7ff 6bb495464 d47c39ef4 5d0c65be2 0e3c3aa4d').split()
LEFT_OUT = {'72c959ccb': 'inflated: state infrastructure spending ran away', '4be31cf08': 'inflated: the same', 'ae15cecaf': 'inflated: wealth leak, fixed by 3e6a8ce52',
            '7eebc8bbb': 'only 50 iterations', '35caf77e2': 'only 50 iterations'}


def checks(series, world=None, table=None):
    """[{id, label, group, status: ok|warn|bad|na, value, expected, detail, why}]"""
    out, ctx = [], Ctx(series, world)
    for c in (table or load_json('checks.json'))['checks']:
        r = {'id': c['id'], 'label': c['label'], 'group': c['group'], 'why': c['why'], 'unit': c.get('unit', ''), 'expected': c['ok'], 'warn': c['warn']}
        try:
            v = calc(c['expr'], ctx)
            r['value'] = round(v, 5)
            r['status'] = 'ok' if inside(v, c['ok']) else 'warn' if inside(v, c['warn']) else 'bad'
        except NotEnough as e:
            r.update(value=None, status='na', detail=str(e))
        out.append(r)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('refs', nargs='*')
    ap.add_argument('--log')
    for x in ('names', 'graphs', 'compare', 'reference'):
        ap.add_argument('--' + x, action='store_true')
    a = ap.parse_args()
    if a.reference:
        with open(os.path.join(KNOBS, 'reference.json'), 'w', encoding='utf-8') as f:
            d = reference(a.refs or HEALTHY, LEFT_OUT)
            rows = ',\n'.join('  ' + json.dumps(n, ensure_ascii=False) + ': ' + json.dumps(v) for n, v in d.pop('names').items())
            f.write(json.dumps(d, indent=1)[:-2] + ',\n "names": {\n' + rows + '\n }\n}\n')
        return
    logged = load_json('logged.json')
    cols = []
    if a.log:
        cols.append(('log', read_log(a.log, logged), None))
    for r in a.refs:
        w = popinit_world(r)
        cols.append((r[:12], {k: [v] for k, v in names_of(w, logged).items()}, w))
    if not cols:
        ap.error('give a ref or --log')
    if a.compare:
        for r, s, w in cols:
            print(f'{r}: name, computed from the provinces, kept by AAA')
            for n, d in logged['names'].items():
                k = w.country.get(d['var'])
                if k:
                    v = s[n][-1]
                    print(f'  {n:32} {v:12.3f} {k / 1000:12.3f} {(v * 1000 / k - 1) * 100:+8.3f} %')
    elif a.names:
        for n in logged['names']:
            print(f'{n:34}' + ''.join(f'{s.get(n, [float("nan")])[-1]:13.3f}' for _r, s, _w in cols))
    elif a.graphs:
        for g in load_json('graphs.json')['graphs']:
            print(f"\n{g['title']} ({g['id']})")
            rows = [{x['name']: x['values'][-1] for x in graph(g, s)} for _r, s, _w in cols]
            for x in g['series']:
                print(f"  {x['name']:32}" + ''.join(f"{r.get(x['name']) if r.get(x['name']) is not None else float('nan'):13.4f}" for r in rows))
    else:
        res = [checks(s, w) for _r, s, w in cols]
        print(' ' * 58 + ''.join(f'{r:>16}' for r, _s, _w in cols))
        for i, c in enumerate(res[0]):
            print(f"{c['label'][:44]:45}{str(c['expected']):>13}" + ''.join(f"{'-' if x[i]['value'] is None else format(x[i]['value'], '.4g'):>11} {x[i]['status']:4}" for x in res))


if __name__ == '__main__':
    main()
