"""The POP_Init export on made-up results: what saveparse4.py would write, and the strict check of tools/export_check.py. No game or mod files."""
import json, sys, zlib
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import export_check, popinit, popinit_export                                            # noqa: E402


def result(folder, provinces=2):
    """a result folder of the engine (server/ENGINE-PROTOCOL.md)"""
    data, cols = b'', {}
    for scope, keys in (('province', {'Zeal': [1500, -20], 'Alpha': [0, 1], 'export': [7000, 0]}), ('country', {'Alpha': [12345, 0]})):
        out = []
        for n, values in enumerate(keys.values()):
            raw = np.array((values * provinces)[:provinces] if scope == 'province' else values, '<i4').tobytes()
            kind = 'i32z' if n % 2 else 'i32'
            raw = zlib.compress(raw) if n % 2 else raw
            out.append([len(data), len(raw), kind])
            data += raw
        cols[scope] = {'keys': list(keys), 'cols': out}
    ids = {'province': [10, 9, *range(100, 98 + provinces)][:provinces], 'country': ['BBX', 'AAX']}
    state = {'province': {str(i): {'flags': [], 'modifiers': []} for i in ids['province']}, 'country': {t: {'flags': [], 'modifiers': []} for t in ids['country']}}
    state['province']['10'] = {'flags': ['Some.Flag', 'b'], 'modifiers': [['_ppm', 'CE_93.75'], ['_pmh', 'Stat_0.1'], ['_pm', 'x-y'], ['_ppmh', 'z']]}
    state['country']['AAX'] = {'flags': ['c'], 'modifiers': [['_cm', 'title_5'], ['_cmh', 'q']]}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'data.bin').write_bytes(data)
    (folder / 'state.json.z').write_bytes(zlib.compress(json.dumps(state).encode()))
    (folder / 'index.json').write_text(json.dumps({'engine': 'test', 'ids': ids, 'final': cols}), encoding='utf-8')
    src = folder.parent / 'src'
    src.mkdir(exist_ok=True)
    (src / 'keys.txt').write_text('Zeal : aaa\nAlpha : bbb\n', encoding='latin-1')
    return folder, src


def check(files, src=None, out=None):
    codes = popinit_export.codes(src) if src else {}
    return export_check.strict(files, set(codes.values()) | popinit_export.plain(out, codes) if src else None)


def test_text(tmp_path):
    out, src = result(tmp_path / 'out')
    files = popinit_export.export(out, src)
    assert list(files) == ['00-POP_Init-0.txt'] and b'id = POP_Init.001' in files['00-POP_Init-0.txt']
    body = files['00-POP_Init-0.txt'].decode('ascii').split('hidden_effect = {\r\n\t\t\t\t')[1].split('\r\n')
    assert body[:16] == [
        '10 = {', '_v={v=aaa n=1.500} _v={v=export n=7.000} ', '_pf={f=Some.Flag} _pf={f=b} ', '_ppm={m=CE_93.75}  _pmh={m=Stat_0.1}  _pm={m=x-y}  _ppmh={m=z} }',
        '9 = {', '_v={v=aaa n=-0.020} _v={v=bbb n=0.001} ', '_pf={f=foo} ', '}',                    # a block without flags gets foo, as MEIOU's exporter writes it
        'BBX = {', '_v={v=bbb n=12.345} ', '_cf={f=foo} ', '}', 'AAX = {', '', '_cf={f=c} ', '_cm={m=title_5}  _cmh={m=q} }']
    assert check(list(files.values()), src, out) == []
    back = popinit.parse(list(files.values()), {'aaa': 'Zeal'})
    assert back.get('p', 'Zeal').tolist() == [1500, -20] and popinit.dump(back) == list(files.values())


def test_split(tmp_path, monkeypatch):
    monkeypatch.setattr(popinit, 'LIMIT', 400)
    out, src = result(tmp_path / 'out', 20)
    files = list(popinit_export.export(out, src).values())
    assert len(files) > 2 and check(files) == [] and all(b'id = POP_Init.%03d' % (n + 1) in f for n, f in enumerate(files))


@pytest.mark.parametrize('called', [1, 2, 3, 25])
def test_as_many_files_as_the_mod_loads(tmp_path, monkeypatch, called):
    monkeypatch.setattr(popinit, 'LIMIT', 400)
    out, src = result(tmp_path / 'out', 20)
    (src / 'common' / 'on_actions').mkdir(parents=True)
    (src / 'common' / 'on_actions' / 'x.txt').write_text(''.join(f'country_event = {{ id = POP_Init.{n:03} }}\n' for n in range(1, called + 1)) + '# country_event = { id = POP_Init.077 }\n')
    files = list(popinit_export.export(out, src).values())
    assert len(files) == called and check(files) == []
    assert len(popinit.parse(files).prov.ids) == 20 and popinit.parse(files).get('c', 'bbb').tolist() == [12345, 0]


@pytest.mark.parametrize('old, new', [
    (b'_pf={f=b} ', b'_pf={f=b '), (b'_pf={f=b} ', b'_pf={f=Some.Flag} '), (b'n=1.500', b'n=1.5'), (b'n=1.500', b'n=0.000'), (b'n=1.500', b'n=3000000.000'), (b'n=1.500', b'n=1e5.500'),
    (b'v=aaa n=1.500', b'v=zzz n=1.500'), (b'v=aaa n=1.500', b'v=no n=1.500'), (b'_pm={m=x-y}', b'_cm={m=x-y}'), (b'_pm={m=x-y}', b'_pm={m=x y}'), (b'm=x-y', 'm=xü'.encode('latin-1')),
    (b'10 = {\r\n', b'10 = {\n'), (b'9 = {\r\n', b'9 = {\r\n\r\n'), (b'AAX = {', b'aax = {'), (b'\t\t}\r\n\t\toption', b'\t\toption')])
def test_strict_check_finds(tmp_path, old, new):
    out, src = result(tmp_path / 'out')
    f = popinit_export.export(out, src)['00-POP_Init-0.txt']
    assert f.count(old) >= 1
    assert check([f.replace(old, new, 1)], src, out)


def test_compare(tmp_path):
    out, src = result(tmp_path / 'out')
    a, b = popinit_export.load(out), popinit_export.load(out)
    assert export_check.structure(export_check.compare(a, b, lambda *_: None), {}) == {}
    b.prov.flag_names = np.array(['Other', 'b'])
    b.ctry.val = b.ctry.val * 0
    diff = export_check.structure(export_check.compare(a, b, lambda *_: None), {})
    assert {k[1:] for k in diff} == {('flag', 'Other'), ('flag', 'Some.Flag'), ('variable', 'Alpha')}
