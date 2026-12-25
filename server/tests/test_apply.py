"""Changed numbers back into MEIOU's files: exact bytes, constants.txt, numbers found again, conflicts, all or nothing, undo, links, and who may."""
import contextlib, io, json, os, re, shutil, subprocess, sys, time, zipfile
from decimal import Decimal
from pathlib import Path

import pytest

import little
from conftest import ADD, MUL, git
from simlab import apply, exports, plugins
from simlab.config import OFFICIAL_OWNER as O, Config, default_engine
from simlab.errors import Fail

ENGINE = Path(os.environ.get('SIMLAB_TEST_ENGINE') or (default_engine()[0] if len(default_engine()) == 1 else '/none'))

PDX = plugins.tool(Config().tools, 'pdxlit', 'literals')
GROWTH, INFRA, SETUP = 'common/scripted_effects/SYS-Growth.txt', 'common/scripted_effects/SYS-Infra.txt', 'events/00-Province_Setup.txt'
SCRIPT = {
    'constants.txt': '# numbers with a name\nGrowth_Neutral : 0.85\t\t\t# below: hunger\nGrowth_Speed : 0.01   # twice in the script\nGrowth_Lone: 3\nGrowth_Speed_AI : 0.01\n# no end of line behind the last\nInfra_Share : 0.20\t# caf\xe9',
    GROWTH: 'Growth_Main = {\n\tif = {\n\t\tlimit = { check_key = { lhs = Fill value = 0.825 } } # `Growth_Neutral~value`\n\t\tsubtract_key = { lhs = Fill value = 0.825 }   # K\xf6nig `Growth_Neutral~value`\n\t}\n'
            '\tmultiply_key = { lhs = Rate value = 0.01 } # `Growth_Speed~value`\n\tchange_key = { lhs = Rate value = 1.5 }\t\n\tchange_key = { lhs = Rate value = 1.5 }\n\tif = {\n\t\tchange_key = { lhs = Rate value = 1.5 }\n\t}\n}\n'
            'Growth_Other = {\n\tdivide_key = { lhs = Rate value = 0.008 }\n\tset_key = { lhs = A value = 2.0 } # `Growth_Lone~value`\n}\n',
    INFRA: 'Infra_Main = {\n\tmultiply_key = { lhs = Money value = 0.20 } # `Infra_Share~value`\n\tmultiply_key = { lhs = Speed value = 0.01 } # `Growth_Speed~value`\n\tset_key = { lhs = X value = 7 }}',
    'missions/AI.txt': 'ai = {\n\tset_key = { lhs = Y value = 0.01 } # `Growth_Speed~value`\n}\n',
    SETUP: 'namespace = distance_calc\ncountry_event = {\n\tid = distance_calc.1\n\timmediate = {\n\t\t1 = { set_key = { lhs = Land_AvgTemp value = 5.934 } }\n\t}\n}\n',
}
NEUTRAL, SPEED, LONE = ((GROWTH, 0), (GROWTH, 1)), (GROWTH, 2), (GROWTH, 7)
# what MEIOU's constants.py does, written down again (its own file is not ours to copy): one line, the last pair of backticks, NAME~parameter
CONSTANTS_PY = r'''
import glob, os, re
const = {}
for line in open('constants.txt', encoding='latin-1'):
    line = line.split('#')[0]
    if line.strip():
        key, val = [t.strip() for t in line.split(':')]
        const[key] = val
def change(m):
    out = m.group(0)
    for item in m.group(1).split('~~'):
        name, param = item.split('~')[:2]
        out = re.sub(param + r'\s*=\s*\+?-?[0-9]*\.?[0-9]*', param + ' = ' + const[name], out)
    return out
for path in glob.glob(os.path.join('*', '**', '*.txt'), recursive=True):
    old = open(path, encoding='latin-1', newline='').read()
    new = re.sub('{.+#.*`(.+)`', change, old)
    if new != old:
        print(path)
        open(path, 'w', encoding='latin-1', newline='').write(new)
'''


class Files:
    """a target or source in memory"""

    def __init__(self, files, local=False):
        self.files, self.local = {k: v if isinstance(v, bytes) else v.encode('latin-1') for k, v in files.items()}, local

    def read(self, file):
        return self.files.get(file)
    peek = read

    def scripts(self):
        return [f for f in self.files if '/' in f]


def edits(files, *want):
    """want = (file, n-th number of the file, new value, factor)"""
    out = []
    for file, n, value, *factor in want:
        text = files.files[file].decode('latin-1')
        l = PDX.literals(text, file)[n]
        old = re.match(r'[-+\d.]+', text[l.pos:])[0]
        out.append({'id': f'{file}#{n}', 'file': file, 'pos': l.pos, 'text': old, 'value': value, 'by': 'knob', 'exact': Decimal(value), 'factor': Decimal(factor[0]) if factor else None})
    return out


def planned(want, target=None, choices=None, defaults=None, simulated=lambda f, p: not f.startswith('missions/')):
    source = Files(SCRIPT)
    target = Files(SCRIPT if target is None else target, True)
    return apply.plan(edits(source, *want), source, target, PDX, simulated, choices, defaults)


def folder(tmp, files=SCRIPT, name='mod'):
    root = tmp / name / 'MEIOUandTaxes1' / 'src'
    for f, t in {'keys.txt': 'A : aaa\n', **files}.items():
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        (root / f).write_bytes(t if isinstance(t, bytes) else t.encode('latin-1'))
    (root / 'events').mkdir(exist_ok=True)
    return root


def everything(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob('*')) if p.is_file() and '.git' not in p.parts}


def constants_py(root):
    """files that MEIOU's rule changes now"""
    return subprocess.run([sys.executable, '-W', 'ignore', '-c', CONSTANTS_PY], cwd=root, capture_output=True, text=True, check=True).stdout.split()


# ------------------------------------------------------------------------------------------------ numbers and bytes
def test_the_tag_rule_is_the_one_of_meiou():
    def slow(text):
        out = []
        for m in re.finditer('{.+#.*`(.+)`', text):
            for item in m[1].split('~~'):
                p = item.split('~')
                if len(p) > 1 and p[1]:
                    out += [(p[0], m.start() + n.start(1), n[1]) for n in re.finditer(re.escape(p[1]) + r'\s*=\s*(\+?-?[0-9]*\.?[0-9]*)', m[0]) if apply.number(n[1]) is not None]
        return out
    lines = ['a = { x = 1 } # `A~x`', 'a = { x = 1 y = -2.5 } # `A~x~~B~y`', 'a = { x = 1 } # `A~x` `B~x`', '# a = { x = 1 } `A~x`', '{ x = 1 `A~x`', 'a = { x = 1 # ``', 'x = 1 # `A~x`', 'a = { x = 1 } # `A~x` ## b `',
             'a = { x = 1 } # `A~x`  y', 'a = { x = $v$ } # `A~x`', 'a = { max = 3 x = 1 } # x = 4 `A~x`', '{#`A~x`', '{ #`A~x`', 'a = { x = 1 } # #`A~x`#', 'a = { x = +1 } # `~x`', 'a = { x = 1 } # `A`', 'a { b { x = .5 } } # `A~x``']
    for text in [*lines, '\n'.join(lines), '\r\n'.join(lines) + '\r\n']:
        assert apply.tags(text) == slow(text), text
    assert len(apply.tags('\n'.join(lines))) > 7
    assert apply.tags(('{#`' * 3000 + '\n') * 200) == []                # no search that takes ages


def test_constants_are_read_like_meiou_reads_them():
    text = 'A : 1 # x : y\n#B : 2\n  C:-0.5\r\nA:  3\t#\nbroken\nD : 1 : 2\nE : \n'
    got = apply.constants(text)
    assert {k: [v for _, v in x] for k, x in got.items()} == {'A': ['1', '3'], 'C': ['-0.5']}
    assert all(text[p:p + len(v)] == v for x in got.values() for p, v in x)


@pytest.mark.parametrize('kind', ['lf', 'crlf', 'bom', 'no last newline', 'mixed'])
def test_nothing_but_the_numbers_changes(kind):
    change = {'lf': lambda b: b, 'crlf': lambda b: b.replace(b'\n', b'\r\n'), 'bom': lambda b: b'\xef\xbb\xbf' + b, 'no last newline': lambda b: b.rstrip(b'\n'),
              'mixed': lambda b: b.replace(b'\n', b'\r\n', 3) + b'\t \n\n'}[kind]
    here = {f: change(t.encode('latin-1')) for f, t in SCRIPT.items()}
    out = planned([(*n, '0.9') for n in NEUTRAL] + [(*SPEED, '0.125'), (INFRA, 1, '0.125'), (GROWTH, 6, '-0.25'), (INFRA, 2, '1000')], here, {'constant_differs': 'both'})
    assert not out.open and set(out.new) == {GROWTH, INFRA, 'missions/AI.txt', 'constants.txt'}
    want = {'constants.txt': [(b'0.85', b'0.9'), (b'Speed : 0.01', b'Speed : 0.125')], GROWTH: [(b'0.825', b'0.9'), (b'0.01', b'0.125'), (b'0.008', b'-0.25')], INFRA: [(b'0.01', b'0.125'), (b'= 7', b'= 1000')], 'missions/AI.txt': [(b'0.01', b'0.125')]}
    for file, (old, new) in out.new.items():
        expected = here[file]
        assert old == expected
        for a, b in want[file]:
            expected = expected.replace(a, b)
        assert new == expected, file


# ------------------------------------------------------------------------------------------------ constants.txt
def test_both_homes_of_a_constant(tmp_path):
    out = planned([(*SPEED, '0.02'), (INFRA, 1, '0.02'), (INFRA, 0, '0.25')])
    assert out.conflicts == [] and {f: len(w) for f, w in out.writes.items()} == {GROWTH: 1, INFRA: 2, 'missions/AI.txt': 1, 'constants.txt': 2}
    root = folder(tmp_path, {**SCRIPT, GROWTH: SCRIPT[GROWTH].replace('0.825', '0.85').replace('2.0', '3')})
    source = Files(everything(root))
    assert constants_py(root) == []
    target = apply.Folder(tmp_path / 'mod', tmp_path / 'data')
    p = apply.plan(edits(source, (*SPEED, '0.02'), (INFRA, 1, '0.02'), (*NEUTRAL[0], '0.9'), (*NEUTRAL[1], '0.9'), (*LONE, '4')), source, target, PDX, lambda f, x: True, {'constant_partial': 'all'})
    save(apply.Saves(tmp_path / 'data'), target, p)
    book = (root / 'constants.txt').read_bytes()
    assert b'Growth_Neutral : 0.9\t\t\t# below' in book and b'Growth_Speed : 0.02   #' in book and b'Growth_Speed_AI : 0.01\n' in book
    assert constants_py(root) == []                         # the next run of MEIOU's script finds nothing to do


def test_script_and_constants_disagree_already():
    want = [(*n, '0.9') for n in NEUTRAL]
    out = planned(want)
    c, = out.conflicts
    assert c['kind'] == 'constant_differs' and c['choice'] is None and c['constant'] == '0.85' and '0.825' in c['text'] and not out.new
    out = planned(want, choices={'constant:Growth_Neutral': 'both'})
    assert set(out.new) == {GROWTH, 'constants.txt'}
    out = planned(want, choices={'constant_differs': 'script'})
    assert set(out.new) == {GROWTH} and any('takes your change back' in w for w in out.warnings)
    out = planned(want, choices={'constant_differs': 'skip'})
    assert not out.new and not out.open
    out = planned([(*n, '0.85') for n in NEUTRAL])              # this ends the disagreement
    assert not out.conflicts and set(out.new) == {GROWTH}
    out = planned([(GROWTH, 6, '0.5')])                         # another number: said, not asked
    assert not out.conflicts and 'Growth_Neutral' in out.warnings[0] and 'constants.py' in out.warnings[0]


def test_a_part_of_a_constant():
    out = planned([(*SPEED, '0.02')])
    c, = out.conflicts
    assert c['kind'] == 'constant_partial' and c['choice'] is None and len(c['places']) == 3
    assert set(planned([(*SPEED, '0.02')], choices={'constant_partial': 'all'}).new) == {GROWTH, INFRA, 'missions/AI.txt', 'constants.txt'}
    assert set(planned([(*SPEED, '0.02')], choices={'constant_partial': 'script'}).new) == {GROWTH}
    out = planned([(*SPEED, '0.02')], simulated=lambda f, p: f == GROWTH)       # the simulation never reads the others: they follow
    assert not out.conflicts and set(out.new) == {GROWTH, INFRA, 'missions/AI.txt', 'constants.txt'}
    out = planned([(*SPEED, '0.02'), (INFRA, 1, '0.03')])
    assert out.conflicts[0]['kind'] == 'constant_values' and [o['id'] for o in out.conflicts[0]['options']] == ['all:0.02', 'all:0.03', 'script', 'skip']
    out = planned([(*SPEED, '0.02'), (INFRA, 1, '0.03')], choices={'constant:Growth_Speed': 'all:0.03'})
    assert {b for w in out.writes.values() for _, b, _ in w.values()} == {'0.03'} and 'constants.txt' in out.new


def test_missing_constants():
    out = planned([(*LONE, '4')], {**SCRIPT, 'constants.txt': '# empty\n'})
    assert set(out.new) == {GROWTH} and 'has no Growth_Lone' in out.warnings[0]
    assert set(planned([(*LONE, '4')], {k: v for k, v in SCRIPT.items() if k != 'constants.txt'}).new) == {GROWTH}


# ------------------------------------------------------------------------------------------------ found again, or asked
def test_numbers_that_moved_with_their_lines():
    here = {**SCRIPT, GROWTH: '# new\n\nBefore = {\n\tdivide_key = { lhs = Rate value = 0.008 }\n}\n' + SCRIPT[GROWTH].replace('\t\t\t', '    ').replace('multiply_key = { lhs = Rate', 'multiply_key  =  {  lhs = Rate')}
    out = planned([(GROWTH, 6, '0.5')], here)
    assert not out.conflicts
    assert out.new[GROWTH][1].decode('latin-1') == here[GROWTH].replace('Other = {\n\tdivide_key = { lhs = Rate value = 0.008', 'Other = {\n\tdivide_key = { lhs = Rate value = 0.5')


def test_equal_statements_are_never_guessed():
    """`change_key = { lhs = Rate value = 1.5 }` stands there several times: with one more of them nobody knows which is which"""
    here = {**SCRIPT, GROWTH: SCRIPT[GROWTH].replace('\tif = {\n\t\tlimit', '\tchange_key = { lhs = Rate value = 1.5 }\n\tif = {\n\t\tlimit')}
    want = [(GROWTH, 4, '9')]
    out = planned(want, here)
    c, = out.conflicts
    assert c['kind'] == 'moved' and [o['id'] for o in c['options']] == ['at:0', 'at:1', 'at:2', 'skip'] and 'line 2' in c['options'][0]['label'] and not out.new
    new = planned(want, here, {c['id']: 'at:2'}).new[GROWTH][1].decode('latin-1').splitlines()
    assert [n for n, x in enumerate(new, 1) if 'value = 9 }' in x] == [9]
    assert planned(want, here, {'moved': 'at:2'}).open                      # a place is chosen for one number only
    out = planned(want, here, {'moved': 'skip'})
    assert not out.open and not out.new
    # as many of them as before, but another order around them
    tagged = '\tmultiply_key = { lhs = Rate value = 0.01 } # `Growth_Speed~value`\n'
    swapped = SCRIPT[GROWTH].replace(tagged, '').replace('1.5 }\n\tif', '1.5 }\n' + tagged + '\tif')
    assert planned(want, {**SCRIPT, GROWTH: swapped}).conflicts[0]['kind'] == 'moved'
    with pytest.raises(Fail, match='same place'):
        planned([(GROWTH, 3, '8'), (GROWTH, 4, '9')], here, {f'moved:{GROWTH}#3': 'at:1', f'moved:{GROWTH}#4': 'at:1'})


def test_another_value_in_the_folder():
    here = {**SCRIPT, GROWTH: SCRIPT[GROWTH].replace('0.008', '0.009')}
    want = [(GROWTH, 6, '0.016', '2')]
    c, = planned(want, here).conflicts
    assert c['kind'] == 'value' and (c['was'], c['ours'], c['theirs']) == ('0.008', '0.016', '0.009') and [o['id'] for o in c['options']] == ['ours', 'scaled', 'theirs']
    for choice, new in (('ours', '0.016'), ('scaled', '0.018')):
        assert planned(want, here, {'value': choice}).new[GROWTH][1].decode('latin-1') == here[GROWTH].replace('0.009', new)
    out = planned(want, here, {'value': 'theirs'})
    assert not out.new and not out.open
    out = planned(want, {**SCRIPT, GROWTH: SCRIPT[GROWTH].replace('0.008', '0.0160')})
    assert not out.conflicts and not out.new and out.already == 1               # there already


def test_gone():
    want = [(GROWTH, 6, '1')]
    out = planned(want, {k: v for k, v in SCRIPT.items() if k != GROWTH})
    assert [(c['kind'], [o['id'] for o in c['options']]) for c in out.conflicts] == [('missing', ['skip'])] and out.open


def test_generated_files_and_merges():
    out = planned([(SETUP, 0, '6'), (INFRA, 2, '8')])
    c, = out.conflicts
    assert c['kind'] == 'generated' and c['by'] == 'provsize.py' and c['choice'] is None and set(out.new) == {INFRA}
    out = planned([(SETUP, 0, '6')], choices={'generated': 'write'})
    assert set(out.new) == {SETUP} and any('provsize.py' in w for w in out.warnings)
    assert apply.generated('common/scripted_effects/x.txt', b'# generated by my_tool.py, do not edit\n')['by'] == 'my_tool.py' and apply.generated(GROWTH, SCRIPT[GROWTH].encode('latin-1')) is None
    assert apply.generated('common/scripted_triggers/SYS-RightsSteps.txt', b'')['source'].startswith('RightsRaise.csv')
    with pytest.raises(Fail, match='merge'):
        planned([(INFRA, 2, '8')], {**SCRIPT, INFRA: '<<<<<<< HEAD\n' + SCRIPT[INFRA]})


def test_a_patch_applies_and_leaves_nothing_for_constants_py(tmp_path):
    root = folder(tmp_path, {**SCRIPT, INFRA: SCRIPT[INFRA].replace('\n', '\r\n'), GROWTH: SCRIPT[GROWTH].replace('2.0', '3')})
    mod = tmp_path / 'mod'
    git(mod, 'init', '-q')
    git(mod, 'config', 'core.autocrlf', 'false')
    git(mod, 'add', '-A')
    git(mod, 'commit', '-qm', 'x')
    src = Files(everything(root))
    out = apply.plan(edits(src, *((*n, '0.9') for n in NEUTRAL), (*SPEED, '0.02'), (INFRA, 0, '0.3')), src, src, PDX, lambda f, p: True, {}, apply.AS_IN_RUN)
    assert not out.open and out.warnings
    (tmp_path / 'p').write_bytes(b'# a note\n' + exports.patch(out.new))
    git(mod, 'apply', '--whitespace=nowarn', str(tmp_path / 'p'))
    now = everything(root)
    assert all(now[f] == new for f, (_, new) in out.new.items()) and b'\r\n' in now[INFRA]
    assert constants_py(root) == []


# ------------------------------------------------------------------------------------------------ writing
def ready(tmp_path, want=((INFRA, 2, '8'), (GROWTH, 6, '0.5'))):
    root = folder(tmp_path)
    target = apply.Folder(tmp_path / 'mod', tmp_path / 'data')
    out = apply.plan(edits(Files(SCRIPT), *want), Files(SCRIPT), target, PDX, lambda f, p: True)
    return root, target, out, apply.Saves(tmp_path / 'data')


def save(s, target, out):
    return s.write(target, out.new, {f: len(w) for f, w in out.writes.items()}, run=None, name='x')


def test_write_and_undo(tmp_path):
    root, target, out, s = ready(tmp_path)
    before = everything(root)
    if os.name != 'nt':
        (root / INFRA).chmod(0o640)
    info = save(s, target, out)
    after = everything(root)
    assert {f for f in after if after[f] != before.get(f)} == {INFRA, GROWTH} and set(after) == set(before)
    assert os.name == 'nt' or (root / INFRA).stat().st_mode & 0o777 == 0o640
    assert s.view(info)['can_undo'] and [x['id'] for x in s.list()] == [info['id']]
    (root / GROWTH).write_bytes(after[GROWTH] + b'# mine\n')
    assert not s.view(info)['can_undo']
    with pytest.raises(Fail, match='changed since then') as e:
        s.undo(info['id'])
    assert GROWTH in e.value.error and everything(root)[INFRA] == after[INFRA]          # nothing was undone
    (root / GROWTH).write_bytes(after[GROWTH])
    assert s.undo(info['id'])['state'] == 'undone' and everything(root) == before
    with pytest.raises(Fail, match='already'):
        s.undo(info['id'])
    for bad in ('', None, '../../x', 'f' * 16):
        with pytest.raises(Fail, match='unknown'):
            s.undo(bad)


@pytest.mark.parametrize('when', ['first', 'second', 'disk full'])
def test_all_or_nothing(tmp_path, monkeypatch, when):
    root, target, out, s = ready(tmp_path)
    before, real, put, calls = everything(root), apply.replace, apply.put, []

    def broken(a, b):
        if str(b).endswith('.txt'):
            calls.append(b)
            if len(calls) == (1 if when == 'first' else 2):
                raise PermissionError(13, 'in use')
        return real(a, b)

    def full(p, data):
        if 'Infra' in p.name:
            raise OSError(28, 'No space left')
        put(p, data)
    if when == 'disk full':
        monkeypatch.setattr(apply, 'put', full)
    else:
        monkeypatch.setattr(apply, 'replace', broken)
    with pytest.raises(Fail) as e:
        save(s, target, out)
    assert e.value.status == 409 and everything(root) == before and s.list() == []


CRASH = """
import os, sys
sys.path[:0] = [%r, %r]
import test_apply as t
from pathlib import Path
from simlab import apply
root, target, out, s = t.ready(Path(sys.argv[1]))
calls, at = [0], int(sys.argv[3])
def dying(real):
    def f(*a):
        calls[0] += 1
        if calls[0] == at:
            os._exit(9)
        return real(*a)
    return f
if sys.argv[2] == 'undo':
    id = t.save(s, target, out)['id']
apply.replace, apply.put, apply.settle = dying(apply.replace), dying(apply.put), dying(apply.settle)
s.undo(id) if sys.argv[2] == 'undo' else t.save(s, target, out)
"""


@pytest.mark.parametrize('what', ['save', 'undo'])
def test_a_crash_at_any_moment_is_taken_back(tmp_path, what):
    """the program ends at the first, second, third ... step of writing: the next start finds the old files, or all the new ones"""
    code = CRASH % (str(Path(apply.__file__).parents[1]), str(Path(__file__).parent))
    seen, at = set(), 0
    while True:
        at += 1
        here = tmp_path / str(at)
        here.mkdir()
        p = subprocess.run([sys.executable, '-W', 'ignore', '-c', code, str(here), what, str(at)], capture_output=True, text=True, timeout=60)
        assert p.returncode in (0, 9), p.stderr
        if p.returncode == 0:
            break
        root = here / 'mod/MEIOUandTaxes1/src'
        torn = everything(root)
        s = apply.Saves(here / 'data')
        states = [x['state'] for x in s.list()]
        files, old = everything(root), folder(here, name='old')
        whole = everything(old), {**everything(old), INFRA: SCRIPT[INFRA].replace('7', '8').encode('latin-1'), GROWTH: files[GROWTH]}
        assert files in whole and states in ([], ['saved'], ['undone']) and (files == whole[0] or b'0.5 ' in files[GROWTH]), (at, states)
        assert files == whole[0] or states == ['saved'], (at, states)
        seen.add((torn == files, *states))
    assert at > 8 and {x[0] for x in seen} == {True, False}


def test_work_after_a_crash_is_left_alone(tmp_path):
    root, target, out, s = ready(tmp_path)
    info = save(s, target, out)
    s.note(info, state='writing')                                # as if it had ended just before the last note
    (root / GROWTH).write_bytes(b'my own work')
    after = everything(root)
    again = apply.Saves(tmp_path / 'data')
    assert [x['state'] for x in again.list()] == ['interrupted'] and everything(root) == after
    with pytest.raises(Fail, match='changed since then'):
        again.undo(info['id'])
    assert everything(root) == after


def test_a_disk_that_fills_up_while_it_is_taken_back(tmp_path, monkeypatch):
    root, target, out, s = ready(tmp_path)
    before, real, put, n = everything(root), apply.replace, apply.put, []

    def broken(a, b):
        if str(b).endswith('.txt'):
            n.append(b)
            if len(n) == 2:
                raise PermissionError(13, 'in use')
        return real(a, b)

    def full(p, data):
        if n and p.name.endswith('.tmp') and 'info' not in p.name:
            raise OSError(28, 'No space left')
        put(p, data)
    with monkeypatch.context() as m:
        m.setattr(apply, 'replace', broken), m.setattr(apply, 'put', full)
        with pytest.raises(Fail, match='only some of the files') as e:
            save(s, target, out)
        assert 'undo save' in e.value.hint
    (info,), now = s.list(), everything(root)
    assert info['state'] == 'interrupted' and now != before and set(now) == set(before) and s.view(info)['can_undo']
    assert s.undo(info['id'])['state'] == 'undone' and everything(root) == before


@pytest.mark.parametrize('step', ['backup', 'last note'])
def test_no_room_for_the_backup(tmp_path, monkeypatch, step):
    root, target, out, s = ready(tmp_path)
    before, real, notes = everything(root), apply.put, []

    def full(p, data):
        notes.append(p.name) if p.name == 'info.json.tmp' else None
        if p.parent.parent.name == 'saves' and (step == 'backup' and p.name == '1' or len(notes) == 2):
            raise OSError(28, 'No space left')
        real(p, data)
    monkeypatch.setattr(apply, 'put', full)
    with pytest.raises(Fail, match='No space left') as e:
        save(s, target, out)
    assert e.value.status == 507 and everything(root) == before and s.list() == [] and list((tmp_path / 'data/saves').iterdir()) == []


# ---- sources made to do harm
def test_marks_that_never_end():
    """these lines are read by the server itself: one of 5,000 characters held all of its threads for two seconds, a file of them for hours"""
    begun = time.time()
    for line in ('{ ' + ' ' * 1900 + ' # `' + '~~'.join(['N~ '] * 20) + '`\n', '{ ' + 'a ' * 900 + '# `' + '~~'.join(['N~a'] * 20) + '`\n', '{ ' + ' ' * 90000 + ' # `N~ `\n', '{#`' * 3000 + '\n'):
        with contextlib.suppress(Fail):
            apply.tags(line * 2000)
    assert time.time() - begun < 20
    begun = time.time()
    apply.Index(PDX, ('A = {\n x = 1\n}\n' + '{a#`' * 5000 + '\n').encode(), 'f')
    assert time.time() - begun < 5


def test_only_numbers_and_only_script():
    ok = b'a = 1.5 }'
    assert apply.rewrite(ok, [(4, '1.5', '-2')]) == b'a = -2 }'
    for new in ('2 }\nb = { c = 1', '2 # x', '1e5', '', ' 2', '2\n', 'yes', '\u0662', '1.2.3', '9' * 61):
        with pytest.raises(Fail):
            apply.rewrite(ok, [(4, '1.5', new)])
    for data, pos, old in ((b'x1.5 ', 1, '1.5'), (b'11.5', 1, '1.5'), (b'1.55', 0, '1.5'), (b'a = b', 4, 'b')):
        with pytest.raises(Fail):
            apply.rewrite(data, [(pos, old, '2')])
    fine, bad = ('constants.txt', 'events/a b.txt', 'common/x/00-y.TXT'), ('keys.txt', 'constants.py', 'events/a.py', '.git/hooks/x.txt', 'common/.x.txt', 'common/a.txt.exe', 'common/a.lua', '/etc/a.txt', 'a.txt')
    assert all(apply.WRITABLE.match(f) for f in fine) and not any(apply.WRITABLE.match(f) for f in bad)
    files = Files({'common/x.lua': 'A = {\n\tb = 2\n}\n'})
    e = [{'id': 'x', 'file': 'common/x.lua', 'pos': 11, 'text': '2', 'value': '3', 'by': 'k', 'exact': Decimal(3), 'factor': None}]
    with pytest.raises(Fail, match='no script file'):
        apply.plan(e, files, files, PDX, lambda f, p: True)


def test_too_much_together(monkeypatch):
    monkeypatch.setattr(apply, 'MOST_TOGETHER', 600)
    with pytest.raises(Fail, match='too large together'):
        planned([(INFRA, 2, '8'), (GROWTH, 6, '0.5')])


def test_changed_meanwhile_and_protected(tmp_path):
    root, target, out, s = ready(tmp_path)
    (root / INFRA).write_bytes(b'other')
    before = everything(root)
    with pytest.raises(Fail, match='changed meanwhile'):
        save(s, target, out)
    assert everything(root) == before and s.list() == []
    if os.name != 'nt' and os.getuid():
        root, target, out, s = ready(tmp_path / 'b')
        (root / INFRA).chmod(0o444)
        with pytest.raises(Fail, match='write-protected'):
            save(s, target, out)
        assert everything(root)[GROWTH] == SCRIPT[GROWTH].encode('latin-1')


@pytest.mark.skipif(os.name == 'nt', reason='links need rights there')
def test_links_and_paths_that_leave(tmp_path):
    root, outside = folder(tmp_path), folder(tmp_path, name='outside')

    def look():
        apply.plan(edits(Files(SCRIPT), (INFRA, 2, '8')), Files(SCRIPT), apply.Folder(tmp_path / 'mod', tmp_path / 'data'), PDX, lambda f, p: True)
    look()
    (root / INFRA).unlink()
    (root / INFRA).symlink_to(outside / INFRA)
    with pytest.raises(Fail, match='is a link'):
        look()
    shutil.rmtree(root / 'common')
    (root / 'common').symlink_to(outside / 'common')
    with pytest.raises(Fail, match='is a link'):
        look()
    t = apply.Folder(tmp_path / 'mod', tmp_path / 'data')
    for bad in ('../x.txt', '/etc/passwd', 'a/../../x', 'common//x', '.git/config', 'a\\b'):
        with pytest.raises(Fail):
            t.place(bad)
    (tmp_path / 'link').mkdir()
    (tmp_path / 'link' / 'src').symlink_to(outside)
    with pytest.raises(Fail, match='no MEIOU src'):
        apply.Folder(tmp_path / 'link', tmp_path / 'data')
    with pytest.raises(Fail, match='belongs to SimMEIOU'):
        apply.Folder(outside, tmp_path)
    # swapped for a link between preview and saving
    root, target, out, s = ready(tmp_path / 'c')
    keep = (root / INFRA).read_bytes()
    (root / INFRA).unlink()
    (tmp_path / 'elsewhere.txt').write_bytes(keep)
    (root / INFRA).symlink_to(tmp_path / 'elsewhere.txt')
    with pytest.raises(Fail, match='is a link'):
        save(s, target, out)
    assert (tmp_path / 'elsewhere.txt').read_bytes() == keep


# ------------------------------------------------------------------------------------------------ the whole way
@pytest.fixture
def mine(make_lab, tmp_path):
    """a server with an engine that calculates, and a checkout with edits of its own"""
    mod, game = little.make(tmp_path / 'little')
    src = mod / 'MEIOUandTaxes1' / 'src'
    small = src / 'common/scripted_effects/SYS-Small.txt'
    text = small.read_bytes().decode('latin-1')
    line, = (x for x in text.split('\n') if '1.125' in x)
    small.write_bytes(text.replace(line, line + ' # `Small_Yield~value`').encode('latin-1'))
    (src / 'constants.txt').write_bytes(b'Small_Yield : 1.125 # harvest\n')
    other = tmp_path / 'other'
    shutil.copytree(mod, other)
    git(other, 'init', '-q', '-b', 'my-branch')
    git(other, 'config', 'core.autocrlf', 'false')
    git(other, 'add', '-A')
    git(other, 'commit', '-qm', 'x')
    f = other / 'MEIOUandTaxes1/src/common/scripted_effects/SYS-Small.txt'
    f.write_bytes(b'\xef\xbb\xbf# my note, K\xf6nig\r\n' + f.read_bytes().replace(b'\n', b'\r\n'))
    lab = make_lab(eu4=str(game), engine=little.ENGINE)
    return lab, other


def test_from_a_run_to_the_folder_and_back(mine):
    lab, other = mine
    c = lab.local()
    a = c.post('/folders', {'path': str(other)})['id']
    r = c.run(a, name='more', iters=6, seeds=2, climate='maunder', overrides=[{'target': little.YIELD, 'op': 'scale', 'value': 1.1}])
    assert r['state'] == 'done', r['error']
    src, before = other / 'MEIOUandTaxes1/src', everything(other)
    t = {'id': a}
    assert r['savable'] is True and c.read('/apply') == {'saves': []}
    p = c.post('/apply/preview', {'run': r['id']})
    assert p['folder']['id'] == a and p['folder']['path'] == str(other) and p['folder']['branch'] == 'my-branch' and p['folder']['dirty'] is True
    assert p['open'] == 1 and p['conflicts'][0]['kind'] == 'generated' and everything(other) == before
    small = next(f for f in p['files'] if 'Small' in f['path'])
    row, = small['literals']
    assert (row['from'], row['to'], row['line']) == ('1.125', '1.238', next(n for n, x in enumerate((src / small['path']).read_bytes().split(b'\n'), 1) if b'1.125' in x))
    assert 'rounded from 1.2375' in row['note'] and '+' in small['diff']
    e = c.post('/apply', {'token': p['token']}, 409)
    assert e['code'] == 'open' and len(e['conflicts']) == 1 and everything(other) == before
    p = c.post('/apply/preview', {'run': r['id'], 'folder': t['id'], 'choices': {'generated': 'write'}})
    assert p['open'] == 0 and p['differs']['total'] == 0 and p['parts']['climate'] == {'id': 'maunder', 'on': True}
    done = c.post('/apply', {'token': p['token']})
    now = everything(other)
    assert {f for f in now if now[f] != before[f]} == {'MEIOUandTaxes1/src/' + f['path'] for f in done['files']} and set(now) == set(before)
    assert (src / 'constants.txt').read_bytes() == b'Small_Yield : 1.238 # harvest\n' and constants_py(src) == []
    assert git(other, 'diff', '--cached', '--name-only') == '' and git(other, 'log', '--oneline').count('\n') == 0      # neither staged nor committed
    # what confirms it: the same run from the folder, without any override
    s = done['simulate']
    assert s['ref'] == t['id'] and 'overrides' not in s and 'climate' not in s and s['base_run'] == r['id']
    again = c.until(c.post('/runs', s)['id'])
    assert again['overrides'] == [] and again['state'] == 'done'
    assert c.read('/literals', ref=t['id'], file='SYS-Small', q='Small_Harvest multiply_key')['items'][0]['value'] == 1.238
    # twice changes nothing more
    p = c.post('/apply/preview', {'run': r['id'], 'folder': t['id'], 'choices': {'generated': 'write'}})
    assert p['files'] == [] and p['already'] > 1 and c.post('/apply', {'token': p['token']})['summary'].startswith('nothing to change') and everything(other) == now
    assert len(c.read('/apply')['saves']) == 1
    u = c.post('/apply/undo', {'id': done['id']})
    assert u['state'] == 'undone' and everything(other) == before
    c.post('/apply/undo', {'id': done['id']}, 409)


def test_stale_previews_and_ticks(mine):
    lab, other = mine
    c = lab.local()
    a = c.post('/folders', {'path': str(other)})['id']
    c.run(a, iters=2)
    small = other / 'MEIOUandTaxes1/src/common/scripted_effects/SYS-Small.txt'
    draft = {'draft': {'ref': a, 'climate': 'maunder', 'overrides': [{'target': little.YIELD, 'value': 1.2}]}, 'climate': False}
    p = c.post('/apply/preview', draft)
    assert [f['path'] for f in p['files']] == ['common/scripted_effects/SYS-Small.txt', 'constants.txt'] and not p['open'] and p['parts']['climate'] == {'id': 'maunder', 'on': False}
    old = small.read_bytes()
    small.write_bytes(old + b'# saved in the editor\r\n')
    assert c.post('/apply', {'token': p['token']}, 409)['code'] == 'stale' and small.read_bytes() == old + b'# saved in the editor\r\n'
    small.write_bytes(old)
    extra = other / 'MEIOUandTaxes1/src/common/scripted_effects/ZZ.txt'         # a new place of the same constant
    extra.write_text('Z = {\n\tset_key = { lhs = a value = 1.125 } # `Small_Yield~value`\n}\n')
    assert c.post('/apply', {'token': p['token']}, 409)['code'] == 'stale'
    extra.unlink()
    assert c.post('/apply', {'token': p['token']})['numbers'] == 2
    assert c.post('/apply', {'token': p['token']}, 409)['code'] == 'stale' and c.post('/apply', {'token': 'x' * 20}, 409)['code'] == 'stale'
    assert c.post('/apply/preview', draft)['files'] == []
    for bad in ({}, {'run': 'x', 'draft': {}}, {**draft, 'folder': 5}, {**draft, 'folder': 'folder:99'}, {**draft, 'folder': '/no/such'}, {**draft, 'patches': 'x'}, {**draft, 'choices': [1]}, {**draft, 'more': 1}, {'draft': 5}):
        assert c.request('POST', '/apply/preview', content=json.dumps(bad), headers={'Content-Type': 'application/json'}).status_code in (404, 422), bad


def test_visitors_get_the_same_as_files(lab):
    v = lab.public()
    ref = f'remote:{O}:v3.0-dev'
    r = v.run(ref, iters=2, overrides=[{'target': MUL, 'value': 1.5}, {'target': ADD, 'value': 3}])
    x = v.post('/changes', {'run': r['id']})
    assert x['numbers'] == 3 and x['open'] == 0 and 'token' not in x and 'folder' not in x and [p['id'] for p in x['parts']['patches']] == ['growing-period-outside']
    assert v.post('/changes', {'draft': {'ref': ref, 'overrides': [{'target': MUL, 'value': 1.5}]}, 'patches': []})['numbers'] == 1
    z = zipfile.ZipFile(io.BytesIO(v.read(f"/runs/{r['id']}/export/files").content))
    name, = z.namelist()
    text = z.read(name).decode('latin-1')
    assert name == 'MEIOUandTaxes1/src/common/scripted_effects/SYS-Prod_Misc.txt' and 'value = 1.5 }' in text and 'value = 3 } # two' in text
    patch = v.request('POST', '/changes/patch', content=json.dumps({'run': r['id']}), headers={'Content-Type': 'application/json'})
    assert patch.content == v.read(f"/runs/{r['id']}/export/patch").content and 'attachment' in patch.headers['content-disposition']
    assert 'save' not in v.read('/me')['features'] and lab.local().read('/me')['features']['save'] is True


def test_tokens_never_write(mine):
    lab, other = mine
    c = lab.local()
    a = c.post('/folders', {'path': str(other)})['id']
    r = c.run(a, iters=2, overrides=[{'target': little.YIELD, 'value': 1.2}])
    p = c.post('/apply/preview', {'run': r['id'], 'folder': a})
    before = everything(other)
    for scopes in (('read',), ('read', 'run')):
        t = lab.token('Owner', scopes, local=True)
        t.post('/apply/preview', {'run': r['id'], 'folder': a}, 403)
        t.post('/apply', {'token': p['token']}, 403)
        t.post('/apply/undo', {'id': 'f' * 16}, 403)
        t.read('/apply', 403)
        assert t.post('/changes', {'run': r['id']})['numbers'] == 2 and t.read('/me')['features']['save'] is False
    assert everything(other) == before


def test_command_line(mine, capsys, tmp_path):
    from simlab.cli.commands import main
    lab, other = mine
    c = lab.local()
    a = c.post('/folders', {'path': str(other)})['id']
    c.run(a, iters=2, name='more', climate='maunder', overrides=[{'target': little.YIELD, 'value': 1.2}])
    before = everything(other)

    def cli(*words, code=0, raw=False):
        capsys.readouterr()
        got = main([*words, '--server', f'http://127.0.0.1:{lab.cfg.port}', *([] if raw else ['--json'])])
        out = capsys.readouterr()
        assert got == code, out
        return out.out if raw else json.loads(out.out)
    assert cli('apply', 'more', '--dry-run')['open'] == 1 and everything(other) == before
    text = cli('apply', 'more', '--to', str(other), '--dry-run', raw=True)
    assert '-Small_Yield : 1.125 # harvest\n+Small_Yield : 1.2 # harvest' in text and '? generated:events/00-Province_Setup.txt' in text
    e = cli('apply', 'more', '--to', str(other), code=3)
    assert 'questions are open' in e['error'] and '--choose "generated:events/00-Province_Setup.txt=write"' in e['error'] and everything(other) == before
    done = cli('apply', 'more', '--to', str(other), '--no-climate')
    assert done['numbers'] == 2 and done['simulate']['climate'] == 'maunder'
    assert cli('apply')['saves'][0]['id'] == done['id'] and 'saved before' in cli('apply', raw=True)
    assert cli('apply', 'more', '--to', str(other), '--no-climate')['files'] == []
    assert cli('apply', '--undo', done['id'])['undone']['state'] == 'undone' and everything(other) == before
    text = cli('apply', '--set', f'{little.YIELD}=1.3', '--to', str(other), raw=True)
    assert '2 files changed, 2 numbers in 2 lines' in text and 'git diff' in text and b'1.3' in everything(other)['MEIOUandTaxes1/src/constants.txt']
    assert cli('apply', '--set', f'{little.YIELD}=1.3', code=3)['error'] == 'into which folder?'
    cli('apply', 'more', '--to', str(other / 'nothing'), code=3)
    # another folder, and a version from GitHub: neither the run nor --set reaches a folder
    shutil.copytree(other, tmp_path / 'second')
    before = everything(other), everything(tmp_path / 'second')
    assert 'the folder they came from' in cli('apply', 'more', '--to', str(tmp_path / 'second'), '--no-climate', code=5)['error']
    ref = f'remote:{O}:v3.0-dev'
    c.run(ref, iters=2, name='theirs', overrides=[{'target': MUL, 'value': 1.5}])
    for words in (('theirs',), ('theirs', '--to', str(other)), ('--set', f'{MUL}=1.5', '--source', ref, '--to', str(other)), ('--set', f'{MUL}=1.5', '--source', ref)):
        e = cli('apply', *words, code=5)
        assert 'from GitHub' in e['error'] and 'patch' in e['hint'], words
    assert (everything(other), everything(tmp_path / 'second')) == before


@pytest.mark.skipif(not ENGINE.is_file(), reason='needs the engine: build it, or name it in SIMLAB_TEST_ENGINE')
def test_the_engine_gives_the_same_from_the_folder(tmp_path, make_lab):
    """the run with changed numbers, and the folder with these numbers saved: equal to the last byte"""
    mod, game = little.make(tmp_path / 'little')
    lab = make_lab(eu4=str(game), engine=[str(ENGINE)])
    c = lab.local()
    a = c.post('/folders', {'path': str(mod)})['id']
    r = c.run(a, iters=5, climate='maunder', overrides=[{'target': little.YIELD, 'op': 'scale', 'value': 1.3}])
    plain = c.run(a, iters=5)
    assert r['state'] == plain['state'] == 'done', r['error']
    p = c.post('/apply/preview', {'run': r['id'], 'choices': {'generated': 'write'}})
    again = c.until(c.post('/runs', c.post('/apply', {'token': p['token']})['simulate'])['id'])

    def result(x):
        d = lab.cfg.data / 'runs' / lab.core.jobs.row(x['id'])['result']
        return {f: (d / f).read_bytes() for f in ('data.bin', 'state.json.z', 'index.json')}
    assert again['overrides'] == [] and result(again) == result(r) != result(plain)


def test_assistants_only_look_unless_they_were_allowed_to_write(mine):
    from test_mcp import Mcp
    lab, other = mine
    c = lab.local()
    a = c.post('/folders', {'path': str(other)})['id']
    c.run(a, iters=2, name='more', overrides=[{'target': little.YIELD, 'value': 1.2}])
    c.run(f'remote:{O}:v3.0-dev', iters=2, name='theirs', overrides=[{'target': MUL, 'value': 1.5}])
    before, at = everything(other), ('--server', f'http://127.0.0.1:{lab.cfg.port}')
    m = Mcp(*at)
    tools = {t['name'] for t in m.ask('tools/list')['result']['tools']}
    assert 'preview_save' in tools and 'save' not in tools
    p = m.tool('preview_save', run='more')
    assert p['numbers'] == 2 and '+Small_Yield : 1.2' in p['files'][1]['diff'] and 'token' not in p
    m.tool('save', bad=True, run='more')
    assert 'from GitHub' in m.tool('preview_save', bad=True, run='theirs')['error']
    m.end()
    assert everything(other) == before
    m = Mcp(*at, '--allow-save')
    assert 'from GitHub' in m.tool('save', bad=True, run='theirs')['error'] and everything(other) == before
    assert m.tool('save', run='more')['numbers'] == 2
    m.end()
    assert b'1.2 ' in everything(other)['MEIOUandTaxes1/src/constants.txt'] and (other / '.git').is_dir()


# ------------------------------------------------------------------------------------------------ very many numbers
def test_very_many_numbers_are_summed_up():
    text = 'x = {\n' + ''.join(f'\t{n} = {{ set_key = {{ lhs = Land_AvgTemp value = {n % 30}.5 }} set_key = {{ lhs = Land_Rain value = 0.5 }} }}\n' for n in range(1, 3001)) + '}\n'
    files = Files({SETUP: text})
    want = edits(files, (SETUP, 0, '1'))
    lits = [l for l in PDX.literals(text, SETUP) if l.args['lhs'] == 'Land_AvgTemp']
    many = [{**want[0], 'id': str(l.pos), 'pos': l.pos, 'text': f'{l.value:g}', 'value': f'{l.value + 1:g}', 'exact': None} for l in lits]
    r = apply.report(apply.plan(many, files, files, PDX, lambda f, p: True, {}, apply.AS_IN_RUN), str)
    f, = r['files']
    assert f['numbers'] == 3000 and f['summary'] == [{'key': 'Land_AvgTemp', 'numbers': 3000, 'lowest': 1.0, 'mean': 1.0, 'highest': 1.0}] and 'first 8' in f['cut'] and f['diff'].count('\n+') == 9 and len(json.dumps(r)) < 40_000


def test_no_other_page_and_no_guess_can_write(mine):
    """what a web page the owner visits, a rebound host name or a tunnel at the wrong port could send to the writing calls"""
    from test_security import raw
    lab, root = mine
    c = lab.local()
    a = folder_ = c.post('/folders', {'path': str(root)})['id']
    r = c.run(a, iters=6, overrides=[{'target': little.YIELD, 'op': 'scale', 'value': 1.1}])
    token = c.post('/apply/preview', {'run': r['id'], 'folder': folder_})['token']
    before, port = everything(root), lab.cfg.port
    good = {'Host': f'127.0.0.1:{port}', 'Content-Type': 'application/json'}
    for path, body in (('/api/apply', {'token': token}), ('/api/apply/preview', {'run': r['id'], 'folder': folder_}), ('/api/apply/undo', {'id': 'f' * 16})):
        for more, want in (({'Origin': 'https://evil.example.org'}, 403), ({'Origin': 'null'}, 403), ({'Origin': f'http://localhost:{port + 1}'}, 403), ({'Sec-Fetch-Site': 'cross-site'}, 403), ({'Sec-Fetch-Site': 'same-site'}, 403),
                           ({'Content-Type': 'text/plain'}, 415), ({'Host': 'evil.example.org'}, 421), ({'Host': f'evil.example.org:{port}'}, 421), ({'Cf-Ray': 'x'}, 421), ({'X-Forwarded-For': '1.2.3.4'}, 421)):
            assert raw(port, 'POST', path, {**good, **more}, json.dumps(body).encode())[0] == want, (path, more)
    for guess in ('', None, 5, token[:-1], token + 'x', 'x' * 32, [token]):
        c.post('/apply', {'token': guess}, 409)
    assert everything(root) == before and c.post('/apply', {'token': token})['numbers'] and everything(root) != before


# ------------------------------------------------------------------------------------------------ only local work, only back to where it came from
def no(c, body, *words):
    """refused with a sentence that says why, and nothing to save with"""
    e = c.post('/apply/preview', body, 403)
    assert e['code'] == 'not_local' and 'token' not in e and all(w in e['error'] + e['hint'] for w in words), e


@pytest.fixture
def twins(lab, tmp_path):
    """a checkout of this machine whose files are the same as those of the official branch, both ways registered, and runs of everything"""
    p, _ = lab.checkout(tmp_path)
    git(p, 'checkout', '-qf', 'v3.0-dev')
    c, more = lab.local(), {'iters': 1, 'overrides': [{'target': MUL, 'value': 1.5}]}
    f, repo = c.post('/folders', {'path': str(p)})['id'], c.post('/repos', {'path': str(p)})['id']
    return lab, c, p, f, repo, more


def test_nothing_from_github_is_saved(twins, hub):
    """not by the owner either, and not when the files are the same as those of a folder here"""
    lab, c, p, f, repo, more = twins
    before = everything(p)
    mine = c.run(f, **more)
    assert mine['savable'] is True and c.post('/apply/preview', {'run': mine['id']})['numbers']
    refs = [f'remote:{O}:v3.0-dev', f'remote:{O}:v3.0-dev@{hub.sha["dev4"]}', f'pr:{O}:1', f'pr:{O}:1#merge', f'tag:{O}:Alpha1', f"commit:{hub.sha['dev4']}", 'remote:forker:forkwork']
    c.post('/sources/resolve', {'input': 'forker:forkwork'})
    for ref in refs:
        r = c.run(ref, **more)
        assert r['state'] == 'done' and r['savable'] is False, ref
        for extra in ({}, {'folder': f}, {'folder': f'repo:{repo}'}, {'folder': str(p)}):
            no(c, {'run': r['id'], **extra}, 'from GitHub', 'download the patch')
            no(c, {'draft': {'ref': ref, **{k: v for k, v in more.items() if k != 'iters'}}, **extra}, 'from GitHub')
        no(c, {'draft': {'ref': f"run:{r['id']}", 'overrides': more['overrides']}}, 'from GitHub')
        assert c.post('/changes', {'run': r['id']})['numbers'] and c.read(f"/runs/{r['id']}/export/patch").content          # these stay
    assert lab.core.jobs.row(c.run(refs[0], **more)['id'])['tree'] == lab.core.jobs.row(mine['id'])['tree']                 # the same files, still refused
    assert everything(p) == before and c.read('/apply') == {'saves': []}


def test_runs_of_others_are_not_saved(twins):
    lab, c, p, f, repo, more = twins
    before, v = everything(p), lab.public()
    mine = c.run(f, **more)
    theirs = v.run(f'remote:{O}:v3.0-dev', **more)                                 # the same files as the folder
    assert lab.core.jobs.row(theirs['id'])['tree'] == lab.core.jobs.row(mine['id'])['tree']
    no(c, {'run': theirs['id']}, 'from GitHub')
    # published: visitors see its numbers and no way to save, or to calculate it once more; for the owner nothing changes
    c.send_json('PATCH', f"/runs/{mine['id']}", {'visibility': 'shared'})
    seen = v.read(f"/runs/{mine['id']}")
    assert 'savable' not in seen and v.post('/changes', {'run': mine['id']})['numbers'] and v.post('/runs', {'ref': f"run:{mine['id']}", 'iters': 1}, 422)
    for path in ('/apply', '/apply/preview', '/apply/undo'):
        assert v.request('POST', path, content=json.dumps({'run': mine['id']}), headers={'Content-Type': 'application/json'}).status_code == 405
    assert c.post('/apply/preview', {'run': mine['id']})['numbers']
    # the author counts by itself, whatever the source says
    lab.core.db.run('update runs set author=(select id from users where name=?) where id=?', 'Visitor', mine['id'])
    no(c, {'run': mine['id']}, 'somebody else')
    assert c.read(f"/runs/{mine['id']}")['savable'] is False and everything(p) == before


def test_a_branch_goes_back_into_its_checkout(twins, tmp_path):
    lab, c, p, f, repo, more = twins
    r = c.run(f'local:{repo}:v3.0-dev', **more)
    x = c.post('/apply/preview', {'run': r['id']})
    assert r['savable'] is True and x['folder']['id'] == f'repo:{repo}' and x['folder']['path'] == str(p)
    git(p, 'checkout', '-qf', 'secret-branch')                                       # between preview and saving
    before = everything(p)
    e = c.post('/apply', {'token': x['token']}, 403)
    assert 'secret-branch now' in e['error'] and 'switch to that branch' in e['hint'] and everything(p) == before
    no(c, {'run': r['id']}, 'branch v3.0-dev')
    git(p, 'checkout', '-q', '--detach')
    no(c, {'run': r['id']}, 'no branch')
    git(p, 'checkout', '-qf', 'v3.0-dev')
    assert c.post('/apply', {'token': c.post('/apply/preview', {'run': r['id']})['token']})['numbers'] and 'value = 1.5 }' in (p / 'MEIOUandTaxes1/src/common/scripted_effects/SYS-Prod_Misc.txt').read_text()
    # a commit that only this checkout has is neither a folder nor a branch
    sha = git(p, 'rev-parse', 'secret-branch')
    no(c, {'draft': {'ref': f'commit:{sha}', 'overrides': more['overrides']}} if c.run(f'commit:{sha}', **more) else {}, 'single commit')


def test_no_other_folder(twins, tmp_path):
    """neither one that is named, nor one that got the number or name of a folder that is gone"""
    lab, c, p, f, repo, more = twins
    r, b = c.run(f, **more), c.run(f'local:{repo}:v3.0-dev', **more)
    (tmp_path / 'x').mkdir()
    other = lab.checkout(tmp_path / 'x', p.name)[0]
    git(other, 'checkout', '-qf', 'v3.0-dev')
    before = everything(other)
    no(c, {'run': r['id'], 'folder': str(other)}, 'the folder they came from', str(p))
    assert c.post('/apply/preview', {'run': r['id'], 'folder': str(p)})['numbers'] and c.post('/apply/preview', {'run': r['id'], 'folder': f})['numbers']
    x = c.post('/apply/preview', {'run': r['id']})
    c.send_json('DELETE', f"/folders/{f.partition(':')[2]}"), c.send_json('DELETE', f'/repos/{repo}')
    assert c.post('/folders', {'path': str(other)})['id'] != f and c.post('/repos', {'path': str(other)})['id'] != repo
    c.post('/apply', {'token': x['token']}, 403)
    no(c, {'run': r['id']}, 'no source here any more'), no(c, {'run': b['id']}, 'no source here any more')
    assert everything(other) == before
    assert c.post('/folders', {'path': str(p)})['id'] == f and c.post('/repos', {'path': str(p)})['id'] == repo      # the same place is the same source again
    assert c.post('/apply/preview', {'run': r['id']})['numbers'] and c.post('/apply/preview', {'run': b['id']})['numbers']


def test_a_start_state_goes_into_the_folder_of_its_run(mine):
    lab, other = mine
    c, src = lab.local(), other / 'MEIOUandTaxes1/src'
    for n in range(3):
        (src / f'events/00-POP_Init-{n}.txt').write_bytes(b'# an old sim\n')
    a = c.post('/folders', {'path': str(other)})['id']
    r = c.run(a, name='campaign', iters=6)
    assert r['state'] == 'done', r['error']
    before = everything(other)
    look = c.post('/apply/start', {'run': r['id']})
    assert look['folder']['path'] == str(other) and look['files'] == [f'events/00-POP_Init-{n}.txt' for n in range(3)] and look['warnings'] == [] and everything(other) == before
    assert c.post('/apply', {'token': look['token']}, 422) and c.post('/apply/start', {}, 422) and c.post('/apply/start', {'token': 'x' * 32}, 409)
    done = c.post('/apply/start', {'token': look['token']})
    now = everything(other)
    assert {f for f in now if now[f] != before[f]} == {'MEIOUandTaxes1/src/' + f for f in done['files']} and set(now) == set(before)
    z = zipfile.ZipFile(io.BytesIO(c.read(f"/runs/{r['id']}/export/popinit").content))                             # the same files as the download
    assert {f'events/{n}': z.read(n) for n in z.namelist()} == {f: (src / f).read_bytes() for f in done['files']}
    s, = c.read('/apply')['saves']
    assert s['start'] is True and s['can_undo'] is True and s['name'] == 'campaign'
    assert c.post('/apply/start', {'token': look['token']})['id'] is None                                             # it is there already
    c.post('/apply/undo', {'id': done['id']})
    assert everything(other) == before
    # numbers the folder does not have, and a folder with other keys
    x = c.run(a, name='more', iters=6, overrides=[{'target': little.YIELD, 'op': 'scale', 'value': 1.1}])
    assert 'changed numbers' in c.post('/apply/start', {'run': x['id']})['warnings'][0]
    with (src / 'keys.txt').open('ab') as f:
        f.write(b'\nBrand_New : zzz\n')
    assert 'keys.txt' in c.post('/apply/start', {'run': r['id']}, 409)['error']


def test_only_a_few_start_states_are_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(apply, 'KEEP_STARTS', 1)
    (tmp_path / 'src/common').mkdir(parents=True); (tmp_path / 'src/events').mkdir()
    f = tmp_path / 'src/events/00-POP_Init-0.txt'
    f.write_bytes(b'0')
    s, t = apply.Saves(tmp_path / 'data'), type('T', (), {'root': tmp_path / 'src', 'path': tmp_path})
    for n in range(3):
        s.write(t, {'events/00-POP_Init-0.txt': (b'%d' % n, b'%d' % (n + 1))}, {'events/00-POP_Init-0.txt': 0}, run='r', name=str(n), start=True)
    assert [x['name'] for x in s.list()] == ['2'] and s.undo(s.list()[0]['id']) and f.read_bytes() == b'2'
