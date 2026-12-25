#!/usr/bin/env python3
"""Rebuild realworld/climate/anomalies.json, scenarios.json and realworld/data/climate.csv from the published data sets.

  climate_build.py fetch DIR                    download what is needed (about 600 MB pass through, 400 MB stay; use a RAM disk)
  climate_build.py build DIR --map static.json  write the three files (static.json: the server's description of the map)

Method (realworld/climate/README.md has the reasons):
1. Neukom et al. 2019: six reconstruction methods, 8 of 100 members each, 5 degree cells. Every province takes the value of its
   cell, a climate region is the mean over its provinces weighted by area. Anomaly = period mean - mean of 1961-1990 of the
   same member. The median and the 10th and 90th percentile of the 48 members are kept.
2. Independent regional reconstructions, taken to 1961-1990 in the same way.
3. best = middle between the median of 1 and the mean of 2 (just 1 where 2 is missing), low and high = the outermost of all.
Needs numpy.
"""
import argparse, csv, gzip, http.client, io, json, pathlib, re, struct, subprocess, time, zipfile
import xml.etree.ElementTree as ET

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
REAL = ROOT / 'realworld'
NCEI = 'https://www.ncei.noaa.gov/pub/data/paleo/'
FILES = {
    'cru_tmp.gz': 'https://crudata.uea.ac.uk/cru/data/hrg/tmc/grid_10min_tmp.dat.gz',
    'cru_pre.gz': 'https://crudata.uea.ac.uk/cru/data/hrg/tmc/grid_10min_pre.dat.gz',
    'gistemp.nc.gz': 'https://data.giss.nasa.gov/pub/gistemp/gistemp1200_GHCNv4_ERSSTv5.nc.gz',
    'pages2k.xlsx': NCEI + 'pages2k/DatabaseS2-Regional-Temperature-Reconstructions.xlsx',
    'luterbacher2016.txt': NCEI + 'pages2k/EuroMed2k/eujja_2krecon_nested_cps.txt',
    'ge2013.txt': NCEI + 'contributions_by_author/ge2013/ge2013.txt',
    'ntrend2015.txt': NCEI + 'treering/reconstructions/n_hem_temp/ntrend2015-noaa.txt',
    'eastasia2018.txt': NCEI + 'treering/reconstructions/asia/eastasia2018temp.txt',
    'dobrovolny2010.txt': NCEI + 'historical/europe/dobrovolny2010temperature.txt',
    'luterbacher2004.txt': 'https://paleo.ltrr.arizona.edu/historical/europe-seasonal.txt',
}
AGENT = 'research-script/1.0'
METHODS = {'AM': (4348, 4), 'CCA': (2324, 4), 'CPS': (2324, 4), 'PCR': (2324, 4), 'GraphEM': (1944, 8), 'DA': (1944, 8)}    # first byte, bytes per number
MEMBERS = 8
YEARS = [*range(951, 1251, 3), *range(1300, 1731), *range(1800, 1851), *range(1961, 1991)]
PERIODS = {
    '950-1250': (951, 1250, 'Medieval warmth'), '1300-1349': (1300, 1349, 'End of the Wolf Minimum, before the plague'),
    '1340-1370': (1340, 1370, 'Around the start of the simulation'), '1350-1375': (1350, 1375, 'After the first plague'),
    '1450-1540': (1450, 1540, 'Spoerer Minimum'), '1590-1599': (1590, 1599, '1590s'), '1640-1649': (1640, 1649, '1640s'),
    '1690-1699': (1690, 1699, '1690s'), '1645-1715': (1645, 1715, 'Maunder Minimum'), '1810-1819': (1810, 1819, '1810s (Tambora 1815)'),
    '1816-1816': (1816, 1816, 'The year without a summer'), '1801-1850': (1801, 1850, 'Last cold half century'), '1991-2020': (1991, 2020, 'Today'),
}
COLD = ['1590-1599', '1640-1649', '1690-1699', '1810-1819']
SR = '_superregion'
REGIONS = {         # climate region: (label, superregions, independent series)
    'northwest-europe': ('France and the British Isles', 'france british_isles', 'l2016 l2004'),
    'central-europe': ('Germany, Austria, Bohemia, Poland', 'germany greater_austrian_circle commonwealth', 'l2016 l2004 ceu'),
    'northern-europe': ('Scandinavia and Finland', 'scandinavian', 'l2016 l2004 ntrend'),
    'southern-europe': ('Iberia, Italy, Balkans', 'iberia italy balkan', 'l2016 l2004'),
    'eastern-europe': ('Russia and the western steppe', 'greater_russia european_steppe', 'ntrend'),
    'near-east': ('Anatolia, Levant, Arabia, Persia', 'anatolia near_east persia', ''),
    'central-asia': ('Central Asia', 'central_asia', 'p2k-asia ntrend'),
    'siberia': ('Siberia', 'siberia', 'ntrend'),
    'mongolia': ('Mongolia and Manchuria', 'eastern_steppe', 'p2k-asia eastasia ntrend'),
    'tibet': ('Tibet', 'tibet', 'p2k-asia ge2013'),
    'north-china': ('North China', 'north_china', 'p2k-asia eastasia ge2013'),
    'south-china': ('South China', 'east_china southwest_china', 'p2k-asia eastasia ge2013'),
    'japan-korea': ('Japan and Korea', 'japan korea', 'p2k-asia eastasia'),
    'india': ('India', 'west_india north_india rajputana east_india central_india south_india', ''),
    'mainland-southeast-asia': ('Mainland Southeast Asia', 'southeast_asia', ''),
    'maritime-southeast-asia': ('Maritime Southeast Asia', 'east_indies', ''),
    'australia': ('Australia and Oceania', 'australia', 'p2k-australasia'),
    'north-africa': ('North Africa', 'north_africa', ''),
    'west-africa': ('West Africa', 'west_africa', ''),
    'east-africa': ('East Africa', 'east_africa', ''),
    'southern-africa': ('Southern Africa', 'south_africa', ''),
    'north-america-north': ('Northern North America', 'north_america', 'ntrend'),
    'north-america-east': ('Eastern North America', 'east_america', 'p2k-namerica'),
    'north-america-west': ('Western North America', 'west_america', 'p2k-namerica'),
    'central-america': ('Mexico, Central America, Caribbean', 'central_america', ''),
    'andes': ('Andes', 'western_south_america', 'p2k-samerica'),
    'eastern-south-america': ('Eastern South America', 'eastern_south_america', 'p2k-samerica'),
}
# The Europe column of the PAGES 2k workbook is not listed: it is the series of luterbacher-2016, equal in all 2,003 common years.
SERIES = {          # id: (source, season, area it speaks for, where the numbers are)
    'p2k-asia': ('pages2k-2013', 'JJA', '23-55N 60-160E', 'sheet 2, Asia'),
    'p2k-namerica': ('pages2k-2013', 'annual', '30-55N 75-130W, 10 year steps to 1974: its base is 1960-1979', 'sheet 2, North America - Trees'),
    'p2k-samerica': ('pages2k-2013', 'DJF', '20-65S 30-80W', 'sheet 2, South America'),
    'p2k-australasia': ('pages2k-2013', 'SONDJF', '0-50S 110E-180', 'sheet 2, Australasia'),
    'l2016': ('luterbacher-2016', 'JJA', 'Europe', 'column Mean'), 'l2004': ('luterbacher-2004', 'annual', '35-70N 25W-40E, from 1500', 'column Annual'),
    'ceu': ('dobrovolny-2010', 'annual', 'Central Europe 45-53N 6-20E, from 1500', 'block 17-annual, SPLICED'),
    'ntrend': ('wilson-2016', 'MJJA', '40-75N, whole hemisphere', 'column tempanom-MJJA'),
    'eastasia': ('wang-2018', 'AMJJAS', 'East Asia, slow changes only', 'column temp_rec'),
    'ge2013': ('ge-2013', 'annual', 'China, 10 year steps', 'mean of temp-PLS and temp-PC'),
}
# Evidence, but no reason for confidence B: ntrend is the mean of the whole hemisphere, eastasia is a composite that contains p2k-asia and ge2013
NOT_ALONE = {'ntrend', 'eastasia'}
PLACES = """london paris cologne vienna stockholm bergen venice rome naples sevilla lisbon constantinople krakow kyiv moscow novgorod sarai aleppo cairo tunis fez mecca baghdad tabriz
samarkand herat delhi gaur vijayanagara beijing nanjing guangzhou xian kyoto kaesong angkor malacca timbuktu kano kilwa great-zimbabwe tenochtitlan cuzco""".split()

NO_RAIN = {'cologne', 'vienna', 'novgorod', 'fez', 'kilwa', 'herat', 'mecca'}          # 80 rows are enough

OTHER = [           # evidence without a number that fits a scenario
    {'years': '1300-1385', 'region': 'Alps', 'kind': 'glaciers', 'finding': 'Great Aletsch advanced from about 1300 to a maximum shortly after 1369; Gorner advanced about 1000 m from 1327 to 1385. '
     'Next maxima about 1670 and 1859 (Gorner)', 'source': 'hydrological-atlas-plate-3-8', 'locator': 'sections on the Aletsch and Gorner glaciers'},
    {'years': '1360-1362', 'region': 'Central Europe, England, Balkans, Catalonia; also reported for Japan, Korea, Rajasthan', 'kind': 'drought', 'finding': 'the only drought after 1307 in the 14th century '
     'comparable in extent to that of 1302-1307', 'source': 'bauch-2020', 'locator': 'p. 2354, section 5'},
    {'years': 'mid 1300s', 'region': 'Mainland Southeast Asia', 'kind': 'drought', 'finding': 'most sustained drought of the tree-ring series 1250-2008: 6 of its 40 driest springs',
     'source': 'buckley-2010', 'locator': 'results, paragraph on the 40 most negative PDSI values'},
    {'years': '1437-1473', 'region': 'North-central Europe', 'kind': 'drought', 'finding': 'summer scPDSI -1.84 +- 0.20 over 37 years, against a pre-industrial mean of -0.44', 'source': 'cook-2015', 'locator': 'p. 5, text on Fig. 3B'},
    {'years': '1779-1827', 'region': 'North-central Europe', 'kind': 'drought', 'finding': 'summer scPDSI -1.34 +- 0.16', 'source': 'cook-2015', 'locator': 'p. 5, text on Fig. 3B'},
]


# ------------------------------------------------------------------------------------------------------------------- reading

def fetch(d):
    d.mkdir(parents=True, exist_ok=True)
    for name, url in FILES.items():
        if not (d / name).exists():
            subprocess.run(['curl', '-fsSL', '--max-time', '300', '-A', AGENT, '-o', str(d / name), url], check=True)
            print(name, (d / name).stat().st_size)
    for m, (begin, size) in METHODS.items():
        if (d / f'neukom_{m}.npz').exists():
            continue
        con, out, block, step = http.client.HTTPSConnection('www.ncei.noaa.gov', timeout=60), {}, MEMBERS * 36 * 72 * size, 100 * 36 * 72 * size + 8
        for i in range(0, len(YEARS), 40):          # one record per year: only the first members of each are asked for
            at = {begin + (y - 1) * step: y for y in YEARS[i:i + 40]}
            for attempt in range(4):
                try:
                    con.request('GET', f'/pub/data/paleo/reconstructions/neukom2019/{m}.nc', headers={
                        'Range': 'bytes=' + ','.join(f'{a}-{a + block - 1}' for a in at), 'User-Agent': AGENT})
                    body = con.getresponse().read()
                    break
                except (OSError, http.client.HTTPException):
                    time.sleep(2)
                    con = http.client.HTTPSConnection('www.ncei.noaa.gov', timeout=60)
            for h in re.finditer(rb'Content-range: bytes (\d+)-\d+/\d+\r\n\r\n', body):
                out[at[int(h[1])]] = np.frombuffer(body[h.end():h.end() + block], '>f4' if size == 4 else '>f8').reshape(MEMBERS, 36, 72).astype('f4')
        if len(out) != len(YEARS):
            raise SystemExit(f'{m}: {len(out)} of {len(YEARS)} years arrived, try again')
        np.savez(d / f'neukom_{m}.npz', years=sorted(out), d=np.stack([out[y] for y in sorted(out)]))
        print(m, len(out), 'years')


def table(path, *cols):
    """year and the mean of some columns; header and comment lines are skipped"""
    rows = []
    for line in path.read_text('latin-1').splitlines():
        s = line.split('\t') if '\t' in line else line.split()
        try:
            rows.append((float(s[0]), np.mean([float(s[c]) for c in cols])))
        except (ValueError, IndexError):
            pass
    return np.array(rows)


def sheet(path, col):
    """year and value of one series of the PAGES 2k workbook (sheet 2: a year column, then value, low, high)"""
    z, ns = zipfile.ZipFile(path), '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    names = [s.get('name') for s in ET.fromstring(z.read('xl/workbook.xml')).iter(ns + 'sheet')]
    assert names[1].startswith('PAGES2k recon'), names
    text = [''.join(t.text or '' for t in s.iter(ns + 't')) for s in ET.fromstring(z.read('xl/sharedStrings.xml'))]
    cells = {}
    for c in ET.fromstring(z.read('xl/worksheets/sheet2.xml')).iter(ns + 'c'):
        v = c.find(ns + 'v')
        if v is not None:
            a, n = re.match(r'([A-Z]+)(\d+)', c.get('r')).groups()
            cells.setdefault(a, {})[int(n)] = text[int(v.text)] if c.get('t') == 's' else v.text
    head = [a for a in cells if cells[a].get(1) == col]
    y, v = (cells[a] for a in sorted(head, key=lambda a: (len(a), a))[:2])
    return np.array([(float(y[n]), float(v[n])) for n in sorted(y) if n > 2 and n in v and v[n] != 'NaN'])


def dobrovolny(path, block):
    part = re.split(r'\n(\d+-\w[^\n]*)\nYear AD', path.read_text('latin-1').replace('\r', ''))
    text = next(b for n, b in zip(part[1::2], part[2::2]) if n.startswith(f'{block}-'))
    return np.array([[float(x) for x in l.split()[:2]] for l in text.splitlines() if re.match(r'\s*\d{4}\s', l)])


def change(a, period, step=1):
    """mean of a period minus mean of 1961-1990; None when less than half of the period is covered"""
    y, v = a.T          # 10 year steps carry the middle of their decade: a decade counts when its middle lies in the period
    base, m = (y >= 1961) & (y <= 1990), (y >= period[0]) & (y <= period[1])
    if m.sum() * step < (period[1] - period[0] + 1) / 2:
        return None
    return float(v[m].mean() - v[base].mean())


def all_series(d):
    p = lambda c: sheet(d / 'pages2k.xlsx', c)
    return {'p2k-europe': (p('Europe'), 1), 'p2k-asia': (p('Asia'), 1), 'p2k-namerica': (p('North America - Trees'), 10), 'p2k-samerica': (p('South America'), 1),
            'p2k-australasia': (p('Australasia'), 1), 'l2016': (table(d / 'luterbacher2016.txt', 1), 1), 'l2004': (table(d / 'luterbacher2004.txt', 5), 1),
            'ceu': (dobrovolny(d / 'dobrovolny2010.txt', 17), 1), 'ntrend': (table(d / 'ntrend2015.txt', 1), 1), 'eastasia': (table(d / 'eastasia2018.txt', 2), 1),
            'ge2013': (table(d / 'ge2013.txt', 1, 4), 10)}


def seasons(d):
    """winter and summer changes of Europe and what they do to the distance between warmest and coldest month"""
    a = {('luterbacher-2004', 'DJF'): table(d / 'luterbacher2004.txt', 1), ('luterbacher-2004', 'JJA'): table(d / 'luterbacher2004.txt', 3),
         ('dobrovolny-2010', 'DJF'): dobrovolny(d / 'dobrovolny2010.txt', 13), ('dobrovolny-2010', 'JJA'): dobrovolny(d / 'dobrovolny2010.txt', 15),
         ('luterbacher-2016', 'JJA'): table(d / 'luterbacher2016.txt', 1)}
    return {p: [{'source': s, 'season': q, 'value': round(v, 2)} for (s, q), x in a.items() if (v := change(x, PERIODS[p])) is not None]
            for p in ['1340-1370', *COLD, '1645-1715', '1816-1816', '1801-1850']}


def neukom(d, prov):
    """{climate region: {period: (median, p10, p90)}}"""
    out, runs = {}, [np.load(d / f'neukom_{m}.npz') for m in METHODS]
    for r, (_, supers, _) in REGIONS.items():
        ps = [p for p in prov if p['superregion'] in {s + SR for s in supers.split()}]
        row, col = np.array([int((p['lat'] + 90) / 5) for p in ps]), np.array([int(p['lon'] % 360 / 5) for p in ps])
        w = np.array([p['km2'] for p in ps])
        x = np.concatenate([(z['d'][:, :, row, col].astype(float) * w).sum(2) / w.sum() for z in runs], 1)      # year x member
        y = runs[0]['years']
        x -= x[(y >= 1961) & (y <= 1990)].mean(0)
        out[r] = {p: (float(np.median(v)), *map(float, np.percentile(v, [10, 90]))) for p, (a, b, _) in PERIODS.items()
                  if ((y >= a) & (y <= b)).any() for v in [x[(y >= a) & (y <= b)].mean(0)]}
    return out


def today(d, prov):
    """GISTEMP: 1991-2020 minus 1961-1990 per climate region: mean, and the 10th to 90th percentile of its area"""
    raw = gzip.decompress((d / 'gistemp.nc.gz').read_bytes())
    at = raw.index(b'tempanomaly')
    n = 90 * 180
    begin = next(i for i in range(at, at + 600, 4) if struct.unpack('>i', raw[i:i + 4])[0] == 3 and struct.unpack('>i', raw[i + 4:i + 8])[0] % (2 * n) == 0
                 and struct.unpack('>i', raw[i + 4:i + 8])[0] > 0)
    size, first = struct.unpack('>ii', raw[begin + 4:begin + 12])
    g = np.frombuffer(raw, '>i2', size // 2, first).reshape(-1, 90, 180).astype('f4')
    g[g == 32767] = np.nan
    g /= 100
    def mean(a, b):
        x = g[(a - 1880) * 12:(b - 1879) * 12]
        n = np.isfinite(x).sum(0)
        return np.where(n > 0, np.nansum(x, 0) / np.maximum(n, 1), np.nan)
    diff, out = mean(1991, 2020) - mean(1961, 1990), {}
    for r, (_, supers, _) in REGIONS.items():
        ps = [p for p in prov if p['superregion'] in {s + SR for s in supers.split()}]
        v = np.array([diff[int((p['lat'] + 90) / 2), int((p['lon'] + 180) / 2) % 180] for p in ps])
        w = np.array([p['km2'] for p in ps]) * np.isfinite(v)
        o = np.argsort(np.nan_to_num(v))
        c = np.cumsum(w[o]) / w.sum()
        out[r] = (float((np.nan_to_num(v) * w).sum() / w.sum()), *(float(v[o][np.searchsorted(c, q)]) for q in (.1, .9)))
    return out


# ------------------------------------------------------------------------------------------------------------------- writing

def anomalies(d, prov):
    field, series, now, regions = neukom(d, prov), all_series(d), today(d, prov), {}
    for r, (label, supers, own) in REGIONS.items():
        periods = {}
        for p, (a, b, _) in PERIODS.items():
            if p == '1991-2020':
                m, lo, hi = now[r]
                periods[p] = {'low': round(lo, 2), 'best': round(m, 2), 'high': round(hi, 2), 'confidence': 'A', 'evidence': [{'source': 'gistemp-v4', 'season': 'annual', 'best': round(m, 2)}]}
                continue
            m, lo, hi = field[r][p]
            alone = 0
            ev, vals = [{'source': 'neukom-2019', 'season': 'annual', 'low': round(lo, 2), 'best': round(m, 2), 'high': round(hi, 2)}], []
            for s in own.split():
                v = change(series[s][0], (a, b), series[s][1])
                if v is not None:
                    vals.append(v)
                    alone += s not in NOT_ALONE
                    ev.append({'source': SERIES[s][0], 'series': s, 'season': SERIES[s][1], 'best': round(v, 2)})
            best = (m + np.mean(vals)) / 2 if vals else m
            # B: at least two regional series that do not contain each other agree on cooling and the spread is below 1 degree; D: single years, or the sign is open
            low, high = min([lo, *vals]), max([hi, *vals])
            conf = 'D' if a == b else 'C' if alone < 2 or high - low > 1 or high > .1 else 'B'
            periods[p] = {'low': round(low, 2), 'best': round(float(best), 2), 'high': round(high, 2), 'confidence': conf, 'evidence': ev}
        regions[r] = {'label': label, 'superregions': [s + SR for s in supers.split()], 'periods': periods}
    return {'version': 1, 'quantity': 'Change of the mean yearly air temperature in degC against 1961-1990, the period of the climate maps of the script',
            'periods': {p: {'from': a, 'to': b, 'label': t} for p, (a, b, t) in PERIODS.items()},
            'series': {k: {'source': s, 'season': q, 'speaks_for': a, 'locator': l} for k, (s, q, a, l) in SERIES.items()}, 'regions': regions,
            'europe_seasons': {'about': 'Winters cooled more than summers. Change of the season means against 1961-1990.', 'periods': seasons(d)}, 'other_evidence': OTHER}


def scenarios(an):
    europe = [r for r in REGIONS if r.endswith('europe')]
    q = an['europe_seasons']['periods']

    def spread(p):                      # winter change against summer change: every pair of sources
        w, s = ([x['value'] for x in q[p] if x['season'] == n] for n in ('DJF', 'JJA'))
        v = [b - a for a in w for b in s]
        return [round(max(0, x), 1) for x in (min(v), np.mean(v), max(v))]

    def rows(pick, season=None):
        out = []
        for r, x in an['regions'].items():
            p = pick(r)
            t = x['periods'][p]
            for s in x['superregions']:
                row = {'region': s, 'label': x['label'], 'climate_region': r, 'period': p, 'temp': round(t['best'], 2), 'temp_low': t['low'], 'temp_high': t['high'],
                       'rain': 1.0, 'confidence': t['confidence'], 'source': ', '.join(dict.fromkeys(e['source'] for e in t['evidence']))}
                if season and r in europe:
                    row |= dict(zip(('season_low', 'season', 'season_high'), spread(season(r)))) | {'season_source': 'luterbacher-2004, dobrovolny-2010, luterbacher-2016'}
                out.append(row)
        return out
    coldest = lambda r: min(COLD, key=lambda p: an['regions'][r]['periods'][p]['best'])
    return {'version': 1, 'about': 'Shifts of the climate numbers of the provinces. temp is added to Land_AvgTemp, season to Land_SeasonalTemp (warmest minus coldest month), '
            'rain multiplies Land_Rain. low and high are the range of the evidence. tools/climate_scenario.py turns a scenario into overrides.',
            'baseline': '1961-1990', 'default': 'script', 'scenarios': [
                {'id': 'script', 'label': 'As the script stands', 'default': True, 'description': 'The climate of 1961-1990, as painted on the maps of the mod. No number is changed.', 'regions': []},
                {'id': '1356', 'label': 'Around 1356', 'period': '1340 to 1370', 'description': 'Mean of the 31 years around the start date.', 'regions': rows(lambda r: '1340-1370')},
                {'id': 'spoerer', 'label': 'Spoerer Minimum', 'period': '1450 to 1540', 'description': 'Mean of the weak sun years of the later 15th century.', 'regions': rows(lambda r: '1450-1540')},
                {'id': 'maunder', 'label': 'Maunder Minimum', 'period': '1645 to 1715', 'description': 'Mean of the 71 years. In Europe winters cooled more than summers.', 'regions': rows(lambda r: '1645-1715', lambda r: '1645-1715')},
                {'id': 'coldest', 'label': 'Coldest decades', 'period': '1590s, 1640s, 1690s or 1810s',
                 'description': 'Each region in its own coldest decade of the four. They did not all happen at the same time: a stress test, not a year of history.', 'regions': rows(coldest, coldest)},
                {'id': 'modern', 'label': 'Today', 'period': '1991 to 2020', 'description': 'Measured warming since 1961-1990.', 'regions': rows(lambda r: '1991-2020')}],
            'rain_note': 'All 1.0: no source found gives a change of the yearly rainfall for a whole region that could be trusted. README.md lists the known droughts.'}


def climatology(d, places):
    """rows of data/climate.csv: 1961-1990 at the places, from the 10 minute grid of CRU CL 2.0"""
    grids = {}
    for n in ('tmp', 'pre'):
        a = np.loadtxt(io.StringIO(gzip.open(d / f'cru_{n}.gz', 'rt').read()), usecols=range(14))
        g = np.full((1080, 2160), np.nan)
        g[np.round((90 - a[:, 0]) * 6 - .5).astype(int), np.round((a[:, 1] + 180) * 6 - .5).astype(int)] = a[:, 2:].mean(1) if n == 'tmp' else a[:, 2:].sum(1)
        grids[n] = g
    rows = []
    for metric, n, unit, names in (('temperature_annual', 'tmp', 'degC', PLACES), ('rainfall_annual', 'pre', 'mm', [p for p in PLACES if p not in NO_RAIN])):
        g = grids[n]
        for pid in names:
            p = places[pid]
            y, x = int((90 - p['lat']) * 6), int((p['lon'] + 180) * 6) % 2160
            near = [(abs(i) + abs(j), y + i, (x + j) % 2160) for i in range(-3, 4) for j in range(-3, 4) if np.isfinite(g[y + i, (x + j) % 2160])]
            k, i, j = min(near)
            around = [g[b, c] for a, b, c in near if abs(b - i) < 2 and abs(c - j) < 2]
            best = g[i, j]
            low, high = (min(best - .5, *around), max(best + .5, *around)) if n == 'tmp' else (min(best * .9, *around), max(best * 1.1, *around))
            digits = 1 if n == 'tmp' else 0
            rows.append(dict(metric=metric, place_type='group', place=pid, place_label=p['label'], year=1961, year_to=1990, low=round(low, digits), best=round(best, digits),
                             high=round(high, digits), unit=unit, source='new-2002', locator=f'grid_10min_{n}.dat.gz, cell {90 - (i + .5) / 6:.3f} {(j + .5) / 6 - 180:.3f}, {"mean" if n == "tmp" else "sum"} of 12 months',
                             method='reconstruction', confidence='B', basis='baseline=1961-1990; gridded from stations', note=f'range = at least {"0.5 degC" if n == "tmp" else "10 %"} each way, wider where the cells around it differ more' + ('; nearest land cell' if k else '')))
    return rows


def build(d, static):
    st = json.loads(pathlib.Path(static).read_text('utf-8'))
    prov = [p for p in st['provinces'] if not (p['sea'] or p['lake'] or p['wasteland']) and p.get('km2') and p.get('lat') is not None]
    an = anomalies(d, prov)
    known = {s for _, x, _ in REGIONS.values() for s in (y + SR for y in x.split())}
    if left := {p['superregion'] for p in prov} - known:
        print('superregions without a climate region:', left)
    (REAL / 'climate').mkdir(exist_ok=True)

    def write(name, doc):
        text = json.dumps(doc, indent=1, ensure_ascii=False)
        text = re.sub(r'\{[^{}\[\]]*\}', lambda m: re.sub(r'\s*\n\s*', ' ', m[0]), text)          # small objects in one line
        (REAL / 'climate' / name).write_text(text + '\n', 'utf-8')
    write('anomalies.json', an)
    write('scenarios.json', scenarios(an))
    places = {p['id']: p for p in json.loads((REAL / 'places.json').read_text('utf-8'))['places']}
    head = 'id,metric,place_type,place,place_label,year,year_to,low,best,high,unit,source,locator,method,confidence,basis,note'.split(',')
    with open(REAL / 'data' / 'climate.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, head, lineterminator='\n')
        w.writeheader()
        for i, r in enumerate(climatology(d, places), 1):
            w.writerow({'id': f'climate-{i:03}', **r})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('what', choices=['fetch', 'build'])
    p.add_argument('dir', type=pathlib.Path)
    p.add_argument('--map')
    a = p.parse_args()
    if a.what == 'fetch':
        fetch(a.dir)
    elif not a.map:
        p.error('build needs --map static.json')
    else:
        build(a.dir, a.map)
