"""A tiny mod and a tiny game folder, made up from nothing: six provinces, two countries with land, one good, a short simulation.

    python tests/smoke/fixture.py FOLDER        writes FOLDER/mod (MEIOUandTaxes1/src) and FOLDER/Europa Universalis IV

Nothing here comes from the game or from MEIOU; only file names and the script language are the same, because the programs under
test look for them. The simulation is reached as in MEIOU: on_startup sets it up in the country AAA, the options of
POP_StartUp.009 (Run Sim, Finalise) belong to the country MAP, POP_Census.109 logs the world values of an iteration. It uses whole and broken numbers, division, truncation, loops over
provinces and countries and nested effects, so that different results of two engine builds show up."""
import struct, sys
from pathlib import Path

W, H = 96, 48
COLOURS = {1: (200, 40, 40), 2: (40, 200, 40), 3: (40, 40, 200), 4: (200, 200, 40), 5: (20, 90, 160), 6: (120, 60, 160)}
NAMES = {1: 'Alder', 2: 'Birch', 3: 'Cedar', 4: 'Damson', 5: 'Salt Sea', 6: 'Elm'}
OWNER = {1: 'AAX', 2: 'AAX', 3: 'BBX', 4: 'BBX', 6: 'BBX'}
KEYS = ('iter', 'iter_max', 'People', 'Fields', 'Harvest', 'Wealth', 'Tmp1', 'Tmp2', 'Dice')
SHORT = {k: 'aa' + chr(97 + n) for n, k in enumerate(KEYS)}


def province(x, y):
    if y >= 32:
        return 5
    return (1 if x < 24 else 2 if x < 48 else 3 if x < 72 else 4) if y < 20 or not 30 < x < 60 else 6


def bmp(pixel, bits, w=W, h=H):
    """an uncompressed bitmap; pixel(x, y) = (r, g, b) or a palette index, y from the top"""
    palette = b''.join(struct.pack('<4B', i, i, i, 0) for i in range(256)) if bits == 8 else b''
    rows = []
    for y in reversed(range(h)):
        row = bytes(c for x in range(w) for c in (reversed(pixel(x, y)) if bits == 24 else (pixel(x, y),)))
        rows.append(row + b'\0' * (-len(row) % 4))
    data = b''.join(rows)
    head = 54 + len(palette)
    return (b'BM' + struct.pack('<IHHI', head + len(data), 0, 0, head)
            + struct.pack('<IiiHHIIiiII', 40, w, h, 1, bits, 0, len(data), 2835, 2835, 256 if palette else 0, 0) + palette + data)


def map_files():
    ids = ' '.join
    return {
        'map/provinces.bmp': bmp(lambda x, y: COLOURS[province(x, y)], 24),
        'map/heightmap.bmp': bmp(lambda x, y: 60 if province(x, y) == 5 else 100 + (x * 7 + y * 3) % 60, 8),
        'map/terrain.bmp': bmp(lambda x, y: 15 if province(x, y) == 5 else 0, 8),
        'map/trees.bmp': bmp(lambda x, y: 0, 8, W // 2, H // 2),
        'map/rivers.bmp': bmp(lambda x, y: 254 if province(x, y) == 5 else 3 if x == 12 and 4 < y else 255, 8),
        'map/definition.csv': 'province;red;green;blue;x;x\n' + ''.join(f'{p};{r};{g};{b};{NAMES[p]};x\n' for p, (r, g, b) in COLOURS.items()),
        'map/default.map': f'width = {W}\nheight = {H}\nmax_provinces = 7\nsea_starts = {{ 5 }}\nonly_used_for_random = {{ }}\nlakes = {{ }}\n'
                           'definitions = "definition.csv"\nprovinces = "provinces.bmp"\ntree = { }\n',
        'map/area.txt': 'west_area = { 1 2 }\neast_area = { 3 4 6 }\nsalt_area = { 5 }\n',
        'map/region.txt': 'dry_region = { areas = { west_area east_area } }\nwet_region = { areas = { salt_area } }\n',
        'map/superregion.txt': 'whole_superregion = { dry_region wet_region }\n',
        'map/continent.txt': f'mainland = {{ {ids(str(p) for p in OWNER)} }}\n',
        'map/climate.txt': 'tropical = { 4 }\narid = { }\narctic = { }\nmild_winter = { 1 }\nimpassable = { }\n',
        'map/terrain.txt': 'categories = {\n\tflat = { color = { 120 160 80 } terrain_override = { 1 2 3 } }\n\thill = { color = { 150 130 90 } terrain_override = { 4 6 } }\n'
                           '\twater = { color = { 60 90 160 } is_water = yes }\n}\nterrain = {\n\tplain = { type = flat color = { 0 } }\n\tsea = { type = water color = { 15 } }\n}\n'
                           'tree = {\n\tnone = { terrain = flat color = { 0 } }\n}\n',
        'map/positions.txt': ''.join(f'{p} = {{ position = {{ {x}.5 {y}.5 }} }}\n' for p, (x, y) in {1: (12, 38), 2: (35, 38), 3: (60, 38), 4: (84, 30), 5: (48, 8), 6: (45, 22)}.items()),
        'map/adjacencies.csv': 'From;To;Type;Through;start_x;start_y;stop_x;stop_y;Comment\n-1;-1;;-1;-1;-1;-1;-1;\n',
    }


def common_files():
    out = {
        'common/defines.lua': 'NDefines = { NGame = { START_DATE = "1356.12.31", END_DATE = "1836.1.1" } }\n',
        'common/country_tags/00_countries.txt': 'AAX = "countries/Ay.txt"\nBBX = "countries/Bee.txt"\nAAA = "countries/Ay.txt"\nMAP = "countries/Ay.txt"\n',
        'common/countries/Ay.txt': 'graphical_culture = westerngfx\ncolor = { 180 60 60 }\n',
        'common/countries/Bee.txt': 'graphical_culture = westerngfx\ncolor = { 60 60 180 }\n',
        'common/cultures/00_cultures.txt': 'treeish = {\n\taspen = { primary = AAX }\n\tbeechen = { primary = BBX }\n}\n',
        'common/religions/00_religion.txt': 'quiet = {\n\tstillness = { color = { 0.8 0.8 0.2 } }\n}\n',
        'common/tradegoods/00_tradegoods.txt': 'oats = {\n\tcolor = { 0.9 0.8 0.3 }\n}\n',
        'common/tradenodes/00_tradenodes.txt': 'middle = {\n\tlocation = 2\n\tcolor = { 200 100 50 }\n\tmembers = { 1 2 3 4 6 }\n}\n',
        'history/countries/AAX - Ay.txt': 'government = monarchy\nprimary_culture = aspen\nreligion = stillness\ncapital = 1\n',
        'history/countries/BBX - Bee.txt': 'government = monarchy\nprimary_culture = beechen\nreligion = stillness\ncapital = 3\n',
        **{f'history/countries/{t} - {t}.txt': 'government = monarchy\nprimary_culture = aspen\nreligion = stillness\n' for t in ('AAA', 'MAP')},
        'common/on_actions/00_on_actions.txt': 'on_startup = {\n\tif = {\n\t\tlimit = { tag = AAA }\n\t\tcountry_event = { id = POP_StartUp.001 }\n\t}\n}\n',
        'localisation/tiny_l_english.yml': '\ufeffl_english:\n' + ''.join(f' {k}:0 "{v}"\n' for k, v in {
            **{f'PROV{p}': n for p, n in NAMES.items()}, 'AAX': 'Ay', 'BBX': 'Bee', 'AAX_ADJ': 'Ayish', 'BBX_ADJ': 'Beeish', 'west_area': 'West',
            'east_area': 'East', 'salt_area': 'Salt', 'dry_region': 'Dry Land', 'wet_region': 'Wet Land', 'whole_superregion': 'Everything', 'mainland': 'Mainland',
            'flat': 'Flat', 'hill': 'Hill', 'water': 'Water', 'aspen': 'Aspen', 'beechen': 'Beechen', 'treeish': 'Treeish', 'stillness': 'Stillness', 'middle': 'Middle'}.items()),
    }
    for p, tag in OWNER.items():
        out[f'history/provinces/{p} - {NAMES[p]}.txt'] = (f"owner = {tag}\ncontroller = {tag}\nadd_core = {tag}\nculture = {'aspen' if tag == 'AAX' else 'beechen'}\n"
                                                         f'religion = stillness\nbase_tax = {p}\nbase_production = 1\nbase_manpower = 1\ntrade_goods = oats\n')
    out['history/provinces/5 - Salt Sea.txt'] = '# water\n'
    return out


def event(id, body, scope='country_event', options='\toption = { name = no_localisation }\n'):
    return (f'{scope} = {{\n\tid = {id}\n\ttitle = no_localisation\n\tdesc = no_localisation\n\tpicture = none\n\tis_triggered_only = yes\n\thidden = yes\n'
            f'\timmediate = {{\n\t\thidden_effect = {{\n{body}\t\t}}\n\t}}\n{options}}}\n')


def key_effects():
    """the statements on keys: a key is a variable with a short name, its value comes from a number, another key or the same key of PREV"""
    names = {'set_key': 'set_variable', 'change_key': 'change_variable', 'subtract_key': 'subtract_variable', 'multiply_key': 'multiply_variable',
             'divide_key': 'divide_variable', 'check_key': 'check_variable'}
    out = {}
    for op, variable in names.items():
        text = f'{op} = {{\n\t[[value] {op}_value_$lhs$ = {{ value = $value$ }} ]\n\t[[which] {op}_lhs_$lhs$ = {{ which = $which$ }} ]\n}}\n'
        for k, short in SHORT.items():
            text += (f'{op}_value_{k} = {{ {variable} = {{ which = {short} value = $value$ }} }}\n{op}_lhs_{k} = {{ {op}_rhs_$which$ = {{ l = {short} }} }}\n'
                     f'{op}_rhs_{k} = {{ {variable} = {{ which = $l$ which = {short} }} }}\n')
        out[op] = text + f'{op}_rhs_PREV = {{ {variable} = {{ which = $l$ which = PREV }} }}\n'
    return {'common/scripted_triggers/00-triggers.txt': out.pop('check_key'), 'common/scripted_effects/00-scripts.txt': ''.join(out.values())}


def script_files():
    setup = ('\t\t\tset_key = { lhs = iter value = 0 }\n\t\t\tevery_province = {\n\t\t\t\tlimit = { is_empty = no }\n\t\t\t\tSmall_Start = yes\n\t\t\t}\n')
    loop = ('\t\t\twhile = {\n\t\t\t\tlimit = { NOT = { check_key = { lhs = iter which = iter_max } } }\n\t\t\t\tSmall_Round = yes\n'
            '\t\t\t\tchange_key = { lhs = iter value = 1 }\n\t\t\t\tcountry_event = { id = POP_Census.109 }\n\t\t\t}\n')
    choice = ''.join(f'\toption = {{\n\t\tname = no_localisation\n\t\thidden_effect = {{ country_event = {{ id = {e} }} }}\n\t}}\n' for e in ('POP_StartUp.007', 'POP_StartUp.008'))
    census = ('\t\t\tset_key = { lhs = Wealth value = 0 }\n\t\t\tevery_country = {\n\t\t\t\tlimit = { num_of_cities = 1 }\n'
              '\t\t\t\tMAP = { change_key = { lhs = Wealth which = PREV } }\n\t\t\t}\n'
              '\t\t\tlog = "Total Wealth: [GV_Wealth]"\n\t\t\tlog = "Alder people: [1.GV_People]"\n')
    effects = '''# Made-up rules: fields feed people, people work fields, wealth is what is left.
Small_Start = {
	set_key = { lhs = People value = 12.345 }
	set_key = { lhs = Fields value = 7.5 }
	if = {
		limit = { province_id = 4 }
		set_key = { lhs = Fields value = 3.333 }
	}
	set_key = { lhs = Wealth value = 0 }
}
Small_Harvest = {
	set_key = { lhs = Harvest which = Fields }
	multiply_key = { lhs = Harvest value = 1.125 }
	set_key = { lhs = Tmp1 which = People }
	divide_key = { lhs = Tmp1 value = 7 }
	change_key = { lhs = Harvest which = Tmp1 }
}
Small_Growth = {
	set_key = { lhs = Tmp2 which = Harvest }
	subtract_key = { lhs = Tmp2 which = People }
	multiply_key = { lhs = Tmp2 value = $rate$ }
	change_key = { lhs = People which = Tmp2 }
	if = {
		limit = { NOT = { check_key = { lhs = People value = 0.5 } } }
		set_key = { lhs = People value = 0.5 }
	}
	set_key = { lhs = Tmp1 which = Harvest }
	divide_key = { lhs = Tmp1 which = People }
	change_key = { lhs = Wealth which = Tmp1 }
	random_list = {
		1 = { set_key = { lhs = Dice value = 0.01 } }
		2 = { set_key = { lhs = Dice value = 0.02 } }
	}
	change_key = { lhs = Wealth which = Dice }
}
Small_Round = {
	every_province = {
		limit = { is_empty = no }
		Small_Harvest = yes
		Small_Growth = { rate = 0.075 }
	}
	every_country = {
		limit = { num_of_cities = 1 }
		set_key = { lhs = People value = 0 }
		set_key = { lhs = Wealth value = 0 }
		every_owned_province = {
			owner = {
				change_key = { lhs = People which = PREV }
				change_key = { lhs = Wealth which = PREV }
			}
		}
	}
}
'''
    return {
        'keys.txt': ''.join(f'{k} : {v}\n' for k, v in SHORT.items()),
        'vars.txt': ''.join(f'{k}\n' for k in KEYS),
        **key_effects(),
        'common/scripted_effects/SYS-Small.txt': effects,
        'events/SYS-StartUp.txt': 'namespace = POP_StartUp\n' + event('POP_StartUp.021', '\t\t\tset_key = { lhs = iter_max value = 20 }\n')
                                  + event('POP_StartUp.009', '', options=choice) + event('POP_StartUp.001', setup) + event('POP_StartUp.007', loop)
                                  + event('POP_StartUp.008', '\t\t\tevery_province = {\n\t\t\t\tlimit = { is_empty = no }\n\t\t\t\tset_key = { lhs = Tmp1 value = 0 }\n\t\t\t}\n'),
        'events/SYS-CensusDisplay.txt': 'namespace = POP_Census\n' + event('POP_Census.109', census),
    }


def write(root, files):
    for name, data in files.items():
        p = Path(root) / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode('utf-8' if name.endswith('.yml') else 'latin-1'))


def make(folder):
    """(mod folder, game folder)"""
    folder = Path(folder)
    mod, game = folder / 'mod', folder / 'Europa Universalis IV'
    write(game, {**map_files(), **common_files(), 'eu4.exe': b'not a program', 'eu4': b'not a program'})
    write(mod / 'MEIOUandTaxes1' / 'src', {**script_files(), **{k: v for k, v in {**map_files(), **common_files()}.items() if k.startswith(('map/', 'history/', 'common/'))}})
    return mod, game


if __name__ == '__main__':
    print(*make(sys.argv[1]), sep='\n')
