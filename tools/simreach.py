#!/usr/bin/env python3
"""Static map of the simulation script at a git ref: what is reached, who writes and reads which key and in which
order, where random numbers are drawn, and what differs between two refs as far as the sim is concerned.

  simreach.py order <ref> [--force]      key write order -> data/truth/<sha>/order.json (used by compare_truth.py)
  simreach.py random <ref>               every random_* / random effect reached, with its call path
  simreach.py diff <refA> <refB>         reached scripted effects/triggers/events that differ + other changed files

Macros ($x$, [[x] ...]) are expanded with the real arguments; conditions are NOT evaluated, so "reached" means
"can be reached". Order = order of execution in the script text (first iteration).
"""
import argparse, collections, hashlib, io, json, os, re, subprocess, sys, tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from popinit import REPO, SRC, TRUTH, git, resolve

SETUP = ['POP_StartUp.021', 'distance_calc.1', 'POP_Rugged.001', 'POP_Setup.001', 'POP_StartUp.001', 'POP_StartUp.002',
         'POP_StartUp.003', 'POP_StartUp.004', 'POP_StartUp.005', 'POP_DG.001', 'POP_StartUp.006']
LOOP, FINAL = 'POP_StartUp.007', 'POP_StartUp.008'
WRITE = {'set_key', 'change_key', 'subtract_key', 'multiply_key', 'divide_key', 'export_to_key'}
READ = {'check_key', 'is_key_equal'}
SCOPES = {'ROOT', 'PREV', 'FROM', 'THIS', 'PREV_PREV', 'owner', 'emperor', 'capital', 'controller', 'overlord'}
_tok = re.compile(r'"[^"\n]*"?|\[\[[^\]]*\]|\]|[{}]|[<>!]=|=|<|>|[^\s{}=<>"#\[\]]+(?:\[[^\]\s]*\][^\s{}=<>"#\[\]]*)*|#[^\n]*')
_par = re.compile(r'\$(\w+)\$')
sys.setrecursionlimit(100000)


def parse(text):
    """-> [(key, value | [children] | None)]; key None = anonymous block, '[[x]' = conditional block"""
    t = [x for x in _tok.findall(text) if x[0] != '#']
    i, n = 0, len(t)

    def blk(end):
        nonlocal i
        out = []
        while i < n and t[i] != end:
            k = t[i]
            i += 1
            if k in '}]':
                continue
            if k.startswith('[['):
                out.append((k, blk(']')))
                i += 1
            elif k == '{':
                out.append((None, blk('}')))
                i += 1
            elif i < n and t[i] in ('=', '<=', '>=', '!=', '<', '>'):
                i += 1
                if i >= n:
                    break
                if t[i] == '{':
                    i += 1
                    out.append((k, blk('}')))
                else:
                    out.append((k, t[i]))
                i += 1
            else:
                out.append((k, None))
        return out
    return blk(None)


class Source:
    """scripted effects/triggers and events of a ref"""

    def __init__(self, ref):
        self.defs, self.events, self.where, self._par = {}, {}, {}, {}
        tar = subprocess.run(['git', '-C', REPO, 'archive', ref, SRC + 'common/scripted_effects',
                              SRC + 'common/scripted_triggers', SRC + 'events', ':!' + SRC + 'events/00-POP_Init*'],
                             check=True, stdout=subprocess.PIPE).stdout
        t = tarfile.open(fileobj=io.BytesIO(tar))
        for m in sorted(t.getmembers(), key=lambda m: m.name.lower()):
            if not m.name.endswith('.txt'):
                continue
            f = m.name[len(SRC):]
            for k, v in parse(t.extractfile(m).read().decode('latin-1')):
                if not isinstance(v, list):
                    continue
                if 'common/' in f:
                    self.defs[k], self.where[k] = v, f
                elif k in ('country_event', 'province_event'):
                    i = next((b for a, b in v if a == 'id' and isinstance(b, str)), None)
                    if i and i not in self.events:
                        self.events[i], self.where['E:' + i] = v, f

    def params(self, name):
        if name not in self._par:
            r = set()

            def w(b):
                for k, v in b:
                    for x in (k, v):
                        if isinstance(x, str):
                            r.update(_par.findall(x))
                            if x.startswith('[['):
                                r.add(x[2:-1].lstrip('!'))
                    if isinstance(v, list):
                        w(v)
            w(self.defs[name])
            self._par[name] = frozenset(r)
        return self._par[name]


class Walker:
    """walks blocks in script order; subclasses / callbacks get every key access and primitive"""

    def __init__(self, src, leaf_keys=True):
        self.src, self.leaf = src, leaf_keys
        self.reset()
        self.reached, self.reached_events = set(), set()

    def reset(self):
        self.memo, self.fired = set(), set()

    def key(self, op, name, path): ...
    def prim(self, k, v, env, path): ...

    def event(self, i, path):
        if i in self.fired:
            return
        self.fired.add(i)
        self.reached_events.add(i)
        for k, v in self.src.events.get(i, ()):
            if k in ('immediate', 'option', 'after', 'trigger') and isinstance(v, list):
                self.walk(v, {}, path + ('E:' + i,))

    @staticmethod
    def sub(x, env):
        return _par.sub(lambda m: env.get(m[1], m[0]), x) if isinstance(x, str) and '$' in x else x

    def walk(self, block, env, path):
        for k, v in block:
            if k is None:
                if isinstance(v, list):
                    self.walk(v, env, path)
                continue
            if k.startswith('[['):
                p = k[2:-1]
                if (p.lstrip('!') in env) != p.startswith('!'):
                    self.walk(v, env, path)
                continue
            k = self.sub(k, env)
            if self.leaf and (k in WRITE or k in READ) and isinstance(v, list):
                a = {self.sub(x, env): self.sub(y, env) for x, y in v if isinstance(y, str)}
                lhs, rhs = a.get('lhs'), a.get('which')
                if rhs and rhs not in SCOPES and not rhs.startswith('event_target'):
                    self.key('read', rhs, path)
                if lhs:
                    self.key('set' if k in ('set_key', 'export_to_key') else 'change' if k in WRITE else 'read', lhs, path)
                continue
            if k in self.src.defs:
                self.reached.add(k)
                e = {}
                if isinstance(v, list):
                    ps = self.src.params(k)
                    e = {self.sub(a, env): self.sub(c, env) for a, c in v if isinstance(a, str) and isinstance(c, str)}
                    e = {a: c for a, c in e.items() if a in ps}
                m = (k, frozenset(e.items()))
                if m not in self.memo:
                    self.memo.add(m)
                    self.walk(self.src.defs[k], e, path + (k,))
                continue
            self.prim(k, v, env, path)
            if k in ('country_event', 'province_event'):
                i = self.sub(next((c for a, c in v if a == 'id'), None) if isinstance(v, list) else v, env)
                self.event(i, path)
            elif isinstance(v, list):
                self.walk(v, env, path)


def _iter_label(v):
    vals = []

    def w(b):
        for k, x in b:
            if k in READ and isinstance(x, list) and ('lhs', 'iter') in x:
                vals.append(dict((a, c) for a, c in x if isinstance(c, str)).get('value', '?'))
            elif isinstance(x, list):
                w(x)
    w(next((x for k, x in v if k == 'limit'), []))
    return 'iter ' + ','.join(vals[:3]) + (',..' if len(vals) > 3 else '') if vals else None


def steps(src):
    """[(phase, label, block)] in the order the game runs them"""
    ev = lambda i: [('country_event', i)]
    out = [('setup', i, ev(i)) for i in SETUP]

    def body(b):
        for k, v in b:
            if k == 'while':
                return v
            if isinstance(v, list):
                r = body(v)
                if r:
                    return r
    for k, v in body(src.events[LOOP]):
        if k == 'limit':
            continue
        if k == 'country_event':
            out.append(('iter', v if isinstance(v, str) else dict(v)['id'], [(k, v)]))
            continue
        lab = _iter_label(v) if isinstance(v, list) else None
        if lab:                      # split the milestone block: its children have their own iter conditions
            rest = [x for x in v if not (x[0] in ('if', 'else_if') and _iter_label(x[1]))]
            out.append(('iter', f'007 {k} [{lab}]', [(k, rest)]))
            out += [('iter', f'007 {lab} > {_iter_label(x[1])}', [x]) for x in v
                    if x[0] in ('if', 'else_if') and _iter_label(x[1])]
        else:
            out.append(('iter', f'007 {k}', [(k, v)]))
    out += [('final', f'008 {k} {v if isinstance(v, str) else dict((a, c) for a, c in v if isinstance(c, str)).get("id", "")}'
             .strip(), [(k, v)]) for k, v in next(v for k, v in src.events[FINAL] if k == 'immediate') if k != 'log']
    return out


def key_order(src):
    """key -> {first: running number of the first write, set/change/read steps, writers}"""
    out, n = {}, 0

    class W(Walker):
        def key(self, op, name, path):
            nonlocal n
            d = out.get(name)
            if d is None:
                d = out[name] = {'first': None, 'write': [], 'read': [], 'writers': [], 'access': {}}
            d['access'].setdefault(self.step, op)          # first access in the step: read/change = needs an old value
            if op != 'read':
                if d['first'] is None:
                    d['first'] = n
                    n += 1
                if not d['write'] or d['write'][-1] != self.step:
                    d['write'].append(self.step)
                w = path[-1] if path else self.label
                if w not in d['writers'] and len(d['writers']) < 12:
                    d['writers'].append(w)
            if op != 'set' and (not d['read'] or d['read'][-1] != self.step):
                d['read'].append(self.step)
    w = W(src)
    st = steps(src)
    for i, (_ph, lab, block) in enumerate(st):
        w.step, w.label = i, lab
        w.reset()
        w.walk(block, {}, ())
    phase = [p for p, _l, _b in st]
    for d in out.values():
        d['write'] = [*dict.fromkeys(d['write'])]
        ph = {phase[s] for s in d['write']}
        it = [(s, o) for s, o in sorted(d['access'].items()) if phase[s] == 'iter']
        d['phases'] = [p for p in ('setup', 'iter', 'final') if p in ph]
        # first touched by a read or += in the iteration and written there too: the last iteration's value is used
        d['carried'] = bool(it and it[0][1] != 'set' and 'iter' in ph)
        del d['access']
    return {'steps': [[p, l] for p, l, _b in st], 'keys': out}


def load_order(ref, force=False):
    sha = resolve(ref)
    path = os.path.join(TRUTH, sha, 'order.json')
    if force or not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        d = key_order(Source(sha))
        with open(path + '.tmp', 'w') as f:
            json.dump(d, f)
        os.replace(path + '.tmp', path)
        return d
    return json.load(open(path))


def randoms(src):
    hits = collections.OrderedDict()

    class W(Walker):
        def prim(self, k, v, env, path):
            if k.startswith('random') or k == 'define_ruler':
                hits.setdefault((k, path[-1]), []).append(path)
    w = W(src)
    for i in SETUP + [LOOP, FINAL]:
        w.event(i, ())
    return hits


def fingerprint(ref):
    """{reached name: hash of its body without log lines}, {other sim relevant file: blob}"""
    src = Source(ref)
    w = Walker(src)
    for i in SETUP + [LOOP, FINAL]:
        w.event(i, ())
    strip = lambda b: [(k, strip(v) if isinstance(v, list) else v) for k, v in b if k != 'log']
    h = lambda b: hashlib.md5(repr(strip(b)).encode()).hexdigest()
    d = {k: h(src.defs[k]) for k in w.reached}
    d |= {'E:' + k: h([x for x in src.events[k] if isinstance(x[1], list)]) for k in w.reached_events if k in src.events}
    files = {}
    for line in git('ls-tree', '-r', '-z', ref, SRC + 'common/', SRC + 'history/', SRC + 'map/').decode('utf-8', 'replace').split('\0'):
        if line:
            a, p = line.split('\t')
            if 'common/scripted_' not in p:
                files[p[len(SRC):]] = a.split()[2]
    return d, files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['order', 'random', 'diff'])
    ap.add_argument('refs', nargs='+')
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    if a.cmd == 'order':
        d = load_order(a.refs[0], a.force)
        ks = [k for k in d['keys'].values() if k['first'] is not None]
        print(len(d['steps']), 'steps,', len(ks), 'keys written,', sum(k['phases'] == ['setup'] for k in ks), 'only in setup,',
              sum(k['phases'] == ['final'] for k in ks), 'only in finalise,', sum(k['carried'] for k in ks), 'carried between iterations')
    elif a.cmd == 'random':
        for (k, owner), paths in randoms(Source(a.refs[0])).items():
            print(f'{k:24} in {owner:32} via {" > ".join(paths[0])}  (+{len(paths) - 1} more)')
    else:
        (da, fa), (db, fb) = fingerprint(a.refs[0]), fingerprint(a.refs[1])
        d = sorted(k for k in da.keys() | db.keys() if da.get(k) != db.get(k))
        f = sorted(k for k in fa.keys() | fb.keys() if fa.get(k) != fb.get(k))
        print(len(d), 'reached definitions differ:', *d)
        print(len(f), 'other files differ:', *f, sep='\n  ')


if __name__ == '__main__':
    main()
