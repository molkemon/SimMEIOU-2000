"""Run descriptions, results, exports, and that a full run works over HTTP."""
import io, struct, zipfile

import numpy as np
import pytest

from conftest import ADD, FILES, MUL, git, write
from simlab.config import OFFICIAL_OWNER as O
from simlab.errors import Fail

BRANCH = f'remote:{O}:v3.0-dev'


def test_full_run(lab):
    c = lab.public('Ann')
    r = c.post('/runs', {'ref': BRANCH, 'iters': 30, 'name': 'my run', 'notes': 'why', 'tags': ['t'], 'record': {'province_every': 10, 'keys': ['Class_Total', 'nope']},
                         'overrides': [{'target': ADD, 'op': 'set', 'value': 4}]})
    ev = c.events(f"/runs/{r['id']}/events", lambda e, d: e == 'state' and d['state'] == 'done')
    kinds = {e for e, _ in ev}
    assert {'progress', 'state', 'log'} <= kinds
    p = [d for e, d in ev if e == 'progress' and d['iter']]
    assert p[-1]['iter'] == 30 and set(p[-1]) == {'iter', 'iters', 'phase', 'eta_s', 'sample'} and [d['iter'] for d in p] == sorted(d['iter'] for d in p)
    r = c.read(f"/runs/{r['id']}")
    assert r['state'] == 'done' and r['iter'] == 30 and r['data'] and r['author'] == 'Ann' and r['summary'] and not r['moved'] and r['visibility'] == 'shared'
    u = f"/runs/{r['id']}"
    ix = c.read(u + '/index')
    assert ix['iters'] == [10, 20, 30] and ix['series']['world']['iters'] == list(range(1, 31)) and ix['ids'] == {'province': [1, 2], 'country': ['DAN', 'SWE']} and ix['series']['province'] == {'iters': [10, 20, 30], 'keys': ['Class_Total']}
    s = c.read(u + '/series', scope='province', ids='2,1', keys='Class_Total')
    assert s['iters'] == [10, 20, 30] and [x['id'] for x in s['series']] == [2, 1]
    raw = c.read(u + '/table', scope='province', keys='SF_Total,Class_Total')
    n, m = struct.unpack('<II', raw.content[:8])
    assert (n, m) == (2, 2) and raw.headers['x-keys'] == 'SF_Total,Class_Total' and np.frombuffer(raw.content, '<i4', 2, 8).tolist() == [1, 2]
    v = np.frombuffer(raw.content, '<f4', 4, 16).reshape(2, 2)
    assert v[1, 0] == pytest.approx(s['series'][1]['values'][-1], rel=1e-5)
    assert len(c.read(u + '/table', scope='country', keys='Class_Total', iter=20).content) == 8 + 8 + 8
    w = c.read(u + '/series', keys=ix['keys']['world'][0])
    assert len(w['series'][0]['values']) == 30
    assert '@@' in c.read(u + '/export/patch').text
    csv = c.read(u + '/export/csv', keys='Class_Total').text.splitlines()
    assert csv[0].endswith('id,Class_Total') and csv[1].startswith('1,')
    assert ix['warnings'] == [] and next(x for x in c.read(u + '/checks') if x['id'] == 'script-endless-loops')['status'] == 'ok'
    z = zipfile.ZipFile(io.BytesIO(c.read(u + '/export/popinit').content))
    assert z.namelist() == ['00-POP_Init-0.txt'] and b'_v={v=aaa n=' in z.read(z.namelist()[0])
    for path, params in (('/table', {'keys': 'bad'}), ('/table', {}), ('/table', {'keys': 'Class_Total', 'scope': 'moon'}), ('/table', {'keys': 'Class_Total', 'iter': 7}),
                         ('/table', {'keys': 'Class_Total', 'iter': '-1'}), ('/series', {'scope': 'province', 'ids': '99', 'keys': 'Class_Total'})):
        c.read(u + path, 422, **params)
    assert c.send_json('PATCH', u, {'name': 'new', 'pinned': True, 'tags': ['a', 'b']})['pinned']
    assert [x['name'] for x in c.read('/runs', pinned=1, mine=1, q='new b')] == ['new']
    assert 'visibility' not in lab.public('Bob').read(u)                    # how somebody else set it is not said
    c.send_json('PATCH', u, {'visibility': 'local'}, 422)
    c.send_json('PATCH', u, {'state': 'x'}, 422)
    other = lab.public('Bob')
    other.send_json('PATCH', u, {'name': 'x'}, 403)
    other.send_json('DELETE', u, status=403)
    c.send_json('DELETE', u)
    c.read(u, 404)


def test_loops_are_shown():
    from simlab.rundata import RunData
    d = RunData.__new__(RunData)
    d.index = {'warnings': [{'kind': 'endless_loop', 'def': 'Some_Effect', 'file': 'common/scripted_effects/X.txt', 'line': 12, 'iter': 3, 'count': 350}, {'kind': 'skipped'}, 'junk']}
    x = d.script_check()
    assert (x['status'], x['value']) == ('warn', 1) and x['detail'] == 'Some_Effect (common/scripted_effects/X.txt line 12): 350 times, first in iteration 3'
    d.index = {}
    assert d.warnings() == [] and d.script_check()['status'] == 'ok'


NAN, INF = float('nan'), float('inf')


@pytest.mark.parametrize('change', [
    {'ref': None}, {'ref': 5}, {'ref': 'nope'}, {'ref': '../../etc'}, {'iters': 0}, {'iters': 1001}, {'iters': '5'}, {'iters': True}, {'iters': 5.5}, {'seed': -1}, {'seed': 2 ** 40},
    {'name': 5}, {'name': 'x' * 201}, {'finalise': 'yes'}, {'surprise': 1}, {'visibility': 'local'}, {'visibility': 'everybody'}, {'patches': 'all'}, {'base_run': '../x'}, {'base_run': 'a' * 16},
    {'record': {'keys': ['a/b']}}, {'record': {'province_every': 1, 'keys': ['k'] * 400}, 'iters': 1000}, {'record': []}, {'tags': 'x'},
    {'overrides': {}}, {'overrides': [5]}, {'overrides': [{'target': ADD, 'value': '1; rm'}]}, {'overrides': [{'target': ADD, 'value': NAN}]}, {'overrides': [{'target': ADD, 'value': INF}]},
    {'overrides': [{'target': ADD, 'value': 1e300}]}, {'overrides': [{'target': ADD, 'value': None}]}, {'overrides': [{'target': ADD, 'value': True}]}, {'overrides': [{'target': ADD, 'op': 'exec', 'value': 1}]},
    {'overrides': [{'target': ADD}]}, {'overrides': [{'target': 'nope', 'value': 1}]}, {'overrides': [{'target': ADD, 'value': 1, 'file': 'x'}]},
])
def test_bad_descriptions(shared, change):
    r = shared.request('POST', '/runs', content=__import__('json').dumps({'ref': BRANCH, 'iters': 5, **change}), headers={'Content-Type': 'application/json'})
    assert r.status_code in (404, 422), (change, r.status_code, r.text)
    assert set(r.json()) <= {'error', 'hint'}


@pytest.fixture(scope='module')
def shared(tmp_path_factory, first_hub):
    from conftest import Lab
    from simlab import gitio
    mp = pytest.MonkeyPatch()
    tmp = tmp_path_factory.mktemp('shared')
    mp.setitem(gitio.ENV, 'GIT_ALLOW_PROTOCOL', 'https:file')
    mp.setenv('MOCK_ITER', '0')
    mp.setenv('SIMLAB_CONFIG', str(tmp / 'config.json'))
    lab = Lab(tmp, first_hub.copy(tmp / 'hub'))
    c = lab.public()
    assert c.run(BRANCH)['state'] == 'done'
    yield c
    lab.stop()
    mp.undo()


def test_values_become_plain_numbers(lab):
    from simlab import specs
    c = lab.public()
    r = c.run(BRANCH)
    meta = lab.core.trees.meta / lab.core.jobs.row(r['id'])['tree']

    def values(patches, *over):
        return {o['id']: o['value'] for o in specs.resolve({'patches': patches, 'overrides': [{'target': t, 'op': op, 'value': v} for t, op, v in over]}, meta)}
    fix = 'common/scripted_effects/SYS-Prod_Misc.txt#Prod_GrowingPeriodHelper#if.set_key.value#0'
    assert values(None) == {fix: '0'} and values([]) == {} and values(['unknown']) == {}
    assert values([], (MUL, 'scale', 1.05), (ADD, 'set', 2)) == {MUL: '1.155'}
    assert values([], (MUL, 'set', 1 / 3)) == {MUL: '0.333'} and values([], (ADD, 'set', 1e-9)) == {ADD: '0'} and values([], (ADD, 'set', -0.0)) == {ADD: '0'}
    assert values([], (ADD, 'scale', 2), (ADD, 'scale', 2)) == {ADD: '8'} and values([], (ADD, 'set', 1500000)) == {ADD: '1500000'}


def test_patch_with_crlf_and_no_last_newline(tmp_path):
    from simlab import apply, exports
    from simlab.literals import scan
    git(tmp_path, 'init', '-q')
    text = 'A = {\r\n\tx = 1\r\n\ty = 2 z = 3\r\n' + '\tq = 0\r\n' * 9 + '\tlast = 7 }'
    name = 'common/scripted_effects/with space.txt'
    write(tmp_path, {name: text})
    over = [(r[5], r[7], v) for r in scan(text, name) for k, v in (('x', '10'), ('z', '0.5'), ('last', '-7.25')) if r[0].endswith(f'#{k}#0')]
    assert len(over) == 3
    (tmp_path / 'p').write_bytes(exports.patch({name: (text.encode(), apply.rewrite(text.encode(), over))}))
    git(tmp_path, '-c', 'core.autocrlf=false', 'apply', '--whitespace=nowarn', 'p')
    got = (tmp_path / 'MEIOUandTaxes1/src' / name).read_bytes().decode()
    assert got == text.replace('x = 1\r', 'x = 10\r').replace('z = 3', 'z = 0.5').replace('last = 7', 'last = -7.25')


def test_csv_holds_no_formulas():
    from simlab.exports import csv_text
    t = csv_text([1, 2], ['=cmd|x', '-ok'], ['K'], np.array([[1.5, np.nan]])).decode('utf-8')
    assert "1,'=cmd|x,1.5\r\n2,'-ok,\r\n" in t


def test_groups_and_missing_values():
    from simlab.rundata import Grouping
    g = Grouping({'groups': {'region': {'a': {'members': [1, 2]}, 'b': {'members': [3], 'name': 'B'}, 'sea': {'members': []}}}}, 'region', [1, 2, 3, 4])
    v = np.array([1.0, np.nan, 5.0, 7.0])
    assert g.names == ['a', 'B', 'sea'] and g.fold(v)[:2].tolist() == [1, 5] and np.isnan(g.fold(v, 'mean')[2])
    assert g.fold(np.array([[1.0, 3.0, 5.0, 7.0]]), 'mean')[0, 0] == 2


def test_literal_ids():
    from simlab.literals import scan
    rows = scan(FILES['common/scripted_effects/SYS-Prod_Misc.txt'], 'f')
    assert [(r[0], r[7]) for r in rows][:2] == [('f#Grow#multiply_key.value#0', '1.05'), ('f#Grow#change_key.value#0', '2')]
    text = 'A = {\n x = 1 x = 2 # x = 3\n l = { 4 5 } "q 6" = 7\n y = z8 }\nB = 9\n'
    rows = scan(text, 'f')
    assert [(r[0], r[7]) for r in rows] == [('f#A#x#0', '1'), ('f#A#x#1', '2'), ('f#A#l.#0', '4'), ('f#A#l.#1', '5'), ('f#A#"q 6"#0', '7')]
    assert all(text[r[5]:].startswith(r[7]) and text.split('\n')[r[3] - 1][r[4] - 1:].startswith(r[7]) for r in rows)


def test_evicted_data(lab):
    c = lab.public()
    keep, drop = c.run(BRANCH), c.run(BRANCH, iters=6)
    c.send_json('PATCH', f"/runs/{keep['id']}", {'pinned': True})
    lab.cfg.quota_runs = 1
    lab.core.jobs.clean()
    assert c.read(f"/runs/{keep['id']}/index")['final'] and c.read(f"/runs/{drop['id']}/index", 410)['hint']
    assert c.read(f"/runs/{drop['id']}")['data'] is False
    lab.cfg.quota_runs = 1 << 40
    assert c.run(BRANCH, iters=6)['data'] and c.read(f"/runs/{drop['id']}/index")


def test_a_run_writes_once_at_its_end(make_lab, monkeypatch):
    """while it calculates: nothing new in its folder, nothing in the database; its world values are there all the same"""
    import time
    monkeypatch.setenv('MOCK_ITER', '0.03')
    lab = make_lab()
    c = lab.public()
    c.run(BRANCH, iters=1)
    r = c.run(BRANCH, wait=False, iters=100)
    u = f"/runs/{r['id']}"

    def disk():
        part = next((lab.cfg.data / 'runs').glob('*.part'))
        return sorted((p.name, p.stat().st_size) for p in part.iterdir()), (lab.cfg.data / 'simlab.sqlite-wal').stat().st_mtime_ns

    def at(n):
        while c.read(u)['iter'] < n:
            time.sleep(0.02)
    at(5)
    before = disk()
    assert [n for n, _ in before[0]] == ['job.json', 'log.txt']
    at(60)
    ix, s = c.read(u + '/index'), c.read(u + '/series', keys='Total Wealth')
    assert ix['final'] is False and ix['iters'] == [] and len(s['series'][0]['values']) >= 60 and c.read(u + '/graphs/prices')['series']
    c.read(u + '/table', 409, keys='Class_Total')
    assert disk() == before and c.read('/queue')['running'][0]['iter'] >= 60
    done = c.until(r['id'])
    folder = lab.cfg.data / 'runs' / lab.core.jobs.row(done['id'])['result']
    assert sorted(p.name for p in folder.iterdir()) == ['data.bin', 'done', 'index.json', 'log.txt', 'state.json.z']
    assert lab.local().read('/status')['disk']['last_run_bytes'] == sum(p.stat().st_size for p in folder.iterdir() if p.name != 'done')


def test_a_short_run_is_too_early_to_judge():
    """ranges of settled sims say nothing about a run that still moves; rules of the script hold at any time"""
    from simlab.app import early
    rows = [{'id': 'price_settled', 'status': 'bad'}, {'id': 'price_food', 'status': 'bad'}, {'id': 'infra_leak', 'status': 'ok'}, {'id': 'shrink_nm', 'status': 'bad'}, {'id': 'script-endless-loops', 'status': 'ok'}]
    short = {x['id']: x for x in early(rows, 60)}
    assert [k for k, x in short.items() if x.get('early')] == ['price_settled', 'price_food', 'shrink_nm']
    assert short['price_food']['log'] == ['Global Food Price'] and short['shrink_nm']['where'] == {'key': 'NM_FillLifeC', 'filter': 'NM_FillLifeC < 0.825'}
    assert not any(x.get('early') for x in early(rows, 350))                                   # a long run that still moves has a problem
    rows[0] = {'id': 'price_settled', 'status': 'ok'}
    assert not any(x.get('early') for x in early(rows, 200))                                   # a short one that stands still can be judged


def test_more_courses_beside_the_usual_ones():
    from simlab import specs
    r = specs.check({'ref': 'x', 'record': {'also': ['NM_FillLifeC', 'Class_Total']}})['record']['keys']
    assert r == [*specs.RECORD_KEYS, 'NM_FillLifeC'] and specs.check({'ref': 'x'})['record']['keys'] is None
    assert specs.check({'ref': 'x', 'record': {'keys': ['A_b'], 'also': ['C_d']}})['record']['keys'] == ['A_b', 'C_d']
    with pytest.raises(Fail):
        specs.check({'ref': 'x', 'record': {'also': ['a/b']}})


def test_no_fix_is_shipped(monkeypatch):
    from simlab import plugins
    monkeypatch.delenv('SIMLAB_FIXES', raising=False)
    assert plugins.patches(None) == []
