"""Which folders this copy uses. An unpacked release keeps settings and data in the user's own folder; a git clone keeps them in
the clone (config.local.json and data/, both git-ignored), the same places run.sh and the server use."""
import json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def user_folder(windows, env, home, join):
    """per-user data folder of a release"""
    if windows:
        return join(env.get('LOCALAPPDATA') or join(home, 'AppData', 'Local'), 'SimMEIOU 2000')
    return join(env.get('XDG_DATA_HOME') or join(home, '.local', 'share'), 'simmeiou-2000')


def read_json(p):
    try:
        v = json.loads(Path(p).read_text(encoding='utf-8'))
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(p, value):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(value, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    os.replace(tmp, p)


class Paths:
    def __init__(self, host, data=None, root=ROOT):
        self.root = Path(root)
        self.release = read_json(self.root / 'release.json')        # made by packaging/build_release.py, only in a release
        self.packaged = bool(self.release)
        self.version = self.release.get('version') or version(self.root)
        own = Path(user_folder(host.windows, host.env, host.home, os.path.join)) if self.packaged else self.root
        self.config = Path(host.env.get('SIMLAB_CONFIG') or (Path(data) if data else own) / 'config.local.json')
        settings = read_json(self.config)
        self.data = Path(data or host.env.get('SIMLAB_DATA') or settings.get('data') or own / 'data').expanduser().absolute()
        self.state = self.data / 'launcher.json'                    # the launcher's own memory; the server never reads it
        self.logs = self.data / 'logs'

    def prepare(self):
        """creates the folders; an OSError here means that the place is not writable"""
        self.logs.mkdir(parents=True, exist_ok=True)
        open(self.data / 'launcher.lock', 'ab').close()     # asks for write access without writing anything

    def setting(self, name, default=None):
        return read_json(self.config).get(name, default)

    def save_setting(self, **values):
        """changes single settings in config.local.json; a file that cannot be read is kept aside instead of being lost"""
        now = read_json(self.config)
        if values.items() <= now.items():
            return
        if not now and self.config.exists() and self.config.read_text(encoding='utf-8', errors='replace').strip() not in ('', '{}'):
            os.replace(self.config, self.config.with_name(self.config.name + '.broken'))
        write_json(self.config, {**now, **values})

    def remember(self, **values):
        now = read_json(self.state)
        if any(now.get(k) != v for k, v in values.items()):
            write_json(self.state, {**now, **values})

    def recall(self, name, default=None):
        return read_json(self.state).get(name, default)

    def setting_off(self, name):
        """a switch of the launcher itself, set by hand in launcher.json: {"updates": false}"""
        return self.recall(name) is False

    def server_python(self):
        """the Python that has the server's packages: the private one of a release, or the clone's .venv"""
        if self.packaged:
            exe = Path(sys.executable)
            if exe.name.lower() == 'pythonw.exe':
                exe = exe.with_name('python.exe')
            return exe
        return self.root / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def version(root):
    try:
        return (Path(root) / 'VERSION').read_text(encoding='utf-8').strip()
    except OSError:
        return ''
