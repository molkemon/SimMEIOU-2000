"""The code page: the map of the script, the words of the guide, functions told in formulas."""
import importlib.util
import json
from pathlib import Path

import pytest

import little
from simlab import codemap, explain, keyguide

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = {
    'keys.txt': ''.join(f'{k} : a{c}\n' for k, c in zip(('SF_Total', 'NO_Total', 'SF_Wealth', 'Class_Total', 'Tmp_0', 'Tmp_1', 'Rate', 'Free'), 'abcdefgh')),
    'vars.txt': '# keys\nSF_Total 4:2 4:3\nNO_Total\nSF_Wealth\nClass_Total\nTmp_0\nTmp_1\nRate\nFree\n',
    'common/scripted_effects/SYS-Demo.txt': '''# Counts everybody
# of a province
Count = {
	set_key = { lhs = Class_Total which = SF_Total }
	change_key = { lhs = Class_Total which = NO_Total }
	Grow = { class = SF rate = 0.5 }
	Grow = { class = NO }
}
Grow = {
	set_key = { lhs = Tmp_0 which = $class$_Total }
	multiply_key = { lhs = Tmp_0 value = 2 }
	[[rate] multiply_key = { lhs = Tmp_0 value = $rate$ } ]
	if = {
		limit = { check_key = { lhs = Tmp_0 value = 10 } }
		set_key = { lhs = Tmp_0 value = 10 }
	}
	change_key = { lhs = $class$_Total which = Tmp_0 }
	owner = { set_key = { lhs = Tmp_1 which = Rate } }
	set_key = { lhs = Tmp_1 which = owner }
	multiply_key = { lhs = $class$_Total which = Tmp_1 }
}
''',
    'common/scripted_triggers/SYS-Demo.txt': 'Is_Big = {\n\tNOT = { check_key = { lhs = SF_Total value = 5 } }\n\tis_city = yes\n}\n',
    'events/demo.txt': 'namespace = demo\ncountry_event = {\n\tid = demo.1\n\ttitle = demo_title\n\timmediate = { every_owned_province = { limit = { Is_Big = yes } Count = yes } set_key = { lhs = Class_Total value = 0 } }\n}\n',
    'localisation/demo_l_english.yml': '\ufeffl_english:\n demo_title:0 "A demo"\n x:0 "[This.GV_SF_Total] and [This.aa.GetValue], [This.SF_Total.GetValue] is a plain variable"\n #y:0 "[This.GV_SF_Total]"\n',
}


@pytest.fixture
def src(tmp_path):
    for name, text in SCRIPT.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8' if name.endswith('.yml') else 'latin-1')
    return tmp_path


def touched(d):
    return {(d['items'][i][0], d['keys'][k][0], op, s) for i, k, op, s, _ in d['touch']}


def test_map_follows_calls_arguments_and_places(src):
    d = codemap.build(src)
    t = touched(d)
    assert ('Count', 'Class_Total', '=', 'p') in t and ('demo.1', 'Class_Total', '=', 'c') in t
    assert ('Grow', 'SF_Total', '+', 'p') in t and ('Grow', 'NO_Total', '+', 'p') in t             # $class$ of both calls
    assert ('Grow', 'Rate', 'r', 'c') in t and ('Grow', 'Tmp_1', 'r', 'c') in t                    # in the owner, and `which = owner`
    names = [x[0] for x in d['items']]
    assert {(names[a], names[b]) for a, b, _ in d['calls']} == {('demo.1', 'Is_Big'), ('demo.1', 'Count'), ('Count', 'Grow')}
    assert d['args'][names.index('Grow')] == [{'class': 'SF', 'rate': '0.5'}, {'class': 'NO'}]
    assert d['items'][names.index('Count')][5] == 'Counts everybody of a province'
    assert d['keys'][0][3:] == ['4:2 4:3', 2] and d['titles'] == {names.index('demo.1'): 'demo_title'}
    assert d['version'] == codemap.VERSION and json.dumps(d)
    p = src / 'common/scripted_effects/SYS-Demo.txt'
    p.write_text(p.read_text().replace('# of a province', '# of one').replace('value = 2 }', 'value = 3 }'))
    new = codemap.build(src)
    assert {names[int(i)] for i in d['marks'] if d['marks'][i] != new['marks'][i]} == {'Grow'}              # a comment is no change


def test_doctor_finds_what_cannot_work(src):
    (src / 'events/bad.txt').write_text('namespace = bad\n' + 'country_event = { id = bad.1 immediate = { set_key = { lhs = Class_Totl value = 1 } country_event = { id = bad.99 } Conut = yes capital_scope = { random_list = { 10 = { set_key = { lhs = Free value = 1 } } } } Grow = { rate = 2 } } }\n', 'latin-1')
    d = codemap.build(src)
    names = [x[0] for x in d['items']]
    got = {(k, n): [names[b] for b in by] for k, n, _, by in d['checks']}
    assert got == {('key', 'Class_Totl'): ['bad.1'], ('event', 'bad.99'): ['bad.1'], ('function', 'Conut_x'): [], ('argument', 'class'): ['bad.1']} or {('key', 'Class_Totl'), ('event', 'bad.99'), ('argument', 'class')} <= set(got)
    assert ('bad.1', 'Free', '=', 'p') in touched(d)                                        # 10 = { } is a weight, not province 10


def test_doctor_knows_slips_of_the_pen(src):
    (src / 'common/scripted_effects/SYS-Slips.txt').write_text('''Slips = {
	change_key = { lhs = Class_Total which = SF_Total }
	change_key = { lhs = NO_Total which = SF_Total }
	change_key = { lhs = Class_Total which = SF_Total }
	if = { limit = { has_country_flag = known } set_country_flag = known }
	else_if = { limit = { has_country_flag = known } set_country_flag = other }
	else_if = { limit = { has_country_flag = knwn_here } }
	owner = { set_country_flag = known_here }
	[[x]] set_key = { lhs = Free value = 1 }
}
''', 'latin-1')
    (src / 'events/slip.txt').write_text('namespace = slip\ncountry_event = { id = slip.1 immediate = { Slips = yes } }\n', 'latin-1')
    got = {(k, w) for k, w, _, _ in codemap.build(src)['checks']}
    assert {('twice', '4: Class_Total += SF_Total'), ('branch', '6: the condition of an earlier branch once more'), ('owner', '8: owner'), ('flag', 'knwn_here (meant: known_here?)')} <= got
    assert any(k == 'syntax' and 'SYS-Slips.txt:9' in w for k, w in got) and not any('NO_Total' in w for _, w in got)


def test_doctor_compares_price_and_condition(src):
    (src / 'common/scripted_effects/SYS-Price.txt').write_text('Law1Raise = { add_mil_power = -25 }\nLaw2Raise = { Law_ManaCost = { adm_power=10 } }\nLaw_ManaCost = { add_adm_power = -$adm_power$ }\n', 'latin-1')
    (src / 'common/scripted_triggers/SYS-Price.txt').write_text('Law1CanRaise = { mil_power = 50 }\nLaw2CanRaise = { adm_power = 10 }\n', 'latin-1')
    d = codemap.build(src)
    assert [(w, d['items'][i][0]) for k, w, i, _ in d['checks'] if k == 'price'] == [('mil 50 25', 'Law1Raise')]


def test_brackets():
    good = 'country_event = {\n\tid = a.1 # } "\n\ttitle = "}"\n}\ncountry_event = {\n\tid = a.2\n}\n'
    assert codemap.syntax(good) == []
    assert codemap.syntax(good.replace('"}"\n}', '"}"\n')) == [(1, 'this block is not closed: the next event begins inside it, in line 5')]
    assert codemap.syntax(good + '}\n') == [(8, 'one } too many: everything of the file before it is closed')]
    assert codemap.syntax('A = {\n\tB = {\n}\n')[0][0] == 1 and codemap.syntax('A = { b = }')[0][1] == 'nothing behind the =' and 'quote' in codemap.syntax('a = "b\n')[0][1]


def told(src, name, args=None, kind='effect'):
    d = codemap.build(src)
    f = next(x[2] for x in d['items'] if x[0] == name)
    body, line = explain.body_of((src / d['files'][f]).read_text('latin-1'), name, kind)
    x = explain.Explain({k[0] for k in d['keys']}, {i[0]: i[1] for i in d['items']}, explain.toucher(d), None, args)
    return explain.sections(x, body, kind), line


def test_helpers_are_put_into_formulas(src):
    s, line = told(src, 'Grow', {'class': 'SF', 'rate': '0.5'})
    text = [t.strip() for t in explain.lines(s[0]['b'])]
    assert line == 8
    assert [t.split('  ', 1)[1].strip() for t in text] == ['(helper) Tmp_0 = SF_Total * 2 * 0.5', 'if Tmp_0 >= 10:', '(helper) Tmp_0 = 10', 'SF_Total += Tmp_0', 'SF_Total *= Rate of the owner']


def test_calls_and_conditions_in_words(src):
    s, _ = told(src, 'Count')
    assert [t.strip().split('  ', 1)[1] for t in explain.lines(s[0]['b'])] == ['Class_Total = SF_Total + NO_Total', 'Grow (class = SF, rate = 0.5)', 'Grow (class = NO)']
    s, _ = told(src, 'Is_Big', kind='trigger')
    assert explain.condition(s[0]['c']) == '(SF_Total < 5 and it is a city)'
    s, _ = told(src, 'demo.1', kind='event')
    assert 'For every province the country owns, if Is_Big:' in '\n'.join(explain.lines(s[0]['b']))


def test_nothing_is_left_out(src):
    (src / 'common/scripted_triggers/SYS-All.txt').write_text('''Many = {
	calc_true_if = { amount = 2 is_city = yes check_key = { lhs = Rate value = 1 } }
	num_of_owned_provinces_with = { value = 3 OR = { religion = orthodox SF_Is = yes } }
	some_new_thing = { a = { b = 1 } c = 2 }
}
''', 'latin-1')
    (src / 'common/scripted_effects/SYS-All.txt').write_text('''Dice = {
	random_list = {
		10 = { trigger = { is_city = yes } modifier = { factor = 2 is_sea = yes } add_prestige = 1 }
		20 = { }
	}
	ROOT = { set_key = { lhs = Free which = PREV } }
}
''', 'latin-1')
    s, _ = told(src, 'Many', kind='trigger')
    c = explain.condition(s[0]['c'])
    assert 'at least 2 of (it is a city; Rate >= 1)' in c and 'number of owned provinces >= 3 where (the religion is orthodox or' in c and '[some_new_thing = { a = { b = 1 } c = 2 }]' in c
    s, _ = told(src, 'Dice')
    t = '\n'.join(explain.lines(s[0]['b']))
    assert '10 parts of the chance, if it is a city, x 2 if it is sea' in t and '20 parts of the chance: nothing' in t
    x = explain.Explain({'Free', 'Tmp_0'}, {}, lambda n: ((), ()), None, {}, 'p', 'c')
    assert 'In the country the event runs in (ROOT)' in explain.lines(x.effect(codemap.parse('ROOT = { set_key = { lhs = Free value = 1 } }')[0])).__next__()


def test_the_words_calculate_like_the_script(src, tmp_path, capsys):
    """tools/explain_check.py: both sides with the same random numbers"""
    spec = importlib.util.spec_from_file_location('explain_check', ROOT / 'tools/explain_check.py')
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    (src / 'common/scripted_effects/SYS-Hard.txt').write_text('''Swap = {
	set_key = { lhs = Tmp_0 which = SF_Total }
	set_key = { lhs = Tmp_1 which = NO_Total }
	set_key = { lhs = SF_Total which = Tmp_1 }
	set_key = { lhs = NO_Total which = Tmp_0 }
}
Old = {
	if = {
		limit = { check_key = { lhs = SF_Total value = 1 } }
		set_key = { lhs = Rate value = 1 }
		else = { set_key = { lhs = Rate value = 2 } }
	}
}
Square = {
	set_key = { lhs = Rate value = 1 }
	subtract_key = { lhs = Rate which = SF_Total }
	multiply_key = { lhs = Rate which = Rate }
}
Late = {
	set_key = { lhs = Tmp_0 which = SF_Total }
	multiply_key = { lhs = Tmp_0 value = 3 }
	if = {
		limit = { check_key = { lhs = Tmp_0 value = 1 } }
		multiply_key = { lhs = Tmp_0 value = 0.5 }
		change_key = { lhs = Tmp_1 which = Tmp_0 }
		change_key = { lhs = SF_Wealth which = Tmp_1 }
	}
	else = { set_key = { lhs = Tmp_0 value = 0 } }
	change_key = { lhs = SF_Total which = Tmp_0 }
}
''', 'latin-1')
    out = tmp_path / 'map.json'
    out.write_text(json.dumps(codemap.build(src)))
    import sys
    old, sys.argv = sys.argv, ['x', str(src), str(out), '-n', '40']
    try:
        assert not check.main(), capsys.readouterr().out
    finally:
        sys.argv = old
    assert ' 0 differ' in capsys.readouterr().out


def test_guide_sorts_keys_by_pattern(tmp_path):
    (tmp_path / '_systems.json').write_text(json.dumps({'systems': [{'id': 'people', 'name': 'People', 'text': '', 'files': ['Demo']}], 'sets': {'class': {'SF': 'Peasants', 'NO': 'Nobles'}, 'n': '#'}}))
    (tmp_path / 'a.json').write_text(json.dumps({'classes': [{'id': 'class', 'name': 'Class', 'system': 'people', 'scope': 'province', 'text': '', 'fields': [
        {'key': '<class>_Total', 'name': '{class}: people', 'text': 'How many {class}.'}, {'key': 'Slot<n>', 'name': 'Slot {n}', 'text': 'x'}, {'key': 'Gone', 'name': 'x', 'text': 'x'}]}]}))
    g, bad = keyguide.sort(['SF_Total', 'NO_Total', 'Slot12', 'New_Key'], tmp_path)
    assert g['words'][0] == ['Peasants: people', 'How many Peasants.'] and g['words'][2][0] == 'Slot 12'
    assert g['classes'][0]['fields'][0]['keys'] == [[0, 'SF'], [1, 'NO']] and g['unsorted'] == [3]
    assert bad == ['a: class: Gone matches no key']
    assert keyguide.system_of(g)('common/scripted_effects/SYS-Demo.txt') == 'people' and keyguide.system_of(g)('x.txt') == 'other'


def test_the_guide_of_this_repository_is_sound():
    base, parts = keyguide.load()
    sets, systems, ids = base['sets'], {s['id'] for s in base['systems']}, {c['id'] for _, p in parts for c in p['classes']}
    for part, p in parts:
        for c in p['classes']:
            assert c['system'] in systems and c['scope'] in keyguide.SCOPES and all(x['to'] in ids and x['kind'] in keyguide.KINDS for x in c.get('links', ())), (part, c['id'])
            for f in c['fields']:
                assert f['name'] and f['text'] and f.get('role', 'state') in keyguide.ROLES, (part, f['key'])
                for pat in [f['key']] if isinstance(f['key'], str) else f['key']:
                    keyguide.names(pat, {k: keyguide.values(v) for k, v in {**sets, **p.get('sets', {}), **c.get('sets', {})}.items()})


def test_the_page_answers(make_lab, tmp_path):
    mod, game = little.make(tmp_path / 'little')
    c = make_lab(eu4=str(game)).local()
    ref = c.post('/folders', {'path': str(mod)})['id']
    c.run(ref, iters=1)                                     # reads the source
    d = c.read('/code', ref=ref)
    names = [x[0] for x in d['items']]
    assert 'Small_Harvest' in names and len(d['keys'][0]) == 9 and d['systems']
    x = c.read('/code/explain', ref=ref, name='Small_Harvest')
    assert x['item'] == names.index('Small_Harvest') and x['script'].startswith('Small_Harvest = {') and x['sections']
    assert c.read('/code/explain', 404, ref=ref, name='Nothing')['error']
    c.read('/code/explain', 422, ref=ref, name='Small_Harvest', args='a=<b>')
