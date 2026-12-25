#!/usr/bin/env python3
"""The engine's output folder as a popinit.PopInit, and the rolled inputs of a committed simulation.

  engine_result.py npz OUTDIR FILE.npz        for tools/compare_truth.py
  engine_result.py rolls SHA FILE.json        ruler skills of that simulation, read back from its result (input --rolls)
"""
import json, os, sys, zlib
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import popinit


def load(folder):
    ix = json.load(open(os.path.join(folder, 'index.json'), encoding='utf-8'))
    data = open(os.path.join(folder, 'data.bin'), 'rb').read()
    state = json.loads(zlib.decompress(open(os.path.join(folder, 'state.json.z'), 'rb').read()))
    p = popinit.PopInit()
    for scope, s in (('province', p.prov), ('country', p.ctry)):
        f = ix['final'][scope]
        s.ids = np.array(ix['ids'][scope], dtype=np.int32 if scope == 'province' else 'U3')
        cols = []
        for off, n, t in f['cols']:
            b = data[off:off + n]
            if t.endswith('z'):
                b = zlib.decompress(b)
            cols.append(np.frombuffer(b, '<i4' if t[1:3] == '32' else '<i8').astype(np.int64))
        s.val = np.stack(cols, 1) if cols else np.zeros((len(s.ids), 0), np.int64)
        s.keys = np.array(f['keys'], dtype=str)
        s.codes = s.keys
        for what, names, idx in (('flags', {}, []), ('modifiers', {}, [])):
            off, kinds = [0], []
            for i in s.ids:
                e = state[scope][str(i)][what]
                for x in e:
                    idx.append(names.setdefault(x if what == 'flags' else x[1], len(names)))
                    if what == 'modifiers':
                        kinds.append(popinit.KINDS.index(x[0]))
                off.append(len(idx))
            a = 'flag' if what == 'flags' else 'mod'
            setattr(s, a + '_names', np.array(list(names), dtype=str))
            setattr(s, a + '_off', np.array(off, np.int64))
            setattr(s, a + '_idx', np.array(idx, np.int32))
            if a == 'mod':
                s.mod_kind = np.array(kinds, np.int8)
    p.meta = {'eol': '\r\n', 'engine': ix['engine']}
    return p


def rolls(sha):
    p = popinit.load(sha)
    adm, dip, mil = (p.get('c', 'Ruler_Skill' + k) // 1000 for k in ('ADM', 'DIP', 'MIL'))
    alive = p.get('c', 'ID_Tag') != 0
    return {'about': f'ruler skills read back from the simulation {sha}',
            'rulers': {str(t): {'adm': int(a), 'dip': int(d), 'mil': int(m)}
                       for t, a, d, m, x in zip(p.ctry.ids, adm, dip, mil, alive) if a or d or m or x}}


if __name__ == '__main__':
    if sys.argv[1] == 'npz':
        load(sys.argv[2]).save(sys.argv[3])
    else:
        json.dump(rolls(sys.argv[2]), open(sys.argv[3], 'w'), indent=1)
