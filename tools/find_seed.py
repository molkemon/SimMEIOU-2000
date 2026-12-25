#!/usr/bin/env python3
"""Recover the random seed of a committed "new SIM" from its result.

  find_seed.py <sha> [<sha> ...] [--with N]     result also in data/truth/<sha>/seed.json

The seed is the base seed of the option "Run Sim" (POP_StartUp.009): the only random input of the script. Steps
(docs/recon/F-ground-truth.md section 3, generator: A-semantics.md 4.5):
1. POP_StartInit.008 gives every owned province with peasants 0.000-0.099 extra townsmen, drawn in province id order from
   that event's base seed. RE+BG before "Finalise" still contains it. The fixed part is the same in every sim with the same
   starting population, so the other sims bracket it, which leaves a window of a few thousandths per province.
2. All 2^32 seeds are tried against the windows (4 s with 12 threads). One survives (twice: bit 31 never matters).
3. The generator runs backwards: base seed of StartInit.008 -> POP_StartUp.001 -> the option. The number of draws in between
   is the number of nested event calls, counted in the script.
4. Check: from that seed forwards to POP_Census.0015 of the LAST iteration (about 9,000 draws). Its low 17 bits decide the
   50:50 choices of Set_Offer_And_Bid, which can be read back from the offers and stock movements in the data. "rank" is the
   place of the predicted value among all 131,072 by agreement with them: 1 = proof.
"""
import argparse, json, os, re, subprocess, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import popinit as P, simreach as R

A, K, M = 214013, 2531011, 0xffffffff
AINV = pow(A, -1, 1 << 32)
GOODS = (1, 2, 4, 5, 6, 9, 10, 21, 22, 23, 24, 25, 41)
NO_SCOPE = ('if', 'else_if', 'else', 'while', 'hidden_effect')
BRUTE = r'''
#include <cstdint>
#include <cstdio>
#include <thread>
#include <vector>
#include <mutex>
struct C { int k, lo, hi; };                       // k-th drawing province, window in thousandths
static const uint32_t A = 214013u, K = 2531011u;
static inline uint32_t draw(uint32_t& s) { uint32_t lo = s * A + K; s = lo * A + K; return (((s >> 16) & 0x7fff) << 15) | ((lo >> 16) & 0x7fff); }
int main(int, char** v) {
  int n, T = 0; sscanf(v[1], "%d", &T);
  if (scanf("%d", &n) != 1 || n < 12) return 1;
  std::vector<C> c(n); for (auto& x : c) if (scanf("%d %d %d", &x.k, &x.lo, &x.hi) != 3) return 1;
  std::vector<uint32_t> ja(n), jc(n);              // state after 3 draws per province before and the first digit
  for (int i = 0; i < n; i++) { uint32_t a = 1, b = 0; for (int j = 0; j < 6 * c[i].k + 2; j++) { a *= A; b = b * A + K; } ja[i] = a; jc[i] = b; }
  std::mutex m; std::vector<std::thread> t;
  for (int w = 0; w < T; w++) t.emplace_back([&, w] {
    const uint64_t N = 1ull << 32;
    for (uint64_t s0 = N * w / T; s0 < N * (w + 1) / T; s0++) {
      int bad = 0, i = 0;
      for (; i < n; i++) { uint32_t s = ja[i] * (uint32_t)s0 + jc[i]; int r = draw(s) % 10; r += 10 * (draw(s) % 10);
        if ((r < c[i].lo || r > c[i].hi) && ++bad > i / 8) break; }
      if (i == n) { std::lock_guard<std::mutex> g(m); printf("%u %d\n", (uint32_t)s0, bad); }
    } });
  for (auto& x : t) x.join();
}'''


def draw(s):
    """-> new state, 30-bit result"""
    lo = (s * A + K) & M
    s = (lo * A + K) & M
    return s, (((s >> 16) & 0x7fff) << 15) | ((lo >> 16) & 0x7fff)


def nth(s, n):
    """result of the n-th draw (1 = the next one) from state s"""
    a, k, pa, pk, e = 1, 0, A, K, 2 * (n - 1)
    while e:
        if e & 1:
            a, k = a * pa & M, (k * pa + pk) & M
        pa, pk, e = pa * pa & M, (pk * pa + pk) & M, e >> 1
    return draw((s * a + k) & M)[1]


def states_before(out, n):
    """states (bit 31 = 0) whose n-th draw is out"""
    res = set()
    for low in range(1 << 16):
        s = (out >> 15 << 16) | low
        if ((s - K) * AINV & M) >> 16 & 0x7fff == out & 0x7fff:
            for _ in range(2 * n):
                s = (s - K) * AINV & M
            res.add(s & 0x7fffffff)
    return sorted(res)


def calls(block, out=None, cond=()):
    """event calls in the scope of the block itself, in order: [(id, conditions)]; other scopes keep their own state"""
    out = [] if out is None else out
    for k, v in block:
        if k == 'country_event':
            out.append((v if isinstance(v, str) else dict((a, b) for a, b in v if isinstance(b, str))['id'], cond))
        elif k in NO_SCOPE and isinstance(v, list):
            calls(v, out, cond + (v,) if k in ('if', 'else_if') else cond)
    return out


def script_counts(src):
    imm = lambda i: next(v for k, v in src.events[i] if k == 'immediate')
    first = [i for i, _c in calls(imm('POP_StartUp.001'))].index('POP_StartInit.008') + 1
    option = next(v for k, v in src.events['POP_StartUp.009'] if k == 'option' and ('name', 'POP_StartUp.009.a') in v)
    aaa = next(v for k, v in next(v for k, v in option if k == 'hidden_effect') if k == 'AAA')
    chain = [i for i, _c in calls(aaa)]
    body = calls(imm('POP_StartUp.007'))

    def iters(cond, i):                 # the conditions in the loop are about iter only
        for c in cond:
            lim = json.dumps(next(v for k, v in c if k == 'limit'))
            vals = [int(x) for x in re.findall(r'"lhs", "iter"\], \["value", "(\d+)"', lim)]
            if vals and not (i in vals if 'is_key_equal' in lim else (i >= vals[0]) != ('NOT' in lim)):
                return False
        return True
    per = lambda i: [e for e, c in body if iters(c, i)]
    return first, chain.index('POP_StartUp.001') + 1, chain.index('POP_StartUp.007') + 1, per


def prefinal(p, c):
    g = lambda k: p.get('p', f'{c}_{k}')
    return g('Total') - g('Birth') - g('In') + g('Out')


def windows(sha, others, count=120):
    p = P.load(sha)
    ids = p.prov.ids
    ps = [p] + [q for q in map(P.load, others) if len(q.prov.ids) == len(ids) and (q.prov.ids == ids).all()]
    SF = np.stack([prefinal(q, 'SF') for q in ps])
    U = np.stack([prefinal(q, 'RE') + prefinal(q, 'BG') for q in ps])
    own = p.get('p', 'Admin_Wage') > 0
    out = []
    for k, i in enumerate([i for i in np.argsort(ids, kind='stable') if own[i] and SF[0, i] > 0][:count]):
        u = U[SF[:, i] == SF[0, i], i]
        if len(u) >= 5 and 45 <= np.ptp(u) <= 101:
            out.append((k, max(0, U[0, i] - u.min() - 1), min(99, U[0, i] - u.max() + 100)))
    return out


def trade_choices(sha):
    """per region: [(first or second entry of the random_list, or -1 = cannot tell; near the threshold)] in draw order"""
    p = P.load(sha)
    txt = lambda f: re.sub(r'#[^\n]*', '', P.git('show', f'{sha}:{P.SRC}map/{f}').decode('latin-1'))
    blocks = lambda t: re.findall(r'(\w+)\s*=\s*\{((?:[^{}]|\{[^{}]*\})*)\}', t)
    area = {k: [int(x) for x in re.sub(r'\w+\s*=\s*\{[^{}]*\}', '', v).split() if x.isdigit()] for k, v in blocks(txt('area.txt'))}
    row = {int(x): i for i, x in enumerate(p.prov.ids)}
    centre = p.prov.dense_flags()[:, list(p.prov.flag_names).index('TN_SectorCent')]
    S, O, Out, In, D, Sp = (np.stack([p.get('p', f'TN_Sector{x}{q}') for q in GOODS]) for x in
                            ('Stockpile', 'StockpileOffer', 'StockpileOut', 'StockpileIn', 'Dmnd', 'Sply'))
    S = S + Out - In
    res = []
    for _r, v in blocks(txt('region.txt')):
        m = re.search(r'areas\s*=\s*\{([^{}]*)\}', v)
        seq = []
        for q in (x for a in (m[1].split() if m else ()) for x in area.get(a, ())):
            i = row.get(q)
            if i is None or not centre[i]:
                continue
            for j in range(len(GOODS)):
                s, d = int(S[j, i]), int(D[j, i])
                r = s * 1000 // d if d else s * 1000
                surplus = Sp[j, i] >= d
                if r >= 3000 or surplus and r >= 2000:
                    c, risk = -1, min(.9, max(.5, (min(r, 10000) / 1000 * .05 + .4) * .75))
                    if not surplus and s > 400 and O[j, i] > 0 and risk > .515:
                        f = (O[j, i] + Out[j, i]) / s
                        c = 1 if abs(f - .5) < .004 else 0 if abs(f - risk) < .006 else -1
                    seq.append((c, abs(r - 3000) < 60 or bool(surplus) and abs(r - 2000) < 60))
        res.append(seq)
    return res


def rank(low17, seqs, depth=41):
    s, bits = np.arange(1 << 17, dtype=np.uint64), []
    a, k, m = (np.uint64(x) for x in (A, K, M))
    for _ in range(depth):
        lo = (s * a + k) & m
        bits.append((lo >> np.uint64(16)) & np.uint64(1))
        s = (lo * a + k) & m
    score, n = np.zeros(1 << 17), 0
    for seq in seqs:
        for i, (c, unsure) in enumerate(seq[:depth]):
            if unsure:                                  # draw count uncertain from here on
                break
            if c >= 0:
                score += .97 ** i * (bits[i] == c)
                n += .97 ** i
    return int((score > score[low17]).sum()) + 1, score[low17] / n


def find(sha, others, threads=12):
    win = windows(sha, [o for o in others if o != sha])
    if len(win) < 12:
        return {'sha': sha, 'error': f'only {len(win)} usable provinces: need more sims with the same starting population'}
    exe = os.path.join(P.TRUTH, 'brute_seed')
    if not os.path.exists(exe):
        with open(exe + '.cpp', 'w') as f:
            f.write(BRUTE)
        subprocess.check_call(['g++', '-O3', '-march=native', '-pthread', '-o', exe, exe + '.cpp'])
    text = f'{len(win)}\n' + '\n'.join('%d %d %d' % w for w in win)
    hits = [tuple(map(int, x.split())) for x in subprocess.run([exe, str(threads)], input=text, text=True, check=True,
                                                               stdout=subprocess.PIPE).stdout.splitlines()]
    hits = [(s, bad) for s, bad in hits if s >> 30 == 0]
    first, nth_001, nth_007, per = script_counts(R.Source(sha))
    p = P.load(sha)
    n = int(p.get('c', 'iter')[p.ctry.index()['AAA']]) // 1000
    before = sum(len(per(i)) for i in range(n - 1)) + per(n - 1).index('POP_Census.0015') + 1
    seqs, res = trade_choices(sha), []
    for s8, bad in hits:
        for s1 in states_before(s8, first):
            if s1 >> 30:
                continue                                # a base seed is a draw: 30 bits
            for b in states_before(s1, nth_001):
                last = nth(nth(b, nth_007), before)
                r, sc = rank(last & 0x1ffff, seqs)
                res.append({'seed': b, 'rank': r, 'agreement': round(float(sc), 3), 'windows': len(win), 'missed': bad,
                            'start_init_008': s8, 'start_up_001': s1, 'census_0015_last': last})
    res.sort(key=lambda x: x['rank'])
    return {'sha': sha, 'iterations': n, 'draws_in_loop': before, **(res[0] if res else {'error': 'no seed fits'}),
            'alternatives': [x['seed'] for x in res[1:]]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('sha', nargs='+')
    ap.add_argument('--with', dest='count', type=int, default=30, help='how many cached sims to bracket with')
    a = ap.parse_args()
    cached = [d for d in os.listdir(P.TRUTH) if os.path.exists(os.path.join(P.TRUTH, d, 'popinit.npz'))]
    when = dict(x.split() for x in P.git('log', '--no-walk', '--format=%h %ct', *cached).decode().splitlines())
    for s in a.sha:
        sha = P.resolve(s)
        t = int(P.git('log', '-1', '--format=%ct', sha))
        near = sorted(cached, key=lambda c: abs(int(when.get(c, 0)) - t))[:a.count]
        r = find(sha, near)
        with open(os.path.join(P.TRUTH, sha, 'seed.json'), 'w') as f:
            json.dump(r, f, indent=1)
        print(json.dumps(r), flush=True)


if __name__ == '__main__':
    main()
