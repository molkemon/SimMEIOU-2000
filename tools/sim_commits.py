#!/usr/bin/env python3
"""Table of the "new SIM" commits: iterations, source changes since the previous sim, and evidence that the source tree
of the commit is what was simulated.

  sim_commits.py [--count 27] [--ref --all]

Evidence: Prod_AddProduceHelper<N> writes constants (Prod_S<slot>SplyB*, DmndB*) into every province with industry N, so
the simulated values can be read back from the data. "lit" = unconditional constants of that commit's script found in its
data (value, or value/10: until 2d0b8b7ff the script divided them afterwards); "new/old" = constants that changed since
the previous sim: how many equal the new and how many the old value.
"""
import argparse, collections, os, re, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import popinit as P, simreach as R

SIM_DIRS = [P.SRC + d for d in ('common', 'events', 'history', 'map')]
SLOT = 'Prod_S$slot$'


def literals(ref):
    out = {}
    for name, body in R.parse(P.git('show', f'{ref}:{P.SRC}common/scripted_effects/SYS-Prod_Misc.txt').decode('latin-1')):
        m = re.fullmatch(r'Prod_AddProduceHelper(\d+)', name)
        if not m:
            continue
        top, nested = {}, set()

        def inner(b):
            for k, v in b:
                if isinstance(v, list):
                    nested.add(dict((x, y) for x, y in v if isinstance(y, str)).get('lhs'))
                    inner(v)
        for k, v in body:
            if k == 'set_key':
                d = dict(v)
                if re.fullmatch(r'Prod_S\$slot\$(SplyB|DmndB)\w+', d.get('lhs', '')) and 'value' in d:
                    top[d['lhs'][len(SLOT):]] = round(float(d['value']) * 1000)
            elif isinstance(v, list):
                inner([(k, v)])
        out |= {(int(m[1]), k): v for k, v in top.items() if SLOT + k not in nested}
    return out


def in_data(p):
    out = collections.defaultdict(list)
    for k in map(str, p.prov.keys):
        m = re.fullmatch(r'Prod_S(\d+)((?:SplyB|DmndB)\w+)', k)
        if m:
            ind, v = p.get('p', f'Prod_S{m[1]}'), p.get('p', k)
            for n in np.unique(ind[ind > 0]):
                out[int(n) // 1000, m[2]].append(v[ind == n])
    return {k: np.concatenate(v) for k, v in out.items()}


def is_value(cells, v):
    return ((cells == v) | (cells == v // 10)).mean() > .99


def usable(sha):
    """False for commits that edited or purged the files by other means (mixed line ends)"""
    try:
        return bool(P.load(sha))
    except ValueError:
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', type=int, default=27)
    ap.add_argument('--ref', default='--all')
    a = ap.parse_args()
    shas = P.git('log', a.ref, '--no-merges', '--format=%h', f'-{2 * a.count + 1}', '--', P.SRC + 'events/00-POP_Init*').decode().split()
    shas = [s for s in shas if usable(s)][:a.count + 1]
    print('| sha | date | author | parent | iter | src files since previous | in the same commit | last script change before | lit | new/old |')
    print('|---|---|---|---|---|---|---|---|---|---|')
    prints = {}
    for sha, prev in zip(shas, shas[1:]):
        p = P.load(sha)
        r = p.ctry.index()['AAA']
        date, author, parent, t = P.git('log', '-1', '--format=%ad|%an|%p|%at', '--date=format:%Y-%m-%d %H:%M', sha).decode().strip().split('|')
        names = lambda x, y: [f for f in P.git('diff', '--no-renames', '--name-only', x, y, '--', *SIM_DIRS).decode().splitlines() if 'POP_Init' not in f]
        files, own = names(prev, sha), names(sha + '^', sha)
        last = P.git('log', '-1', '--no-merges', '--format=%h %at', sha + '^', '--', *SIM_DIRS[:2]).decode().split()
        for x in (sha, prev):
            if x not in prints:
                prints[x] = literals(x)
        new, old, data = prints[sha], prints[prev], in_data(p)
        known = [k for k in new if len(data.get(k, ())) > 5]
        ch = [k for k in known if k in old and old[k] != new[k]]
        print(f'| {sha} | {date} | {author.split()[0]} | {parent} | {P.fmt(p.get("c", "iter")[r])[:-4]}/{P.fmt(p.get("c", "iter_max")[r])[:-4]} | {len(files)} | '
              f'{", ".join(os.path.basename(f) for f in own[:3]) or "-"} | {last[0]}, {(int(t) - int(last[1])) // 60} min | '
              f'{sum(is_value(data[k], new[k]) for k in known)}/{len(known)} | {sum(is_value(data[k], new[k]) for k in ch)}/{sum(is_value(data[k], old[k]) for k in ch)} of {len(ch)} |', flush=True)


if __name__ == '__main__':
    main()
