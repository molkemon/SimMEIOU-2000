"""Saved games of EU4: reading a small one made up here, finding the version of MEIOU it fits, and who may open them"""
import importlib.util, io, json, os, zipfile

import pytest

from conftest import commit, git
from simlab import savegame as S
from simlab.gitio import GitError
from simlab.config import OFFICIAL_OWNER as O, ROOT

spec = importlib.util.spec_from_file_location('popinit_of_the_save_tests', ROOT / 'tools/popinit.py')
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)
CLASSES = ('SF', 'NM', 'RE', 'NO', 'BG', 'CL')
KEYS = ['Class_Total', 'ID_Prov', *(f'{c}_Total' for c in CLASSES), 'TN_ProvPrc1', 'Modi_AutonomyNO', *(f'Filler_{n}' for n in range(60))]
KEYS_TXT = ''.join(f'{k} : k{n:03}\n' for n, k in enumerate(KEYS))
CODE = {k: f'k{n:03}' for n, k in enumerate(KEYS)}


def province(id, owner, people, history='', odd=''):
    v = {'Class_Total': people, 'ID_Prov': id, **{f'{c}_Total': people / 8 for c in CLASSES}, 'SF_Total': people * 3 / 8, 'TN_ProvPrc1': 2.5, 'Modi_AutonomyNO': 1, **{f'Filler_{n}': n for n in range(60)}}
    rows = ''.join(f'\t\t\t{CODE[k]}={x:.3f}\n' for k, x in v.items())
    own = f'\t\towner="{owner}"\n\t\tcontroller="{owner}"\n' if owner else ''
    return (f'-{id}={{\n\t\tflags={{\n\t\t\towner=1.1.1\n\t\t}}\n\t\tvariables={{\n{rows}\t\t\texport=1.000\n{odd}\t\t}}\n\t\tname="P"\n{own}\t\tcultures={{\n\t\t\towner="XXX"\n\t\t}}\n'
            f'\t\tculture=swedish\n\t\treligion=catholic\n\t\tlocal_autonomy=25.500\n\t\thistory={{\n{history}\t\t}}\n\t}}\n')


PAST = ('\t\t\towner="SWE"\n\t\t\tculture=swedish\n\t\t\treligion=norse\n\t\t\t1356.12.31={\n\t\t\t\towner="DAN"\n\t\t\t}\n\t\t\t1400.5.2={\n\t\t\t\treligion=catholic\n\t\t\t\tcontroller={\n\t\t\t\t\ttag="REB"\n\t\t\t\t}\n\t\t\t}\n'
        '\t\t\t1410.1.1={\n\t\t\t\towner="NOR"\n\t\t\t}\n\t\t\t1410.1.1={\n\t\t\t\towner="SWE"\n\t\t\t}\n')
META = 'EU4txt\ndate=1454.1.11\nsave_game="x.eu4"\nplayer="SWE"\ndisplayed_country_name="Sweden"\nmods_enabled_names={\n {\n\t\tfilename="mod/MEIOU_dev.mod"\n\t\tname="MEIOU and Taxes v3.0"\n\t}\n}\n'


def text(odd=''):
    land = ''.join(f'\t{t}={{\n\t\tname="{t}"\n\t\tcolors={{\n\t\t\tmap_color={{\n\t\t\t\t1 2 3 \n\t\t\t}}\n\t\t\tcountry_color={{\n\t\t\t\t{n} 20 255 \n\t\t\t}}\n\t\t}}\n\t\tvariables={{\n\t\t\t{CODE["Class_Total"]}={n}.000\n\t\t}}\n\t}}\n' for n, t in ((7, 'SWE'), (8, 'DAN')))
    return ('EU4txt\ndate=1454.1.11\nprovinces={\n' + province(1, 'SWE', 80, PAST, odd) + province(2, 'DAN', 8, '\t\t\towner="SWE"\n') + province(3, '', 0.8) + '}\ncountries={\n\t---={\n\t\tgovernment_rank=1\n\t}\n' + land + '}\nactive_advisors={\n}\n').encode('cp1252')


def packed(game=None, meta=META):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('meta', meta)
        z.writestr('gamestate', game if game is not None else text())
    return b.getvalue()


def names(t=KEYS_TXT):
    return P.parse_keys(t)


def test_what_a_save_says():
    prov, land, politics = S.read(text(), names())
    assert prov['ids'] == [1, 2, 3] and prov['cols']['Class_Total'].tolist() == [80, 8, 0.8] and prov['cols']['local_autonomy'].tolist() == [25.5] * 3 and prov['unknown'] == 1
    assert land['ids'] == ['SWE', 'DAN'] and land['cols']['Class_Total'].tolist() == [7, 8]
    assert politics['provinces'] == {'1': ['SWE', 'swedish', 'catholic', 'SWE'], '2': ['DAN', 'swedish', 'catholic', 'DAN'], '3': ['', 'swedish', 'catholic', '']}
    one = [x[1:] for x in politics['history']['owner'] if x[0] == 1]
    assert one == [[0, 'SWE'], [13561231, 'DAN'], [14100101, 'NOR'], [14100101, 'SWE']]                              # two changes of one day: the last word counts
    assert [x[1:] for x in politics['history']['owner'] if x[0] == 2] == [[0, 'SWE'], [None, 'DAN']]                   # what the history does not say has no date
    assert [x[1:] for x in politics['history']['religion'] if x[0] == 1] == [[0, 'norse'], [14000502, 'catholic']]


def test_strange_values_do_not_stop_it():
    prov, _, _ = S.read(text(f'\t\t\t{CODE["Filler_1"]}=1.-IND\n'), names())
    assert prov['cols']['Class_Total'][0] == 80


def test_the_version_that_fits():
    rows = S.sample(text())
    assert [id for id, _ in rows] == [1, 2, 3] and S.fit(rows, names()) > 0.98
    moved = '\n'.join(f'{k} : k{n + 1:03}' for n, k in enumerate(KEYS))                                                # the same names one code further
    assert S.fit(rows, names(moved)) < 0.6 and S.fit(rows, names('Other : zzz\n')) < 0.1 and S.fit([], names()) == 0


@pytest.mark.parametrize('data, say', [(b'PK\x03\x04broken', 'damaged'), (b'hello world', 'no saved game'), (b'EU4binxxxx', 'ironman'), (packed(b'EU4bin\0\1'), 'ironman'), (packed(b'EU4txt\nnothing=1\n'), 'no provinces')])
def test_files_that_are_none(tmp_path, data, say):
    f = tmp_path / 'x.eu4'
    f.write_bytes(data)
    with pytest.raises(S.Unreadable, match=say):
        S.peek(f), S.read(S.text_of(f, 'gamestate'), names())


def test_the_list(tmp_path):
    for n, x in enumerate(('old_autosave.eu4', 'Mine.eu4', 'autosave.eu4', 'notes.txt', 'sub/Deep.eu4')):
        (tmp_path / x).parent.mkdir(exist_ok=True)
        (tmp_path / x).write_bytes(packed())
        os.utime(tmp_path / x, (1000 + n, 1000 + n))
    got = S.saves({'Linux': tmp_path})
    assert [(x['folder'], x['name'], x['auto']) for x in got] == [('sub', 'Deep', False), ('', 'autosave', True), ('', 'Mine', False), ('', 'old_autosave', True)]


@pytest.fixture
def game(hub, make_lab, tmp_path, monkeypatch):
    """a server whose v3.0-dev has the keys of the save, and a folder with saves"""
    git(hub.work, 'checkout', '-q', '-B', 'v3.0-dev', 'v3.0-dev')
    commit(hub.work, {'keys.txt': KEYS_TXT, 'vars.txt': '\n'.join(KEYS) + '\n'}, 'keys')
    hub.push(O, 'v3.0-dev')
    d = tmp_path / 'docs' / 'save games'
    d.mkdir(parents=True)
    (d / 'autosave.eu4').write_bytes(packed())
    monkeypatch.setattr(S, 'places', lambda: {'Linux': d})
    return make_lab(), d


def test_open_and_look(game):
    lab, d = game
    c = lab.local()
    c.post('/refs/fetch')
    x, = c.read('/saves')['items']
    assert (x['name'], x['auto'], x['date'], x['country'], x['meiou'], x['run']) == ('autosave', True, '1454.1.11', 'Sweden', True, None)
    r = c.until(c.post('/saves', {'newest': 'auto'})['id'])
    assert r['state'] == 'done', r['error']
    assert r['name'] == 'Sweden, 11 January 1454' and r['save']['date'] == '1454.1.11' and r['visibility'] == 'local' and r['ingame'] is True and 'path' not in json.dumps(r['save'])
    assert c.read('/saves')['items'][0]['run'] == r['id'] and r['id'] not in [y['id'] for y in c.read('/runs')]        # a list of its own
    q = c.read(f"/runs/{r['id']}/query", scope='province', keys='Class_Total,local_autonomy')
    assert q['totals']['Class_Total']['max'] == 80
    p = c.read(f"/runs/{r['id']}/politics")
    assert p['day'] == 14540111 and p['countries']['SWE'] == {'color': '#010203'} and p['provinces']['1'][0] == 'SWE'
    assert not list(lab.core.jobs.runs_dir.glob('*.eu4'))                                                             # no copy of the save stays
    assert c.post('/saves', {'path': x['path']})['id'] == r['id']                                                    # known by its content
    c.read(f"/runs/{r['id']}/export/popinit", 422)
    # only what the list shows, nothing else of this machine
    for bad in ('/etc/passwd', str(d / '..' / 'x.eu4'), str(d)):
        c.post('/saves', {'path': bad}, 404)
    c.post('/saves', {}, 422)
    r = c.request('POST', '/saves/upload?name=../../evil.eu4', content=packed(meta=META.replace('1454.1.11', '1455.2.3')), headers={'Content-Type': 'application/octet-stream'})
    assert r.status_code == 200 and c.until(r.json()['id'])['save']['file'] == 'evil.eu4'
    for odd in ('..', '\U0001f600' * 100, ''):
        assert c.request('POST', '/saves/upload', params={'name': odd}, content=packed(), headers={'Content-Type': 'application/octet-stream'}).status_code == 200
    assert not list(lab.core.jobs.runs_dir.glob('*.eu4')) and not list(lab.core.jobs.runs_dir.parent.rglob('evil.eu4'))


def test_a_save_of_an_old_version(game, hub):
    """MEIOU has moved its variables since: the version of that time is found"""
    lab, d = game
    old = git(hub.work, 'rev-parse', 'HEAD')
    for n in (1, 2):
        commit(hub.work, {'keys.txt': 'New_One : k000\n' * n + ''.join(f'{k} : k{i + n:03}\n' for i, k in enumerate(KEYS))}, f'moved {n}')
    hub.push(O, 'v3.0-dev')
    os.utime(d / 'autosave.eu4', (2_000_000_000, 2_000_000_000))                                                     # copied lately: its time says nothing
    c = lab.local()
    c.post('/refs/fetch')
    r = c.until(c.post('/saves', {'newest': 'auto'})['id'])
    assert r['state'] == 'done' and r['sha'] == old and c.read(f"/runs/{r['id']}/query", scope='province', keys='Class_Total')['totals']['Class_Total']['max'] == 80


def test_a_save_of_another_mod(game):
    lab, d = game
    c = lab.local()
    c.post('/refs/fetch')
    (d / 'x.eu4').write_bytes(packed(text().replace(CODE['ID_Prov'].encode() + b'=', b'zz9=')))
    assert 'no version of MEIOU' in c.post('/saves', {'path': str(d / 'x.eu4')}, 422)['error']


def test_visitors_never_see_saves(game):
    lab, _ = game
    c = lab.local()
    c.post('/refs/fetch')
    id = c.until(c.post('/saves', {'newest': 'any'})['id'])['id']
    v = lab.public()
    v.read('/saves', 404)
    v.send_json('POST', '/saves', {'newest': 'any'}, 405)
    for x in ('', '/politics', '/index'):
        v.read(f'/runs/{id}{x}', 404)
    r = v.request('POST', '/saves/upload?name=x.eu4', content=packed(), headers={'Content-Type': 'application/octet-stream'})
    assert r.status_code in (404, 405, 415)
    r = c.request('POST', '/runs', content=packed(), headers={'Content-Type': 'application/octet-stream'})             # only that one address takes files
    assert r.status_code == 415
    r = c.request('POST', '/saves/upload', content=packed(), headers={'Content-Type': 'application/octet-stream', 'Origin': 'https://evil.example', 'Sec-Fetch-Site': 'cross-site'})
    assert r.status_code == 403


def test_command_line(game):
    from test_cli import Cli
    lab, _ = game
    lab.local().post('/refs/fetch')
    sm = Cli('--server', f'http://127.0.0.1:{lab.cfg.port}')
    assert [x['name'] for x in sm(['saves'])['items']] == ['autosave']
    r = sm(['saves', '--open'])
    assert r['name'] == 'Sweden, 11 January 1454' and sm(['saves', '--open', 'AUTO'])['run'] == r['run']
    assert sm(['query', r['run'], 'Class_Total', '--scope', 'province'])['totals']['Class_Total']['max'] == 80
    assert 'no save has' in sm(['saves', '--open', 'nothing'], 3)['error']


def test_a_line_more_in_the_middle_is_noticed():
    """the names at the beginning still fit, those behind the new line do not"""
    keys = [*KEYS[:12], 'Infra_Pathing', 'Land_AvgTemp', *(f'More_{n}' for n in range(20)), 'pv_ce', 'Coord_X']
    good = {f'k{n:03}': k for n, k in enumerate(keys)}
    v = {'Class_Total': 80, 'ID_Prov': 1, **{f'{c}_Total': 10 for c in CLASSES}, 'SF_Total': 30, 'TN_ProvPrc1': 2.5, 'Modi_AutonomyNO': 1, 'Infra_Pathing': 3, 'Land_AvgTemp': 7.5, 'pv_ce': 55, 'Coord_X': 2900.5}
    rows = [(1, {c: v.get(k, 777.7) for c, k in good.items()})]
    bad = {c: k for c, k in zip(good, [*keys[:14], 'New', *keys[14:-1]])}
    assert S.fit(rows, good) == 1 and S.fit(rows, bad) < 0.95


def test_a_country_that_changes_its_tag_takes_its_land_along():
    own = [[1, 0, 'DEN'], [2, 0, 'DEN'], [2, 13800101, 'SWE'], [3, 0, 'NOR'], [3, 14000101, 'KAL'], [1, None, 'KAL']]
    got = S.renamed(own, [(13931003, 'DEN', 'KAL')])
    assert [x for x in got if x[0] == 1] == [[1, 0, 'DEN'], [1, 13931003, 'KAL']] and [x for x in got if x[0] == 2] == [[2, 0, 'DEN'], [2, 13800101, 'SWE']]
    assert [x for x in got if x[0] == 3] == [[3, 0, 'NOR'], [3, 14000101, 'KAL']]
    game = text().replace(b'\tDAN={\n\t\tname="DAN"\n', b'\tDAN={\n\t\tname="DAN"\n\t\thistory={\n\t\t\t1390.2.3={\n\t\t\t\tdecision="x"\n\t\t\t\tchanged_tag_from="SWE"\n\t\t\t}\n\t\t}\n')
    assert [x for x in S.read(game, names())[2]['history']['owner'] if x[0] == 2] == [[2, 0, 'SWE'], [2, 13900203, 'DAN']]


def test_nobody_is_no_country():
    assert S.read(text().replace(b'owner="DAN"', b'owner="---"'), names())[2]['provinces']['2'][0] == ''


def test_opened_twice_at_once_and_again_after_a_failure(game, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    lab, d = game
    c = lab.local()
    c.post('/refs/fetch')
    with ThreadPoolExecutor(4) as pool:
        ids = {r['id'] for r in pool.map(lambda _: lab.local().post('/saves', {'newest': 'auto'}), range(4))}
    assert len(ids) == 1 and c.until(*ids)['state'] == 'done'
    c.send_json('PATCH', f'/runs/{next(iter(ids))}', {'visibility': 'shared'}, 422)
    c.send_json('PATCH', f'/runs/{next(iter(ids))}', {'name': 'my war'})
    import shutil
    for x in lab.core.jobs.runs_dir.iterdir():
        shutil.rmtree(x)                                                                                             # as if the disk had been needed
    assert c.read('/saves')['open'] == [] and c.read('/saves')['items'][0]['run'] is None
    r = c.until(c.post('/saves', {'newest': 'auto'})['id'])
    assert r['state'] == 'done' and r['name'] == 'my war' and c.read(f"/runs/{r['id']}/politics")['day'] == 14540111


def test_odd_files_do_not_spoil_the_list(game):
    lab, d = game
    b = bytearray(packed())
    b[6] |= 1                                                                                                        # says that it has a password
    b[b.rindex(b'PK\x01\x02') + 8] |= 1
    b[b.index(b'PK\x01\x02') + 8] |= 1
    (d / 'locked.eu4').write_bytes(bytes(b))
    (d / 'month13.eu4').write_bytes(packed(meta=META.replace('1454.1.11', '1454.13.11')))
    c = lab.local()
    got = {x['name']: x for x in c.read('/saves')['items']}
    assert 'error' in got['locked'] and 'error' in got['month13'] and got['autosave']['meiou']
    c.post('/refs/fetch')
    c.post('/saves', {'path': str(d / 'month13.eu4')}, 422)
    assert not list(lab.core.jobs.runs_dir.glob('*.eu4'))


def test_several_installed_games(tmp_path, monkeypatch):
    """the Windows version first, also when it has no save; the same folder reached twice counts once"""
    home, docs = tmp_path / 'home', 'Paradox Interactive/Europa Universalis IV/save games'
    steam, other = home / '.local/share/Steam', tmp_path / 'disk'
    pfx = 'steamapps/compatdata/236850/pfx/drive_c/users/steamuser/Documents'
    for p in (steam / pfx, other / pfx, home / '.local/share'):
        (p / docs).mkdir(parents=True)
    (home / '.steam').mkdir()
    (home / '.steam/steam').symlink_to(steam, target_is_directory=True)
    monkeypatch.setattr(S.Path, 'home', lambda: home)
    monkeypatch.setattr(S, 'steam_folders', lambda: [home / '.steam/steam', steam, other])
    got = S.places()
    assert list(got) == ['Windows (Proton)', 'Windows (Proton) #2', 'Linux'] and got['Linux'] == home / '.local/share' / docs
    (got['Linux'] / 'autosave.eu4').write_bytes(packed())
    (got['Windows (Proton)'] / 'mine.eu4').write_bytes(packed())
    assert {x['name']: x['install'] for x in S.saves()} == {'autosave': 'Linux', 'mine': 'Windows (Proton)'}
    assert len(S.saves(most=1)) == 2                                                                                 # many saves of one do not hide the other's
    if os.name == 'nt':
        return
    mods = got['Windows (Proton)'].parent / 'mod'                                                                    # paths as Windows writes them
    mods.mkdir()
    for name, path in (('a', 'C:/users/steamuser/Documents/x'), ('b', f'Z:{tmp_path}/y'), ('c', 'mod/z')):
        (mods / f'{name}.mod').write_text(f'name="{name}"\npath="{path}"\n')
    real = os.path.realpath
    assert S.mod_folders(['mod/a.mod', 'mod/b.mod', 'mod/c.mod']) == [S.Path(real(x)) for x in (steam / pfx / 'x', tmp_path / 'y', mods / 'z')]


def test_the_default_game_counts(game, monkeypatch):
    from test_cli import Cli
    lab, d = game
    win = d.parent / 'win'
    win.mkdir()
    monkeypatch.setattr(S, 'places', lambda: {'Windows (Proton)': win, 'Linux': d})
    c = lab.local()
    c.post('/refs/fetch')
    assert [x['name'] for x in c.read('/saves')['installs']] == ['Windows (Proton)', 'Linux']
    assert c.until(c.post('/saves', {'newest': 'auto'})['id'])['save']['date'] == '1454.1.11'                          # none there yet: the other one
    (win / 'autosave.eu4').write_bytes(packed(meta=META.replace('1454.1.11', '1455.2.3')))
    os.utime(win / 'autosave.eu4', (1000, 1000))                                                                      # older, but of the default game
    assert c.until(c.post('/saves', {'newest': 'auto'})['id'])['save']['date'] == '1455.2.3'
    sm = Cli('--server', f'http://127.0.0.1:{lab.cfg.port}')
    assert sm(['saves', '--open', 'autosave'])['save']['date'] == '1455.2.3' and sm(['saves', '--open', 'linux/auto'])['save']['date'] == '1454.1.11'


def test_games_without_meiou_are_left_out(game):
    lab, d = game
    (d / 'old_autosave.eu4').write_bytes(packed(meta=META.replace('MEIOU and Taxes v3.0', 'Anbennar')))
    os.utime(d / 'autosave.eu4', (1000, 1000))                                                                        # the other one is newer
    c = lab.local()
    c.post('/refs/fetch')
    assert [x['name'] for x in c.read('/saves')['items']] == ['autosave']
    assert c.until(c.post('/saves', {'newest': 'auto'})['id'])['save']['file'] == 'autosave.eu4'


def test_right_after_the_first_start(game, monkeypatch):
    """nothing was loaded from GitHub yet: a save waits for it, and says so when it cannot be reached"""
    lab, _ = game
    c, mirror = lab.local(), lab.core.sources.mirror
    c.post('/refs/fetch')                                                                                             # so that the server's own first look is over
    for ref in mirror.git('for-each-ref', '--format=%(refname)', f'refs/r/{O}').decode().split():
        mirror.git('update-ref', '-d', ref)
    mirror.fetched.clear()
    assert not lab.core.sources.fetched()

    def gone(*a, **k):
        raise GitError('no network')
    with monkeypatch.context() as m:
        m.setattr(mirror, 'refresh', gone)
        assert 'could not be loaded from GitHub' in c.post('/saves', {'newest': 'auto'}, 422)['error']
    r = c.until(c.post('/saves', {'newest': 'auto'})['id'])
    assert r['state'] == 'done' and lab.core.sources.fetched()
