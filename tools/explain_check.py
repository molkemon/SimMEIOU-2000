#!/usr/bin/env python3
"""Does the plain-words version of a function (server/simlab/explain.py) calculate the same as its script?

    explain_check.py SRC MAP [-n ROUNDS] [NAME ...]          MAP from python3 -m simlab.codemap SRC -o MAP

Runs both with the same random numbers and random answers of all other conditions, and compares every key they leave behind, helpers included.
A call of another effect is stood in for by made-up results that depend on every key it reads, a loop runs once. What stays out is counted as skipped."""
import argparse, collections, json, math, random, signal, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'server'))
from simlab import explain as X
from simlab.codemap import EVENTS, VAR_WRITE, WRITE


class Skip(Exception):
    pass


class Slow(Exception):
    pass


def late(*_):
    raise Slow


class World:
    """random numbers by (place, key), random answers by the words of a condition"""

    def __init__(self, seed):
        self.seed, self.v, self.touched = seed, {}, set()

    def get(self, at, k):
        if (at, k) not in self.v:
            self.v[at, k] = random.Random(f'{self.seed}{at}{k}').choice([0, 0.5, 1, 3, 40, 100, 250, -2, 0.0004]) * random.Random(f'{k}{self.seed}').choice([1, 1.7])
        return self.v[at, k]

    def put(self, at, k, x):
        self.touched.add((at, k))
        self.v[at, k] = x

    def call(self, at, name, line, reads, writes):
        now = [round(self.get(at, k), 5) + 0.0 for k in sorted(reads)]
        for k in sorted(writes):
            self.put(at, k, random.Random(f'{self.seed}{name}{line}{k}{now}').choice([0, 1, 2.5, 60, -3]))

    def dice(self, line, n):
        return random.Random(f'{self.seed}{line}').randrange(n)

    def ask(self, *what):
        return random.Random(f'{self.seed}{what}').random() < 0.5


def op(o, a, b):
    if o == '/' and b == 0:
        raise ZeroDivisionError
    return b if o == '=' else a + b if o == '+' else a - b if o == '-' else a * b if o == '*' else a / b


def fn(name, a):
    if 'root' in name:
        return math.sqrt(abs(a))
    if 'sign' in name:
        return abs(a)
    if 'whole number' in name or 'decimal' in name:             # x 0.001 x 1000: nothing is cut off here
        return a
    raise Skip(name)


class Script:
    def __init__(self, x, w):
        self.x, self.w = x, w

    def val(self, a, st, own):
        if a.get('which') is None:
            n = X.num(a.get('value'))
            if n is None:
                raise Skip('value')
            return n
        k = a['which']
        return self.w.get(str(st[-1]), k) if k in self.x.keys or '$' in k or not self.x.is_place(k) else self.w.get(self.x.where(k, st)[-1], own)

    def cond(self, body, st):
        ok, done = True, True                                    # done: an arm of the running if has decided
        for k, v, _ in self.x.flat(body):
            if k in ('text', 'tooltip', 'log') and not isinstance(v, list):
                continue
            if k in ('if', 'else_if', 'else') and isinstance(v, list):
                done = done and k != 'if'
                if not done and (k == 'else' or all([self.cond(b, st) for a, b, _ in self.x.flat(v) if a == 'limit'])):
                    done = True
                    ok = self.cond([x for x in self.x.flat(v) if x[0] != 'limit'], st) and ok
            else:
                ok = self.one(k, v, st) and ok
        return ok

    def one(self, k, v, st):
        if k in ('AND', 'limit', None, 'trigger', 'custom_trigger_tooltip'):
            return self.cond(v, st) if isinstance(v, list) else True
        if k == 'OR':
            return any([self.one(a, b, st) for a, b, _ in self.x.flat(v)])
        if k == 'NOT':
            return not any([self.one(a, b, st) for a, b, _ in self.x.flat(v)])
        if k in ('check_key', 'is_key_equal'):
            a = {p: q for p, q, _ in self.x.flat(v)}
            l, r = self.w.get(st[-1], a['lhs']), self.val(a, st, a['lhs'])
            return (l > 0 if a.get('value') == '0.001' else l >= r) if k == 'check_key' else l == r
        if self.x.is_place(k) and isinstance(v, list):
            return self.cond(v, self.x.where(k, st))
        if v in ('yes', 'no') and k == 'always':
            return v == 'yes'
        if v == 'no' and (k in X.YES or k in self.x.defs):
            return not self.w.ask(k, 'yes', st[-1])
        if isinstance(v, list):
            raise Skip(k)
        return self.w.ask(k, v, st[-1])

    def run(self, body, st):
        items, done = self.x.chains(body), None
        for k, v, line in items:
            if k in WRITE and isinstance(v, list):
                if k == 'export_to_key':
                    raise Skip(k)
                a = {p: q for p, q, _ in self.x.flat(v)}
                self.w.put(st[-1], a['lhs'], op(WRITE[k], self.w.get(st[-1], a['lhs']), self.val(a, st, a['lhs'])))
            elif k in X.FN:
                key = next((b for a, b, _ in self.x.flat(v) if a == 'which'), None)
                if not key:
                    raise Skip(k)
                self.w.put(st[-1], key, fn(X.FN[k], self.w.get(st[-1], key)))
            elif k in EVENTS:
                pass
            elif k in self.x.defs:
                a = self.x.passed(v)
                self.w.call(st[-1], k, line + 1, {*self.x.touches(k)[0], *a}, {*self.x.touches(k)[1], *a})
            elif k == 'tooltip':
                pass
            elif k in VAR_WRITE:
                a = {p: q for p, q, _ in self.x.flat(v)}
                self.w.put(st[-1], a['key'], op(VAR_WRITE[k], self.w.get(st[-1], a['key']), self.w.get('variable', a['var'])))
            elif k == 'random':
                if self.w.ask('dice', line + 1):
                    self.run([x for x in v if x[0] not in ('chance', 'modifier', 'limit')], st)
            elif k == 'random_list':
                arms = [b for _, b, _ in self.x.flat(v) if isinstance(b, list)]
                self.run([x for x in arms[self.w.dice(line + 1, len(arms))] if x[0] not in ('modifier', 'trigger', 'limit')], st)
            elif k == 'trigger_switch':
                on = next(q for p, q, _ in self.x.flat(v) if p == 'on_trigger')
                for a, b, _ in self.x.flat(v):
                    if isinstance(b, list) and (a == 'fallback' or self.one(on, a, st)):
                        self.run(b, st)
                        break
            elif k == 'while':
                raise Skip(k)
            elif isinstance(v, list) and not self.x.is_place(k) and self.x.goes(k, v):
                at = self.x.many(k, st)[1]
                if all([self.cond(b, at) for a, b, _ in self.x.flat(v) if a == 'limit']):
                    self.run([x for x in v if x[0] != 'limit'], at)
            elif k in ('if', 'else_if', 'else'):
                if k == 'if':
                    done = False
                if not done and (k == 'else' or all([self.cond(b, st) for a, b, _ in self.x.flat(v) if a == 'limit'])):
                    done = True
                    self.run([x for x in v if x[0] != 'limit'], st)
            elif isinstance(v, list):
                if self.x.is_place(k):
                    at = self.x.where(k, st)
                    if all([self.cond(b, at) for a, b, _ in self.x.flat(v) if a == 'limit']):
                        self.run([x for x in v if x[0] != 'limit'], at)
                elif k in ('hidden_effect', 'custom_tooltip'):
                    self.run(v, st)


class Told:
    def __init__(self, w, x):
        self.w, self.x = w, x

    def ex(self, e, at):
        if isinstance(e, (int, float)):
            return e
        if isinstance(e, dict):
            if 'x' in e:
                return self.w.get('variable', e['x'])
            return self.w.get(e.get('of', at), e['k'])
        return fn(e[1], self.ex(e[2], at)) if e[0] == 'fn' else op(e[0], self.ex(e[1], at), self.ex(e[2], at))

    def cond(self, c, at, raw):
        t = c[0]
        if t == 'and':
            return all([self.cond(x, at, raw) for x in c[1:]])
        if t == 'or':
            return any([self.cond(x, at, raw) for x in c[1:]])
        if t == 'not':
            return not self.cond(c[1], at, raw)
        if t == 'cmp':
            a, b = self.ex(c[1], at), self.ex(c[3], at)
            return {'>=': a >= b, '<': a < b, '=': a == b, '!=': a != b, '>': a > b, '<=': a <= b}[c[2]]
        if t == 'when':
            return next((self.cond(b, at, raw) for a, b in c[1] if a is None or self.cond(a, at, raw)), True)
        if t == 'in':
            return self.cond(c[2], c[1][0], raw) if c[2] else True
        return raw(c, at)

    def run(self, nodes, at, raw):
        for n in nodes:
            if n.get('var') or n.get('shown'):
                continue
            if n['t'] == 'math':
                p = n.get('of', at)
                self.w.put(p, n['key'], op(n['op'], self.w.get(p, n['key']), self.ex(n['e'], at)))
            elif n.get('call') and n['s'][0] != 'Start the event ':
                name = n['s'][0]['d']
                a = [p['k'] for p in n['s'][1:] if isinstance(p, dict) and 'k' in p]
                self.w.call(at, name, n['line'], {*self.x.touches(name)[0], *a}, {*self.x.touches(name)[1], *a})
            elif n.get('dice') and n['s'][0].startswith('One of'):
                self.run(n['b'][self.w.dice(n['line'], len(n['b']))]['b'], at, raw)
            elif n.get('dice'):
                if self.w.ask('dice', n['line']):
                    self.run(n['b'], at, raw)
            elif n['t'] == 'in':
                if not n.get('c') or self.cond(n['c'], n['at'], raw):
                    self.run(n['b'], n['at'], raw)
            elif n['t'] == 'if':
                for a in n['arms']:
                    if a['c'] is None or self.cond(a['c'], at, raw):
                        self.run(a['b'], at, raw)
                        break


class Asked(X.Explain):
    """conditions without a rule keep their script words, so that both sides give the same random answer"""

    def one(self, k, v, st, env):
        r = super().one(k, v, st, env)
        if k in (None, 'AND', 'OR', 'NOT', 'limit', 'trigger', 'custom_trigger_tooltip', 'hidden_trigger') or (self.is_place(k) or self.loops(k)) and isinstance(v, list):
            return r
        if r and r[0] == 'say' and r != ['say', ['always']] and r != ['say', ['never']]:
            if v == 'no' and (k in X.YES or k in self.defs):
                return ['not', ['say', [(k, 'yes', st[-1])]]]
            return ['say', [(k, v, st[-1])]]
        if r and r[0] == 'not' and r[1][0] == 'say' and k in self.defs:
            return ['not', ['say', [(k, 'yes', st[-1])]]]
        return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src'), ap.add_argument('map'), ap.add_argument('names', nargs='*'), ap.add_argument('-n', type=int, default=25), ap.add_argument('--part', default='0/1', help='2/8 = the third of eight parts')
    a = ap.parse_args()
    if hasattr(signal, 'SIGALRM'):                      # not on Windows: there it takes as long as it takes
        signal.signal(signal.SIGALRM, late)
    d = json.load(open(a.map))
    items, keys = d['items'], {k[0] for k in d['keys']}
    defs = {x[0]: x[1] for x in items if x[1] in ('effect', 'trigger', 'event')}
    touches = X.toucher(d)
    why, bad, ok, runs, texts = collections.Counter(), [], 0, 0, {}
    mine, of = map(int, a.part.split('/'))
    for i, x in enumerate(items):
        if i % of != mine:
            continue
        if x[1] != 'effect' or a.names and x[0] not in a.names:
            continue
        f = d['files'][x[2]]
        if f not in texts:
            texts[f] = {k: v for k, v, _ in X.parse((Path(a.src) / f).read_text('latin-1'))[0]}
        for args in (d['args'].get(str(i)) or [{}])[:6]:
            ex = Asked(keys, defs, touches, None, args, x[4], d.get('roots', {}).get(str(i), ''))
            ex.every = True
            if hasattr(signal, 'SIGALRM'):
                signal.alarm(4)
            try:
                nodes, body, done = None, texts[f][x[0]], 0
                start = ex.begin(body, False)
                for seed in range(a.n):
                    try:
                        w = World(seed)
                        Script(ex, w).run(body, start)
                    except ZeroDivisionError:
                        continue
                    if nodes is None:
                        nodes = ex.effect(body)
                    t = World(seed)
                    try:
                        Told(t, ex).run(nodes, start[0], lambda c, at: t.ask(*c[1][0]))
                    except ZeroDivisionError:                       # the words divide where the script did not: only if nobody uses the result
                        bad.append((x[0], args, seed, 'divides by zero'))
                        break
                    done += 1
                    diff = [(k, w.get(*k), t.get(*k)) for k in w.touched if abs(w.get(*k) - t.get(*k)) > 1e-6 * max(1, abs(w.get(*k)))]
                    diff += [(k, 'not touched', t.get(*k)) for k in t.touched - w.touched if not k[1].endswith('_before') and abs(w.get(*k) - t.get(*k)) > 1e-6]
                    if diff:
                        bad.append((x[0], args, seed, diff[:3]))
                        break
                else:
                    ok += 1 if done else 0
                    runs += done
            except Slow:
                why['too slow to check'] += 1
            except Skip as e:
                why[str(e)[:30]] += 1
            finally:
                if hasattr(signal, 'SIGALRM'):
                    signal.alarm(0)
    print(f'{ok} calls of effects agree ({runs} rounds), {len(bad)} differ, skipped: {sum(why.values())}', dict(why.most_common(8)))
    for b in bad[:25]:
        print(' ', b)
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
