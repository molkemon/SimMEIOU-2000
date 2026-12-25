"""Windows and dialogs. `choose` takes the best of what this computer has: Tk (part of a release's private Python and of most Pythons),
else kdialog or zenity on Linux, else the dialogs of Windows itself, else plain text in the terminal."""
import importlib, os, sys
from dataclasses import dataclass, field


@dataclass
class Ask:
    """One question. Closing the window means the last button."""
    headline: str
    text: str
    buttons: list = field(default_factory=lambda: [('ok', 'OK')])        # (answer, label); the first one is the suggested one
    detail: str = ''                # commands, log lines: shown in a box, can be selected
    check: str = ''                 # label of a check box
    copy: bool = False              # offer "Copy details"
    icon: str = 'info'              # info | warn | error
    quiet: str = ''                 # answer when nobody can be asked (no terminal); '' = the last button


class Ui:
    name = ''

    def __init__(self, host):
        self.h = host

    def ask(self, q, watch=None):
        """(answer, check box). watch: a function; the question goes away with the answer '' as soon as it returns False"""
        raise NotImplementedError

    def pick(self, title, kind, start=''):
        """path of a file or folder the person chose, '' when they changed their mind"""
        raise NotImplementedError

    def work(self, headline, job, cancel=True):
        """runs job(report) and returns its result; report(text, fraction) raises net.Cancelled after a click on Cancel"""
        return job(lambda text, part=None: None)

    def say(self, line):
        """progress that only a terminal shows"""

    def signal(self, *_):
        raise KeyboardInterrupt

    def show_log(self, app):
        path = str(app.service.log)
        if os.name == 'nt':
            os.startfile(path)
        else:
            self.h.run(['xdg-open', path], timeout=20)

    def run(self, app):
        """stays until the person quits; returns the exit code"""
        from .. import NAME
        while True:
            text = f'{app.service.url}\n\nThis window keeps it running. Quit ends it.'
            if app.news:
                text += f'\n\nVersion {app.news[0]} is available: {app.news[1]}'
            a, _ = self.ask(Ask(f'{NAME} is running', text, [('open', 'Open'), ('log', 'Show log'), ('quit', 'Quit')]), app.service.alive)
            if not app.service.alive():
                if not app.crashed():
                    return 1
            elif a == 'open':
                app.show(app.service.url)
            elif a == 'log':
                self.show_log(app)
            elif app.may_quit():
                return 0

    def close(self):
        pass


def display(host):
    return host.windows or bool(host.env.get('DISPLAY') or host.env.get('WAYLAND_DISPLAY'))


def choose(host, headless=False, only=''):
    """a Ui; `only` names one of them (tests)"""
    names = ['tk', 'windows' if host.windows else 'tools', 'text']
    if headless or not display(host):
        names = ['text']
    for n in [only] if only else names:
        try:
            return importlib.import_module(f'launcher.ui.{n}').make(host)
        except Exception as e:                  # no tkinter, no X server, no dialog program: the next one
            if only or n == 'text':
                raise
            print(f'{n} dialogs are not available: {e}', file=sys.stderr)
