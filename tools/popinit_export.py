#!/usr/bin/env python3
"""POP_Init event files from a result folder of the engine: what MEIOU's saveparse4.py makes of a save. The server's download uses this too.

  popinit_export.py RESULT SRC OUTDIR       SRC = the source tree of the run (its keys.txt gives the variable codes)
"""
import glob, json, os, re, sys, zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import popinit


def codes(src):
    """key name -> code"""
    with open(os.path.join(src, 'keys.txt'), encoding='latin-1') as f:
        return {k: c for c, k in popinit.parse_keys(f.read()).items()}


def index(folder):
    with open(os.path.join(folder, 'index.json'), encoding='utf-8') as f:
        return json.load(f)


FIGURES = {'local_autonomy'}      # the game's own numbers the engine adds to a result: no variables, so nothing for a POP_Init file


def plain(folder, code):
    """variables of the result that are no keys, like `export`"""
    return {k for s in index(folder)['final'].values() for k in s['keys'] if k not in code and k not in FIGURES}


def column(data, spec):
    off, n, t = spec
    b = data[off:off + n]
    if t.endswith('z'):
        b = zlib.decompress(b)
    a = np.frombuffer(b, '<i8' if t.startswith('i64') else '<i4')
    return np.where(a == np.iinfo(a.dtype).min, 0, a).astype(np.int64)


def load(folder, code=None):
    """PopInit of a result folder. code: key name -> code (None = the names themselves, enough for comparisons)"""
    ix, p = index(folder), popinit.PopInit()
    with open(os.path.join(folder, 'data.bin'), 'rb') as f:
        data = f.read()
    with open(os.path.join(folder, 'state.json.z'), 'rb') as f:
        state = json.loads(zlib.decompress(f.read()))
    for scope, s in (('province', p.prov), ('country', p.ctry)):
        f = ix['final'][scope]
        order = sorted(((code or {}).get(k, k), n) for n, k in enumerate(f['keys']) if k not in FIGURES)
        s.ids = np.array(ix['ids'][scope], dtype=np.int32 if scope == 'province' else 'U3')
        s.codes = np.array([c for c, _ in order], dtype=str)
        s.keys = np.array([f['keys'][n] for _, n in order], dtype=str)
        s.val = np.stack([column(data, f['cols'][n]) for _, n in order], 1) if order else np.zeros((len(s.ids), 0), np.int64)
        flags, mods = {}, {}
        fi, fo, mi, mo, mk = [], [0], [], [0], []
        for i in s.ids:
            e = state.get(scope, {}).get(str(i), {})
            fi += [flags.setdefault(x, len(flags)) for x in e.get('flags', ())]
            for kind, name in e.get('modifiers', ()):
                mi.append(mods.setdefault(name, len(mods)))
                mk.append(popinit.KINDS.index(kind))
            fo.append(len(fi))
            mo.append(len(mi))
        s.flag_names, s.flag_idx, s.flag_off = np.array(list(flags), dtype=str), np.array(fi, np.int32), np.array(fo, np.int64)
        s.mod_names, s.mod_idx, s.mod_off, s.mod_kind = np.array(list(mods), dtype=str), np.array(mi, np.int32), np.array(mo, np.int64), np.array(mk, np.int8)
    p.meta = {'eol': '\r\n', 'engine': ix['engine']}          # line ends as MEIOU commits them
    return p


def wanted(src):
    """how many POP_Init events the script of this version calls: a fourth file would never be loaded, and a missing one leaves the old file in
    place. None = it calls none"""
    found = [0]
    for part in ('common/on_actions', 'events'):
        for f in glob.glob(os.path.join(glob.escape(src), part, '*.txt')):
            if not os.path.basename(f).startswith('00-POP_Init-'):
                with open(f, encoding='latin-1') as h:
                    found += map(int, re.findall(r'^[^#\n]*\bid\s*=\s*POP_Init\.0*(\d+)', h.read(), re.M))
    return max(found) or None


def export(folder, src):
    """{file name: bytes}"""
    p = load(str(folder), codes(str(src)))
    return {f'00-POP_Init-{n}.txt': b for n, b in enumerate(popinit.dump(p, files=wanted(str(src))))}


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    os.makedirs(sys.argv[3], exist_ok=True)
    for name, data in export(sys.argv[1], sys.argv[2]).items():
        with open(os.path.join(sys.argv[3], name), 'wb') as f:
            f.write(data)
