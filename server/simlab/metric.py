"""One number out of a finished run, written as a small formula. The same text works in queries, comparisons and `optimize`.

  world("Total Wealth")                         last value of a world value of MEIOU's own log; world("...", at=100) after iteration 100
  sum("NM_Total", place="Tibet")                provinces added up. place = a name of any kind; or area, region, superregion, continent, trade_node, owner, province
  mean("TN_ProvPrc1", superregion="France")     mean, weighted the way the key wants it (aggregate.py); median, smallest, largest
  growth("SF_Wealth", since=100)                change of the sum from iteration 100 to the last one: 0 = as much as before, 0.05 = 5 % more.
                                                since=-50: over the last 50. growth(world="Total Wealth", since=-50) for world values
  country("TaxD_Total", "FRA")                  a country's value
  numbers, + - * /, brackets, abs(x)

Names are ids or names of /static ("France" or "france_superregion"). A place with no value gives an error, never a silent 0. The text comes from
strangers: it is parsed into a tree of the few things above, and nothing is ever executed."""
import ast, difflib, math, operator

import numpy as np

from .aggregate import Chooser
from .errors import Fail
from .rundata import GROUPS

PLACES = ('place', *GROUPS, 'owner', 'province')
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
OVER = ('sum', 'mean', 'median', 'smallest', 'largest')
HINT = 'for example: sum("NM_Total", place="Tibet") / sum("NM_Total"), mean("NM_FillLifeC"), growth(world="Total Wealth", since=-50)'


def bad(text):
    return Fail(422, f'this metric cannot be read: {text}'[:300], HINT)


def similar(name, names):
    """names that look like a wrong one, as a hint"""
    low = {n.lower(): n for n in names}
    near = [low[x] for x in difflib.get_close_matches(name.lower(), low, 4, 0.6)] or [n for n in names if name.lower() in n.lower()][:4]
    return 'similar: ' + ', '.join(near) if near else 'GET /api/search finds the names'


def parse(text):
    """checked syntax tree of a metric"""
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        raise bad('it must be text of 1 to 500 characters')
    try:
        tree = ast.parse(text.strip(), mode='eval').body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise bad('there is a mistake in the brackets, quotes or operators') from None
    count = 0

    def look(n, depth):
        nonlocal count
        count += 1
        if count > 60 or depth > 20:
            raise bad('it is too long')
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            look(n.left, depth + 1)
            look(n.right, depth + 1)
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            look(n.operand, depth + 1)
        elif isinstance(n, ast.Constant) and type(n.value) in (int, float):
            if not abs(n.value) < 1e12:
                raise bad('a number is too large')
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            call(n, look, depth)
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            raise bad(f'"{n.value[:40]}" alone says nothing; write world("{n.value[:40]}") or sum("{n.value[:40]}")')
        else:
            raise bad(f'{ast.unparse(n)[:60]} is not known here')

    def call(n, look, depth):
        name, pos, named = n.func.id, n.args, {k.arg: k.value for k in n.keywords}
        words = [a.value for a in pos if isinstance(a, ast.Constant) and isinstance(a.value, str)]
        if name == 'abs' and len(pos) == 1 and not named:
            return look(pos[0], depth + 1)
        allowed = {'world': ('at',), 'country': (), 'growth': ('since', 'world', *PLACES), **{f: ('at', *PLACES) for f in OVER}}.get(name)
        if allowed is None:
            raise bad(f'there is no function {name[:40]}')
        want = 2 if name == 'country' else 0 if name == 'growth' and 'world' in named else 1
        if len(pos) != want or len(words) != want:
            raise bad(f'{name}() takes {want} name{"s" * (want != 1)} in quotes')
        for k, v in named.items():
            if k not in allowed:
                raise bad(f'{name}() has no {str(k)[:40]}=, only {", ".join(allowed) or "names"}')
            v = v.operand if isinstance(v, ast.UnaryOp) and isinstance(v.op, ast.USub) else v
            if not isinstance(v, ast.Constant) or type(v.value) not in ((int,) if k in ('at', 'since') else (int, str) if k == 'province' else (str,)):
                raise bad(f'{k}= needs {"a whole number" if k in ("at", "since") else "a name in quotes"}')
        if name == 'growth' and 'since' not in named:
            raise bad('growth() needs since=, the iteration to compare with')
        if name == 'growth' and 'world' in named and set(named) - {'world', 'since'}:
            raise bad('a world value has no places')
    try:
        look(tree, 0)
    except RecursionError:                                  # in the text of the message
        raise bad('it is too long') from None
    return tree


class Places:
    """which provinces a place means; static = the map data of the version, or a function that gets it"""

    def __init__(self, static, ids):
        self.get, self.ids, self.st = static, np.asarray(ids), None

    def static(self):
        self.st = self.st or (self.get() if callable(self.get) else self.get)
        return self.st

    def row(self, kind, name):
        """id of a group by id or name"""
        g = self.static().get('groups', {}).get(kind, {})
        low = name.lower()
        hit = [k for k, v in g.items() if low == k.lower()] or [k for k, v in g.items() if low == str(v.get('name', '')).lower()]
        if not hit:
            if other := [k for k in GROUPS if k != kind and self.has(k, name)]:
                raise Fail(422, f'there is no {kind.replace("_", " ")} "{name[:60]}"', 'a place of that name is a ' + ' and a '.join(o.replace('_', ' ') for o in other))
            raise Fail(422, f'there is no {kind.replace("_", " ")} "{name[:60]}"', similar(name, [*g, *(str(v.get('name', '')) for v in g.values())]))
        return hit[0]

    def has(self, kind, name):
        """ids of the groups of a kind that are called so"""
        return [k for k, v in self.static().get('groups', {}).get(kind, {}).items() if name.lower() in (k.lower(), str(v.get('name', '')).lower())]

    def anywhere(self, name):
        """provinces of a place of any kind; an error when the name means different things"""
        found = {}
        for kind in GROUPS:
            if kind == 'trade_node' and found:                      # "France" is the country's land, not the trade node of that name
                break
            for k in self.has(kind, name):
                found.setdefault(frozenset(self.static()['groups'][kind][k].get('members', ())), kind)
        if not found:
            groups = self.static().get('groups', {})
            if tags := [x['tag'] for x in self.static().get('countries', ()) if x.get('provinces') and name.lower() in (str(x.get('name', '')).lower(), x['tag'].lower())]:
                raise Fail(422, f'"{name[:60]}" is a country, no part of the map', f'its provinces at the start: owner:{tags[0]}, or in a formula owner="{tags[0]}"')
            raise Fail(422, f'there is no place "{name[:60]}"', similar(name, [str(v.get('name', '')) for k in GROUPS for v in groups.get(k, {}).values()]))
        if len(found) > 1:
            raise Fail(422, f'"{name[:60]}" is a {" and a ".join(x.replace("_", " ") for x in found.values())}', f'say which: {next(iter(found.values()))}:{name[:60]}, or in a formula {next(iter(found.values()))}="{name[:60]}"')
        return next(iter(found))

    def mask(self, where):
        """[bool per province] of {kind: name}, all of them at once"""
        ok = np.ones(len(self.ids), bool)
        for kind, name in where.items():
            if kind == 'place':
                want = self.anywhere(name)
            elif kind == 'province':
                rows = self.static().get('provinces', []) if isinstance(name, str) and not name.isdigit() else []
                want = {p['id'] for p in rows if str(p.get('name', '')).lower() == name.lower()} if rows else {int(name)} if str(name).isdigit() else set()
                if not want & set(self.ids.tolist()):
                    raise Fail(422, f'there is no province "{str(name)[:60]}"', similar(str(name), [str(p.get('name', '')) for p in rows]) if rows else None)
            elif kind == 'owner':
                st = self.static()
                tags = {x['tag'] for x in st.get('countries', ()) if name.lower() in (x['tag'].lower(), str(x.get('name', '')).lower())}
                want = {p['id'] for p in st.get('provinces', ()) if p.get('owner') in tags}
                if not want:
                    raise Fail(422, f'nobody called "{name[:60]}" owns a province at the start', similar(name, [x['name'] for x in st.get('countries', ()) if x.get('name')]))
            else:
                want = set(self.static()['groups'][kind][self.row(kind, name)].get('members', ()))
            ok &= np.isin(self.ids, list(want))
        return ok


def value(tree, data, static, known=()):
    """the number for one run (RunData). known = key names of the version"""
    places = Places(static, data.ids['province'])
    agg = Chooser(None, set(known) or None)

    def world(name, at=None):
        iters, all_ = data.world()
        if name not in all_:
            raise Fail(422, f'there is no world value "{name[:80]}"', similar(name, list(all_)))
        if at is None or at in iters:
            v = all_[name][-1 if at is None else iters.index(at)]
            if v is None:
                raise Fail(422, f'"{name}" has no value')
            return v
        raise Fail(422, f'iteration {at} is not there', f'this run has 1 to {iters[-1]}' if iters else None)

    def column(key, at):
        """province values, 0 where nothing is set (as in the game)"""
        have = data.index['final'].get('province', {}).get('keys', ()) if at is None else data.recorded('province')['keys']
        if at is None and key not in have and key not in known:
            raise Fail(422, f'there is no key "{key[:80]}"', similar(key, list(known) or list(have)))
        if at is not None and key not in have:
            raise Fail(422, f'"{key[:80]}" was not recorded over time', f'start the run with it in record.keys (command line: --record {key[:80]})')
        return np.nan_to_num((data.final('province', [key], known) if at is None else data.at('province', [key], at))[0])

    def over(f, key, at=None, **where):
        v, ok = column(key, at), places.mask(where)
        if f == 'sum':
            return float(v[ok].sum())

        def load(k):
            try:
                return column(k, at)
            except Fail:
                return None
        how, w, only = agg.weights(key, load)
        if how == 'none':
            raise Fail(422, f'"{key}" is an identifier or a choice, it has no {f}')
        if how == 'sum':                                    # mean of an amount: per province that has people
            w = (np.nan_to_num(load('Class_Total')) > 0) * 1.0 if load('Class_Total') is not None else np.ones(len(v))
        w = np.ones(len(v)) if w is None else np.where(w > 0, w, 0.0)
        w = np.where(ok & (only >= 1 if only is not None else True), w, 0.0)
        if not w.any():
            raise Fail(422, f'no province there has a value for "{key}"')
        if f == 'mean':
            return float((v * w).sum() / w.sum())
        v = v[w > 0]
        return float({'median': np.median, 'smallest': np.min, 'largest': np.max}[f](v))

    def growth(key=None, since=0, world_=None, **where):
        iters = data.world()[0] if world_ else data.recorded('province')['iters']
        if not iters:
            raise Fail(422, 'this run recorded no provinces over time', 'start it with record.province_every')
        at = iters[-1] + since if since < 0 else since
        if at not in iters:
            near = min(iters, key=lambda i: abs(i - at))
            raise Fail(422, f'iteration {at} was not recorded', f'the nearest one is {near}; recorded: {iters[0]} to {iters[-1]}, {len(iters)} of them')
        a, b = (world(world_, i) for i in (at, iters[-1])) if world_ else (over('sum', key, i, **where) for i in (at, iters[-1]))
        if not a:
            raise Fail(422, 'the value to compare with is 0, so there is no growth')
        return b / a - 1

    def ev(n):
        if isinstance(n, ast.Constant):
            return float(n.value)
        if isinstance(n, ast.UnaryOp):
            return -ev(n.operand) if isinstance(n.op, ast.USub) else ev(n.operand)
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Div) and not b:
                raise Fail(422, 'the metric divides by 0')
            return OPS[type(n.op)](a, b)
        name, words = n.func.id, [a.value for a in n.args if isinstance(a, ast.Constant)]
        named = {k.arg: ast.literal_eval(k.value) for k in n.keywords}
        if name == 'abs':
            return abs(ev(n.args[0]))
        if name == 'world':
            return world(*words, **named)
        if name == 'growth':
            return growth(*words, world_=named.pop('world', None), **named)
        if name == 'country':
            tags = data.ids['country']
            tag = words[1].upper()
            if tag not in tags:
                raise Fail(422, f'there is no country "{words[1][:40]}"', 'use its tag, for example FRA')
            return float(np.nan_to_num(data.final('country', words[:1], known)[0])[tags.index(tag)])
        return over(name, *words, **named)
    x = ev(tree)
    if not math.isfinite(x):
        raise Fail(422, 'the metric has no finite value for this run')
    return x
