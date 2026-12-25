"""An engine for tests with answers that can be worked out by hand (little.py). It is no mock: its name does not say so, therefore nothing
may be marked "mock". Two numbers of the script matter:

  rate   (0.075)  nomads grow by 10 x (rate - 0.06) from the first to the last iteration, NM_FillLifeC = 0.825 x (1 + 10 x (rate - 0.06))
  yield  (1.125)  Total Wealth = 1000 x yield, food price = 10 / yield

Dice: every seed shifts all values by about 1 %, the same on both sides of a comparison, and by about 0.1 % more that also depends on the numbers."""
import json, sys, zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mock_engine import Store, rnd, say  # noqa: E402

PROVINCES = [1, 2, 3, 4, 6]                         # 5 is sea
PEOPLE = np.array([100., 50, 20, 30, 200])
FILL = np.array([2., 4, 6, 8, 1])
LOYALTY, POWER, DEV = np.array([60., 20, 50, 90, 10]), np.array([40., 0, 30, 20, 50]), np.array([10., 5, 2, 3, 20])


def run(job):
    now = {o['id'].split('#')[1]: float(o['value']) for o in job['overrides']}
    rate, crop = now.get('Small_Round', 0.075), now.get('Small_Harvest', 1.125)
    iters, out = job['iters'], Path(job['out'])

    def dice(name):
        return 1 + 0.02 * (rnd(job['seed'], name) - 0.5) + 0.002 * (rnd(job['seed'], name, rate, crop) - 0.5)

    def state(i):
        """{key: values of the provinces} after iteration i"""
        nomads = PEOPLE / 10 * (1 + 10 * (rate - 0.06) * (i - 1) / max(1, iters - 1)) * (dice('nomads') if i > 1 else 1)
        price = 10 / crop * np.array([1, 1.1, 0.9, 1, 1.5]) * dice('price')
        return {'Class_Total': PEOPLE, 'SF_Total': PEOPLE * 0.8, 'NM_Total': nomads, 'NM_FillLifeC': 0.825 * (1 + 10 * (rate - 0.06)) * dice('nomads') * np.ones(5), 'SF_FillLife': FILL, 'SF_Wealth': PEOPLE * crop * 5 * dice('wealth'), 'TN_ProvPrc1': price,
                'TN_ProvDmnd1': PEOPLE / 50, 'Dev_Total': DEV, 'Prov_NOLoy': LOYALTY, 'Prov_NOPow': POWER, 'ID_Region': np.full(5, 7.)}

    def world(i):
        return {'Total Wealth': 1000 * crop * dice('wealth') * i / iters, 'Global Food Price': 10 / crop * dice('price'), 'Class Pop Total': PEOPLE.sum(), 'Current Iteration': i}
    names = list(world(1))
    say(t='start', iters=iters, world=names)
    rows = []
    for i in range(1, iters + 1):
        rows.append(list(world(i).values()))
        say(t='progress', iter=i, iters=iters, sample={'Total Wealth': rows[-1][0]}, world=rows[-1])
    every = job['record']['province_every']
    frames = sorted({1, *range(every, iters + 1, every), iters}) if every else []
    last, store = state(iters), Store()
    table = np.array(rows)
    tags = {'province': PROVINCES, 'country': ['AAX', 'BBX']}
    lands = {'Class_Total': np.array([150., 250]), 'Prov_NOLoy': np.array([46.7, 21.8])}

    def final(columns):
        return {'keys': list(columns), 'cols': [store.add(np.round(v * 1000).astype(np.int64)) for v in columns.values()]}
    index = {'format': 1, 'engine': 'toy 1', 'iters': iters, 'ids': tags, 'final': {'province': final(last), 'country': final(lands)}, 'summary': dict(zip(names[:2], rows[-1])),
             'series': {'province': {'keys': [k for k in last if k in job['record']['keys']], 'iters': frames,
                                     'cols': [store.add(np.stack([state(i)[k] for i in frames]).astype('<f4')) for k in last if k in job['record']['keys']] if frames else []},
                        'country': {'keys': [], 'iters': [], 'cols': []},
                        'world': {'keys': names, 'iters': list(range(1, iters + 1)), 'cols': [store.add(table[:, n].astype('<f8')) for n in range(len(names))]}}}
    if not frames:
        index['series']['province']['keys'] = []
    (out / 'data.bin').write_bytes(b''.join(store.parts))
    (out / 'state.json.z').write_bytes(zlib.compress(b'{"province": {}, "country": {}}', 1))
    (out / 'index.json').write_text(json.dumps(index), encoding='utf-8')
    say(t='done')


if __name__ == '__main__':
    if sys.argv[1] == 'version':
        say(engine='toy', version='1', params=False, start_state=False)
    else:
        run(json.loads(Path(sys.argv[3]).read_text(encoding='utf-8')))
