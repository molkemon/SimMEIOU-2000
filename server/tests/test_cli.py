"""The command line in both modes: the same answers, documented JSON, exit codes, clean standard output."""
import contextlib, io, json, os, re, shlex, subprocess, sys, zipfile
from pathlib import Path

import pytest

import little
from simlab import openapi
from simlab.cli import commands, main, schema
from simlab.client import ApiError, Direct, Http, Lab, values
from simlab.config import Config
from test_openapi import misfit

REC = ['--record', ','.join(little.KEYS), '--every', '5', '--iters', '20']


class Cli:
    """runs commands inside this process against one connection setting"""

    def __init__(self, *options):
        self.options = options

    def __call__(self, line, code=0, raw=False):
        """parsed JSON of a command line (raw: what people see, and standard error)"""
        out, err = io.TextIOWrapper(io.BytesIO(), encoding='utf-8', write_through=True), io.StringIO()
        words = shlex.split(line) if isinstance(line, str) else list(line)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = main([*words, *self.options, *([] if raw else ['--json'])])
        text = out.buffer.getvalue().decode('utf-8')
        assert got == code, (line, got, text[:500], err.getvalue()[-500:])
        if raw:
            return text, err.getvalue()
        return json.loads(text)


@pytest.fixture(params=['server', 'direct'])
def cli(request, make_lab, tmp_path, monkeypatch):
    """a Cli on the little world, in both modes; cli.src = the source"""
    mod, game = little.make(tmp_path / 'little')
    monkeypatch.delenv('SIMMEIOU_SERVER', raising=False)
    if request.param == 'server':
        lab = make_lab(engine=little.ENGINE, eu4=str(game))
        c = Cli('--server', f'http://127.0.0.1:{lab.cfg.port}')
    else:
        (tmp_path / 'config.json').write_text(json.dumps({'engine': little.ENGINE, 'eu4': str(game), 'refresh_seconds': 0, 'min_free': 0, 'parallel': 2, 'gh': ''}))
        monkeypatch.setenv('SIMLAB_CONFIG', str(tmp_path / 'config.json'))
        for k, v in little.OFFLINE.items():
            monkeypatch.setenv(k, v)
        c = Cli('--direct', '--data', str(tmp_path / 'data'))
    c.src, c.mode = str(mod), request.param
    return c


def check(out, command):
    assert not (bad := misfit(out, schema.OF[command])), (command, bad)
    return out


def test_a_whole_session(cli):
    """what somebody does from the first look to the exported result; every answer fits its schema"""
    s = check(cli('setup'), 'setup')
    assert s['engine'] == 'toy 1' and s['mock'] is False and s['mode'] == cli.mode
    src = check(cli(['sources', 'resolve', cli.src]), 'sources resolve')['id']
    assert src.startswith('folder:') and check(cli('sources list'), 'sources list')['items'][0]['id'] == src
    assert check(cli(f'sources prepare {src}'), 'sources prepare')['prepared']
    assert check(cli(f'literals search Small_Growth rate -s {src}'), 'literals search')['items'][0]['id'] == little.RATE
    assert check(cli(f'keys search nomad needs FillLifeC -s {src}'), 'keys search')['items'][0]['key'] == 'NM_FillLifeC'
    knobs = check(cli(f'knobs list -s {src}'), 'knobs list')
    knob = check(cli(['knobs', 'show', knobs['knobs']['items'][0]['id'], '-s', src]), 'knobs show')
    assert knob['id'] == knobs['knobs']['items'][0]['id']
    check(cli(f'patches -s {src}'), 'patches')
    a = check(cli(['run', src, '--name', 'base', '--seeds', '3', '--wait', *REC]), 'run')
    b = check(cli(['run', src, '--name', 'more', '--seeds', '3', '--wait', *REC, '--set', f'{little.YIELD}=1.5']), 'run')
    assert a['state'] == b['state'] == 'done' and a['mock'] is False and b['overrides'][0]['value'] == 1.5
    assert check(cli('show more'), 'show')['id'] == b['id'] and len(cli('show more')['runs']) == 3
    assert [r['name'] for r in check(cli('runs'), 'runs')['items']] == ['more', 'base'] and cli('runs --limit 1')['cut']
    check(cli('status base'), 'status'), check(cli('status'), 'status'), check(cli('queue'), 'queue')
    q = check(cli('query base Class_Total SF_FillLife --scope area --points 3 --band'), 'query')
    assert {x['id'] for x in q['items']} == {'west_area', 'east_area'} and q['iters'] == [1, 10, 20]
    assert check(cli('query base'), 'query')['scope'] == 'world' and check(cli('query base Class_Total --top 2'), 'query')['cut']
    assert [x['id'] for x in cli('query base Class_Total --in area:West --sort name')['items']] == [1, 2]
    assert check(cli(['query', 'base', '--metric', 'sum("Class_Total")']), 'query')['value'] == 400
    c = check(cli('compare base more'), 'compare')
    assert c['items'][0]['key'] == 'Total Wealth' and c['items'][0]['signal'] == 'clear'
    assert check(cli('compare base more TN_ProvPrc1'), 'compare')['keys']['TN_ProvPrc1']['whole']['signal'] == 'clear'
    assert check(cli(['compare', 'base', 'more', '-m', 'mean("TN_ProvPrc1")']), 'compare')['rel'] == pytest.approx(-0.25, abs=0.01)
    check(cli('checks base --all'), 'checks'), check(cli('graphs base'), 'graphs'), check(cli('graphs base prices --points 4'), 'graphs')
    like = check(cli(['run', '--like', 'more', '--name', 'third', '--set', f'{little.RATE}=0.06', '--wait']), 'run')
    assert {o['target'] for o in like['overrides']} == {little.RATE, little.YIELD} and like['iters'] == 20 and len(like['seeds']) == 3
    w = check(cli(['sweep', src, '-k', little.YIELD, '-v', '1:1.2:3', '--seeds', '2', '--iters', '10', '-m', 'world("Total Wealth")']), 'sweep')
    assert [x['value'] for x in w['items']] == [1, 1.1, 1.2] and w['items'][2]['metric'] == pytest.approx(1200, rel=0.02)
    assert check(cli(f"delete {like['id']}"), 'delete')['deleted'] == [like['id']] and cli('show third', 3)['status'] == 404
    check(cli(f'sources diff {src} {src}'), 'sources diff')


def test_optimize(cli):
    """0.060 is where the toy engine has the nomads at the neutral point"""
    r = check(cli(['optimize', cli.src, '-k', f'{little.RATE}=0.02:0.12', '-m', 'mean("NM_FillLifeC")', '--want', '0.825', '--budget', '10', *REC, '--seeds', '4']), 'optimize')
    assert r['reached'] and r['best']['values'][little.RATE] == pytest.approx(0.06, abs=0.002) and r['start']['values'][little.RATE] == 0.075 and r['better_than_start']['signal'] == 'clear'
    assert r['with_other_dice']['holds'] in (True, False) and r['used'] <= 10 and r['mock'] is False and cli(f"show {r['best']['run']}")['overrides'][0]['target'] == little.RATE
    text, err = cli(['optimize', cli.src, '-k', f'{little.RATE}=0.02:0.12', '-m', 'mean("NM_FillLifeC")', '--want', '0.825', '--budget', '10', *REC], raw=True)
    assert 'goal reached' in text and 'simulations' in err
    assert 'literals search' in cli(['optimize', cli.src, '-k', 'needs.nothing', '-m', 'sum("NM_Total")', '--max'], 3)['hint']


def test_text_for_people(cli):
    """no command fails when it prints tables, and long results say what was cut"""
    cli(['run', cli.src, '--name', 'base', '--seeds', '2', '--wait', *REC])
    cli(['run', cli.src, '--name', 'more', '--seeds', '2', '--wait', *REC, '--scale', f'{little.YIELD}=1.2'])
    for line, words in (('setup', 'engine: toy'), ('sources list', 'folder:1'), ('sources resolve folder:1', 'ready'), ('knobs list -s folder:1', 'group'), ('knobs list peasant -s folder:1', 'peasant'), ('literals search Small -s folder:1', 'found'),
                        ('keys search total -s folder:1', 'Class_Total'), ('patches -s folder:1', ''), ('runs', 'base'), ('show more', 'x 1.2'), ('status', 'engine toy'), ('status more', 'done'), ('query base', 'Total Wealth'), ('query base --points 3 --band', 'iteration'),
                        ('query base Class_Total SF_FillLife --top 2', '3 rows left out'), ('query base Class_Total --scope area --points 3 --band', 'East'), (['query', 'base', '-m', 'sum("Class_Total")'], '= 400'), ('compare base more', 'clear'),
                        ('compare base more TN_ProvPrc1 Class_Total', 'all of it'), (['compare', 'base', 'more', '-m', 'sum("SF_Wealth")'], 'clear'), ('checks base --all', 'ok'), ('graphs base', 'prices'), ('graphs base prices', 'iteration'), ('queue', 'side by side'), ('tokens list', ''),
                        (f'sweep folder:1 -k {little.YIELD} -v 1,1.2 --iters 5 --wait', 'sweep'), ('sources diff folder:1 folder:1', '0 numbers')):
        text, _ = cli(line, raw=True)
        assert words in text and 'MOCK' not in text, line


def test_exit_codes_and_errors(cli):
    cli('show nothing-like-this', 3)
    e = cli('sources resolve no-such-branch', 3)
    assert set(e) >= {'error', 'hint', 'status'} and misfit(e, schema.ERROR) is None
    assert cli(['run', cli.src, '--set', 'no.knob=1'], 3)['status'] == 404
    assert cli(['run', cli.src, '--iters', '5000'], 3)['status'] == 422
    text, err = cli('show nothing-like-this', 3, raw=True)
    assert text == '' and 'there is no run' in err
    for line in ('fly', 'run x --set a', 'run x --seeds many', 'optimize x --knob a --metric b', 'query', 'optimize x -k a=2:1 -m b --max'):
        with pytest.raises(SystemExit) as x, contextlib.redirect_stderr(io.StringIO()):
            main(shlex.split(line))
        assert x.value.code == 2


def test_failed_and_unfinished_runs(make_lab, tmp_path, monkeypatch):
    lab = make_lab()
    c = Cli('--server', f'http://127.0.0.1:{lab.cfg.port}')
    p, _ = lab.checkout(tmp_path)
    monkeypatch.setenv('MOCK_ITER', '0.2')
    r = c(['run', str(p), '--iters', '100', '--name', 'slow'])
    assert r['state'] in ('queued', 'running') and r['mock'] is True
    assert c('status slow --wait 2', 6)['state'] in ('queued', 'running')
    assert check(c('cancel slow'), 'cancel')['items'][0]['state'] == 'cancelled' and c('status slow --wait', 1)['state'] == 'cancelled'
    lab.core.cfg.engine[:] = [sys.executable, '-c', 'import sys; sys.exit("broken on purpose")']
    r = c(['run', str(p), '--iters', '3', '--wait'], 1)
    assert r['state'] == 'failed' and 'broken on purpose' in r['error']
    lab.stop()
    assert c('status', 4)['status'] == 0


def test_what_differs_and_what_is_missing(cli):
    src = cli(['sources', 'prepare', cli.src])['id']
    fixes = [p['id'] for p in cli(f'patches -s {src}')['items'] if p['default']]
    cli(['run', src, '--name', 'base', '--seeds', '2', '--wait', *REC])
    cli(['run', src, '--name', 'named', '--seeds', '2', '--wait', *REC, *(['--patch', *' --patch '.join(fixes).split()] if fixes else ['--no-patches'])])
    text, _ = cli('compare base named', raw=True)
    assert 'nothing was set differently' in text                                        # the default fixes, once by name
    # a key that exists but is empty; two seeds are two runs of computing time
    q = check(cli('query base Prov_NOPow Class_Total --scope area'), 'query')
    assert 'no_values' not in q
    text, _ = cli('show base', raw=True)
    assert ', 2 seeds' in text and ' s of computing' in text


def test_private_runs(make_lab):
    from conftest import OFFICIAL_OWNER
    lab = make_lab()
    c, branch = Cli('--server', f'http://127.0.0.1:{lab.cfg.port}'), f'remote:{OFFICIAL_OWNER}:v3.0-dev'
    a = check(c(['run', branch, '--name', 'mine', '--iters', '3', '--private', '--wait']), 'run')
    assert a['visibility'] == 'private' and 'visibility' not in c(['run', branch, '--name', 'ours', '--iters', '4', '--wait'])
    assert 'private: others see only' in c('show mine', raw=True)[0] and 'private' not in c('show ours', raw=True)[0]
    assert c('run --like mine --iters 5 --wait')['visibility'] == 'private' and 'visibility' not in c('run --like mine --iters 6 --shared --wait')      # what is built on it is private too
    assert [r['name'] for r in lab.public('Bob').read('/runs')] == ['v3.0-dev', 'ours']


def test_mock_is_loud(make_lab, tmp_path):
    lab = make_lab()
    c = Cli('--server', f'http://127.0.0.1:{lab.cfg.port}')
    p, _ = lab.checkout(tmp_path)
    assert 'MOCK engine makes up all numbers' in c('setup')['problems'][0]
    c(['run', str(p), '--iters', '3', '--name', 'x', '--seeds', '2', '--wait', '--set', 'common/scripted_effects/SYS-Prod_Misc.txt#Grow#multiply_key.value#0=1.2'])
    c(['run', str(p), '--iters', '3', '--name', 'y', '--seeds', '2', '--wait'])
    for line in ('show x', 'query x', 'query x Class_Total', 'compare y x', 'checks x', 'graphs x prices', ['query', 'x', '-m', 'sum("Class_Total")'], 'status'):
        assert c(line)['mock'] is True, line
        assert '*** MOCK ENGINE' in c(line, raw=True)[0], line
    assert '[MOCK]' in c('runs', raw=True)[0]
    assert 'must never' in c(['export', 'x', 'popinit', '-o', str(tmp_path)], 3)['hint']


def test_export(cli, tmp_path):
    cli(['run', cli.src, '--name', 'x', '--wait', *REC, '--set', f'{little.YIELD}=1.5'])
    r = check(cli(['export', 'x', 'patch', '-o', str(tmp_path)]), 'export')
    text = Path(r['file']).read_text(encoding='latin-1')
    assert '+\tmultiply_key = { lhs = Harvest value = 1.5 }' in text and r['bytes'] == len(text.encode())
    f = tmp_path / 'areas.csv'
    cli(['export', 'x', 'csv', 'Class_Total', 'SF_FillLife', '--scope', 'area', '-o', str(f)])
    assert f.read_text(encoding='utf-8-sig').splitlines()[1:] == ['west_area,West,150,2.667', 'east_area,East,250,2.24']
    assert cli(['export', 'x', 'csv', '-o', str(f)], 3)['error'].endswith('is there already')
    cli(['export', 'x', 'csv', '-o', str(f), '--force'])
    names = zipfile.ZipFile(cli(['export', 'x', 'popinit', '-o', str(tmp_path / 'p.zip')])['file']).namelist()
    assert names and all(n.startswith('00-POP_Init-') for n in names)
    assert cli(['export', 'x', 'patch', '-o', '-'], raw=True)[0] == text


def test_tokens_and_a_server_that_asks(make_lab, tmp_path, monkeypatch):
    """a visitor makes a token with his code and works with it"""
    lab = make_lab()
    here, there = (f'http://127.0.0.1:{p}' for p in (lab.cfg.port, lab.cfg.public_port))
    c = Cli('--server', there)
    monkeypatch.delenv('SIMMEIOU_TOKEN', raising=False)
    assert c('status', 5)['status'] == 401
    monkeypatch.setenv('SIMMEIOU_CODE', lab.core.auth.admit('Ann'))
    t = check(c('tokens create agent --login Ann --scope run --days 7'), 'tokens create')
    assert lab.core.db.all('select * from sessions') == []                                      # the login was only for this
    monkeypatch.setenv('SIMMEIOU_TOKEN', t['token'])
    assert c('setup')['user'] == 'Ann'
    r = c('run v3.0-dev --iters 3 --wait')
    assert r['state'] == 'done' and c('runs --mine')['items'][0]['id'] == r['id']
    assert c('tokens list', 5)['status'] == 403
    monkeypatch.delenv('SIMMEIOU_TOKEN')
    f = tmp_path / 'token'
    f.write_text(t['token'] + '\n')
    assert Cli('--server', there, '--token-file', str(f))('setup')['user'] == 'Ann'
    o = Cli('--server', here)
    own = o('tokens create mine --days 0')
    assert own['scopes'] == ['read'] and own['expires'] is None and [x['name'] for x in check(o('tokens list'), 'tokens list')['items']] == ['mine']
    assert check(o('tokens revoke mine'), 'tokens revoke')['revoked'] == own['id'] and o('tokens revoke mine', 3)['status'] == 404


def test_before_and_after_a_commit(make_lab, hub):
    """what one commit changed, with ^ for the version before it"""
    lab = make_lab()
    c = Cli('--server', f'http://127.0.0.1:{lab.cfg.port}')
    sha = hub.sha['dev3']                                                                       # changes 1.05 to 1.1
    assert c(['sources', 'resolve', sha + '^'])['sha'] == hub.sha['dev2']
    r = check(c(['sources', 'diff', sha]), 'sources diff')
    assert [(x['from'], x['to']) for x in r['items']] == [(1.05, 1.1)] and not r['script_changes'] and list(r['numbers_by_file'].values()) == [1]
    assert c(['sources', 'diff', sha, '--only', 'nothing'])['total'] == 0 and 'only numbers changed' in c(['sources', 'diff', sha], raw=True)[0]
    assert c(['run', hub.sha['dev4'] + '^', '--iters', '2', '--wait'])['sha'] == sha


def test_a_token_never_travels_in_the_clear():
    for bad in ('http://sim.example.org', 'ftp://x', 'http://me:pw@localhost', ''):
        with pytest.raises(ApiError):
            Http(bad, 'smt_x')
    Http('http://127.0.0.1:8900', 'smt_x'), Http('https://sim.example.org', 'smt_x')


def test_every_command_has_a_schema_help_and_examples():
    ap = commands.parser()

    def walk(p, name=''):
        subs = [a for a in p._actions if hasattr(a, 'choices') and isinstance(a.choices, dict)]
        if not subs:
            yield name, p
        for a in subs:
            for k, q in a.choices.items():
                yield from walk(q, f'{name} {k}'.strip())
    found = dict(walk(ap))
    assert set(found) - {'mcp', 'guide', 'schema'} == set(schema.OF)
    for name, p in found.items():
        assert 'examples:' in p.format_help(), name
        for line in p.epilog.splitlines()[1:]:                          # every example is a command line that parses
            words = shlex.split(re.sub(r'\s{3,}\S.*$', '', line.strip()).replace(commands.PROG, 'PROG'))
            words = words[words.index('PROG') + 1:]
            assert ap.parse_args(words).full == name, line
        s = schema.of(name)
        assert json.dumps(s) and set(re.findall(r'#/components/schemas/(\w+)', json.dumps(s))) <= set(s.get('components', {}).get('schemas', {}) if name in schema.OF else openapi.SCHEMAS), name


def test_values():
    assert values('1,2.5, 3') == [1, 2.5, 3] and values('0.1:0.3:5') == [0.1, 0.15, 0.2, 0.25, 0.3]
    for bad in ('x', '1:2', '1:2:1', '1:2:1000', '1:2:x'):
        with pytest.raises(ApiError):
            values(bad)


def test_two_programs_never_share_a_folder(tmp_path, make_lab):
    lab = make_lab()
    with pytest.raises(ApiError) as e:
        Direct(cfg=Config(owner='Owner', data=lab.cfg.data, port=lab.cfg.port), wait=0)
    assert 'in use' in e.value.error and '--data' in e.value.hint
    lab.stop()
    with Direct(cfg=Config(owner='Owner', data=lab.cfg.data, port=lab.cfg.port, refresh_seconds=0, engine=lab.cfg.engine), wait=0) as api:
        assert api.get('/me')['local'] and Lab(api).api.get('/runs') == []


def test_interrupted_direct_run_leaves_nothing_behind(tmp_path):
    """Ctrl+C while a simulation runs in the program itself: it ends, is cancelled, and says so with code 130"""
    import signal, time
    mod, game = little.make(tmp_path / 'little')
    (tmp_path / 'config.json').write_text(json.dumps({'eu4': str(game), 'refresh_seconds': 0, 'min_free': 0,
                                                      'engine': [sys.executable, str(Path(commands.__file__).resolve().parents[2] / 'mock_engine.py')]}))      # a real one would be done too soon
    env = {**os.environ, 'SIMLAB_CONFIG': str(tmp_path / 'config.json'), 'MOCK_ITER': '0.2', 'PYTHONUNBUFFERED': '1'}
    cmd = [sys.executable, '-m', 'simlab.cli', '--direct', '--data', str(tmp_path / 'data')]
    where = str(Path(commands.__file__).resolve().parents[2])
    if os.name == 'nt':
        pytest.skip('there is no Ctrl+C for a single process on Windows')
    p = subprocess.Popen([*cmd, 'run', str(mod), '--iters', '500', '--name', 'long'], env=env, cwd=where, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))                   # a shell may have started us with it ignored
    end = time.time() + 30
    while not list((tmp_path / 'data' / 'runs').glob('*.part')) and time.time() < end:
        time.sleep(0.1)
    p.send_signal(signal.SIGINT)
    out, err = p.communicate(timeout=20)
    assert p.returncode == 130 and out == '' and 'interrupted' in err and 'Traceback' not in err, err
    got = subprocess.run([*cmd, '--json', 'show', 'long'], env=env, cwd=where, capture_output=True, text=True, timeout=30)
    assert json.loads(got.stdout)['state'] == 'cancelled', got.stderr
    assert not list((tmp_path / 'data' / 'runs').iterdir())
