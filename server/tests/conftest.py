"""A small synthetic mod, a fake GitHub made of local repositories, and a server with both listeners on free ports.
Nothing here needs MEIOU, EU4 or the network (tests that do are skipped unless SIMLAB_TEST_ONLINE=1)."""
import asyncio, copy, json, os, shutil, socket, subprocess, sys, threading, time
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simlab import gitio  # noqa: E402
from simlab.app import Core  # noqa: E402
from simlab.config import OFFICIAL_ID, OFFICIAL_OWNER, REPO_NAME, Config  # noqa: E402
from simlab.serve import server  # noqa: E402

SRC = 'MEIOUandTaxes1/src/'
FILES = {
    'keys.txt': 'Class_Total : aaa\nSF_Total : aab\nTN_ProvPrc1 : aac\n',
    'vars.txt': 'Class_Total\nSF_Total\nTN_ProvPrc1\n',
    'events/SYS-StartUp.txt': 'namespace = POP_StartUp\ncountry_event = {\n\tid = POP_StartUp.007\n\timmediate = {\n\t\tset_key = { lhs = iter value = 5 }\n'
                              '\t\tGrow = { rate = 0.25 }\n\t}\n}\n',
    'common/scripted_effects/SYS-Prod_Misc.txt': 'Grow = {\n\tmultiply_key = { lhs = SF_Total value = 1.05 }\n\tchange_key = { lhs = SF_Total value = 2 } # two\n}\n'
                                                 'Prod_GrowingPeriodHelper = {\n\tif = {\n\t\tlimit = { always = yes }\n\t\tset_key = { lhs = $Tmp2$ value = 0.5 }\n\t}\n'
                                                 '\tmultiply_key = { lhs = $Tmp2$ value = 0.5 }\n}\n',
    'history/provinces/1 - Uppland.txt': 'owner = SWE\n', 'history/provinces/2 - Skane.txt': 'owner = DAN\n',
    'history/countries/SWE - Sweden.txt': 'x = 1\n', 'history/countries/DAN - Denmark.txt': 'x = 1\n',
    'gfx/big.dds': 'not needed', 'run_me.py': 'raise SystemExit("never run this")',
}
FIX = {'id': 'growing-period-outside', 'title': 'Growing period', 'description': 'for the tests', 'def': 'Prod_GrowingPeriodHelper',
       'stmt': 'set_key = { lhs = $Tmp2$', 'from': 0.5, 'to': '0'}
MUL = 'common/scripted_effects/SYS-Prod_Misc.txt#Grow#multiply_key.value#0'
ADD = 'common/scripted_effects/SYS-Prod_Misc.txt#Grow#change_key.value#0'
GIT_ENV = {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_AUTHOR_NAME': 'Dev', 'GIT_AUTHOR_EMAIL': 'dev@example.org',
           'GIT_COMMITTER_NAME': 'Dev', 'GIT_COMMITTER_EMAIL': 'dev@example.org'}


def git(repo, *args):
    git.clock += 60
    env = {**os.environ, **GIT_ENV, 'GIT_AUTHOR_DATE': f'{git.clock} +0000', 'GIT_COMMITTER_DATE': f'{git.clock} +0000'}
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True, env=env, text=True).stdout.strip()


git.clock = 1_700_000_000


def write(root, files):
    for name, text in files.items():
        p = Path(root) / SRC / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='latin-1', newline='')


def commit(repo, files, msg):
    write(repo, files)
    git(repo, 'add', '-A')
    git(repo, 'commit', '-qm', msg)
    return git(repo, 'rev-parse', 'HEAD')


def prod(mul=1.05, add=2):
    return {'common/scripted_effects/SYS-Prod_Misc.txt': FILES['common/scripted_effects/SYS-Prod_Misc.txt'].replace('1.05', str(mul)).replace('value = 2 }', f'value = {add} }}')}


class Hub:
    """the fake GitHub: <root>/<owner>/MEIOUandTaxes.git, and the REST answers `github` gives"""

    def __init__(self, root):
        self.root, self.down, self.calls = root, False, []
        self.api = {}
        self.work = root / 'work'
        self.work.mkdir(parents=True)
        git(self.work, 'init', '-q', '-b', 'v3.0-dev')
        self.sha = {'dev1': commit(self.work, FILES, 'start')}
        git(self.work, 'tag', 'Alpha1')
        self.sha['dev2'] = commit(self.work, {'events/00-POP_Init-0.txt': '\n'}, 'new SIM')
        (self.work / SRC / 'events/00-POP_Init-0.txt').unlink()
        self.sha['dev3'] = commit(self.work, prod(1.1), 'more growth')
        git(self.work, 'checkout', '-q', '-b', 'feature/slash')
        self.sha['feature'] = commit(self.work, prod(1.2), 'feature')
        git(self.work, 'checkout', '-q', '-b', 'pr1', 'v3.0-dev')
        self.sha['pr1'] = commit(self.work, prod(1.3), 'proposal')
        git(self.work, 'checkout', '-q', 'v3.0-dev')
        self.sha['dev4'] = commit(self.work, {'common/scripted_effects/SYS-Other.txt': 'Other = { add = 3 }\n'}, 'meanwhile')
        git(self.work, 'checkout', '-q', '--detach')
        git(self.work, 'merge', '-q', '--no-ff', '-m', 'merge', 'pr1')
        self.sha['merge1'] = git(self.work, 'rev-parse', 'HEAD')
        git(self.work, 'checkout', '-q', 'v3.0-dev')
        self.official = self.bare(OFFICIAL_OWNER)
        self.push(OFFICIAL_OWNER, 'v3.0-dev', 'feature/slash', 'refs/tags/Alpha1', 'pr1:refs/pull/1/head', f"{self.sha['merge1']}:refs/pull/1/merge")
        # a fork: its branch is not on the official repository, but the network shares its objects
        git(self.work, 'checkout', '-q', '-b', 'forkwork', 'v3.0-dev')
        self.sha['fork'] = commit(self.work, prod(1.4), 'fork work')
        self.bare('forker')
        self.push('forker', 'v3.0-dev', 'forkwork')
        self.objects_only('forkwork')
        git(self.work, 'checkout', '-q', 'v3.0-dev')
        self.bare('stranger')
        self.api = {
            f'repos/{OFFICIAL_OWNER}/{REPO_NAME}/pulls/1': self.pull(1, 'Better growth', 'open', self.sha['pr1']),
            f'repos/forker/{REPO_NAME}': {'fork': True, 'private': False, 'name': REPO_NAME, 'owner': {'login': 'forker'}, 'source': {'id': OFFICIAL_ID}},
            f'repos/stranger/{REPO_NAME}': {'fork': False, 'private': False, 'name': REPO_NAME, 'owner': {'login': 'stranger'}},
            f'repos/hidden/{REPO_NAME}': {'fork': True, 'private': True, 'name': REPO_NAME, 'owner': {'login': 'hidden'}, 'source': {'id': OFFICIAL_ID}},
        }

    def copy(self, root):
        shutil.copytree(self.root, root)
        new = copy.copy(self)
        new.root, new.work, new.official, new.calls = root, root / 'work', root / OFFICIAL_OWNER / f'{REPO_NAME}.git', []
        new.sha, new.api = dict(self.sha), copy.deepcopy(self.api)
        return new

    def bare(self, owner):
        p = self.root / owner / f'{REPO_NAME}.git'
        p.mkdir(parents=True)
        git(p, 'init', '-q', '--bare', '-b', 'v3.0-dev')
        for k in ('allowFilter', 'allowAnySHA1InWant'):
            git(p, 'config', f'uploadpack.{k}', 'true')
        return p

    def push(self, owner, *refs):
        git(self.work, 'push', '-qf', str(self.root / owner / f'{REPO_NAME}.git'), *refs)

    def objects_only(self, branch):
        self.push(OFFICIAL_OWNER, f'{branch}:refs/heads/tmp')
        git(self.official, 'update-ref', '-d', 'refs/heads/tmp')

    def pull(self, n, title, state, head, base='v3.0-dev'):
        return {'number': n, 'title': title, 'state': state, 'merged_at': None, 'user': {'login': 'someone'}, 'updated_at': '2026-01-01T00:00:00Z',
                'base': {'ref': base, 'sha': self.sha['dev3']}, 'head': {'ref': 'x', 'sha': head, 'label': f'{OFFICIAL_OWNER}:x'}}

    def get(self, path):
        self.calls.append(path)
        if self.down:
            raise gitio.Unreachable
        if '/pulls?' in path:
            return [v for k, v in self.api.items() if '/pulls/' in k and v['state'] == 'open']
        return self.api.get(path)



@pytest.fixture(scope='session')
def first_hub(tmp_path_factory):
    """made once: 45 calls of git, which take seconds on Windows"""
    return Hub(tmp_path_factory.mktemp('first') / 'hub')


@pytest.fixture
def hub(tmp_path, monkeypatch, first_hub):
    """a copy for this test alone"""
    monkeypatch.setitem(gitio.ENV, 'GIT_ALLOW_PROTOCOL', 'https:file')
    return first_hub.copy(tmp_path / 'hub')


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Client(httpx.Client):
    def __init__(self, port):
        super().__init__(base_url=f'http://127.0.0.1:{port}/api', timeout=60, trust_env=False)

    def send_json(self, method, path, data=None, status=200):
        r = self.request(method, path, content=json.dumps(data or {}), headers={'Content-Type': 'application/json'})
        assert r.status_code == status, f'{method} {path}: {r.status_code} {r.text[:500]}'
        return r.json()

    def post(self, path, data=None, status=200):
        return self.send_json('POST', path, data, status)

    def read(self, url, status=200, **params):
        r = self.get(url, params=params)
        assert r.status_code == status, f'{url}: {r.status_code} {r.text[:500]}'
        return r.json() if r.headers['content-type'].startswith('application/json') else r

    def until(self, id, *states, seconds=40):
        end = time.time() + seconds
        while time.time() < end:
            r = self.read(f'/runs/{id}')
            if r['state'] in (states or ('done', 'failed', 'cancelled')):
                return r
            time.sleep(0.05)
        raise AssertionError(f"run {id} is still {r['state']} ({r['phase']})")

    def run(self, ref, wait=True, **spec):
        r = self.post('/runs', {'ref': ref, 'iters': 5, **spec})
        return self.until(r['id']) if wait else r

    def events(self, path, stop, seconds=30):
        """[(event, data)] of a stream until stop(event, data) or its end"""
        out, name = [], None
        with self.stream('GET', path, timeout=seconds) as r:
            assert r.status_code == 200, r.status_code
            for line in r.iter_lines():
                if line.startswith('event: '):
                    name = line[7:]
                elif line.startswith('data: '):
                    out.append((name, json.loads(line[6:])))
                    if stop(*out[-1]):
                        break
        return out


class Lab:
    """a running server; stop() and start() keep the data folder"""

    def __init__(self, tmp, hub, **cfg):
        self.hub = hub
        self.settings = {'owner': 'Owner', 'data': tmp / 'data', 'web': tmp / 'web', 'port': free_port(), 'public': True, 'public_port': free_port(),
                         'engine': [sys.executable, str(Path(__file__).resolve().parents[1] / 'mock_engine.py')], 'refresh_seconds': 0, 'parallel': 2,
                         'min_free': 0, **cfg}
        self.clients = []
        self.start()

    def start(self):
        self.cfg = Config(**self.settings)
        self.core = Core(self.cfg, self.hub, self.hub.root.as_uri() + '/')
        self.servers = [server(self.core, local, port=port) for port, local in ((self.cfg.port, True), (self.cfg.public_port, False))]

        async def main():
            self.loop = asyncio.get_running_loop()
            await asyncio.gather(*(s.serve() for s in self.servers))
        self.thread = threading.Thread(target=lambda: asyncio.run(main()), daemon=True)
        self.thread.start()
        end = time.time() + 20
        while not all(s.started for s in self.servers):
            assert self.thread.is_alive() and time.time() < end
            time.sleep(0.02)

    def stop(self):
        for c in self.clients:
            c.close()
        self.clients = []

        def end():
            self.core.jobs.close_streams()
            for s in self.servers:
                s.should_exit = True
        self.loop.call_soon_threadsafe(end)
        self.thread.join(20)
        assert not self.thread.is_alive()

    def local(self):
        c = Client(self.cfg.port)
        self.clients.append(c)
        return c

    def anonymous(self):
        c = Client(self.cfg.public_port)
        self.clients.append(c)
        return c

    def public(self, name='Visitor', admin=False):
        c = self.anonymous()
        c.post('/login', {'name': name, 'code': self.core.auth.admit(name, admin)})
        return c

    def token(self, name='Visitor', scopes=('read', 'run'), local=False):
        """a client that sends an API token of this user and nothing else"""
        users, auth = self.core.db, self.core.auth
        if name != self.cfg.owner and not users.one('select 1 from users where name=?', name):
            auth.admit(name)
        user = auth.owner() if name == self.cfg.owner else users.one('select * from users where name=?', name)
        c = self.local() if local else self.anonymous()
        c.headers['Authorization'] = 'Bearer ' + self.core.tokens.create(user, {'name': 'test', 'scopes': list(scopes)})['token']
        return c

    def checkout(self, tmp, name='checkout'):
        """a local clone with a branch and an uncommitted edit of its own"""
        p = tmp / name
        git(tmp, 'clone', '-q', str(self.hub.official), str(p))
        git(p, 'checkout', '-q', '-b', 'secret-branch')
        sha = commit(p, prod(1.77), 'secret-subject')
        write(p, prod(1.88))
        return p, sha


@pytest.fixture
def make_lab(tmp_path, hub, monkeypatch):
    monkeypatch.setenv('MOCK_ITER', '0.01')
    monkeypatch.setenv('SIMLAB_FIXES', json.dumps([FIX]))       # the program ships with none
    monkeypatch.setenv('SIMLAB_CONFIG', str(tmp_path / 'config.json'))
    labs = []

    def make(**cfg):
        labs.append(Lab(tmp_path, hub, **cfg))
        return labs[-1]
    yield make
    for x in labs:
        if x.thread.is_alive():
            x.stop()


@pytest.fixture
def lab(make_lab):
    return make_lab()
