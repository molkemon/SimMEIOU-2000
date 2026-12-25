"""The server as a program: start, readiness, SIGTERM; and life without git or EU4."""
import json, os, signal, subprocess, sys, time
from pathlib import Path

import pytest

from conftest import FILES, Client, free_port, write

SERVER = Path(__file__).resolve().parents[1]


def children(pid):
    out = subprocess.run(['ps', '-wweo', 'pid,ppid,args'], capture_output=True, text=True).stdout.splitlines()[1:]
    rows = [(int(a), int(b), c) for a, b, c in (x.split(None, 2) for x in out)]
    found, todo = [], [pid]
    while todo:
        p = todo.pop()
        for a, b, c in rows:
            if b == p:
                found.append((a, c))
                todo.append(a)
    return found


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


@pytest.mark.skipif(os.name == 'nt', reason='signals')
@pytest.mark.parametrize('git', [True, False])
def test_program(tmp_path, git):
    write(tmp_path / 'mod', FILES)
    bin = tmp_path / 'bin'                                  # a PATH with everything but git
    bin.mkdir()
    for t in ('nice', 'prlimit', 'bwrap'):
        for d in ('/usr/bin', '/bin'):
            if os.path.exists(f'{d}/{t}') and not (bin / t).exists():
                (bin / t).symlink_to(f'{d}/{t}')
    port = free_port()
    (tmp_path / 'c.json').write_text(json.dumps({'owner': 'Me', 'refresh_seconds': 0, 'github': 'https://127.0.0.1:1/', 'gh': '',
                                                 'engine': [sys.executable, str(SERVER / 'mock_engine.py')]}))         # not a real one that was built here
    env = {**os.environ, 'MOCK_ITER': '0.2', 'HOME': str(tmp_path), **({} if git else {'PATH': str(bin)})}
    log = open(tmp_path / 'log', 'w+')
    p = subprocess.Popen([sys.executable, '-m', 'simlab.serve', '--config', str(tmp_path / 'c.json'), '--data', str(tmp_path / 'data'), '--port', str(port)],
                         cwd=SERVER, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL)
    try:
        c = Client(port)
        end = time.time() + 20
        while True:
            try:
                s = c.read('/status')
                if s['ready']:
                    break
            except Exception:
                assert time.time() < end and p.poll() is None, (tmp_path / 'log').read_text()
            time.sleep(0.05)
        assert s['product'] == 'SimMEIOU 2000' and s['version'] and s['eu4'] is False and s['git'] is git
        assert c.read('/me')['features']['git'] is git
        if not git:
            c.read('/sources')
            for text in ('v3.0-dev', '#1', 'a' * 40):
                assert c.post('/sources/resolve', {'input': text}, 503)['error'].startswith('git is not installed')
            assert c.post('/sources/refresh', status=503)
        f = c.post('/folders', {'path': str(tmp_path / 'mod')})
        r = c.run(f['id'], False, iters=500)
        end = time.time() + 20
        while c.read(f"/runs/{r['id']}")['iter'] < 2:
            assert time.time() < end, (c.read('/queue'), (tmp_path / 'log').read_text())
            time.sleep(0.1)
        kids = children(p.pid)
        assert any('mock_engine' in a for _, a in kids) and not any('simlab.serve' in a for _, a in kids), kids
        with c.stream('GET', '/queue/events') as s:         # an open stream must not hold the end up
            next(s.iter_lines())
            t0 = time.time()
            p.send_signal(signal.SIGTERM)
            assert p.wait(15) == 0 and time.time() - t0 < 6
        time.sleep(0.3)
        assert [a for pid, a in kids if alive(pid)] == []
        text = (tmp_path / 'log').read_text()
        assert 'EU4 was not found' in text and ('git was not found' in text) is not git and 'Traceback' not in text, text
    finally:
        if p.poll() is None:
            p.kill()
        log.close()


def test_port_taken(tmp_path):
    import socket
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        s.listen()
        (tmp_path / 'c.json').write_text('{}')
        p = subprocess.run([sys.executable, '-m', 'simlab.serve', '--config', str(tmp_path / 'c.json'), '--data', str(tmp_path / 'data'), '--port', str(s.getsockname()[1])],
                           cwd=SERVER, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    assert p.returncode == 1 and 'is taken' in p.stderr and not (tmp_path / 'data').exists()


def test_first_start_finds_things(tmp_path, monkeypatch, capsys):
    from simlab import setup
    lib = tmp_path / 'disk2'
    game = lib / 'steamapps/common/Europa Universalis IV'
    (game / 'common').mkdir(parents=True)
    (game / 'map').mkdir()
    (game / 'map/default.map').write_text('')
    steam = tmp_path / '.steam/steam/steamapps'
    steam.mkdir(parents=True)
    (steam / 'libraryfolders.vdf').write_text('"libraryfolders" { "0" { "path" "%s" } }' % str(lib).replace('\\', '\\\\'))
    write(tmp_path / 'Projects/somewhere/mymod', FILES)
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    monkeypatch.setattr(setup, 'ROOT', tmp_path / 'app/simlab')
    monkeypatch.setattr(setup, 'registry_steam', list)
    monkeypatch.setenv('SIMLAB_CONFIG', str(tmp_path / 'config.json'))
    write(tmp_path / 'Downloads/from-somebody', FILES)
    mine, theirs = str(tmp_path / 'Projects/somewhere/mymod'), str(tmp_path / 'Downloads/from-somebody')
    assert {f['path']: (f['git'], f['ticked']) for f in setup.find_checkouts()} == {mine: (False, True), theirs: (False, False)}
    assert setup.first_start(ask=False) == []                               # shown, not used
    out = capsys.readouterr().out
    assert mine in out and theirs in out and '--checkout' in out
    assert json.loads((tmp_path / 'config.json').read_text())['eu4'] == str(game)
    assert setup.first_start(ask=False) is None
    (tmp_path / 'config.json').unlink()
    answers = iter(['', '1', str(tmp_path / 'nothing'), '', ''])
    monkeypatch.setattr('builtins.input', lambda text: next(answers))
    chosen = setup.first_start(ask=True)
    assert len(chosen) == 1 and chosen[0]['path'] in (mine, theirs)         # by its number in the list


def test_only_named_checkouts_become_sources(make_lab, tmp_path, monkeypatch, capsys):
    from simlab import setup
    write(tmp_path / 'one', FILES)
    write(tmp_path / 'two', FILES)
    monkeypatch.setattr('simlab.app.find_checkouts', lambda: setup.find_checkouts([tmp_path]))
    lab = make_lab()
    c = lab.local()
    assert c.read('/folders') == []
    setup.register(lab.core.sources, None, [str(tmp_path / 'one'), str(tmp_path / 'missing')])
    assert [f['path'] for f in c.read('/folders')] == [str(tmp_path / 'one')] and 'missing' in capsys.readouterr().err
    found = {f['label']: f for f in c.post('/folders/detect')['items']}
    assert found['one']['registered'] and not found['two']['registered'] and found['two']['ticked']


def test_admin_command(tmp_path, monkeypatch, capsys):
    from simlab import admin
    monkeypatch.setenv('SIMLAB_CONFIG', str(tmp_path / 'c.json'))
    monkeypatch.setenv('SIMLAB_DATA', str(tmp_path / 'data'))
    admin.main(['invite', 'Ann', '--admin'])
    out = capsys.readouterr().out
    assert out.startswith('Ann (admin): ') and len(out.split()[2]) == 35
    admin.main(['list'])
    assert 'Ann' in capsys.readouterr().out
    admin.main(['revoke', 'Ann'])
    assert 'revoked' in capsys.readouterr().out
    with pytest.raises(SystemExit):
        admin.main(['invite', '../x'])




def test_setup_stays_until_the_proposals_were_seen(make_lab, tmp_path, monkeypatch):
    game = tmp_path / 'Europa Universalis IV'
    (game / 'common').mkdir(parents=True)
    (game / 'map').mkdir()
    (game / 'map/default.map').write_text('')
    found = [{'path': str(tmp_path), 'label': 'x', 'git': False, 'ticked': True}]
    monkeypatch.setattr('simlab.app.find_checkouts', lambda: found)
    c = make_lab(eu4=str(game)).local()
    assert c.read('/setup')['done'] is False and c.post('/setup', {'seen': True})['done'] is True
    c.post('/setup', {'seen': False})
    del found[:]
    assert c.read('/setup')['done'] is True
    c.post('/setup', {'seen': 'yes'}, 422)
