#!/usr/bin/env python3
"""Our fix for the way MEIOU reads its three temperature maps, as corrected climate numbers per province. Not part of MEIOU.

  temperature_scale.py --build REF [--repo MEIOU] [--cru DIR]   writes realworld/climate/temperature_scale.json
  temperature_scale.py --report                                 how good the numbers are, before and after
  temperature_scale.py --overrides SRC [--out FILE]             the fix as overrides for a run (RunSpec format), for any source tree

MEIOU's provsize.py gives every pixel of AvgTemp.png, SeasonalTemp.png and DailyTemp.png the value of the nearest colour in one pixel row of a
scale picture. The scales are drawn 10 % darker than the maps (brightest yellow 230 against 254) and dithered, so on the green to yellow side the
nearest colour lies too far towards yellow (too warm) and beyond yellow too far back (too cold). The fix uses only MEIOU's own pictures: mean of
each column of the scale, divided by 0.9. The range of the scales (-20 to 31, 0 to 58, 0 to 20 degC) stays. No measured climate goes into the
numbers; --cru DIR (grid_10min_tmp.dat.gz and grid_10min_dtr.dat.gz of CRU CL 2.0) only measures how good they are.
--build needs numpy and Pillow, the rest only Python."""
import argparse, gzip, io, json, math, os, pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILE = ROOT / 'realworld' / 'climate' / 'temperature_scale.json'
REPO = os.environ.get('MEIOU_REPO') or str(ROOT.parent / 'meiou-a')
DARK = 0.9                                                  # brightness of the scales against their maps
MAPS = {                                                    # key: (map, scale, width, degrees at the left end, degrees over the width)
    'Land_AvgTemp': ('AvgTemp.png', 'AverageRange.png', 1248, -20, 51),
    'Land_SeasonalTemp': ('SeasonalTemp.png', 'SeasonalRange.png', 2061, 0, 58),
    'Land_DailyTemp': ('DailyTemp.png', 'DailyRange.png', 2004, 0, 20),
}
EQUATOR, PER_DEGREE, GREENWICH = 1297.221140, 15.637686, 2636      # projection of the map (provsize.py); GREENWICH: pixel column, found by shifting
NEAR = 0.05                                                 # a province is left alone when its number is another than the one this was built for


def scale(np, picture, width, dark=DARK, row=None):
    """colours of the scale from left to right as the map paints them; row = 36 and dark = 1: what provsize.py takes"""
    strip = np.asarray(picture)[:, :width].astype(float)
    return np.minimum(255, (strip.mean(0) if row is None else strip[row]) / dark)


def read(np, pixels, colours, first, span):
    """degrees of every pixel: the nearest colour of the scale; black = no value"""
    codes = (pixels[..., 0].astype(np.int64) << 16) | (pixels[..., 1].astype(np.int64) << 8) | pixels[..., 2]
    used, at = np.unique(codes, return_inverse=True)
    used = np.stack([used >> 16, used >> 8 & 255, used & 255], 1).astype(float)
    by = {tuple(c): first + x * span / len(colours) for x, c in enumerate(colours.tolist())}      # the last of equal colours counts, as in provsize.py
    keys = np.array(list(by))
    value = np.array(list(by.values()))[((used[:, None] - keys[None]) ** 2).sum(2).argmin(1)]
    value[(used == 0).all(1)] = np.nan
    return value[at].reshape(codes.shape)


def means(np, values, ids):
    ok = np.isfinite(values)
    n = np.bincount(ids[ok], minlength=ids.max() + 1)
    return np.bincount(ids[ok], values[ok], minlength=ids.max() + 1) / np.maximum(n, 1)


def measured(np, folder, ids):
    """CRU CL 2.0 (1961-1990) as the mean over the pixels of each province: {key: array}; the sea takes the nearest land"""
    def grid(name):
        t = np.loadtxt(gzip.open(pathlib.Path(folder) / f'grid_10min_{name}.dat.gz'))
        g = np.full((12, 1080, 2160), np.nan)
        g[:, np.round((90 - t[:, 0]) * 6 - .5).astype(int), np.round((t[:, 1] + 180) * 6 - .5).astype(int)] = t[:, 2:].T
        return g
    temp, day = grid('tmp'), grid('dtr')
    h, w = ids.shape
    lat = np.degrees(2 * np.arctan((EQUATOR - np.arange(h) - .5) * math.pi / (360 * PER_DEGREE)))
    r, c = ((90 - lat) * 6).astype(int), (((np.arange(w) + .5 - GREENWICH) / PER_DEGREE + 180) * 6).astype(int) % 2160
    out = {}
    for key, g in (('Land_AvgTemp', temp.mean(0)), ('Land_SeasonalTemp', temp.max(0) - temp.min(0)), ('Land_DailyTemp', day.mean(0))):
        f = g[r][:, c]
        for _ in range(40):
            gap = ~np.isfinite(f)
            near = np.stack([np.roll(f, s, a) for s, a in ((1, 0), (-1, 0), (1, 1), (-1, 1))])
            ok = np.isfinite(near)
            n = ok.sum(0)
            fill = gap & (n > 0)
            f[fill] = (np.where(ok, near, 0).sum(0) / np.maximum(n, 1))[fill]
        m = means(np, f, ids)
        m[means(np, np.where(np.isfinite(f), 1., 0.), ids) < .5] = np.nan               # islands far from any cell
        out[key] = m
    return out


def build(ref, repo, cru=None):
    import numpy as np
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    show = lambda name: subprocess.run(['git', '-C', repo, 'show', f'{ref}:MEIOUandTaxes1/src/{name}'], capture_output=True, check=True).stdout
    rgb = lambda name: np.asarray(Image.open(io.BytesIO(show(name))).convert('RGB'))
    code = {}
    for line in show('map/definition.csv').decode('latin-1').splitlines()[1:]:
        q = line.split(';')
        if len(q) > 3 and q[0].isdigit():
            code[(int(q[1]) << 16) + (int(q[2]) << 8) + int(q[3])] = int(q[0])
    p = rgb('map/provinces.bmp').astype(np.int64)
    colours, where = np.unique((p[..., 0] << 16) + (p[..., 1] << 8) + p[..., 2], return_inverse=True)
    ids = np.array([code.get(int(c), 0) for c in colours])[where].reshape(p.shape[:2])
    old, new = {}, {}
    for key, (picture, strip, width, first, span) in MAPS.items():
        pixels, s = rgb(picture), rgb(strip)
        old[key] = means(np, read(np, pixels, scale(np, s, width, 1, 36), first, span), ids)
        new[key] = means(np, read(np, pixels, scale(np, s, width), first, span), ids)
    import climate_scenario
    has = climate_provinces(show(climate_scenario.SETUP).decode('latin-1'))
    wrong = [i for i, v in has.items() if any(abs(v[k] - old[k][i]) > .0011 for k in MAPS)]
    if wrong:
        raise SystemExit(f'{len(wrong)} provinces of {ref} do not have the numbers provsize.py makes of these pictures: is the fix already in?')
    out = {'version': 2, 'about': "Climate numbers per province as MEIOU's provsize.py reads them and as they are with the scales read right: [old, new] for each of `keys`, degC. SimMEIOU's fix (tools/temperature_scale.py), not part of MEIOU.",
           'built_from': subprocess.run(['git', '-C', repo, 'rev-parse', ref + '^{commit}'], capture_output=True, check=True, text=True).stdout.strip(), 'keys': list(MAPS)}
    if cru:
        true, out['error'] = measured(np, cru, ids), {}
        land = np.array(sorted(has))
        for key in MAPS:
            t = true[key][land]
            err = lambda v: (lambda e: {'bias': round(float(e.mean()), 2), 'mean_abs': round(float(np.abs(e).mean()), 2), 'rms': round(float(np.sqrt((e ** 2).mean())), 2),
                                        'worst_tenth': round(float(np.quantile(np.abs(e), .9)), 2)})((v[key][land] - t)[np.isfinite(t)])
            out['error'][key] = {'provinces': int(np.isfinite(t).sum()), 'before': err(old), 'after': err(new)}
    rows = {str(i): [round(float(v[k][i]), 3) for k in MAPS for v in (old, new)] for i in sorted(has)}
    text = json.dumps(out, ensure_ascii=False, separators=(',', ':'))[:-1].replace(',"', ',\n"')
    FILE.write_text(text + ',\n"provinces":{\n' + ',\n'.join(f'"{i}":{json.dumps(v, separators=(",", ":"))}' for i, v in rows.items()) + '}}\n', encoding='utf-8')


def climate_provinces(text):
    """{province: {key: number}} of 00-Province_Setup.txt"""
    import re
    out = {}
    for m in re.finditer(r'^\s*(\d+) = \{(.*)$', text, re.M):
        v = {k: float(x) for k, x in re.findall(r'lhs = (\w+) value =\s*(-?[\d.]+)', m[2]) if k in MAPS}
        if len(v) == len(MAPS):
            out[int(m[1])] = v
    return out


def edits(prov, data=None):
    """the fix for one tree. prov = Tree(src).prov of climate_scenario.py: {province: {key: (line, col, pos, text, literal id)}}.
    Gives ([(literal id, new text)], number of numbers left alone because this version has others there)"""
    data = data or json.loads(FILE.read_text('utf-8'))
    out, other = [], 0
    for p, keys in prov.items():
        for n, key in enumerate(data['keys']):
            if key not in keys or str(p) not in data['provinces']:
                continue
            was, now = data['provinces'][str(p)][2 * n:2 * n + 2]
            text, id = keys[key][3:5]
            if abs(float(text) - was) > NEAR:
                other += 1
            elif f'{now:.3f}' != text:
                out.append((id, f'{now:.3f}'))
    return out, other


def report():
    d = json.loads(FILE.read_text('utf-8'))
    print(d['about'], f"\nbuilt from {d['built_from'][:9]}, {len(d['provinces'])} provinces")
    for k, e in d.get('error', {}).items():
        print(f"{k:18} against CRU CL 2.0 in {e['provinces']} provinces: before {e['before']}\n{'':53}after  {e['after']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--build', metavar='REF')
    ap.add_argument('--repo', default=REPO)
    ap.add_argument('--cru', metavar='DIR')
    ap.add_argument('--report', action='store_true')
    ap.add_argument('--overrides', metavar='SRC')
    ap.add_argument('--out')
    a = ap.parse_args()
    if a.build:
        build(a.build, a.repo, a.cru)
    if a.build or a.report:
        return report()
    if not a.overrides:
        ap.error('--build REF, --report or --overrides SRC')
    import climate_scenario
    rows, other = edits(climate_scenario.Tree(a.overrides).prov)
    text = json.dumps([{'target': i, 'op': 'set', 'value': float(v)} for i, v in rows], separators=(',', ':'))
    print(f'{len(rows)} numbers changed, {other} left alone because this version has others there', file=sys.stderr)
    if a.out:
        pathlib.Path(a.out).write_text(text, 'utf-8')
    else:
        print(text)


if __name__ == '__main__':
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    sys.exit(main())
