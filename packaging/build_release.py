"""Makes the download for one platform: a folder with its own Python, all packages, the engine, the web app and the start script.

    python packaging/build_release.py --platform linux-x64 --engine engine/build/simlab-engine --repo owner/name
    python packaging/build_release.py --platform linux-x64 --allow-mock           trying it out without the engine

Needs uv (https://docs.astral.sh/uv) and web/dist. Everything downloaded is pinned by hash: Python in pins.json, the packages in
requirements.lock. A package without a real engine is refused unless --allow-mock is given, and then says MOCK in its name.
The other platform's package can be put together too (for a look), but only a native build is checked by running it."""
import argparse, gzip, hashlib, io, json, os, re, shutil, stat, subprocess, sys, tarfile, tempfile, time, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from launcher import net                                                            # noqa: E402

PLATFORMS = {'linux-x64': {'bin': 'linux-x86_64', 'uv': 'x86_64-manylinux_2_28', 'exe': 'simlab-engine', 'python': 'python/bin/python3',
                           'site': 'python/lib/python{v}/site-packages', 'lib': 'python/lib/python{v}', 'start': 'simmeiou.sh'},
             'windows-x64': {'bin': 'win32-amd64', 'uv': 'x86_64-pc-windows-msvc', 'exe': 'simlab-engine.exe', 'python': 'python/python.exe',
                             'site': 'python/Lib/site-packages', 'lib': 'python/Lib', 'start': 'SimMEIOU.bat'}}
HERE = 'windows-x64' if os.name == 'nt' else 'linux-x64'
APP = ('launcher/', 'server/simlab/', 'knobs/', 'tools/', 'realworld/', 'docs/INSTALL.md', 'docs/AGENT-RECIPES.md', 'AGENTS.md')
NOT_APP = ('launcher/tests/', 'tools/check_public.py', 'tools/test_')
TRIM = ('include', 'libs', 'share', 'Scripts', 'lib/pkgconfig', '{lib}/idlelib', '{lib}/turtledemo', '{lib}/ensurepip', '{lib}/pydoc_data',
        '{lib}/test', '{site}/pip', '{site}/pip-*.dist-info', 'tcl/tk8.6/demos', 'tcl/tix*', '{lib}/tkinter/tix.py', 'lib/tk9.0/demos', 'tcl/*.lib', 'tcl/nmake', 'bin/pip*', 'bin/idle*',
        'bin/pydoc*', 'bin/python*-config', 'bin/2to3*')


def sh(*cmd, **kw):
    print('$', *cmd, flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def runtime(platform, pins, cache, stage):
    p = pins['python']
    f = p['files'][platform]
    file = cache / f['name']
    if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != f['sha256']:
        net.download(f"{p['project']}/releases/download/{p['release']}/{f['name'].replace('+', '%2B')}", str(file), f['sha256'])
    with tarfile.open(file) as t:
        t.extractall(stage, filter='tar')


def trim(stage, names):
    for pattern in TRIM:
        pattern = pattern.replace('{lib}', names['lib'][7:]).replace('{site}', names['site'][7:])
        for p in (stage / 'python').glob(pattern):
            shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()


def packages(stage, names, version):
    sh('uv', 'pip', 'install', '--no-config', '--quiet', '--target', stage / names['site'], '--python-platform', names['uv'], '--python-version', version,
       '--require-hashes', '--only-binary', ':all:', '--link-mode', 'copy', '--no-compile-bytecode', '-r', ROOT / 'packaging' / 'requirements.lock')
    shutil.rmtree(stage / names['site'] / 'bin', ignore_errors=True)
    for p in (*(stage / names['site']).glob('numpy/**/tests'), stage / names['site'] / '.lock'):
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)


def app(stage, names, mock):
    listed = subprocess.run(['git', '-C', ROOT, 'ls-files', '-z', '-co', '--exclude-standard'], check=True, capture_output=True).stdout.decode().split('\0')
    for f in listed:
        if f == names['start'] or f.startswith(APP) and not f.startswith(NOT_APP) or mock and f == 'server/mock_engine.py':
            if (ROOT / f).is_file():
                (stage / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / f, stage / f)


def licences(stage, names, pins):
    out = stage / 'licenses'
    out.mkdir()
    lines = ['SimMEIOU 2000: see LICENSE in the folder above.' if (ROOT / 'LICENSE').is_file() else 'SimMEIOU 2000: no licence chosen yet.',
             f"Python {pins['python']['version']}: python.txt. Built by {pins['python']['project']}, with the libraries in python-libraries/."]
    python = next(p for p in (stage / names['lib'] / 'LICENSE.txt', stage / 'python' / 'LICENSE.txt') if p.is_file())
    shutil.copyfile(python, out / 'python.txt')
    shutil.copytree(ROOT / 'packaging' / 'licenses-python', out / 'python-libraries')
    for d in sorted((stage / names['site']).glob('*.dist-info')):
        name = d.name[:-10]
        files = [f for f in sorted(d.rglob('*')) if f.is_file() and re.match(r'LICEN[CS]E|COPYING|NOTICE|AUTHORS', f.name, re.I)]
        if not files:
            raise SystemExit(f'{name} has no licence file')
        (out / f'{name}.txt').write_text('\n\n'.join(f.read_text(encoding='utf-8', errors='replace') for f in files), encoding='utf-8')
        lines.append(f'{name}: {name}.txt')
    lines.append('Web app: web/dist/licenses.txt')
    (out / 'README.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    if (ROOT / 'LICENSE').is_file():
        shutil.copyfile(ROOT / 'LICENSE', stage / 'LICENSE')


def engine_version(exe):
    out = subprocess.run([str(exe), 'version'], check=True, capture_output=True, timeout=30, stdin=subprocess.DEVNULL).stdout
    return json.loads(out)


def engine(stage, names, platform, exe):
    to = stage / 'engine' / 'bin' / names['bin'] / names['exe']
    to.parent.mkdir(parents=True)
    shutil.copyfile(exe, to)
    to.chmod(0o755)
    head = to.read_bytes()[:4]
    if head[:4] != b'\x7fELF' and head[:2] != b'MZ' or (head[:2] == b'MZ') != (platform == 'windows-x64'):
        raise SystemExit(f'{exe} is not a program for {platform}')
    if platform != HERE:
        return 'unchecked'
    v = engine_version(to)
    if 'mock' in f"{v['engine']} {v['version']}".lower():
        raise SystemExit('this is the mock engine; its numbers are made up')
    return f"{v['engine']} {v['version']}"


def check(stage, mock, secrets):
    """what must never be in a download"""
    bad = []
    if not mock:
        bad += [f'{p.relative_to(stage)}: mock engine' for p in stage.rglob('*mock*') if 'mock_engine' in p.name]
    for p in stage.rglob('*'):
        if p.is_symlink() and not p.resolve().is_relative_to(stage.resolve()):
            bad.append(f'{p.relative_to(stage)}: link out of the folder')
        elif p.is_file():
            data = p.read_bytes()
            # packages from PyPI (pinned by hash) name the home folder of the machine that built them, and GitHub's machines all have the same one
            known = secrets - {str(Path.home()).encode()} if 'site-packages' in p.parts else secrets
            bad += [f'{p.relative_to(stage)}: contains a path of the build machine' for s in known if s in data]
    if bad:
        raise SystemExit('\n'.join(bad[:20]))


def archive(stage, out, epoch):
    """the same content gives the same file: sorted, one time stamp, no user names"""
    files = sorted(p for p in stage.rglob('*') if p.is_symlink() or not p.is_dir())
    if out.suffix == '.zip':
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in files:
                i = zipfile.ZipInfo(f'{stage.name}/{p.relative_to(stage).as_posix()}', time.gmtime(epoch)[:6])
                i.compress_type, i.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
                z.writestr(i, p.read_bytes(), compresslevel=9)
        return
    with open(out, 'wb') as raw, gzip.GzipFile('', 'wb', 9, raw, epoch) as gz, tarfile.open(fileobj=gz, mode='w', format=tarfile.PAX_FORMAT) as t:
        for p in files:
            i = t.gettarinfo(p, f'{stage.name}/{p.relative_to(stage).as_posix()}')
            i.uid = i.gid = 0
            i.uname = i.gname = ''
            i.mtime = epoch
            i.mode = 0o755 if i.mode & stat.S_IXUSR or p.name == 'simmeiou.sh' else 0o644
            if i.islnk():                                   # hard links are stored as files of their own
                i.type, i.linkname, i.size = tarfile.REGTYPE, '', p.stat().st_size
            t.addfile(i, io.BytesIO(p.read_bytes()) if i.isreg() else None)


def build(a):
    pins = json.loads((ROOT / 'packaging' / 'pins.json').read_text(encoding='utf-8'))
    short = '.'.join(pins['python']['version'].split('.')[:2])
    names = {k: v.replace('{v}', short) for k, v in PLATFORMS[a.platform].items()}
    version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    mock = a.engine is None
    if mock and not a.allow_mock:
        raise SystemExit('no --engine given. A release needs the real engine; --allow-mock makes a package for trying out the rest.')
    if not (a.web / 'index.html').is_file():
        raise SystemExit(f'{a.web} has no web app: cd web && npm ci && npm run build')
    if not (a.web / 'licenses.txt').is_file() and not mock:
        raise SystemExit('web/dist has no licenses.txt: python packaging/web_licenses.py')
    epoch = int(os.environ.get('SOURCE_DATE_EPOCH') or subprocess.run(['git', '-C', ROOT, 'log', '-1', '--format=%ct'], capture_output=True, text=True).stdout or 0)
    a.cache.mkdir(parents=True, exist_ok=True)
    a.out.mkdir(parents=True, exist_ok=True)
    name = f"SimMEIOU-2000-{version}{'-MOCK' if mock else ''}-{a.platform}"
    with tempfile.TemporaryDirectory(prefix='simmeiou-build-') as tmp:
        stage = Path(tmp).resolve() / name
        stage.mkdir()
        runtime(a.platform, pins, a.cache, stage)
        packages(stage, names, short)
        app(stage, names, mock)
        shutil.copytree(a.web, stage / 'web' / 'dist', ignore=shutil.ignore_patterns('*.map'))
        what = 'mock' if mock else engine(stage, names, a.platform, a.engine)
        trim(stage, names)
        licences(stage, names, pins)
        page = f'\nNews and problems: https://github.com/{a.repo}' if a.repo else ''
        text = (ROOT / 'packaging' / 'README.txt').read_text(encoding='utf-8').replace('{version}', version).replace('{page}', page)
        (stage / 'README.txt').write_text(text, encoding='utf-8', newline='\r\n' if a.platform[0] == 'w' else '\n')
        if a.platform[0] == 'w':
            bat = (stage / names['start']).read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
            (stage / names['start']).write_bytes(bat)
        else:
            (stage / names['start']).chmod(0o755)
        (stage / 'release.json').write_text(json.dumps({'version': version, 'platform': a.platform, 'engine': what, 'repo': a.repo}, indent=1) + '\n',
                                            encoding='utf-8')
        if a.platform == HERE:                              # compiled files make the start faster; the folder may be read-only
            sh(stage / names['python'], '-I', '-B', '-m', 'compileall', '-q', '-f', '-j', '0', '--invalidation-mode', 'unchecked-hash', '-s', stage, stage)
        check(stage, mock, {str(s).encode() for s in (ROOT, Path.home(), stage)})
        out = a.out / f"{name}{'.zip' if a.platform[0] == 'w' else '.tar.gz'}"
        archive(stage, out, epoch)
    print(f'{out}  {out.stat().st_size >> 20} MB  engine: {what}')
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--platform', choices=PLATFORMS, default=HERE)
    ap.add_argument('--engine', type=Path, help='the built engine binary')
    ap.add_argument('--web', type=Path, default=ROOT / 'web' / 'dist')
    ap.add_argument('--repo', default=os.environ.get('GITHUB_REPOSITORY', ''), help='owner/name on GitHub, for the update check')
    ap.add_argument('--allow-mock', action='store_true')
    ap.add_argument('--out', type=Path, default=ROOT / 'build' / 'release')
    ap.add_argument('--cache', type=Path, default=ROOT / 'build' / 'cache')
    return build(ap.parse_args(argv))


if __name__ == '__main__':
    main()
