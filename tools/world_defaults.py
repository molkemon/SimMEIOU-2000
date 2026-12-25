#!/usr/bin/env python3
"""Write engine/src/world/defaults.cpp: the observed facts the engine starts from when a run gives no rolls file.

  world_defaults.py --probe BIN/world_probe --src SRC --eu4 DIR --save DAY0.eu4

- capitals, cultures_dropped, islands, terrain: the tables below (docs/recon/B-start-state.md section 4).
- opinions: difference between a save made while the first popup is open and the rule in load.cpp (religion, government, border); about 1 % of the pairs.
Only names, ids and numbers of our own measurements are written, no text of the game or the mod.
"""
import argparse, collections, json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import save_state as SV, startstate as S, startstate_compare as SC

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'engine', 'src', 'world', 'defaults.cpp')
NO_ARMY = 'BRT ISF MHR MNH OIR ORO'.split()                  # army_size 0 in all 20 POP_Init versions looked at (recon C 3.3)


ODD = {'HAM': {'absolutism': 30.032}}                                       # the history's 30 although its maximum is 20: a save, and Modi_StatePropertyPerc of every POP_Init


def trade_top(a):
    """the strongest country of each trade node; only where all games agree (104 nodes, 3 depend on the game: west_med, venezia, genoa)"""
    tops = [SV.trade_top(SV.read(x)[0]) for x in [a.save] + a.also]
    out = {n: t for n, t in tops[0].items() if all(o.get(n) == t for o in tops)}
    print('strongest in a trade node: %d of %d' % (len(out), len(tops[0])))
    return out


def starts(a):
    """[(countries, rival pairs)] of all start saves"""
    out = []
    for x in [a.save] + a.also:
        C = SV.read(x)[2]
        out.append((C, SV.rivals(C)))
    return out


def rival_pool(S):
    """how often each country had which rival; the game chooses anew in every game"""
    pool = collections.defaultdict(collections.Counter)
    for _C, R in S:
        for x, y in R: pool[x][y] += 1
    print('rivals: %s pairs in %d games, %d different, %d in all of them' % (' '.join(str(len(R)) for _C, R in S), len(S), sum(map(len, pool.values())), sum(v == len(S) for c in pool.values() for v in c.values())))
    return dict(games=len(S), **{x: dict(sorted(c.items())) for x, c in sorted(pool.items())})


AI = ('ai_diplomat', 'ai_capitalist', 'ai_militarist', 'ai_balanced')


def opinions(a, S):
    """what the rule (religion, government, border) misses, without rivals: once where all games agree, by the AI personality of the holder where not"""
    with tempfile.TemporaryDirectory() as tmp:
        none = os.path.join(tmp, 'none.json')
        with open(none, 'w') as f: f.write('{"rival_pool": {}, "opinion_ai": {}}')
        r = subprocess.run([a.probe, a.src, a.eu4, none], input='opinions\n', capture_output=True, text=True, check=True).stdout
    rule = {(w[1], w[2]): int(w[3]) // 1000 for w in map(str.split, r.splitlines()) if w[0] == 'opinion'}
    seen, ai = [], []
    for C, R in S:
        at = {t: n for n, t in enumerate(C)}                  # the cache is indexed by country, --- first
        cache = {t: [round(float(x)) for x in SV.values(SV.one(c, 'opinion_cache'))] for t, c in C.items()}
        o = {}
        for x, y in rule:
            if x not in cache or y not in at or at[y] >= len(cache[x]): continue
            v, r = cache[x][at[y]], 75 * ((x, y) in R) + 25 * ((y, x) in R and at[y] < at[x])
            if v > -200 or not r: o[x, y] = v + r              # -200 is the lowest value: with a rival the rest is not known
        seen.append(o); ai.append({t: SV.one(SV.one(c, 'ai') or [], 'personality', 'ai_balanced') for t, c in C.items()})
    same, games = collections.defaultdict(dict), collections.defaultdict(dict)
    for (x, y), v in rule.items():
        got = [o.get((x, y)) for o in seen]
        known = sorted(g for g in got if g is not None)
        if not known: known = [-125]                           # -200 with a rival in every game
        mid = known[len(known) // 2]
        if known[0] == known[-1]:
            if mid != v: same[x][y] = mid - v
        else:
            by = {k: sorted(g for g, p in zip(got, ai) if g is not None and p[x] == k) for k in AI}
            of = lambda *ks: next((by[k][len(by[k]) // 2] for k in ks if by[k]), mid)      # none seen: the personality next to it
            games[x][y] = [d - v for d in (of('ai_diplomat', 'ai_capitalist', 'ai_balanced'), of('ai_capitalist', 'ai_diplomat', 'ai_balanced'),
                                           of('ai_militarist', 'ai_balanced'), of('ai_balanced', 'ai_diplomat', 'ai_capitalist'))]
    n, m = (sum(map(len, d.values())) for d in (same, games))
    print('opinions: %d pairs, %d (%.1f %%) not explained by the rule, %d (%.2f %%) more differ between the games: by personality' % (len(rule), n, 100 * n / len(rule), m, 100 * m / len(rule)))
    return same, games


def power(a):
    """power projection on the first day: the sum of its parts (rivals, great power), 0 at least"""
    _p, C, _h, _t = SC.load_save(a.save)
    out = {}
    for t, c in C.items():
        if not t: continue
        v = sum(S.fx(SC.g(x, 'current', '0')) for x in SC.all_(c, 'power_projection') if isinstance(x, list))
        if v > 0: out[t] = v / 1000
    print('power projection: %d countries' % len(out))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    for k in ('probe', 'src', 'eu4', 'save'): ap.add_argument('--' + k, required=True)
    ap.add_argument('--also', action='append', default=[], help='saves of other games on the same day: what differs between games is not shipped')
    a = ap.parse_args()
    S0 = starts(a)
    d = dict(capitals=S.CAPITAL_MOVED, cultures_dropped=S.CULTURES_DROPPED, islands=sorted(S.ISLANDS_TOO), terrain={str(k): v for k, v in S.TERRAIN_SEEN.items()},  army_size={t: 0 for t in NO_ARMY}, power_projection=power(a),
             trade_top=trade_top(a), countries=ODD)
    head = ('// Shipped inputs (format: inputs.hpp). Observed facts about the game, no game files. Written by tools/world_defaults.py.\n'
            '#include "inputs.hpp"\n\nnamespace world {\nconst char* const default_inputs[] = {\n')
    first = json.dumps(d, separators=(',', ':'))
    same, games = opinions(a, S0)
    second = json.dumps(dict(opinions=dict(sorted(same.items())), opinion_ai=dict(sorted(games.items())), rival_pool=rival_pool(S0)), separators=(',', ':'))
    body = []
    line = ''
    for w in (first[:-1] + ',' + second[1:]).replace(',', ',\0').split('\0'):         # lines end after a comma
        if len(line) + len(w) > 140: body.append(line); line = ''
        line += w
    body.append(line)
    o = head
    for i in range(0, len(body), 60): o += 'R"json(' + '\n'.join(body[i:i + 60]) + ')json",\n'      # pieces: MSVC limits a literal to 16 KB
    o += 'nullptr};\n}  // namespace world\n'
    with open(OUT, 'w', newline='\n') as f: f.write(o)
    print('wrote', OUT, len(o), 'bytes')


if __name__ == '__main__':
    main()
