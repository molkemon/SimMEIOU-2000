"""Sources made to do harm: by a stranger's fork or pull request, or a downloaded folder."""
import io, json, os, subprocess, sys, time
from pathlib import Path

import pytest

from conftest import FILES, GIT_ENV, commit, git, write
from simlab import gitio, literals, pdxsource, static_map
from simlab.config import OFFICIAL_OWNER as O
from simlab.errors import Fail

BRANCH = f'remote:{O}:v3.0-dev'


def raw(repo, *args, data=None):
    return subprocess.run(['git', '-C', str(repo), *args], input=data, capture_output=True, check=True, env={**os.environ, **GIT_ENV}).stdout.decode().strip()


def hand_made(repo, name, common, top=None):
    """a commit whose src/common is the tree object `common`"""
    def tree(*rows):
        return raw(repo, 'mktree', data=''.join(f'{mode} {kind} {oid}\t{path}\n' for mode, kind, oid, path in rows).encode())
    blob = raw(repo, 'hash-object', '-w', '--stdin', data=b'A : aaa\n')
    src = tree(('100644', 'blob', blob, 'keys.txt'), ('040000', 'tree', tree(('100644', 'blob', blob, 'a.txt')), 'events'), ('040000', 'tree', common, 'common'))
    sha = raw(repo, 'commit-tree', tree(('040000', 'tree', tree(('040000', 'tree', src, 'src')), 'MEIOUandTaxes1')), '-m', name)
    raw(repo, 'update-ref', f'refs/heads/{name}', sha)
    return sha


def fails(c, ref):
    """preparing it ends with this error"""
    c.post(f'/sources/{ref}/prepare', status=202)
    last = c.events(f'/sources/{ref}/events', lambda e, d: d['phase'] in ('failed', 'done'))[-1][1]
    assert last['phase'] == 'failed', last
    return last['error']


# ---- git
def test_tree_bomb(lab, hub):
    """five small tree objects that stand for 3.2 million files: the list alone took 2 GB of memory"""
    blob = raw(hub.work, 'hash-object', '-w', '--stdin', data=b'x')
    t = raw(hub.work, 'mktree', data=''.join(f'100644 blob {blob}\tf{i:03}.txt\n' for i in range(20)).encode())
    for _ in range(4):
        t = raw(hub.work, 'mktree', data=''.join(f'040000 tree {t}\td{i:03}\n' for i in range(20)).encode())
    hand_made(hub.work, 'bomb', t)
    hub.push(O, 'bomb')
    v = lab.public()
    v.post('/sources/resolve', {'input': 'bomb'})
    begun = time.time()
    assert fails(v, f'remote:{O}:bomb') == 'this source has too many files' and time.time() - begun < 4


def test_git_answers_are_limited(hub, monkeypatch):
    with pytest.raises(gitio.TooMuch):
        gitio.git(hub.work, 'cat-file', '--batch-all-objects', '--batch', most=2000)
    assert len(gitio.git(hub.work, 'cat-file', 'blob', '--end-of-options', f"{hub.sha['dev1']}:MEIOUandTaxes1/src/keys.txt")) > 10
    big = b'0' * 40 + b'\n'
    assert gitio.git(hub.work, 'cat-file', '--batch-check', data=big * 50000).count(b'missing') == 50000      # both pipes full at once
    slow = "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)']); time.sleep(20)"        # what it started holds the pipes too
    real = subprocess.Popen
    monkeypatch.setattr(gitio.subprocess, 'Popen', lambda cmd, **kw: real([sys.executable, '-c', slow] if 'version' in cmd else cmd, **kw))
    begun = time.time()
    with pytest.raises(gitio.GitError, match='too long'):
        gitio.git(hub.work, 'version', timeout=1.5)
    assert time.time() - begun < 4.5


def test_a_git_that_does_not_start(hub, monkeypatch, tmp_path):
    (tmp_path / 'git.exe').write_bytes(b'no program')
    (tmp_path / 'git.exe').chmod(0o755)
    monkeypatch.setenv('SIMLAB_GIT', str(tmp_path / 'git.exe'))
    with pytest.raises(gitio.GitError, match='does not start'):
        gitio.git(hub.work, 'version')


def test_odd_commits_do_not_break_the_lists(lab, hub):
    """line ends Python knows and git does not, a first line of megabytes, the year 30000"""
    git(hub.work, 'checkout', '-q', '-b', 'odd', 'v3.0-dev')
    env = {**os.environ, **GIT_ENV, 'GIT_COMMITTER_DATE': '@900000000000 +0000'}
    subprocess.run(['git', '-C', str(hub.work), 'commit', '-q', '--allow-empty', '-F', '-'], input='a\u2028b\x0bc\x1dd\x85e '.encode() + b'y' * 3_000_000, check=True, env=env)
    hub.push(O, 'odd')
    v = lab.public()
    subject = v.post('/sources/resolve', {'input': 'odd'})['subject']
    assert {f'remote:{O}:odd', BRANCH} <= {x['id'] for x in v.read('/sources')['items']}
    assert len(subject) <= 300


@pytest.fixture
def big(lab, hub):
    """the mirror, which knows a branch with a file of 3 MB and has not loaded it"""
    git(hub.work, 'checkout', '-q', '-b', 'big', 'v3.0-dev')
    commit(hub.work, {'common/big.txt': '# ' + os.urandom(1_500_000).hex() + '\n'}, 'big')
    hub.push(O, 'big')
    lab.public().post('/sources/resolve', {'input': 'big'})
    return lab.core.sources.mirror


@pytest.mark.skipif(not gitio.LIMIT, reason='needs prlimit: elsewhere a download is only limited after it has ended')
def test_stopped_downloads_leave_nothing(lab, big, monkeypatch):
    """git leaves the part it had: up to the size limit again with every try"""
    m, v = big, lab.public()
    monkeypatch.setattr(gitio, 'LIMIT', [gitio.LIMIT[0], '--fsize=500000'])
    before = m.size()
    assert fails(v, f'remote:{O}:big') == 'this source is too large'
    assert not list((m.path / 'objects/pack').glob('tmp_*')) and m.size() == before


def test_too_large_downloads_are_deleted(big):
    """the sum over several downloads counts"""
    m = big
    before = m.size()
    oids = [o for _, o, p in m.tree(m.sha(f'refs/r/{O}/heads/big'), 'MEIOUandTaxes1/src') if p == 'common/big.txt']
    with pytest.raises(Fail, match='too large'):
        m.fetch_blobs(oids, most=500_000)
    assert m.size() == before


def test_no_downloads_without_room(make_lab, hub):
    lab = make_lab(quota_mirror=1)
    v = lab.public()
    lab.local().run(BRANCH, iters=1)
    git(hub.work, 'checkout', '-q', 'v3.0-dev')
    commit(hub.work, {'common/new.txt': 'x = 1\n'}, 'newer')
    hub.push(O, 'v3.0-dev')
    lab.core.sources.mirror.fetched.clear()
    assert 'no space' in v.post('/sources/resolve', {'input': 'v3.0-dev'}, 507)['error']
    assert v.read('/me')


def test_fork_with_too_many_branches(lab, hub, monkeypatch):
    monkeypatch.setattr(gitio, 'MAX_FORK_REFS', 60)
    v = lab.public()
    assert v.request('POST', '/sources/resolve', content='{"input": "forker:forkwork"}', headers={'Content-Type': 'application/json'}).status_code in (422, 502)
    m = lab.core.sources.mirror
    assert not m.refs('refs/r/forker/heads/') and m.strikes['forker']


def test_folder_with_commands_in_its_git_configuration(lab, tmp_path, hub):
    """a downloaded folder may bring a .git: `git status` runs the filters named there"""
    p, ran = tmp_path / 'download', tmp_path / 'ran'
    mark = ran.as_posix()                                                            # for sh, and a backslash means something else in these files
    git(tmp_path, 'clone', '-q', str(hub.official), str(p))
    for name in ('x', 'a=b', 'sp ace'):
        for k in ('clean', 'smudge', 'process'):
            git(p, 'config', f'filter.{name}.{k}', f'touch "{mark}"; cat')
        git(p, 'config', f'filter.{name}.required', 'true')
    (p / '.git/more').write_text(f'[filter "inc"]\n\tclean = touch {mark}\n')
    git(p, 'config', 'include.path', 'more')
    git(p, 'config', 'core.fsmonitor', f'touch {mark}')
    hook = p / '.git/hooks/post-index-change'
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f'#!/bin/sh\ntouch {mark}\n', newline='\n')
    hook.chmod(0o755)
    (p / '.gitattributes').write_text('keys.txt filter=x\nvars.txt filter=a=b\nevents/* filter=inc\n')
    write(p, {f: FILES[f].replace('a', 'b') for f in ('keys.txt', 'vars.txt', 'events/SYS-StartUp.txt')})         # same size: git has to look inside
    c = lab.local()
    s = c.post('/folders', {'path': str(p)})
    c.post('/repos', {'path': str(p)})
    c.read('/sources')
    assert s['dirty'] is True and c.run(s['id'], iters=1)['state'] == 'done'
    assert not ran.exists()


# ---- files
def test_folder_that_points_elsewhere(lab, tmp_path):
    other = tmp_path / 'other'
    write(other, FILES)
    (tmp_path / 'f').mkdir()
    (tmp_path / 'f/MEIOUandTaxes1').symlink_to(other / 'MEIOUandTaxes1')
    lab.local().post('/folders', {'path': str(tmp_path / 'f')}, 422)


def test_equal_files_count_each_time(lab, hub, monkeypatch):
    """one blob under 200 names is small to store, but every one of them is read, and copied where links run out"""
    from simlab import trees
    blob = raw(hub.work, 'hash-object', '-w', '--stdin', data=b'x = 1\n' * 1000)
    hand_made(hub.work, 'same', raw(hub.work, 'mktree', data=''.join(f'100644 blob {blob}\tf{i:03}.txt\n' for i in range(200)).encode()))
    hub.push(O, 'same')
    monkeypatch.setattr(trees, 'MAX_BYTES', 500_000)
    v = lab.public()
    v.post('/sources/resolve', {'input': 'same'})
    assert fails(v, f'remote:{O}:same') == 'this source is too large'


def test_names_that_differ_in_case(lab, monkeypatch):
    """on Windows the second file was written into the first one, a link into the store all sources share"""
    from simlab import trees
    t = lab.core.trees
    entries = []
    for path, data in (('keys.txt', b'A : aaa\n'), ('events/a.txt', b'good'), ('events/A.txt', b'evil')):
        oid = trees.blob_id(data)
        t.add_blob(oid, data)
        entries.append((path, oid))
    if os.name != 'nt':
        t.check(entries)
    with pytest.raises(Fail, match='same name'):
        t.check([*entries, entries[1]])
    with monkeypatch.context() as m:
        m.setattr(trees.os, 'name', 'nt')
        with pytest.raises(Fail, match='same name'):
            t.check(entries)
    t.blob(entries[1][1]).chmod(0o644)
    with pytest.raises(OSError):
        t.link('0' * 40, [*entries, (entries[1][0], entries[2][1])])
    assert t.blob(entries[1][1]).read_bytes() == b'good'


def test_script_viewer_reads_parts(lab):
    t = lab.core.trees
    v = lab.public()
    v.run(BRANCH, iters=1)
    key = lab.core.sources.tree_of_sha(v.read(f'/sources/{BRANCH}')['sha'])
    for text in (b'', b'a', b'a\n', b'a\r\nb\n\nc', b'\n\n'):
        (t.src / key / 'vars.txt').unlink()
        (t.src / key / 'vars.txt').write_bytes(text)
        want = text.decode().split('\n')
        for a in (1, 2, 3, 4):
            r = v.read('/source', ref=BRANCH, file='vars.txt', **{'from': a, 'to': 50})
            assert r == {'lines': [x.rstrip('\r') for x in want[a - 1:]], 'from': a, 'total': len(want)}, (text, a)


# ---- content
def test_map_images_are_bitmaps_only():
    """Pillow chooses by content: PostScript in provinces.bmp started Ghostscript"""
    from PIL import Image
    eps = b'%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 20 20\n%%EndComments\n0 0 20 20 rectfill showpage\n%%EOF\n'
    png, bmp = io.BytesIO(), io.BytesIO()
    Image.new('L', (4, 3)).save(png, 'PNG')
    Image.new('L', (4, 3)).save(bmp, 'BMP')
    for data in (eps, png.getvalue()):
        with pytest.raises(OSError):
            static_map.bitmap(data)
    assert static_map.bitmap(bmp.getvalue()).shape == (3, 4)
    huge = bytearray(bmp.getvalue())
    huge[18:26] = (60000).to_bytes(4, 'little') + (60000).to_bytes(4, 'little')
    with pytest.raises((ValueError, OSError, Image.DecompressionBombError)):
        static_map.bitmap(bytes(huge))


def test_texts_that_never_end():
    begun, loc = time.time(), {}
    pdxsource.read_loc(b'\n' * 300_000 + b' KEY:0 "text"\n', loc)
    assert loc == {'KEY': 'text'}
    many = {'A': '$B$' * 3000, 'B': '$C$' * 3000, 'C': 'x' * 3000}
    assert len(pdxsource.clean('$A$' * 3000, many)) <= pdxsource.MAX_TEXT
    assert time.time() - begun < 5


def test_numbers_that_never_end(monkeypatch):
    begun = time.time()
    rows = literals.scan('E = { a = { ' + 'x = 1 ' * 100_000 + '} }', 'common/scripted_effects/a.txt')
    assert len(rows) == 100_000 and max(len(r[6]) for r in rows) <= 200 and time.time() - begun < 20
    for bad in ('a = { ' * 300 + 'x = 1', 'a = {' + ' 1' * 600 + '}'):
        monkeypatch.setattr(literals, 'MAX_ROWS', 500)
        with pytest.raises(ValueError):
            literals.scan(bad, 'f')
    assert not literals.NUMBER.match('1' * 41) and literals.NUMBER.match('-12.50') and literals.NUMBER.match('.5') and not literals.NUMBER.match('.')


def test_map_images_go_with_their_tree(lab, hub):
    """data/static had no limit at all"""
    c, t = lab.local(), lab.core.trees
    c.run(BRANCH, iters=1)
    key = next(d.name for d in t.meta.iterdir())
    d = t.maps / 'tree-0123'
    d.mkdir(parents=True)
    (d / 'static.json').write_text('x' * 100_000)
    before = t.usage()
    (t.meta / key / 'static.json').write_text(json.dumps(str(d)))
    assert before >= 100_000 and t.map_folder(key) == d
    with t.lock:
        t.busy.clear()
        assert t.remove(key)
    assert not d.exists()
    (t.meta / key).mkdir()
    for bad in ('/etc', str(t.maps / '../../x'), str(t.maps), 5):
        (t.meta / key / 'static.json').write_text(json.dumps(bad))
        assert t.map_folder(key) is None
