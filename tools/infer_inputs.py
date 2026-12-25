#!/usr/bin/env python3
"""Recover the inputs that EU4 rolled for a committed "new SIM" from its result, as a rolls file for the engine (--rolls).

  infer_inputs.py REF --out rolls.json                                    skills only (a second)
  infer_inputs.py REF --out rolls.json --engine BIN --src SRC --eu4 DIR --seed N --work RAMDISK [--iters 1]
                                                                          personalities too (about two minutes with 6 processes)

From the POP_Init files alone:
- ruler skills: Ruler_SkillADM/DIP/MIL (every country; YUA's are set by the script);
- the average autonomy the taxes were made with (Tax_Assign*) is only printed, as a check: the engine computes it.
--run FOLDER: a full run of the same tree and seed with the first kind of rolls; then what changes during the iterations does not
  count as a deviation (better, but costs a run).
With the engine: ruler personalities and AI personality, by their fingerprint in the country keys Modi_*. The engine runs --iters iterations
without them and once per personality with every country having it. What the truth deviates from the first run is then explained by the
smallest set (0 to 3) of personalities. Several often do the same; the first one is written, "same" lists how sure that is.
Personalities without any fingerprint do not matter for the simulation and are not looked for.
The format is described in engine/src/world/inputs.hpp.
"""
import argparse, collections, concurrent.futures, glob, itertools, json, os, re, shutil, subprocess, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import popinit as PI


def td(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def mul(a, b): return td(a * b, 1000)


# tax: base ratio, YUA's factor (POP_Sim branch of Tax_ManaAI)
TAX = dict(ADM=(200, 6500), DIP=(225, 4000), MIL=(250, 1700))


def assign(tax, skill, a, ratio, yua):
    """Tax_ManaAI in thousandths; a = average_autonomy * 0.005"""
    base, china = TAX[tax]
    x = mul(base, 1000 + a)
    x = mul(x, china) + 2000 if yua else x + 200         # the nudge AI_Tax.003 passes in
    v = mul((skill + 5000) * 12, mul(x, ratio)) + 1000
    return v if yua else min(40000, max(20000, v))


def average_autonomy(p):
    """tag -> (lowest, highest) step of A * 0.005 that fits all three taxes; None = none fits"""
    out = {}
    get = lambda k: p.get('c', k)
    K = {t: (get('Ruler_Skill' + t), get('Tax_Assign' + t), get('Modi_TaxAI_%s_RatioSpendingMulti' % t)) for t in TAX}
    for i, tag in enumerate(map(str, p.ctry.ids)):
        fit = None
        for t, (skill, tax, ratio) in K.items():
            if not tax[i]: continue
            ok = {a for a in range(501) if assign(t, int(skill[i]), a, int(ratio[i]), tag == 'YUA') == int(tax[i])}
            fit = ok if fit is None else fit & ok
        if fit is not None: out[tag] = (min(fit), max(fit)) if fit else None
    return out


AI = ('ai_militarist', 'ai_diplomat', 'ai_capitalist', 'threatened')          # against ai_balanced; threatened: the AI's attitude


class Runs:
    """short engine runs with given rolls; result = the country keys Modi_* as (keys, {tag: row})"""
    def __init__(self, a, base):
        self.a, self.base, self.tags, self.known = a, base, list(base['rulers']), scripted(a.src, a.eu4)

    def __call__(self, personality=None, ai=None, rolls=None, keys=()):
        d = tempfile.mkdtemp(dir=self.a.work)
        try:
            r = rolls or json.loads(json.dumps(self.base))
            if personality:
                for t, x in r['rulers'].items(): x['personalities'] = self.known.get(t, []) + [personality]
            if ai == 'threatened': r['threatened'] = self.tags
            elif ai: r['ai'] = {x: ai for x in self.tags}
            with open(d + '/rolls.json', 'w') as f: json.dump(r, f)
            subprocess.run(['nice', '-n', '10'] * (os.name != 'nt') + [self.a.engine, 'bench', '--src', self.a.src, '--eu4', self.a.eu4, '--iters', str(self.a.iters), '--seed', str(self.a.seed),
                            '--no-finalise', '--rolls', d + '/rolls.json', '--out', d], check=True, stdout=subprocess.DEVNULL)
            import engine_result
            return table(engine_result.load(d), keys)
        finally:
            shutil.rmtree(d, ignore_errors=True)


def table(p, extra=()):
    keys = [str(k) for k in p.ctry.keys]
    pick = [i for i, k in enumerate(keys) if k.startswith('Modi_') and 'Tmp' not in k or k in extra]
    v = p.ctry.val[:, pick]
    return {str(t): dict(zip((keys[i] for i in pick), map(int, v[n]))) for n, t in enumerate(p.ctry.ids)}


def delta(a, b):
    return {k: b.get(k, 0) - a.get(k, 0) for k in set(a) | set(b) if b.get(k, 0) != a.get(k, 0)}


def names(src, eu4):
    import startstate as S
    return [k for f in S.Files(src, eu4).folder('common/ruler_personalities') for k, v in S.parse(f) if isinstance(v, list)]


def scripted(src, eu4):
    """personalities given in the history files; a rolls file replaces the whole list, so they have to be repeated there"""
    import startstate as S
    F = S.Files(src, eu4); D = S.load_defs(F)
    C, _ = S.load_countries(F, D, (1356, 12, 31))
    return {t: c['monarch']['personalities'] for t, c in C.items() if c['monarch'] and c['monarch']['personalities']}


def explain(res, marks, limit=3):
    """smallest sets of fingerprints that leave the least of the residual; keys no fingerprint touches are not judged"""
    keys = {k for m in marks.values() for k in m}
    res = {k: v for k, v in res.items() if k in keys}
    def left(combo):
        r = dict(res)
        for p in combo:
            for k, v in marks[p].items(): r[k] = r.get(k, 0) - v
        return sum(1 for v in r.values() if abs(v) > 3), sum(abs(v) for v in r.values())
    best, found = left(()), [()]
    for n in range(1, limit + 1):                        # one more personality must explain at least one more key
        if best[0] == 0: break
        before = best[0]
        for c in itertools.combinations(marks, n):
            q = left(c)
            if q[0] >= before: continue
            if q < best: best, found = q, [c]
            elif q == best and len(c) == len(found[0]): found.append(c)
    return found, best


PP = [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6] + list(range(8, 34, 2)) + [15, 17, 19, 21, 23, 25]


def power_projection(a, run, out, truth):
    """It enters nothing but TN_SectorScore, squared, in steps of 0.5 (0.001 of global_trade_power). One run per step."""
    def go(v):
        r = json.loads(json.dumps(out)); r['power_projection'] = {t: v for t in run.tags}
        return run(rolls=r, keys=('TN_SectorScore',))
    key = 'TN_SectorScore'
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
        plain = ex.submit(lambda: run(keys=(key,)))
        res = list(ex.map(go, PP))
    plain = plain.result(); full = plain
    if a.run:                                                # merchants and privileges change during the iterations: scale to the full run
        import engine_result
        full = table(engine_result.load(a.run), (key,))
    real = table(truth, (key,)); pp = {}; near = 0
    for t in run.tags:
        want, p0 = real[t].get(key, 0), plain[t].get(key, 0)
        if not want or not p0: continue
        best = min((abs(r[t].get(key, 0) * full[t].get(key, 0) / p0 - want), v) for v, r in zip(PP, res))
        near += best[0] > 2 + want / 1000
        pp[t] = best[1]
    out['power_projection'] = pp
    print('power projection: %d countries, %d of them without a good fit' % (len(pp), near))


def personalities(a, out, truth, run):
    todo = [(p, None) for p in names(a.src, a.eu4)] + [(None, x) for x in AI]
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
        plain = ex.submit(run)
        res = list(ex.map(lambda x: run(*x), todo))
    plain = plain.result(); real = table(truth)
    full = plain
    if a.run:
        import engine_result
        full = table(engine_result.load(a.run))
    known = run.known; same = {}; left = collections.Counter(); out['ai'] = {}
    for t in run.tags:
        marks = {}
        for (p, x), r in zip(todo, res):
            m = delta(plain[t], r[t])
            if m: marks[p or x] = m
        # personalities with the same fingerprint count once
        group = collections.OrderedDict()
        for n, m in marks.items(): group.setdefault(tuple(sorted(m.items())), []).append(n)
        marks = {v[0]: dict(k) for k, v in group.items()}
        found, best = explain(delta(full[t], real[t]), marks)
        left[best[0]] += 1
        pick = found[0]
        ps = [p for p in pick if p not in AI]
        if ps: out['rulers'][t]['personalities'] = known.get(t, []) + ps
        for p in pick:
            if p == 'threatened': out.setdefault('threatened', []).append(t)
            elif p in AI: out['ai'][t] = p
        if len(found) > 1 or any(len(v) > 1 and v[0] in pick for v in group.values()):
            same[t] = [list(c) for c in found[:4]]
    print('personalities: %d countries have one that matters; keys left unexplained per country: %s; not unique in %d countries' % (
        sum(1 for r in out['rulers'].values() if r.get('personalities')), dict(left.most_common(8)), len(same)))
    out['about'] = dict(source=out['about'], same=same)


def autonomy(a, out, truth):
    """One and the same difference of local autonomy in all provinces of a country = a difference of its global_autonomy (times 1.5).
    lawgiver_personality has -0.025, anything else is written down as an unexplained modifier."""
    import engine_result, startstate as S, true_autonomy as TA
    A, B = TA.autonomy(engine_result.load(a.run)), TA.autonomy(truth)
    own = {t: c['owned'] for t, c in S.build(a.src, a.eu4)['countries'].items()}
    known = scripted(a.src, a.eu4); laws, rest = [], {}
    for t in out['rulers']:
        d = sorted(B[str(p)] - A[str(p)] for p in own.get(t, []) if str(p) in A and str(p) in B and max(A[str(p)], B[str(p)]) < 99.5 and min(A[str(p)], B[str(p)]) > 0.5)
        if not d: continue
        m = d[len(d) // 2]
        if abs(m) < 1 or sum(abs(x - m) < 0.8 for x in d) < 0.8 * len(d): continue
        if abs(m + 0.025 / 0.015) < 0.45 and 'lawgiver_personality' not in known.get(t, []):
            r = out['rulers'][t]; r['personalities'] = r.get('personalities', known.get(t, [])) + ['lawgiver_personality']; laws.append(t)
        elif len(d) >= 3 and all(abs(x - m) < 0.5 for x in d):     # long runs drift apart: only what is the same everywhere
            rest[t] = round(float(m) * 0.015, 3)                  # reported only: an input read off the result would hide a missing rule
    print('autonomy: lawgiver in', ' '.join(laws) or 'none', '| unexplained global_autonomy:', rest)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('ref'); ap.add_argument('--out', required=True); 
    ap.add_argument('--engine'); ap.add_argument('--src'); ap.add_argument('--eu4'); ap.add_argument('--seed', type=int); ap.add_argument('--work')
    ap.add_argument('--run'); ap.add_argument('--iters', type=int, default=1); ap.add_argument('--jobs', type=int, default=6)
    a = ap.parse_args()
    p = PI.load(a.ref)
    tags = [str(t) for t in p.ctry.ids]
    skill = {k: p.get('c', 'Ruler_Skill' + k.upper()) for k in ('adm', 'dip', 'mil')}
    ruled = p.get('c', 'Tax_AssignADM')
    rulers = {t: {k: int(v[i]) // 1000 for k, v in skill.items()} for i, t in enumerate(tags) if ruled[i] and t != 'YUA'}
    aa = average_autonomy(p)
    out = dict(about='inferred from the POP_Init files of ' + a.ref, rulers=rulers)
    if a.run:
        import engine_result
        own = average_autonomy(engine_result.load(a.run))
        print('average autonomy of the run does not fit the taxes in', ' '.join(t for t, v in aa.items() if v and own.get(t) and (own[t][1] < v[0] or own[t][0] > v[1])) or 'no country')
    exact = sum(1 for v in aa.values() if v and v[1] - v[0] <= 5)
    print('%d rulers; average autonomy: %d within one point, %d only a lower bound, no fit: %s' % (
        len(rulers), exact, sum(1 for v in aa.values() if v) - exact, ' '.join(t for t, v in aa.items() if not v)))
    if a.engine:
        run = Runs(a, out)
        personalities(a, out, p, run)
        power_projection(a, run, out, p)
    if a.run and a.src: autonomy(a, out, p)
    with open(a.out, 'w') as f: json.dump(out, f, indent=0, sort_keys=True)


if __name__ == '__main__':
    main()
