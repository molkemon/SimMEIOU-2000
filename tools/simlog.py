#!/usr/bin/env python3
"""Reads MEIOU's sim logging event (POP_Census.109) symbolically: what every logged name is computed from.

    simlog.py [--src DIR | --ref REF] [-o logged.json]

The event is executed on expressions instead of numbers, so the result follows the script of any ref: accumulators,
the x0.01 overflow guards, weights, conditions (continents, single provinces) and forgotten resets all come out as they
are written. The expressions keep the script's order of operations, so evaluating them in fixed point (simcheck.py)
gives the game's own numbers.

Expression nodes (JSON lists):
  ["num", v]  ["key", K]  province key inside a sum  ["ckey", K] key on the logging country (never set by the event)
  ["+", a, b, ...] ["-", a, b] ["*", a, b] ["/", a, b]
  ["sum", x]  sum over all provinces with isValidProv    ["when", cond, x]  x where cond holds, else 0 (inside a sum)
  ["at", id, x]  x in province id     ["last", x]  leftover of the last province of the loop
Conditions: ["and", ...] ["or", ...] ["not", c] ["is", trigger, value]"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdxraw, srctree

EVENT_FILE, EVENT = 'events/SYS-CensusDisplay.txt', 'POP_Census.109'
MACRO_FILE = 'common/scripted_effects/SYS-misc.txt'
OPS = {'change_key': '+', 'subtract_key': '-', 'multiply_key': '*', 'divide_key': '/'}
FLAGS = {'POP_Sim': True, 'POP_Sim2': False}      # state of the global flags while simulating


def cond(nodes):
    out = []
    for n in nodes:
        if n.key in ('OR', 'AND', 'NOT'):
            c = cond(n.kids)
            if n.key == 'OR':
                c = ['or'] + (c[1:] if c[0] == 'and' else [c])
            out.append(['not', c] if n.key == 'NOT' else c)
        else:
            assert n.kids is None, n
            out.append(['is', n.key, n.val])
    return out[0] if len(out) == 1 else ['and'] + out


def static(c):
    """True/False when the condition is known during a sim, None otherwise"""
    if c[0] == 'is':
        if c[1] == 'always':
            return c[2] == 'yes'
        if c[1] == 'has_global_flag':
            return FLAGS.get(c[2])
        return None
    v = [static(x) for x in c[1:]]
    if c[0] == 'not':
        return None if v[0] is None else not v[0]
    if c[0] == 'and':
        return False if False in v else None if None in v else True
    return True if True in v else None if None in v else False


def plus(a, b):
    if a == ['num', 0.0]:
        return b
    return a + [b] if a[0] == '+' else ['+', a, b]


class Run:
    def __init__(self, tree):
        self.src = tree.read(EVENT_FILE)
        self.macros = {}
        self.mtext = tree.read(MACRO_FILE)
        self.C, self.P, self.at = {}, {}, {}
        self.logs, self.loop, self.set_in_event = [], None, set()
        ev = next(n for n in pdxraw.parse(self.src) if n.kids and n.child('id') is not None and n.child('id').val == EVENT)
        self.run(ev.child('immediate').kids, ('C',), None)

    def macro(self, name, args):
        if name not in self.macros:
            m = re.search(rf'(?m)^{re.escape(name)}\s*=\s*\{{', self.mtext)
            self.macros[name] = self.mtext[m.end():pdxraw.block_end(self.mtext, m.end() - 1) - 1] if m else None
        t = self.macros[name]
        if t is None:
            return None
        t = re.sub(r'\[\[(!?)(\w+)\](.*?)\n?\s*\](?=\s)', lambda m: m.group(3) if (m.group(2) in args) != bool(m.group(1)) else '', t, flags=re.S)
        for k, v in args.items():
            t = t.replace(f'${k}$', v)
        t = re.sub(r'(always\s*=\s*)\$\w+\$', r'\1no', t)       # parameter not passed: the check is false (the sim files agree)
        assert '$' not in t, (name, t)
        return pdxraw.parse(t)

    # ---- values
    def get(self, scope, k):
        if scope[0] == 'P':
            return self.P.get(k, ['key', k])
        if scope[0] == 'at':
            return self.at.setdefault(scope[1], {}).get(k, ['at', scope[1], ['key', k]])
        return self.C.get(k, ['ckey', k])

    def put(self, scope, k, v):
        if scope[0] == 'P':
            self.P[k] = v
        elif scope[0] == 'at':
            self.at.setdefault(scope[1], {})[k] = v
        else:
            self.C[k] = v
            self.set_in_event.add(k)

    def run(self, nodes, scope, prev):
        i = 0
        while i < len(nodes):
            n = nodes[i]
            i += 1
            k = n.key
            if k == 'if':
                chain = [n]
                while i < len(nodes) and nodes[i].key in ('else_if', 'else'):
                    chain.append(nodes[i])
                    i += 1
                self.branch(chain, scope, prev)
            elif k == 'every_province':
                self.province_loop(n, scope)
            elif k == 'PREV':
                assert prev is not None
                self.run(n.kids, prev, scope)
            elif k.isdigit():
                self.run(n.kids, ('at', int(k)), scope)
            elif k == 'AAA':                            # the logging country itself
                self.run(n.kids, ('C',), scope)
            elif k == 'log':
                self.logs.append((n.val.strip('"'), pdxraw_line(self.src, n.ks), dict(self.C)))
            elif k == 'set_key' or k in OPS:
                a = {c.key: c.val for c in n.kids}
                if 'value' in a:
                    v = ['num', float(a['value'])]
                elif a['which'] == 'PREV':
                    v = self.get(prev, a['lhs'])
                else:
                    v = self.get(scope, a['which'])
                if k != 'set_key':
                    old = self.get(scope, a['lhs'])
                    v = plus(old, v) if k == 'change_key' else [OPS[k], old, v]
                self.put(scope, a['lhs'], v)
            else:
                body = self.macro(k, {c.key: c.val for c in n.kids or ()})
                if body is None:
                    raise SystemExit(f'{EVENT}: statement {k} not understood (line {pdxraw_line(self.src, n.ks)})')
                self.run(body, scope, prev)

    def branch(self, chain, scope, prev):
        if not chain:
            return
        n = chain[0]
        if n.key == 'else':
            return self.run(n.kids, scope, prev)
        lim = n.child('limit')
        c = cond(lim.kids)
        body = [x for x in n.kids if x.key != 'limit']
        s = static(c)
        if s is True:
            return self.run(body, scope, prev)
        if s is False:
            return self.branch(chain[1:], scope, prev)
        C0, P0 = dict(self.C), dict(self.P)
        self.run(body, scope, prev)
        C1, P1 = self.C, self.P
        self.C, self.P = dict(C0), dict(P0)
        self.branch(chain[1:], scope, prev)
        for A, B, deft in ((C1, self.C, 'ckey'), (P1, self.P, 'key')):
            for k in set(A) | set(B):
                a, b = A.get(k, [deft, k]), B.get(k, [deft, k])
                if a != b:
                    B[k] = ['if', c, a, b]

    def province_loop(self, n, scope):
        lim = n.child('limit')
        assert scope == ('C',) and cond(lim.kids) == ['is', 'isValidProv', 'yes'], 'unexpected province loop'
        before = self.C
        touched = Touch(before)
        self.C, self.P = touched, {}
        self.run([x for x in n.kids if x.key != 'limit'], ('P',), scope)
        res = dict(before)
        for k, v in self.C.items():
            if v == ['acc', k]:
                continue
            res[k] = settle(k, v, before.get(k, ['ckey', k]))
        self.C, self.P = res, {}


class Touch(dict):
    """country store inside a province loop: unseen keys read as the running value ["acc", K]"""
    def __init__(self, before):
        super().__init__()
        self.before = before

    def get(self, k, d=None):
        return super().get(k, ['acc', k])


def has_acc(v):
    return isinstance(v, list) and (v[:1] == ['acc'] or any(has_acc(x) for x in v))


def additions(v):
    """acc + f1 + f2 ... -> [f1, f2], None when v is not of that form"""
    if v[0] in ('acc', 'ckey'):
        return []
    if v[0] == '+' and not any(has_acc(x) for x in v[2:]):
        a = additions(v[1])
        return None if a is None else a + v[2:]
    if v[0] == 'if':
        a, b = additions(v[2]), additions(v[3])
        if a is None or b is None or a[:len(b)] != b:
            return None
        return b + [['when', v[1], x] for x in a[len(b):]]
    return None


def settle(k, v, init):
    add = additions(v)
    if add is not None:
        s = ['sum', add[0] if len(add) == 1 else ['+'] + add]
        return s if init == ['num', 0.0] else plus(init, s)
    w = v                                              # assigned in one province only: if province = N then X = value
    while w[0] == 'if':
        if not has_acc(w[2]) and w[2][0] != 'ckey':
            assert w[1][:2] == ['is', 'province_id'], (k, w[1])
            return ['at', int(w[1][2]), w[2]]
        w = w[3]
    assert not has_acc(v), (k, v)
    return ['last', v]


def pdxraw_line(s, pos):
    return s.count('\n', 0, pos) + 1


# ---- text
def cond_text(c):
    if c[0] == 'is':
        return f'{c[1]} = {c[2]}'
    if c[0] == 'not':
        return 'not (' + cond_text(c[1]) + ')'
    return (' and ' if c[0] == 'and' else ' or ').join(cond_text(x) for x in c[1:])


def num(v):
    return f'{v:g}'


def text(e, top=True):
    k = e[0]
    if k == 'num':
        return num(e[1])
    if k in ('key', 'ckey'):
        return e[1] if k == 'key' else f'AAA.{e[1]}'
    if k == '+' and len(e) > 2:
        s = ' + '.join(text(x, False) for x in e[1:])
        return s if top else f'({s})'
    if k == '-':
        t, a = [], e
        while a[0] == '-':
            t.append(text(a[2], False))
            a = a[1]
        s = ' - '.join([text(a, True if a[0] == '+' else False)] + t[::-1])
        return s if top else f'({s})'
    if k == '*':
        return f'{text(e[1], False)} * {text(e[2], False)}'
    if k == '/':
        return f'{text(e[1], False)} / {text(e[2], False)}'
    if k == 'sum':
        return f'sum({text(e[1])})'
    if k == 'when':
        return f'[{cond_text(e[1])}] {text(e[2], False)}'
    if k == 'at':
        return f'province {e[1]}: {text(e[2])}'
    if k == 'last':
        return f'last province: {text(e[1])}'
    raise ValueError(e)


def used(e, kind='key', acc=None):
    acc = [] if acc is None else acc
    if isinstance(e, list) and e:
        if e[0] == kind:
            if e[1] not in acc:
                acc.append(e[1])
        elif e[0] != 'num':
            for x in e[1:]:
                used(x, kind, acc)
    return acc


def classify(e):
    if e[0] == 'at':
        return 'province'
    if e[0] == '/' and e[1][0] in ('sum', '+') and e[2][0] in ('sum', '+'):
        return 'weighted_average'
    if e[0] == 'sum':
        x = e[1]
        return 'filtered_sum' if x[0] == 'when' else 'sum'
    return 'constant' if e[0] == 'num' else 'leftover' if e[0] in ('ckey', 'last') else 'mixed'


def cleared(e, zero):
    """keys the event only resets at its very end start the next iteration at 0"""
    if not isinstance(e, list) or not e:
        return e
    if e[0] == 'ckey' and e[1] in zero:
        return ['num', 0.0]
    e = [cleared(x, zero) for x in e]
    if e[0] == '+':
        rest = [x for x in e[1:] if x != ['num', 0.0]]
        return ['num', 0.0] if not rest else rest[0] if len(rest) == 1 else ['+'] + rest
    return e


def names(tree):
    r, codes, out = Run(tree), tree.keys(), {}
    zero = {k for k, v in r.C.items() if v == ['num', 0.0]}
    for t, line, C in r.logs:
        m = re.fullmatch(r'(.*?):\s*\[(?:(\d+)\.)?GV_(\w+)\]', t)
        if not m:
            continue
        name, prov, key = m.group(1).strip(), m.group(2), m.group(3)
        try:
            name = name.encode('latin-1').decode('utf-8')
        except UnicodeError:
            pass
        e = ['at', int(prov), ['key', key]] if prov else C.get(key, ['ckey', key])
        e = cleared(e, zero)
        d = {'line': line, 'var': key, 'code': codes.get(key), 'kind': classify(e), 'expr': text(e), 'ast': e, 'keys': used(e)}
        notes = []
        if e[0] == 'num':
            notes.append(f'Always {num(e[1])}: the event resets this key and never fills it.')
        if e[0] == 'ckey':
            notes.append('The event never sets this key: the log shows whatever was left in it.')
        stale = [k for k in used(e, 'ckey') if e[0] != 'ckey']
        if stale:
            notes.append(f'Not reset at the start of the event, so it carries over from the last iteration: {", ".join(stale)}.')
        tmp = [k for k in d['keys'] if re.search(r'Tmp_?\d*$', k)]
        if tmp:
            notes.append(f'Reads the scratch key {", ".join(tmp)}, which this event does not fill in the provinces: not a real figure.')
        dup = [k for k in d['keys'] if doubled(e, k)]
        if dup:
            notes.append(f'Counted twice in the script: {", ".join(dup)}.')
        if notes:
            d['notes'] = notes
        if name in out:
            notes.append('Logged twice; the first one is used.')
            continue
        out[name] = d
    return out


def doubled(e, k):
    if e[0] == 'sum' and e[1][0] == '+':
        return sum(1 for x in e[1][1:] if used(x) == [k]) > 1
    return any(doubled(x, k) for x in e[1:] if isinstance(x, list) and x)


def build(tree):
    return {'ref': tree.name, 'sha': tree.sha(), 'event': EVENT, 'file': EVENT_FILE,
            'when': 'end of every iteration, after iter was raised by 1 (point n of a graph = state after iteration n)',
            'filter': 'every_province = { limit = { isValidProv = yes } }: owned provinces and colonies except 5154',
            'names': names(tree)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    srctree.add_args(ap)
    ap.add_argument('-o')
    a = ap.parse_args()
    d = build(srctree.from_args(a))
    if a.o:
        with open(a.o, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
            f.write('\n')
    for k, v in d['names'].items():
        print(f"{k:34} {v['kind']:16} {v['expr'][:150]}  {' '.join(v.get('notes', []))}")
