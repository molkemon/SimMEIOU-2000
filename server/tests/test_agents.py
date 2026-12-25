"""The small JSON answers for scripts and models: search, queries, metrics, comparisons, waiting, and the sign for made-up numbers."""
import time

import numpy as np
import pytest

import little
from simlab import metric
from simlab.errors import Fail
from simlab.rundata import RunData

RATE, YIELD = little.RATE, little.YIELD
KEYS = {'province_every': 5, 'keys': list(little.KEYS)}


@pytest.fixture
def small(make_lab, tmp_path):
    """(lab, client, source id, run id): one finished ensemble of three seeds in the little world"""
    mod, game = little.make(tmp_path / 'little')
    lab = make_lab(engine=little.ENGINE, eu4=str(game))
    c = lab.local()
    ref = c.post('/folders', {'path': str(mod), 'label': 'Little'})['id']
    r = c.run(ref, iters=20, seeds=3, record=KEYS, name='base')
    assert r['state'] == 'done', r['error']
    return lab, c, ref, r['id']


def test_search(small):
    _, c, ref, _ = small
    r = c.read('/search', ref=ref, q='food price')
    assert 'keys' in r and 'numbers' in r and 'knobs' in r
    r = c.read('/search', ref=ref, q='purple NOLoy', kinds='keys')
    assert r['keys']['items'][0]['key'] == 'Prov_NOLoy' and '1 of 2' in r['keys']['note'] and set(r) == {'q', 'keys'}
    assert [k['key'] for k in c.read('/search', ref=ref, q='nomads needs', kinds='keys')['keys']['items']] == ['NM_FillLifeC']      # words for its short forms
    assert c.read('/search', ref=ref, q='food price', kinds='keys')['keys']['items'][0]['key'] == 'TN_ProvPrc1'
    r = c.read('/search', ref=ref, q='SF', kinds='keys', limit=1)
    assert r['keys']['total'] == 3 and len(r['keys']['items']) == 1 and '2 more' in r['keys']['note']
    r = c.read('/search', ref=ref, q='Small_Growth rate', kinds='numbers')
    assert r['numbers']['items'][0]['id'] == RATE and r['numbers']['items'][0]['value'] == 0.075
    c.read('/search', 422, ref=ref, q='x', kinds='people')
    c.read('/search', 404, ref='folder:99', q='x')


def test_query(small):
    _, c, _, id = small
    u = f'/runs/{id}/query'
    r = c.read(u, keys='Class_Total,SF_FillLife')
    assert r['total'] == r['shown'] == 5 and 'cut' not in r and r['seeds'] == 3 and 'mock' not in r and r['iter'] == 'final'
    assert [x['name'] for x in r['items']] == ['Elm', 'Alder', 'Birch', 'Damson', 'Cedar'] and r['items'][0] == {'id': 6, 'name': 'Elm', 'owner': 'BBX', 'region': 'dry_region', 'Class_Total': 200, 'SF_FillLife': 1}
    assert r['totals'] == {'Class_Total': {'rows': 5, 'sum': 400, 'mean': 80, 'median': 50, 'min': 20, 'max': 200}, 'SF_FillLife': {'rows': 5, 'mean': 4.2, 'median': 4, 'min': 1, 'max': 8}}
    r = c.read(u, keys='Class_Total', top=2)
    assert r['total'] == 5 and r['shown'] == 2 and '3 rows left out' in r['cut']
    assert [x['id'] for x in c.read(u, keys='Class_Total,SF_FillLife', where='Class_Total>=30,SF_FillLife<8', sort='SF_FillLife')['items']] == [6, 1, 2]
    assert [x['id'] for x in c.read(u, keys='Class_Total', **{'in': 'area:West'})['items']] == [1, 2] and c.read(u, keys='Class_Total', **{'in': 'east_area;owner:Bee'})['total'] == 3
    assert [x['id'] for x in c.read(u, keys='Class_Total', ids='birch,6', sort='name')['items']] == [2, 6]
    r = c.read(u, scope='region', keys='Class_Total,SF_FillLife', **{'in': 'owner:AAX'})
    assert r['items'] == [{'id': 'dry_region', 'name': 'Dry Land', 'Class_Total': 150, 'SF_FillLife': 2.667}] and r['agg']['SF_FillLife'] == 'mean by SF_Total'
    assert [x['name'] for x in c.read(u, scope='country', keys='Class_Total')['items']] == ['Bee', 'Ay']
    r = c.read(u, scope='area', keys='NM_Total', points=3, band=1)
    west = next(x for x in r['items'] if x['id'] == 'west_area')
    assert r['iters'] == [1, 10, 20] and west['course']['NM_Total'][0] == 15 and west['course']['NM_Total'][2] == pytest.approx(west['NM_Total'], abs=0.01) and west['band']['NM_Total'][0] < west['NM_Total'] < west['band']['NM_Total'][1]
    r = c.read(u, scope='world', points=2)
    assert {x['key'] for x in r['items']} == {'Total Wealth', 'Global Food Price', 'Class Pop Total', 'Current Iteration'} and r['iters'] == [1, 20]
    assert [x['key'] for x in c.read(u, scope='world', q='price')['items']] == ['Global Food Price']
    for q, word in (({'keys': 'Class_Totl'}, 'Class_Total'), ({'keys': 'Class_Total', 'in': 'region:Dri Land'}, 'Dry Land'), ({'keys': 'Class_Total', 'in': 'Dri Land'}, 'Dry Land'), ({'keys': 'Class_Total', 'in': 'Bee'}, 'owner:BBX'), ({'keys': 'Class_Total', 'in': 'region:West'}, 'is a area'),
                    ({'keys': 'Class_Total', 'in': 'owner:Ay;owner:Bee'}, 'after the other'), ({'keys': 'Class_Total', 'ids': 'Elme'}, 'Elm'), ({}, 'keys='),
                    ({'keys': 'Class_Total', 'where': 'SF_Total>1'}, 'KEY>NUMBER'), ({'scope': 'world', 'keys': 'Total Welth'}, 'Total Wealth'), ({'keys': 'Class_Total', 'scope': 'planet'}, 'superregion')):
        r = c.read(u, 422, **q)
        assert word in r['hint'], (q, r)


def test_fields_everywhere(small):
    _, c, ref, id = small
    assert c.read(f'/runs/{id}', fields='id,state,source.label') == {'id': id, 'state': 'done', 'source.label': 'Little'}
    assert c.read('/runs', fields='id', limit=1) == [{'id': id}] and c.read(f'/runs/{id}/query', keys='Class_Total', fields='name', top=1)['items'] == [{'name': 'Elm'}]


def test_metric(small):
    _, c, _, id = small

    def m(expr, status=200):
        return c.read(f'/runs/{id}/metric', status, expr=expr)
    r = m('sum("Class_Total")')
    assert r['value'] == 400 and r['spread'] == 0 and len(r['members']) == 3 and 'note' not in r
    for expr, want in (('sum("Class_Total", area="West") / sum("Class_Total")', 0.375), ('mean("SF_FillLife", owner="AAX")', 2.667), ('mean("Prov_NOLoy")', (600 + 100 + 270 + 200) / 35),
                       ('largest("SF_FillLife") - smallest("SF_FillLife")', 7), ('median("SF_FillLife")', 4), ('mean("Class_Total")', 80), ('sum("Class_Total", place="west")', 150), ('sum("Class_Total", place="Mainland")', 400), ('-abs(1 - 3) * 2', -4), ('country("Class_Total", "bbx")', 250),
                       ('sum("Class_Total", province=6)', 200), ('sum("Class_Total", province="elm", region="Dry Land")', 200), ('world("Total Wealth", at=10) / world("Total Wealth")', 0.5)):
        assert m(expr)['value'] == pytest.approx(want, rel=2e-3), expr
    assert m('growth("NM_Total", since=1)')['value'] == pytest.approx(0.15, abs=0.02) and m('growth(world="Total Wealth", since=-10)')['value'] == pytest.approx(1)
    for expr, word in (('', '1 to 500'), ('__import__("os")', 'no function'), ('"x".upper()', 'not known'), ('sum("Class_Total").real', 'not known'), ('sum(Class_Total)', 'in quotes'), ('"Total Wealth"', 'world("Total Wealth")'),
                       ('2 ** 9', 'not known'), ('sum("Class_Total", lake="x")', 'lake'), ('1 / 0', 'divides'), ('sum("Nothing_Total")', 'no key'), ('(' * 300, 'brackets'), ('+'.join('1' * 200), 'too long'),
                       ('mean("ID_Region")', 'identifier'), ('growth("NM_Total")', 'since'), ('growth("NM_Total", since=7)', 'not recorded'), ('world("Total Wealth", at=99)', 'not there'), ('mean("SF_FillLife", area="Salt")', 'no province'),
                       ('[x for x in "a"]', 'not known'), ('world("Total Wealth" "x")', 'no world value'), ('sum("Class_Total", region=5)', 'name in quotes'), ('1e400', 'too large')):
        r = m(expr, 422)
        assert word in r['error'] + r.get('hint', ''), (expr, r)


def test_metric_runs_nothing(monkeypatch):
    for text in ('eval("1")', '(lambda: 1)()', 'f"{1}"', 'x', 'sum("a", **{})', 'sum(*["a"])', '1 if 1 else 2', 'sum("a", at=True)', '1 < 2', 'not 1', '~1', '1 or 2', '()', 'None', 'sum("a", at=1.5)', '1j'):
        with pytest.raises(Fail):
            metric.parse(text)


def test_comparisons(small):
    _, c, ref, a = small
    b = c.run(ref, iters=20, seeds=3, record=KEYS, name='more food', overrides=[{'target': YIELD, 'op': 'scale', 'value': 1.2}])['id']
    r = c.read('/compare/query', a=a, b=b)
    assert r['basis'] == 'paired' and r['n'] == 3 and r['differs'] == {'numbers': [{'target': YIELD, 'a': 'as in the script', 'b': 'x 1.2'}]}
    assert [x['key'] for x in r['items']] == ['Total Wealth', 'Global Food Price'] and r['items'][0]['signal'] == 'clear' and r['items'][0]['rel'] == pytest.approx(0.2, abs=0.01) and r['counts']['noise'] == 2
    r = c.read('/compare/query', a=a, b=b, scope='area', keys='TN_ProvPrc1,Class_Total,NM_Total')['keys']
    assert r['TN_ProvPrc1']['whole']['rel'] == pytest.approx(1 / 1.2 - 1, abs=0.01) and r['TN_ProvPrc1']['whole']['signal'] == 'clear' and [x['name'] for x in r['TN_ProvPrc1']['items']] == ['East', 'West']
    assert r['Class_Total']['items'] == [] and r['Class_Total']['counts'] == {'clear': 0, 'weak': 0, 'noise': 2, 'unknown': 0}
    r = c.read('/compare/query', a=a, b=b, scope='province', keys='SF_Wealth', top=1, **{'in': 'area:West'})['keys']['SF_Wealth']
    assert r['total'] == 2 and r['shown'] == 1 and 'cut' in r and r['items'][0]['name'] == 'Alder' and r['whole']['value_a'] == pytest.approx(150 * 1.125 * 5, rel=0.02)
    r = c.read('/compare/metric', a=a, b=b, expr='mean("TN_ProvPrc1")')
    assert r['signal'] == 'clear' and r['diff'] < 0 and len(r['members']['a']) == 3
    r = c.read('/compare/metric', a=a, b=b, expr='growth("NM_Total", since=1)')
    assert r['signal'] in ('noise', 'weak') and abs(r['diff']) < 0.01
    one, two = (c.run(ref, iters=20, seeds=1, record=KEYS, overrides=[{'target': YIELD, 'op': 'set', 'value': v}])['id'] for v in (1.1, 1.3))
    r = c.read('/compare/query', a=one, b=two)
    assert r['basis'] == 'none' and 'seeds=4' in r['note'] and r['items'][0]['signal'] == 'unknown'
    c.read('/compare/query', 404, a=a, b='f' * 16)


def test_wait(make_lab, tmp_path, monkeypatch):
    monkeypatch.setenv('MOCK_ITER', '0.05')
    lab = make_lab()
    c = lab.local()
    p, _ = lab.checkout(tmp_path)
    ref = c.post('/folders', {'path': str(p)})['id']
    c.run(ref, iters=1)
    r = c.run(ref, False, iters=40)
    t = time.time()
    assert c.read(f"/runs/{r['id']}", wait=1)['state'] in ('queued', 'running') and 0.9 < time.time() - t < 2.5
    r = c.read(f"/runs/{r['id']}", wait=30)
    assert r['state'] == 'done' and time.time() - t < 15
    many = c.run(ref, False, iters=20, seeds=2)
    assert c.read(f"/runs/{many['id']}", wait=30)['state'] == 'done'
    t = time.time()
    c.read(f"/runs/{r['id']}", wait=30)                                 # done already: no waiting
    assert time.time() - t < 1
    c.read(f"/runs/{r['id']}", 422, wait=600)


def test_made_up_numbers_say_so(make_lab, tmp_path):
    """with the mock engine every answer made of its numbers is marked; with another engine none is"""
    mod, game = little.make(tmp_path / 'little')
    for engine in (None, little.ENGINE):
        lab = make_lab(eu4=str(game), **({'engine': engine} if engine else {}))
        c = lab.local()
        ref = c.post('/folders', {'path': str(mod)})['id']
        a, b = (c.run(ref, iters=4, seeds=2, record={'province_every': 2, 'keys': ['Class_Total']}, overrides=[{'target': YIELD, 'op': 'set', 'value': v}])['id'] for v in (1.1, 1.2))
        world = c.read(f'/runs/{a}/query', scope='world')['items'][0]['key']
        for path, q in (('', {}), ('/index', {}), ('/query', {'scope': 'world'}), ('/query', {'keys': 'Class_Total'}), ('/series', {'keys': world}), ('/table', {'keys': 'Class_Total'}), ('/metric', {'expr': 'sum("Class_Total")'}),
                        ('/graphs/prices', {}), ('/checks', {}), ('/export/csv', {'keys': 'Class_Total'})):
            r = c.get(f'/runs/{a}{path}', params=q)
            assert r.status_code == 200, (path, r.text)
            assert (r.headers.get('x-mock') == 'true') is (engine is None) or path == '', path
            if r.headers['content-type'] == 'application/json' and isinstance(r.json(), dict):
                assert r.json().get('mock', False) is (engine is None), path
            if 'content-disposition' in r.headers:
                assert ('MOCK' in r.headers['content-disposition']) is (engine is None)
        for path, q in (('/compare', {'keys': 'Class_Total'}), ('/compare/world', {}), ('/compare/movers', {'keys': 'Class_Total'}), ('/compare/query', {}), ('/compare/metric', {'expr': 'sum("Class_Total")'})):
            r = c.get(path, params={'a': a, 'b': b, **q})
            assert r.status_code == 200 and (r.headers.get('x-mock') == 'true') is (engine is None), (path, r.text)
        lab.stop()
