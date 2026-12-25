#!/usr/bin/env python3
"""A saved game as input for the engine: this game's own rolls, and the complete state to go on from.

  save_state.py SAVE.eu4 OUT             writes OUT.rolls.json and OUT.state
  save_state.py SAVE.eu4 OUT --rolls     only the rolls: enough for a save made while the first popup is open (docs/recon/B-start-state.md)

  simlab-engine bench --src SRC --eu4 DIR --rolls OUT.rolls.json --seed SEED --iters 350 ...                    from the first day, with the game's rulers
  simlab-engine bench --src SRC --eu4 DIR --rolls OUT.rolls.json --state OUT.state --seed SEED --iters 16 ...   from the save; --iters counts from the start

The save must be from the paused first day and written uncompressed (a zip with `gamestate` as text). The format of the state is described in
engine/src/app/state.cpp, that of the rolls in engine/src/world/inputs.hpp. Saves and states belong to a game: they stay out of the repository.
"""
import argparse, json, os, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import startstate_compare as SC

FIGURES = ('stability legitimacy horde_unity republican_tradition devotion meritocracy prestige corruption war_exhaustion absolutism mercantilism innovativeness army_tradition '
           'navy_tradition treasury manpower papal_influence average_autonomy raw_development').split()
PLACE = 'base_tax base_production base_manpower local_autonomy devastation nationalism unrest'.split()


def one(b, k, d=None):
    return next((v for a, v in b if a == k), d)


def values(b):
    return [v for _k, v in b or [] if v != '']


def milli(s):
    return round(float(s) * 1000) if s not in (None, '') else 0


def read(path):
    root = SC.parse_save(zipfile.ZipFile(path).read('gamestate').decode('cp1252', 'replace'))
    P = {k.lstrip('-'): v for k, v in one(root, 'provinces') if k and isinstance(v, list)}
    return root, P, {k: v for k, v in one(root, 'countries') if k and isinstance(v, list)}


def ruler(c):
    """the entry of the history that made the present ruler"""
    want, found = one(c, 'monarch'), None
    want = want and one(want, 'id')
    def walk(b):
        nonlocal found
        for k, v in b:
            if not isinstance(v, list): continue
            if k and (k.startswith('monarch') or k in ('heir', 'queen', 'regent')) and isinstance(one(v, 'id'), list) and one(one(v, 'id'), 'id') == want: found = v
            walk(v)
    walk(one(c, 'history') or [])
    return found


def trade_top(root):
    return {one(x, 'definitions'): values(one(x, 'top_power'))[0] for k, x in one(root, 'trade') or [] if k == 'node' and values(one(x, 'top_power'))}


def rivals(C):
    return {(t, one(v, 'country')) for t, c in C.items() if one(c, 'owned_provinces') for k, v in c if k == 'rival' and isinstance(v, list)}


def opinions(C):
    """of every country about every other one; the cache is indexed by country, --- first"""
    tags, out = list(C), {}
    alive = [(i, t) for i, t in enumerate(tags) if one(C[t], 'owned_provinces')]
    for _i, t in alive:
        c = values(one(C[t], 'opinion_cache'))
        if c: out[t] = {u: int(float(c[i])) for i, u in alive if u != t and i < len(c)}
    return out


def rolls(C, P0={}):
    out = dict(about='read from a saved game', rulers={}, ai={}, power_projection={}, threatened=[], trade_top={}, rivals={})
    for t, c in C.items():
        if not one(c, 'owned_provinces'): continue
        m = ruler(c)
        if m: out['rulers'][t] = dict(adm=int(one(m, 'ADM')), dip=int(one(m, 'DIP')), mil=int(one(m, 'MIL')), personalities=[k for k, _v in one(m, 'personalities') or []])
        out['ai'][t] = one(one(c, 'ai') or [], 'personality', 'ai_balanced')
        out['power_projection'][t] = float(one(P0.get(t, c), 'current_power_projection', 0))
        rivals = [one(v, 'country') for k, v in c if k == 'rival']
        if rivals: out['rivals'][t] = rivals
        near = set(values(one(c, 'neighbours')))           # the script asks for a neighbour the country feels threatened by
        if any(k in near and isinstance(v, list) and one(v, 'attitude') == 'attitude_threatened' for k, v in one(c, 'active_relations') or []): out['threatened'].append(t)
    return out


def state(root, P, C, P0={}):
    o = []
    add = lambda *f: o.append('\t'.join(map(str, f)))
    for k, _v in one(root, 'flags') or []:
        if k: add('gflag', k)
    for v in (v for k, v in root if k == 'saved_event_target'): add('target', one(v, 'name'), one(v, 'province') or one(v, 'country'))
    for e, b in list(P.items()) + list(C.items()):
        if e == '---': continue
        for k, v in one(b, 'variables') or []:
            if k and milli(v): add('var', e, k, milli(v))
        for k, _v in one(b, 'flags') or []:
            if k: add('flag', e, k)
        for v in (v for k, v in b if k == 'modifier' and isinstance(v, list)):
            add('mod', e, one(v, 'modifier'), int(one(v, 'hidden') == 'yes'), int(one(v, 'permanent') == 'yes'))
    for i, b in P.items():
        for k in ('controller', 'trade_goods', 'culture', 'religion'):
            if one(b, k): add('prov', i, k, one(b, k))
        if one(b, 'owner'):
            for k in PLACE:
                # the separatism of a province ceded while the game is paused is not in the save, but the script gets it: leave what the cession sets (2731: 90)
                if k == 'nationalism' and not one(b, k) and one(b, 'previous_controller') not in (None, one(b, 'owner')): continue
                add('prov', i, k, milli(one(b, k)))
            add('cores', i, *values(one(b, 'cores')))
        if one(b, 'institutions'): add('inst', i, *map(milli, values(one(b, 'institutions'))))
        for k, v in one(b, 'buildings') or []:
            if v == 'yes': add('building', i, k)
    china = one(root, 'celestial_empire') or []
    if one(china, 'emperor'): add('ctry', one(china, 'emperor'), 'mandate', milli(one(china, 'imperial_influence')))
    # The emperor of China gets a new ruler (define_ruler: legitimacy 50) before iteration 1. Saves between the clicks of a simulation show 95 for him, but
    # the next click counts with 50 again: taxes and wages of replays from iteration 1 to 45 are right with 50 only.
    simulating = any(k == 'POP_Sim' for k, _v in one(root, 'flags') or [])
    for t, c in C.items():
        owned = values(one(c, 'owned_provinces'))
        if not owned: continue
        add('own', t, *owned)
        for k in FIGURES: add('ctry', t, k, 50000 if simulating and k == 'legitimacy' and t == one(china, 'emperor') else milli(one(c, k)))
        add('ctry', t, 'power_projection', milli(one(P0.get(t, c), 'current_power_projection')))
        add('ctry', t, 'government_rank', milli(one(c, 'government_rank')))
        if one(c, 'capital'): add('ctry', t, 'capital', one(c, 'capital'))
        for k, v in one(c, 'technology') or []: add('ctry', t, k, milli(v))
        for k, v in one(c, 'num_subunits_type_and_cat') or []:
            if isinstance(v, list): add('ctry', t, k, 1000 * sum(int(n) for _k, n in v))
        add('reforms', t, *values(one(one(one(c, 'government') or [], 'reform_stack') or [], 'reforms')))
        add('embraced', t, *values(one(c, 'institutions')))
        for v in (v for k, v in c if k == 'faction'): add('faction', t, one(v, 'type'), milli(one(v, 'influence')))
    return o


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('save'); ap.add_argument('out'); ap.add_argument('--rolls', action='store_true')
    ap.add_argument('--first', help='the save before the first click: a country whose rival the script removed keeps the modifiers of its first power projection')
    a = ap.parse_args()
    root, P, C = read(a.save)
    P0 = read(a.first)[2] if a.first else {}
    r = rolls(C, P0)
    r['trade_top'] = trade_top(root)
    r['opinion_table'] = opinions(C)
    with open(a.out + '.rolls.json', 'w', encoding='utf-8') as f: json.dump(r, f)
    print('%s: %d rulers, %d countries feel threatened' % (a.out + '.rolls.json', len(r['rulers']), len(r['threatened'])))
    if a.rolls: return
    lines = state(root, P, C, P0)
    with open(a.out + '.state', 'w', encoding='cp1252', errors='replace', newline='\n') as f: f.write('\n'.join(lines) + '\n')
    print('%s: %d lines' % (a.out + '.state', len(lines)))


if __name__ == '__main__':
    main()
