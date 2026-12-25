"""Finding versions of the mod: GitHub for everybody, folders and local branches only on the local listener."""
import json, os, threading, time

import pytest

from conftest import ADD, FILES, MUL, SRC, commit, git, prod, write
from simlab import gitio
from simlab.config import OFFICIAL_OWNER as O

U = f'https://github.com/{O}/MEIOUandTaxes'
BRANCH = f'remote:{O}:v3.0-dev'


def ask(c, text, status=200):
    return c.post('/sources/resolve', {'input': text}, status)


def ready(c, id):
    c.send_json('POST', f"/sources/{id.replace('#', '%23')}/prepare", status=202)
    ev = c.events(f"/sources/{id.replace('#', '%23')}/events", lambda e, d: d['phase'] in ('done', 'failed'))
    assert ev[-1][1]['phase'] == 'done', ev
    return id


@pytest.mark.parametrize('side', ['local', 'public'])
def test_github_sources_work_on_both_sides(lab, hub, side):
    c = lab.local() if side == 'local' else lab.public()
    s = ask(c, f'{U}/pull/1')
    assert s['sha'] == hub.sha['pr1'] and s['base_sha'] == hub.sha['dev3'] and s['pr']['title'] == 'Better growth' and s['kind'] == 'pr'
    m = ask(c, '#1#merge')
    assert m['sha'] == hub.sha['merge1'] and m['base_sha'] == hub.sha['dev4'] and m['id'].endswith('#merge')
    s = ask(c, f"{U}/commit/{hub.sha['dev3']}")
    assert s['id'] == f"commit:{hub.sha['dev3']}" and s['base_sha'] == hub.sha['dev2']
    assert ask(c, hub.sha['dev3'][:9])['sha'] == hub.sha['dev3']
    assert ask(c, 'feature/slash')['sha'] == hub.sha['feature']
    assert ask(c, f'{U}/tree/feature/slash/MEIOUandTaxes1/src')['id'] == f'remote:{O}:feature/slash'
    assert ask(c, f'{U}/releases/tag/Alpha1')['sha'] == hub.sha['dev1']
    s = ask(c, f'{U}/compare/v3.0-dev...feature/slash')
    assert s['sha'] == hub.sha['feature'] and s['base_sha'] == hub.sha['dev4']
    # commit that only a fork has, by the fork's link; then the fork's branch
    s = ask(c, f"https://github.com/forker/MEIOUandTaxes/commit/{hub.sha['fork']}")
    assert s['sha'] == hub.sha['fork']
    assert ask(c, 'forker:forkwork')['sha'] == hub.sha['fork']
    for id in (f'pr:{O}:1#merge', s['id'], 'remote:forker:forkwork'):
        ready(c, id)
    lit = c.read('/literals', ref=f'pr:{O}:1#merge', q='multiply_key SF_Total', **{'def': 'Grow'})
    assert [x['value'] for x in lit['items']] == [1.3]


def test_a_push_that_is_newer_than_the_mirror(lab, hub):
    c = lab.public()
    assert ask(c, '#1')['sha'] == hub.sha['pr1']
    git(hub.work, 'checkout', '-q', '-b', 'pr2', 'v3.0-dev')
    new = commit(hub.work, prod(1.9), 'fresh')
    hub.push(O, 'pr2:refs/pull/2/head')
    hub.api[f'repos/{O}/MEIOUandTaxes/pulls/2'] = hub.pull(2, 'Fresh', 'open', new)
    assert ask(c, f'{U}/pull/2/files')['sha'] == new
    assert ask(c, new)['sha'] == new
    hub.push(O, 'pr2:refs/heads/brand-new')
    assert ask(c, f'{U}/tree/brand-new')['sha'] == new


def test_without_the_api_and_without_github(lab, hub):
    c = lab.public()
    hub.down = True                                         # rate limit: git still works
    s = ask(c, '#1')
    assert s['sha'] == hub.sha['pr1'] and s['base_sha'] == hub.sha['dev3'] and s['pr']['title'] is None
    assert ask(c, 'forker:forkwork')['sha'] == hub.sha['fork']
    assert [x['id'] for x in c.read('/sources', kind='pr')['items']] == [f'pr:{O}:1']
    ready(c, BRANCH)
    os.rename(hub.root / O, hub.root / 'gone')              # GitHub is down as well
    lab.core.sources.mirror.fetched.clear()
    s = ask(c, 'v3.0-dev')
    assert s['sha'] == hub.sha['dev4'] and any('could not refresh' in w for w in s['warnings'])
    assert c.read('/knobs', ref=BRANCH)['knobs'] is not None
    assert c.run(BRANCH)['state'] == 'done'
    assert ask(c, 'f' * 40, 502)['error'].startswith('GitHub could not')


@pytest.mark.parametrize('text', ['stranger:v3.0-dev', 'hidden:x', 'https://github.com/stranger/MEIOUandTaxes/pull/1'])
def test_only_public_forks(lab, text):
    assert 'not a public fork' in ask(lab.public(), text, 422)['error']


def test_nothing_found(lab):
    c = lab.public()
    for text in ('no-such-branch', '#77', 'abcdef1', 'a' * 40, f'{U}/tree/nope/x', '/etc', '~'):
        assert ask(c, text, 422)['error'] == 'nothing was found for this', text


def test_script_of_a_source_never_runs_and_junk_stays_out(lab):
    c = lab.public()
    ready(c, BRANCH)
    tree = next(iter((lab.cfg.data / 'src').iterdir()))
    names = {p.relative_to(tree).as_posix() for p in tree.rglob('*') if p.is_file()}
    assert 'keys.txt' in names and 'run_me.py' not in names and 'gfx/big.dds' not in names
    c.read('/source', 404, ref=BRANCH, file='../../simlab.sqlite')
    c.read('/source', 404, ref=BRANCH, file='/etc/passwd')
    s = c.read('/source', ref=BRANCH, file='common/scripted_effects/SYS-Prod_Misc.txt', **{'from': 1, 'to': 2})
    assert s['lines'] == ['Grow = {', '\tmultiply_key = { lhs = SF_Total value = 1.1 }']


def test_tree_with_links_and_strange_names(lab, hub):
    root = hub.work / SRC
    os.symlink('/etc/passwd', root / 'events/evil.txt')
    git(hub.work, 'checkout', '-q', '-b', 'evil')
    commit(hub.work, {'events/a b.txt': 'x = 1\n'}, 'evil')
    hub.push(O, 'evil')
    c = lab.public()
    ask(c, 'evil')
    ready(c, f'remote:{O}:evil')
    tree = lab.cfg.data / 'src' / lab.core.sources.tree(f'remote:{O}:evil', False)
    assert not (tree / 'events/evil.txt').exists() and not (tree / 'events/evil.txt').is_symlink() and (tree / 'events/a b.txt').exists()


def test_diff_between_two_versions(lab, hub):
    c = lab.public()
    a, b = f'pr:{O}:1', f"commit:{hub.sha['dev3']}"
    ask(c, '#1')
    ready(c, a), ready(c, b)
    d = c.read(f'/sources/{a}/diff', against=b)
    x = d['literals'][0]
    assert {**d, 'literals': len(d['literals'])} == {'files': ['common/scripted_effects/SYS-Prod_Misc.txt'], 'literals': 1, 'counts': {'changed': 1, 'new': 0, 'gone': 0}, 'script_changes': False}
    assert (x['id'], x['from'], x['to'], x['key'], x['def']) == (MUL, 1.1, 1.3, 'SF_Total', 'Grow')
    ready(c, BRANCH)
    assert c.read(f'/sources/{BRANCH}/diff', against=b)['script_changes'] is True


def test_diff_as_a_patch(lab, hub):
    """`git apply` turns the other version into this one; the files a sim writes and people cannot read stay out"""
    names = {'events/new one.txt': 'a = 1\n', 'events/00-POP_Init-0.txt': 'x = 2\n', 'common/scripted_effects/SYS-Prod_Misc.txt': None}
    git(hub.work, 'checkout', '-q', '-B', 'two')
    old = git(hub.work, 'show', 'HEAD:MEIOUandTaxes1/src/common/scripted_effects/SYS-Prod_Misc.txt')
    names['common/scripted_effects/SYS-Prod_Misc.txt'] = old + '\n# a line at the end without its end'
    commit(hub.work, names, 'two')
    hub.push(O, 'two')
    c = lab.public()
    ask(c, 'two')
    ready(c, f'remote:{O}:two'), ready(c, BRANCH)
    p = c.read(f'/sources/remote:{O}:two/diff', **{'against': BRANCH, 'as': 'patch'}).content
    assert b'a/MEIOUandTaxes1/src/events/new one.txt' in p and b'POP_Init' not in p
    git(hub.work, 'checkout', '-q', '--detach', hub.sha['dev'] if 'dev' in hub.sha else 'HEAD~1')
    (hub.work / 'p.patch').write_bytes(p)
    git(hub.work, 'apply', '--check', 'p.patch')
    same = c.read(f'/sources/{BRANCH}/diff', **{'against': BRANCH, 'as': 'patch'})
    assert same.content == b''


def test_not_prepared_yet(lab):
    c = lab.public()
    ask(c, 'v3.0-dev')
    assert c.read('/knobs', 409, ref=BRANCH)['code'] == 'not_prepared'


def test_an_update_reads_known_versions_again(lab):
    c = lab.public()
    id = ask(c, 'v3.0-dev')['id']
    ready(c, id)
    trees, reader = lab.core.trees, lab.core.jobs.reader
    [tree] = [r['key'] for r in lab.core.db.all('select key from trees')]
    meta = trees.meta / tree
    assert not trees.outdated(reader)
    good, before = (meta / 'knobs.json').read_bytes(), (meta / 'keys.json').stat().st_mtime_ns
    lab.stop()
    (meta / 'knobs.json').write_text('{"knobs": []}')
    (meta / 'ready').write_text('')                             # as the first program versions left it
    lab.start()
    end = time.time() + 20
    while lab.core.trees.outdated(reader):
        assert time.time() < end
        time.sleep(0.05)
    assert (meta / 'knobs.json').read_bytes() == good
    now = (meta / 'keys.json').stat().st_mtime_ns
    assert now != before
    lab.stop()
    lab.start()
    lab.public('Another').read('/knobs', ref=BRANCH)            # the same program again: nothing to do
    assert (meta / 'keys.json').stat().st_mtime_ns == now


# ---- folders and local branches
def test_folder_with_uncommitted_edits(lab, tmp_path):
    c = lab.local()
    p, sha = lab.checkout(tmp_path)
    f = c.post('/folders', {'path': str(p), 'label': 'mine'})
    assert f['kind'] == 'folder' and f['dirty'] and f['sha'] == sha and f['base_sha'] == sha
    r = c.run(f['id'])
    assert r['state'] == 'done' and r['visibility'] == 'local'
    ready(c, f['id'])
    assert [x['value'] for x in c.read('/literals', ref=f['id'], q='multiply_key SF_Total', **{'def': 'Grow'})['items']] == [1.88]
    repo = c.post('/repos', {'path': str(p)})
    b = next(s for s in c.read('/sources', kind='local_branch')['items'] if s['label'] == 'secret-branch')
    assert b['id'] == f"local:{repo['id']}:secret-branch" and b['sha'] == sha
    r = c.run(b['id'], overrides=[{'target': ADD, 'op': 'scale', 'value': 1.5}])
    patch = c.read(f"/runs/{r['id']}/export/patch").text
    assert '-\tchange_key = { lhs = SF_Total value = 2 } # two\n+\tchange_key = { lhs = SF_Total value = 3 } # two\n' in patch
    git(p, 'checkout', '-q', '.')
    (tmp_path / 'x.patch').write_text(patch, newline='')
    git(p, 'apply', str(tmp_path / 'x.patch'))
    assert not git(lab.cfg.data / 'mirror.git', 'for-each-ref', '--contains', sha) if lab.core.sources.mirror.sha(sha) else True
    # a clean folder has the content of its commit: same tree, nothing stored twice
    git(p, 'checkout', '-q', '.')
    s, key = lab.core.sources.freeze(f['id'], True)
    assert key == lab.core.sources.tree_of_sha(sha) and not s['dirty']


def test_folder_snapshot_is_isolated(make_lab, tmp_path, monkeypatch):
    monkeypatch.setenv('MOCK_ITER', '0.15')
    lab = make_lab()
    c = lab.local()
    p, _ = lab.checkout(tmp_path)
    f = c.post('/folders', {'path': str(p)})
    one = c.run(f['id'], wait=False)
    write(p, prod(9.5))                                     # edited while it runs
    two = c.run(f['id'], wait=False)
    a, b = c.until(one['id']), c.until(two['id'])
    assert (a['state'], b['state']) == ('done', 'done') and a['source']['snapshot'] != b['source']['snapshot']
    for r, v in ((a, 1.88), (b, 9.5)):
        assert c.read('/literals', ref=f"run:{r['id']}", q='multiply_key SF_Total', **{'def': 'Grow'})['items'][0]['value'] == v
        assert c.read('/literals', ref=f"{f['id']}@{r['source']['snapshot']}", q='multiply_key SF_Total', **{'def': 'Grow'})['items'][0]['value'] == v
    # the user's files are never linked into our store
    tree = lab.cfg.data / 'src' / a['source']['snapshot'] / 'keys.txt'
    assert tree.stat().st_ino != (p / SRC / 'keys.txt').stat().st_ino


def test_links_out_of_a_folder_are_not_followed(lab, tmp_path):
    c = lab.local()
    p = tmp_path / 'linked'
    write(p, FILES)
    (tmp_path / 'secret.txt').write_text('top = 1')
    os.symlink(tmp_path / 'secret.txt', p / SRC / 'events/SYS-x.txt')
    os.symlink(tmp_path, p / SRC / 'decisions')
    f = c.post('/folders', {'path': str(p / SRC)})
    r = c.run(f['id'])
    files = lab.core.trees.files(r['source']['snapshot'])
    assert 'events/SYS-x.txt' not in files and not any(k.startswith('decisions') for k in files)
    assert any('left out' in w for w in r['source']['warnings'])


def test_folder_that_is_no_mod(lab, tmp_path):
    c = lab.local()
    for path in (str(tmp_path), 'relative/path', '/nowhere/at/all', 'x\0y', 5, None):
        c.post('/folders', {'path': path}, 422)
    c.post('/repos', {'path': str(tmp_path)}, 422)


def test_folder_picker_and_setup(lab, tmp_path):
    c = lab.local()
    lab.checkout(tmp_path)
    d = c.read('/fs/list', path=str(tmp_path))
    assert {x['name']: x['meiou'] for x in d['dirs']}['checkout'] is True and d['parent'] == str(tmp_path.parent)
    c.read('/fs/list', 422, path='relative')
    game = tmp_path / 'game'
    for f in ('common/x', 'map/default.map', 'eu4.exe'):
        (game / f).parent.mkdir(parents=True, exist_ok=True)
        (game / f).write_text('')
    c.post('/setup', {'eu4': str(tmp_path)}, 422)
    assert c.post('/setup', {'eu4': str(game / 'eu4.exe')})['eu4'] == {'path': str(game), 'ok': True}
    assert json.loads((tmp_path / 'config.json').read_text())['eu4'] == str(game)
    assert c.post('/setup', {'owner': 'Somebody'})['owner'] == 'Somebody' and c.read('/me')['name'] == 'Somebody'


def test_same_name_here_and_on_github(lab, tmp_path, hub):
    c, v = lab.local(), lab.public()
    p, _ = lab.checkout(tmp_path)
    git(p, 'checkout', '-qf', 'v3.0-dev')
    mine = commit(p, prod(5), 'mine only')
    c.post('/repos', {'path': str(p)})
    s = ask(c, 'v3.0-dev')
    assert s['id'] == BRANCH and s['sha'] == hub.sha['dev4'] and s['alternatives'] == ['local:checkout:v3.0-dev']
    kinds = {x['kind'] for x in c.read('/sources', q='v3.0-dev')['items']}
    assert {'remote_branch', 'local_branch'} <= kinds
    s = ask(v, 'v3.0-dev')
    assert s['id'] == BRANCH and s['warnings'] == [] and 'alternatives' not in s
    assert ask(c, mine)['id'] == f'commit:{mine}'
    ask(v, mine, 422)
    v.read(f'/sources/commit:{mine}', 404)


def test_disk_quota_drops_the_oldest_unused_tree(lab, hub):
    c = lab.public()
    ready(c, BRANCH)
    ask(c, 'feature/slash')
    ready(c, f'remote:{O}:feature/slash')
    a, b = (lab.core.sources.tree_of_sha(hub.sha[k]) for k in ('dev4', 'feature'))
    lab.core.db.run('update trees set last_used=? where key=?', time.time() - 999, a)
    lab.core.trees.hold(b)
    lab.core.trees.clean(1)
    assert not lab.core.trees.has(a) and lab.core.trees.has(b)
    assert (lab.core.trees.path(b) / 'keys.txt').read_text() == FILES['keys.txt']
    assert all(p.stat().st_nlink > 1 for p in lab.core.trees.store.rglob('*') if p.is_file())
    lab.core.trees.release(b)
    c.read('/knobs', 409, ref=BRANCH)
    ready(c, BRANCH)


def test_numbers_are_compared_line_by_line():
    """an inserted block must not make everything behind it look changed; what is new, gone and changed stands apart"""
    from simlab import literals
    old = 'Eff = {\n' + ''.join(f'\tif = {{ limit = {{ has = {k} }} change_key = {{ lhs = Power value = {v} }} }}\n' for k, v in zip('abcd', (0.1, -0.2, 0.3, 0.4))) + '\tGet = { Food=0.5 Life=0.5 }\n\tx = { lhs = Old value = 7 }\n}\n'
    new = old.replace('\tif = { limit = { has = b }', '\tif = { limit = { has = new } change_key = { lhs = Power value = 0.9 } }\n\tif = { limit = { has = b }').replace('value = 0.4', 'value = 0.45').replace('Food=0.5', 'Food=0.6').replace('\tx = { lhs = Old value = 7 }\n', '')

    def make(text):
        x = literals.Literals.__new__(literals.Literals)
        x.rows = [(*r, 1) for r in literals.scan(text, 'f.txt')]
        x.by_id, x.nth = {r[0]: r for r in x.rows}, {}
        for r in x.rows:
            x.nth[r[0]] = sum(o[3] == r[3] and o[5] < r[5] for o in x.rows)
        return x
    d = literals.changes(make(new), make(old), ['f.txt'])
    assert [(x['key'], x['from'], x['to']) for x in d] == [('Power', 0.4, 0.45), ('Food', 0.5, 0.6), ('Power', None, 0.9), ('Old', 7.0, None)]
    r = make('E = {\n\t1 = { a = { lhs = X value = 3 } a = { lhs = Y value = 4.5 } }\n\tCall = { Food=1 Life=1 }\n}\n')
    items = [r.item(x) for x in r.rows]
    assert [(i['key'], i['stmt'][i['at']:].startswith(i['text'])) for i in items] == [('X', True), ('Y', True), ('Food', True), ('Life', True)]
    assert items[0]['at'] != items[1]['at'] and items[2]['at'] < items[3]['at']


def test_long_lines_and_classes_have_their_own_names(tmp_path):
    """the 13th statement of a long line, and the same argument of a call for two classes, are told apart"""
    from simlab import literals
    f = tmp_path / 'events/00-Province_Setup.txt'
    f.parent.mkdir()
    line = ' '.join(f'set_key = {{ lhs = Land_Key{i} value = {i}.5 }}' for i in range(20))
    call = ''.join(f'\tGet = {{\n\t\tclass = {c} # not {{ this\n\t\tFood=0.5 Life=1\n\t}}\n' for c in ('SF', 'NM'))
    f.write_text(f'country_event = {{\n\tid = setup.1\n\t1 = {{ {line} }}\n{call}}}\n')
    literals.build(tmp_path, tmp_path / 'l.gz')
    x = literals.Literals(tmp_path / 'l.gz')
    r = x.search('12.5')['items'][0]
    assert (r['key'], r['stmt'], r['stmt'][r['at']:][:4]) == ('Land_Key12', 'set_key = { lhs = Land_Key12 value = 12.5 }', '12.5')
    assert [(i['key'], i['of']) for i in x.search('Get.')['items']] == [('Food', 'SF'), ('Life', 'SF'), ('Food', 'NM'), ('Life', 'NM')]
    assert [i['key'] for i in x.search('nm food')['items']][0] == 'Food' and x.search('nm food')['items'][0]['of'] == 'NM'


def test_an_id_before_the_first_download_has_ended(make_lab, monkeypatch):
    """the command line asks for a complete id at once: "unknown source" on a server that had just started"""
    real = gitio.git

    def slow(repo, *args, **kw):
        if 'fetch' in args:
            time.sleep(1)
        return real(repo, *args, **kw)
    monkeypatch.setattr(gitio, 'git', slow)
    c = make_lab().public()
    assert c.read(f'/sources/{BRANCH}')['id'] == BRANCH
    begun = time.time()
    assert c.read(f'/sources/remote:{O}:nothing', 404)['error'] == 'unknown source' and time.time() - begun < 0.9         # now it is known what there is


def test_a_failure_is_told_even_when_its_task_is_still_listed(lab):
    c, jobs = lab.public(), lab.core.jobs
    s = ask(c, 'feature/slash')
    jobs.prep_state[s['sha']] = {'phase': 'failed', 'progress': 0, 'error': 'broken'}
    jobs.shared_tasks[f"prepare:{s['sha']}"] = None
    threading.Timer(1, jobs.shared_tasks.pop, [f"prepare:{s['sha']}"]).start()
    assert c.events(f"/sources/{s['id']}/events", lambda e, d: d['phase'] == 'failed', 5)[-1][1]['error'] == 'broken'
