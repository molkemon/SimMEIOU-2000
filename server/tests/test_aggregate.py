"""The rules for groups of provinces: the names, the arithmetic, and against a committed sim when one is there."""
import json, math, re
from pathlib import Path

import numpy as np
import pytest

from simlab.aggregate import RULES, Rule, chosen, rule
from simlab.rundata import Grouping

TRUTH = Path(__file__).resolve().parents[2] / 'data' / 'truth'


@pytest.mark.parametrize('key, agg, weight, only', [
    ('Class_Total', 'sum', None, None), ('SF_Wealth', 'sum', None, None), ('Building_Agriculture', 'sum', None, None), ('TaxD_Total', 'sum', None, None),
    ('Building_AgricultureIncomeAverage', 'sum', None, None), ('Land_Size', 'sum', None, None), ('Tax_CostTaxLand', 'sum', None, None), ('Building_AgricultureShareNO', 'sum', None, None),
    ('TN_ProvPrc1', 'mean', 'Class_Total', None), ('TN_ProvFill21', 'mean', 'TN_ProvDmnd21', None), ('SF_FillLife', 'mean', 'SF_Total', None), ('NM_WealthPC', 'mean', 'NM_Total', None),
    ('Class_UrbanWealthPC', 'mean', 'Class_Urban', None), ('MN_S1RurP', 'mean', 'Class_Rural', None), ('BG_Ratio', 'mean', 'Class_Total', None),
    ('NO_PrpResources', 'mean', 'Building_Resources', None), ('Prod_S12Soph', 'mean', 'Prod_S12Size', None), ('ProdT_ProfitPerc', 'mean', 'ProdT_Spend', None),
    ('Prov_NOLoy', 'mean', 'Dev_Total', 'Prov_NOPow'), ('Prov_TRLoyChange', 'mean', 'Dev_Total', 'Prov_TRPow'), ('Prov_CLPow', 'mean', 'Dev_Total', None),
    ('Land_AvgTemp', 'mean', 'Land_Size', None), ('Modi_ProdOutput', 'mean', 'Class_Total', None), ('Infra_Pathing', 'mean', 'Class_Total', None), ('Infra_PathingSize', 'sum', None, None),
    ('Census_S0.SF_FillLife', 'mean', 'Census_S0.SF_Total', None), ('Census_S1.SF_Total', 'sum', None, None), ('pan_prov_deaths_1', 'sum', None, None),
    ('pv_ce', 'mean', 'Class_Total', 'Modi_AutonomyNO'), ('local_autonomy', 'mean', 'Class_Total', 'Modi_AutonomyNO'),
    ('ID_Region', 'none', None, None), ('Prod_S1', 'none', None, None), ('Coord_X', 'none', None, None), ('Tmp_1', 'none', None, None)])
def test_rules(key, agg, weight, only):
    assert rule(key) == Rule(agg, weight, only)


def test_a_missing_weight_falls_back_to_people():
    assert rule('SF_FillLife', {'SF_FillLife', 'Class_Total'}) == Rule('mean', 'Class_Total')
    assert rule('Prov_NOLoy', {'Prov_NOLoy', 'Class_Total'}) == Rule('mean', 'Class_Total') and rule('SF_FillLife', set()) == Rule('mean')
    assert chosen('sum', 'TN_ProvPrc1') == Rule('sum') and chosen('plain', 'TN_ProvPrc1') == Rule('mean') and chosen('mean', 'Class_Total') == Rule('mean', 'Class_Total')
    assert chosen('mean', 'SF_FillLife') == rule('SF_FillLife') and chosen(None, 'Class_Total') == Rule()


def test_every_rule_is_reached():
    """a pattern that an earlier one swallows would be a silent mistake"""
    names = 'ID_Tag Tmp_1 TN_River pv_ce Prov_NOLoy Prov_NOPow TN_ProvPrc1 TN_ProvFill1 TN_SectorSpend1 TN_SectorEarn1 pan_inf_pop_1 pan_x Tariff_Rate1 Class_RuralWealthPC Class_RuralR Class_PR SF_Ratio SF_Lit SF_DirectFill1 SF_SpendTaxR '
    names += 'SF_MPTaxR TR_MPSFSkill Growth_Birth MN_S1RurP MN_S1INF Prod_S1Soph Prod_S1ProfitPerc ProdT_Soph ProdT_ProfitPerc Prod_FillAgriculture Prod_FillR SF_PrpForestry Building_ForestryFill Building_ForestryWage '
    names += 'SkillCapIndu1 Admin_EfficUni Tax_CostPropForestry Tax_CostAdm Tax_EfficDir Admin_Wage Mil_Fill Infra_Pathing Infra_Fill Land_Size Land_PSea Land_Soil Modi_MerchantBase Modi_X State_Skill'
    first = {next(n for n, r in enumerate(RULES) if r[0].match(k)) for k in names.split()}
    assert first == set(range(len(RULES))), [RULES[n][0].pattern for n in set(range(len(RULES))) - first]


def test_fold():
    st = {'groups': {'region': {'a': {'name': 'A', 'members': [1, 2, 3]}, 'b': {'name': 'B', 'members': [4]}, 'c': {'name': 'C', 'members': [5, 6]}, 's': {'name': 'Sea', 'members': [7], 'sea': True}}}}
    g = Grouping(st, 'region', [1, 2, 3, 4, 5, 6, 7])
    nan = np.nan
    v, w, only = np.array([10., 20, nan, 5, 1, 3, 9]), np.array([1., 3, 100, 0, nan, 2, 1]), np.array([5., 0.999, 5, 5, 5, 5, 5])
    same = lambda got, want: np.testing.assert_allclose(got, want, equal_nan=True)
    same(g.fold(v), [30, 5, 4])
    same(g.fold(v, 'mean'), [15, 5, 2])
    same(g.fold(v, 'mean', w), [70 / 104, nan, 3])                      # not set is 0 where there is weight; no weight, no value
    same(g.fold(v, 'mean', w, only), [10 / 101, nan, 3])
    same(g.fold(v, 'none'), [nan] * 3)
    same(g.fold(np.stack([v, 2 * v]), 'mean', np.stack([w, w[::-1]])), [[70 / 104, nan, 3], [2 * (10 * 1 + 20 * 2) / 3, nan, 2 * (3 * 3 + 1 * 100) / 103]])
    same(g.fold(-v, 'mean', w), [-70 / 104, nan, -3])


truth = pytest.mark.skipif(not (TRUTH / '2c42b6ff6' / 'popinit.npz').is_file(), reason='needs a parsed sim of MEIOU (tools/popinit.py load 2c42b6ff6)')


@pytest.fixture(scope='module')
def sim():
    z = np.load(TRUTH / '2c42b6ff6' / 'popinit.npz', allow_pickle=True)
    keys = [str(k).lstrip('?') for k in z['prov_keys']]
    return {k: n for n, k in enumerate(keys)}, z['prov_val'] / 1000


@truth
def test_rules_against_a_real_sim(sim):
    """over the provinces an amount grows with the people who live there, a price or a share does not"""
    at, v = sim
    people = v[:, at['Class_Total']]
    land = people > 0.5
    logs, odd, seen = np.log(people[land]), [], 0
    for k, n in at.items():
        x, r = v[land, n], rule(k, at)
        assert all(w in at for w in r.needs()), k
        if r.agg == 'none' or (x > 0).sum() < 1000 or (x < 0).any() or re.search(r'High|Med|Low|Cost|Max$', k):
            continue
        seen += 1
        slope = np.polyfit(logs[x > 0], np.log(x[x > 0]), 1)[0]
        if slope < 0.15 and r.agg == 'sum' or slope > 0.55 and r.agg == 'mean':
            odd.append(f'{k} {slope:.2f}')
    assert seen > 800 and len(odd) < 0.03 * seen, (seen, odd)


@truth
@pytest.mark.parametrize('ratio, over, under, scale', [('NO_PrpResources', 'NO_Resources', 'Building_Resources', 100),
                                                       ('SF_SpendTaxR', 'SF_SpendTax', 'SF_Income', 100)])
def test_means_equal_the_ratio_of_the_sums(sim, ratio, over, under, scale):
    """the weight of a share is right when its mean over any group is the share of the group's sums"""
    at, v = sim
    r = rule(ratio, at)
    assert r.weight == under
    ok = v[:, at[under]] > 1
    got = (v[ok, at[ratio]] * v[ok, at[under]]).sum() / v[ok, at[under]].sum()
    assert math.isclose(got, scale * v[ok, at[over]].sum() / v[ok, at[under]].sum(), rel_tol=0.01)


# ---- through the whole server
def test_every_endpoint_uses_the_same_rule(make_lab, tmp_path):
    import csv, io, struct
    import little
    mod, game = little.make(tmp_path / 'little')
    lab = make_lab(engine=little.ENGINE, eu4=str(game))
    c = lab.local()
    ref = c.post('/folders', {'path': str(mod)})['id']
    a = c.run(ref, iters=20, seeds=2, record={'province_every': 5, 'keys': list(little.KEYS)})
    assert a['state'] == 'done', a['error']
    keys = {k['key']: k for k in c.read('/keys', ref=ref)}
    assert keys['SF_FillLife'] | {'agg': 'mean', 'weight': 'SF_Total'} == keys['SF_FillLife'] and keys['Prov_NOLoy']['only'] == 'Prov_NOPow' and keys['Class_Total']['agg'] == 'sum'
    names = 'Class_Total,SF_FillLife,TN_ProvPrc1,Prov_NOLoy,ID_Region'
    people, fill, loyal = [150, 250], [(200 + 200) / 150, (120 + 240 + 200) / 250], [60, (100 + 270 + 200) / 25]        # west: 1 2, east: 3 4 6
    u = f"/runs/{a['id']}"

    def table(path, **q):
        r = c.read(path, scope='area', keys=names, **q)
        rows, cols = struct.unpack('<II', r.content[:8])
        return r, np.frombuffer(r.content, '<f4', offset=8 + 4 * rows).reshape(cols, rows)
    r, v = table(f'{u}/table')
    assert r.headers['x-agg'] == 'sum;mean by SF_Total;mean by Class_Total;mean by Dev_Total where Prov_NOPow >= 1;none'
    price = v[2]
    np.testing.assert_allclose(v[[0, 1, 3]], [people, fill, loyal], rtol=1e-3)
    assert 1.02 < price[0] / (10 / 1.125) < 1.05 and price[1] > price[0] and np.isnan(v[4]).all()               # (100 x 1 + 50 x 1.1) / 150 = 1.033
    r, w = table(f'{u}/table', iter=5)
    assert 'SF_Total' in r.headers['x-agg']
    np.testing.assert_allclose(w[[0, 1, 3]], [people, fill, loyal], rtol=1e-3)
    s = c.read(f'{u}/series', scope='area', ids='west_area,east_area', keys=names.replace(',ID_Region', ''))
    last = {(x['key'], x['id']): x['values'][-1] for x in s['series']}
    np.testing.assert_allclose([last['SF_FillLife', 'west_area'], last['SF_FillLife', 'east_area'], last['Prov_NOLoy', 'east_area'], last['TN_ProvPrc1', 'west_area']],
                               [*fill, loyal[1], price[0]], rtol=1e-3)
    assert s['agg']['SF_FillLife'] == 'mean by SF_Total'
    rows = list(csv.DictReader(io.StringIO(c.read(f'{u}/export/csv', scope='area', keys=names).content.decode('utf-8-sig'))))
    np.testing.assert_allclose([float(x['SF_FillLife']) for x in rows], fill, atol=2e-3)
    b = c.run(ref, iters=20, seeds=2, overrides=[{'target': little.YIELD, 'op': 'set', 'value': 1.5}])
    r, d = table('/compare', a=a['id'], b=b['id'])
    np.testing.assert_allclose(d[1], fill, rtol=1e-3)                                   # block a, second key
    np.testing.assert_allclose(d[5 + 2] / d[2], [1.125 / 1.5] * 2, rtol=0.005)          # the price falls as the yield rises
    np.testing.assert_allclose(table(f'{u}/table', agg='plain')[1][1], [3, 5], rtol=1e-3)
    np.testing.assert_allclose(table(f'{u}/table', agg='sum')[1][1], [6, 15], rtol=1e-3)


def test_median_and_max_and_the_other_groups():
    from simlab.rundata import DUMMY
    st = {'provinces': [{'id': 1, 'owner': 'SWE'}, {'id': 2, 'owner': 'DAN'}, {'id': 3, 'owner': 'SWE'}, {'id': 4, 'owner': None}, {'id': DUMMY, 'owner': 'AAA'}],
          'countries': [{'tag': 'AAA', 'name': 'Nobody'}, {'tag': 'DAN', 'name': 'Denmark'}, {'tag': 'NOR', 'name': 'Norway'}, {'tag': 'SWE', 'name': 'Sweden'}]}
    ids, v = [1, 2, 3, 4, DUMMY], np.array([1., 20, 5, np.nan, 99])
    g, all_ = Grouping(st, 'owner', ids), Grouping(st, 'everything', ids)
    assert (g.ids, g.names) == (['DAN', 'SWE'], ['Denmark', 'Sweden']) and all_.ids == ['world']
    assert g.fold(v).tolist() == [20, 6] and g.fold(v, 'median').tolist() == [20, 3] and g.fold(np.stack([v, -v]), 'max').tolist() == [[20, 5], [-20, -1]]
    assert all_.fold(v).tolist() == [26] and all_.fold(v, 'median').tolist() == [5]                       # the helper province never counts
    assert np.isnan(Grouping(st, 'owner', [2, 4]).fold(np.array([np.nan, 1.]), 'max')).all() and chosen('median', 'TN_ProvPrc1') == Rule('median')


def test_every_seed_by_itself_and_the_median_last(make_lab, tmp_path):
    """a median of means, never a mean of medians: table, series, query, metric and the single seeds of the web app say the same"""
    import json, struct
    import little
    from simlab.rundata import RunData
    mod, game = little.make(tmp_path / 'little')
    lab = make_lab(engine=little.ENGINE, eu4=str(game))
    c = lab.local()
    ref = c.post('/folders', {'path': str(mod)})['id']
    a = c.run(ref, iters=10, seeds=3, record={'province_every': 5, 'keys': list(little.KEYS)})
    u = f"/runs/{a['id']}"
    # three seeds in which another province is the dear one: here the order decides
    prices = np.array([[1, 10, 1, 1, 1], [10, 1, 1, 1, 1], [1, 1, 5, 1, 1]], float)
    old = RunData.final

    def final(self, scope, keys, known=()):
        v = old(self, scope, keys, known)
        for n, k in enumerate(keys):
            if k == 'TN_ProvPrc1' and scope == 'province':
                v[n] = prices[a['seeds'].index(self.seed)]
        return v
    RunData.final = final
    try:
        people = np.array([100., 50, 20, 30, 200])
        want = float(np.median(prices @ people / people.sum()))
        assert abs(want - float(np.median(prices, 0) @ people / people.sum())) > 0.1

        def table(**q):
            r = c.read(f'{u}/table', keys='TN_ProvPrc1,Class_Total', **q)
            n, m = struct.unpack('<II', r.content[:8])
            return r.headers, np.frombuffer(r.content, '<i4', n, 8).tolist(), np.frombuffer(r.content, '<f4', n * m, 8 + 4 * n).reshape(m, n)
        _, rows, v = table(scope='everything')
        assert rows == [0] and v[:, 0] == pytest.approx([want, 400])
        r = c.read(f'{u}/table', keys='Class_Total', scope='owner', names=1)
        assert json.loads(r.content[-int(r.headers['x-names']):]) == ['AAX', 'BBX'] and len(r.content) == 8 + 2 * 8 + int(r.headers['x-names'])
        head, rows, each = table(scope='everything', seeds=1)
        assert head['x-seeds'].split(',') == [str(s) for s in a['seeds']] and each.shape == (6, 1)
        assert each[::2, 0] == pytest.approx(prices @ people / people.sum()) and np.median(each[::2, 0]) == pytest.approx(want)
        assert c.read(f'{u}/metric', expr='mean("TN_ProvPrc1")')['value'] == pytest.approx(want, abs=1e-3)
        areas = {x['id']: x['TN_ProvPrc1'] for x in c.read(f'{u}/query', scope='area', keys='TN_ProvPrc1')['items']}
        _, rows, v = table(scope='area')
        groups = list(c.read('/static', ref=ref)['groups']['area'])
        assert {groups[i]: round(float(x), 3) for i, x in zip(rows, v[0])} == {k: pytest.approx(x, abs=1e-3) for k, x in areas.items()}               # rows are places in `groups`
        b = c.run(ref, iters=10, seeds=3, overrides=[{'target': little.YIELD, 'op': 'set', 'value': 1.5}])
        d = c.read('/compare/query', a=a['id'], b=b['id'], scope='area', keys='Class_Total,SF_Wealth', hide='none')['keys']['SF_Wealth']['items']
        assert all(x['diff'] == pytest.approx(x['value_b'] - x['value_a'], abs=2e-3) for x in d)                       # what is shown adds up
    finally:
        RunData.final = old
    s = c.read(f'{u}/series', scope='everything', ids='world', keys='TN_ProvPrc1', seeds=1)
    assert s['seeds'] == a['seeds'] and np.median(s['series'][0]['seeds'], 0).tolist() == pytest.approx(s['series'][0]['values'])
    own = c.read(f'{u}/series', scope='owner', ids='AAX', keys='Class_Total')
    assert own['series'][0]['id'] == 'AAX'
    c.read(f'{u}/table', 422, keys='Class_Total', agg='middle')
    # a key without values says so instead of showing an empty table
    lab.core.trees.meta.joinpath(lab.core.jobs.row(a['id'])['tree'], 'keys.json').write_text(json.dumps([{'key': k} for k in (*little.KEYS, 'Prov_Wealth')]))
    q = c.read(f'{u}/query', scope='area', keys='Prov_Wealth,Class_Total')
    assert q['no_values'] == ['Prov_Wealth'] and 'has no value anywhere at the end' in q['note'] and 'SF_Wealth' in q['note'] and 'no_values' not in c.read(f'{u}/query', scope='area', keys='Class_Total')
    assert 'Prov_Wealth has no value' in c.read(f'{u}/metric', expr='sum("Prov_Wealth")')['note']
    assert 'no value' in c.read('/compare/query', a=a['id'], b=b['id'], scope='area', keys='Prov_Wealth')['keys']['Prov_Wealth']['note']
    # the default fixes, named or not, are no difference
    e = c.run(ref, iters=10, seeds=3, patches=[p['id'] for p in c.read('/patches', ref=ref) if p['default']])
    f = c.run(ref, iters=10, seeds=3, patches=[])
    assert 'patches' not in c.read('/compare/query', a=a['id'], b=e['id'])['differs']
    assert ('patches' in c.read('/compare/query', a=a['id'], b=f['id'])['differs']) == bool(e['patches'])


def test_the_figures_of_the_engine_are_in_every_list_of_keys(tmp_path):
    """also in lists written before the engine had them"""
    from simlab.plugins import read_keys
    old = tmp_path / 'keys.json'
    old.write_text(json.dumps([{'key': 'Class_Total', 'agg': 'sum'}, {'key': 'Modi_AutonomyNO'}, {'key': 'pv_ce'}]))
    rows = {k['key']: k for k in read_keys(old)}
    assert set(rows) == {'Class_Total', 'Modi_AutonomyNO', 'pv_ce', 'local_autonomy'} and rows['Class_Total']['agg'] == 'sum'
    assert (rows['local_autonomy']['weight'], rows['local_autonomy']['only'], rows['pv_ce']['only']) == ('Class_Total', 'Modi_AutonomyNO', 'Modi_AutonomyNO')
