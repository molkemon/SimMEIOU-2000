"""Several seeds as one entry, medians and bands, and what counts as a difference."""
import struct
import time

import numpy as np
import pytest

from conftest import ADD
from simlab import ensembles as E
from simlab.config import OFFICIAL_OWNER as O

BRANCH = f'remote:{O}:v3.0-dev'


def table(r):
    n, m = struct.unpack('<II', r.content[:8])
    return np.frombuffer(r.content, '<i4', n, 8).tolist(), np.frombuffer(r.content, '<f4', n * m, 8 + 4 * n).reshape(m, n)


# ---- the arithmetic
def test_standard_seeds_contain_each_other():
    assert E.seed_list(1, 4) == E.seed_list(1, 16)[:4] and len(set(E.seed_list(1, 16))) == 16 and max(E.seed_list(1, 16)) < 2 ** 30


def test_middle():
    assert [x.tolist() for x in E.middle([[1.0], [5.0], [3.0]])] == [[3], [1], [5]]
    mid, low, high = E.middle(np.arange(11.0).reshape(11, 1))
    assert (mid[0], low[0], high[0]) == (5, 1, 9)
    mid, *_ = E.middle([[np.nan, np.nan], [4.0, np.nan], [6.0, np.nan]])                 # not set = 0 where others have a value
    assert mid[0] == 4 and np.isnan(mid[1])


def test_limits_are_students_t():
    # 90 % and 99 %, two-sided, from the usual tables
    assert E.limits(1) == (6.314, 63.657) and E.limits(7) == (1.895, 3.499) and E.limits(500) == (1.697, 2.750) and E.limits(4.9)[0] == 2.132


def signals(a, b, sa=None, sb=None, base=None):
    a, b = np.array(a, float), np.array(b, float)
    d = E.compare(a, b, sa or list(range(len(a))), sb or list(range(len(b))), None if base is None else np.array(base, float))
    return [E.SIGNALS[x] for x in d['signal']], d


def test_paired_differences_see_through_shared_dice():
    dice = np.array([[0.0], [40.0], [-35.0], [12.0]])
    a = 100 + dice
    small = a + [[2.0], [2.1], [1.9], [2.0]]
    assert signals(a, small)[0] == ['clear'] and signals(a, small)[1]['basis'] == 'paired' and signals(a, small)[1]['diff'][0] == pytest.approx(2)
    got, d = signals(a, small, sb=[11, 12, 13, 14])                                      # other dice: the same change drowns
    assert got == ['noise'] and d['basis'] == 'groups'
    assert signals(a, a + [[5.0], [-5.0], [4.0], [-4.0]])[0] == ['noise'] and signals(a, a)[0] == ['noise']
    assert signals(np.full((4, 1), 7.0), np.full((4, 1), 8.0))[0] == ['clear']           # never varies, differs now
    assert signals(a, a + [[1.0], [3.0], [2.0], [1.0]])[0] == ['weak']


def test_one_run_per_side_needs_a_baseline():
    a, b = [[10.0, 10.0, 10.0, 0.0]], [[10.5, 30.0, 10.0, 0.0]]
    assert signals(a, b, [1], [1])[0] == ['unknown', 'unknown', 'noise', 'noise']
    base = [[9.0, 9.0, 9.0, 0.0], [10.0, 10.0, 10.0, 0.0], [11.0, 11.0, 11.0, 0.0], [10.0, 10.0, 10.0, 0.0]]
    got, d = signals(a, b, [1], [1], base)
    assert got == ['noise', 'clear', 'noise', 'noise'] and d['basis'] == 'baseline'


def test_false_alarms_are_as_rare_as_promised():
    rng = np.random.default_rng(5)
    a, b = rng.normal(100, 5, (8, 20000)), rng.normal(100, 5, (8, 20000))
    for d in (E.compare(a, b, list(range(8)), list(range(8))), E.compare(a, b, list(range(8)), list(range(10, 18)))):
        share = np.bincount(d['signal'], minlength=4) / 20000
        assert 0.005 < share[3] < 0.015 and 0.07 < share[2] < 0.11


# ---- on the server
def test_ensemble_is_one_entry(make_lab, monkeypatch):
    lab = make_lab(parallel=2)
    c, other = lab.public('Ann'), lab.public('Bob')
    r = c.post('/runs', {'ref': BRANCH, 'iters': 20, 'seeds': 4, 'name': 'many', 'record': {'province_every': 10, 'keys': ['Class_Total']}})
    assert r['ensemble'] and r['seeds'] == E.seed_list(1, 4) and r['members']['total'] == 4 and r['state'] in ('queued', 'running')
    u = f"/runs/{r['id']}"
    ev = c.events(u + '/events', lambda e, d: e == 'state' and d['state'] == 'done')
    p = [d for e, d in ev if e == 'progress']
    assert p and p[-1]['members']['total'] == 4 and all(0 <= d['iter'] <= 20 for d in p)
    r = c.until(r['id'])
    assert r['state'] == 'done' and r['members']['done'] == 4 and r['iter'] == 20 and r['summary'] and r['data']
    assert [x['id'] for x in c.read('/runs')] == [r['id']] == [x['id'] for x in other.read('/runs', q='many')]
    m = c.read(f"/ensembles/{r['id']}")['runs']
    assert [x['seed'] for x in m] == r['seeds'] and all(x['ensemble_id'] == r['id'] and x['state'] == 'done' for x in m)
    # medians and bands
    one = np.stack([table(c.read(f"/runs/{x['id']}/table", keys='SF_Total,Class_Total'))[1] for x in m])
    ids, v = table(c.read(u + '/table', keys='SF_Total,Class_Total'))
    assert ids == [1, 2] and np.allclose(v, np.median(one, 0), rtol=1e-5) and not np.allclose(one[0], one[1])
    b = c.read(u + '/table', keys='SF_Total,Class_Total', band=1)
    assert b.headers['x-spread'] == 'low,high' and np.allclose(table(b)[1], np.concatenate([np.median(one, 0), one.min(0), one.max(0)]), rtol=1e-5)
    s = c.read(u + '/series', scope='province', ids='1', keys='Class_Total', band=1)
    assert s['iters'] == [10, 20] and all(lo <= x <= hi for x, lo, hi in zip(*(s['series'][0][k] for k in ('values', 'low', 'high'))))
    w = c.read(u + '/index')
    assert w['seeds'] == r['seeds'] and len(w['series']['world']['iters']) == 20
    assert 'seed' in c.read(u + '/export/popinit').headers['content-disposition'] and c.read(u + '/export/patch').text.count('@@') == 2
    assert c.read(u + '/export/csv', keys='Class_Total').text.count('\n') == 3
    # the first member is the single run with the same seed
    assert c.run(BRANCH, iters=20, record={'province_every': 10, 'keys': ['Class_Total']})['cached']
    c.read(f"/ensembles/{m[0]['id']}", 404)
    other.send_json('DELETE', u, status=403)
    c.send_json('PATCH', u, {'name': 'x', 'pinned': True})
    assert all(x['pinned'] for x in c.read(f"/ensembles/{r['id']}")['runs'])
    c.send_json('DELETE', u)
    c.read(f"/runs/{m[1]['id']}", 404)


def test_compare(make_lab):
    lab = make_lab(parallel=2)
    c = lab.public('Ann', admin=True)
    seeds = [1, 5, 6, 7, 8]
    a = c.run(BRANCH, seeds=seeds)
    b = c.run(BRANCH, seeds=seeds, overrides=[{'target': ADD, 'op': 'set', 'value': 9}])
    r = c.read('/compare', a=a['id'], b=b['id'], keys='SF_Total,Class_Total')
    assert r.headers['x-blocks'] == 'a,b,diff,spread,signal' and r.headers['x-basis'] == 'paired;n=5'
    ids, v = table(r)
    v = v.reshape(5, 2, 2)
    assert ids == [1, 2] and (v[4] == 3).all() and np.allclose(v[2], v[1] - v[0], atol=np.abs(v[0]).max() * 0.05)
    w = c.read('/compare/world', a=a['id'], b=b['id'])
    assert w['basis'] == 'paired' and w['items'] and {x['signal'] for x in w['items']} <= set(E.SIGNALS)
    early = c.read('/compare/world', a=a['id'], b=b['id'], iter=1)
    assert {x['key'] for x in early['items']} == {x['key'] for x in w['items']} and [x['a'] for x in early['items']] != [x['a'] for x in w['items']]
    same = c.read('/compare', a=a['id'], b=a['id'], keys='SF_Total')
    assert (table(same)[1][4] == 1).all()
    mv = c.read('/compare/movers', a=a['id'], b=b['id'], keys='SF_Total', hide='noise')
    assert [abs(x['diff']) for x in mv['items']] == sorted((abs(x['diff']) for x in mv['items']), reverse=True) and mv['items'][0]['signal'] == 'clear'
    # single runs: unknown until there is a baseline
    x, y = c.run(BRANCH, iters=6), c.run(BRANCH, iters=6, overrides=[{'target': ADD, 'op': 'set', 'value': 9}])
    r = c.read('/compare', a=x['id'], b=y['id'], keys='SF_Total')
    assert r.headers['x-basis'] == 'none;n=1' and set(table(r)[1][4]) == {0}
    c.post('/baseline', {'id': x['id']}, 422)
    lab.public('Bob').post('/baseline', {'id': a['id']}, 403)
    assert c.post('/baseline', {'id': a['id']})['baseline']['id'] == a['id'] and c.read(f"/runs/{a['id']}")['pinned']
    r = c.read('/compare', a=x['id'], b=y['id'], keys='SF_Total')
    assert r.headers['x-basis'] == 'baseline;n=5' and set(table(r)[1][4]) <= {1, 2, 3}
    c.read('/compare', 404, a='x', b=y['id'], keys='SF_Total')
    c.read('/compare', 422, a=x['id'], b=y['id'])


def test_sweep_of_ensembles_and_limits(make_lab):
    lab = make_lab(parallel=2, user_queued=10)
    c = lab.public('Ann')
    c.run(BRANCH, iters=1)
    s = c.post('/sweeps', {'base': {'ref': BRANCH, 'iters': 5, 'seeds': 3}, 'knob': ADD, 'values': [3, 4]})
    assert [r['members']['total'] for r in s['runs']] == [3, 3]
    q = c.read('/queue')
    assert all(j['sweep_id'] == s['sweep_id'] and j['ensemble_id'] for j in q['running'] + q['waiting'])
    for r in s['runs']:
        assert c.until(r['id'])['state'] == 'done'
    d = c.read(f"/sweeps/{s['sweep_id']}")
    assert d['values'] == [3, 4] and d['base']['seeds'] == E.seed_list(1, 3) and [r['id'] for r in d['runs']] == [r['id'] for r in s['runs']]
    c.post('/sweeps', {'base': {'ref': BRANCH, 'seeds': 6}, 'knob': ADD, 'values': [3, 4]}, 429)
    for bad in (0, 17, -1, 'x', [], [1, None], [2 ** 30], [1.5], list(range(17))):
        c.post('/runs', {'ref': BRANCH, 'seeds': bad}, 422)
    e = c.post('/queue/estimate', {'iters': 5, 'runs': 8})
    assert e['eta_quality'] == 'estimated' and e['eta_done_s'] > c.post('/queue/estimate', {'iters': 5, 'runs': 1})['eta_done_s']


def test_cancelled_ensemble_and_restart(make_lab, monkeypatch):
    monkeypatch.setenv('MOCK_ITER', '0.05')
    lab = make_lab(parallel=1)
    c = lab.local()
    c.run(BRANCH, iters=1)
    r = c.post('/runs', {'ref': BRANCH, 'iters': 20, 'seeds': 3})
    end = time.time() + 20
    while c.read(f"/runs/{r['id']}")['members']['done'] < 1:
        assert time.time() < end
        time.sleep(0.05)
    lab.stop()
    lab.start()
    c = lab.local()
    while c.read(f"/runs/{r['id']}")['members']['done'] < 2:
        time.sleep(0.05)
    r = c.post(f"/runs/{r['id']}/cancel")
    assert r['state'] == 'cancelled' and r['members'] == {'total': 3, 'queued': 0, 'running': 0, 'done': 2, 'failed': 0, 'cancelled': 1}
    assert len(c.read(f"/runs/{r['id']}/index")['seeds']) == 2                            # what is finished stays readable
