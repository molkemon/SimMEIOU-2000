"""The whole course of a start with a made-up computer, a scripted person and, where it matters, a real child process."""
import json, os, subprocess, sys, textwrap, threading, time

import pytest

from launcher import app as A, clone, git, net, paths, release, service
from launcher.tests.fakes import FakeHost, Person, options

GAME = '/home/jürgen/.steam/steam/steamapps/common/Europa Universalis IV'


@pytest.fixture
def root(tmp_path):
    """an unpacked release whose server is a few lines long"""
    r = tmp_path / 'Mein Ordner'
    (r / 'server').mkdir(parents=True)
    (r / 'launcher').mkdir()
    (r / 'release.json').write_text('{"version": "1.2.0", "repo": "someone/SimMEIOU-2000"}')
    (r / 'launcher' / 'child.py').write_text(textwrap.dedent('''
        import http.server, json, os, sys, threading
        threading.Thread(target=lambda: (os.read(0, 1), os._exit(0)), daemon=True).start()
        if os.environ.get('BROKEN'): sys.exit('the database is damaged')
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = {'/api/status': {'product': 'SimMEIOU 2000'}, '/api/folders': []}.get(self.path, {})
                self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(body).encode())
            def do_POST(self):
                b = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                self.send_response(200 if 'good' in b['path'] else 422); self.end_headers(); self.wfile.write(b'{"error": "no MEIOU in there"}')
            def log_message(self, *a): pass
        print('hello', flush=True)
        http.server.ThreadingHTTPServer(('127.0.0.1', int(os.environ['SIMLAB_PORT'])), H).serve_forever()
        '''))
    return r


def linux(*programs, eu4=True):
    h = FakeHost(windows=False, files={'/etc/os-release': 'ID=debian\n'}, programs={'/usr/bin/apt-get': (0, ''), '/usr/bin/pkexec': (0, ''), **dict(programs)})
    if eu4:
        h.game(GAME)
    return h


GIT = ('/usr/bin/git', (0, 'git version 2.51.0'))


def start(root, tmp_path, host, person, **kw):
    seen = []
    o = options(data=str(tmp_path / 'data'), **{'port': 18950, **kw})
    a = A.App(host, person, o, paths.Paths(host, o.data, root), seen.append)
    try:
        code = a.main()
    finally:
        assert not (a.service and a.service.alive())            # nothing is left behind, whatever happened
    assert not person.answers, f'not asked: {person.answers}'
    return code, seen, a


def config(tmp_path):
    return json.loads((tmp_path / 'data' / 'config.local.json').read_text(encoding='utf-8'))


def test_everything_there(root, tmp_path):
    code, seen, a = start(root, tmp_path, linux(GIT), Person())
    assert (code, seen) == (0, ['http://localhost:18950'])
    assert config(tmp_path) == {'eu4': GAME}


def test_a_second_start_writes_nothing(root, tmp_path):
    start(root, tmp_path, linux(GIT), Person())
    state = lambda: {p: (p.stat().st_mtime_ns, p.stat().st_ino) for p in tmp_path.rglob('*') if p.is_file() and p.name != 'server.log'}
    before = state()
    start(root, tmp_path, linux(GIT), Person())
    assert state() == before


def test_other_settings_survive(root, tmp_path):
    (tmp_path / 'data').mkdir()
    (tmp_path / 'data' / 'config.local.json').write_text('{"owner": "Jürgen", "eu4": "/old"}', encoding='utf-8')
    start(root, tmp_path, linux(GIT), Person())
    assert config(tmp_path) == {'owner': 'Jürgen', 'eu4': GAME}


def test_broken_settings_are_kept_aside(root, tmp_path):
    (tmp_path / 'data').mkdir()
    (tmp_path / 'data' / 'config.local.json').write_text('{"owner": "J', encoding='utf-8')
    start(root, tmp_path, linux(GIT), Person())
    assert config(tmp_path) == {'eu4': GAME} and (tmp_path / 'data' / 'config.local.json.broken').read_text() == '{"owner": "J'


def test_eu4_not_found_exit(root, tmp_path):
    p = Person('exit')
    code, seen, _ = start(root, tmp_path, linux(GIT, eu4=False), p)
    assert code == A.EXIT_NO_EU4 and not seen and p.asked[0].headline == 'No EU4 installation found'


def test_eu4_browse_wrong_cancel_then_right(root, tmp_path):
    h = linux(GIT, eu4=False)
    h.game('/games/eu4')
    h.add('/games/other/x')
    p = Person('folder', '/games/other', 'file', '', 'file', '/games/eu4/eu4.exe')
    code, _, _ = start(root, tmp_path, h, p)
    assert code == 0 and config(tmp_path)['eu4'] == '/games/eu4'
    assert [q.headline for q in p.asked] == ['No EU4 installation found', 'That is not the EU4 folder', 'That is not the EU4 folder']


def test_moved_game_says_where_it_was(root, tmp_path):
    (tmp_path / 'data').mkdir()
    (tmp_path / 'data' / 'config.local.json').write_text('{"eu4": "/was/here"}')
    p = Person('exit')
    start(root, tmp_path, linux(GIT, eu4=False), p)
    assert '/was/here' in p.asked[0].text


def test_git_installed_after_the_click(root, tmp_path):
    h = linux()

    def install(cmd):
        h.program('/usr/bin/git', GIT[1])
        return 0, ''
    h.program('/usr/bin/pkexec', install)
    code, _, a = start(root, tmp_path, h, Person('install'))
    assert code == 0 and a.git.version == (2, 51, 0)
    assert ['/usr/bin/pkexec', '/usr/bin/apt-get', 'install', '-y', 'git'] in h.ran


def test_nothing_is_installed_without_the_click(root, tmp_path):
    for answer in ('exit', 'without'):
        h = linux()
        p = Person(answer, *(['later'] if answer == 'without' else []))
        start(root, tmp_path, h, p)
        assert not [c for c in h.ran if 'pkexec' in c[0]]


def test_declined_password_can_look_again_or_go_on(root, tmp_path):
    h = linux(('/usr/bin/pkexec', (126, '')))
    p = Person('install', 'again', 'look', 'without', 'later')
    code, seen, _ = start(root, tmp_path, h, p)
    assert code == 0 and seen and 'cancelled' in p.asked[2].text and len([c for c in h.ran if 'pkexec' in c[0]]) == 2


def test_failed_installation_shows_the_reason(root, tmp_path):
    h = linux(('/usr/bin/pkexec', (100, 'E: Unable to locate package git\n')))
    p = Person('install', 'exit')
    start(root, tmp_path, h, p)
    assert 'Unable to locate' in p.asked[1].text


def test_do_not_ask_again(root, tmp_path):
    start(root, tmp_path, linux(), Person(('without', True), 'later'))
    p = Person('later')                                         # the next start does not ask about git, only for the folder it needs
    code, _, _ = start(root, tmp_path, linux(), p)
    assert code == 0 and p.asked[0].headline == 'Which MEIOU folder?'


def test_folder_needed_without_git(root, tmp_path):
    p = Person('without', 'pick', '/bad', 'pick', '/good/MEIOU')
    code, _, _ = start(root, tmp_path, linux(), p)
    assert code == 0 and 'no MEIOU in there' in p.asked[2].text


def windows(tmp_path):
    h = FakeHost()
    h.game(r'D:\eu4')
    h.registry_values[('HKEY_LOCAL_MACHINE', r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 236850', 'InstallLocation')] = r'D:\eu4'
    return h


def test_windows_cancelled_uac_then_portable_git(root, tmp_path, monkeypatch):
    h = windows(tmp_path)
    h.program(h.env['LOCALAPPDATA'] + r'\Microsoft\WindowsApps\winget.exe', (0x8A15010C, ''))
    data = str(tmp_path / 'data')

    def download(url, dest, sha256, report, limit):
        assert url == git.MINGIT['url'] and sha256 == git.MINGIT['sha256']
        return dest
    monkeypatch.setattr(net, 'download', download)
    monkeypatch.setattr(git, 'unpack_mingit', lambda f, d: h.program(git.mingit_exe(h, d), GIT[1]))
    p = Person('install', 'install')
    code, _, a = start(root, tmp_path, h, p)
    assert code == 0 and a.git.path == git.mingit_exe(h, data)
    assert 'cancelled' in p.asked[1].text and git.MINGIT['url'] in p.asked[1].detail


def test_windows_without_winget_and_bad_download(root, tmp_path, monkeypatch):
    def download(*a, **k):
        raise ValueError('the file is not the expected one')
    monkeypatch.setattr(net, 'download', download)
    p = Person('install', 'page', 'exit')
    code, seen, _ = start(root, tmp_path, windows(tmp_path), p)
    assert p.asked[0].buttons[0][1] == 'Download git' and 'not the expected one' in p.asked[1].text and seen == [git.PAGE]


def test_second_start_opens_the_first(root, tmp_path):
    h, first = linux(GIT), Person()
    go, up = threading.Event(), threading.Event()
    first.run = lambda app: (up.set(), go.wait(20), 0)[2]
    t = threading.Thread(target=start, args=(root, tmp_path, h, first))
    t.start()
    try:
        assert up.wait(20)
        code, seen, a = start(root, tmp_path, h, Person())
        assert (code, seen, a.service) == (0, ['http://localhost:18950'], None)
    finally:
        go.set()
        t.join()


def test_double_click_twice_in_the_same_second(root, tmp_path, monkeypatch):
    """the second one finds the lock taken, waits for the first server and opens it"""
    h, first = linux(GIT), Person()
    go = threading.Event()
    first.run = lambda app: (go.wait(20), 0)[1]
    slow = service.Service.start
    monkeypatch.setattr(service.Service, 'start', lambda self: (time.sleep(1), slow(self)))
    t = threading.Thread(target=start, args=(root, tmp_path, h, first))
    t.start()
    time.sleep(0.4)
    try:
        code, seen, a = start(root, tmp_path, h, Person())
        assert (code, seen, a.service) == (0, ['http://localhost:18950'], None)
    finally:
        go.set()
        t.join()


def test_busy_port_takes_the_next(root, tmp_path):
    import socket
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(('127.0.0.1', 18950))
        s.listen()
        code, seen, a = start(root, tmp_path, linux(GIT), Person())
    assert (code, seen) == (0, ['http://localhost:18951'])


def test_server_that_ends_right_away(root, tmp_path, monkeypatch):
    monkeypatch.setenv('BROKEN', '1')
    p = Person('exit')
    code, seen, _ = start(root, tmp_path, linux(GIT), p)
    assert code == 1 and not seen and p.asked[0].detail == 'the database is damaged' and p.asked[0].copy


@pytest.mark.skipif(os.name == 'nt' or os.geteuid() == 0, reason='needs folder permissions')
def test_read_only_places(root, tmp_path):
    (tmp_path / 'data').mkdir()
    (tmp_path / 'data').chmod(0o500)
    p = Person('exit')
    try:
        assert start(root, tmp_path, linux(GIT), p)[0] == 1
        assert p.asked[0].headline == 'The data folder is not writable'
    finally:
        (tmp_path / 'data').chmod(0o700)
    root.chmod(0o500)                                           # the program folder may be read-only
    try:
        assert start(root, tmp_path, linux(GIT), Person())[0] == 0
    finally:
        root.chmod(0o700)


def test_user_folders():
    import ntpath, posixpath
    assert paths.user_folder(True, {'LOCALAPPDATA': r'C:\U\L'}, r'C:\U', ntpath.join) == r'C:\U\L\SimMEIOU 2000'
    assert paths.user_folder(False, {}, '/home/x', posixpath.join) == '/home/x/.local/share/simmeiou-2000'
    assert paths.user_folder(False, {'XDG_DATA_HOME': '/d'}, '/home/x', posixpath.join) == '/d/simmeiou-2000'


def test_log_has_a_cap(tmp_path):
    log = service.Log(tmp_path / 'server.log', cap=1000)
    for n in range(300):
        log.write(b'%09d\n' % n)
    log.close()
    sizes = {p.name: p.stat().st_size for p in tmp_path.iterdir()}
    assert set(sizes) == {'server.log', 'server.old.log'} and max(sizes.values()) <= 1000
    assert (tmp_path / 'server.log').read_bytes().endswith(b'000000299\n')


def test_environment_of_the_server(root, tmp_path, monkeypatch):
    monkeypatch.setenv('PYTHONPATH', '/evil')
    monkeypatch.setenv('PATH', '/usr/bin')
    p = paths.Paths(linux(), str(tmp_path / 'd'), root)
    env = service.Service(p, 1234, '/opt/git/cmd/git').environment()
    assert 'PYTHONPATH' not in env and env['PATH'].split(os.pathsep) == ['/opt/git/cmd', '/usr/bin']


# ---- releases
def test_versions():
    assert release.newer('1.2.0', '1.10.0') and release.newer('1.2.0-rc1', '1.2.0') and not release.newer('1.2.0', '1.2.0')
    assert not release.newer('1.2.0', '1.2.0-rc1') and not release.newer('1.2.0', 'nightly') and not release.newer('', None)


def test_news_is_shown_and_asked_once_a_day(root, tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(release, 'latest', lambda repo: asked.append(repo) or ('1.3.0', 'https://github.com/someone/SimMEIOU-2000/releases/1.3.0'))
    for _ in range(2):
        h = linux(GIT)
        a = A.App(h, Person(), options(data=str(tmp_path / 'data'), no_update_check=False), paths.Paths(h, str(tmp_path / 'data'), root))
        a.look_for_news()
        assert a.news[0] == '1.3.0'
    assert asked == ['someone/SimMEIOU-2000']


def test_repo_of_a_clone(tmp_path):
    def repo(text):
        (tmp_path / '.git').mkdir(exist_ok=True)
        (tmp_path / '.git' / 'config').write_text(text)
        return release.repo_of(paths.Paths(linux(), None, tmp_path))
    assert repo('[core]\n\tbare = false\n[remote "origin"]\n\turl = git@github.com:me/SimMEIOU-2000.git\n\tfetch = +refs/*\n') == 'me/SimMEIOU-2000'
    assert repo('[remote "origin"]\n\turl = https://github.com/me/x\n[remote "upstream"]\n\turl = https://github.com/boss/x.git\n') == 'boss/x'
    assert repo('[remote "origin"]\n\turl = https://example.org/me/x\n') == ''


def test_clone_parts_from_a_fork_use_the_source_repo(tmp_path):
    import hashlib, io, tarfile
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as t:
        for n in ('index.html', 'assets/a.js'):
            i = tarfile.TarInfo(n)
            i.size = 1
            t.addfile(i, io.BytesIO(b'x'))
    engine, web = release.assets()
    files = {engine: b'binary', web: buf.getvalue()}
    sums = ''.join(f'{hashlib.sha256(d).hexdigest()}  {n}\n' for n, d in files.items()).encode()

    def get(url):
        if url == release.API + 'me/fork':
            return b'{"source": {"full_name": "boss/x"}}'
        if url == 'https://github.com/boss/x/releases/download/v1.0.0/SHA256SUMS':
            return sums
        raise OSError('404')

    def download(url, dest, sha256, report):
        assert '/boss/x/' in url
        data = files[url.rsplit('/', 1)[1]]
        assert hashlib.sha256(data).hexdigest() == sha256
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        open(dest, 'wb').write(data)
    release.fetch_parts(tmp_path, '1.0.0', 'me/fork', ('engine', 'web'), lambda *a: None, get, download)
    assert release.have_parts(tmp_path, '1.0.0') == (True, True)
    assert release.have_parts(tmp_path, '1.1.0') == (False, False)         # a pulled update needs its own
    assert os.access(release.engine_folder(tmp_path) / release.engine_name(), os.X_OK)
    with pytest.raises(LookupError):
        release.fetch_parts(tmp_path, '9.9.9', 'me/fork', ('engine',), lambda *a: None, get, download)


def test_step_logs_and_can_be_cancelled(tmp_path):
    log = tmp_path / 'log'
    assert clone.step([sys.executable, '-c', 'print("done"); raise SystemExit(3)'], log) == 3 and 'done' in log.read_text()

    def cancel():
        raise net.Cancelled
    t = time.monotonic()
    with pytest.raises(net.Cancelled):
        clone.step([sys.executable, '-c', 'import time; time.sleep(30)'], log, report=cancel)
    assert time.monotonic() - t < 5


def test_text_dialogs():
    import io
    from launcher.ui import Ask
    from launcher.ui.text import TextUi

    class Terminal(io.StringIO):
        def isatty(self):
            return True
    q = Ask('No git', 'text', [('install', 'Install'), ('without', 'Go on'), ('exit', 'Exit')], check='Do not ask again', quiet='without')
    out = io.StringIO()
    assert TextUi(None, Terminal('x\n9\n2\ny\n'), out).ask(q) == ('without', True)
    assert TextUi(None, Terminal('1\n'), out).ask(q) == ('install', False)
    assert TextUi(None, Terminal(''), out).ask(q) == ('exit', False)            # end of input
    assert TextUi(None, io.StringIO('1\n'), out).ask(q) == ('without', False)   # not a terminal: never "install"
