"""Read access to finished runs (one compact file of compressed columns, ENGINE-PROTOCOL.md) and to the world values of
running ones, which exist in memory only. Values leave here as float64 with NaN = not set."""
import json, struct, zlib
from collections.abc import Mapping
from pathlib import Path

import numpy as np

from .errors import Fail

DTYPE = {'i32': '<i4', 'i64': '<i8', 'f32': '<f4', 'f64': '<f8'}
GROUPS = ('area', 'region', 'superregion', 'continent', 'trade_node')
FOLDS = (*GROUPS, 'owner', 'everything')            # what provinces are combined to: map groups, the land of every country at the start, the world
DUMMY = 5154                                        # a helper province on the edge of the map
SCOPES = ('province', 'country', 'world')
MAX_POINTS = 4_000_000


class Grouping:
    """map groups of a tree as columns: group row of every province, or -1"""

    def __init__(self, static, scope, ids):
        if scope == 'everything':
            self.ids, self.names, row = ['world'], ['World'], dict.fromkeys((i for i in ids if i != DUMMY), 0)
        elif scope == 'owner':
            land = {p['id']: p['owner'] for p in static.get('provinces', ()) if p.get('owner') and p['id'] != DUMMY}
            names = {x['tag']: x.get('name') or x['tag'] for x in static.get('countries', ())}
            self.ids = [t for t in names if t in set(land.values())]
            self.names, at = [names[t] for t in self.ids], {t: n for n, t in enumerate(self.ids)}
            row = {p: at[t] for p, t in land.items() if t in at}
        else:
            g = static.get('groups', {}).get(scope, {})
            self.ids = [k for k, v in g.items() if not v.get('sea')]
            self.names = [g[k].get('name', k) for k in self.ids]
            row = {p: n for n, k in enumerate(self.ids) for p in g[k].get('members', ())}
        self.of = np.array([row.get(i, -1) for i in ids], np.int64)

    def fold(self, values, how='sum', weight=None, only=None):
        """[..., province] -> [..., group]: sum, mean, median or max over the provinces that have a value. weight: the mean is weighted by it, and
        "not set" counts as 0 (as in the game) where there is weight. only: provinces count where this is at least 1"""
        if how == 'none':
            return np.full((*values.shape[:-1], len(self.ids)), np.nan)
        if weight is not None:
            weight = np.where(np.nan_to_num(weight) > 0, weight, 0.0)
            if only is not None:
                weight = np.where(np.nan_to_num(only) >= 1, weight, 0.0)
            below, none = self.fold(weight), np.isnan(self.fold(np.where(weight > 0, values, np.nan)))
            with np.errstate(invalid='ignore', divide='ignore'):
                return np.where(none, np.nan, self.fold(np.nan_to_num(values) * weight) / below)
        ok = (self.of >= 0) & ~np.isnan(values)
        flat, mask = values.reshape(-1, values.shape[-1]), ok.reshape(-1, values.shape[-1])
        out = np.full((len(flat), len(self.ids)), np.nan)
        for r in range(len(flat)):
            of = self.of[mask[r]]
            if how in ('median', 'max'):
                for k, v in enumerate(np.split(flat[r][mask[r]][np.argsort(of, kind='stable')], np.cumsum(np.bincount(of, minlength=len(self.ids)))[:-1])):
                    out[r, k] = (np.median(v) if how == 'median' else v.max()) if len(v) else np.nan
                continue
            n = np.bincount(of, minlength=len(self.ids))
            s = np.bincount(of, flat[r][mask[r]], minlength=len(self.ids))
            with np.errstate(invalid='ignore', divide='ignore'):
                out[r] = np.where(n > 0, s / n if how == 'mean' else s, np.nan)
        return out.reshape(*values.shape[:-1], len(self.ids))


class RunData:
    def __init__(self, folder, seed=None):
        self.dir, self.seed = Path(folder), seed
        try:
            self.index = json.loads((self.dir / 'index.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise Fail(409, 'this run has no results yet') from None
        self.ids, self.done = self.index['ids'], True

    def raw(self, info, n, count):
        """the numbers of the n-th key as stored: whole numbers are thousandths, their smallest value = not set"""
        at, size, kind = info['cols'][n]
        dtype = np.dtype(DTYPE[kind.removesuffix('z')])
        with open(self.dir / 'data.bin', 'rb') as f:
            f.seek(at)
            data = f.read(size)
        if len(data) != size:
            raise ValueError('data.bin is too short')
        if kind.endswith('z'):
            z = zlib.decompressobj()
            data = z.decompress(data, count * dtype.itemsize + 1)
        return np.frombuffer(data, dtype, count)

    def column(self, info, n, *shape):
        a = self.raw(info, n, int(np.prod(shape)))
        if a.dtype.kind == 'i':
            a = np.where(a == np.iinfo(a.dtype).min, np.nan, a / 1000)
        return a.astype(np.float64).reshape(shape)

    def check(self):
        """raises when the file does not hold what the index promises"""
        size = (self.dir / 'data.bin').stat().st_size
        for part in ('final', 'series'):
            for scope, info in self.index[part].items():
                if len(info['cols']) != len(info['keys']) or any(at < 0 or n < 0 or at + n > size for at, n, _ in info['cols']):
                    raise ValueError(f'{part} {scope}')
                if info['keys']:
                    self.frames(scope, [0]) if part == 'series' else self.column(info, 0, len(self.ids[scope]))

    def recorded(self, scope):
        return self.index['series'].get(scope) or {'keys': [], 'iters': [], 'cols': []}

    def frames(self, scope, cols):
        """[key][iteration] or [key][iteration][row] of recorded keys"""
        info = self.recorded(scope)
        shape = (len(info['iters']),) if scope == 'world' else (len(info['iters']), len(self.ids[scope]))
        return np.stack([self.column(info, c, *shape) for c in cols]) if cols else np.empty((0, *shape))

    def overview(self):
        series = {s: {k: self.recorded(s)[k] for k in ('iters', 'keys')} for s in SCOPES}
        last = series['world']['iters'][-1:] if self.done else []
        return {'iters': sorted({*series['province']['iters'], *last}),                 # iterations the tables can show
                'keys': {s: (self.index['final'].get(s) or series[s])['keys'] for s in SCOPES},
                'series': series, 'ids': self.ids, 'engine': self.index.get('engine'), 'final': self.done, 'warnings': self.warnings()}

    def warnings(self):
        """what the engine noticed in the script while it ran: endless loops, statements it skipped (server/ENGINE-PROTOCOL.md)"""
        return [w for w in self.index.get('warnings') or [] if isinstance(w, dict)]

    def script_check(self):
        """the same as a row of the checks; always there, so that the members of an ensemble have the same rows"""
        loops = [w for w in self.warnings() if w.get('kind') == 'endless_loop']
        said = [f"{w.get('def') or 'while'} ({w.get('file')} line {w.get('line')}): {w.get('count')} times, first "
                + ('before iteration 1' if not w.get('iter') else f"in iteration {w['iter']}") for w in loops[:10]]
        return {'id': 'script-endless-loops', 'group': 'Script', 'label': 'Loops that never end', 'unit': 'loops', 'value': len(loops), 'expected': 0,
                'status': 'warn' if loops else 'ok', 'detail': '; '.join(said) or None,
                'why': 'A `while` whose condition never becomes false is cut off after 100,000 passes, here as in the game, which does not say so. What it '
                       'worked on has a value nobody wanted, and it costs time.'}

    @staticmethod
    def columns(have, want):
        pos = {k: n for n, k in enumerate(have)}
        if missing := [k for k in want if k not in pos]:
            raise Fail(422, 'not recorded: ' + ', '.join(missing[:10])[:300])
        return [pos[k] for k in want]

    def final(self, scope, keys, known=()):
        """[key, row]. The engine leaves out keys that are 0 everywhere; `known` = key names that are fine to ask for"""
        info = self.index['final'].get(scope)
        if not info:
            raise Fail(409, 'the final state is there when the run is done')
        here = set(info['keys'])
        cols = dict(zip(want := [k for k in keys if k in here or k not in known], self.columns(info['keys'], want)))
        n = len(self.ids[scope])
        return np.stack([self.column(info, cols[k], n) if k in cols else np.full(n, np.nan) for k in keys])

    def at(self, scope, keys, it):
        info = self.recorded(scope)
        if it not in info['iters']:
            raise Fail(422, 'this iteration was not recorded', 'recorded: ' + ', '.join(map(str, info['iters'][:40])))
        return np.stack([self.picked(scope, c, [info['iters'].index(it)])[0] for c in self.columns(info['keys'], keys)])

    def picked(self, scope, col, frames):
        """[frame][row] of one recorded key: unpacked only as far as needed, and only these frames as decimal numbers"""
        rows, last = len(self.ids[scope]), max(frames, default=0) + 1
        a = self.raw(self.recorded(scope), col, last * rows).reshape(last, rows)[frames]
        return (np.where(a == np.iinfo(a.dtype).min, np.nan, a / 1000) if a.dtype.kind == 'i' else a).astype(np.float64)

    def table(self, scope, keys, it, static, agg, known=()):
        """(row ids, row names, [key, row]); it = None: final state"""
        base = 'province' if scope in FOLDS else scope
        if base not in ('province', 'country'):
            raise Fail(422, 'scope must be province, country, ' + ', '.join(FOLDS))
        v = self.final(base, keys, known) if it is None else self.at(base, keys, it)
        if scope in FOLDS:
            g = Grouping(static(), scope, self.ids['province'])
            if not len(v):
                return g.ids, g.names, v

            def load(k):
                try:
                    return (self.final(base, [k], known) if it is None else self.at(base, [k], it))[0]
                except Fail:
                    return None
            return g.ids, g.names, np.stack([g.fold(row, *agg.weights(k, load)) for k, row in zip(keys, v)])
        return self.ids[scope], None, v

    def series(self, scope, ids, keys, static, agg):
        """{iters, series: [{key, id, values}]}"""
        base = 'province' if scope in FOLDS else scope
        if base not in SCOPES:
            raise Fail(422, 'unknown scope')
        info = self.recorded(base)
        iters, cols = info['iters'], self.columns(info['keys'], keys)
        if len(iters) * len(cols) * max(1, len(ids)) > MAX_POINTS:
            raise Fail(422, 'too much at once: ask for fewer keys or ids')
        if scope == 'world':
            v = self.frames(base, cols)
            return {'iters': iters, 'series': [{'key': k, 'id': None, 'values': listed(x)} for k, x in zip(keys, v)]}
        g = Grouping(static(), scope, self.ids['province']) if scope in FOLDS else None
        rows = {str(i): n for n, i in enumerate(g.ids if g else self.ids[scope])}
        if missing := [i for i in ids if i not in rows]:
            raise Fail(422, 'unknown ids: ' + ', '.join(missing[:10])[:300])
        out = []

        def load(k):
            return self.frames(base, self.columns(info['keys'], [k]))[0] if k in info['keys'] else None
        for k, c in zip(keys, cols):                            # one after the other: a key is [iteration][every province]
            x = self.frames(base, [c])[0]
            x = (g.fold(x, *agg.weights(k, load)) if g else x)[:, [rows[i] for i in ids]]
            out += [{'key': k, 'id': int(i) if scope == 'province' else i, 'values': listed(x[:, n])} for n, i in enumerate(ids)]
        return {'iters': iters, 'series': out}

    def world(self):
        """(iterations, {name: [value per iteration]})"""
        info = self.recorded('world')
        return info['iters'], {k: listed(x) for k, x in zip(info['keys'], self.frames('world', range(len(info['keys']))))}

    def some(self, wrap):
        """like `world`, but a value is unpacked when somebody asks for it: a graph needs a dozen of some thousand"""
        info = self.recorded('world')
        return info['iters'], Some(self, info['keys'], wrap)

    def state(self):
        """flags and modifiers {scope: {id: {flags, modifiers}}}"""
        z = zlib.decompressobj()
        text = z.decompress((self.dir / 'state.json.z').read_bytes(), 512 << 20)
        if not z.eof:
            raise Fail(500, 'the data of this run is damaged')
        return json.loads(text)


class Some(Mapping):
    def __init__(self, data, keys, wrap):
        self.data, self.at, self.wrap, self.held = data, {k: n for n, k in enumerate(keys)}, wrap, {}

    def __getitem__(self, k):
        if k not in self.held:
            self.held[k] = self.wrap(self.data.frames('world', [self.at[k]])[0])
        return self.held[k]

    def __contains__(self, k):
        return k in self.at

    def __iter__(self):
        return iter(self.at)

    def __len__(self):
        return len(self.at)


class Course(RunData):
    """some recorded iterations of a finished run for a request that walks through them: every key is unpacked once, not once per iteration"""

    def __init__(self, data, scope, iters):
        self.dir, self.seed, self.index, self.ids, self.done = data.dir, data.seed, data.index, data.ids, data.done
        have = self.recorded(scope)['iters']
        self.scope, self.places, self.held = scope, {i: n for n, i in enumerate(iters)}, {}
        self.wanted = [have.index(i) for i in iters]

    def at(self, scope, keys, it):
        cols = self.columns(self.recorded(self.scope)['keys'], keys)
        for k, c in zip(keys, cols):
            if k not in self.held:
                self.held[k] = self.picked(self.scope, c, self.wanted).astype(np.float32)
        return np.stack([self.held[k][self.places[it]] for k in keys]).astype(np.float64)


class LiveData(RunData):
    """a running simulation: its world values so far"""

    def __init__(self, names, rows, seed=None):
        self.ids, self.done, self.seed = {'province': [], 'country': []}, False, seed
        self.rows = np.array([v for _, v in rows], float).reshape(len(rows), len(names))
        self.index = {'final': {}, 'series': {'world': {'keys': names, 'iters': [i for i, _ in rows]}}}

    def frames(self, scope, cols):
        return self.rows[:, list(cols)].T if scope == 'world' else super().frames(scope, cols)


def listed(a):
    return [None if x != x or x in (float('inf'), float('-inf')) else x for x in np.asarray(a, float).tolist()]


def pack(ids, values):
    """u32 rows, u32 columns, i32 row ids, float32 columns. Rows without a number of their own count from 0."""
    n = len(ids)
    row = np.array(ids if n and isinstance(ids[0], int) else range(n), '<i4')
    return struct.pack('<II', n, len(values)) + row.tobytes() + np.asarray(values).astype('<f4').tobytes()
