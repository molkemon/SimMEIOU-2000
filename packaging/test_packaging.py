"""python -m pytest packaging      what can be checked without building a package"""
import importlib.util, re, sys, tarfile, zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location('build_release', ROOT / 'packaging' / 'build_release.py')
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)



def test_lock_belongs_to_the_requirements():
    want = set(re.findall(r'^([\w.-]+==[\w.]+)', (ROOT / 'server' / 'requirements.txt').read_text(), re.M))
    lock = (ROOT / 'packaging' / 'requirements.lock').read_text()
    assert want == set(re.findall(r'^([\w.-]+==[\w.]+)', lock, re.M)), 'run packaging/lock_requirements.sh'
    assert all('--hash=sha256:' in block for block in re.split(r'\n(?=\w)', lock)[1:])


def test_actions_are_pinned():
    for f in (ROOT / '.github' / 'workflows').glob('*.yml'):
        for use in re.findall(r'uses:\s*(\S+)', f.read_text()):
            assert use.startswith('./') or re.search(r'@[0-9a-f]{40}$', use), f'{f.name}: {use}'


def test_start_scripts():
    bat = (ROOT / 'SimMEIOU.bat').read_bytes()
    assert bat.isascii()
    sh = ROOT / 'simmeiou.sh'
    assert sh.read_bytes().startswith(b'#!/bin/sh\n') and b'\r' not in sh.read_bytes()


def test_a_release_needs_the_engine(tmp_path):
    with pytest.raises(SystemExit, match='real engine'):
        B.main(['--out', str(tmp_path)])
    exe = tmp_path / 'simlab-engine'
    exe.write_text('#!/bin/sh\necho hello\n')
    with pytest.raises(SystemExit, match='not a program'):
        B.engine(tmp_path / 'stage', B.PLATFORMS['linux-x64'], 'linux-x64', exe)


def test_the_mock_engine_and_private_paths_stop_a_release(tmp_path):
    (tmp_path / 'server').mkdir()
    (tmp_path / 'server' / 'mock_engine.py').write_text('x')
    with pytest.raises(SystemExit, match='mock engine'):
        B.check(tmp_path, False, set())
    B.check(tmp_path, True, set())
    (tmp_path / 'a.pyc').write_bytes(b'..built in /secret/folder..')
    with pytest.raises(SystemExit, match='path of the build machine'):
        B.check(tmp_path, True, {b'/secret/folder'})


def test_archives_are_reproducible(tmp_path):
    stage = tmp_path / 'SimMEIOU'
    (stage / 'sub').mkdir(parents=True)
    (stage / 'simmeiou.sh').write_text('#!/bin/sh\n')
    (stage / 'sub' / 'ü.txt').write_text('x')
    for name in ('a.tar.gz', 'b.tar.gz', 'a.zip', 'b.zip'):
        (stage / 'sub' / 'ü.txt').touch()
        B.archive(stage, tmp_path / name, 1_700_000_000)
    assert (tmp_path / 'a.tar.gz').read_bytes() == (tmp_path / 'b.tar.gz').read_bytes()
    assert (tmp_path / 'a.zip').read_bytes() == (tmp_path / 'b.zip').read_bytes()
    with tarfile.open(tmp_path / 'a.tar.gz') as t:
        assert {(i.name, i.mode, i.uid, i.uname) for i in t} == {('SimMEIOU/simmeiou.sh', 0o755, 0, ''), ('SimMEIOU/sub/ü.txt', 0o644, 0, '')}
    assert zipfile.ZipFile(tmp_path / 'a.zip').namelist() == ['SimMEIOU/simmeiou.sh', 'SimMEIOU/sub/ü.txt']
