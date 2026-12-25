"""First start in a git clone: .venv with the pinned packages, then the engine and the web app (downloaded, or built here)."""
import os, shutil, subprocess, sys
from pathlib import Path

from . import release
from .host import clean_env

NODE = 'https://nodejs.org'


class Problem(Exception):
    """something the person can solve; the text says how"""


def step(cmd, log, cwd=None, report=None):
    """runs one command with its output in the log; report() is called while it runs and may raise Cancelled"""
    flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
    with open(log, 'ab') as out:
        out.write(('$ ' + ' '.join(map(str, cmd)) + '\n').encode())
        out.flush()
        p = subprocess.Popen(list(map(str, cmd)), cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                             env=clean_env(os.environ), **flags)
        try:
            while True:
                try:
                    return p.wait(0.2)
                except subprocess.TimeoutExpired:
                    if report:
                        report()
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()


def have_packages(paths):
    stamp = paths.root / '.venv' / 'requirements.done'      # run.sh writes the same one
    return paths.server_python().is_file() and stamp.is_file() and stamp.read_bytes() == (paths.root / 'server' / 'requirements.txt').read_bytes()


def ready(paths, from_source=False, mock=False):
    """nothing to do: the normal case from the second start on"""
    engine, web = release.have_parts(paths.root, paths.version)
    return not from_source and have_packages(paths) and (engine or mock) and web


def packages(paths, report, log, python=sys.executable):
    if have_packages(paths):
        return
    root, venv = paths.root, paths.root / '.venv'
    exe = paths.server_python()
    if not exe.is_file():
        report('Creating .venv')
        shutil.rmtree(venv, ignore_errors=True)
        base = Path(python)
        if base.name.lower() == 'pythonw.exe':
            base = base.with_name('python.exe')
        if step([base, '-m', 'venv', venv], log, report=lambda: report('Creating .venv')):
            shutil.rmtree(venv, ignore_errors=True)
            raise Problem('Python could not create a virtual environment. On Debian, Ubuntu and Mint the package python3-venv is missing: '
                          'sudo apt install python3-venv')
    say = lambda: report('Downloading the Python packages')
    say()
    if step([exe, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-input', '--require-hashes', '--only-binary', ':all:',
             '-r', root / 'packaging' / 'requirements.lock'], log, report=say):
        raise Problem('The Python packages could not be installed. Is this computer online? A brand-new Python version may also not be supported yet; '
                      'the environment variable SIMLAB_PYTHON chooses another one.')
    shutil.copyfile(root / 'server' / 'requirements.txt', venv / 'requirements.done')


def tool(name, why):
    if exe := shutil.which(name):
        return exe
    raise Problem(f'{name} was not found. {why}')


def build(paths, parts, report, log):
    """builds from source what `parts` names: engine (CMake, C++20) and web (Node)"""
    root = paths.root
    if 'engine' in parts:
        src, out = root / 'engine', root / 'engine' / 'build'
        if not (src / 'CMakeLists.txt').is_file():
            raise Problem('This checkout has no engine source (engine/CMakeLists.txt).')
        cmake = tool('cmake', 'Building the engine needs CMake and a C++20 compiler (Windows: "Desktop development with C++" of Visual Studio).')
        say = lambda: report('Building the engine')
        if (step([cmake, '-S', src, '-B', out, '-DCMAKE_BUILD_TYPE=Release'], log, report=say)
                or step([cmake, '--build', out, '--config', 'Release', '--parallel'], log, report=say)):
            raise Problem('The engine could not be built. The log has the compiler\'s messages.')
        name = release.engine_name()
        if (made := out / 'Release' / name).is_file():      # Visual Studio puts it one folder deeper
            shutil.copy2(made, out / name)
        if not (out / name).is_file():
            raise Problem(f'The build ended without {name}.')
    if 'web' in parts:
        npm = tool('npm', f'Building the web app needs Node.js 22 or newer: {NODE}')
        say = lambda: report('Building the web app')
        if step([npm, 'ci', '--no-audit', '--no-fund'], log, root / 'web', say) or step([npm, 'run', 'build'], log, root / 'web', say):
            raise Problem('The web app could not be built. The log has the messages of the build.')


def parts(paths, report, log, from_source=False, mock=False):
    """makes sure that the engine and the web app are there"""
    if from_source:
        return build(paths, ('engine', 'web'), report, log)
    have = dict(zip(('engine', 'web'), release.have_parts(paths.root, paths.version)))
    if mock:
        have['engine'] = True                               # simlab.config falls back to the mock engine
    if want := [k for k, v in have.items() if not v]:
        repo = release.repo_of(paths)
        if not repo:
            raise Problem('This folder is not a git clone of a GitHub repository, so it is unknown where its engine comes from. '
                          'Use the release download, or build from source: start with --build.')
        try:
            release.fetch_parts(paths.root, paths.version, repo, want, report)
        except LookupError as e:
            raise Problem(f'{e} Build it from source instead: start with --build (needs a C++ compiler, CMake and Node.js).') from None
