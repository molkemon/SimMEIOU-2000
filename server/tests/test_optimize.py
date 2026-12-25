"""The search on made-up responses with known answers: finds them, stops for the right reason, admits what it cannot know."""
import math

import numpy as np
import pytest

from simlab.optimize import Search


def knob(id='k', lo=0.0, hi=1.0, start=0.5, step=0.005, **more):
    return {'id': id, 'lo': lo, 'hi': hi, 'start': start, 'step': step, **more}


def lab(f, noise=0.0, seeds=4, first=0):
    """evaluate() for a response f with dice: 90 % the same at every point, as with common random numbers"""
    def one(p):
        return [f(*p) + noise * (0.9 * np.random.default_rng([first, s]).standard_normal() + 0.1 * np.random.default_rng([first, s, int(1e6 * abs(sum(p)))]).standard_normal()) for s in range(seeds)]
    return lambda points: [(one(p), None) for p in points]


def search(f, goal, *knobs, noise=0.01, budget=30, **more):
    knobs = knobs or (knob(),)
    return Search(lab(f, noise), knobs, goal, budget, **more).run()


@pytest.mark.parametrize('f, want, x', [(lambda x: 3 * x, 1.0, 1 / 3), (lambda x: math.exp(3 * x), 2.0, math.log(2) / 3), (lambda x: 5 - 4 * x, 4.2, 0.2), (lambda x: math.tanh(20 * (x - 0.7)), 0.5, 0.7275)])
def test_wanted_number(f, want, x):
    r = search(f, ('want', want), noise=0.002)
    assert r['reached'] and r['best']['values']['k'] == pytest.approx(x, abs=0.006) and len(r['evaluations']) <= 14 and r['better_than_start']['signal'] == 'clear' and ('goal is reached' in r['stopped'] or 'step of k allows' in r['stopped'])


def test_largest_and_smallest():
    r = search(lambda x: -(x - 0.3) ** 2, ('max', None), noise=0.0005)
    assert r['best']['values']['k'] == pytest.approx(0.3, abs=0.04) and len(r['evaluations']) < 20
    r = search(lambda x: math.cosh(4 * (x - 0.8)), ('min', None), noise=0.0005)
    assert r['best']['values']['k'] == pytest.approx(0.8, abs=0.04)
    r = search(lambda x: x, ('max', None))
    assert r['best']['values']['k'] == 1 and any('end of the range' in n for n in r['notes'])


def test_several_knobs():
    r = search(lambda x, y: -(x - 0.3) ** 2 - (y - 0.8) ** 2 + 0.5 * x * y, ('max', None), knob('x'), knob('y'), noise=0.0002, budget=60)
    # optimum of the joint response: x = 0.3 + y / 4, y = 0.8 + x / 4
    assert r['best']['values'] == {'x': pytest.approx(0.533, abs=0.05), 'y': pytest.approx(0.933, abs=0.05)}
    r = search(lambda x, y: 0.2 * x + y, ('want', 0.9), knob('x'), knob('y'))
    assert r['reached'] and r['best']['values']['x'] == 0.5                         # y alone can do it: x stays as it is
    r = search(lambda x, y: x + y, ('want', 1.7), knob('x'), knob('y'))
    assert r['reached']                                                             # only both together


def test_out_of_reach_no_effect_and_budget():
    r = search(lambda x: x, ('want', 5.0))
    assert not r['reached'] and r['best']['values']['k'] == 1 and 'out of reach' in r['stopped'] and 'stays below 5' in r['notes'][0] and len(r['evaluations']) == 3
    r = search(lambda x: 0.0, ('max', None))
    assert 'no knob has an effect' in r['stopped'] and 'no effect' in r['notes'][0] and len(r['evaluations']) == 3
    r = search(lambda x: -(x - 0.3) ** 2, ('max', None), noise=0.0, budget=5)
    assert r['stopped'] == 'the budget is used up' and len(r['evaluations']) == 5
    assert search(lambda x: x, ('want', 0.5))['stopped'].startswith('the start is at the goal')


def test_noise_ends_the_search():
    """a slope lost in the dice: it says so instead of polishing noise"""
    def evaluate(points):
        return [([0.001 * p[0] + np.random.default_rng([s, int(1e6 * p[0])]).standard_normal() for s in range(4)], None) for p in points]
    r = Search(evaluate, [knob()], ('max', None), 30).run()
    assert len(r['evaluations']) < 12 and any('dice' in n for n in r['notes'] + [r['stopped']])


def test_check_with_other_dice():
    asked = []

    def confirm(p):
        asked.append(p)
        return [3 * p[0] + 0.5] * 4, 'again'
    r = search(lambda x: 3 * x, ('want', 1.0), budget=6, confirm=confirm)
    assert asked == [tuple(r['best']['values'].values())] and len(r['evaluations']) <= 5
    assert r['with_other_dice']['holds'] is False and any('less sure' in n for n in r['notes'])


def test_grid_range_and_log():
    seen = []
    f = lab(lambda x: math.log10(x))

    def evaluate(points):
        seen.extend(p[0] for p in points)
        return f(points)
    r = Search(evaluate, [knob(lo=1, hi=1000, start=500, step=1, log=True)], ('want', 1.0), 20).run()
    assert r['reached'] and r['best']['values']['k'] == pytest.approx(10, abs=1) and all(1 <= x <= 1000 and x == round(x) for x in seen) and len(seen) == len(set(seen)) <= 10


def test_one_seed():
    r = Search(lab(lambda x: x, 0.0, seeds=1), [knob()], ('want', 0.25), 8).run()
    assert r['best']['spread'] is None and any('one seed' in n for n in r['notes'])
