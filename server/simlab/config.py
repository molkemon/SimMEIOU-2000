"""Settings: defaults, then simlab/config.local.json (or $SIMLAB_CONFIG), then a few environment variables."""
import getpass, json, os, platform, re, sys
from dataclasses import dataclass, field, fields
from pathlib import Path

from .files import replace

ROOT = Path(__file__).resolve().parents[2]          # simlab/
OFFICIAL_OWNER, REPO_NAME, OFFICIAL_ID = 'MEIOU-and-Taxes', 'MEIOUandTaxes', 676939491
GB = 1 << 30


def default_engine():
    """the native engine for this platform when it is there, else the mock (fake numbers, for working on the web app)"""
    name = 'simlab-engine' + ('.exe' if os.name == 'nt' else '')
    for p in (ROOT / 'engine' / 'build' / name, ROOT / 'engine' / 'bin' / f'{sys.platform}-{platform.machine().lower()}' / name):
        if p.is_file():
            return [str(p)]
    return [sys.executable, str(ROOT / 'server' / 'mock_engine.py')]


@dataclass
class Config:
    owner: str = ''                                 # name of the person at this machine (local listener); '' = OS account
    port: int = 8900                                # local listener: no login, full rights, only for this machine
    public: bool = False                            # open the second listener, the only one a tunnel may point at
    public_port: int = 8901
    open: bool = False                              # public listener: whoever has the address enters with a name of his choice, without a code
    public_origin: str = ''                         # address the tunnel serves, e.g. https://sim.example.org
    private_runs: bool = False                      # new runs of the owner are only for himself on the public listener too (each run can be switched)
    checkouts: list = field(default_factory=list)   # MEIOU folders of this machine that are sources from the start
    eu4: str = ''                                   # EU4 game folder (names, map fallbacks); found by the first start
    data: Path = ROOT / 'data'
    web: Path = ROOT / 'web' / 'dist'
    tools: Path = ROOT / 'tools'
    dev: bool = False                               # accept other loopback ports as origin (vite dev server)
    engine: list = field(default_factory=default_engine)
    sandbox: str = 'auto'                           # auto | off: run the engine in bubblewrap when it is installed
    parallel: int = 6
    nice: int = 10
    max_seconds: int = 45 * 60                      # per engine process; a run of 350 iterations takes a few minutes
    max_memory: int = 0                             # address space per engine process, 0 = by the memory of the machine, at most 4 GB
    user_running: int = 3                           # parallel runs per person while others wait
    user_queued: int = 200
    user_core_hours: float = 6                      # computing time per person and day (not the owner): beyond it others go first, beyond twice that it waits
    user_runs: int = 5000                           # stored runs per person on the public listener
    user_pinned: int = 60                           # of those pinned, which are never cleaned up
    quota_runs: int = 6 * GB                        # results, about 40 MB each; the least recently used unpinned go first
    quota_sources: int = 4 * GB                     # source trees, which share equal files
    quota_mirror: int = 10 * GB                     # data/mirror.git; nothing is fetched any more beyond that
    min_free: int = 5 * GB
    base_branch: str = 'v3.0-dev'
    github: str = 'https://github.com/'
    refresh_seconds: int = 300                      # background git fetch of the mirror, 0 = never
    gh: str = 'gh'                                  # GitHub's command line tool, used for titles when it is installed
    session_days: int = 30


def config_path():
    return Path(os.environ.get('SIMLAB_CONFIG') or ROOT / 'config.local.json')


def load(path=None, **over):
    path = Path(path or config_path())
    known = {f.name for f in fields(Config)}
    vals = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    if bad := set(vals) - known:
        raise SystemExit(f'{path}: unknown settings {sorted(bad)}')
    env = os.environ
    for name, conv in (('port', int), ('public_port', int), ('parallel', int), ('data', Path), ('web', Path)):
        if v := env.get('SIMLAB_' + name.upper()):
            vals[name] = conv(v)
    for name in ('dev', 'public', 'open'):
        if v := env.get('SIMLAB_' + name.upper()):
            vals[name] = v == '1'
    if v := env.get('SIMLAB_PUBLIC_ORIGIN'):
        vals['public_origin'] = v
    c = Config(**{**vals, **over})
    for n in ('data', 'web', 'tools'):
        setattr(c, n, Path(getattr(c, n)).expanduser().absolute())
    if c.port == c.public_port:
        raise SystemExit('the local and the public listener need different ports')
    c.public_origin = c.public_origin.rstrip('/')
    if c.public_origin and not re.fullmatch(r'https?://[a-z0-9.-]+(:\d+)?', c.public_origin):
        raise SystemExit('public_origin looks like https://sim.example.org')
    c.parallel = max(1, min(c.parallel, os.cpu_count() or 1))
    try:
        c.owner = c.owner or getpass.getuser()
    except (OSError, KeyError, ImportError):              # Windows without USERNAME: there is no pwd module
        c.owner = 'owner'
    return c


def save(**vals):
    """changes settings in config.local.json"""
    path = config_path()
    old = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps({**old, **vals}, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    replace(tmp, path)
