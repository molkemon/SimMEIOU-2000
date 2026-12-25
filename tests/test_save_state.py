"""tools/save_state.py on a made-up save."""
import json, subprocess, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAVE = """EU4txt
flags={ G=1356.12.31 }
saved_event_target={ province=2 name=here }
provinces={
-1={ flags={ f=1356.12.31 } variables={ abc=1.500 zero=0.000 } owner=AAA controller=REB institutions={ 100.000 0.250 } cores={ AAA BBB } culture=x religion=y trade_goods=fish base_tax=3.000 local_autonomy=12.300
 buildings={ fort_14th=yes } modifier={ modifier=m date=-1.1.1 permanent=yes } }
-2={ trade_goods=grain }
}
countries={
AAA={ government_rank=2 institutions={ 1 0 } history={ 1300.1.1={ monarch={ id={ id=7 type=48 } name=A DIP=1 ADM=2 MIL=3 personalities={ just_personality=yes } } } 1350.1.1={ monarch={ id={ id=9 type=48 } name=B DIP=4 ADM=5 MIL=6 } } }
 capital=1 technology={ adm_tech=5 dip_tech=6 mil_tech=7 } faction={ influence=28.000 type=F } stability=-1.000 legitimacy=99.800 owned_provinces={ 1 } neighbours={ BBB } monarch={ id=7 type=48 }
 government={ government=monarchy reform_stack={ reforms={ basic one } } } num_subunits_type_and_cat={ transport={ normal=3 } } ai={ personality=ai_militarist }
 active_relations={ BBB={ attitude=attitude_threatened } CCC={ attitude=attitude_threatened } } }
BBB={ government_rank=1 }
}
"""


def test_save_state(tmp_path):
    with zipfile.ZipFile(tmp_path / 'g.eu4', 'w') as z: z.writestr('gamestate', SAVE)
    subprocess.run([sys.executable, ROOT / 'tools' / 'save_state.py', tmp_path / 'g.eu4', tmp_path / 'g'], check=True, capture_output=True)
    r = json.loads((tmp_path / 'g.rolls.json').read_text(encoding='utf-8'))
    assert r['rulers'] == {'AAA': {'adm': 2, 'dip': 1, 'mil': 3, 'personalities': ['just_personality']}}        # the present one, not the last of the history
    assert r['ai'] == {'AAA': 'ai_militarist'} and r['threatened'] == ['AAA']
    lines = [x.split('\t') for x in (tmp_path / 'g.state').read_text(encoding='cp1252').splitlines()]
    for x in (['gflag', 'G'], ['target', 'here', '2'], ['var', '1', 'abc', '1500'], ['flag', '1', 'f'], ['mod', '1', 'm', '0', '1'], ['prov', '1', 'controller', 'REB'], ['prov', '2', 'trade_goods', 'grain'],
              ['prov', '1', 'local_autonomy', '12300'], ['cores', '1', 'AAA', 'BBB'], ['inst', '1', '100000', '250'], ['building', '1', 'fort_14th'], ['own', 'AAA', '1'], ['ctry', 'AAA', 'stability', '-1000'],
              ['ctry', 'AAA', 'mil_tech', '7000'], ['ctry', 'AAA', 'transport', '3000'], ['reforms', 'AAA', 'basic', 'one'], ['embraced', 'AAA', '1', '0'], ['faction', 'AAA', 'F', '28000']):
        assert x in lines
    assert not any(x[:3] == ['var', '1', 'zero'] or 'BBB' in x[1:2] for x in lines)


def test_legitimacy_within_a_simulation(tmp_path):
    for flag, emperor, want in (('G', 'AAA', '99800'), ('POP_Sim', 'AAA', '50000'), ('POP_Sim', 'BBB', '99800')):
        text = SAVE.replace('flags={ G=1356.12.31 }', 'flags={ %s=1356.12.31 }' % flag, 1).replace('provinces={', 'celestial_empire={ emperor=%s imperial_influence=10.000 }\nprovinces={' % emperor, 1)
        with zipfile.ZipFile(tmp_path / 'g.eu4', 'w') as z: z.writestr('gamestate', text)
        subprocess.run([sys.executable, ROOT / 'tools' / 'save_state.py', tmp_path / 'g.eu4', tmp_path / 'g'], check=True, capture_output=True)
        assert 'ctry\tAAA\tlegitimacy\t' + want in (tmp_path / 'g.state').read_text(encoding='cp1252').splitlines()


def test_separatism_of_a_ceded_province(tmp_path):
    for before, want in (('AAA', True), ('BBB', False)):
        with zipfile.ZipFile(tmp_path / 'g.eu4', 'w') as z: z.writestr('gamestate', SAVE.replace('owner=AAA ', 'owner=AAA previous_controller=%s ' % before, 1))
        subprocess.run([sys.executable, ROOT / 'tools' / 'save_state.py', tmp_path / 'g.eu4', tmp_path / 'g'], check=True, capture_output=True)
        assert ('prov\t1\tnationalism\t0' in (tmp_path / 'g.state').read_text(encoding='cp1252').splitlines()) == want
