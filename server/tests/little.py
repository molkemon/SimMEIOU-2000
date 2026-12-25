"""The little world of tests/smoke/fixture.py (six provinces, a map, two countries) with keys that have MEIOU's names, for an engine
whose answers are known (toy_engine.py)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tests' / 'smoke'))
import fixture  # noqa: E402

KEYS = ('Class_Total', 'SF_Total', 'NM_Total', 'NM_FillLifeC', 'SF_FillLife', 'SF_Wealth', 'TN_ProvPrc1', 'TN_ProvDmnd1', 'Dev_Total', 'Prov_NOLoy', 'Prov_NOPow', 'ID_Region')
RATE = 'common/scripted_effects/SYS-Small.txt#Small_Round#every_province.Small_Growth.rate#0'       # 0.075: the nomads' needs are at the neutral 0.825 with 0.060
YIELD = 'common/scripted_effects/SYS-Small.txt#Small_Harvest#multiply_key.value#0'                  # 1.125: wealth and food prices
WARMTH = {1: 5.934, 2: 6.365, 3: 9.0, 4: 10.5, 6: -1.25}                 # Land_AvgTemp of the script
REGION, AREA = 'dry_region', 'west_area'
OFFLINE = {'https_proxy': 'http://127.0.0.1:9', 'HTTPS_PROXY': 'http://127.0.0.1:9'}                   # for programs that would look at GitHub
ENGINE = [sys.executable, str(Path(__file__).with_name('toy_engine.py'))]


def make(folder):
    """(mod folder, game folder)"""
    mod, game = fixture.make(folder)
    for name, line in (('keys.txt', '{0} : z{1}\n'), ('vars.txt', '{0}\n')):
        with open(mod / 'MEIOUandTaxes1' / 'src' / name, 'a', encoding='latin-1') as f:
            f.writelines(line.format(k, chr(97 + n) * 2) for n, k in enumerate(KEYS))
    src = mod / 'MEIOUandTaxes1' / 'src'
    p = src / 'map' / 'superregion.txt'
    p.write_text(p.read_text().replace('whole_superregion', 'france_superregion'))                       # a name the climate scenarios know
    fixture.write(src, {'common/scripted_effects/SYS-Prod_Misc.txt': 'Prod_AddProduceHelper1 = { # Crop\n\tadd = 1\n}\nProd_AddProduceHelper12 = {  # Dyes - No longer used\n\tadd = 2\n}\n',
                        'events/00-Province_Setup.txt': 'namespace = distance_calc\ncountry_event = {\n\tid = distance_calc.1\n\timmediate = {\n' + ''.join(
                            f'\t\t{n} = {{ set_key = {{ lhs = ID_Prov value = {n} }} set_key = {{ lhs = Land_AvgTemp value = {t} }} set_key = {{ lhs = Land_SeasonalTemp value = 20.0 }} set_key = {{ lhs = Land_Rain value = 0.139 }} }}\n'
                            for n, t in WARMTH.items()) + '\t}\n}\n'})
    return mod, game
