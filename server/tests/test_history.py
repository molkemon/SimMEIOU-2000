"""Climate scenarios and real history: applied to runs, absent without a trace where the data is missing."""
import json

import pytest

import little
from simlab import history
from simlab.config import OFFICIAL_OWNER as O

BRANCH = f'remote:{O}:v3.0-dev'


@pytest.fixture
def small(make_lab, tmp_path):
    mod, game = little.make(tmp_path / 'little')
    lab = make_lab(eu4=str(game))
    c = lab.local()
    return lab, c, c.post('/folders', {'path': str(mod)})['id']


def shift(id):
    rows = json.loads((history.FOLDER / 'climate' / 'scenarios.json').read_text(encoding='utf-8'))['scenarios']
    return next(r['temp'] for s in rows if s['id'] == id for r in s['regions'] if r['region'] == 'france_superregion')


def test_climate_scenarios(small, monkeypatch):
    lab, c, ref = small
    items = c.read('/history/climate', ref=ref)['items']
    assert items[0]['id'] == 'script' and items[0]['default'] and {'1356', 'maunder'} <= {s['id'] for s in items} and all(s['sources'] for s in items[1:])
    a, b = c.run(ref, iters=2, name='as it is'), c.run(ref, iters=2, climate='maunder')
    assert a['state'] == b['state'] == 'done' and a['climate'] is None and b['climate'] == 'maunder' and shift('maunder') < 0
    assert lab.core.jobs.row(a['id'])['result'] != lab.core.jobs.row(b['id'])['result']
    patch = c.get(f"/runs/{b['id']}/export/patch").text
    new = f"{little.WARMTH[1] + shift('maunder'):.3f}".rstrip('0')
    assert f'lhs = Land_AvgTemp value = {new}' in patch and patch.count('\n+\t\t') == 5 and 'value = 0.139' in patch
    assert c.run(ref, iters=2, climate='script')['cached']                                      # the script as it stands is no change
    r = c.read('/compare/query', a=a['id'], b=b['id'])
    assert r['differs'] == {'climate': [None, 'maunder']}
    e = c.post('/runs', {'ref': ref, 'climate': 'tropical'}, 422)
    assert 'maunder' in e['hint']
    c.post('/runs', {'ref': ref, 'climate': '../x'}, 422)


def test_a_scenario_is_a_shift_on_top_of_a_fix(tmp_path):
    """fix 5.934 -> 5.0, scenario 5.934 -> 5.5: together 4.566; what the user sets himself wins over both"""
    import gzip
    from simlab import literals, specs
    row = ['a#b#c#0', 'a', 'b', 1, 2, 3, 'x', '5.934', 'Land_AvgTemp', 1]
    (tmp_path / 'literals.json.gz').write_bytes(gzip.compress(json.dumps([row]).encode()))
    (tmp_path / 'knobs.json').write_text('{"knobs": []}')
    (tmp_path / 'patches.json').write_text(json.dumps([{'id': 'fix', 'default': False, 'edits': [[row[0], '5.0']]}]))
    (tmp_path / history.CLIMATE).write_bytes(gzip.compress(json.dumps({'scenarios': {'cold': [{'id': row[0], 'file': 'a', 'line': 1, 'col': 2, 'pos': 3, 'text': '5.934', 'value': '5.5'}]}}).encode()))

    def value(**spec):
        return [o['value'] for o in specs.resolve(specs.check({'ref': 'x', **spec}), tmp_path)]
    assert value() == [] and value(patches=['fix']) == ['5.0'] and value(climate='cold') == ['5.5'] and value(patches=['fix'], climate='cold') == ['4.566']
    assert value(patches=['fix'], climate='cold', overrides=[{'target': row[0], 'value': 7}]) == ['7']


def test_climate_needs_the_file(lab):
    """a version without that file has no scenarios, and a run that asks for one says why it cannot be done"""
    c = lab.local()
    c.run(BRANCH, iters=1)
    assert c.read('/history/climate', ref=BRANCH)['items'] == []
    r = c.request('POST', '/runs', content=json.dumps({'ref': BRANCH, 'iters': 1, 'climate': 'maunder'}), headers={'Content-Type': 'application/json'})
    assert r.status_code == 422 and 'does not set the climate' in r.text


def test_new_scenarios_reach_known_versions(small, monkeypatch):
    lab, c, ref = small
    c.run(ref, iters=1, climate='maunder')
    meta = lab.core.trees.meta / lab.core.jobs.row(c.read('/runs')[0]['id'])['tree']
    old = json.loads(__import__('gzip').decompress((meta / history.CLIMATE).read_bytes()))
    assert set(old['scenarios']) == {s['id'] for s in history.climates(lab.cfg.tools)}
    (meta / history.CLIMATE).write_bytes(b'broken')
    assert c.run(ref, iters=1, climate='1356')['state'] == 'done'                                 # worked out again


def test_without_the_data(make_lab, tmp_path, monkeypatch):
    monkeypatch.setattr(history, 'FOLDER', tmp_path / 'nothing')
    lab = make_lab()
    c = lab.local()
    assert c.read('/me')['features']['history'] is False and c.read('/history/climate')['items'] == []
    assert c.run(BRANCH, iters=1)['state'] == 'done'
    assert 'none' in c.post('/runs', {'ref': BRANCH, 'climate': 'maunder'}, 422)['hint']


def test_names_of_industries(small):
    _, c, ref = small
    c.run(ref, iters=1)
    assert c.read('/static', ref=ref)['groups']['industry'] == {'1': {'name': 'Crop'}, '12': {'name': 'Dyes'}}


# ---- observations
def test_history_of_a_run(small):
    """the real collection against the little map: almost nothing fits, and that is what the answer has to say"""
    _, c, ref = small
    assert c.read('/me')['features']['history'] is True
    metrics = {m['id']: m for m in c.read('/history/metrics')['items']}
    assert metrics['population']['comparability'] == 'direct' and metrics['population']['n'] > 100 and metrics['population']['expr'] == 'Class_Total'
    works = {s['id'] for s in c.read('/history/sources')['items']}
    r = c.read('/history/observations', metric='population', to=1400, limit=5, **{'from': 1340})
    assert r['shown'] == 5 < r['total'] and 'cut' in r and all(x['source'] in works and x['low'] <= x['best'] <= x['high'] and x['locator'] for x in r['items'])
    a = c.run(ref, iters=2, record={'keys': ['Class_Total']})
    r = c.read(f"/runs/{a['id']}/history")
    assert r['mock'] is True and len(r['rows']) == r['total'] > 1000 and {x['verdict'] for x in r['rows']} <= {'inside', 'near', 'low', 'high', 'not_comparable'}
    lost = next(x for x in r['rows'] if x['verdict'] == 'not_comparable')
    assert ' ' in lost['reason'] and lost['weight'] == 0                            # a sentence, not a code
    s = next(x for x in r['summary'] if x['metric'] == 'population' and not x['region'])
    assert s['observations'] == metrics['population']['n'] and s['compared'] < s['observations']
    assert 'places' in c.read(f"/runs/{a['id']}/history", by='place', metric='population', limit=3)
    assert len(c.read(f"/runs/{a['id']}/history", metric='population', compared=1, limit=2)['rows']) <= 2
    part = c.read(f"/runs/{a['id']}/history", scope='china')
    assert part['rows'] and {x['region'] for x in part['rows']} == {'china'} == {s['region'] for s in part['summary']}
    assert 'population' in c.read(f"/runs/{a['id']}/history", 422, metric='happiness')['hint']
    where = {p['id']: p for p in c.read('/history/places', ref=ref)['items']}      # names people know, and every place that rows speak about
    assert where['moscow']['label'] == 'Moscow' and all(x['place'] in where for x in r['rows'] if x['place_type'] == 'group')


def test_a_mistake_in_the_data(small, tmp_path, monkeypatch):
    """somebody edits the collection while the server runs: an error that says so, and all else goes on"""
    import shutil
    lab, c, ref = small
    copy = tmp_path / 'realworld'
    shutil.copytree(history.FOLDER, copy)
    shutil.copytree(history.FOLDER.parent / 'tools', tmp_path / 'tools', ignore=shutil.ignore_patterns('__pycache__'))
    monkeypatch.setattr(history, 'FOLDER', copy)
    assert c.read('/history/metrics')['items']
    f = next((copy / 'data').glob('*.csv'))
    f.write_text(f.read_text(encoding='utf-8') + 'broken,row\n', encoding='utf-8')
    assert 'mistake' in c.read('/history/metrics', 503)['error'] and c.read('/queue')
