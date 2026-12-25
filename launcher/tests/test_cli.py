"""`simmeiou.sh cli`: arguments and environment of the command, setup steps of a clone, and one real call."""
import json, os, subprocess, sys
from pathlib import Path

import pytest

from launcher import cli, clone, release
from launcher.paths import Paths
from launcher.tests.fakes import FakeHost

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def made(monkeypatch):
    """what would have been installed, built or fetched"""
    done = []
    monkeypatch.setattr(clone, 'packages', lambda paths, report, log: done.append('packages'))
    monkeypatch.setattr(clone, 'build', lambda paths, parts, report, log: done.append(('build', *parts)))
    monkeypatch.setattr(release, 'fetch_parts', lambda root, version, repo, want, report: done.append(('fetch', *want)))
    return done


def clone_of(tmp_path, repo='someone/SimMEIOU-2000'):
    (tmp_path / '.git').mkdir()
    (tmp_path / '.git' / 'config').write_text(f'[remote "origin"]\n\turl = https://github.com/{repo}.git\n')
    (tmp_path / 'VERSION').write_text('1.0')
    return Paths(FakeHost(windows=False, env={}), None, tmp_path)


def test_steps_of_a_clone(tmp_path, made):
    p = clone_of(tmp_path)
    assert cli.prepare(p, ['query', 'base', '--json']) == ['query', 'base', '--json'] and made == ['packages']
    assert cli.prepare(p, ['setup']) == ['setup'] and made[1:] == ['packages', ('fetch', 'engine')]
    del made[:]
    assert cli.prepare(p, ['setup', '--build', '--json']) == ['setup', '--json'] and made == ['packages', ('build', 'engine')]


def test_no_release_is_no_end(tmp_path, made, monkeypatch, capsys):
    def none(*a):
        raise LookupError('There is no release 1.0 to download the engine from.')
    monkeypatch.setattr(release, 'fetch_parts', none)
    assert cli.prepare(clone_of(tmp_path), ['setup']) == ['setup']
    out = capsys.readouterr()
    assert out.out == '' and 'setup --build' in out.err


def test_a_release_needs_nothing(tmp_path, made):
    (tmp_path / 'release.json').write_text('{"version": "1.2.0", "repo": "someone/x"}')
    p = Paths(FakeHost(windows=False, env={'XDG_DATA_HOME': str(tmp_path / 'home')}), None, tmp_path)
    assert cli.prepare(p, ['setup']) == ['setup'] and made == []
    env = cli.environment(p, '/opt/git/cmd/git.exe')
    assert env['SIMLAB_DATA'].startswith(str(tmp_path / 'home')) and env['PATH'].startswith('/opt/git/cmd') and 'PYTHONPATH' not in env and env['PYTHONDONTWRITEBYTECODE'] == '1'
    assert cli.command(p, ['a b'])[-1] == 'a b' and '-B' in cli.command(p, [])


@pytest.mark.skipif(not (ROOT / '.venv').is_dir(), reason='needs the .venv of a clone')
def test_the_real_thing(tmp_path):
    """through the start script, from another folder, with standard output for the command alone"""
    env = {**os.environ, 'SIMLAB_DATA': str(tmp_path / 'data'), 'SIMLAB_CONFIG': str(tmp_path / 'config.json')}
    start = ['cmd', '/c', str(ROOT / 'SimMEIOU.bat')] if os.name == 'nt' else [str(ROOT / 'simmeiou.sh')]
    p = subprocess.run([*start, 'cli', 'schema', 'run'], env=env, cwd=tmp_path, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0 and json.loads(p.stdout)['command'] == 'run', p.stderr
    p = subprocess.run([*start, 'cli', 'run'], env=env, cwd=tmp_path, capture_output=True, text=True, timeout=120)
    assert p.returncode == 3 and p.stdout == '' and 'which version' in p.stderr
    p = subprocess.run([*start, 'cli', 'query', '--help'], env=env, cwd=tmp_path, capture_output=True, text=True, timeout=120)
    assert ('SimMEIOU.bat cli query base' if os.name == 'nt' else './simmeiou.sh cli query base') in p.stdout
