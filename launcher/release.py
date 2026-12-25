"""Releases on GitHub: is there a newer one, and (for a git clone) the engine and web app that belong to this version."""
import json, os, platform, re, shutil, tarfile
from pathlib import Path

from . import net

API = 'https://api.github.com/repos/'


def engine_name(windows=os.name == 'nt'):
    return 'simlab-engine' + ('.exe' if windows else '')


def engine_folder(root):
    """where simlab.config looks for a binary that was not built here"""
    import sys
    return Path(root) / 'engine' / 'bin' / f'{sys.platform}-{platform.machine().lower()}'


def assets(windows=os.name == 'nt'):
    """names of the release files a clone needs: engine, web app"""
    return ('simlab-engine-windows-x64.exe' if windows else 'simlab-engine-linux-x64'), 'web-dist.tar.gz'


def repo_of(paths):
    """owner/name this copy came from: written into a release, or the clone's origin"""
    if r := paths.release.get('repo'):
        return r
    git = paths.root / '.git'
    try:
        if git.is_file():                                   # a worktree or submodule
            folder = Path(re.match(r'gitdir:\s*(.+)', git.read_text(encoding='utf-8'))[1].strip())
            git = (paths.root / folder).resolve()
            if (git / 'commondir').is_file():
                git = (git / (git / 'commondir').read_text(encoding='utf-8').strip()).resolve()
        text = (git / 'config').read_text(encoding='utf-8', errors='replace')
    except (OSError, TypeError):
        return ''
    remotes = dict(re.findall(r'\[remote "([^"]+)"\][^\[]*?^\s*url\s*=\s*(\S+)', text, re.M))
    for name in ('upstream', 'origin'):
        if m := re.search(r'github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$', remotes.get(name, '')):
            return m[1]
    return ''


def number(v):
    """sortable version; a pre-release sorts before its release"""
    m = re.fullmatch(r'v?(\d+(?:\.\d+)*)(?:-(.+))?', v or '')
    return (tuple(map(int, m[1].split('.'))), m[2] is None, m[2] or '') if m else None


def newer(have, offered):
    a, b = number(have), number(offered)
    return bool(a and b and b > a)


def latest(repo, get=net.get):
    """(version, page) of the newest release, None when there is none or GitHub does not answer"""
    try:
        r = json.loads(get(f'{API}{repo}/releases/latest'))
        page = r.get('html_url') or ''
        return (r['tag_name'].lstrip('v'), page) if page.startswith('https://github.com/') else None
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def parse_sums(text):
    return {m[2]: m[1].lower() for m in re.finditer(r'^([0-9a-fA-F]{64}) [ *](\S+)\s*$', text, re.M)}


def source_repo(repo, get=net.get):
    """the repository a fork was made from (forks have no releases of their own), else ''"""
    try:
        return (json.loads(get(API + repo)).get('source') or {}).get('full_name') or ''
    except (OSError, ValueError, AttributeError):
        return ''


def have_parts(root, version):
    """(engine there, web app there) for this version. What was built here always counts"""
    root = Path(root)
    stamp = {k: v for k, v in read(root / 'engine' / 'bin' / 'fetched.json').items()}
    engine = (root / 'engine' / 'build' / engine_name()).is_file() or (
        stamp.get('engine') == version and (engine_folder(root) / engine_name()).is_file())
    web = (root / 'web' / 'dist' / 'index.html').is_file() and stamp.get('web', version) == version
    return engine, web


def read(p):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def fetch_parts(root, version, repo, want, report, get=net.get, download=net.download):
    """downloads the engine and/or web app of release v<version>, checked against the release's SHA256SUMS"""
    root = Path(root)
    tmp = root / 'engine' / 'bin' / 'download'
    sums, base = None, ''
    for r in dict.fromkeys(filter(None, (repo, source_repo(repo, get) if repo else ''))):
        base = f'https://github.com/{r}/releases/download/v{version}/'
        try:
            sums = parse_sums(get(base + 'SHA256SUMS').decode('ascii', 'replace'))
            break
        except OSError:
            continue
    if not sums:
        raise LookupError(f'There is no release {version} to download the engine from.')
    names = dict(zip(('engine', 'web'), assets()))
    stamp = read(root / 'engine' / 'bin' / 'fetched.json')
    try:
        for part in want:
            name = names[part]
            if name not in sums:
                raise LookupError(f'Release {version} has no file {name}.')
            file = str(tmp / name)
            download(base + name, file, sums[name], lambda text, x=None, n=name: report(f'{n}: {text}', x))
            if part == 'engine':
                to = engine_folder(root) / engine_name()
                to.parent.mkdir(parents=True, exist_ok=True)
                os.chmod(file, 0o755)
                os.replace(file, to)
            else:
                unpack_web(file, root / 'web' / 'dist')
            stamp[part] = version
            (root / 'engine' / 'bin' / 'fetched.json').write_text(json.dumps(stamp), encoding='utf-8')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def unpack_web(archive, dist):
    new = dist.with_name('dist.new')
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)
    with tarfile.open(archive) as t:
        t.extractall(new, filter='data')
    if not (new / 'index.html').is_file():
        raise ValueError('the web app archive has no index.html')
    shutil.rmtree(dist, ignore_errors=True)
    os.replace(new, dist)
