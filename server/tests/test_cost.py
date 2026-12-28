"""What the script costs: measured, counted and estimated on a small made-up script."""
import json

import pytest

import little
from simlab import codemap, cost

SCRIPT = {
    'keys.txt': 'Total : aaa\nRate : aab\n', 'vars.txt': 'Total\nRate\n',
    'common/scripted_effects/SYS-Demo.txt': '''Year = {
	every_province = { limit = { Is_Big = yes } Count = yes }
	Rare = yes
}
Count = {
	set_key = { lhs = Total value = 1 }
	if = { limit = { Is_Big = yes } change_key = { lhs = Total which = Rate } }
	Tiny = yes
}
Tiny = { multiply_key = { lhs = Total value = 2 } }
Rare = { if = { limit = { always = no } add_country_modifier = { name = x duration = 9 } } }
Player = { Tiny = yes add_prestige = 5 }
''',
    'common/disasters/pulse_system.txt': '''pulse_system = { on_monthly = { trigger_switch = { on_trigger = is_month
	06 = { country_event = { id = demo.9 days = 1 } }
	00 = {
		country_event = { id = demo.9 days = 1 }
		country_event = { id = demo.7 days = 20 }
		if = { limit = { always = no } country_event = { id = demo.8 days = 1 } }
		else = { country_event = { id = demo.1 days = 1 } }
	}
} } }
''',
    'common/scripted_triggers/SYS-Demo.txt': 'Is_Big = {\n\tcheck_key = { lhs = Total value = 5 }\n\tis_city = yes\n}\n',
    'events/demo.txt': 'namespace = demo\ncountry_event = {\n\tid = demo.1\n\ttitle = t\n\timmediate = { Year = yes }\n}\ncountry_event = {\n\tid = demo.2\n\ttitle = t\n\toption = { name = a Player = yes }\n}\n',
}
WEIGHTS = {'arith': 100, 'check': 50, 'scope': 20, 'modifier': 50000, 'idle': 30000, 'flag': 10, 'export': 4000, 'event': 1000, 'other': 10}
STATIC = {'next': 0.8, 'if': 0.5, 'limit': 0.5, 'flagged': 0.05, 'while': 5, 'changed': 0.2, 'loops': {'province': 1000, 'country': 100, 'other': 3}}


def write(folder, files):
    little.fixture.write(folder, files)
    return folder


def kinds(**n):
    return [n.get(k, 0) for k in cost.KINDS]


# per year: Year once over 1000 provinces, 400 of them big
PROFILE = {'format': 1, 'years': 1, 'kinds': list(cost.KINDS), 'start': {}, 'final': {}, 'year': {'demo.1': {'n': 1, 'defs': {
    'event:demo.1': [1, kinds(), kinds()], 'Year': [1, kinds(scope=1001), kinds()], 'Count': [400, kinds(arith=700), kinds()], 'Tiny': [400, kinds(arith=400), kinds()], 'Is_Big': [1400, kinds(check=2100), kinds()]},
    'calls': [['event:demo.1', 'Year', 1, []], ['Year', 'Is_Big', 1000, []], ['Year', 'Count', 400, []], ['Count', 'Is_Big', 400, []], ['Count', 'Tiny', 400, []]]}}}


def run(years, left=()):
    return {'pair_ns': 800, 'left': dict.fromkeys(left, 'often'), 'years': years, 'labels': []}


@pytest.fixture(scope='module')
def tree(tmp_path_factory):
    src = write(tmp_path_factory.mktemp('cost'), SCRIPT)
    return src, codemap.build(src)


def table(result, codes):
    return {codes['items'][int(n)][0]: r for n, r in result['items'].items()}


def bare(**more):
    return {'weights': WEIGHTS, 'static': STATIC, 'functions': {}, **more}


def test_static_reading_multiplies_loops(tree):
    m = cost.Model(tree[0], bare())
    at = {x['name']: i for i, x in enumerate(m.items)}
    own, calls = m.static.item(at['Year'])
    assert own[cost.KINDS.index('scope')] == 1000
    assert calls[at['Is_Big']] == 1000 and calls[at['Count']] == 500 and calls[at['Rare']] == 1
    own, calls = m.static.item(at['Count'])
    assert own[0] == 1.5 and calls == {at['Is_Big']: 1, at['Tiny']: 1}
    assert m.static.item(at['Is_Big'])[0][1] == pytest.approx(1.8)              # the second condition is asked less often


def test_the_fit_finds_weights_in_spite_of_strangers():
    np = pytest.importorskip('numpy')
    a = np.array([[5, 1], [1, 5], [3, 3], [8, 1], [1, 9], [2, 7]], float)
    b = a @ np.array([100.0, 7.0])
    b[2] *= 6                                                                                   # does something else in the game
    assert cost.fit(a, b, np.ones(6), [20.0, 20.0]) == pytest.approx([100, 7], rel=0.05)


def test_the_calendar_names_the_census(tree):
    assert cost.census(codemap.Mod(tree[0])) == ['demo.1']


def test_never_measured_is_a_run_not_a_year(tree):
    src, codes = tree
    r = table(cost.build(src, codes, PROFILE, bare()), codes)
    assert r['Player']['per'] == 'run' and r['Player']['how'] == 'estimated' and r['Player']['total'] == pytest.approx((100 + 10) / 1e6, rel=0.01)
    assert r['Year']['per'] == 'run' and r['Year']['how'] == 'counted' and r['Year']['total'] == pytest.approx((1001 * 20 + 1100 * 100 + 2100 * 50) / 1e6, rel=0.01)


def measured(src, monkeypatch):
    np = pytest.importorskip('numpy')
    monkeypatch.setattr(cost, 'fit', lambda *_: np.array([WEIGHTS[k] for k in cost.KINDS], float))      # one function is no fit
    game = run([{'event:demo.1': [1, 0.0, 1.0, 1, 401], 'Year': [1, 0.2, 1.0, 400, 400], 'Count': [400, 0.8, 0.8, 0, 0]}] * 2, ['Tiny'])
    return cost.calibrate(src, PROFILE, game, run([{'Tiny': [400, 0.1, 0.1, 0, 0]}]), bare())


def test_measured_time_is_kept_and_divided(tree, monkeypatch):
    src, codes = tree
    cal = measured(src, monkeypatch)
    assert cal['functions']['effect Count'][:3] == [400, 0.8, 0.8] and cal['functions']['effect Tiny'][6] == 1 and 'demo.2' not in cal['functions'] and 'event:demo.2' in cal['quiet']
    out = cost.build(src, codes, PROFILE, json.loads(json.dumps(cal)))
    r = table(out, codes)
    assert (r['demo.1']['how'], r['demo.1']['n'], r['demo.1']['total']) == ('measured', 1, 1.0)
    assert r['Count']['how'] == 'measured' and r['Count']['total'] == 0.8 and 0 < r['Count']['own'] < 0.8
    assert r['Tiny']['how'] == 'measured' and r['Tiny']['total'] == 0.1
    assert r['Is_Big']['how'] == 'counted' and r['Is_Big']['n'] == 1400 and 0 < r['Is_Big']['total'] < 1.0
    assert r['Player']['per'] == 'run' and r['Rare']['per'] == 'run'                                    # were there and did not run
    assert sum(x['own'] for k, x in r.items() if x.get('per') != 'run' and k != 'Tiny') < 1.0 + 1e-6
    assert out['totals']['changed'] == [] and out['totals']['new'] == [] and out['totals']['census'] == 1.0
    assert 'functions' not in out['calibration'] and out['calibration']['weights'] == WEIGHTS


def test_a_later_version(tree, tmp_path, monkeypatch):
    cal = measured(tree[0], monkeypatch)
    later = dict(SCRIPT)
    f = 'common/scripted_effects/SYS-Demo.txt'
    later[f] = later[f].replace('Tiny = yes\n}', 'Tiny = yes\n\tFresh = yes\n\tchange_key = { lhs = Total value = 3 }\n}') + 'Fresh = { set_key = { lhs = Rate value = 1 } change_key = { lhs = Rate value = 1 } }\n'
    src = write(tmp_path / 'later', later)
    codes = codemap.build(src)
    r, out = (lambda o: (table(o, codes), o))(cost.build(src, codes, None, cal))
    assert out['totals']['changed'] == ['Count'] and out['totals']['new'] == ['Fresh']
    assert r['Count']['how'] == 'estimated' and r['Count']['n'] == 400 and r['Count']['total'] > 0.8       # more statements, more time
    assert r['Fresh']['how'] == 'estimated' and r['Fresh']['n'] == pytest.approx(400) and r['Fresh']['total'] == pytest.approx(400 * 200 / 1e6, rel=0.01)
    assert r['Year']['how'] == 'measured' and r['Year']['total'] == pytest.approx(1.0 + r['Count']['total'] - 0.8, rel=0.01)


def test_the_time_of_a_marker_comes_from_two_runs():
    few = run([{'A': [1, 30.0, 30.0, 0, 0]}])
    many = run([{'A': [1, 31.0, 32.0, 1000, 5000]}])
    extra = cost.extra_of(few, many)
    assert extra == pytest.approx(2.0 / 10000)
    assert cost.years(many, extra)[0]['A'][2] == pytest.approx(30.0, abs=0.001)


def test_options_belong_to_their_event():
    mean, _ = cost.years(run([{'event:x.1': [4, 1.0, 1.0, 0, 0], 'event:x.1#option': [4, 2.0, 3.0, 0, 0]}, {'event:x.2#after': [2, 1.0, 1.0, 0, 0]}]))
    assert mean['event:x.1'] == [2, 1.5, 2.0] and mean['event:x.2'] == [1, 0.5, 0.5]


def test_what_does_not_happen_every_year(tree, monkeypatch):
    np = pytest.importorskip('numpy')
    monkeypatch.setattr(cost, 'fit', lambda *_: np.array([WEIGHTS[k] for k in cost.KINDS], float))
    year = {'Year': [1, 0.2, 1.0, 400, 400], 'Count': [400, 0.8, 0.8, 0, 0]}
    game = {**run([year, {**year, 'Rare': [3, 6.0, 6.0, 0, 0]}, {'Year': [99, 99.0, 99.0, 0, 0]}]), 'whole': 2}
    f = cost.calibrate(tree[0], PROFILE, game, None, bare(), run([{}, {'Player': [3, 9.0, 9.0, 0, 0], 'Year': [50, 50.0, 50.0, 0, 0]}]))['functions']
    assert f['effect Year'][:3] == [1, 0.2, 1.0] and f['effect Rare'][:3] == [1, 2.0, 2.0] and f['effect Player'][:3] == [1, 3.0, 3.0]


def test_the_shipped_calibration():
    cal = json.loads(cost.CALIBRATION.read_text('utf-8'))
    assert set(cal['weights']) == set(cost.KINDS) and all(v >= 0 for v in cal['weights'].values())
    assert len(cal['functions']) > 500 and cal['measured'] and all(len(v) == 7 for v in cal['functions'].values())
