#!/usr/bin/env python3
"""Turn a climate scenario into overrides of the climate numbers of a MEIOU source tree, and show what it does to the harvest.

  climate_scenario.py SRC --scenario 1356 [--level best|low|high] [--out FILE]
        overrides in the RunSpec format, [{"target": literal id, "op": "set", "value": number}], one per changed number of
        events/00-Province_Setup.txt. --resolved: the form the engine reads in a job (file, line, col, pos, text, value).
  climate_scenario.py SRC --table [ID ...]      growing season of some provinces (default 20) in every scenario
  climate_scenario.py SRC --summary             provinces that lose or win a harvest, per climate region
  climate_scenario.py SRC --baseline            the climate numbers of the script beside the measured 1961-1990 means (data/climate.csv)
  climate_scenario.py --check                   the two JSON files are complete and consistent

SRC is a folder with common/, events/ and map/ (MEIOUandTaxes1/src). Nothing in it is changed. The shifts are those of
realworld/climate/scenarios.json. The harvest is worked out like Land_CalcCrops in SYS-Land.txt, with the numbers found in
SRC and in the game's three decimals (cut off, not rounded), and gives the same values (--truth NPZ: compare with a finished start).
Needs only Python (--truth: numpy).
"""
import argparse, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CLIMATE = ROOT / 'realworld' / 'climate'
SETUP = 'events/00-Province_Setup.txt'
MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
CROPS = ('Wheat', 'Barley', 'Rice', 'Millet', 'Maize', 'Potato')
SHOWN = [1, 23, 248, 236, 183, 268, 262, 295, 104, 2311, 1402, 361, 457, 2163, 708, 2150, 2283, 1497, 1471, 3442]
KEYS = {'Land_AvgTemp', 'Land_SeasonalTemp', 'Land_DailyTemp', 'Land_Rain', 'Land_Soil', 'Land_Inundation'}
STATEMENT = re.compile(r'\bset_key\s*=\s*\{\s*lhs\s*=\s*(\w+)\s+value\s*=\s*(-?[\d.]+)\s*\}')
BIG_RICE = {'superregion': {'west_africa_superregion'}, 'region': {'madagascar_region', 'papua_region'}}

sys.path.insert(0, str(ROOT / 'tools'))
import pdxlit                                                                                                   # noqa: E402


# ------------------------------------------------------------------------------------------------------------------- the tree

class Tree:
    def __init__(self, src):
        self.src = pathlib.Path(src)
        if not (self.src / SETUP).is_file():
            raise SystemExit(f'{src}: no {SETUP}. Give the folder that holds common, events and map')
        self.text = self.read(SETUP)
        self.prov = self._provinces()
        self.place = self._places()
        self.qanat = {int(m[1]) for f in (self.src / 'history/provinces').glob('*.txt') if (m := re.match(r'(\d+)', f.name))
                      and re.search(r'^[^#\n]*=\s*qanat\b', f.read_bytes().decode('latin-1'), re.M)}

    def read(self, name):
        return (self.src / name).read_bytes().decode('latin-1')

    def _provinces(self):
        """{province: {key: (line, col, pos, text, literal id)}}, ids as in the server's list of numbers"""
        out, event, number, at = {}, None, 0, 0
        for ln, line in enumerate(self.text.split('\n'), 1):
            code = line.split('#')[0]
            if m := re.match(r'\s*id\s*=\s*([\w.]+)', code):
                event = m[1]
            elif m := re.match(r'\s*(\d+)\s*=\s*\{', code):
                p = int(m[1])
                for number, s in enumerate(STATEMENT.finditer(code)):
                    if s[1] in KEYS:
                        out.setdefault(p, {})[s[1]] = (ln, s.start(2) + 1, at + s.start(2), s[2], f'{SETUP}#{event}#immediate.{p}.set_key.value#{number}')
            at += len(line) + 1
        return out

    def _places(self):
        """{province: {area, region, superregion, continent}}"""
        blocks = lambda f: {n.key: n for n in pdxlit.parse(self.read(f'map/{f}.txt')) if n.kids is not None}
        words = lambda n: [x for k in n.kids for x in (words(k) if k.kids is not None and k.key != 'color' else [k.val] if k.key is None else [])]
        up = {'area': {}, 'region': {}, 'superregion': {}, 'continent': {}}
        for f, kids in up.items():
            for name, n in blocks(f).items():
                for w in words(n):
                    if f != 'continent' or name not in ('island_check_provinces', 'new_world', 'antarctica'):
                        kids.setdefault(w, name)
        out = {}
        for p in self.prov:
            a = up['area'].get(str(p))
            r = up['region'].get(a)
            out[p] = {'province_id': str(p), 'area': a, 'region': r, 'superregion': up['superregion'].get(r), 'continent': up['continent'].get(str(p))}
        return out


# ---------------------------------------------------------------------------------------------------------------- the scenario

def scenarios():
    return {s['id']: s for s in json.loads((CLIMATE / 'scenarios.json').read_text('utf-8'))['scenarios']}


def thousandths(text):
    """int thousandths of a decimal text, cut off like the game does"""
    neg, (whole, _, part) = text.startswith('-'), text.lstrip('+-').partition('.')
    v = int(whole or 0) * 1000 + int((part + '000')[:3])
    return -v if neg else v


def shifted(tree, scenario, level='best'):
    """{province: {key: new value in thousandths}}: only what differs from the script. Level low is the coldest edge of the evidence,
    high the warmest; the summer-winter distance keeps its best value in all three."""
    by, out = {r['region']: r for r in scenario['regions']}, {}
    for p, keys in tree.prov.items():
        r = by.get(tree.place[p]['superregion'])
        if not r:
            continue
        new = {'Land_AvgTemp': thousandths(keys['Land_AvgTemp'][3]) + round(1000 * r['temp' if level == 'best' else f'temp_{level}'])}
        if r.get('season'):
            new['Land_SeasonalTemp'] = max(0, thousandths(keys['Land_SeasonalTemp'][3]) + round(1000 * r['season']))
        if r.get('rain', 1) != 1:
            new['Land_Rain'] = min(1000, round(thousandths(keys['Land_Rain'][3]) * r['rain']))
        if new := {k: v for k, v in new.items() if v != thousandths(keys[k][3])}:
            out[p] = new
    return out


def overrides(tree, change, resolved=False):
    out = []
    for p in sorted(change):
        for k, v in change[p].items():
            line, col, pos, text, id = tree.prov[p][k]
            out.append({'id': id, 'file': SETUP, 'line': line, 'col': col, 'pos': pos, 'text': text, 'value': f'{v / 1000:.3f}'} if resolved
                       else {'target': id, 'op': 'set', 'value': v / 1000})
    return out


# ----------------------------------------------------------------------------------------------------------------- the harvest

def mul(a, b):
    v = abs(a * b) // 1000
    return v if (a < 0) == (b < 0) else -v


def div(a, b):
    v = abs(a) * 1000 // abs(b)
    return v if (a < 0) == (b < 0) else -v


class Crops:
    """Land_CalcInitialVars and Land_CalcCrops with the numbers of one tree. All values are thousandths."""

    def __init__(self, tree, fix_outside=True):
        self.tree, t = tree, re.sub(r'#[^\n]*', '', tree.read('common/scripted_effects/SYS-Land.txt'))
        self.zero = 0 if fix_outside else 500                 # Prod_GrowingPeriodHelper outside TrueMin..TrueMax, see the growing period fix
        # the lines that make the daily lowest and highest from the daily range; an older script halves the lowest twice instead
        self.day = [1000, 1000]
        for i, f in re.findall(r'multiply_key = \{ lhs = Land_DailyTemp(Min|Max) value = (-?[\d.]+)', t):
            self.day[i == 'Max'] = mul(self.day[i == 'Max'], thousandths(f))
        self.month = {}
        for m in MONTHS:                                      # share of the summer-winter distance added to the yearly mean
            f = re.search(rf'multiply_key = \{{ lhs = Land_Temp{m} value = (-?[\d.]+)', t)
            self.month[m] = thousandths(f[1]) if f else None
        block = lambda n: re.search(rf'^{n} = \{{.*?^\}}', t, re.S | re.M)[0]
        args = lambda s: {k: thousandths(v) for k, v in re.findall(r'(\w+)\s*=\s*(-?[\d.]+)', s)}
        self.crop, yields = {}, block('Land_CalcCrops')
        for c in CROPS:
            b = block(f'Land_Calc{c}')
            self.crop[c] = {'base': thousandths(re.search(rf'lhs = Land_{c} value = ([\d.]+)', b)[1]), 'gdd': args(re.search(r'Land_GrowingDegreeDays\$Season\$ = \{([^}]*)', b)[1]),
                            'gp': args(re.search(r'Land_GrowingPeriod\$Season\$ = \{([^}]*)', b)[1]), 'water': [args(x) for x in re.findall(r'Land_WaterFactor = \{([^}]*)', b)],
                            'soil': args(re.search(r'Land_SoilFactor = \{([^}]*)', b)[1])['Impact'],
                            'yield': [thousandths(x) for x in re.findall(rf'multiply_key = \{{ lhs = Land_{c} value = ([\d.]+)', yields) if x != '0.01']}
        trig = {}
        for f in sorted((tree.src / 'common/scripted_triggers').glob('SYS-*.txt')):
            for n in pdxlit.parse(f.read_bytes().decode('latin-1')):
                if n.key in {f'Prod_{c}' for c in CROPS}:
                    trig[n.key[5:]] = n
        self.grows = {c: {p for p in tree.prov if c in trig and self._true(trig[c].kids, tree.place[p])} for c in CROPS}

    def _true(self, kids, where):
        def one(k):
            if k.kids is not None:
                v = [one(x) for x in k.kids]
                return any(v) if k.key == 'OR' else not all(v) if k.key == 'NOT' else all(v)
            return where.get(k.key) == k.val
        return all(one(k) for k in kids)

    def climate(self, v):
        """monthly means and the daily highest and lowest"""
        mean = {m: v['Land_AvgTemp'] + (mul(v['Land_SeasonalTemp'], f) if f is not None else 0) for m, f in self.month.items()}
        low, high = (mul(v['Land_DailyTemp'], f) for f in self.day)
        return mean, {m: x + low for m, x in mean.items()}, {m: x + high for m, x in mean.items()}

    def degree_days(self, months, lo, hi, g):
        total, top = 0, g['TmpMax']
        for m in months:
            a = 0 if lo[m] < 0 else min(lo[m], top)
            a += top if hi[m] >= top else hi[m] if hi[m] >= 0 else 0
            days = {'Feb': 28, 'Apr': 30, 'Jun': 30, 'Sep': 30, 'Nov': 30}.get(m, 31) * 1000
            total += max(0, mul(mul(a, 500) - g['BaseTemp'], days))
        return total

    def period(self, months, mean, g):
        total = 0
        for m in months:
            t = mean[m]
            if t < g['TrueMin'] or t >= g['TrueMax']:
                x = self.zero
            elif g['Min'] <= t <= g['Max']:
                x = 1000
            elif t < g['Min']:
                x = div(t - g['TrueMin'], g['Min'] - g['TrueMin'])
            else:
                x = div(g['TrueMax'] - t, g['TrueMax'] - g['Max'])
            total += mul(mul(x, 500) + 500, 16666)
        return mul(total, 10)

    def water(self, v, need, want, qanat, persia):
        w = mul(v['Land_Inundation'], 880 if qanat else 666)
        if qanat:
            w = max(w, 150 if persia else 125)
        w += v['Land_Rain']
        if w >= need:
            return 1200 if w >= want else mul(div(w - need + 1, want - need), 600) + 500
        return mul(div(w, need), 500) if w >= 10 else 0

    def harvest(self, p, change=None, given=None, qanat=None, grows=None):
        """{crop: (degree days spring, autumn, spring harvest, autumn harvest)}, best yearly output, months above 5 degC"""
        v = given or {k: thousandths(x[3]) for k, x in self.tree.prov[p].items()}
        where = self.tree.place[p]
        if not given:
            if where['area'] in ('yucatan_area', 'mayapan_area'):
                v['Land_Rain'] = mul(v['Land_Rain'], 600)
            if where['superregion'] == 'west_africa_superregion':
                v['Land_Rain'] = mul(v['Land_Rain'], 1200)
        v, qanat = v | (change or {}), p in self.tree.qanat if qanat is None else qanat
        mean, lo, hi = self.climate(v)
        west = where['superregion'] in BIG_RICE['superregion'] or where['region'] in BIG_RICE['region']
        warm, cold = ('Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug'), ('Sep', 'Oct', 'Nov', 'Dec', 'Jan', 'Feb')
        out, first, second = {}, 0, 0
        for c, k in self.crop.items():
            if p not in self.grows[c] if grows is None else c not in grows:
                continue
            need = k['gdd']['GDD']
            spring = self.degree_days(warm, lo, hi, k['gdd'])
            autumn = self.degree_days(cold, lo, hi, k['gdd'])
            saved = spring - need if spring >= need else spring
            w = k['water'][0 if west or len(k['water']) < 2 else 1]
            rate = k['yield'][(0 if west else 1 if where['continent'] == 'indian_continent' else 2) if c == 'Rice' else 0]
            crops = []
            # the script counts the cold half year for the first harvest and the warm half for the second
            for passed, months in ((spring >= need, cold), (autumn + saved >= need, warm)):
                x = mul(k['base'], 100000) if passed else 0
                x = mul(x, self.period(months, mean, k['gp']))
                x = mul(x, self.water(v, w['Need'], w['Want'], qanat, where['superregion'] == 'persia_superregion'))
                x = mul(x, mul(v['Land_Soil'], k['soil']) + 1000 - k['soil'] if v['Land_Soil'] < 1000 else v['Land_Soil'])
                crops.append(x)
            out[c] = (spring, autumn, *crops)
            first, second = (max(a, mul(mul(x, rate), 10)) for a, x in zip((first, second), crops))
        return out, first + second, sum(x >= 5000 for x in mean.values())

    def land(self, p, change=None):
        """share of the arable land the cold leaves (SYS-StartUp.txt, "Modify Land Size based on Temperature")"""
        t = (change or {}).get('Land_AvgTemp', thousandths(self.tree.prov[p]['Land_AvgTemp'][3])) - (10000 if p in self.grows['Potato'] else 15000)
        return 1000 if t >= 0 else max(100, div(t, 15000) + 1000)


# ---------------------------------------------------------------------------------------------------------------------- output

def table(tree, ids, names):
    crops, all_ = Crops(tree), scenarios()
    print('mean = yearly mean; warm = months of 5 degC and more; GDD = degree days of the wheat (March to August + September to February); crops = suitability; '
          'output = best two harvests (Land_CropOutput); land = share of the arable land the cold leaves')
    for p in ids:
        if p not in tree.prov:
            continue
        print(f'{p} {names.get(p, "")} ({tree.place[p]["superregion"]})')
        for id, s in all_.items():
            new = shifted(tree, s).get(p, {})
            got, best, warm = crops.harvest(p, new)
            mean = new.get('Land_AvgTemp', thousandths(tree.prov[p]['Land_AvgTemp'][3]))
            wheat = got.get('Wheat')
            print(f'  {id:8} mean {mean / 1000:5.1f}  warm {warm:2}  ' + (f'GDD {wheat[0] / 1000:5.0f} + {wheat[1] / 1000:4.0f}  ' if wheat else 'no wheat            ')
                  + '  '.join(f'{c} {(x[2] + x[3]) / 1000:.0f}{"" if x[2] and x[3] else " (one harvest)" if x[2] or x[3] else ""}' for c, x in got.items()) + f'  output {best / 1000:.2f}  land {crops.land(p, new) / 1000:.2f}')


def summary(tree):
    crops, all_ = Crops(tree), scenarios()
    label = {r['region']: r['label'] for s in all_.values() for r in s['regions']}
    base = {p: (crops.harvest(p), crops.land(p)) for p in tree.prov}
    count = lambda h: sum(bool(x[2]) + bool(x[3]) for x in h[0].values())
    for id, s in all_.items():
        if not s['regions']:
            continue
        rows, new = {}, shifted(tree, s)
        for p in new:
            if (old := base[p][0])[1]:
                got, r = crops.harvest(p, new[p]), rows.setdefault(label[tree.place[p]['superregion']], [0] * 7)
                for i, x in enumerate((1, count(got) < count(old), count(got) > count(old), not got[1], got[1] / old[1], crops.land(p, new[p]) / base[p][1],
                                       got[1] * crops.land(p, new[p]) / old[1] / base[p][1])):
                    r[i] += x
        print(f'\n{id}: {s["label"]}\n{"provinces with a harvest today, unweighted means":52}all  fewer harvests  more  none left  per acre     land  both')
        for k, r in sorted(rows.items()):
            print(f'{k:46}{r[0]:9}{r[1]:16}{r[2]:6}{r[3]:11}' + ''.join(f'{100 * (x / r[0] - 1):+8.1f} %' for x in r[4:]))


def baseline(tree):
    """script against CRU CL 2.0 at the places of data/climate.csv"""
    import csv
    places = {p['id']: p for p in json.loads((ROOT / 'realworld/places.json').read_text('utf-8'))['places']}
    rows, all_ = {}, {'temperature_annual': [], 'rainfall_annual': []}
    with open(ROOT / 'realworld/data/climate.csv', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            v = [thousandths(tree.prov[p]['Land_AvgTemp' if r['unit'] == 'degC' else 'Land_Rain'][3]) / (1000 if r['unit'] == 'degC' else .25) for p in places[r['place']]['provinces'] if p in tree.prov]
            if v:
                v, m = sum(v) / len(v), float(r['best'])
                all_[r['metric']].append(v - m if r['unit'] == 'degC' else v / m)
                rows.setdefault(r['place_label'], []).append(f'{v:8.1f} {m:8.1f} {v - m:+6.1f}' if r['unit'] == 'degC' else f'{v:8.0f} {m:8.0f} x{v / m:.2f}')
    print(f'{"":20} degC: map    1961-90   diff   mm: map (1.0 = 4000)  1961-90')
    for k, v in rows.items():
        print(f'{k[:20]:20}', '  '.join(v))
    for k, v in all_.items():
        v.sort()
        print(k, len(v), 'places, middle', round(v[len(v) // 2], 2), ' quarter to three quarters', round(v[len(v) // 4], 2), round(v[3 * len(v) // 4], 2), ' range', round(v[0], 2), round(v[-1], 2))


def truth(tree, path):
    """work out the harvest from the climate stored in a finished start and compare it with what the script stored"""
    import numpy as np
    z = np.load(path)
    keys, val = {str(k): i for i, k in enumerate(z['prov_keys'])}, z['prov_val']
    flag, off, idx = [str(x) for x in z['prov_flag_names']], z['prov_flag_off'], z['prov_flag_idx']
    crops, total, good, seen = Crops(tree, fix_outside=False), {}, {}, 0
    stored = lambda k: val[:, keys[f'Land_DailyTemp{k}']].sum() / val[:, keys['Land_DailyTemp']].sum()
    crops.day = [round(1000 * float(stored('Min')), -1), round(1000 * float(stored('Max')), -1)]     # what the script did at that time
    crops.day = [int(x) for x in crops.day]
    print('daily lowest and highest = daily range x', *(x / 1000 for x in crops.day))
    for n, p in enumerate(map(int, z['prov_ids'])):
        if p not in tree.place or not val[n, keys['Land_CropOutput']]:
            continue
        get = lambda k: int(val[n, keys[k]]) if k in keys else 0
        given = {k: get(k) for k in KEYS} | {'Land_Soil': get('Land_Soil') // 100}
        qanat = 'qanat' in {flag[i] for i in idx[off[n]:off[n + 1]]}
        got, best, _ = crops.harvest(p, given=given, qanat=qanat, grows=[c for c in CROPS if get(f'Land_{c}Availability')])
        seen += 1
        for k, a, b in [(f'{c} harvest', x[2] + x[3], get(f'Land_{c}Suitability')) for c, x in got.items()] + [(f'{c} degree days', x[1], get(f'Land_{c}GDD')) for c, x in got.items()] + [('output', best, get('Land_CropOutput'))]:
            total[k] = total.get(k, 0) + 1
            good[k] = good.get(k, 0) + (a == b)
    print(f'{seen} provinces')
    for k in total:
        print(f'{k:24}{good[k]:6} of {total[k]:6} equal to the thousandth')


def check():
    an, sc = (json.loads((CLIMATE / f).read_text('utf-8')) for f in ('anomalies.json', 'scenarios.json'))
    known = {s['id'] for s in json.loads((ROOT / 'realworld' / 'sources.json').read_text('utf-8'))['sources']}
    bad, regions = [], {s for r in an['regions'].values() for s in r['superregions']}
    for r, x in an['regions'].items():
        if set(x['periods']) != set(an['periods']):
            bad.append(f'{r}: periods missing')
        for p, v in x['periods'].items():
            if not v['low'] <= v['best'] <= v['high'] or v['confidence'] not in 'ABCD' or not v['evidence']:
                bad.append(f'{r} {p}: range, confidence or evidence')
            bad += [f'{r} {p}: unknown source {e["source"]}' for e in v['evidence'] if e['source'] not in known]
    if [s['id'] for s in sc['scenarios'] if s.get('default')] != ['script']:
        bad.append('the default scenario must be script')
    for s in sc['scenarios']:
        if s['regions'] and {r['region'] for r in s['regions']} != regions:
            bad.append(f'{s["id"]}: superregions missing')
        for r in s['regions']:
            if not r['temp_low'] <= r['temp'] <= r['temp_high'] or abs(r['temp']) > 3 or not .5 <= r['rain'] <= 1.5:
                bad.append(f'{s["id"]} {r["region"]}: shift out of order')
            bad += [f'{s["id"]}: unknown source {x}' for x in (r['source'] + ', ' + r.get('season_source', '')).split(', ') if x and x not in known]
    print('\n'.join(bad) or f'climate: {len(an["regions"])} regions, {len(an["periods"])} periods, {len(sc["scenarios"])} scenarios, no errors')
    return bool(bad)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('src', nargs='?')
    p.add_argument('--scenario')
    p.add_argument('--level', choices=['low', 'best', 'high'], default='best')
    p.add_argument('--resolved', action='store_true')
    p.add_argument('--out')
    p.add_argument('--table', nargs='*', type=int)
    p.add_argument('--summary', action='store_true')
    p.add_argument('--baseline', action='store_true')
    p.add_argument('--truth', metavar='NPZ')
    p.add_argument('--check', action='store_true')
    a = p.parse_args()
    if a.check:
        return check()
    if not a.src:
        p.error('SRC is missing')
    tree = Tree(a.src)
    if a.truth:
        truth(tree, a.truth)
    if a.baseline:
        baseline(tree)
    if a.table is not None:
        names = {int(m[1]): m[2].strip() for f in (tree.src / 'history/provinces').glob('*.txt') if (m := re.match(r'(\d+)\s*-?\s*(.*)\.txt', f.name))}
        table(tree, a.table or SHOWN, names)
    if a.summary:
        summary(tree)
    if a.scenario:
        if a.scenario not in (all_ := scenarios()):
            p.error('scenarios: ' + ', '.join(all_))
        out = overrides(tree, shifted(tree, all_[a.scenario], a.level), a.resolved)
        text = json.dumps(out, separators=(',', ':'))
        if a.out:
            pathlib.Path(a.out).write_text(text, 'utf-8')
            print(f'{len(out)} numbers changed -> {a.out}')
        else:
            print(text)


if __name__ == '__main__':
    sys.exit(main())
