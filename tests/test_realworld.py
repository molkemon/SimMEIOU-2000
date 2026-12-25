"""Real history: the rules of realworld/compare.py on a small made-up world, and the collected data as a whole.

    python -m unittest tests.test_realworld
"""
import csv, io, json, math, pathlib, sys, tempfile, unittest, zipfile

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import realworld_check as check                                                     # noqa: E402
from realworld import compare                                                      # noqa: E402

KEYS = ('Class_Total', 'SF_Total', 'NM_Total', 'RE_Total', 'NO_Total', 'BG_Total', 'CL_Total', 'TN_ProvPrc1')


def static():
    def p(id, owner, km2=1000.0):
        return {'id': id, 'name': f'P{id}', 'owner': owner, 'km2': km2, 'sea': False, 'lake': False, 'wasteland': False}
    g = {k: {} for k in ('area', 'region', 'superregion', 'continent')}
    g['area'] = {'north_area': {'name': 'North', 'members': [1, 2]}, 'south_area': {'name': 'South', 'members': [3, 4]}}
    return {'provinces': [p(1, 'AAA'), p(2, 'AAA'), p(3, 'BBB'), p(4, None)], 'countries': [{'tag': 'AAA'}, {'tag': 'BBB'}], 'groups': g}


PLACES = [{'id': f'town-{i}', 'label': f'Town {i}', 'kind': 'place', 'batch': 'british-low', 'priority': 1, 'roles': ['city'], 'lat': 0, 'lon': i, 'provinces': [i]}
          for i in (1, 2, 3)] + [{'id': n, 'label': n, 'kind': 'region', 'batch': 'british-low', 'priority': 1, 'fit': 'good', 'members': m, 'provinces': p}
                                 for n, m, p in (('north', ['area:north_area'], [1, 2]), ('all', ['all'], [1, 2, 3, 4]))]


def row(n, metric='population', place='north', year=1360, best=300, low=None, high=None, conf='B', basis='post_plague', source='demo-2000', to='', unit='thousand', kind='group'):
    return [f'british-low-{n:03}', metric, kind, place, place, year, to, low or best * .8, best, high or best * 1.2, unit, source, 'p. 1', 'estimate', conf, basis, '']


class World(unittest.TestCase):
    def history(self, *rows):
        d = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        (d / 'data').mkdir()
        (d / 'metrics.json').write_text((ROOT / 'realworld' / 'metrics.json').read_text('utf-8'), 'utf-8')
        (d / 'places.json').write_text(json.dumps({'places': PLACES}), 'utf-8')
        src = [{'id': i, 'authors': 'A', 'year': 2000, 'title': i, 'publication': 'X', **e} for i, e in
               (('demo-2000', {}), ('copy-1', {'evidence': 'old'}), ('copy-2', {'evidence': 'old'}))]
        (d / 'sources.json').write_text(json.dumps({'sources': src}), 'utf-8')
        out = io.StringIO()
        csv.writer(out).writerows([check.COLUMNS, *rows])
        (d / 'data' / 'british-low.csv').write_text(out.getvalue(), 'utf-8')
        return compare.History(d)

    def run_(self, *rows, total=(100, 200, 300, 50), towns=(10, 20, 30, 0), price=(1, 2, 4, 9), **kw):
        h = self.history(*rows)
        m = compare.Map(static(), h.places)
        cols = {k: np.zeros(4) for k in KEYS}
        cols['Class_Total'], cols['RE_Total'], cols['TN_ProvPrc1'] = (np.array(x, float) for x in (total, towns, price))
        cols['SF_Total'] = cols['Class_Total'] - cols['RE_Total']
        return compare.compare(h, m, compare.from_columns([1, 2, 3, 4], cols.get, m, **kw))

    def test_direct(self):
        a, b, c, d = self.run_(row(1, best=300), row(2, best=390, year=1361), row(3, best=100, year=1362), row(4, best=1000, year=1363)).rows
        self.assertEqual([x['verdict'] for x in (a, b, c, d)], ['inside', 'near', 'high', 'low'])
        self.assertEqual((a['sim'], a['ratio']), (300, 1))
        self.assertAlmostEqual(sum(x['weight'] for x in (a, b, c, d)), 1)            # one place, one vote
        self.assertGreater(c['sigma'], 0)

    def test_years_and_plague(self):
        r = self.run_(row(1, year=1347, basis='pre_plague'), row(2, year=1345, basis='city'), row(3, year=1300, basis='x'), row(4, year=1370, basis='x'),
                      row(5, year=1350, basis='pre_plague or post_plague'), row(6, year=1351, to=1399)).rows
        self.assertEqual([x['reason'] for x in r], ['before_plague', None, 'period', None, None, None])
        self.assertEqual(r[4]['plague'], 'plague_unknown')
        self.assertTrue(r[0]['sim'])                                                 # still shown

    def test_weight_by_year(self):
        """the English poll tax of 1377 counts half, what is later than 1380 not at all"""
        def weight(year):
            return self.run_(row(1, year=year, basis='x')).rows[0]['weight']
        full = weight(1356)
        self.assertGreater(full, 0)
        for year, share in ((1351, 1), (1365, 1), (1366, .7), (1375, .7), (1376, .5), (1377, .5), (1380, .5), (1381, 0), (1350, .3), (1340, .3), (1339, 0)):
            self.assertAlmostEqual(weight(year) / full, share, msg=year)

    def test_places(self):
        r = self.run_(row(1, 'city_population', 'town-3', best=30), row(2, 'population', 'AAA', best=300, kind='country'), row(3, 'population', 'all', best=650),
                      row(4, 'population', '3', kind='province', best=300), row(5, 'population', 'nowhere_area', kind='area'),
                      row(6, 'urban_share', 'north', best=10, unit='%')).rows
        self.assertEqual([x['sim'] and round(x['sim'], 6) for x in r], [30, 300, 650, 300, None, 10])
        self.assertEqual(r[4]['reason'], 'place')

    def test_relative(self):
        price = [row(i, 'grain_price', f'town-{i}', best=b, basis='abs:g Ag/hl wheat', unit='g Ag/hl') for i, b in ((1, 10), (2, 20), (3, 40))]
        r = self.run_(*price)
        self.assertEqual({x['verdict'] for x in r.rows}, {'inside'})
        for x in r.rows:
            self.assertAlmostEqual(x['sim'], x['best'])                              # same relations, any level
        self.assertEqual({x['reason'] for x in self.run_(*price[:2]).rows}, {'small_set'})
        x = self.run_(row(1, 'grain_price', 'town-3', best=2, basis='rel:town-1', unit='ratio')).rows[0]
        self.assertEqual((x['sim'], x['ratio'], x['verdict']), (4, 2, 'high'))

    def test_sources_with_one_origin(self):
        r = self.run_(row(1, source='copy-1', best=100), row(2, source='copy-2', best=100, year=1361)).places()[0]
        self.assertEqual((r['witnesses'], r['finding'], r['side']), (['old'], 'off', 'high'))

    def test_findings(self):
        find = lambda *rows, **kw: self.run_(*rows, **kw).places()[0]['finding']
        self.assertEqual(find(row(1, best=300)), 'fits')
        self.assertEqual(find(row(1, best=230)), 'edge')
        self.assertEqual(find(row(1, best=100, conf='D')), 'thin')
        self.assertEqual(find(row(1, best=100), row(2, best=300, year=1361)), 'disputed')
        self.assertEqual(find(row(1, 'city_population', 'town-3', best=5)), 'wider')   # the game counts all towns of the province
        self.assertEqual(find(row(1, 'city_population', 'town-3', best=100)), 'off')
        self.assertEqual(find(row(1, best=100, year=1340, basis='pre_plague')), 'above')
        self.assertEqual(self.run_(row(1, best=600, year=1340, basis='pre_plague')).places(), [])

    def test_around(self):
        a = self.run_(row(1, best=100, year=1300), row(2, best=80, year=1400)).around()[0]
        self.assertEqual((a['verdict'], a['low'], a['high']), ('high', 64, 120))
        self.assertEqual(self.run_(row(1, best=100, year=1300)).around(), [])

    def test_summary(self):
        s = {x['metric']: x for x in self.run_(row(1, best=300), row(2, best=100, year=1300)).summary()}['population']
        self.assertEqual((s['observations'], s['compared'], s['places'], s['inside'], s['reasons']), (2, 1, 1, 1, {'period': 1}))
        self.assertAlmostEqual(s['coverage'], 300 / 650)
        json.dumps(self.run_(row(1)).json(), allow_nan=False)

    def test_later_state(self):
        r = self.run_(row(1, year=1500), row(2, year=1520), row(3, year=1356), year=1500.0).rows
        self.assertEqual([x['reason'] for x in r], [None, None, 'period'])
        self.assertGreater(r[0]['weight'], r[1]['weight'])

    def test_tables(self):
        h = self.history(row(1, year=1300, best=100), row(2, year=1345, best=100, basis='pre_plague'), row(3, year=1360, best=100), row(4, year=1377, best=50),
                         row(5, year=1475, best=200), row(6, 'population', 'all', year=1300, best=100), row(7, 'urban_share', year=1300, best=10, unit='%'))
        m = compare.Map(static(), h.places)
        t = {i: {(k, y): (90 if k == 'rural' else 10) * f / 2 for k in ('rural', 'urban') for y, f in ((1300, 1), (1350, 1.1), (1400, .5), (1450, 1), (1500, 4))}
             for i in (1, 2)}
        r = compare.compare(h, m, compare.Tables(t, m)).rows
        self.assertEqual([x['sim'] and round(x['sim'], 6) for x in r], [100, 110, None, 50, 200, None, 10])
        self.assertEqual((r[2]['reason'], r[5]['reason']), ('between_tables', 'no_table'))

    def test_save(self):
        h = self.history(row(1, year=1500, best=300000))
        m = compare.Map(static(), h.places)
        block = '\n-{0}={{\n\t\tname="P"\n\t\towner="{1}"\n\t\tflags={{\n\t\t\tx=1.1.1\n\t\t}}\n\t\tvariables={{\n\t\t\taaa={2}\n\t\t\taab={2}\n\t\t}}\n\t}}'
        text = 'EU4txt\ndate=1500.1.1\nprovinces={' + ''.join(block.format(i, o, v) for i, o, v in ((1, 'AAA', '100000.000'), (2, 'BBB', '200000.500'))) + '\n}\ncountries={\n}\n'
        names = {'aaa': 'Class_Total', 'aab': 'SF_Total'}
        d = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        (d / 'plain.eu4').write_text(text, 'latin-1')
        with zipfile.ZipFile(d / 'packed.eu4', 'w') as z:
            z.writestr('meta', 'EU4txt\ndate=1500.1.1\n')
            z.writestr('gamestate', text)
        for f in ('plain.eu4', 'packed.eu4'):
            s = compare.from_save(d / f, m, names)
            self.assertEqual((s.year, s.owner), (1500 + 1 / 372, {1: 'AAA', 2: 'BBB'}))
            self.assertEqual(compare.compare(h, m, s).rows[0]['sim'], 300000.5)
        with self.assertRaises(ValueError):
            compare.from_save(d / 'plain.eu4', m, {'aaa': 'Class_Total'})             # keys of another version
        (d / 'iron.eu4').write_bytes(b'EU4bin' + bytes(50))
        with self.assertRaises(ValueError):
            compare.from_save(d / 'iron.eu4', m, names)


class Collected(unittest.TestCase):
    """the data in realworld/"""
    h = compare.History()

    def test_loads(self):
        self.assertGreater(len(self.h.rows), 4000)
        self.assertEqual({r['source'] for r in self.h.rows} - set(self.h.sources), set())

    def test_one_row_per_statement(self):
        seen = {}
        for r in self.h.rows:
            if r['metric'] not in ('temperature_annual', 'rainfall_annual'):
                k = r['metric'], r['place_type'], r['place'], r['source'], r['year'], r['year_to'], r['basis']
                self.assertNotIn(k, seen, r['id'])
                seen[k] = r['id']

    def test_dropped_rows_stay_away(self):
        ids = {r['id'] for r in self.h.rows}
        for x in csv.DictReader(io.StringIO((ROOT / 'realworld' / 'merged.csv').read_text('utf-8'))):
            self.assertNotIn(x['dropped'], ids)
            self.assertIn(x['kept'], ids)

    def test_good_marks_are_checked(self):
        self.assertEqual([r['id'] for r in self.h.rows if not r['checked'] and r['confidence'] in 'AB'], [])


if __name__ == '__main__':
    unittest.main()
