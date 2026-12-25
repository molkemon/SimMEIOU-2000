"""Finding git, and the ways to get it. Nothing here installs anything by itself: the app calls these after a click."""
import hashlib, os, re, shutil, zipfile
from dataclasses import dataclass, field

MINIMUM = (2, 30)
PAGE = 'https://git-scm.com/downloads'
# Portable git of the Git for Windows project. Version, address and hash belong together; docs/RELEASING.md says how to renew them.
MINGIT = {'version': '2.56.1.2', 'sha256': 'e9a9cad9be796c049d2bf709aadb728d85615011675b8e0c67548bda66f30d28', 'size': 52686313,
          'url': 'https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/MinGit-2.56.1.2-64-bit.zip'}
WINGET = ['install', '--id', 'Git.Git', '-e', '--source', 'winget']
WINGET_CANCELLED = {1223, 1602, 0x8A150005, 0x8A150077, 0x8A15010C}
SYSTEM_DIRS = ('/usr/bin', '/bin', '/usr/sbin', '/sbin')             # package managers are taken from here only
MANAGERS = {'apt-get': ('install', '-y', 'git'), 'dnf': ('install', '-y', 'git'), 'pacman': ('-S', '--needed', '--noconfirm', 'git'),
            'zypper': ('--non-interactive', 'install', 'git')}
FAMILIES = {'debian': 'apt-get', 'ubuntu': 'apt-get', 'linuxmint': 'apt-get', 'fedora': 'dnf', 'rhel': 'dnf', 'centos': 'dnf', 'arch': 'pacman',
            'archlinux': 'pacman', 'cachyos': 'pacman', 'manjaro': 'pacman', 'suse': 'zypper', 'opensuse': 'zypper',
            'opensuse-tumbleweed': 'zypper', 'opensuse-leap': 'zypper'}


@dataclass
class Git:
    path: str
    version: tuple

    @property
    def text(self):
        return '.'.join(map(str, self.version))


def mingit_exe(h, data):
    return h.join(data, 'git', f"mingit-{MINGIT['version']}", 'cmd', 'git.exe')


def places(h, data=''):
    """where git may be although the PATH of this process does not know it: installed a moment ago, or our own copy"""
    if not h.windows:
        return [h.join(p, 'git') for p in ('/usr/bin', '/usr/local/bin', '/bin', '/home/linuxbrew/.linuxbrew/bin', '/run/current-system/sw/bin',
                                           h.join(h.home, '.nix-profile/bin'), h.join(h.home, '.local/bin'))]
    dirs = []
    for root in ('HKEY_LOCAL_MACHINE', 'HKEY_CURRENT_USER'):
        if p := h.registry(root, r'SOFTWARE\GitForWindows', 'InstallPath'):
            dirs.append(h.join(p, 'cmd'))
    dirs += [h.join(e, 'Git', 'cmd') for k in ('ProgramFiles', 'ProgramW6432', 'ProgramFiles(x86)') if (e := h.env.get(k))]
    if local := h.env.get('LOCALAPPDATA'):
        dirs.append(h.join(local, 'Programs', 'Git', 'cmd'))
    for root, key in (('HKEY_CURRENT_USER', 'Environment'),
                      ('HKEY_LOCAL_MACHINE', r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment')):
        dirs += [d for d in (h.registry(root, key, 'Path') or '').split(';') if h.path.isabs(d)]
    return [h.join(d, 'git.exe') for d in dirs] + ([mingit_exe(h, data)] if data else [])


def probe(h, path):
    code, out = h.run([path, '--version'], timeout=15)
    m = re.search(r'git version (\d+)\.(\d+)(?:\.(\d+))?', out)
    return Git(path, tuple(int(x or 0) for x in m.groups())) if code == 0 and m else None


def find(h, data=''):
    """a working git that is new enough, else the newest too old one, else None"""
    old, tried = None, set()
    first = h.which('git')
    for p in ([first] if first else []) + [p for p in places(h, data) if h.is_file(p)]:
        if p in tried:
            continue
        tried.add(p)
        if g := probe(h, p):
            if g.version >= MINIMUM:
                return g
            old = max(old or g, g, key=lambda x: x.version)
    return old


@dataclass
class Plan:
    """one way to install git. command: what runs after the click ([] = only instructions); shown: what the person reads"""
    kind: str                                       # winget | mingit | package | manual
    command: list = field(default_factory=list)
    shown: str = ''
    why: str = ''


def os_release(h):
    text = h.read('/etc/os-release') or h.read('/usr/lib/os-release') or ''
    return {k: v.strip().strip('"\'') for k, v in re.findall(r'^(\w+)=(.*)$', text, re.M)}


def immutable(h, rel):
    """systems whose /usr is replaced as a whole: a package manager call there fails or is undone by the next update"""
    ids = f"{rel.get('ID', '')} {rel.get('VARIANT_ID', '')}".lower().split()
    return (h.is_file('/run/ostree-booted') or bool(h.which('transactional-update', SYSTEM_DIRS))
            or any(i in ('nixos', 'steamos', 'guix', 'silverblue', 'kinoite', 'vanilla', 'microos', 'aeon', 'kalpa', 'bazzite') for i in ids))


def linux_plan(h):
    rel = os_release(h)
    if immutable(h, rel):
        name = rel.get('PRETTY_NAME') or rel.get('NAME') or 'This system'
        return Plan('manual', why=f'{name} manages its programs as a whole, so git has to be added the way your system does it.')
    ids = [rel.get('ID', '').lower(), *rel.get('ID_LIKE', '').lower().split()]
    order = [FAMILIES[i] for i in ids if i in FAMILIES]
    for name in dict.fromkeys(order):
        if exe := h.which(name, SYSTEM_DIRS):
            args = [exe, *MANAGERS[name]]
            shown = ' '.join([name, *MANAGERS[name]])
            if pkexec := h.which('pkexec', SYSTEM_DIRS):
                return Plan('package', [pkexec, *args], 'pkexec ' + shown)
            return Plan('manual', shown='sudo ' + shown, why='Please run this command in a terminal:')
    return Plan('manual', why='Please install the package "git" with the package manager of your system.')


def windows_plans(h):
    out = []
    dirs = [h.join(d, r'Microsoft\WindowsApps')] if (d := h.env.get('LOCALAPPDATA')) else []
    if exe := h.which('winget.exe', dirs) or h.which('winget.exe'):
        out.append(Plan('winget', [exe, *WINGET], 'winget ' + ' '.join(WINGET)))
    out.append(Plan('mingit', shown=MINGIT['url']))
    return out


def plans(h):
    return windows_plans(h) if h.windows else [linux_plan(h)]


def outcome(plan, code, out=''):
    """'ok', 'cancelled' or a short reason for the exit code of an install command"""
    if code == 0:
        return 'ok'
    if plan.kind == 'winget':
        return 'cancelled' if code & 0xffffffff in WINGET_CANCELLED else f'winget ended with code {code & 0xffffffff:#x}'
    if plan.kind == 'package' and code in (126, 127) and 'not found' not in out:
        return 'cancelled'                          # pkexec: dialog closed, or not allowed
    last = [s for s in out.strip().splitlines() if s.strip()][-6:]
    return '\n'.join(last) or f'the command ended with code {code}'


def unpack_mingit(archive, data):
    """unpacks the checked archive to <data>/git/mingit-<version>; half-done folders never get the final name"""
    final = os.path.join(data, 'git', f"mingit-{MINGIT['version']}")
    part = final + '.part'
    shutil.rmtree(part, ignore_errors=True)
    os.makedirs(part)
    with zipfile.ZipFile(archive) as z:
        for i in z.infolist():
            parts = i.filename.replace('\\', '/').split('/')
            if i.filename.startswith(('/', '\\')) or '..' in parts or ':' in i.filename:
                raise ValueError(f'unexpected path in the archive: {i.filename}')
        z.extractall(part)
    if not os.path.isfile(os.path.join(part, 'cmd', 'git.exe')):
        raise ValueError('the archive has no cmd/git.exe')
    shutil.rmtree(final, ignore_errors=True)
    os.replace(part, final)
    return final


def sha256(path):
    d = hashlib.sha256()
    with open(path, 'rb') as f:
        while b := f.read(1 << 20):
            d.update(b)
    return d.hexdigest()
