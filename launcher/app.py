"""What a double click does, step by step. Talks to people only through a UI (launcher/ui), so tests can answer for them."""
import os, shutil, tempfile, threading, time, webbrowser

from . import NAME, clone, eu4, git, net, paths as P, release
from .service import Service
from .ui import Ask

EXIT_OK, EXIT_ERROR, EXIT_NO_EU4 = 0, 1, 3
DAY = 86400


class Exit(Exception):
    def __init__(self, code=EXIT_OK):
        self.code = code


class App:
    def __init__(self, host, ui, options, paths=None, browser=webbrowser.open):
        self.h, self.ui, self.o = host, ui, options
        self.paths = paths or P.Paths(host, options.data)
        self.browser = browser
        self.service = None
        self.news = None                    # (version, page) of a newer release
        self.lock = None

    # ---- the order of things
    def main(self):
        try:
            return self.steps()
        except Exit as e:
            return e.code
        except net.Cancelled:
            return EXIT_OK
        finally:
            if self.service:
                self.service.stop()
            if self.lock:
                self.lock.close()

    def steps(self):
        self.prepare()
        if self.open_running():
            return EXIT_OK
        self.claim()
        self.find_eu4()
        self.find_git()
        if not self.paths.packaged:
            self.set_up_clone()
        if self.o.check:
            self.ui.say('Everything is in place.')
            return EXIT_OK
        self.start()
        self.need_folder()
        self.open()
        threading.Thread(target=self.look_for_news, daemon=True).start()
        return self.ui.run(self)

    def prepare(self):
        try:
            self.paths.prepare()
        except OSError as e:
            where = 'Choose another folder with --data.' if self.paths.packaged else 'Move the folder of SimMEIOU to a place where you may write.'
            self.fail('The data folder is not writable', f'{NAME} keeps its settings, downloads and results in this folder, but may not write there. {where}',
                      f'{self.paths.data}\n{e}')

    def fail(self, headline, text, detail='', code=EXIT_ERROR):
        self.ui.ask(Ask(headline, text, [('exit', 'Close')], detail=detail, copy=bool(detail), icon='error'))
        raise Exit(code)

    # ---- only one at a time
    def known_ports(self):
        return [p for p in (self.paths.recall('port'),) if isinstance(p, int)]

    def want_port(self):
        p = self.o.port or self.paths.setting('port') or 8900
        return p if isinstance(p, int) and 0 < p < 65536 else 8900

    def open_running(self):
        """a second start only opens the browser"""
        known = [] if self.o.port else self.known_ports()
        port = next((p for p in dict.fromkeys([*known, self.want_port()]) if net.ours(p)), None)
        if port:
            self.ui.say(f'{NAME} is running already: http://localhost:{port}')
            self.show(f'http://localhost:{port}')
        return bool(port)

    def claim(self):
        """a lock on the data folder: two servers must never share it, also not when both were started in the same second"""
        while True:
            self.lock = lock(self.paths.data / 'launcher.lock')
            if self.lock:
                return
            end = time.monotonic() + 15

            def other(report):
                while time.monotonic() < end:
                    if any(net.ours(p) for p in self.known_ports() + [self.want_port()]):
                        return True
                    report('')
                    time.sleep(0.2)
                return False
            if self.ui.work(f'{NAME} is starting already', other):
                if self.open_running():
                    raise Exit
            a, _ = self.ui.ask(Ask(f'{NAME} is already open', 'Another window of it is waiting for an answer, or it is still closing. '
                                   'Please look for that window first.', [('again', 'Try again'), ('exit', 'Close')], icon='warn'))
            if a != 'again':
                raise Exit

    # ---- 1. the game
    def find_eu4(self):
        if self.o.eu4:
            found, why = eu4.settle(self.h, os.path.abspath(os.path.expanduser(self.o.eu4)))
            if not found:
                self.fail('That is not an EU4 installation', why, code=EXIT_NO_EU4)
            return self.use_eu4(found)
        old = self.paths.setting('eu4') or ''
        if found := eu4.find(self.h, old):
            return self.use_eu4(found)
        text = f'{NAME} reads names, borders and the map from your own copy of the game, so it needs to know where that is.'
        if old:
            text = f'It is no longer in {old}. If you moved it, please show me the new place.'
        headline, icon = 'No EU4 installation found', 'warn'
        while True:
            a, _ = self.ui.ask(Ask(headline, text, [('file', 'Browse for eu4.exe...' if self.h.windows else 'Browse for eu4...'),
                                                    ('folder', 'Choose the folder...'), ('exit', 'Exit')], icon=icon))
            if a not in ('file', 'folder'):
                raise Exit(EXIT_NO_EU4)
            picked = self.ui.pick('Where is Europa Universalis IV?', a, old)
            if not picked:
                continue
            found, why = eu4.settle(self.h, picked)
            if found:
                return self.use_eu4(found)
            headline, text = 'That is not the EU4 folder', why

    def use_eu4(self, found):
        if found != self.paths.setting('eu4'):
            self.paths.save_setting(eu4=found)
        self.eu4 = found
        self.ui.say(f'EU4: {found}')

    # ---- 2. git
    def find_git(self):
        self.git = git.find(self.h, str(self.paths.data))
        if self.git and self.git.version >= git.MINIMUM:
            return self.ui.say(f'git: {self.git.text} ({self.git.path})')
        if self.o.no_git or self.paths.recall('without_git'):
            return self.ui.say('git: not found, only local folders can be used')
        old = self.git
        self.git = None
        headline = 'git is not installed'
        text = (f'{NAME} needs git to load MEIOU branches, pull requests and commits from GitHub. Without it you can only use local folders.')
        if old:
            headline = f'git {old.text} is too old'
            text = f'{NAME} needs git {".".join(map(str, git.MINIMUM))} or newer to load MEIOU versions from GitHub. Without it you can only use local folders.'
        for plan in git.plans(self.h):
            a, again = self.ui.ask(self.git_question(plan, headline, text))
            if a == 'exit':
                raise Exit
            if a == 'without':
                if again:
                    self.paths.remember(without_git=True)
                return
            headline, text = self.install(plan)
            if self.git:
                return self.ui.say(f'git: {self.git.text} ({self.git.path})')
        # nothing worked: once more, or by hand meanwhile
        again = plan.kind == 'package'
        first = ('again', 'Try again') if again else ('page', 'Open download page')
        while True:
            by_hand = 'You can also install it yourself and' if again else f'You can also install it yourself from {git.PAGE} and'
            a, _ = self.ui.ask(Ask(headline, f'{text}\n\n{by_hand} then press "Look again".',
                                   [first, ('look', 'Look again'), ('without', 'Continue without git'), ('exit', 'Exit')], icon='warn', quiet='without'))
            if a == 'exit':
                raise Exit
            if a == 'without':
                return
            if a == 'page':
                self.show(git.PAGE)
            elif a == 'again':
                headline, text = self.install(plan)
            else:
                self.look_again()
            if self.git:
                return self.ui.say(f'git: {self.git.text} ({self.git.path})')

    def git_question(self, plan, headline, text):
        install, detail = 'Install git', ''
        if plan.kind == 'package':
            text += '\n\nThis command would run. Your system asks for your password first:'
            detail = plan.shown
        elif plan.kind == 'winget':
            text += '\n\nThis command would run. Windows asks for your permission first:'
            detail = plan.shown
        elif plan.kind == 'mingit':
            size = git.MINGIT['size'] >> 20
            text += (f'\n\nThe portable git {git.MINGIT["version"]} of the official Git for Windows project can be downloaded ({size} MB). '
                     f'It is kept in the data folder of {NAME} and changes nothing else on this computer:')
            detail, install = plan.shown, 'Download git'
        else:
            text += f'\n\n{plan.why}'
            detail, install = plan.shown, ''
        buttons = [('install', install)] if install else [('look', 'Look again')]
        return Ask(headline, text, buttons + [('without', 'Continue without git'), ('exit', 'Exit')], detail=detail, icon='warn',
                   check='Do not ask again when continuing without git', quiet='without', copy=bool(detail) and not install)

    def install(self, plan):
        """runs one way to get git after the click. Returns the headline and text for the next question when it did not work"""
        if plan.kind == 'manual':
            self.look_again()
            return 'git is still not there', 'No usable git was found.'
        if plan.kind == 'mingit':
            try:
                self.ui.work('Downloading git', self.get_mingit)
            except net.Cancelled:
                return 'The download was cancelled', 'git was not installed.'
            except (OSError, ValueError) as e:
                return 'git could not be downloaded', str(e)
            self.look_again()
            return 'git does not start', 'The downloaded git does not work on this computer. A virus scanner may have blocked it.'
        code, out = self.ui.work('Installing git', lambda report: self.h.run(plan.command, console=plan.kind == 'winget'), cancel=False)
        if self.look_again():
            return '', ''
        result = git.outcome(plan, code, out)
        if result == 'cancelled':
            return 'git was not installed', 'The installation was cancelled.'
        if result == 'ok':
            return 'git was not found', 'The installation ended without an error, but git is not in any of the usual places.'
        return 'git could not be installed', result

    def get_mingit(self, report):
        folder = tempfile.mkdtemp(prefix='git-', dir=self.paths.data)
        try:
            file = net.download(git.MINGIT['url'], os.path.join(folder, 'mingit.zip'), git.MINGIT['sha256'], report, git.MINGIT['size'] + 1)
            report('Unpacking')
            git.unpack_mingit(file, str(self.paths.data))
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def look_again(self):
        g = git.find(self.h, str(self.paths.data))
        self.git = g if g and g.version >= git.MINIMUM else None
        return self.git

    # ---- git clone only: packages, engine, web app
    def set_up_clone(self):
        if clone.ready(self.paths, self.o.build, self.o.mock):
            return
        log = self.paths.logs / 'setup.log'
        log.unlink(missing_ok=True)
        try:
            self.ui.work('Setting up SimMEIOU', lambda report: (clone.packages(self.paths, report, log),
                                                                clone.parts(self.paths, report, log, self.o.build, self.o.mock)))
        except clone.Problem as e:
            self.fail('The setup did not finish', str(e), tail(log))
        except (OSError, ValueError) as e:
            self.fail('The setup did not finish', 'A file could not be downloaded or written.', f'{e}\n\n{tail(log)}')

    # ---- 3. and 4. port, server, browser
    def start(self):
        for attempt in range(3):
            avoid = [self.paths.setting('public_port') or 8901]
            try:
                what, port = net.choose_port(self.want_port(), (), avoid)
            except OSError as e:
                self.fail('No free port', 'All network ports that SimMEIOU could use on this computer are taken.', str(e))
            if what == 'open':                                  # started by hand meanwhile
                self.show(f'http://localhost:{port}')
                raise Exit
            self.service = Service(self.paths, port, self.git.path if self.git else '')
            try:
                self.service.start()
                up = self.ui.work(f'Starting {NAME}', self.service.wait)
            except OSError as e:
                self.fail('The server could not be started', 'The program that runs the simulations did not start. A virus scanner may have '
                          'blocked it, or the folder was not unpacked completely.', str(e))
            if up:
                self.paths.remember(port=port)
                return
            alive, log = self.service.alive(), self.service.tail(60, True)
            self.service.stop(3)
            if 'is taken' not in log or attempt == 2:           # else somebody took the port in the same moment: next one
                self.fail('The server did not start', 'It is running but does not answer. A firewall or virus scanner may block it.' if alive
                          else 'It ended right away. The last lines of its log say why.', log)

    def need_folder(self):
        """without git at least one local folder is needed"""
        if self.git or net.ask(self.service.port, '/api/folders', 30) != []:
            return
        text = f'Without git {NAME} can only simulate a folder on this computer: a copy of the MEIOU and Taxes source (it contains MEIOUandTaxes1/src).'
        headline, quiet = 'Which MEIOU folder?', 'later'
        while True:
            a, _ = self.ui.ask(Ask(headline, text, [('pick', 'Choose the folder...'), ('later', 'Later, in the web app')], quiet=quiet))
            if a != 'pick':
                return
            picked = self.ui.pick('Where is the MEIOU source?', 'folder', '')
            if not picked:
                continue
            status, answer = net.post(self.service.port, '/api/folders', {'path': picked, 'label': os.path.basename(picked.rstrip('/\\')) or 'MEIOU'})
            if status < 400:
                return
            headline = 'That folder cannot be used'
            text = ' '.join(str(answer.get(k) or '') for k in ('error', 'hint')).strip() or 'The server did not accept it.'

    def open(self):
        self.ui.say(f'{NAME} is running: {self.service.url}')
        self.show(self.service.url)

    def show(self, url):
        if not self.o.no_browser:
            try:
                self.browser(url)
            except (OSError, webbrowser.Error):
                pass

    def look_for_news(self):
        """asks GitHub once a day whether there is a newer release. It is only shown, never installed"""
        if self.o.no_update_check or self.paths.setting_off('updates'):
            return
        seen = self.paths.recall('news') or {}
        if time.time() - (seen.get('at') or 0) > DAY:
            repo = release.repo_of(self.paths)
            found = release.latest(repo) if repo else None
            seen = {'at': time.time(), 'version': found[0], 'page': found[1]} if found else {**seen, 'at': time.time()}
            self.paths.remember(news=seen)
        if release.newer(self.paths.version, seen.get('version')):
            self.news = seen['version'], seen['page']
            self.ui.say(f"SimMEIOU {seen['version']} is available: {seen['page']}")

    # ---- used by the status window
    def may_quit(self):
        """asks only when something would be interrupted"""
        running, waiting = self.service.busy() if self.service.alive() else (0, 0)
        if not running + waiting:
            return True
        what = ' and '.join(t for t in (f'{running} running' if running else '', f'{waiting} waiting' if waiting else '') if t)
        a, _ = self.ui.ask(Ask('Stop the simulations?', f'There {"is" if running + waiting == 1 else "are"} {what}. They start again the next time you open {NAME}.',
                               [('quit', 'Quit'), ('stay', 'Keep running')], icon='warn', quiet='quit'))
        return a == 'quit'

    def crashed(self):
        """the server ended by itself: True = it was started again"""
        a, _ = self.ui.ask(Ask('The server has stopped', 'It ended unexpectedly. The last lines of its log say why.',
                               [('again', 'Start again'), ('exit', 'Close')], detail=self.service.tail(60, True), copy=True, icon='error'))
        if a != 'again':
            return False
        self.start()
        return True


def tail(path, lines=60):
    try:
        return '\n'.join(path.read_text(encoding='utf-8', errors='replace').splitlines()[-lines:])
    except OSError:
        return ''


def lock(path):
    """an open file that holds the lock, None when another process has it. The system frees it when we end, however we end"""
    f = open(path, 'a+b')
    try:
        if os.name == 'nt':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f
