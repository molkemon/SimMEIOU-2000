#!/usr/bin/env python3
"""Is a deviation from the game larger than what other dice do? Every key against the engine's own seed-to-seed spread.

  spread.py SHA RUN.npz SEED2.npz SEED3.npz ... [--keys REGEX] [--ratio 1.5] [--rel 1] [--min 50] [--country] [--head]

err     world total (sum of absolute values): mean of our runs against the truth, percent
range   largest difference of that total between two of our runs, percent
wape    sum |truth - run| / sum |truth| over provinces, mean of our runs; own = the same between pairs of our runs
Without --keys: keys whose wape is more than RATIO times the own one or whose total is off by more than REL percent and more than the
range, in the order the script writes them. --head = the figures a developer looks at first."""
import argparse, itertools, os, re, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import popinit
from compare_truth import align

HEAD = (r'^(Class_(Total|Wealth)|(SF|RE|NM|NO|BG|CL)_(Total|Wealth|Income)|TN_Prov(Prc|Sply|Dmnd)\d+|(SF|NM|RE)_Fill(Food|Life|LifeC|Comfort)'
        r'|Building_(Agriculture|Forestry|Extraction|Fishery|Industrial|Commercial|Academic)|Dev_(Rural|Urban|Total)|Stat_(MP|Tax|FL|NFL)|Prod_S[12]Size)$')


def matrices(truth, runs, sc):
    """keys in write order, truth and runs as (rows, keys) of floats"""
    keys, rows, T, _X, _ = align(truth, runs[0], sc)
    keys = [str(k) for k in keys]
    def of(p):
        side = p.side(sc); at = {str(i): n for n, i in enumerate(side.ids)}
        pick = np.array([at.get(str(i), -1) for i in rows])
        out = np.zeros((len(rows), len(keys)))
        for j, k in enumerate(keys):
            v = p.get(sc, k).astype(float)
            out[:, j] = np.where(pick >= 0, v[pick], 0)
        return out / 1000
    return keys, of(truth), [of(r) for r in runs]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('sha'); ap.add_argument('runs', nargs='+'); ap.add_argument('--keys'); ap.add_argument('--ratio', type=float, default=1.5)
    ap.add_argument('--rel', type=float, default=1); ap.add_argument('--min', type=float, default=50); ap.add_argument('--country', action='store_true')
    ap.add_argument('--head', action='store_true')
    a = ap.parse_args()
    if len(a.runs) < 2:
        ap.error('at least two runs of our own are needed')
    pattern = HEAD if a.head else a.keys
    keys, T, R = matrices(popinit.load(a.sha), [popinit.PopInit.open(x) for x in a.runs], 'c' if a.country else 'p')
    total = lambda m: np.abs(m).sum(0)
    with np.errstate(divide='ignore', invalid='ignore'):
        t, r = total(T), np.array([total(x) for x in R])
        err = 100 * (r.mean(0) / t - 1)
        rng = 100 * (r.max(0) - r.min(0)) / r.mean(0)
        wape = np.mean([np.abs(x - T).sum(0) / t for x in R], 0)
        own = np.mean([2 * np.abs(x - y).sum(0) / (total(x) + total(y)) for x, y in itertools.combinations(R, 2)], 0)
    print('%-34s %11s %8s %7s %7s %7s %6s' % ('key', 'truth', 'err %', 'range %', 'wape', 'own', 'ratio'))
    n = shown = 0
    for i, k in enumerate(keys):
        if t[i] < (0 if pattern else a.min) or r[:, i].min() <= 0 or 'export' in k or 'Tmp' in k:
            continue
        n += 1
        ratio = wape[i] / own[i] if own[i] > 0 else float('inf') if wape[i] > 0 else 1
        out = abs(err[i]) > a.rel and abs(err[i]) > rng[i] or ratio > a.ratio and wape[i] > 0.005
        if re.search(pattern, k) if pattern else out:
            shown += 1
            print('%-34s %11.5g %+8.2f %7.2f %7.4f %7.4f %6.2f' % (k, t[i], err[i], rng[i], wape[i], own[i], ratio))
    print(f'{shown} of {n} keys')


if __name__ == '__main__':
    main()
