"""The fix for the temperature scales (tools/temperature_scale.py, realworld/climate/temperature_scale.json)."""
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'tools'))
import temperature_scale as ts                                                      # noqa: E402

DATA = json.loads(ts.FILE.read_text('utf-8'))


def test_the_file_is_complete_and_plausible():
    assert DATA['keys'] == list(ts.MAPS) and len(DATA['provinces']) > 4000 and 'not part of MEIOU' in DATA['about']
    for v in DATA['provinces'].values():
        assert len(v) == 6 and all(-20 <= x <= 31 for x in v[:2]) and all(0 <= x <= 58 for x in v[2:4]) and all(0 <= x <= 20 for x in v[4:])
    e = DATA['error']
    for key in ('Land_AvgTemp', 'Land_SeasonalTemp'):
        assert e[key]['after']['rms'] < .85 * e[key]['before']['rms']
    assert e['Land_DailyTemp']['after']['rms'] < 1.02 * e['Land_DailyTemp']['before']['rms']        # no better, but not worse either


def test_edits_leave_other_versions_alone():
    data = {'keys': ['Land_AvgTemp', 'Land_SeasonalTemp', 'Land_DailyTemp'], 'provinces': {'1': [10., 11.5, 20., 20., 8., 7.9], '2': [5., 4., 3., 2., 1., 1.]}}
    lit = lambda text, id: (1, 1, 1, text, id)
    prov = {1: {'Land_AvgTemp': lit('10.001', 'a'), 'Land_SeasonalTemp': lit('20.000', 'b'), 'Land_DailyTemp': lit('8.000', 'c')},
            2: {'Land_AvgTemp': lit('6.5', 'd'), 'Land_SeasonalTemp': lit('3', 'e')}, 3: {'Land_AvgTemp': lit('1.0', 'f')}}
    assert ts.edits(prov, data) == ([('a', '11.500'), ('c', '7.900'), ('e', '2.000')], 1)


def test_a_darker_dithered_scale_is_read_right():
    np = pytest.importorskip('numpy')
    ramp = np.stack([np.linspace(120, 250, 101), np.linspace(180, 250, 101), np.zeros(101)], 1)         # green to yellow, 0 to 101 degC
    noise = np.random.default_rng(1).normal(0, 12, (69, 101, 3))
    strip = np.clip(ramp * ts.DARK + noise, 0, 255).round().astype(np.uint8)
    pixels, true = ramp.round().astype(np.uint8)[None], np.arange(101)
    off = lambda c: np.abs(ts.read(np, pixels, c, 0, 101)[0] - true).mean()
    assert off(ts.scale(np, strip, 101)) < 4 < 10 < off(ts.scale(np, strip, 101, 1, 36))
    black = ts.read(np, np.zeros((1, 1, 3), np.uint8), ts.scale(np, strip, 101), 0, 101)
    assert np.isnan(black).all()
