"""Dialogs of the Linux desktop (kdialog or zenity) for a git clone whose Python has no tkinter."""
import os, subprocess, time

from . import Ui


def tool(h):
    """the dialog program that fits the desktop, else the one that is there"""
    kde = 'KDE' in h.env.get('XDG_CURRENT_DESKTOP', '').upper()
    return next((p for n in (('kdialog', 'zenity') if kde else ('zenity', 'kdialog')) if (p := h.which(n))), None)


def pick_command(exe, title, kind, start):
    start = start or os.path.expanduser('~')
    if os.path.basename(exe) == 'kdialog':
        return [exe, '--title', title, *(['--getexistingdirectory', start] if kind == 'folder' else ['--getopenfilename', start, 'EU4 (eu4 eu4.exe)'])]
    return [exe, '--file-selection', '--title', title, f'--filename={start}/', *(['--directory'] if kind == 'folder' else [])]


class ToolUi(Ui):
    def __init__(self, host):
        super().__init__(host)
        self.exe = tool(host)
        if not self.exe:
            raise OSError('neither kdialog nor zenity is installed')
        self.name = os.path.basename(self.exe)

    def call(self, cmd, watch=None):
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try:
            while p.poll() is None and (not watch or watch()):
                time.sleep(0.1)
        finally:                                            # answered, no longer needed, or we were told to end
            if p.poll() is None:
                p.terminate()
                p.wait()
        return p.returncode, p.stdout.read().strip()

    def ask(self, q, watch=None):
        """a list to choose from: neither program has room for four free buttons"""
        text = f'{q.headline}\n\n{q.text}' + (f'\n\n{q.detail[-3000:]}' if q.detail else '')
        if self.name == 'kdialog':
            text = text.replace('&', '&amp;').replace('<', '&lt;').replace('\n', '<br>')
            if len(q.buttons) == 1:
                self.call([self.exe, '--title', self.title(), '--error' if q.icon == 'error' else '--msgbox', text], watch)
                return q.buttons[0][0], False
            code, out = self.call([self.exe, '--title', self.title(), '--menu', text, *(x for b in q.buttons for x in b)], watch)
            a = out if code == 0 else ''
        else:
            if len(q.buttons) == 1:
                self.call([self.exe, '--error' if q.icon == 'error' else '--info', '--no-markup', '--width=520', '--title', self.title(), '--text', text], watch)
                return q.buttons[0][0], False
            rows = [x for n, (k, label) in enumerate(q.buttons) for x in ('TRUE' if not n else 'FALSE', k, label)]
            code, out = self.call([self.exe, '--list', '--radiolist', '--hide-header', '--width=560', '--height=420', '--title', self.title(),
                                   '--text', text.replace('&', '&amp;').replace('<', '&lt;'), '--column', '', '--column', '', '--column', '',
                                   '--hide-column=2', '--print-column=2', *rows], watch)
            a = out if code == 0 else ''
        if watch and not watch():
            return '', False
        a = a if a in dict(q.buttons) else q.buttons[-1][0]
        return a, bool(q.check) and a == q.quiet and self.yes(q.check + '?')

    def yes(self, text):
        cmd = [self.exe, '--yesno', text, '--title', self.title()] if self.name == 'kdialog' else [
            self.exe, '--question', '--no-markup', '--text', text, '--title', self.title()]
        return self.call(cmd)[0] == 0

    def title(self):
        from .. import NAME
        return NAME

    def pick(self, title, kind, start=''):
        code, out = self.call(pick_command(self.exe, title, kind, start))
        return out if code == 0 else ''


make = ToolUi
