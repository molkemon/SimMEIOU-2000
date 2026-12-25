"""Whose turn it is, when things will be done, and what a restart leaves of it."""
import asyncio, subprocess, sys, time

import pytest

from conftest import ADD, MUL
from simlab.app import Core
from simlab.client import Direct
from simlab.config import OFFICIAL_OWNER as O
from simlab.queueing import Job, Speeds, pick, plan

BRANCH = f'remote:{O}:v3.0-dev'
S = Speeds([{'parallel': 1, 'per_iter': 1.0, 'around': 0.0}])


def order(slots, waiting, turns=None, limit=9, running=()):
    return plan(slots, list(running), waiting, turns or {}, limit, S)[1]


# ---- the rules
def test_a_sweep_never_blocks_single_runs():
    jobs = [Job(f'sweep{i}', 1, i, 10) for i in range(20)] + [Job('b', 2, 20, 10), Job('c', 3, 21, 10)]
    got = order(1, jobs, {1: 5, 2: 3, 3: 4})
    assert got[:4] == ['b', 'c', 'sweep0', 'sweep1'] and len(got) == 22


def test_three_people_take_turns():
    jobs = [Job(f'{a}{i}', a, 10 * a + i, 10) for a in (1, 2, 3) for i in range(3)]
    got = order(1, jobs)
    assert sorted(got[:3]) == ['10', '20', '30'] and [x[0] for x in got[:3]] == [x[0] for x in got[3:6]] == [x[0] for x in got[6:]]


def test_nobody_starves_while_others_keep_adding():
    waiting, turns, turn, since = [Job('old', 1, 0, 10)], {1: 0, 2: 0, 3: 0}, 0, 0
    turns[1] = 1000
    turn = 1000
    for n in range(1, 50):
        waiting += [Job(f'x{n}', 2, n, 10), Job(f'y{n}', 3, n, 10)]
        j = pick(waiting, [], turns, 3)
        waiting.remove(j)
        turn += 1
        turns[j.author] = turn
        if j.id == 'old':
            since = n
            break
    assert 0 < since <= 3


def test_limit_only_while_others_wait():
    mine = [Job(f'a{i}', 1, i, 10) for i in range(4)]
    assert pick(mine, [1, 1, 1], {}, 3).id == 'a0'                                       # alone: the whole machine
    assert pick(mine + [Job('b', 2, 9, 10)], [1, 1, 1], {1: 0, 2: 99}, 3).id == 'b'


def test_boost_and_own_order():
    jobs = [Job('a', 1, 5, 10), Job('b', 1, 2, 10), Job('c', 2, 1, 10), Job('z', 3, 99, 10, boost=True)]
    assert order(1, jobs) == ['z', 'c', 'b', 'a']


def test_times():
    out, _ = plan(2, [Job('r', 1, left=50.0)], [Job(f'a{i}', 1, i, 10) for i in range(3)], {}, 9, S)
    assert out['r'] == (0, 50) and [out[f'a{i}'] for i in range(3)] == [(0, 10), (10, 20), (20, 30)]
    slow = Speeds([{'parallel': 1, 'per_iter': 1.0, 'around': 2.0}, {'parallel': 2, 'per_iter': 2.0, 'around': 2.0}])
    out, _ = plan(2, [], [Job('a', 1, 0, 10), Job('b', 1, 1, 10)], {}, 9, slow)
    assert out['a'][1] == out['b'][1] > 12                                               # slower side by side


def test_unknown_is_unknown():
    out, ids = plan(1, [], [Job('a', 1, 0, 10), Job('b', 2, 1, 10)], {}, 9, Speeds())
    assert out == {'a': (0, None), 'b': (None, None)} and ids == ['a', 'b']
    out, _ = plan(2, [Job('r', 1), Job('s', 1, left=5.0)], [Job('a', 1, 0, 10), Job('b', 2, 1, 10)], {}, 9, S)
    assert out['s'] == (0, 5) and out['a'] == (None, None) == out['b']


def test_equal_runs_share_a_slot():
    out, ids = plan(1, [], [Job('a', 1, 0, 10, 'k'), Job('b', 2, 1, 10, 'x'), Job('c', 3, 2, 10, 'k')], {}, 9, S)
    assert ids == ['a', 'c', 'b'] and out['a'] == out['c'] == (0, 10)


# ---- on the running server
def finished(c, ids):
    rows = {r['id']: r for r in c.read('/runs')}
    return [r['id'] for r in sorted((rows[i] for i in ids), key=lambda r: (r['finished'] or 'z', r['id']))]


def starts(lab, ids):
    return [r['id'] for r in lab.core.db.all('select id from runs order by started, pos') if r['id'] in ids]


def test_sweep_and_two_guests(make_lab, monkeypatch):
    lab = make_lab(parallel=1)
    a, b, c = lab.public('Ann'), lab.public('Bob'), lab.public('Cid')
    a.run(BRANCH, iters=1)
    monkeypatch.setenv('MOCK_ITER', '0.2')                  # the first one takes until the others wait and were looked at
    sweep = a.post('/sweeps', {'base': {'ref': BRANCH, 'iters': 20, 'name': 's'}, 'knob': ADD, 'values': [3, 4, 5, 6, 7, 8]})
    ids = [r['id'] for r in sweep['runs']]
    one, two = b.run(BRANCH, False, iters=20), c.run(BRANCH, False, iters=21)
    q = b.read('/queue')
    monkeypatch.setenv('MOCK_ITER', '0.01')
    assert q['slots'] == 1 and q['totals']['waiting'] >= 6 and [j['pos'] for j in q['waiting']] == list(range(1, len(q['waiting']) + 1))
    assert q['you']['waiting'] == 1 and sum(j['mine'] for j in q['waiting']) == 1 and q['waiting'][0]['author'] in ('Bob', 'Cid')
    for x in [*ids, one['id'], two['id']]:
        a.until(x)
    got = starts(lab, {*ids, one['id'], two['id']})
    assert set(got[1:3]) == {one['id'], two['id']}, got
    assert [r['name'] for r in a.read(f"/sweeps/{sweep['sweep_id']}")['runs']] == [f's = {v}' for v in (3, 4, 5, 6, 7, 8)]
    assert a.read(f"/sweeps/{sweep['sweep_id']}")['values'] == [3, 4, 5, 6, 7, 8]


def test_estimates_against_the_mock_engine(make_lab, monkeypatch):
    monkeypatch.setenv('MOCK_ITER', '0.04')
    lab = make_lab(parallel=1)
    a = lab.public('Ann')
    assert a.read('/queue/estimate', iters=50) == {'eta_start_s': 0, 'eta_done_s': None, 'eta_quality': 'unknown'}
    a.run(BRANCH, iters=40)
    e = a.read('/queue/estimate', iters=50)
    assert e['eta_quality'] == 'estimated' and 2.0 < e['eta_done_s'] < 6
    many = a.read('/queue/estimate', iters=50, runs=8)
    assert many['eta_start_s'] == 0 and many['eta_done_s'] > e['eta_done_s']            # the first of them starts at once in an empty queue
    r1, r2 = a.run(BRANCH, False, iters=60), a.run(BRANCH, False, iters=30)
    while a.read(f"/runs/{r1['id']}")['iter'] < 15:
        time.sleep(0.05)
    q, t0 = a.read('/queue'), time.time()
    run, wait = q['running'][0], q['waiting'][0]
    assert run['eta_quality'] == 'measured' and wait['eta_quality'] == 'estimated' and wait['eta_start_s'] >= run['eta_done_s'] > 0
    assert q['totals']['eta_all_done_s'] == wait['eta_done_s'] and q['you']['next_start_s'] == wait['eta_start_s']
    a.until(r1['id'])
    assert abs(time.time() - t0 - run['eta_done_s']) < 1.5
    a.until(r2['id'])
    assert abs(time.time() - t0 - wait['eta_done_s']) < 2.5


def test_queue_stream_cancel_move_pause(make_lab, monkeypatch):
    monkeypatch.setenv('MOCK_ITER', '0.1')
    lab = make_lab(parallel=1)
    a, b, boss = lab.public('Ann'), lab.public('Bob'), lab.public('Boss', admin=True)
    a.run(BRANCH, iters=1)
    a.post('/queue/pause', {'paused': True}, 403)
    boss.post('/queue/pause', {'paused': True})
    ids = [a.run(BRANCH, False, iters=100 + n, name=f'n{n}')['id'] for n in range(3)]
    other = b.run(BRANCH, False, iters=99)['id']
    time.sleep(0.5)
    q = a.read('/queue')
    assert q['paused'] and not q['running'] and all(j['eta_start_s'] is None and j['eta_quality'] == 'unknown' for j in q['waiting'])

    def mine():
        return [j['run_id'] for j in a.read('/queue')['waiting'] if j['mine']]
    assert mine() == ids
    a.post(f'/runs/{ids[2]}/move', {'to': 'first'})
    assert mine() == [ids[2], ids[0], ids[1]]
    a.post(f'/runs/{ids[2]}/move', {'to': 1})
    assert mine() == [ids[0], ids[2], ids[1]]
    for bad in ('front', 'x', -1, 99, None, True):
        a.post(f'/runs/{ids[2]}/move', {'to': bad}, 403 if bad == 'front' else 422)
    b.post(f'/runs/{ids[2]}/move', {'to': 'first'}, 403)
    b.post(f'/runs/{ids[2]}/cancel', status=403)
    boss.post(f'/runs/{ids[1]}/move', {'to': 'front'})
    assert a.read('/queue')['waiting'][0]['run_id'] == ids[1]
    a.post('/queue/order', {'run_ids': [ids[1], other, 'x', ids[0]]})
    assert mine() == [ids[1], ids[0], ids[2]]
    a.post('/queue/order', {'run_ids': 'x'}, 422)
    boss.post(f'/runs/{other}/cancel')
    assert b.read(f'/runs/{other}')['state'] == 'cancelled'
    ev = a.events('/queue/events', lambda e, d: bool(d['running']) or boss.post('/queue/pause', {'paused': False}) and False)
    assert ev[-1][1]['running'][0]['run_id'] == ids[1]
    a.post(f'/runs/{ids[1]}/cancel')                         # running: the process ends, the next one starts
    assert a.read(f'/runs/{ids[1]}')['state'] == 'cancelled'
    a.until(ids[0], 'running')
    assert len(lab.core.jobs.work) == 1


def test_equal_requests_run_once(make_lab, monkeypatch):
    monkeypatch.setenv('MOCK_ITER', '0.05')
    lab = make_lab(parallel=2)
    a, b = lab.public('Ann'), lab.public('Bob')
    a.run(BRANCH, iters=1)
    x = a.run(BRANCH, False, iters=30, overrides=[{'target': ADD, 'op': 'set', 'value': 3}])
    a.until(x['id'], 'running')
    y = b.run(BRANCH, False, iters=30, overrides=[{'target': ADD, 'op': 'scale', 'value': 1.5}, {'target': MUL, 'op': 'set', 'value': 1.1}])
    assert b.until(y['id'], 'running') and len(lab.core.jobs.work) == 1
    a.post(f"/runs/{x['id']}/cancel")                        # the other one still wants it
    assert b.until(y['id'])['state'] == 'done' and a.read(f"/runs/{x['id']}")['state'] == 'cancelled'
    z = a.run(BRANCH, False, iters=30, overrides=[{'target': ADD, 'op': 'set', 'value': 3.0}])
    assert z['state'] == 'done' and z['cached'] and z['summary'] == b.read(f"/runs/{y['id']}")['summary']


def test_restart_keeps_the_order(make_lab, monkeypatch, tmp_path):
    monkeypatch.setenv('MOCK_ITER', '0.1')
    lab = make_lab(parallel=1)
    c = lab.local()
    p, _ = lab.checkout(tmp_path)
    folder = c.post('/folders', {'path': str(p)})['id']
    c.run(folder, iters=1)
    ids = [c.run(folder, False, iters=60 + n)['id'] for n in range(3)]
    c.until(ids[0], 'running')
    c.post(f'/runs/{ids[2]}/move', {'to': 'first'})
    pids = [w for w in lab.core.jobs.work]
    assert pids
    lab.stop()
    assert not list((lab.cfg.data / 'runs').glob('*.part/done'))
    monkeypatch.setenv('MOCK_ITER', '0.01')
    lab.start()
    c = lab.local()
    for i in ids:
        assert c.until(i)['state'] == 'done'
    assert starts(lab, set(ids)) == [ids[0], ids[2], ids[1]]
    assert len(list((lab.cfg.data / 'runs').iterdir())) == 4


@pytest.mark.parametrize('engine, error', [("import sys; print('version' in sys.argv and '{\"engine\":\"x\",\"version\":\"1\"}' or '{\"t\":\"error\",\"msg\":\"bad /home/me/x.txt\"}'); sys.exit('version' not in sys.argv)", 'bad <path>'),
                                           ("import sys; 'version' in sys.argv or sys.exit('Boom')", 'Boom'), ("print('{}')", 'the engine stopped')])
def test_broken_engine(make_lab, engine, error):
    import sys
    lab = make_lab(engine=[sys.executable, '-c', engine], sandbox='off')
    r = lab.public().run(BRANCH)
    assert r['state'] == 'failed' and r['error'].startswith(error)


def test_engine_with_its_own_literals(make_lab, tmp_path):
    """an engine with a `params` command decides which numbers exist and what they are called"""
    import sys
    code = tmp_path / 'engine.py'
    code.write_text("import json, sys\na = sys.argv[1:]\nif a[0] == 'version':\n    print(json.dumps({'engine': 'e', 'version': '2', 'params': True}))\n"
                    "elif a[0] == 'params':\n    f = 'common/scripted_effects/SYS-Prod_Misc.txt'\n    t = open(a[2] + '/' + f).read()\n    p = t.index('1.1')\n"
                    "    row = {'id': 'one', 'file': f, 'def': 'Grow', 'line': 2, 'col': 45, 'pos': p, 'text': '1.1', 'stmt': 's', 'used_by': 1}\n    open(a[4], 'w').write(json.dumps(row) + '\\n')\n"
                    "else:\n    print(json.dumps({'t': 'error', 'msg': json.dumps(json.load(open(a[2]))['overrides'])}))\n    sys.exit(1)\n")
    c = make_lab(engine=[sys.executable, str(code)]).public()
    r = c.run(BRANCH, overrides=[{'target': 'one', 'op': 'scale', 'value': 2}])
    assert r['state'] == 'failed' and '"id": "one"' in r['error'] and '"value": "2.2"' in r['error']
    assert c.read('/literals', ref=BRANCH)['total'] == 1
    c.post('/runs', {'ref': BRANCH, 'overrides': [{'target': ADD, 'value': 1}]}, 422)


@pytest.mark.parametrize('turns', range(5))
def test_the_end_right_after_something_woke_the_queue(lab, turns):
    """with Python 3.11 a cancel() that came in the same moment was lost, and the program never ended"""
    jobs = lab.core.jobs

    async def go():
        await jobs.ready.wait()
        await asyncio.sleep(0.1)
        jobs.wake.set()
        for _ in range(turns):
            await asyncio.sleep(0)
        jobs.loop_task.cancel()
        return await asyncio.wait([jobs.loop_task], timeout=5)
    done, _ = asyncio.run_coroutine_threadsafe(go(), lab.loop).result(20)
    assert done


@pytest.mark.parametrize('turns', range(8))
def test_the_command_line_ends_while_a_process_starts(make_lab, hub, turns):
    """Python 3.11 waits for ever when the start itself is cancelled"""
    lab = make_lab()
    lab.stop()
    d = Direct(cfg=lab.cfg, core=Core(lab.cfg, hub, hub.root.as_uri() + '/'))

    async def go():
        await d.core.jobs.ready.wait()
        t = asyncio.create_task(d.core.jobs.process([sys.executable, '-c', 'import time; time.sleep(60)'], 'worker index'))
        for _ in range(turns):
            await asyncio.sleep(0)
        await d.end()
        return t.done()
    assert asyncio.run_coroutine_threadsafe(go(), d.loop).result(20)
    d.close()


def test_a_child_that_holds_the_pipes(lab):
    """its parent does not end when it is asked to, and Python 3.11 waits until nobody holds the pipes"""
    jobs, child = lab.core.jobs, 'import signal, subprocess, sys, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); ' \
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); print(1, flush=True); time.sleep(60)"

    async def go():
        p = await jobs.spawn([sys.executable, '-c', child], 1 << 30, stdout=subprocess.PIPE)
        await p.stdout.readline()
        return await asyncio.wait([asyncio.create_task(jobs.end(p))], timeout=10)
    assert asyncio.run_coroutine_threadsafe(go(), lab.loop).result(20)[0]
