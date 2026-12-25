"""Everything the launcher asks of the machine, behind one object, so that the decisions in eu4.py, git.py and net.py can be
tested for Windows on Linux and the other way round. Paths are plain strings; `h.path` is ntpath or posixpath."""
import os, re, shutil, subprocess, sys


class Host:
    windows = os.name == 'nt'
    path = os.path

    def __init__(self):
        self.env = os.environ
        self.home = os.path.expanduser('~')

    def join(self, *parts):
        return self.path.normpath(self.path.join(*parts))

    def is_dir(self, p):
        return bool(p) and os.path.isdir(p)

    def is_file(self, p):
        return bool(p) and os.path.isfile(p)

    def names(self, p):
        try:
            return sorted(os.listdir(p))
        except OSError:
            return []

    def read(self, p, limit=4 << 20):
        """text of a small file, None when it cannot be read"""
        try:
            with open(p, 'rb') as f:
                return f.read(limit).decode('utf-8', 'replace')
        except OSError:
            return None

    def drives(self):
        return [d for c in 'CDEFGHIJKLMNOPQRSTUVWXYZAB' if self.is_dir(d := f'{c}:\\')] if self.windows else []

    def registry(self, root, key, name):
        """a string value of the Windows registry from the 64 or the 32 bit view, else None"""
        if not self.windows:
            return None
        import winreg
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(getattr(winreg, root), key, 0, winreg.KEY_READ | view) as k:
                    v = winreg.QueryValueEx(k, name)[0]
                    if isinstance(v, str) and v:
                        return os.path.expandvars(v)
            except OSError:
                pass
        return None

    def which(self, name, dirs=None):
        """program `name` on the PATH, or only in `dirs`; never in the current folder"""
        dirs = self.env.get('PATH', '').split(os.pathsep) if dirs is None else dirs
        dirs = [d for d in dirs if d and self.path.isabs(d)]
        return shutil.which(name, path=os.pathsep.join(dirs)) if dirs else None

    def run(self, cmd, timeout=None, console=False):
        """(exit code, output) of a program started from an argument list, never through a shell. console: show it in a window
        of its own on Windows, because it asks questions there; the output is not collected then"""
        flags = {}
        if self.windows:
            flags['creationflags'] = subprocess.CREATE_NEW_CONSOLE if console else subprocess.CREATE_NO_WINDOW
        pipe = None if console else subprocess.PIPE
        try:
            p = subprocess.run(cmd, stdin=None if console else subprocess.DEVNULL, stdout=pipe, stderr=subprocess.STDOUT if pipe else None,
                               timeout=timeout, env=clean_env(self.env), **flags)
        except FileNotFoundError:
            return 127, 'not found'
        except subprocess.TimeoutExpired:
            return 124, 'no answer'
        except OSError as e:
            return getattr(e, 'winerror', None) or 126, str(e)
        return p.returncode, (p.stdout or b'').decode('utf-8', 'replace')


def clean_env(env):
    """the environment without what could redirect our Python or its programs"""
    return {k: v for k, v in env.items() if not re.match(r'PYTHON|TCL_LIBRARY|TK_LIBRARY', k.upper())}


def python_ok():
    return sys.version_info >= (3, 11)
