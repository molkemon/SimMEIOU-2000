"""A computer made of a dictionary, and a person who answers from a list."""
import ntpath, posixpath, types

from launcher.ui import Ui

GAME_FILES = ('common/a.txt', 'map/default.map', 'map/provinces.bmp', 'history/provinces/1.txt', 'history/countries/A.txt', 'localisation/a.yml', 'eu4.exe')


class FakeHost:
    """files: {path: text or None}; registry: {(root, key, name): value}; programs: {path: (exit code, output) or function}"""

    def __init__(self, windows=True, files=(), registry=(), programs=(), env=None, home=None):
        self.windows, self.path = windows, ntpath if windows else posixpath
        self.home = home or (r'C:\Users\Jürgen Müller' if windows else '/home/jürgen')
        self.env = env if env is not None else (
            {'LOCALAPPDATA': self.home + r'\AppData\Local', 'ProgramFiles': r'C:\Program Files', 'PROGRAMDATA': r'C:\ProgramData', 'PATH': r'C:\Windows\System32'}
            if windows else {'PATH': '/usr/bin:/bin'})
        self.registry_values = dict(registry)
        self.files, self.programs, self.ran = {}, {}, []
        for p, text in dict(files).items():
            self.add(p, text)
        for p, answer in dict(programs).items():
            self.program(p, answer)

    def key(self, p):
        p = self.path.normpath(p)
        return p.lower() if self.windows else p

    def add(self, p, text=''):
        self.files[self.key(p)] = text

    def program(self, p, answer=(0, '')):
        self.add(p)
        self.programs[self.key(p)] = answer

    def game(self, folder, without=()):
        for f in GAME_FILES:
            if not f.startswith(tuple(without) or ('\0',)):
                self.add(self.join(folder, *f.split('/')))

    def join(self, *parts):
        return self.path.normpath(self.path.join(*parts))

    def is_file(self, p):
        return bool(p) and self.key(p) in self.files

    def is_dir(self, p):
        return bool(p) and any(f.startswith(self.key(p).rstrip('\\/') + self.path.sep) for f in self.files)

    def names(self, p):
        top = self.key(p).rstrip('\\/') + self.path.sep
        return sorted({f[len(top):].split(self.path.sep)[0] for f in self.files if f.startswith(top)})

    def read(self, p, limit=0):
        return self.files.get(self.key(p))

    def drives(self):
        return [f'{c}:\\' for c in 'CDEFGHIJ' if self.is_dir(f'{c}:\\')] if self.windows else []

    def registry(self, root, key, name):
        return self.registry_values.get((root, key, name))

    def which(self, name, dirs=None):
        names = [name] if '.' in name or not self.windows else [name + '.exe']
        for d in self.env.get('PATH', '').split(';' if self.windows else ':') if dirs is None else dirs:
            for n in names:
                if self.is_file(p := self.join(d, n)):
                    return p
        return None

    def run(self, cmd, timeout=None, console=False):
        assert isinstance(cmd, list), 'commands are argument lists'
        self.ran.append(cmd)
        a = self.programs.get(self.key(cmd[0]), (127, 'not found'))
        return a(cmd) if callable(a) else a


class Person(Ui):
    """answers questions from `answers`: a button, (button, check box), or for pick a path. Records what was shown"""
    name = 'person'

    def __init__(self, *answers):
        super().__init__(None)
        self.answers, self.asked, self.said = list(answers), [], []

    def ask(self, q, watch=None):
        self.asked.append(q)
        assert self.answers, f'nobody expected: {q.headline} / {q.text} / {q.detail}'
        a = self.answers.pop(0)
        a = a if isinstance(a, tuple) else (a, False)
        assert a[0] in dict(q.buttons), f'{a[0]} is not offered by {q.headline}: {q.buttons}'
        return a

    def pick(self, title, kind, start=''):
        return self.answers.pop(0)

    def say(self, line=''):
        self.said.append(line)

    def run(self, app):
        return 0


def options(**kw):
    return types.SimpleNamespace(**{**dict(headless=False, no_browser=False, eu4=None, no_git=False, port=None, data=None, no_update_check=True,
                                           check=False, build=False, mock=False), **kw})
