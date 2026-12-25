#!/usr/bin/env python3
"""Stand-in for the simulation engine (ENGINE-PROTOCOL.md): believable output, NOT a simulation.

The final state is the start state committed in the source tree (events/00-POP_Init-*.txt); overrides push every key a
little up or down, always the same way for the same job. Series settle towards the final state. MOCK_ITER = seconds
per iteration (default 0.03)."""
import hashlib, json, math, os, re, sys, time, zlib
from pathlib import Path

import numpy as np

VERSION = '2'
ROOT = Path(__file__).resolve().parents[1]


def say(**msg):
    print(json.dumps(msg), flush=True)


def rnd(*parts):
    """steady pseudo-random number in 0..1"""
    return int.from_bytes(hashlib.sha256('\0'.join(map(str, parts)).encode()).digest()[:6], 'big') / 2 ** 48


def start_state(src):
    """{scope: (ids, keys, values [row, key] in thousandths, state)} of the committed start state"""
    sys.path.insert(0, str(ROOT / 'tools'))
    files = sorted((src / 'events').glob('00-POP_Init-*.txt'), key=lambda p: int(re.search(r'-(\d+)\.txt$', p.name)[1]))
    if files:
        import popinit
        p = popinit.parse([f.read_bytes() for f in files], popinit.key_names(str(src)))
        return {scope: ([x.item() for x in s.ids], [str(k).lstrip('?') for k in s.keys], s.val,
                        {str(i): {'flags': [str(f) for f in s.flags(r)], 'modifiers': [[k, str(m)] for k, m in s.mods(r)]}
                         for r, i in enumerate(s.ids)})
                for scope, s in (('province', p.prov), ('country', p.ctry))}
    keys = [m[1] for m in re.finditer(r'(?m)^\s*([^\s#:=]+)\s*[:=]\s*\w+\s*$', (src / 'keys.txt').read_text('latin-1'))]
    ids = {'province': sorted(int(m[0]) for p in (src / 'history/provinces').glob('*.txt') if (m := re.match(r'\d+', p.name))) or [1, 2, 3],
           'country': sorted(p.name[:3] for p in (src / 'history/countries').glob('*.txt')) or ['SWE', 'DAN']}
    return {s: (i, keys, np.array([[int(1e6 * rnd(s, x, k)) for k in keys] for x in i], np.int64).reshape(len(i), len(keys)), {})
            for s, i in ids.items()}


def world_values():
    try:
        ref = json.loads((ROOT / 'knobs' / 'reference.json').read_text(encoding='utf-8'))['names']
        return {n: v[1] for n, v in ref.items()}
    except (OSError, ValueError, KeyError):
        return {'Total Wealth': 52000.0, 'Current Iteration': 0.0}


class Store:
    """the one data file: compressed columns one behind the other, all kept in memory until the end"""

    def __init__(self):
        self.parts, self.size = [], 0

    def add(self, a):
        """[offset, length, type] of a column; whole numbers in 32 bits when they fit"""
        if a.dtype.kind == 'i':
            a = a.astype('<i8' if len(a) and abs(a).max() >= 2 ** 31 - 1 else '<i4')
        name = {'i4': 'i32z', 'i8': 'i64z', 'f4': 'f32z', 'f8': 'f64z'}[a.dtype.str[1:]]
        data = zlib.compress(np.ascontiguousarray(a).tobytes(), 1)
        self.parts.append(data)
        self.size += len(data)
        return [self.size - len(data), len(data), name]


def run(job):
    out, src, iters = Path(job['out']), Path(job['src']), job['iters']
    say(t='phase', phase='parse')
    push = sum(float(o['value']) - float(o['text']) for o in job['overrides'])
    seed = json.dumps([[o['id'], o['value']] for o in job['overrides']])
    strength = 0.15 * math.tanh(abs(push)) + (0.02 if job['overrides'] else 0)
    say(t='phase', phase='startup')
    scopes = start_state(src)
    every = job['record'].get('province_every', 0)
    frames = sorted({*range(every, iters + 1, every), iters}) if every else []
    final, record = {}, {}
    for scope, (ids, keys, val, _) in scopes.items():
        if strength:
            val = (val * np.array([1 + strength * (2 * rnd(seed, k) - 1) for k in keys])).astype(np.int64)
        dice = job['seed'] + (1000 * job.get('rulers', 0) if scope == 'country' else 0)
        if dice != 1:                                       # other dice: every cell a few per cent off, the same for the same seed
            val = (val * (1 + 0.03 * np.random.default_rng([dice, len(ids)]).standard_normal(val.shape))).astype(np.int64)
        final[scope] = val
        have = set(keys)
        record[scope] = {k: [] for k in job['record'].get('keys') or [] if frames and k in have}
    dice = 0.01 if job['seed'] != 1 else 0
    world = {n: v * (1 + strength * (2 * rnd(seed, n) - 1)) * (1 + dice * (2 * rnd(job['seed'], n) - 1)) for n, v in world_values().items()}
    names = list(world)
    amp = np.array([1.2 * rnd('amp', n) - 0.8 for n in names])
    end = np.array([world[n] for n in names])
    show = [n for n in ('Total Wealth', 'Global Food Price', 'Expected Wealth Change') if n in world] or names[:3]
    pause = float(os.environ.get('MOCK_ITER', '0.03'))
    say(t='start', iters=iters, world=names)
    say(t='log', level='warn', msg='mock engine: these numbers are made up')
    say(t='phase', phase='iterate')
    rows = []
    for i in range(1, iters + 1):
        fade = math.exp(-5 * i / iters) - math.exp(-5)
        row = end * (1 + amp * fade * math.cos(i / 9))
        if 'Current Iteration' in world:
            row[names.index('Current Iteration')] = i
        rows.append(row)
        if i in frames:
            for scope, want in record.items():
                keys = scopes[scope][1]
                for k, got in want.items():
                    got.append((final[scope][:, keys.index(k)] / 1000 * (1 + (0.6 * rnd(scope, 'a', k) - 0.4) * fade)).astype('<f4'))
        time.sleep(pause)
        values = [round(x, 3) for x in row.tolist()]
        say(t='progress', iter=i, iters=iters, sample={n: values[names.index(n)] for n in show}, world=values)
    if job['finalise']:
        say(t='phase', phase='finalise')
    say(t='phase', phase='write')
    store = Store()
    index = {'format': 1, 'engine': f'mock {VERSION}', 'iters': iters, 'ids': {s: x[0] for s, x in scopes.items()}, 'final': {}, 'series': {},
             'summary': {n: round(float(world[n]), 3) for n in show}}
    for scope, val in final.items():
        used = np.nonzero(val.any(0))[0].tolist()
        index['final'][scope] = {'keys': [scopes[scope][1][n] for n in used], 'cols': [store.add(val[:, n]) for n in used]}
        if record[scope]:
            index['series'][scope] = {'keys': list(record[scope]), 'iters': frames, 'cols': [store.add(np.stack(v)) for v in record[scope].values()]}
    table = np.array(rows, '<f8')
    index['series']['world'] = {'keys': names, 'iters': list(range(1, iters + 1)), 'cols': [store.add(table[:, n]) for n in range(len(names))]}
    (out / 'data.bin').write_bytes(b''.join(store.parts))
    (out / 'state.json.z').write_bytes(zlib.compress(json.dumps({s: x[3] for s, x in scopes.items()}).encode(), 1))
    (out / 'index.json').write_text(json.dumps(index, separators=(',', ':')), encoding='utf-8')
    say(t='done')


def main(argv):
    if argv[:1] == ['version']:
        return say(engine='mock', version=VERSION, params=False, start_state=True)
    if argv[:2] == ['run', '--job']:
        return run(json.loads(Path(argv[2]).read_text(encoding='utf-8')))
    raise SystemExit('usage: mock_engine.py version | run --job FILE')


if __name__ == '__main__':
    main(sys.argv[1:])
