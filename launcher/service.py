"""Runs the server as a child process and keeps its log."""
import os, subprocess, threading, time

from . import net
from .host import clean_env

STARTUP = 60                    # seconds until the first answer; normally about one
LOG_CAP = 1 << 20               # server.log and server.old.log together never take more than twice this


class Log:
    """a log file with a cap: a full one becomes *.old.log. Continues the file of the last start instead of beginning anew"""

    def __init__(self, path, cap=LOG_CAP):
        self.path, self.cap = path, cap
        self.f = open(path, 'ab')
        self.size = self.f.tell()

    def write(self, data):
        if self.size + len(data) > self.cap and self.size:
            self.f.close()
            os.replace(self.path, self.path.with_name(f'{self.path.stem}.old.log'))
            self.f = open(self.path, 'ab')
            self.size = 0
        self.f.write(data[-self.cap:])
        self.f.flush()
        self.size += len(data[-self.cap:])

    def close(self):
        self.f.close()


class Service:
    def __init__(self, paths, port, git=''):
        self.paths, self.port, self.git = paths, port, git
        self.process = None
        self.began = 0
        self.log = paths.logs / 'server.log'
        self.url = f'http://localhost:{port}'

    def environment(self):
        env = clean_env(os.environ)
        env.update(SIMLAB_CONFIG=str(self.paths.config), SIMLAB_DATA=str(self.paths.data), SIMLAB_PORT=str(self.port), PYTHONUTF8='1',
                   PYTHONNOUSERSITE='1')
        if self.paths.packaged:
            env['PYTHONDONTWRITEBYTECODE'] = '1'            # for the server's own child processes; -B below does it for the server
        if self.git:                                        # git that this PATH does not know, for example installed just now
            folder = os.path.dirname(self.git)
            if folder not in env.get('PATH', '').split(os.pathsep):
                env['PATH'] = os.pathsep.join([folder, env.get('PATH', '')])
        if bundle := net.ca_bundle(env):
            env['SSL_CERT_FILE'] = bundle
        return env

    def start(self):
        flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {'start_new_session': True}
        self.began = self.log.stat().st_size if self.log.exists() else 0
        cmd = [str(self.paths.server_python()), '-I', *(['-B'] if self.paths.packaged else []), '-X', 'utf8', '-u',
               str(self.paths.root / 'launcher' / 'child.py')]
        self.process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.environment(),
                                        cwd=str(self.paths.root / 'server'), **flags)
        self.pump = threading.Thread(target=self.keep_log, args=(self.process.stdout,), daemon=True)
        self.pump.start()

    def keep_log(self, pipe):
        log = Log(self.log)
        try:
            while data := pipe.read1(1 << 16):
                try:
                    log.write(data)
                except OSError:                             # disk full: the server must go on, its output is dropped
                    pass
        finally:
            log.close()

    def alive(self):
        return self.process is not None and self.process.poll() is None

    def wait(self, report=lambda text, part=None: None, seconds=STARTUP):
        """True as soon as the server answers, False when it ended or stays silent"""
        end = time.monotonic() + seconds
        while self.alive() and time.monotonic() < end:
            if net.ours(self.port):
                return True
            report('')
            time.sleep(0.05)
        return False

    def busy(self):
        """(running, waiting) simulations"""
        t = (net.ask(self.port, '/api/queue') or {}).get('totals') or {}
        return t.get('running') or 0, t.get('waiting') or 0

    def stop(self, seconds=12):
        if not self.process:
            return
        try:
            self.process.stdin.close()
        except OSError:
            pass
        for end in (lambda: None, self.process.terminate, self.process.kill):
            end()
            try:
                return self.process.wait(seconds)
            except subprocess.TimeoutExpired:
                seconds = 4

    def tail(self, lines=400, this_start=False):
        """the end of the log; this_start: only what was written since start()"""
        if this_start:
            self.pump.join(1)
        try:
            with open(self.log, 'rb') as f:
                size = os.path.getsize(self.log)
                f.seek(max(0, size - (256 << 10), self.began if this_start and size >= self.began else 0))
                return '\n'.join(f.read().decode('utf-8', 'replace').splitlines()[-lines:])
        except OSError:
            return ''
