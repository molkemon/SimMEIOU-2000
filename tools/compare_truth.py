#!/usr/bin/env python3
"""Compare a simulated end state with the real one of a "new SIM" commit.

  compare_truth.py <candidate> <truth-sha> [options]

candidate: .npz written by popinit.PopInit.save() (same layout), a folder with 00-POP_Init-*.txt, or another sha.
Keys are matched by NAME and rows by province id / tag, so codes, order and missing rows may differ.

  --scope p|c        provinces or countries only          --phase setup|iter|final   only keys written in that phase only
  --keys REGEX       only these keys                      --groups      only the summary per subsystem
  --first N          first N deviating keys in the order the sim writes them (default 25): start debugging at the top
  --worst N          N worst provinces per listed key     --all         every key, not only the deviating ones
  --noise A B|none   two sims of (nearly) the same source: their difference is the natural variance.
                     default 651e01f0b 7435336df (identical script, 3 provinces moved to another trade node)
  --factor F         a key deviates if its error is more than F times the natural one (default 2)
  --strict           a key deviates if any cell differs
  --deterministic    only keys that are identical in both noise sims (no random number reaches them); implies --strict
  --json FILE        full table

Columns: exact = cells equal to the last digit (cells that are 0 on both sides do not count); rel = mean of
|a-b| / max(|a|,|b|); wape = sum|a-b| / sum(|a|+|b|)/2; noise = wape between the two noise sims;
order = first write in the script, step = event of that write (tools/simreach.py).
The numbers ending in _prefinal undo the one birth and migration pass of "Finalise": they are the population the
iterations ran with (docs/recon/F-ground-truth.md).
"""
import argparse, json, os, re, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import popinit, simreach

CLASSES = ('SF', 'NM', 'RE', 'NO', 'BG', 'CL', 'LT', 'Class')
NOISE = ('651e01f0b', '7435336df')
_group = re.compile(r'\??([A-Za-z]+)')


def group(key):
    g = _group.match(key)[1] if _group.match(key) else key
    return 'Class' if g in CLASSES else 'Tmp' if 'Tmp' in key else g


def table(p, scope):
    """keys, ids, values, with the derived _prefinal populations added"""
    s = p.side(scope)
    keys, val = [str(k) for k in s.keys], s.val
    if scope == 'p':
        ix = {k: i for i, k in enumerate(keys)}
        col = lambda k: val[:, ix[k]] if k in ix else 0
        add = [(f'{c}_prefinal', col(f'{c}_Total') - col(f'{c}_Birth') - col(f'{c}_In') + col(f'{c}_Out'))
               for c in CLASSES[:6] if f'{c}_Total' in ix]
        if 'RE_Total' in ix and 'BG_Total' in ix:       # promotion only moves RE <-> BG: the sum is the set-up value
            a = dict(add)
            add.append(('RE+BG_prefinal', a['RE_prefinal'] + a['BG_prefinal']))
        keys += [k for k, _v in add]
        val = np.column_stack([val] + [v for _k, v in add])
    return keys, [str(i) for i in s.ids], val


def align(a, b, scope):
    """-> keys, ids, A, B (float64 thousandths), notes. Missing key or row = 0, reported"""
    (ka, ia, va), (kb, ib, vb) = table(a, scope), table(b, scope)
    xa, xb = {k: i for i, k in enumerate(ka)}, {k: i for i, k in enumerate(kb)}
    ra, rb = {k: i for i, k in enumerate(ia)}, {k: i for i, k in enumerate(ib)}
    ids = [i for i in ib if i in ra]
    keys = list(dict.fromkeys(kb + ka))

    def pick(v, xk, xr):
        m = np.zeros((len(ids), len(keys)))
        cols = [(n, xk[k]) for n, k in enumerate(keys) if k in xk]
        m[:, [n for n, _ in cols]] = v[np.ix_([xr[i] for i in ids], [c for _, c in cols])]
        return m
    return keys, ids, pick(va, xa, ra), pick(vb, xb, rb), {
        'rows only in candidate': sorted(set(ia) - set(ib)), 'rows only in truth': sorted(set(ib) - set(ia))}


def stats(A, B):
    """per column: cells non-zero on either side, exact share, mean relative error, wape, largest difference"""
    nz = (A != 0) | (B != 0)
    d = np.abs(A - B)
    n = nz.sum(0)
    big = np.maximum(np.abs(A), np.abs(B))
    rel = np.divide(d, big, out=np.zeros_like(d), where=nz)
    m = np.maximum(n, 1)
    return {'n': n, 'exact': ((d == 0) & nz).sum(0) / m, 'rel': rel.sum(0) / m,
            'wape': 2 * d.sum(0) / np.maximum((np.abs(A) + np.abs(B)).sum(0), 1e-9), 'max': d.max(0) if len(d) else n * 0.}


def noise_table(a, b):
    path = os.path.join(popinit.TRUTH, f'noise_{popinit.resolve(a)}_{popinit.resolve(b)}.json')
    if os.path.exists(path):
        return json.load(open(path))
    out, pa, pb = {}, popinit.load(a), popinit.load(b)
    for sc in 'pc':
        keys, _ids, A, B, _ = align(pa, pb, sc)
        s = stats(A, B)
        out[sc] = {k: [int(s['n'][i]), float(s['exact'][i]), float(s['wape'][i])] for i, k in enumerate(keys) if s['n'][i]}
    json.dump(out, open(path, 'w'))
    return out


def sets(a, b, scope):
    """flags and modifiers: name -> [in both, only candidate, only truth] rows"""
    res = {}
    for what in ('flag', 'mod'):
        S = [p.side(scope) for p in (a, b)]
        sa, sb = [{(str(i), n) for r, i in enumerate(s.ids) for n in
                   ([str(x) for x in s.flags(r)] if what == 'flag' else [f'{k}:{m}' for k, m in s.mods(r)])} for s in S]
        c = {}
        for j, x in ((0, sa & sb), (1, sa - sb), (2, sb - sa)):
            for _i, n in x:
                c.setdefault(n, [0, 0, 0])[j] += 1
        res[what] = c
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('candidate')
    ap.add_argument('truth')
    ap.add_argument('--scope', choices='pc')
    ap.add_argument('--phase', choices=['setup', 'iter', 'final'])
    ap.add_argument('--keys')
    ap.add_argument('--groups', action='store_true')
    ap.add_argument('--first', type=int, default=25)
    ap.add_argument('--worst', type=int, default=3)
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--noise', nargs='+', default=list(NOISE))
    ap.add_argument('--factor', type=float, default=2)
    ap.add_argument('--strict', action='store_true')
    ap.add_argument('--deterministic', action='store_true')
    ap.add_argument('--json')
    a = ap.parse_args()
    a.strict |= a.deterministic
    cand, truth = popinit.load(a.candidate), popinit.load(a.truth)
    order = simreach.load_order(a.truth)
    okeys, st = order['keys'], order['steps']
    noise = noise_table(*a.noise) if len(a.noise) == 2 else {'p': {}, 'c': {}}
    full, any_bad = [], False
    for sc in a.scope or 'pc':
        keys, ids, A, B, notes = align(cand, truth, sc)
        s = stats(A, B)
        rows = []
        for i, k in enumerate(keys):
            o = okeys.get(k) or okeys.get(k.replace('_prefinal', '_Total').replace('RE+BG', 'RE')) or {}
            if not s['n'][i] or a.keys and not re.search(a.keys, k) or a.phase and o.get('phases') != [a.phase]:
                continue
            nn = noise[sc].get(k)
            if a.deterministic and (not nn or nn[1] < 1):
                continue
            bad = s['exact'][i] < 1 and (a.strict or s['wape'][i] > a.factor * (nn[2] if nn else 0) + 1e-6)
            f = o.get('first')
            rows.append({'scope': sc, 'key': k, 'group': group(k), 'order': f if f is not None else -1,
                         'step': st[o['write'][0]][1] if o.get('write') else 'start state',
                         'phases': o.get('phases', []), 'carried': o.get('carried', False), 'writers': o.get('writers', []),
                         'n': int(s['n'][i]), 'exact': float(s['exact'][i]), 'rel': float(s['rel'][i]),
                         'wape': float(s['wape'][i]), 'max': float(s['max'][i] / 1000), 'noise': nn[2] if nn else None,
                         'deviates': bool(bad), 'col': i})
        rows.sort(key=lambda r: r['order'])
        full += rows
        name = {'p': 'PROVINCES', 'c': 'COUNTRIES'}[sc]
        cells = sum(r['n'] for r in rows) or 1
        bad = [r for r in rows if r['deviates']]
        any_bad |= bool(bad)
        print(f'== {name}: {len(ids)} rows, {len(rows)} keys, {cells} cells, exact {100 * sum(r["exact"] * r["n"] for r in rows) / cells:.2f} %, '
              f'keys fully exact {sum(r["exact"] == 1 for r in rows)}, deviating {len(bad)}')
        for t, v in notes.items():
            if v:
                print(f'   {t}: {len(v)} {" ".join(v[:12])}')
        print(f'\n   {"group":14} {"keys":>5} {"exact keys":>10} {"cells":>9} {"exact %":>8} {"rel":>7} {"wape med":>8} {"noise med":>9} {"deviating":>9}  first step')
        by = {}
        for r in rows:
            by.setdefault(r['group'], []).append(r)
        for g, rs in by.items():
            n = sum(r['n'] for r in rs)
            nn = [r['noise'] for r in rs if r['noise'] is not None]
            print(f'   {g:14} {len(rs):5} {sum(r["exact"] == 1 for r in rs):10} {n:9} {100 * sum(r["exact"] * r["n"] for r in rs) / n:8.2f} '
                  f'{sum(r["rel"] * r["n"] for r in rs) / n:7.4f} {np.median([r["wape"] for r in rs]):8.4f} '
                  f'{np.median(nn) if nn else float("nan"):9.4f} {sum(r["deviates"] for r in rs):9}  {rs[0]["step"]}')
        if a.groups:
            print()
            continue
        show = rows if a.all else bad[:a.first]
        print(f'\n   {"all keys" if a.all else f"first {len(show)} of {len(bad)} deviating keys"}, in the order the sim writes them')
        for r in show:
            i = r['col']
            print(f'   {r["order"]:5} {r["key"]:34} n {r["n"]:5} exact {100 * r["exact"]:6.2f} % rel {r["rel"]:.4f} wape {r["wape"]:.4f} '
                  f'noise {"-" if r["noise"] is None else format(r["noise"], ".4f")} | {r["step"]} | {"+".join(r["phases"])}{" carried" if r["carried"] else ""} | {" ".join(r["writers"][:4])}')
            w = np.argsort(-np.abs(A[:, i] - B[:, i]))[:a.worst]
            if r['exact'] < 1 and a.worst:
                print('         ' + '   '.join(f'{ids[j]}: {A[j, i] / 1000:g} (truth {B[j, i] / 1000:g})' for j in w if A[j, i] != B[j, i]))
        for what, c in sets(cand, truth, sc).items():
            tot = np.array(list(c.values()) or [[0, 0, 0]]).sum(0)
            w = sorted(c.items(), key=lambda x: -(x[1][1] + x[1][2]))[:10]
            print(f'\n   {what}s: {tot[0]} equal, {tot[1]} only in the candidate, {tot[2]} only in the truth; worst (candidate only / truth only): '
                  + ', '.join(f'{n} {v[1]}/{v[2]}' for n, v in w if v[1] + v[2]))
        print()
    if a.json:
        for r in full:
            del r['col']
        json.dump({'candidate': a.candidate, 'truth': a.truth, 'noise': a.noise, 'rows': full}, open(a.json, 'w'))
    return int(any_bad)


if __name__ == '__main__':
    sys.exit(main())
