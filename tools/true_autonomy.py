#!/usr/bin/env python3
"""Local autonomy of every province as the game had it in a committed simulation, against an engine result.

  true_autonomy.py SHA RUN.npz [--min 0.4]

The script stores Crpt_LA = 1 + 0.5 * Modi_CorruptionLA * local_autonomy each iteration, so the last value of the loop gives the
autonomy back (to 0.2 points). Prints the provinces that differ, by size of the difference (truth - engine): id:engine>truth."""
import argparse, collections, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import popinit


def autonomy(p):
    c, m = p.get('p', 'Crpt_LA').astype(float), p.get('p', 'Modi_CorruptionLA').astype(float)
    return {str(i): 200 * (x - 1000) / y for i, x, y in zip(p.prov.ids, c, m) if x > 0 and y > 0}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('sha'); ap.add_argument('run'); ap.add_argument('--min', type=float, default=0.4)
    a = ap.parse_args()
    truth, run = popinit.load(a.sha), popinit.PopInit.open(a.run)
    A, B, by = autonomy(run), autonomy(truth), collections.defaultdict(list)
    for i in sorted(A.keys() & B.keys(), key=int):
        if abs(A[i] - B[i]) > a.min:
            by[round(B[i] - A[i])].append(f'{i}:{A[i]:.1f}>{B[i]:.1f}')
    print(f'{len(A.keys() & B.keys())} provinces, {sum(map(len, by.values()))} differ')
    for d, l in sorted(by.items(), key=lambda x: -len(x[1])):
        print(f'{d:+d}', len(l), ' '.join(l[:12]))


if __name__ == '__main__':
    main()
