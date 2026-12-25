"""A small, honest search: which value of one to four knobs brings a metric to a wanted number, or makes it as large or small as possible.

One knob at a time (coordinate search). For a wanted number: both ends of the range are tried, then the interval in which the metric crosses
the number is cut down, guided by the values at its ends. For largest or smallest: the best of the points so far is boxed in and the larger side is probed.
Every point is an ensemble of the same seeds (common random numbers), so two points are compared seed by seed with the rule of ensembles.py.

It stops when the goal is reached within the noise, when neighbouring points differ by no more than dice, when the interval is as small as the knob's
step, or when the budget is used up, and it says which. The best point is then run once more with other dice, because the point that looks best
among many also had luck. It finds a nearby optimum of a smooth, one-humped response, nothing more; the report says what speaks against that."""
import math

import numpy as np

from .ensembles import compare, limits

MOST_KNOBS = 4


class Stop(Exception):
    pass


class Search:
    """evaluate([point, ...]) -> [([value per seed], anything to remember)], point = tuple of one value per knob"""

    def __init__(self, evaluate, knobs, goal, budget, tolerance=0.0, say=lambda text: None, confirm=None):
        self.f, self.knobs, self.goal, self.budget, self.tol, self.say, self.confirm = evaluate, knobs, goal, budget, tolerance, say, confirm
        self.seen, self.log, self.notes, self.stopped, self.box = {}, [], [], '', ()
        self.keep = 1 if confirm else 0                             # of the budget, for the check with other dice

    # ---- points
    def ask(self, *points):
        """evaluates points that are new, as far as the budget goes"""
        new = [p for p in dict.fromkeys(points) if p not in self.seen]
        room = self.budget - self.keep - len(self.seen)
        for p, (v, note) in zip(new[:room], self.f(new[:room])) if new[:room] else ():
            self.seen[p] = np.array(v, float)
            self.log.append({'point': p, 'mean': float(self.seen[p].mean()), 'spread': self.spread(p), 'note': note})
            self.say(f"{len(self.seen)} of {self.budget}: {self.name(p)} -> {self.log[-1]['mean']:.6g}")
        if len(new) > room:
            raise Stop('the budget is used up')

    def name(self, p):
        return ', '.join(f"{k['id']} = {v:g}" for k, v in zip(self.knobs, p))

    def mean(self, p):
        return float(self.seen[p].mean())

    def spread(self, p):
        v = self.seen[p]
        return float(v.std(ddof=1)) if len(v) > 1 else None

    def doubt(self, p):
        """how far the mean may be off by dice alone (90 %)"""
        v = self.seen[p]
        return float(limits(len(v) - 1)[0] * v.std(ddof=1) / math.sqrt(len(v))) if len(v) > 1 else 0.0

    def loss(self, p):
        kind, want = self.goal
        m = self.mean(p)
        return abs(m - want) if kind == 'want' else -m if kind == 'max' else m

    def signal(self, p, q):
        """how surely the metric differs between two points"""
        a, b = self.seen[p][:, None], self.seen[q][:, None]
        dice = list(range(len(a)))
        r = compare(a, b, dice, dice)
        return ('unknown', 'noise', 'weak', 'clear')[int(r['signal'][0])]

    def same(self, p, q):
        return p != q and self.signal(p, q) == 'noise'

    def best(self):
        return min(self.seen, key=self.loss)

    def reached(self, p):
        return self.goal[0] == 'want' and self.loss(p) <= max(self.tol, self.doubt(p))

    # ---- one knob
    def at(self, p, n, v):
        """the point p with knob n at v, on the grid of the knob's step and inside its range"""
        k = self.knobs[n]
        v = min(k['hi'], max(k['lo'], v))
        if k.get('step') and v not in (k['lo'], k['hi']):
            v = min(k['hi'], max(k['lo'], round(v / k['step']) * k['step']))
        return (*p[:n], float(f'{v:.6g}'), *p[n + 1:])

    def width(self, n, a, b):
        return abs(a[n] - b[n])

    def fine(self, n):
        """the interval that needs no further cutting"""
        k = self.knobs[n]
        return max(k.get('step') or 0, (k['hi'] - k['lo']) * 0.002) * 1.001

    def middle(self, n, a, b, share=0.5):
        k, x, y = self.knobs[n], a[n], b[n]
        if k.get('log') and min(x, y) > 0:
            return math.exp(math.log(x) + share * (math.log(y) - math.log(x)))
        return x + share * (y - x)

    def line(self, n, p=None):
        """improves knob n, the others as in point p (the best one so far); False when there was nothing to work on"""
        p, k = p or self.best(), self.knobs[n]
        ends = self.at(p, n, k['lo']), self.at(p, n, k['hi'])
        self.ask(*ends)
        around = sorted({p, *ends}, key=lambda q: q[n])
        if all(self.same(p, q) for q in around if q != p) and self.same(*ends):
            self.notes.append(f"{k['id']}: no effect on the metric between {k['lo']:g} and {k['hi']:g} that dice would not explain")
            return False
        return (self.cross if self.goal[0] == 'want' else self.hill)(n, around)

    def cross(self, n, around):
        """cuts down the interval in which the metric crosses the wanted value"""
        want, k = self.goal[1], self.knobs[n]
        pairs = [(a, b) for a, b in zip(around, around[1:]) if (self.mean(a) - want) * (self.mean(b) - want) <= 0]
        if not pairs:
            self.notes.append(f"{k['id']}: the metric stays {'above' if self.mean(around[0]) > want else 'below'} {want:g} between {k['lo']:g} and {k['hi']:g}"
                              f" ({self.mean(around[0]):.6g} to {self.mean(around[-1]):.6g})")
            return False
        if len(pairs) > 1:
            self.notes.append(f"{k['id']}: the metric crosses {want:g} more than once; the crossing next to the start was taken")
        start = self.knobs[n]['start']
        a, b = min(pairs, key=lambda ab: max(0, ab[0][n] - start, start - ab[1][n]))
        while self.width(n, a, b) > self.fine(n) and not self.reached(self.best()):
            if self.same(a, b):
                self.notes.append(f"{k['id']}: {a[n]:g} and {b[n]:g} cannot be told apart, more seeds would be needed to go on")
                return
            ya, yb = self.mean(a) - want, self.mean(b) - want
            q = self.at(a, n, self.middle(n, a, b, min(0.85, max(0.15, ya / (ya - yb) if ya != yb else 0.5))))
            if q in (a, b):
                q = self.at(a, n, self.middle(n, a, b))
                if q in (a, b):
                    break
            self.ask(q)
            a, b = (q, b) if (self.mean(q) - want) * ya > 0 else (a, q)
        self.box = (a, b)                                       # the wanted value lies between these neighbours

    def hill(self, n, around):
        """boxes in the best point and probes the larger side of it"""
        k = self.knobs[n]
        tries = 0
        while True:
            p = min(around, key=self.loss)
            i = around.index(p)
            left, right = around[max(0, i - 1)], around[min(len(around) - 1, i + 1)]
            wide, other = (left, right) if self.width(n, left, p) >= self.width(n, p, right) else (right, left)
            if self.width(n, wide, p) <= self.fine(n):
                break
            if tries > 1 and all(self.same(p, q) for q in {wide, other} - {p}):
                self.notes.append(f"{k['id']}: between {left[n]:g} and {right[n]:g} the metric does not change by more than dice")
                break
            q = self.at(p, n, self.middle(n, p, wide, 0.382 if other != p else 0.5))
            if q in around:
                break
            self.ask(q)
            tries += 1
            around = sorted({*around, q}, key=lambda x: x[n])
        values = [self.mean(q) for q in around]
        turns = sum((b - a) * (c - b) < 0 and self.signal(around[i], around[i + 1]) == 'clear' and self.signal(around[i + 1], around[i + 2]) == 'clear' for i, (a, b, c) in enumerate(zip(values, values[1:], values[2:])))
        if turns > 1:
            self.notes.append(f"{k['id']}: the metric goes up and down more than once, so another value may be better still")
        if self.best()[n] in (k['lo'], k['hi']):
            self.notes.append(f"{k['id']}: the best value is the end of the range that was searched")

    # ---- all of it
    def run(self):
        start = tuple(float(k['start']) for k in self.knobs)
        try:
            self.ask(start)
            if self.reached(start):
                self.stopped = 'the start is at the goal already, within the noise'
            for turn in range(20):
                if self.stopped:
                    break
                before = self.best()
                moved = []
                for n in range(len(self.knobs)):
                    # a wanted number: each knob alone first, a combination only when none of them can do it
                    moved.append(self.line(n, start if turn == 0 and self.goal[0] == 'want' else None) is not False)
                    if self.reached(self.best()):
                        self.stopped = 'the goal is reached within the noise'
                        break
                    if self.best() in self.box:
                        self.stopped = f"as near as the step of {self.knobs[n]['id']} allows"
                        break
                else:
                    if not any(moved) and (turn or len(self.knobs) == 1):
                        self.stopped = 'the goal is out of reach in these ranges' if self.goal[0] == 'want' else 'no knob has an effect beyond dice'
                    elif len(self.knobs) == 1:
                        self.stopped = 'the interval cannot be narrowed further'
                    elif turn and (before == self.best() or self.same(before, self.best())):
                        self.stopped = 'another round over all knobs changed nothing beyond dice'
        except Stop as e:
            self.stopped = str(e)
        return self.report(start)

    def report(self, start):
        if not self.seen:
            raise ValueError('nothing was evaluated')
        p, (kind, want) = self.best(), self.goal
        out = {'goal': {'kind': kind, **({'value': want} if kind == 'want' else {})}, 'stopped': self.stopped, 'best': self.point(p), 'start': self.point(start),
               'better_than_start': None if p == start else {'diff': self.mean(p) - self.mean(start), 'signal': self.signal(start, p)}, 'evaluations': [{**self.point(x['point']), 'note': x['note']} for x in self.log]}
        if kind == 'want':
            out['reached'] = self.reached(p) or p in self.box
            out['off_by'] = self.mean(p) - want
        if len(self.seen[p]) < 2:
            self.notes.append('one seed only: nothing here can be told from dice')
        if self.confirm and p != start and out.get('reached', True):
            v, note = self.confirm(p)
            v = np.array(v, float)
            again = {'mean': float(v.mean()), 'spread': float(v.std(ddof=1)) if len(v) > 1 else None, 'note': note}
            if kind == 'want' and len(v) > 1:
                near = float(limits(len(v) - 1)[0] * v.std(ddof=1) / math.sqrt(len(v)))
                again['holds'] = abs(again['mean'] - want) <= max(self.tol, near, self.doubt(p))
                if not again['holds']:
                    self.notes.append(f"with other dice the metric is {again['mean']:.6g}: the result is less sure than the search suggests, use more seeds")
            out['with_other_dice'] = again
        return {**out, 'notes': self.notes}

    def point(self, p):
        return {'values': {k['id']: v for k, v in zip(self.knobs, p)}, 'metric': self.mean(p), 'spread': self.spread(p), 'plus_minus': self.doubt(p) if len(self.seen[p]) > 1 else None}
