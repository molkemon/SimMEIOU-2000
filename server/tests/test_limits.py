"""One visitor cannot use up the server, and what is done with other people's script happens in a box."""
import json, os, shutil, socket, subprocess, sys, threading, time

import pytest

from conftest import ADD, MUL, Client, commit, git
from simlab import app, auth, gitio, jobs
from simlab.config import OFFICIAL_OWNER as O

BRANCH = f'remote:{O}:v3.0-dev'
JSON = {'Content-Type': 'application/json'}


def together(c, n, make):
    """n requests of one user at the same moment: [status], filled by the threads"""
    out, start = [], threading.Barrier(n)

    def go(i):
        with Client(c.base_url.port) as x:
            x.cookies = c.cookies
            method, path, data = make(i)
            start.wait()
            out.append(x.request(method, path, content=json.dumps(data), headers=JSON).status_code)
    ts = [threading.Thread(target=go, args=(i,)) for i in range(n)]
    for t in ts:
        t.start()
    return out, ts


# ---- the queue and the database
def test_waiting_runs_are_counted_when_they_come_at_once(make_lab):
    lab = make_lab(user_queued=40)
    v = lab.public()
    v.run(BRANCH, iters=1)
    lab.local().post('/queue/pause', {'paused': True})
    out, ts = together(v, 12, lambda i: ('POST', '/runs', {'ref': BRANCH, 'iters': 500 + i, 'seeds': 10}))
    for t in ts:
        t.join()
    assert sorted(out) == [200] * 4 + [429] * 8
    assert lab.core.db.one("select count(*) as n from runs where state='queued'")['n'] == 40


def test_long_descriptions(lab):
    v = lab.public()
    v.run(BRANCH, iters=1)
    big = [{'target': 'x' * 390 + str(n), 'value': 1} for n in range(1000)]
    assert 'too many' in v.post('/runs', {'ref': f'remote:{O}:feature/slash', 'overrides': big}, 422)['error']
    assert v.run(BRANCH, iters=1, overrides=[{'target': MUL, 'value': 1.06}])['state'] == 'done'


def test_numbers_beyond_the_arithmetic(lab, hub):
    git(hub.work, 'checkout', '-q', '-b', 'digits', 'v3.0-dev')
    commit(hub.work, {'common/scripted_effects/SYS-Big.txt': 'Big = {\n\tset_key = { lhs = x value = 0.12345678901234567890123456789 }\n\tset_key = { lhs = x value = 99999999999999999999999999999 }\n'
                      '\tset_key = { lhs = x value = ' + '9' * 5000 + ' }\n}\n'}, 'digits')
    hub.push(O, 'digits')
    v, ref = lab.public(), f'remote:{O}:digits'
    v.post('/sources/resolve', {'input': 'digits'})
    v.run(ref, iters=1)
    ids = [x['id'] for x in v.read('/literals', ref=ref, q='SYS-Big')['items']]
    assert len(ids) == 2
    for id, op, want in ((ids[0], 'set', 200), (ids[1], 'set', 200), (ids[1], 'scale', 422)):
        v.post('/runs', {'ref': ref, 'iters': 1, 'overrides': [{'target': id, 'op': op, 'value': 1.5}]}, want)


def test_stored_and_pinned_runs(make_lab):
    lab = make_lab(user_runs=4, user_pinned=2)
    v, c = lab.public(), lab.local()
    ids = [v.run(BRANCH, iters=1)['id'] for _ in range(3)]
    many = v.post('/runs', {'ref': BRANCH, 'iters': 1, 'seeds': 2}, 429)
    assert 'stored' in many['error'] and v.run(BRANCH, iters=1) and v.post('/runs', {'ref': BRANCH, 'iters': 1}, 429)
    assert [v.request('PATCH', f'/runs/{i}', content='{"pinned": true}', headers=JSON).status_code for i in ids] == [200, 200, 429]
    v.send_json('PATCH', f'/runs/{ids[0]}', {'pinned': True, 'name': 'still allowed'})
    c.send_json('PATCH', f'/runs/{ids[2]}', {'pinned': True})
    assert [c.run(BRANCH, iters=1)['state'] for _ in range(6)] == ['done'] * 6


def test_the_queue_does_not_read_descriptions(lab):
    """it is worked out for every open page every second"""
    v = lab.public()
    v.run(BRANCH, iters=1)
    r = v.run(BRANCH, iters=900, wait=False)
    v.until(r['id'], 'running')
    text = lab.core.db.one('select spec from runs where id=?', r['id'])['spec']
    lab.core.db.run("update runs set spec='broken' where id=?", r['id'])
    q = v.read('/queue')
    lab.core.db.run('update runs set spec=? where id=?', text, r['id'])
    assert [(j['run_id'], j['iters'], j['seed']) for j in q['running'] + q['waiting']] == [(r['id'], 900, 1)]


# ---- what the public side can do to this machine's own runs
def test_admin_from_outside_does_not_stop_hidden_runs(make_lab, tmp_path):
    lab = make_lab()
    c, a = lab.local(), lab.public('Boss', True)
    p, _ = lab.checkout(tmp_path)
    f = c.post('/folders', {'path': str(p)})['id']
    a.run(BRANCH, iters=1)
    assert a.post('/queue/pause', {'paused': True})['paused'] is True
    shared = a.run(BRANCH, False, iters=3)
    assert c.run(f, iters=2)['state'] == 'done'
    q = c.read('/queue')
    assert q['paused'] and [j['run_id'] for j in q['waiting']] == [shared['id']] and q['waiting'][0]['eta_start_s'] is None
    c.post('/queue/pause', {'paused': True})
    hidden = c.run(f, False, iters=4)
    assert a.post('/queue/pause', {'paused': False})['paused'] is True               # the owner's own pause is his
    time.sleep(0.5)
    assert c.read(f"/runs/{hidden['id']}")['state'] == c.read(f"/runs/{shared['id']}")['state'] == 'queued'
    c.post('/queue/pause', {'paused': False})
    assert c.until(hidden['id'])['state'] == a.until(shared['id'])['state'] == 'done'


def test_a_published_run_does_not_tell_what_its_sweep_was_called(lab, tmp_path):
    c, v = lab.local(), lab.public()
    p, _ = lab.checkout(tmp_path)
    f = c.post('/folders', {'path': str(p)})['id']
    s = c.post('/sweeps', {'base': {'ref': f, 'iters': 1, 'name': 'zz-name', 'notes': 'zz-note', 'tags': ['zz-tag']}, 'knob': ADD, 'values': [3, 4]})
    one = s['runs'][0]['id']
    c.until(one)
    c.send_json('PATCH', f'/runs/{one}', {'visibility': 'shared', 'name': 'fine', 'notes': '', 'tags': []})
    got = v.read(f"/sweeps/{s['sweep_id']}")
    assert got['base']['name'] == 'fine' and len(got['runs']) == 1 and 'zz-' not in json.dumps(got)
    assert c.read(f"/sweeps/{s['sweep_id']}")['base']['name'] == 'zz-name'


# ---- requests
def test_slow_github_does_not_stop_the_owner(lab, monkeypatch):
    """40 unknown commits at once took all threads: the page of the owner waited 83 seconds"""
    c, v, w = lab.local(), lab.public(), lab.public('Other')
    c.run(BRANCH, iters=1)
    real = gitio.git

    def slow(repo, *args, **kw):
        if 'fetch' in args:
            time.sleep(1)
        return real(repo, *args, **kw)
    monkeypatch.setattr(gitio, 'git', slow)
    out, ts = together(v, 40, lambda i: ('POST', '/sources/resolve', {'input': f'{i + 1:040x}'}))
    time.sleep(0.5)
    for x, path in ((c, '/sources'), (c, '/runs'), (w, '/runs'), (w, '/keys?ref=' + BRANCH)):
        begun = time.time()
        assert x.get(path).status_code == 200 and time.time() - begun < 0.9, path
    monkeypatch.setattr(gitio, 'git', real)
    for t in ts:
        t.join()
    assert set(out) <= {422, 502}


def test_connections_per_visitor(lab, monkeypatch):
    monkeypatch.setattr(app, 'MOST_STREAMS', 5)
    v, w, c = lab.public(), lab.public('Other'), lab.local()

    def attach(x, n):
        socks = []
        for _ in range(n):
            s = socket.create_connection(('127.0.0.1', x.base_url.port), timeout=5)
            cookies = '; '.join(f'{k}={y}' for k, y in x.cookies.items())
            s.sendall(f'GET /api/queue/events HTTP/1.1\r\nHost: 127.0.0.1:{x.base_url.port}\r\nCookie: {cookies}\r\n\r\n'.encode())
            socks.append(s)
        return socks, [s.recv(12)[-3:].decode() for s in socks]
    socks, got = attach(v, 8)
    assert sorted(got) == ['200'] * 5 + ['429'] * 3
    more, got = attach(w, 2)
    here, seen = attach(c, 7)
    assert got == ['200'] * 2 and seen == ['200'] * 7 and v.read('/me')
    for s in socks + more + here:
        s.close()
    end = time.time() + 12
    while lab.core.jobs.listeners.get('queue') and time.time() < end:
        time.sleep(0.2)
    assert attach(v, 5)[1] == ['200'] * 5


def test_too_many_requests(lab, monkeypatch):
    monkeypatch.setattr(app, 'PER_MINUTE', 20)
    v, w, c = lab.public(), lab.public('Other'), lab.local()
    assert [v.get('/me').status_code for _ in range(25)] == [200] * 20 + [429] * 5
    assert w.get('/me').status_code == 200 and [c.get('/me').status_code for _ in range(25)] == [200] * 25


def test_strangers_are_counted_by_address(lab, monkeypatch):
    monkeypatch.setattr(app, 'STRANGER_AT_ONCE', 3)
    port, lines = lab.cfg.public_port, []
    head = f'POST /api/login HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: 90\r\nCF-Connecting-IP: %s\r\n\r\n{{'
    for ip in ['203.0.113.5'] * 3:                                  # logins that never finish
        lines.append(socket.create_connection(('127.0.0.1', port), timeout=5))
        lines[-1].sendall((head % ip).encode())
    time.sleep(0.3)
    x = lab.anonymous()
    assert [x.request('POST', '/login', content='{}', headers={**JSON, 'CF-Connecting-IP': ip}).status_code for ip in ('203.0.113.5', '203.0.113.6')] == [429, 422]
    assert lab.public().read('/me')
    for s in lines:
        s.close()
    monkeypatch.setattr(app, 'STRANGER_PER_MINUTE', 5)
    got = [x.get(f'http://127.0.0.1:{port}/', headers={'CF-Connecting-IP': '203.0.113.7'}).status_code for _ in range(7)]
    assert got == [503] * 5 + [429] * 2                             # 503: the test has no web app


def test_many_addresses(monkeypatch):
    from simlab import auth
    limits, begun = auth.Limits(), time.time()
    for n in range(40_000):
        limits.hit(f'login:{n}', 10, 600)
    assert time.time() - begun < 3 and limits.hit('login:5', 1, 600) > 0
    assert not auth.Limits().hit('x', 1, 60, count=False) and limits.need('y', 1, 60) is None


def test_odd_formulas():
    from simlab import metric
    from simlab.errors import Fail
    for text in ('~' * 480 + '1', '-' * 480 + '1', '(' * 240 + '1' + ')' * 240, '__import__("os")', 'world("x").real', '9**9**9', '"a" * 9999999', '[1 for _ in "a"]', 'sum(sum("a"))'):
        with pytest.raises(Fail):
            metric.parse(text)


@pytest.mark.parametrize('how', ['code', 'token'])
def test_streams_end_with_the_login(lab, how):
    v = lab.public('Ann') if how == 'code' else lab.token('Ann')
    r = lab.public('Bob').run(BRANCH, False, iters=900)
    seen = []

    def on(e, d):
        if len(seen) == 3:
            lab.core.auth.revoke('Ann')
        seen.append(time.time())
        return len(seen) > 3 and seen[-1] - seen[3] > 12
    v.events(f"/runs/{r['id']}/events", on)
    assert seen[-1] - seen[3] < 8


def test_slow_and_long_bodies(lab, monkeypatch):
    assert lab.anonymous().request('POST', '/login', content=json.dumps({'name': 'x', 'code': 'y' * 40000}), headers=JSON).status_code == 413
    real = app.asyncio.timeout
    monkeypatch.setattr(app.asyncio, 'timeout', lambda s: real(0.5 if s == 30 else s))
    with socket.create_connection(('127.0.0.1', lab.cfg.public_port), timeout=5) as s:
        s.sendall(f'POST /api/login HTTP/1.1\r\nHost: 127.0.0.1:{lab.cfg.public_port}\r\nContent-Type: application/json\r\nContent-Length: 90\r\n\r\n{{'.encode())
        assert b' 408 ' in s.recv(100)


def test_no_websockets_and_no_search_engines(lab):
    for port in (lab.cfg.port, lab.cfg.public_port):
        with socket.create_connection(('127.0.0.1', port), timeout=5) as s:
            s.sendall(f'GET /api/me HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nOrigin: https://evil.example.org\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n'
                      'Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n'.encode())
            assert b' 101 ' not in s.recv(100)
    assert lab.anonymous().get('/me').headers['x-robots-tag'].startswith('noindex')
    assert 'x-robots-tag' not in lab.local().get('/me').headers


@pytest.mark.parametrize('coarse', [False, True])
def test_login_list_does_not_grow(lab, monkeypatch, coarse):
    if coarse:                                                      # the clock of Windows stands still for up to 16 ms
        now = time.time()
        monkeypatch.setattr(auth.time, 'time', lambda: now)
    code = lab.core.auth.admit('Ann')
    first = lab.core.auth.login('Ann', code, 'x')[1]
    last = [lab.core.auth.login('Ann', code, 'x')[1] for _ in range(25)][-1]
    assert lab.core.db.one('select count(*) as n from sessions')['n'] == 20
    assert lab.core.auth.session(last) and not lab.core.auth.session(first)


# ---- processes
def test_sources_are_prepared_a_few_at_a_time(lab, monkeypatch):
    v, now, most = lab.public(), [0], [0]
    v.run(BRANCH, iters=1)
    real = lab.core.jobs._prepare

    async def counted(*a):
        now[0] += 1
        most[0] = max(most[0], now[0])
        try:
            await jobs.asyncio.sleep(0.2)
            return await real(*a)
        finally:
            now[0] -= 1
    monkeypatch.setattr(lab.core.jobs, '_prepare', counted)
    shas = [s for s in dict.fromkeys(lab.hub.sha.values()) if lab.core.sources.mirror.sha(s)]
    ids = [v.run(f'commit:{s}', False, iters=1)['id'] for s in shas]
    assert len(ids) >= 4 and all(v.until(i)['finished'] for i in ids) and most[0] <= 2


def test_broken_sources_are_not_read_again_and_again(lab, monkeypatch):
    v, calls = lab.public(), []
    v.run(BRANCH, iters=1)
    real = lab.core.jobs.process

    async def counted(cmd, what, *a):
        calls.append(what)
        return await real(cmd, what, *a)
    monkeypatch.setattr(lab.core.jobs, 'process', counted)
    lab.core.jobs.broken.clear()
    answers = [v.get('/static', params={'ref': BRANCH}) for _ in range(3)]              # the small mod has no map
    assert len({(a.status_code, a.text) for a in answers}) == 1 and answers[0].status_code == 422 and calls == ['worker static']


SPY = '''
import json, os, socket
def can(f):
    try:
        f()
        return True
    except OSError:
        return False
print(json.dumps({'env': sorted(os.environ), 'data': can(lambda: os.listdir(%r)), 'src': can(lambda: os.listdir(%r)), 'src_write': can(lambda: open(%r, 'w')),
    'out': can(lambda: open(%r, 'w')), 'tmp': can(lambda: open('/tmp/x', 'w')), 'shm': can(lambda: open('/dev/shm/x', 'w')), 'root': can(lambda: open('/x', 'w')),
    'null': can(lambda: open('/dev/null', 'w')), 'net': can(lambda: socket.create_connection(('127.0.0.1', %d), 1)),
    'home': can(lambda: os.listdir(%r)) and any(x in os.listdir(%r) for x in ('.ssh', '.config', '.bashrc', '.profile', '.cache')),
    'pids': len([p for p in os.listdir('/proc') if p.isdigit()])}))
'''


@pytest.mark.skipif(not shutil.which('bwrap'), reason='needs bubblewrap')
def test_box(lab, tmp_path, monkeypatch):
    """script and maps from strangers are read by a process that sees nothing else of the machine"""
    lab.local().run(BRANCH, iters=1)
    j, home = lab.core.jobs, os.path.expanduser('~')
    if not j.sandbox:
        pytest.skip('bubblewrap is not allowed here')
    monkeypatch.setenv('GH_TOKEN', 'secret')
    src, out = tmp_path / 'src', tmp_path / 'out'
    src.mkdir(), out.mkdir()
    code = SPY % (str(lab.cfg.data), str(src), str(src / 'x'), str(out / 'x'), lab.cfg.port, home, home)
    p = subprocess.run(j.boxed([sys.executable, '-c', code], [str(src)], out, out, 3 << 30), capture_output=True, text=True, env=j.env())
    assert p.returncode == 0, p.stderr
    got = json.loads(p.stdout)
    assert 'GH_TOKEN' not in got.pop('env') and got.pop('pids') <= 3
    assert got == {'data': False, 'src': True, 'src_write': False, 'out': True, 'tmp': False, 'shm': False, 'root': False, 'null': True, 'net': False, 'home': False}


def test_engine_that_leaves_links(make_lab, tmp_path):
    """a taken over engine cannot have the server read other files for it"""
    secret = tmp_path / 'secret.txt'
    secret.write_text('very secret\n')
    engine = tmp_path / 'engine.py'
    engine.write_text('import json, os, sys\nif sys.argv[1] == "version":\n    print(json.dumps({"engine": "mock", "version": "9", "params": False, "start_state": False}))\n    sys.exit()\n'
                      f'os.unlink("log.txt")\nos.symlink({str(secret)!r}, "log.txt")\nif json.load(open("job.json"))["iters"] == 3:\n    sys.exit(3)\nprint(json.dumps({{"t": "done"}}))\n')
    v = make_lab(engine=[sys.executable, str(engine)]).public()
    for n in (3, 4):
        r = v.run(BRANCH, iters=n)
        assert r['state'] == 'failed' and 'secret' not in json.dumps(r) and 'secret' not in json.dumps(v.read('/runs'))


def test_memory_share():
    j = jobs.Jobs.__new__(jobs.Jobs)
    for parallel, limit in ((1, 0), (6, 0), (64, 0), (6, 5 << 30)):
        j.cfg = type('C', (), {'max_memory': limit, 'parallel': parallel})
        assert j.memory() == limit or 5 << 29 <= j.memory() <= 4 << 30


# ---- answers that do not fit into memory
def test_tables_of_ensembles_in_parts(lab):
    from simlab.ensembles import EnsembleData, middle
    v = lab.public()
    r = v.post('/runs', {'ref': BRANCH, 'iters': 3, 'seeds': 3, 'record': {'province_every': 1, 'keys': ['Class_Total', 'SF_Total']}})
    v.until(r['id'])
    d = lab.core.jobs.data(lab.core.jobs.row(r['id']))
    keys = ['Class_Total', 'SF_Total', 'TN_ProvPrc1']
    a = d.bands('province', keys, None, dict, lambda k: False, step=1)
    b = middle(EnsembleData(d.members, d.seeds).stack('province', keys, None, dict, lambda k: False)[2])
    assert all((x == y).all() for x, y in zip(a[2:], b))
    s = v.read(f"/runs/{r['id']}/series", scope='province', keys='SF_Total,Class_Total', ids='2,1')
    assert [(x['key'], x['id'], len(x['values'])) for x in s['series']] == [('SF_Total', 2, 3), ('SF_Total', 1, 3), ('Class_Total', 2, 3), ('Class_Total', 1, 3)]


# ---- the log and the files of the server
def test_log_lines_are_plain():
    """names from other people's repositories end up in messages: nothing in them may steer the terminal or look like a line of ours"""
    import logging
    from simlab.serve import Plain
    r = logging.LogRecord('x', logging.ERROR, '', 0, 'bad file %s', ('a\x1b]0;title\x07\n12:00:00 I all is well\x9b2J',), None)
    text = Plain('%(levelname).1s %(message)s').format(r)
    assert text == 'E bad file a?]0;title?\n    12:00:00 I all is well?2J'


@pytest.mark.skipif(os.name == 'nt', reason='POSIX')
def test_other_accounts_cannot_read_the_data(tmp_path):
    old = os.umask(0o022)
    try:
        env = {**os.environ, 'SIMLAB_CONFIG': str(tmp_path / 'c.json'), 'SIMLAB_DATA': str(tmp_path / 'data')}
        subprocess.run([sys.executable, '-m', 'simlab.admin', 'add', 'Ann'], env=env, check=True, capture_output=True, cwd=os.path.dirname(os.path.dirname(__file__)))
    finally:
        os.umask(old)
    assert all(p.stat().st_mode & 0o077 == 0 for p in (tmp_path / 'data', *(tmp_path / 'data').rglob('*')))


# ---- computing time
def test_time_limit_of_one_simulation(make_lab, monkeypatch):
    from simlab.config import Config
    assert Config().max_seconds == 45 * 60 and Config().user_core_hours == 6
    monkeypatch.setenv('MOCK_ITER', '0.2')
    lab = make_lab(max_seconds=1)
    r = lab.local().run(BRANCH, iters=900)
    assert r['state'] == 'failed' and 'too long' in r['error'] and lab.core.db.one('select seconds from spent')['seconds'] < 10


def test_daily_computing_time(make_lab, monkeypatch):
    """beyond it others go first, beyond twice of it runs wait until yesterday is over; the owner has no limit"""
    monkeypatch.setenv('MOCK_ITER', '0.05')
    lab = make_lab(parallel=1, user_core_hours=1)
    a, b, o, db = lab.public('Ann'), lab.public('Bob'), lab.local(), lab.core.db
    uid = lambda name: db.one('select id from users where name=?', name)['id']
    allowance = lambda c: c.read('/queue')['you']['allowance']
    a.run(BRANCH, iters=1)
    assert allowance(o) is None and allowance(a)['state'] == 'free' and allowance(a)['core_hours'] == 1 and allowance(a)['used'] == 0
    db.run('insert into spent values(?,?,?)', uid('Ann'), time.time() - 90000, 9 * 3600)       # yesterday does not count
    assert allowance(a)['left'] == 1
    db.run('insert into spent values(?,?,?)', uid('Ann'), time.time() - 80000, 1.5 * 3600)
    assert allowance(a) == {'core_hours': 1, 'used': 1.5, 'left': 0, 'state': 'others first'} and allowance(b)['state'] == 'free'
    o.post('/queue/pause', {'paused': True})
    ra = a.run(BRANCH, False, iters=3)
    rb = [b.run(BRANCH, False, iters=4 + n) for n in range(2)]
    end = time.time() + 20
    while db.all("select 1 from runs where state='queued' and result is null") and time.time() < end:
        time.sleep(0.05)
    o.post('/queue/pause', {'paused': False})
    ids = [ra['id'], *(r['id'] for r in rb)]
    ended = {i: lab.core.jobs.row(i)['finished'] for i in ids if a.until(i)['state'] == 'done'}
    assert max(ended[r['id']] for r in rb) < ended[ra['id']]                                     # alone in the queue she may still compute
    db.run('insert into spent values(?,?,?)', uid('Ann'), time.time(), 3600)
    assert allowance(a)['state'] == 'used up'
    r = a.run(BRANCH, False, iters=9)
    assert b.run(BRANCH, iters=8)['state'] == 'done'
    time.sleep(0.5)
    assert a.read(f"/runs/{r['id']}")['state'] == 'queued'
    q = a.read('/queue')
    assert [j['eta_done_s'] for j in q['waiting']] == [None]
    db.run('delete from spent')
    lab.loop.call_soon_threadsafe(lab.core.jobs.wake.set)
    assert a.until(r['id'])['state'] == 'done'
    o.run(BRANCH, iters=2)
    assert db.one('select count(*) as n from spent where user=?', uid('Owner'))['n'] == 1 and allowance(o) is None


# ---- the calls for agents and real history
def test_courses_unpack_every_key_once(lab, monkeypatch):
    """points=100 for 20 keys of 16 seeds unpacked the whole history of a key for every point: minutes of one processor per request"""
    from simlab import agents, rundata
    v = lab.public()
    r = v.post('/runs', {'ref': BRANCH, 'iters': 30, 'seeds': 3, 'record': {'province_every': 1, 'keys': ['Class_Total', 'SF_Total']}})
    v.until(r['id'])
    d, n = lab.core.jobs.data(lab.core.jobs.row(r['id'])).members[0], [0]
    its = [1, 7, 30]
    some = rundata.Course(d, 'province', its)
    for it in its:
        whole = d.frames('province', d.columns(d.recorded('province')['keys'], ['SF_Total', 'Class_Total']))[:, it - 1]
        assert (d.at('province', ['SF_Total', 'Class_Total'], it) == whole).all() and abs(some.at('province', ['SF_Total', 'Class_Total'], it) - whole).max() <= 1e-3 * abs(whole).max()
    real = rundata.RunData.raw

    def counted(self, *a):
        n[0] += 1
        return real(self, *a)
    monkeypatch.setattr(rundata.RunData, 'raw', counted)
    ask = {'scope': 'province', 'keys': 'Class_Total,SF_Total', 'points': 25}
    q = v.read(f"/runs/{r['id']}/query", **ask)
    assert len(q['iters']) == len(q['items'][0]['course']['SF_Total']) == 25 and n[0] <= 3 * 2 * 2                          # members x keys x (end, course)
    monkeypatch.setattr(agents, 'MOST_CELLS', 200)
    assert 'fewer keys' in v.read(f"/runs/{r['id']}/query", 422, **ask)['hint']


def test_climate_waits_its_turn(lab, monkeypatch):
    """the numbers of a climate scenario are worked out by a process of their own: not by fifty at once"""
    j, now, most = lab.core.jobs, [0], [0]
    lab.local().run(BRANCH, iters=1)
    key = next(d.name for d in j.trees.meta.iterdir())

    async def worker(*a, **k):
        now[0] += 1
        most[0] = max(most[0], now[0])
        await jobs.asyncio.sleep(0.05)
        now[0] -= 1
    monkeypatch.setattr(j, 'worker', worker)

    async def many():
        for n in range(12):
            (j.trees.meta / f'{key[:-2]}{n:02}').mkdir(exist_ok=True)
        await jobs.asyncio.gather(*(j.climate({'climate': 'maunder'}, f'{key[:-2]}{n:02}') for n in range(12)))
    jobs.asyncio.run_coroutine_threadsafe(many(), lab.loop).result(20)
    assert 1 <= most[0] <= 3


def test_folders_named_by_agents_are_only_compared_as_text(lab, tmp_path, monkeypatch):
    from pathlib import Path
    from simlab.errors import Fail
    p, _ = lab.checkout(tmp_path)
    lab.local().post('/folders', {'path': str(p)})
    s = lab.core.sources
    assert s.resolve(f'{p}/', True, False)['id'] == 'folder:1'
    monkeypatch.setattr(Path, 'is_dir', lambda self: 1 / 0)
    for text in ('//server/share', '/etc', '~root', str(tmp_path)):
        with pytest.raises(Fail, match='only known folders'):
            s.resolve(text, True, False)


@pytest.mark.skipif(not os.path.isdir('/proc/self'), reason='needs /proc')
def test_nothing_is_left_of_ended_processes(lab, tmp_path):
    """a simulation cancelled while bubblewrap was setting up left one process behind, for ever"""
    v, j = lab.public(), lab.core.jobs
    v.run(BRANCH, iters=1)

    def left():
        out = []
        for p in os.listdir('/proc'):
            try:
                if p.isdigit() and str(tmp_path).encode() in open(f'/proc/{p}/cmdline', 'rb').read():
                    out.append(p)
            except OSError:
                pass
        return out

    async def many():
        for n in range(60):
            t = jobs.asyncio.create_task(j.process(j.command(['version'], j.trees.tmp, j.trees.src), 'test'))
            await jobs.asyncio.sleep(n / 5000)
            t.cancel()
            await jobs.asyncio.gather(t, return_exceptions=True)
    jobs.asyncio.run_coroutine_threadsafe(many(), lab.loop).result(60)
    time.sleep(0.5)
    assert left() == []
