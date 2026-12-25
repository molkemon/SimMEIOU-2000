"""Several runs of the same description with different dice, read as one: medians, bands, and whether a difference
between two sides is more than dice. What is done first, the median or the combining of provinces, is said in aggregate.py.

signal (for a difference b - a)
  Seeds that both sides have: the paired differences d_i, one per seed. t = |mean(d)| / (sd(d) / sqrt(n)), n - 1 degrees of
  freedom. No common seeds, but two or more on each side: Welch's t of the two groups. One run per side: the baseline
  ensemble (several seeds of one unchanged version) says how much a cell varies by dice alone, t = |d| / (sd * sqrt(2)).
  clear  t above the two-sided 99 % limit of Student's t        weak   above the 90 % limit
  noise  below it, or no difference at all                      unknown  nothing to judge it by
  A cell that never varied between seeds and differs now is "clear". Among 4,000 provinces about 40 pass the 99 % limit by
  chance: single clear cells far from anything that was changed mean little."""
import math

import numpy as np

from .errors import Fail

SIGNALS = ('unknown', 'noise', 'weak', 'clear')                     # code in tables = place in this list
T99 = (63.657, 9.925, 5.841, 4.604, 4.032, 3.707, 3.499, 3.355, 3.250, 3.169, 3.106, 3.055, 3.012, 2.977, 2.947, 2.921, 2.898, 2.878,
       2.861, 2.845, 2.831, 2.819, 2.807, 2.797, 2.787, 2.779, 2.771, 2.763, 2.756, 2.750)
T90 = (6.314, 2.920, 2.353, 2.132, 2.015, 1.943, 1.895, 1.860, 1.833, 1.812, 1.796, 1.782, 1.771, 1.761, 1.753, 1.746, 1.740, 1.734,
       1.729, 1.725, 1.721, 1.717, 1.714, 1.711, 1.708, 1.706, 1.703, 1.701, 1.699, 1.697)
STANDARD = 1                                                        # first seed of the standard list
MOST = 16


def seed_list(first, n):
    """the standard dice: always the same list for the same first seed, so a longer list contains the shorter ones"""
    out, x = [first], first
    while len(out) < n:
        x = (x * 1103515245 + 12345) % (1 << 30)
        if x not in out:
            out.append(x)
    return out


def fill(stack):
    """0 for "not set" where another seed has a value: the game takes an unset variable for 0"""
    gone = np.isnan(stack)
    return np.where(gone & ~gone.all(0), 0.0, stack)


def middle(stack):
    """(median, low, high) over the first axis: lowest and highest below 8 members, else the 10 % and 90 % points"""
    s = fill(np.asarray(stack, float))
    if len(s) == 1:
        return s[0], s[0], s[0]
    edge = (0, 100) if len(s) < 8 else (10, 90)
    empty = np.isnan(s).all(0)
    s = np.where(empty, 0.0, s)
    return tuple(np.where(empty, np.nan, x) for x in (np.median(s, 0), *np.percentile(s, edge, axis=0)))


def limits(df):
    """(90 %, 99 %) limits of Student's t; degrees of freedom are rounded down"""
    i = np.clip(np.floor(np.asarray(df)).astype(int), 1, 30) - 1
    return np.array(T90)[i], np.array(T99)[i]


def judge(t, df, d):
    """signal codes from t values"""
    weak, clear = limits(df)
    return np.where(d == 0, 1, np.where(t > clear, 3, np.where(t > weak, 2, 1)))


def ratio(d, se):
    """t; endless where the spread is 0"""
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.where(se > 0, np.abs(d) / se, np.inf)


def compare(a, b, seeds_a, seeds_b, base=None):
    """a, b, base = [member, ...cells] arrays of the same cells. {a, b, diff, spread, signal, basis, n}; a and b are medians,
    diff their difference, spread the standard deviation"""
    both = fill(np.concatenate([a, b]))
    a, b = both[:len(a)], both[len(a):]
    common = [s for s in seeds_a if s in seeds_b]
    out = {'a': middle(a)[0], 'b': middle(b)[0]}
    if len(common) >= 2:
        d = b[[seeds_b.index(s) for s in common]] - a[[seeds_a.index(s) for s in common]]
        n, spread = len(d), d.std(0, ddof=1)
        out.update(diff=out['b'] - out['a'], spread=spread, basis='paired', n=n,
                   signal=judge(ratio(d.mean(0), spread / math.sqrt(n)), n - 1, np.abs(d).max(0)))
    elif len(a) >= 2 and len(b) >= 2:
        va, vb = a.var(0, ddof=1) / len(a), b.var(0, ddof=1) / len(b)
        d = b.mean(0) - a.mean(0)
        with np.errstate(divide='ignore', invalid='ignore'):
            df = np.nan_to_num((va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1)), nan=1.0, posinf=30.0)
        out.update(diff=out['b'] - out['a'], spread=np.sqrt((va * len(a) + vb * len(b)) / 2), basis='groups', n=min(len(a), len(b)),
                   signal=judge(ratio(d, np.sqrt(va + vb)), df, d))
    else:
        d = out['b'] - out['a']
        out.update(diff=d, spread=np.full(d.shape, np.nan), signal=np.where(d == 0, 1, 0), basis='none', n=1)
        if base is not None and len(base) >= 3:
            sd = fill(base).std(0, ddof=1)
            out.update(spread=sd, basis='baseline', n=len(base),
                       signal=np.where(np.isnan(sd) & (d != 0), 0, judge(ratio(d, sd * math.sqrt(2)), len(base) - 1, d)))
    out['signal'] = np.where(np.isnan(out['diff']), 0, out['signal']).astype(np.int8)
    return out


class EnsembleData:
    """the finished members of an ensemble behind the interface of RunData; every number is the median over the seeds"""

    def __init__(self, members, seeds):
        self.members, self.seeds = members, seeds
        first = members[0]
        if any(m.ids != first.ids for m in members):
            raise Fail(409, 'the runs of this ensemble do not fit together')
        self.ids, self.done, self.index = first.ids, all(m.done for m in members), first.index

    def overview(self):
        parts = [m.overview() for m in self.members]
        keys = {s: list(dict.fromkeys(k for p in parts for k in p['keys'][s])) for s in parts[0]['keys']}
        return {**parts[0], 'keys': keys, 'final': self.done, 'seeds': self.seeds}

    def have(self):
        """keys that any member has: another one may be 0 everywhere and was left out there"""
        return {k for m in self.members for s in m.index['final'].values() for k in s['keys']}

    def stack(self, scope, keys, it, static, agg, known=()):
        """(row ids, row names, [member, key, row])"""
        known = set(known) | self.have() if len(self.members) > 1 else known
        t = [m.table(scope, keys, it, static, agg, known) for m in self.members]
        return t[0][0], t[0][1], np.stack([x[2] for x in t])

    def bands(self, scope, keys, *args, step=40):
        """(row ids, row names, median, low, high as [key, row]), a few keys at a time: all members of all keys do not fit into memory"""
        out = []
        for n in range(0, max(1, len(keys)), step):
            ids, names, v = self.stack(scope, keys[n:n + step], *args)
            out.append(middle(v))
        return ids, names, *(np.concatenate(x) for x in zip(*out))

    def table(self, *args):
        return self.bands(*args)[:3]

    def each(self, scope, keys, *args, step=20):
        """(row ids, [member, key, row]) as decimal numbers of the web app: every seed by itself, "not set" filled as for the median"""
        out = []
        for n in range(0, max(1, len(keys)), step):
            ids, _, v = self.stack(scope, keys[n:n + step], *args)
            out.append(fill(v).astype(np.float32))
        return ids, np.concatenate(out, 1)

    def series(self, *args, band=False, each=False):
        parts = [m.series(*args) for m in self.members]
        n, out = min(len(p['iters']) for p in parts), []
        for lines in zip(*(p['series'] for p in parts)):
            single = fill(np.array([numbers(x['values'][:n]) for x in lines]))
            mid, low, high = middle(single)
            out.append({**lines[0], 'values': lists(mid), **({'low': lists(low), 'high': lists(high)} if band else {}), **({'seeds': [lists(x) for x in single]} if each else {})})
        return {'iters': parts[0]['iters'][:n], 'series': out}

    def worlds(self):
        """[(iterations, {name: values})], one per member"""
        return [m.world() for m in self.members]

    def world(self):
        parts = self.worlds()
        n = min(len(p[0]) for p in parts)
        return parts[0][0][:n], {k: lists(middle([numbers(p[1][k][:n]) for p in parts])[0]) for k in parts[0][1] if all(k in p[1] for p in parts)}

    def typical(self):
        """the member whose world values are closest to the medians: some exports need one consistent state, not medians"""
        last = [{k: v[-1] for k, v in world.items() if v and v[-1] is not None} for _, world in self.worlds()]
        keys = [k for k in last[0] if all(k in x for x in last)]
        v = np.array([[x[k] for k in keys] for x in last], float).reshape(len(last), len(keys))
        off = np.abs(v - np.median(v, 0)) / (np.abs(v).max(0, initial=0) + 1e-9)
        return int(np.argmin(off.sum(1)))


def members_of(d):
    """([RunData], [seed]) of a run or an ensemble"""
    return (d.members, d.seeds) if isinstance(d, EnsembleData) else ([d], [d.seed])


def numbers(v):
    return np.array([np.nan if x is None else x for x in v], float)


def lists(a):
    return [None if not math.isfinite(x) else x for x in np.asarray(a, float).tolist()]
