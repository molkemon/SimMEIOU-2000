"""What the script costs: milliseconds per game year for every scripted effect, trigger and event of a MEIOU version, on plain EU4 1.37.5.

    python -m simlab.cost SRC [--map MAP] [--profile PROFILE] [-o FILE]
    python -m simlab.cost calibrate SRC --profile PROFILE --functions RUN.json [--often RUN.json] [--before RUN.json] --version TEXT       writes knobs/cost.json

Three sources, the best one wins; `how` says which:
- measured: every call of an effect and every event was timed in the running game (knobs/cost.json, bench.py --record-functions of the parent project).
  Holds as long as the script of the function is the same (its mark in the code map).
- counted: the engine (`simlab-engine profile`) counted the work in the start simulation; the weights of knobs/cost.json turn it into time.
- estimated: the script was read, with the usual size of its loops, and the same weights.
A trigger cannot be timed by itself: the time of an effect is divided between its own statements and the triggers it asks, by counted or estimated work.
A function that did not run in the measured years has `per: 'run'` and the time of one call. A changed or new function changes the totals of all that call it."""
import argparse, collections, json, math, re, sys
from pathlib import Path

from . import codemap

ROOT = Path(__file__).resolve().parents[2]
CALIBRATION = ROOT / 'knobs/cost.json'
KINDS = ('arith', 'check', 'scope', 'modifier', 'idle', 'flag', 'export', 'event', 'other')
START = (100, 100, 50, 5e4, 3e4, 50, 5e3, 5e3, 100)          # nanoseconds, where the search for the weights begins
TIMED = {'effect', 'event', 'on_action'}                    # what a marker can stand around
ASKED = {'effect', 'trigger', 'event', 'decision', 'on_action', 'disaster'}
VARIABLE = re.compile(r'(set|change|subtract|multiply|divide|sqrt|round|modulo)_variable\Z')
FLAG = re.compile(r'(set|clr)_\w+_flag\Z|save_(global_)?event_target_as\Z|clear_global_event_target\Z')
MODIFIER = re.compile(r'(add|remove|extend)_(permanent_)?(province|country|ruler|consort|heir)_(triggered_)?modifier\Z')
LOOP = re.compile(r'(every|any|all|random)_(\w+)\Z')
NOTHING = {'log', 'custom_tooltip', 'tooltip', 'custom_trigger_tooltip', 'id', 'title', 'desc', 'picture', 'hidden', 'is_triggered_only', 'name', 'fire_only_once', 'factor', 'chance', 'highlight', 'major', 'amount', 'on_trigger',
           'mean_time_to_happen', 'ai_will_do', 'goto', 'window'}
CONDITION = {'limit', 'trigger', 'potential', 'allow', 'AND', 'OR', 'NOT', 'calc_true_if', 'hidden_trigger', 'custom_trigger_tooltip', 'ai_chance'}


class Static:
    """work of one call, read from the script: self.own[item] = kinds, self.calls[item] = {item: calls per call}"""

    def __init__(self, mod, sizes):
        self.mod, self.size = mod, sizes
        self.at = {id(x['body']): i for i, x in enumerate(mod.items)}
        self.own, self.calls = {}, {}

    def item(self, i):
        if i not in self.own:
            self.k, self.c = [0.0] * len(KINDS), collections.Counter()
            self.block(self.mod.items[i]['body'], 1.0, self.mod.items[i]['kind'] == 'trigger', 0)
            self.own[i], self.calls[i] = self.k, dict(self.c)
        return self.own[i], self.calls[i]

    def add(self, kind, n):
        self.k[KINDS.index(kind)] += n

    def block(self, body, n, asks, depth):
        """asks: conditions stand here. Of several conditions the later ones are asked less often: the first that fails ends the list"""
        if depth > 80 or n < 1e-9:
            return
        s, before = self.size, False
        for k, v, _ in body:
            lst = isinstance(v, list)
            if k is None:
                if lst:
                    self.block(v, n, asks, depth + 1)
                continue
            if k.startswith('[['):
                self.block(v, n * 0.5, asks, depth + 1)
                continue
            if k in NOTHING:
                continue
            here = n
            if asks and k not in CONDITION:
                n *= s['next']
            if k in self.mod.defs:
                self.c[self.mod.defs[k]] += here
            elif k in codemap.EVENTS:
                e = codemap.child(v, 'id') if lst else v
                self.add('event', here)
                if e in self.mod.events:
                    self.c[self.mod.events[e]] += here
            elif k.startswith('export_'):
                self.add('export', here)
            elif k in codemap.WRITE or k in codemap.VAR_READ and not k.startswith(('check', 'is_')) or k in codemap.VAR_WRITE or VARIABLE.match(k):
                self.add('arith', here)
            elif FLAG.match(k):
                self.add('flag', here)
            elif MODIFIER.match(k):
                self.add('modifier', here * s['changed'])
                self.add('idle', here * (1 - s['changed']))
            elif k in ('if', 'else_if', 'else'):
                stays = here if k == 'if' or not before else left                                    # noqa: F821 (set by the `if` before)
                lim = [x for x in v if x[0] == 'limit'] if lst else []
                self.block(lim, stays, False, depth + 1)
                self.block([x for x in v if x[0] != 'limit'] if lst else [], stays * (s['if'] if lim else 1), asks, depth + 1)
                left = stays * (1 - s['if'])
                before = True
                continue
            elif k == 'while' and lst:
                self.block([x for x in v if x[0] == 'limit'], here * s['while'], False, depth + 1)
                self.block([x for x in v if x[0] != 'limit'], here * s['while'], asks, depth + 1)
            elif lst and ((m := LOOP.match(k)) or k in self.mod.groups or k in ('area', 'region')):
                name = m[2] if m else 'group'
                many = s['loops'].get(name, s['loops']['other'])
                lim = [x for x in v if x[0] == 'limit']
                share = 1 if not lim else s['flagged'] if asks_flag(lim) else s['limit']
                if m and m[1] in ('any', 'all'):
                    self.add('scope', here * many * 0.5)
                    self.block(v, here * many * 0.5, True, depth + 1)
                else:
                    self.add('scope', here * many)
                    self.block(lim, here * many, False, depth + 1)
                    self.block([x for x in v if x[0] != 'limit'], here * (min(1, many) if m and m[1] == 'random' else many * share), asks, depth + 1)
            elif k == 'random_list' and lst:
                w = [(float(a), b) for a, b, _ in v if a and re.fullmatch(r'\d+(\.\d+)?', a) and isinstance(b, list)]
                self.add('other', here)
                for a, b in w:
                    self.block(b, here * a / (sum(x for x, _ in w) or 1), asks, depth + 1)
            elif k == 'random' and lst:
                c = codemap.child(v, 'chance')
                self.block(v, here * (float(c) / 100 if isinstance(c, str) and re.fullmatch(r'\d+(\.\d+)?', c) else 0.5), asks, depth + 1)
            elif k == 'trigger_switch' and lst:
                b = [x for x in v if isinstance(x[1], list)]
                self.add('check', here * len(b) / 2)
                for _, x, _ in b:
                    self.block(x, here / len(b), asks, depth + 1)
            elif k == 'option' and lst:
                self.block(v, here / max(1, sum(x[0] == 'option' for x in body)), asks, depth + 1)
            elif k in ('events', 'random_events') and lst:
                for x, y, _ in v:
                    for e in (x, y):
                        if e in self.mod.events:
                            self.c[self.mod.events[e]] += here if k == 'events' else here / len(v)
            elif k in CONDITION and lst:
                self.block(v, here, True, depth + 1)
            elif lst and (k in codemap.SAME or k in ('on_start', 'on_end', 'on_monthly', 'effect')):
                self.block(v, here, asks, depth + 1)
            elif lst and (k in codemap.C_SCOPES or k in codemap.P_SCOPES or k.isdigit() or k.startswith('event_target:') or k.upper() in ('ROOT', 'PREV', 'PREV_PREV', 'FROM', 'THIS') or codemap.TAG.match(k)):
                self.add('scope', here)
                self.block(v, here, asks, depth + 1)
            else:
                self.add('check' if asks or k.startswith(('check_', 'is_', 'has_')) else 'other', here)


def asks_flag(body):
    """`has_province_flag = Update` in a limit: something marks the few that have work"""
    return any(k is not None and re.match(r'has_\w+_flag\Z', k) or k != 'NOT' and isinstance(v, list) and asks_flag(v) for k, v, _ in body)


def order(n, calls):
    """callers before what they call; a circle (events that call themselves) is cut where it closes"""
    state, out = [0] * n, []
    for r in range(n):
        if state[r]:
            continue
        todo = [(r, iter(calls(r)))]
        state[r] = 1
        while todo:
            i, it = todo[-1]
            j = next((j for j in it if not state[j]), None)
            if j is None:
                state[i] = 2
                out.append(i)
                todo.pop()
            else:
                state[j] = 1
                todo.append((j, iter(calls(j))))
    return out[::-1]


class Model:
    """work of one call of every definition in milliseconds: counted by the engine where it came by, else read from the script"""

    def __init__(self, src, cal, profile=None, like=None):
        self.mod = like.mod if like else codemap.Mod(src)
        self.items, self.w = self.mod.items, [cal['weights'][k] for k in KINDS]
        self.static = like.static if like else Static(self.mod, cal['static'])
        self.name = {}
        for i, x in enumerate(self.items):
            if x['kind'] in ASKED:
                self.name.setdefault(('event:' if x['kind'] == 'event' else '') + x['name'], i)
        self.runs, self.kinds, self.links = collections.Counter(), {}, {}      # from the engine: calls, own work and calls to others, per part of the year
        for part in ('year', 'final', 'start'):                                # a function of the yearly loop is counted there, not at the start
            have = set(self.runs)
            for x in (profile or {}).get(part, {}).values():
                for name, (n, own, _) in x['defs'].items():
                    i = self.name.get(name)
                    if i is None or i in have or not n and not any(own):
                        continue
                    self.runs[i] += n
                    k = self.kinds.setdefault(i, [0.0] * len(KINDS))
                    for a, b in enumerate(own):
                        k[a] += b
                for a, b, n, _ in x['calls']:
                    i, j = self.name.get(a), self.name.get(b)
                    if i is not None and j is not None and i not in have:
                        self.links.setdefault(i, collections.Counter())[j] += n
        self.runs = {i: n for i, n in self.runs.items() if n > 0}
        self.memo = {}

    def counted(self, i):
        return i in self.runs

    def own(self, i):
        """kinds of one call"""
        if i in self.runs:
            return [x / self.runs[i] for x in self.kinds[i]]
        return self.static.item(i)[0]

    def calls(self, i):
        """{item: calls per call}"""
        if i in self.runs:
            return {j: n / self.runs[i] for j, n in self.links.get(i, {}).items() if n}
        return self.static.item(i)[1]

    def ms(self, kinds):
        return sum(a * b for a, b in zip(kinds, self.w)) / 1e6

    def total(self, i, stop=lambda j: False, path=()):
        """kinds of one call with everything it calls, without what `stop` names"""
        key = (i, stop)
        if key not in self.memo:
            k = list(self.own(i))
            if len(path) < 60:
                for j, n in self.calls(i).items():
                    if j not in path and j != i and not stop(j) and self.items[j]['kind'] != 'event':        # an event runs by itself, often years later
                        for a, b in enumerate(self.total(j, stop, (*path, i))):
                            k[a] += n * b
            self.memo[key] = k
        return self.memo[key]


def build(src, codes, profile=None, calibration=None):
    """{version, items: {item of the map: {n, own, total, how, per?, kinds?}}, totals, calibration}. own, total: ms per game year (per: 'run' = ms of one call,
    the function did not run in the measured years); n: calls per year; kinds: its own statements per year (per call) by kind of work"""
    cal = calibration if isinstance(calibration, dict) else json.loads(Path(calibration or CALIBRATION).read_text('utf-8'))
    m = Model(Path(src), cal, profile)
    read = Model(None, cal, like=m)                          # the same from the script alone
    number = {(x[0], x[1], codes['files'][x[2]], x[3]): n for n, x in enumerate(codes['items'])}
    item = {i: number.get((x['name'], x['kind'], x['file'], x['line'])) for i, x in enumerate(m.items) if x['kind'] in ASKED}
    marks = codes.get('marks', {})
    table, quiet = cal['functions'], set(cal.get('quiet', ()))
    known = {i: table[k] for i, x in enumerate(m.items) if (k := f"{x['kind']} {x['name']}") in table}
    same = {i for i, t in known.items() if t[3] == (marks.get(str(item.get(i))) or codemap.mark(m.items[i]['body']))}
    often = {i for i, t in known.items() if t[6]}           # too short and too frequent to be timed in the same run as their callers
    timed = lambda i: m.items[i]['kind'] in TIMED and i not in often      # noqa: E731
    slept = {i for i, x in enumerate(m.items) if i not in known and label(x) in quiet}       # was in the measured version and never ran, or has nothing that takes time
    n_, own, total, hows, spare = {}, {}, {}, {}, collections.Counter()
    runs, firm = collections.Counter(), collections.Counter()                 # calls, and those of them that were counted or measured
    change = {}                                              # what a changed or new function takes more than when it was measured
    asked = [i for i, x in enumerate(m.items) if x['kind'] in ASKED]
    for i in order(len(m.items), lambda i: m.calls(i) if m.items[i]['kind'] in ASKED else ()):
        if m.items[i]['kind'] not in ASKED:
            continue
        t, model = known.get(i), m.counted(i)
        sure = model and (not runs[i] or firm[i] > runs[i] / 2)
        if timed(i):
            n = t[0] if t else 0 if i in slept else runs[i]
            part = {j: c * m.ms(m.total(j, timed)) for j, c in m.calls(i).items() if not timed(j)}
            mine = m.ms(m.own(i))
            whole = mine + sum(part.values())               # calculated, without the functions that are timed themselves
            if t:
                time, hows[i] = t[1], 'measured'
                if i not in same:
                    now, then = (whole, t[4]) if model and t[4] else (read.ms(read.total(i, timed)), t[5])
                    time *= min(20, max(0.05, now / then)) if now and then else 1
                    hows[i] = 'counted' if model and t[4] else 'estimated'
                    change[i] = time - t[1]
            else:
                time, hows[i] = n * whole, 'counted' if sure else 'estimated'
                if n:
                    change[i] = time
        else:
            n, time = runs[i], spare[i]
            part = {j: c * m.ms(m.total(j, timed)) for j, c in m.calls(i).items() if not timed(j)}
            mine = m.ms(m.own(i))
            whole = mine + sum(part.values())
            hows[i] = 'counted' if sure else 'estimated'
            total[i] = time
            if i in often and i in same:
                n, hows[i] = t[0], 'measured'
                total[i] = t[2]
        n_[i] = n
        own[i] = time * mine / whole if whole else time
        if i in often and i in same:
            own[i] = t[1] * (mine / whole if whole else 1)
        for j, x in part.items():
            spare[j] += time * x / whole if whole else 0
        for j, c in m.calls(i).items():
            runs[j] += n * c
            firm[j] += n * c if model and hows[i] != 'estimated' else 0
    # totals: measured ones move by what changed below them, new ones are added up
    share = collections.defaultdict(dict)
    for i in asked:
        for j, c in m.calls(i).items():
            if runs[j]:
                share[i][j] = min(1.0, n_[i] * c / runs[j])
    moved = {}
    for i in reversed(order(len(m.items), lambda i: m.calls(i) if m.items[i]['kind'] in ASKED else ())):
        if m.items[i]['kind'] in ASKED and timed(i):
            moved[i] = change.get(i, 0) + sum(moved.get(j, 0) * s for j, s in share[i].items())
            if i in known:
                total[i] = max(own[i], known[i][2] + moved[i])
            else:
                total[i] = change.get(i, 0) + sum(total.get(j, 0) * s for j, s in share[i].items() if timed(j))
    into = collections.defaultdict(dict)                     # function -> caller -> ms a year
    callers = collections.defaultdict(dict)
    for i in asked:
        for j, s in share[i].items():
            callers[j][i] = s
    for j, by in callers.items():
        for i, x in split(total[j], by, None if m.items[j]['kind'] == 'event' else lambda i: total[i] - own[i]).items():
            if item[i] is not None and x >= 0.05:
                into[j][item[i]] = tidy(x)
    out, sums, yearly = {}, collections.Counter(), set(census(m.mod))
    for i in asked:
        if item[i] is None:
            continue
        k = m.own(i)
        if n_[i] > 1e-6:
            sums[hows[i]] += own[i]
            r = {'n': tidy(n_[i]), 'own': tidy(own[i]), 'total': tidy(max(total[i], own[i])), 'how': hows[i], 'kinds': {a: tidy(b * n_[i]) for a, b in zip(KINDS, k) if b * n_[i] >= 0.05}}
            if into[i]:
                r['by'] = dict(sorted(into[i].items(), key=lambda v: -v[1])[:40])
        else:
            r = {'n': 0, 'own': tidy(m.ms(k)), 'total': tidy(m.ms(m.total(i))), 'how': 'counted' if m.counted(i) else 'estimated', 'per': 'run', 'kinds': {a: tidy(b) for a, b in zip(KINDS, k) if b >= 0.05}}
            if r['how'] == 'estimated' and r['total'] > 1000:                 # loops in loops, guessed: no time is better than a wild one
                continue
        out[item[i]] = r
    return {'version': 1, 'items': {str(n): out[n] for n in sorted(out)},
            'totals': {'ms': tidy(sum(sums.values())), **{k: tidy(sums[k]) for k in ('measured', 'counted', 'estimated')}, 'census': tidy(sum(total[i] for i in asked if m.items[i]['kind'] == 'event' and m.items[i]['name'] in yearly and n_[i])),
                       'changed': sorted(m.items[i]['name'] for i in known if i not in same), 'new': sorted(m.items[i]['name'] for i in change if i not in known)},
            'calibration': {k: v for k, v in cal.items() if k not in ('functions', 'quiet')}}


def split(ms, by, most):
    """shares `ms` out among callers {caller: share of the calls}. most(caller): what it takes itself for all it calls; what does not fit there goes to the others"""
    out, open_, left = {}, {i: s for i, s in by.items() if s > 0}, ms * min(1.0, sum(by.values()))
    while open_ and left > 1e-9:
        whole = sum(open_.values())
        full = {i for i, s in open_.items() if most and left * s / whole > max(0.0, most(i)) + 1e-9}
        if not full:
            return out | {i: left * s / whole for i, s in open_.items()}
        for i in full:
            out[i] = max(0.0, most(i))
            left -= out[i]
            del open_[i]
    return out


def census(mod):
    """the events of the yearly calculation: what the calendar (common/disasters/pulse_system.txt) starts in January, without the monthly ones"""
    def events(b, days=99):
        for k, v, _ in b:
            if k in codemap.EVENTS and isinstance(v, list):
                if int(codemap.child(v, 'days') or 0) <= days:
                    yield codemap.child(v, 'id')
            elif isinstance(v, list) and k != 'if':          # `if`: several players, the same events on other days
                yield from events(v, days)
    for x in mod.items:
        if x['kind'] == 'disaster':
            for _, b, _ in codemap.child(x['body'], 'on_monthly') or ():
                months = {k: v for k, v, _ in b if isinstance(v, list)} if isinstance(b, list) else {}
                if '00' in months and '06' in months:
                    late = set(events(months['06']))
                    return [e for e in dict.fromkeys(events(months['00'], 2)) if e and e not in late]
    return []


def tidy(x):
    return float(f'{x:.4g}') if abs(x) < 1000 else round(x)


# ---- calibration: the weights and the table of measured functions

def years(run, extra=0.0):
    """{name: [calls, own ms, total ms]} per year, the mean of the measured years; the options of an event belong to it. And the single years.
    extra: ms that a marker takes in the middle of other script beyond what it takes in an empty loop"""
    each = []
    for y in run['years'][:max(1, run.get('whole', 99))]:
        out = {}
        for k, v in y.items():
            base, _, part = k.partition('#')
            r = out.setdefault(base, [0, 0.0, 0.0])
            r[0] += 0 if part and base in y else v[0]
            r[1] += max(0, v[1] - extra * (v[0] + v[3]))
            r[2] += max(0, v[2] - extra * (v[0] + 2 * v[4]))
        each.append(out)
    names = {k for y in each for k in y}
    return {k: [sum(y.get(k, (0, 0, 0))[a] for y in each) / len(each) for a in range(3)] for k in names}, each


def extra_of(run, often):
    """two runs with different numbers of markers around the same script: what a marker really takes, in ms"""
    a, b, d = run['years'][0], often['years'][0], []
    for k, p in a.items():
        q = b.get(k)
        if q and p[2] > 20 and abs(q[0] / p[0] - 1) < 0.02 and (more := 2 * (q[4] / q[0] - p[4] / p[0])) > 0.5:
            d.append((q[2] / q[0] - p[2] / p[0]) / more)
    return sorted(d)[len(d) // 2] if d else 0.0


def label(x):
    return ('event:' if x['kind'] == 'event' else 'on_action:' if x['kind'] == 'on_action' else '') + x['name']


def calibrate(src, profile, run, often, cal, before=None):
    """weights from the effects that the game and the engine both ran. run: the measured years; often: a run in which the shortest functions were marked too;
    before: a run of the year before, for what does not happen every year"""
    import numpy as np
    extra = extra_of(run, often) if often else 0.0
    mean, each = years(run, extra)
    more, _ = years(often, extra) if often else ({}, None)
    if before:
        last = years({'years': before['years'][-1:]}, extra)[0]
        for k in {*mean, *last}:
            if not all(k in y for y in each):
                mean[k] = [(mean.get(k, (0, 0, 0))[a] * len(each) + last.get(k, (0, 0, 0))[a]) / (len(each) + 1) for a in range(3)]
    m = Model(Path(src), {**cal, 'weights': dict.fromkeys(KINDS, 1.0)}, profile)
    names = {i: label(x) for i, x in enumerate(m.items) if x['kind'] in TIMED}
    frequent = {i for i, k in names.items() if k not in mean and k in more or k in run['left']}
    timed = lambda i: m.items[i]['kind'] in TIMED and i not in frequent      # noqa: E731
    rows, ms, at = [], [], []
    for i, k in names.items():
        t = mean.get(k)
        if t and timed(i) and m.counted(i) and t[1] >= 0.5 and t[0] >= 1:
            rows.append([x / 1e6 for x in m.total(i, timed)]), ms.append(t[1] / t[0]), at.append(i)
    a, b = np.array(rows), np.array(ms)
    n = np.array([mean[names[i]][0] for i in at])
    x = fit(a, b, np.sqrt(np.minimum(b * n, 200)), START)
    r = np.log(np.maximum(a @ x, 1e-12) / b)
    cal['weights'] = {k: round(float(v), 1) for k, v in zip(KINDS, x)}
    m.w, m.memo = [cal['weights'][k] for k in KINDS], {}
    read = Model(None, cal, like=m)
    table = {}
    for i, k in names.items():
        t, frequently = mean.get(k), i in frequent
        t = more.get(k) if frequently else t
        if not t or not t[0]:
            continue
        counted = m.ms(m.total(i, timed)) if m.counted(i) else 0
        table[f"{m.items[i]['kind']} {m.items[i]['name']}"] = [tidy(t[0]), tidy(t[1]), tidy(t[2]), codemap.mark(m.items[i]['body']), tidy(counted), tidy(read.ms(read.total(i, timed))), int(frequently)]
    cal['functions'] = dict(sorted(table.items()))
    cal['quiet'] = sorted({k for i, k in names.items() if f"{m.items[i]['kind']} {m.items[i]['name']}" not in table})
    err = np.abs(r)
    size = b * n
    cal['error'] = {'functions': len(b), 'typical_factor': round(float(np.exp(np.median(err))), 2), 'within_factor_2': round(float((err < math.log(2)).mean()), 2),
                    'time_within_factor_2': round(float(size[err < math.log(2)].sum() / size.sum()), 2)}
    off = [abs(math.log(t[5] / (t[1] / t[0]))) for t in table.values() if t[1] >= 0.5 and t[5] > 0 and not t[6]]
    if off:                                                 # the same for what is only read from the script
        cal['error'] |= {'read_functions': len(off), 'read_typical_factor': round(math.exp(sorted(off)[len(off) // 2]), 2), 'read_within_factor_3': round(sum(x < math.log(3) for x in off) / len(off), 2)}
    if len(each) > 1:
        two = [(y.get(k, (0, 0, 0))[2], z.get(k, (0, 0, 0))[2]) for y, z in [each[:2]] for k in mean]
        cal['error']['years_ms'] = [round(sum(v[1] for v in y.values())) for y in each]
        cal['error']['year_to_year_factor'] = round(math.exp(float(np.median([abs(math.log(p / q)) for p, q in two if p > 5 and q > 5] or [0]))), 2)
    points = sorted(((names[i].removeprefix('event:'), round(float(p), 1), round(float(q), 1)) for i, p, q in zip(at, size, (a @ x) * n)), key=lambda v: -v[1])
    cal['points'] = [list(p) for p in points[:40]]
    cal['marker_ns'] = [run['pair_ns'], round(extra * 1e6)]
    return cal


def fit(a, b, size, start):
    """weights x so that a @ x comes close to b as a factor: the least sum of |log(calculated / measured)|, by going along one weight after the other.
    A few functions that do something else in the game than in the simulation do not pull it away"""
    import numpy as np
    x = np.array(start, float)
    far = lambda x: float((size * np.abs(np.log(np.maximum(a @ x, 1e-12) / b))).sum())      # noqa: E731
    best, step = far(x), 4.0
    while step > 1.01:
        moved = False
        for k in range(len(x)):
            for f in (step, 1 / step):
                y = x.copy()
                y[k] = min(1e6, max(1.0, y[k] * f))
                if (d := far(y)) < best * (1 - 1e-6):
                    x, best, moved = y, d, True
        if not moved:
            step = step ** 0.5
    return x


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src', nargs='+')
    ap.add_argument('--map')
    ap.add_argument('--profile')
    ap.add_argument('--functions')
    ap.add_argument('--often')
    ap.add_argument('--before')
    ap.add_argument('--version', default='')
    ap.add_argument('--top', type=int, default=0)
    ap.add_argument('-o', '--out')
    a = ap.parse_args()
    read = lambda p: json.loads(Path(p).read_text('utf-8')) if p else None      # noqa: E731
    if a.src[0] == 'calibrate':
        cal = calibrate(a.src[1], read(a.profile), read(a.functions), read(a.often), read(CALIBRATION), read(a.before))
        cal['measured'] = a.version or cal.get('measured', '')
        lines = json.dumps({k: v for k, v in cal.items() if k not in ('functions', 'quiet', 'points')}, indent=1, ensure_ascii=False)[:-2] + ''.join(f',\n "{k}": {json.dumps(cal[k], ensure_ascii=False)}' for k in ('points', 'quiet'))
        rows = ',\n'.join(f'  {json.dumps(k)}: {json.dumps(v)}' for k, v in cal['functions'].items())
        Path(a.out or CALIBRATION).write_text(f'{lines},\n "functions": {{\n{rows}\n }}\n}}\n', 'utf-8')
        print(json.dumps({'weights': cal['weights'], 'error': cal['error'], 'functions': len(cal['functions'])}, indent=1))
        return
    codes = read(a.map) or codemap.build(a.src[0], lambda s: print(s, file=sys.stderr))
    d = build(a.src[0], codes, read(a.profile))
    if a.out:
        Path(a.out).write_text(json.dumps(d, separators=(',', ':')), 'utf-8')
    print(d['totals'])
    for n, r in sorted(((n, r) for n, r in d['items'].items() if r.get('per') != 'run'), key=lambda v: -v[1]['total'])[:a.top]:
        x = codes['items'][int(n)]
        print(f"{r['total']:10.1f} {r['own']:9.1f} {r['n']:10.0f}  {r['how']:9} {x[1]} {x[0]}  {codes['files'][x[2]]}:{x[3]}")


if __name__ == '__main__':
    main()
