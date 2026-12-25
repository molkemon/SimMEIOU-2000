#!/usr/bin/env python3
"""Compare the engine's start-state loader (C++) with the independent reference tools/startstate.py, field by field.

  world_compare.py --dump PATH/start_dump --src SRC [--eu4 DIR]
  world_compare.py --dump PATH/start_dump --repo MEIOU --work RAMDISK REF [REF ...]

Every ref is extracted into --work (only what the loader reads, ~90 MB), compared and deleted again.
Exit code 1 when any value differs. Order of lists and of databases counts.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import startstate as PY

NEED = ['descriptor.mod', 'keys.txt', 'common', 'history', 'map/default.map', 'map/definition.csv', 'map/provinces.bmp', 'map/terrain.bmp', 'map/trees.bmp',
        'map/terrain.txt', 'map/adjacencies.csv', 'map/area.txt', 'map/region.txt', 'map/superregion.txt', 'map/continent.txt',
        'map/provincegroup.txt', 'map/climate.txt', 'map/positions.txt']
PRE = 'MEIOUandTaxes1/src/'


def extract(repo, ref, work):
    d = tempfile.mkdtemp(prefix='wc_', dir=work)
    have = [p for p in NEED if subprocess.run(['git', '-C', repo, 'cat-file', '-e', f'{ref}:{PRE}{p}'], stderr=subprocess.DEVNULL).returncode == 0]
    g = subprocess.Popen(['git', '-C', repo, 'archive', ref] + [PRE + p for p in have], stdout=subprocess.PIPE)
    subprocess.check_call(['tar', 'x', '-C', d], stdin=g.stdout)
    if g.wait(): raise SystemExit('git archive failed: ' + ref)
    return d, os.path.join(d, PRE.rstrip('/'))


class Diff:
    def __init__(self): self.n, self.bad = 0, {}

    def eq(self, what, where, a, b):                     # a = reference
        self.n += 1
        if a != b: self.bad.setdefault(what, []).append((where, a, b))


def compare(P, C, D):
    P = json.loads(json.dumps(P, default=str))           # dates, tuples and number keys as JSON has them
    M, m = P['map'], C['map']
    for k in ('max_provinces', 'sea_starts', 'lakes', 'size'): D.eq('map ' + k, '', M[k], m[k])
    for k in ('areas', 'regions', 'superregions', 'continents', 'provincegroups', 'climate'):
        D.eq('map ' + k + ' (order)', '', list(M[k]), list(m[k]))
        for g in M[k]: D.eq('map ' + k, g, M[k][g], m[k].get(g))
    D.eq('terrain categories', '', list(M['terrain_categories']), m['terrain_categories'])
    for k in ('straits', 'canals'): D.eq(k, '', [{a: b for a, b in r.items() if a != 'comment'} for r in M[k]], m[k])
    D.eq('map province ids', '', list(M['provinces']), list(m['provinces']))
    for i, q in M['provinces'].items():
        r = m['provinces'][i]; n = max(q['pixels'], 1)
        D.eq('centre', i, (q['x'], q['y']), (r['sum_x'] / n, r['sum_y'] / n))
        for k in q:
            if k not in ('x', 'y'): D.eq('map province ' + k, i, q[k], r[k])
    A, a = P['defs'], C['defs']
    for k in ('religions', 'cultures', 'religion_group', 'culture_group', 'culture_primary', 'trade_goods', 'buildings', 'subject_types', 'factions',
              'institutions', 'government_reforms', 'tech_years', 'idea_slot_techs', 'trade_nodes', 'colonial_regions', 'trade_companies'):
        x, y = A[k], a[k]
        D.eq('defs ' + k + ' (order)', '', list(x), list(y))
        D.eq('defs ' + k, '', x, y)
    D.eq('defs governments', '', {k: [v['basic_reform'], v['levels']] for k, v in A['governments'].items()},
         {k: [v['basic_reform'], v['levels']] for k, v in a['governments'].items()})
    D.eq('defs tech groups', '', {k: int(v.get('start_level', 0)) for k, v in A['tech_groups'].items()}, a['tech_groups'])
    D.eq('defs idea groups', '', {k: [v['category'], v['free'], v['ideas']] for k, v in A['idea_groups'].items()},
         {k: [v['category'], v['free'], v['ideas']] for k, v in a['idea_groups'].items()})
    skip = {'rename_capital', 'change_province_name', 'revolt', 'tribal_owner', 'owner_history'}
    D.eq('province ids', '', sorted(map(int, P['provinces'])), sorted(map(int, C['provinces'])))
    for i, p in P['provinces'].items():
        q = C['provinces'].get(i)
        if q is None: continue
        for k in set(p) | set(q):
            if k in skip: continue
            x, y = p.get(k, 0 if k not in ('occupied_by_rebels',) else False), q.get(k, 'MISSING')
            if k == 'effects': x = [[d or [0, 0, 0], a, v] for d, a, v in x]
            if k == 'modifiers': x = [dict(n, hidden=bool(n.get('hidden'))) for n in x]
            if k == 'capital': x = x or ''
            if k == 'vars': x, y = list(x.items()), list(y.items())
            D.eq('province ' + k, i, x, y)
    D.eq('country order', '', list(P['countries']), list(C['countries']))
    skip = {'techs', 'leaders', 'last_character'}
    for t, c in P['countries'].items():
        q = C['countries'].get(t)
        if q is None: continue
        for k in set(c) | set(q):
            if k in skip: continue
            x, y = c.get(k), q.get(k, 'MISSING')
            if k == 'effects': x = [[d or [0, 0, 0], a, v] for d, a, v in x]
            if k == 'modifiers': x = [dict(n, hidden=bool(n.get('hidden'))) for n in x]
            if k == 'elector': x = bool(x)
            if k == 'reform_stack': x = [r or None for r in x]
            if k == 'capital_rule': x = 'input' if x == 'observed' else x
            if k in ('history_capital', 'capital'): x = x or None
            if k in ('monarch', 'heir', 'queen') and x: x = dict(x, date=x['date'] or [0, 0, 0])
            if k in ('fixed_capital',): continue
            D.eq('country ' + k, t, x, y)
    R, r = P['relations'], C['relations']
    D.eq('relations', '', [{k: v for k, v in x.items() if k != 'members'} for x in R['relations']], r['relations'])
    for k in ('emperor', 'celestial_emperor'): D.eq(k, '', R[k], r[k])
    D.eq('wars', '', [dict({k: v for k, v in x.items() if k != 'last_change'}, name=x['name'] or '') for x in R['wars']], r['wars'])
    D.eq('global event targets', '', P['global_event_targets'], C['global_event_targets'])
    D.eq('unsupported', '', P['unsupported'], C['unsupported'])
    D.eq('undefined names', '', {k: v for k, v in P['problems'].items()}, {k: v for k, v in C['problems'].items() if k.startswith('undefined ')})



def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('refs', nargs='*'); ap.add_argument('--dump', required=True); ap.add_argument('--src'); ap.add_argument('--eu4', default=PY.VANILLA)
    ap.add_argument('--repo'); ap.add_argument('--work', default=tempfile.gettempdir()); ap.add_argument('--show', type=int, default=4)
    a = ap.parse_args()
    todo = [('folder', a.src)] if a.src else [(r, None) for r in a.refs]
    failed = False
    for ref, src in todo:
        d = None
        try:
            if not src: d, src = extract(a.repo, ref, a.work)
            out = tempfile.NamedTemporaryFile(suffix='.json', dir=a.work, delete=False).name
            r = subprocess.run([a.dump, src, a.eu4, out], capture_output=True, text=True)
            if r.returncode: print(ref, 'FAILED:', r.stderr.strip()); failed = True; continue
            C = json.load(open(out, encoding='utf-8')); os.unlink(out)
            PY.UNSUPPORTED.clear()
            D = Diff(); compare(PY.build(src, a.eu4), C, D)
            print('%s: %d values, %d differ | %s' % (ref, D.n, sum(map(len, D.bad.values())), r.stdout.splitlines()[0]))
            for k, v in D.bad.items():
                failed = True
                print('  %s: %d' % (k, len(v)))
                for w, x, y in v[:a.show]: print('     %s | py %s | c++ %s' % (w, str(x)[:300], str(y)[:300]))
        finally:
            if d: shutil.rmtree(d, ignore_errors=True)
    sys.exit(failed)


if __name__ == '__main__':
    main()
