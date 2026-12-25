"""Plain text: no display, --headless, or nothing better on this computer. Asks only when somebody can answer."""
import os, sys, threading

from .. import net
from . import Ui


class TextUi(Ui):
    name = 'text'

    def __init__(self, host, inp=None, out=None):
        super().__init__(host)
        self.inp, self.out = inp or sys.stdin, out or sys.stdout

    def say(self, line=''):
        print(line, file=self.out, flush=True)

    def tty(self):
        try:
            return bool(self.inp and self.inp.isatty())
        except ValueError:
            return False

    def line(self, prompt):
        """one line of input, None at the end of input"""
        self.out.write(prompt)
        self.out.flush()
        s = self.inp.readline()
        return s.strip() if s else None

    def ask(self, q, watch=None):
        self.say(f'\n{q.headline}\n{q.text}')
        if q.detail:
            self.say('\n' + '\n'.join('    ' + s for s in q.detail.splitlines()))
        if not self.tty():
            return q.quiet or q.buttons[-1][0], False
        if len(q.buttons) == 1:
            return q.buttons[0][0], False
        for n, (_, label) in enumerate(q.buttons, 1):
            self.say(f'  {n}  {label}')
        while True:
            s = self.line(f'Your choice [1-{len(q.buttons)}]: ')
            if s is None:
                return q.buttons[-1][0], False
            if s.isdigit() and 1 <= int(s) <= len(q.buttons):
                a = q.buttons[int(s) - 1][0]
                again = bool(q.check) and a == q.quiet and (self.line(f'{q.check}? [y/N]: ') or '').lower().startswith('y')
                return a, again

    def pick(self, title, kind, start=''):
        return (self.line(f'{title}\nFull path (empty = back): ') or '') if self.tty() else ''

    def work(self, headline, job, cancel=True):
        last = [None]
        self.say(headline + '...')

        def report(text, part=None):
            what = text if part is None else f'{text.split(":")[0]}: {int(part * 10) * 10} %'
            if what and what != last[0]:
                last[0] = what
                self.say('  ' + what)
        return job(report)

    def run(self, app):
        self.say('Press Ctrl+C to stop.' if self.tty() else 'Running until it is stopped.')
        closed = threading.Event()
        if app.o.end_with_stdin:
            threading.Thread(target=lambda: (drain(self.inp.fileno()), closed.set()), daemon=True).start()
        try:
            while app.service.alive():
                if closed.wait(0.3):
                    raise KeyboardInterrupt
        except (KeyboardInterrupt, net.Cancelled):
            self.say('Stopping...')
            return 0
        self.say(f'The server ended by itself. The last lines of {app.service.log}:\n{app.service.tail(40, True)}')
        return 1


def drain(fd):
    try:
        while os.read(fd, 1024):
            pass
    except OSError:
        pass


make = TextUi
