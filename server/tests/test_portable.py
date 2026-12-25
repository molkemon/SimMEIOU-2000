"""Windows has no fcntl, pwd or resource, other locks, and folders nobody may read."""
import os, subprocess, sys, threading, time
from pathlib import Path

import pytest

from conftest import FILES, write
from simlab.config import OFFICIAL_OWNER as O

SERVER = Path(__file__).resolve().parents[1]
MODULES = sorted(p.stem for p in (SERVER / 'simlab').glob('*.py') if p.stem != '__init__')


def test_every_module_loads_without_posix_modules():
    """in a process where importing the POSIX-only modules fails"""
    code = f'''
import sys
class No:
    def find_spec(self, name, path=None, target=None):
        if name in ("fcntl", "pwd", "grp", "resource", "termios", "tty", "pty", "posix_ipc"):
            raise ModuleNotFoundError(name, name=name)
for m in ("fcntl", "pwd", "grp", "resource", "termios"):
    sys.modules.pop(m, None)
sys.meta_path.insert(0, No())
import importlib
for m in {MODULES!r}:
    importlib.import_module("simlab." + m)
import os
for k in ("LOGNAME", "USER", "LNAME", "USERNAME"):
    os.environ.pop(k, None)
os.environ["SIMLAB_CONFIG"] = "/nonexistent.json"
from simlab.config import load
print(load().owner)
'''
    p = subprocess.run([sys.executable, '-c', code], cwd=SERVER, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0 and p.stdout.strip() == 'owner', p.stderr


class FakeMsvcrt:
    """msvcrt.locking over a dictionary"""
    LK_NBLCK, LK_UNLCK, held = 2, 0, set()

    def locking(self, fd, mode, n):
        key = os.fstat(fd).st_ino
        if mode == self.LK_UNLCK:
            self.held.discard(key)
        elif key in self.held:
            raise PermissionError(13, 'locked')
        else:
            self.held.add(key)


@pytest.mark.parametrize('kind', ['native', 'msvcrt'])
def test_lock(tmp_path, monkeypatch, kind):
    from simlab import files
    if kind == 'msvcrt':
        monkeypatch.setattr(files, 'fcntl', None)
        monkeypatch.setattr(files, 'msvcrt', FakeMsvcrt())
    seen = []

    def work(n):
        with files.locked(tmp_path / 'l'):
            seen.append(n)
            time.sleep(0.05)
            seen.append(n)
    t = [threading.Thread(target=work, args=(n,)) for n in range(4)]
    [x.start() for x in t], [x.join() for x in t]
    assert len(seen) == 8 and all(seen[i] == seen[i + 1] for i in range(0, 8, 2))
    with files.locked(tmp_path / 'l'), pytest.raises(TimeoutError):
        with files.locked(tmp_path / 'l', wait=0.2):
            pass


def test_folders_nobody_may_read(tmp_path, monkeypatch):
    """like System Volume Information on a drive: even looking at a file inside raises"""
    from simlab import setup
    write(tmp_path / 'ok/mymod', FILES)
    for d in ('locked', 'Zlocked'):
        (tmp_path / d / 'x').mkdir(parents=True)
    for name in ('is_file', 'is_dir', 'iterdir', 'is_symlink'):
        real = getattr(Path, name)

        def guarded(self, *a, real=real, **k):
            if 'locked' in str(self) and (real.__name__ != 'is_symlink') and str(self) != str(tmp_path / 'locked') or 'Zlocked' in str(self):
                raise PermissionError(5, 'Access is denied', str(self))
            return real(self, *a, **k)
        monkeypatch.setattr(Path, name, guarded)
    found = setup.find_checkouts([tmp_path, tmp_path / 'locked', tmp_path / 'Zlocked'])
    assert [f['label'] for f in found] == ['mymod']
    assert setup.folders(tmp_path / 'Zlocked') == [] and not setup.is_eu4(tmp_path / 'locked/x') and not setup.has_src(tmp_path / 'Zlocked')
    monkeypatch.setattr(setup, 'usual_places', lambda: [tmp_path])
    monkeypatch.setattr(setup, 'steam_folders', lambda: [tmp_path / 'locked'])
    monkeypatch.setenv('SIMLAB_CONFIG', str(tmp_path / 'c.json'))
    assert setup.first_start(ask=False) == []


@pytest.mark.skipif(os.name == 'nt' or os.geteuid() == 0, reason='needs file permissions')
def test_really_unreadable_folder(tmp_path):
    from simlab import setup
    write(tmp_path / 'mymod', FILES)
    bad = tmp_path / 'bad'
    bad.mkdir()
    bad.chmod(0)
    try:
        assert [f['label'] for f in setup.find_checkouts([tmp_path, bad])] == ['mymod']
    finally:
        bad.chmod(0o755)


def test_command_on_windows(monkeypatch, tmp_path):
    """no POSIX tools in front of the engine, not even those Git for Windows puts on the PATH"""
    from simlab import jobs
    monkeypatch.setattr(jobs, 'WINDOWS', True)
    j = jobs.Jobs.__new__(jobs.Jobs)
    j.sandbox, j.cfg = None, type('C', (), {'engine': ['engine.exe'], 'nice': 10, 'max_memory': 1, 'eu4': ''})
    assert j.command(['version'], tmp_path, tmp_path) == ['engine.exe', 'version']


def test_job_object_layout():
    from simlab import winjob
    import ctypes
    assert ctypes.sizeof(ctypes.c_void_p) != 8 or (ctypes.sizeof(winjob.Basic), ctypes.sizeof(winjob.Extended)) == (64, 144)


@pytest.mark.skipif(os.name != 'nt', reason='Windows')
def test_job_object():
    import subprocess, sys
    from simlab import winjob

    def run(code):
        with winjob.Job(400 << 20) as job:
            p = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=winjob.SUSPENDED)
            job.add(p)
            return p.communicate(timeout=60)
    assert run('print(len(bytes(50_000_000)))')[0].strip() == b'50000000'
    out, err = run('print(len(bytes(900_000_000)))')
    assert not out and b'MemoryError' in err
    out, err = run('import subprocess, sys\nfor _ in range(3): p = subprocess.Popen([sys.executable, "-c", "input()"], stdin=-1)\nprint("all")')
    assert not out and err


def test_names_windows_cannot_store(monkeypatch):
    from simlab import trees
    names = ['events/a:b.txt', 'events/con.txt', 'events/x?.txt', 'events/dot.', 'common/AUX/x.txt', 'events/ok.txt', 'events/console.txt', "history/provinces/1 - Côte d'Or.txt"]
    monkeypatch.setattr(trees, 'os', type('O', (), {'name': 'nt'}))
    assert [n for n in names if trees.safe(n)] == names[-3:]


class Stat:
    """os.stat_result as Windows gives it: only these fields"""
    FIELDS = ('st_mode', 'st_ino', 'st_dev', 'st_nlink', 'st_uid', 'st_gid', 'st_size', 'st_atime', 'st_mtime', 'st_ctime', 'st_atime_ns', 'st_mtime_ns',
              'st_ctime_ns', 'st_file_attributes', 'st_reparse_tag', 'st_birthtime', 'st_birthtime_ns')

    def __init__(self, st):
        self.st = st

    def __getattr__(self, name):
        if name not in self.FIELDS:
            raise AttributeError(name)
        return getattr(self.st, name)


def test_clean_up_without_posix_stat_fields(make_lab, monkeypatch):
    lab = make_lab()
    c = lab.local()
    real = Path.stat
    monkeypatch.setattr(Path, 'stat', lambda self, **k: Stat(real(self, **k)))
    for n in (3, 4):
        assert c.run(f'remote:{O}:v3.0-dev', iters=n)['state'] == 'done'
    lab.cfg.quota_runs = lab.cfg.quota_sources = 1
    lab.core.jobs.trees_seen = None
    lab.core.jobs.clean()
    s = c.read('/status')
    assert s['problems'] == [] and s['disk']['results'] == 0 and not list(lab.core.trees.src.iterdir())
    monkeypatch.setattr(lab.core.trees, 'clean', lambda quota: 1 / 0)
    lab.core.jobs.trees_seen = 'x'
    lab.core.jobs.clean()
    assert 'ZeroDivisionError' in c.read('/status')['problems'][0] and 'problems' not in lab.public().read('/status')


def test_no_other_posix_only_names():
    """names that exist only on POSIX may appear only behind a check"""
    import re
    allowed = {('jobs.py', 'start_new_session'), ('jobs.py', 'os.killpg'), ('jobs.py', 'signal.SIGKILL'), ('files.py', 'st_blocks'), ('files.py', 'fcntl'), ('gitio.py', 'start_new_session'), ('gitio.py', 'os.killpg'),
               ('gitio.py', 'signal.SIGKILL'), ('serve.py', 'add_signal_handler')}
    names = r"st_blocks|st_blksize|fcntl|start_new_session|preexec_fn|os\.(?:nice|getuid|geteuid|fork|killpg|setsid|uname|getloadavg|sched_\w+|statvfs|mkfifo|chown|O_NOFOLLOW)|signal\.SIG(?:KILL|HUP|USR1)|add_signal_handler|resource\."
    found = {(p.name, m) for p in [*(SERVER / 'simlab').glob('*.py'), SERVER / 'mock_engine.py'] for m in re.findall(names, p.read_text(encoding='utf-8'))}
    assert found <= allowed, found - allowed


def test_database_of_an_older_version(tmp_path):
    import sqlite3
    from simlab.db import DB
    con = sqlite3.connect(tmp_path / 'x')
    con.executescript("create table users(id integer primary key, name text not null unique collate nocase, code text not null, admin int not null default 0, "
                      "disabled int not null default 0, created real not null, last_seen real); insert into users(name, code, created) values('Ann', 'c', 1); "
                      "create table runs(id text primary key, seq integer, author int not null, name text not null, spec text not null, source text not null, tree text, result text, state text not null);"
                      "insert into runs values('a', 1, 1, 'n', '{}', '{}', null, null, 'done')")
    con.commit()
    con.close()
    db = DB(tmp_path / 'x')
    assert db.one('select * from users')['turn'] == 0 and db.one('select * from runs')['ensemble'] is None and db.one('select visibility from runs')['visibility'] == 'local'
    db.close()
    DB(tmp_path / 'x').close()
