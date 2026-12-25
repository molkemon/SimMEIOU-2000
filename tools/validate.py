#!/usr/bin/env python3
"""How close is an engine result to a committed simulation, next to the difference between two dice of the engine itself.

  validate.py SHA RUN.npz [OTHER_SEED.npz ...] [--md]      npz files: tools/engine_result.py npz

RUN used the seed and the rolled rulers of the commit, the others the same inputs with another seed. For every subsystem:
exact = share of equal cells (cells that are 0 on both sides do not count), wape = median over its keys of
sum|a-b| / mean(sum|a|, sum|b|), dice = the same between RUN and the other seeds. Below: world totals of the figures one looks at first."""
import argparse, collections, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import popinit, simreach
from compare_truth import align, group, stats

GOODS = (1, 2, 4, 5, 6, 9, 10, 21, 22, 23, 24, 25, 41)
CLASSES = ('SF', 'NM', 'RE', 'NO', 'BG', 'CL', 'BU')
AREAS = {'Class': 'classes', 'SF': 'classes', 'NM': 'classes', 'RE': 'classes', 'NO': 'classes', 'BG': 'classes', 'CL': 'classes', 'LT': 'classes',
         'TN': 'trade', 'TradeDisplay': 'trade', 'Tariff': 'trade', 'Post': 'trade', 'Prod': 'industries', 'ProdT': 'industries', 'ProdR': 'industries',
         'ProdU': 'industries', 'ProdE': 'industries', 'SkillCapIndu': 'industries', 'WK': 'industries', 'Building': 'buildings', 'Infra': 'infrastructure',
         'Tax': 'taxes', 'TaxD': 'taxes', 'Crpt': 'taxes', 'BU': 'state', 'Mil': 'military', 'MP': 'military', 'TR': 'military', 'CE': 'communication',
         'pv': 'communication', 'Modi': 'modifiers', 'Prov': 'loyalty and power', 'Concern': 'loyalty and power', 'MN': 'religion', 'Land': 'land',
         'Coord': 'land', 'ID': 'ids', 'Rights': 'rights', 'Privilege': 'rights', 'Pol': 'rights', 'Ruler': 'rights', 'Dev': 'development', 'Admin': 'administration'}


def area(key):
    g = group(key)
    return 'scratch' if g in ('Tmp', '?', 'export') or key.lstrip('?') == 'export' or 'Tmp' in key else AREAS.get(g, 'other')


def rows(a, b, phases):
    out = []
    for sc in 'pc':
        keys, _ids, A, B, _n = align(a, b, sc)
        s = stats(A, B)
        for i, k in enumerate(keys):
            if s['n'][i]:
                p = phases.get(k.replace('_prefinal', '_Total').replace('RE+BG', 'RE'), {}).get('phases', [])
                out.append((sc, k, area(k), '+'.join(p) or 'start', int(s['n'][i]), float(s['exact'][i]), float(s['wape'][i])))
    return out


def summary(rs):
    n = sum(r[4] for r in rs)
    return n, 100 * sum(r[4] * r[5] for r in rs) / max(1, n), 100 * float(np.median([r[6] for r in rs])) if rs else 0


def totals(p):
    v = collections.OrderedDict()
    s = lambda k: float(p.get('p', k).sum()) / 1000
    for g in GOODS:
        pr, d = p.get('p', f'TN_ProvPrc{g}').astype(float), p.get('p', f'TN_ProvDmnd{g}').astype(float)
        v[f'price {g} (by demand)'] = float((pr * d).sum() / max(1, d.sum())) / 1000
    for g in GOODS:
        v[f'supply / demand {g}'] = s(f'TN_ProvSply{g}') / max(1e-9, s(f'TN_ProvDmnd{g}'))
    for c in CLASSES:
        v[f'wealth {c}'] = s(c + '_Wealth')
    for c in CLASSES[:6]:
        v[f'people {c}'] = s(c + '_Total')
    for k in ('Building_AgricultureTotal', 'Building_IndustrialTotal', 'Building_AcademicTotal', 'Building_CommercialTotal', 'Dev_Rural', 'Dev_Urban', 'Dev_Notables'):
        if p.get('p', k).any():
            v[k] = s(k)
    return v


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('sha'); ap.add_argument('run'); ap.add_argument('other', nargs='*')
    a = ap.parse_args()
    truth, run, others = popinit.load(a.sha), popinit.PopInit.open(a.run), [popinit.PopInit.open(o) for o in a.other]
    phases = simreach.load_order(a.sha)['keys']
    R = rows(run, truth, phases)
    D = [rows(run, o, phases) for o in others]
    noise = lambda f: tuple(np.mean([summary([r for r in d if f(r)])[1:] for d in D], axis=0)) if D else (float('nan'),) * 2
    line = lambda name, f: print('| %s | %d | %.2f | %.2f | %.2f | %.2f |' % ((name,) + summary([r for r in R if f(r)]) + noise(f)))
    head = '| %s | cells | exact %% | wape %% | dice exact %% | dice wape %% |\n|---|---|---|---|---|---|'
    print(head % 'phase')
    line('provinces, setup only', lambda r: r[0] == 'p' and r[3] in ('start', 'setup'))
    line('countries, setup only', lambda r: r[0] == 'c' and r[3] in ('start', 'setup'))
    line('provinces, written by the loop, not by Finalise', lambda r: r[0] == 'p' and 'iter' in r[3] and 'final' not in r[3])
    line('countries, written by the loop, not by Finalise', lambda r: r[0] == 'c' and 'iter' in r[3] and 'final' not in r[3])
    line('provinces, written by Finalise', lambda r: r[0] == 'p' and 'final' in r[3])
    line('countries, written by Finalise', lambda r: r[0] == 'c' and 'final' in r[3])
    print('\n' + head % 'subsystem')
    for x in sorted({r[2] for r in R}):
        line(x, lambda r: r[2] == x)
    print('\nflags and modifiers: ')
    for sc, name in (('p', 'province'), ('c', 'country')):
        for what in ('flags', 'mods'):
            sets = []
            for p in (run, truth, *others):
                s = p.side(sc)
                sets.append({(str(i), str(x)) for n, i in enumerate(s.ids) for x in getattr(s, what)(n) if str(x) != 'foo'})
            u = lambda x, y: 100 * len(x & y) / max(1, len(x | y))
            print('- %s %s: %d in the truth, %.2f %% in common%s' % (name, what, len(sets[1]), u(sets[0], sets[1]), ', dice %.2f %%' % u(sets[0], sets[2]) if others else ''))
    # dice = largest difference between any two of our runs; `in dice` = the truth is no further away than that
    print('\n| world figure | truth | engine | error % | dice % | in dice |\n|---|---|---|---|---|---|')
    t, r, o = totals(truth), totals(run), [totals(x) for x in others]
    for k in t:
        if t[k] or r.get(k):
            e = lambda x, y: 100 * (x / y - 1) if y else float('nan')
            own = [r[k], *(q[k] for q in o)]
            d = abs(e(max(own), min(own))) if o else float('nan')
            print('| %s | %.4g | %.4g | %+.2f | %.2f | %s |' % (k, t[k], r[k], e(r[k], t[k]), d, 'yes' if min(abs(e(x, t[k])) for x in own) <= d else 'no'))


if __name__ == '__main__':
    main()
