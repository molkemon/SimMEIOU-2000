"""`simmeiou.sh cli ...` and `SimMEIOU.bat cli ...`: the command line of the server package, in the Python that has its packages.

No windows and no questions. In a git clone the first use creates .venv. `cli setup` also gets the engine: downloaded from the matching release, or with
`cli setup --build` built here (CMake and a C++20 compiler). Standard output belongs to the command, everything from here goes to standard error."""
import os, subprocess, sys

from . import clone, git, net, release
from .host import clean_env

WINDOWS = os.name == 'nt'


def say(text):
    print(text, file=sys.stderr, flush=True)


class Report:
    """says each step once (the steps report again and again while they work)"""

    def __init__(self):
        self.last = ''

    def __call__(self, text, part=None):
        if text and text != self.last:
            self.last = text
            say(text)


def prepare(paths, argv):
    """what a clone needs before the command can run; returns the arguments for the command"""
    paths.prepare()
    building = '--build' in argv
    argv = [a for a in argv if a != '--build']
    if paths.packaged:
        return argv
    report, log = Report(), paths.logs / 'setup.log'
    clone.packages(paths, report, log)
    if argv[:1] == ['setup'] and not paths.setting('engine'):          # not when the settings name one
        if building:
            clone.build(paths, ('engine',), report, log)
        elif not release.have_parts(paths.root, paths.version)[0]:
            repo = release.repo_of(paths)
            try:
                if not repo:
                    raise LookupError('This folder is not a clone of a GitHub repository.')
                release.fetch_parts(paths.root, paths.version, repo, ['engine'], report)
            except (LookupError, OSError, ValueError) as e:
                say(f'No engine: {e} Build it with `cli setup --build` (needs CMake and a C++20 compiler).')
    return argv


def command(paths, argv):
    return [str(paths.server_python()), '-I', *(['-B'] if paths.packaged else []), '-X', 'utf8', str(paths.root / 'launcher' / 'cli_child.py'), *argv]


def environment(paths, git_path=''):
    env = clean_env(os.environ)
    env.update(SIMLAB_CONFIG=str(paths.config), SIMLAB_DATA=str(paths.data), PYTHONNOUSERSITE='1', SIMMEIOU_PROG='SimMEIOU.bat cli' if WINDOWS else './simmeiou.sh cli')
    if paths.packaged:
        env['PYTHONDONTWRITEBYTECODE'] = '1'
    folder = os.path.dirname(git_path)
    if folder and folder not in env.get('PATH', '').split(os.pathsep):              # the launcher's own git, which this PATH does not know
        env['PATH'] = os.pathsep.join([folder, env.get('PATH', '')])
    if bundle := net.ca_bundle(env):
        env['SSL_CERT_FILE'] = bundle
    return env


def data_folder(argv):
    """--data FOLDER of the command: settings and logs are kept there too, as with the launcher"""
    for n, a in enumerate(argv):
        if a == '--data' and n + 1 < len(argv):
            return os.path.abspath(argv[n + 1])
        if a.startswith('--data='):
            return os.path.abspath(a[7:])
    return None


def main(host, make_paths, argv):
    paths = make_paths(host, data_folder(argv))
    try:
        argv = prepare(paths, argv)
    except clone.Problem as e:
        say(str(e))
        return 4
    except OSError as e:
        say(f'The data folder {paths.data} cannot be used: {e}')
        return 4
    found = git.find(host, str(paths.data)) if WINDOWS else None
    cmd, env = command(paths, argv), environment(paths, found.path if found else '')
    if not WINDOWS:
        sys.stdout.flush()
        os.execve(cmd[0], cmd, env)
    try:
        return subprocess.call(cmd, env=env)
    except KeyboardInterrupt:                               # the command got it too and has cleaned up
        return 130
