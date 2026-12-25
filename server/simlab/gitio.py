"""git and GitHub access. Every git process runs without hooks, helpers, prompts, user configuration, lazy fetches or
any transport but https; object names are full shas or full ref names, so nothing a user typed can become an option.

The mirror is our own bare blobless clone (data/mirror.git): refs/r/<owner>/heads|tags|pull/... for the official repository
and every fork in use. Local repositories (the user's checkouts) are only read: Repo never writes to them."""
import json, os, re, shutil, signal, subprocess, threading, time, urllib.error, urllib.request
from contextlib import contextmanager, suppress
from pathlib import Path

from .config import OFFICIAL_ID, OFFICIAL_OWNER, REPO_NAME
from .errors import Fail
from .files import delete
from .links import FULL, OWNER, SHA, ref_ok

WINDOWS = os.name == 'nt'
KEEP = ('PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'PATHEXT', 'COMSPEC', 'PROGRAMDATA', 'HTTPS_PROXY', 'https_proxy',
        'SSL_CERT_FILE', 'SSL_CERT_DIR')
ENV = {**{k: os.environ[k] for k in KEEP if k in os.environ}, 'HOME': os.devnull, 'LC_ALL': 'C.UTF-8',
       'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_TERMINAL_PROMPT': '0', 'GIT_ALLOW_PROTOCOL': 'https',
       'GIT_OPTIONAL_LOCKS': '0', 'GIT_NO_LAZY_FETCH': '1', 'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_LITERAL_PATHSPECS': '1'}
if not WINDOWS:                             # Git for Windows keeps its TLS settings in the system configuration
    ENV['GIT_CONFIG_NOSYSTEM'] = '1'
SAFE = [x for kv in ('core.hooksPath=/dev/null', 'core.fsmonitor=false', 'credential.helper=', 'core.askPass=',
                     'http.followRedirects=false', 'http.lowSpeedLimit=1000', 'http.lowSpeedTime=20', 'gc.auto=0',
                     'maintenance.auto=false', 'log.showSignature=false', *(['safe.directory=*'] if WINDOWS else []))
        for x in ('-c', kv)]
FLAGS = {'creationflags': subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
MAX_PACK, MAX_OUT = 1 << 30, 64 << 20         # bytes of one download, and of what one git command may answer
LIMIT = [shutil.which('prlimit'), f'--fsize={MAX_PACK}', '--core=0'] if not WINDOWS and shutil.which('prlimit') else []
MAX_FORK_REFS = 512 << 10                     # bytes of `ls-remote`: some thousand branches and tags
FMT = '%H%x00%cI%x00%an%x00%s%x00%P'


class GitError(Exception):
    pass


class TooMuch(GitError):
    """a repository made to be too large: a few small tree objects can stand for billions of files"""


def git_exe():
    """$SIMLAB_GIT (the launcher's portable git), else git on the PATH; looked up each time, it may be installed meanwhile"""
    return shutil.which(os.environ.get('SIMLAB_GIT') or 'git')


def have_git():
    return bool(git_exe())


def git(repo, *args, data=None, timeout=60, net=False, most=MAX_OUT, env=None):
    """what git answers. `most`: an answer of more bytes ends the command, because all of it is kept in memory"""
    cmd = [*(LIMIT if net else []), git_exe() or 'git', *SAFE, '-C', str(repo), *args]
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL if data is None else subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env={**ENV, **(env or {})}, **({} if WINDOWS else {'start_new_session': True}), **FLAGS)
    except OSError as e:
        raise GitError('git is not installed' if isinstance(e, FileNotFoundError) else f'git does not start: {e.strerror}') from None
    got, why = {'out': [], 'err': []}, []

    def pull(f, name, limit):
        n = 0
        with suppress(OSError, ValueError):
            while part := f.read1(1 << 16):
                n += len(part)
                if n <= limit:
                    got[name].append(part)
                elif name == 'out' and not why:
                    why.append(TooMuch('git answered too much'))
                    stop(p)

    def push():
        with suppress(OSError, ValueError):
            p.stdin.write(data)
        with suppress(OSError, ValueError):
            p.stdin.close()
    jobs = [threading.Thread(target=pull, args=x, daemon=True) for x in ((p.stdout, 'out', most), (p.stderr, 'err', 1 << 20))]
    jobs += [threading.Thread(target=push, daemon=True)] if data is not None else []
    for t in jobs:
        t.start()
    try:
        p.wait(timeout)
    except subprocess.TimeoutExpired:
        why.append(GitError('git took too long'))
    finally:
        if p.returncode is None:
            stop(p)
        for t in jobs:
            t.join(5)
        for f in (p.stdout, p.stderr):
            with suppress(OSError, ValueError):
                f.close()
    if why:
        raise why[0]
    if p.returncode:
        raise GitError(b''.join(got['err']).decode('utf-8', 'replace').strip()[-500:] or f'git exited with {p.returncode}')
    return b''.join(got['out'])


def stop(p):
    """ends git and the helpers it started"""
    with suppress(OSError, subprocess.TimeoutExpired):
        if WINDOWS:                         # git.exe on the PATH only starts the real one, and that its helpers
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(p.pid)], stdin=subprocess.DEVNULL, capture_output=True, timeout=10, **FLAGS)
            p.kill()
        else:
            os.killpg(p.pid, signal.SIGKILL)
    with suppress(subprocess.TimeoutExpired):
        p.wait(5)


def visible(text):
    """without what cannot be seen: control characters (they steer terminals), direction marks and other invisible ones (they hide or
    reorder text for people while programs and language models still read it)"""
    return ''.join(c if c.isprintable() else ' ' for c in text)


def short(author, subject):
    """for lists; a commit can carry megabytes in its first line"""
    return {'author': visible(author[:100]), 'subject': visible(subject[:300])}


class Repo:
    """Read access to one repository (a user's checkout or the mirror)."""

    def __init__(self, path, id, label=None):
        self.path, self.id, self.label = path, id, label or id

    def git(self, *args, **kw):
        return git(self.path, *args, **kw)

    def sha(self, name):
        """commit of a full ref name or a sha, None if there is none"""
        assert name.startswith('refs/') or SHA.match(name) or name == 'HEAD', name
        try:
            out = self.git('rev-parse', '--verify', '--quiet', '--end-of-options', name + '^{commit}').decode().strip()
        except GitError:
            return None
        return out if FULL.match(out) else None

    def info(self, sha):
        assert FULL.match(sha)
        f = self.git('rev-list', '--max-count=1', f'--format={FMT}', '--end-of-options', sha, '--').decode('utf-8', 'replace')
        h, date, author, subject, parents = f.rstrip('\n').split('\n', 1)[1].split('\0')
        return {'sha': h, 'date': date, **short(author, subject), 'parents': parents.split()}

    def refs(self, prefix):
        """[{ref (without the prefix), sha, date, author, subject}], newest first"""
        out = self.git('for-each-ref', '--sort=-committerdate', '--format=%(refname)%00%(objectname)%00%(*objectname)%00'
                       '%(committerdate:iso-strict)%(*committerdate:iso-strict)%00%(authorname)%(*authorname)%00'
                       '%(contents:subject)', '--', prefix).decode('utf-8', 'replace')
        rows = []
        for line in out.split('\n')[:-1]:                    # not splitlines(): a subject can hold other line ends
            name, sha, peeled, date, author, subject = line.split('\0', 5)
            name = name[len(prefix):]
            if ref_ok(name):
                rows.append({'ref': name, 'sha': peeled or sha, 'date': date[:25], **short(author, subject)})
        return rows

    def dirty(self):
        """True when the checkout has edits. `git status` runs the filter commands of the repository's own configuration, and a
        folder that came as a download may bring its .git along: they are switched off by name"""
        try:
            names = self.git('config', '-z', '--name-only', '--get-regexp', r'^filter\.').decode('utf-8', 'surrogateescape').split('\0')[:-1]
        except GitError:                                    # none
            names = []
        env = {'GIT_CONFIG_COUNT': str(len(names))}
        for n, name in enumerate(names):
            env.update({f'GIT_CONFIG_KEY_{n}': name, f'GIT_CONFIG_VALUE_{n}': 'false' if name.endswith('.required') else ''})
        return bool(self.git('status', '--porcelain', '--untracked-files=normal', '--no-renames', '--ignore-submodules=all', '--', '.', env=env).strip())

    def merge_base(self, a, b):
        try:
            return self.git('merge-base', a, b).decode().split()[0]
        except (GitError, IndexError):
            return None

    def log_touching(self, path, n, globs=()):
        """the last commits that changed these files; files = all files each of them changed"""
        out = self.git('log', *globs, '--no-merges', f'-n{n}', '--name-only', '--full-diff', f'--format=\x01{FMT}', '--end-of-options', '--', path, timeout=120)
        rows = []
        for part in out.decode('utf-8', 'replace').split('\x01')[1:]:
            line, *files = part.split('\n')
            h, date, author, subject, parents = line.split('\0')
            rows.append({'sha': h, 'date': date, **short(author, subject), 'parents': parents.split(), 'files': [f for f in files if f]})
        return rows

    def count(self, a, b):
        """commits that b has and a has not"""
        assert FULL.match(a) and FULL.match(b)
        return int(self.git('rev-list', '--count', '--end-of-options', f'{a}..{b}').decode())

    def tree(self, sha, path, most=MAX_OUT):
        """[(mode, oid, path below `path`)] of a commit's folder, recursive; TooMuch when the list has more than `most` bytes"""
        assert FULL.match(sha)
        out = self.git('ls-tree', '-r', '-z', '--full-tree', '--end-of-options', sha, path + '/', most=most)
        rows = []
        for rec in out.split(b'\0'):
            if rec:
                meta, name = rec.split(b'\t', 1)
                mode, _kind, oid = meta.decode().split()
                rows.append((mode, oid, name[len(path.encode()) + 1:].decode('utf-8', 'surrogateescape')))
        return rows

    def sizes(self, oids):
        """{oid: size or None (not here)}"""
        out = self.git('cat-file', '--batch-check=%(objectname) %(objecttype) %(objectsize)', data='\n'.join(oids).encode() + b'\n')
        res = {}
        for line in out.decode().splitlines():
            p = line.split()
            res[p[0]] = int(p[2]) if len(p) == 3 and p[1] == 'blob' else None
        return res

    def blobs(self, oids):
        """yields (oid, bytes) for blobs that are here (see sizes)"""
        with subprocess.Popen([git_exe() or 'git', *SAFE, '-C', str(self.path), 'cat-file', '--batch'], env=ENV, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **FLAGS) as p:
            try:
                for oid in oids:
                    p.stdin.write(oid.encode() + b'\n')
                    p.stdin.flush()
                    head = p.stdout.readline().split()
                    if len(head) != 3:
                        raise GitError(f'object {oid} is missing')
                    data = p.stdout.read(int(head[2]))
                    p.stdout.read(1)
                    yield oid, data
            finally:
                p.stdin.close()


class Unreachable(Exception):
    """GitHub's API gave no answer (offline, rate limit): nothing may depend on it"""


class GitHub:
    """Read-only REST calls for titles and states: through `gh` when it is installed and logged in, else anonymous."""

    def __init__(self, exe='gh'):
        self.exe = shutil.which(exe) if exe else None

    def get(self, path):
        """JSON of api.github.com/<path>; None = GitHub says there is no such thing"""
        if self.exe:
            try:
                p = subprocess.run([self.exe, 'api', '--method', 'GET', '-H', 'Accept: application/vnd.github+json', path],
                                   stdin=subprocess.DEVNULL, capture_output=True, timeout=20, **FLAGS)
                if p.returncode == 0:
                    return json.loads(p.stdout)
                if b'HTTP 404' in p.stderr or b'HTTP 422' in p.stderr:
                    return None
            except (OSError, subprocess.TimeoutExpired, ValueError):
                pass
        try:
            req = urllib.request.Request('https://api.github.com/' + path, headers={
                'Accept': 'application/vnd.github+json', 'User-Agent': 'simlab'})
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (404, 422):
                return None
            raise Unreachable from None
        except (OSError, ValueError):
            raise Unreachable from None


class Mirror(Repo):
    def __init__(self, path, db, github, base_url='https://github.com/'):
        super().__init__(path, 'github', 'GitHub')
        self.db, self.github, self.base_url = db, github, base_url
        self.lock, self.blob_lock = threading.Lock(), threading.Lock()
        self.fetched, self.failed = {}, {}      # (owner, what) -> time, (time, message)
        self.strikes = {}                       # owner -> failed downloads in a row
        self.room = lambda: None                # raises Fail when nothing more may be downloaded (disk)
        self.loading, self.count_lock = 0, threading.Lock()

    def git(self, *args, **kw):
        if not (self.path / 'HEAD').exists() and have_git():        # git may have been installed after the start
            self.path.mkdir(parents=True, exist_ok=True)
            git(self.path, 'init', '--bare', '--quiet')
        return super().git(*args, **kw)

    @contextmanager
    def download(self):
        """around every command that brings objects. What an ended download leaves behind (up to MAX_PACK each time) is removed
        as soon as no other one is running"""
        self.room()
        with self.count_lock:
            self.loading += 1
        try:
            yield
        finally:
            with self.count_lock:
                self.loading -= 1
                if not self.loading:
                    for p in (self.path / 'objects' / 'pack').glob('tmp_*'):
                        with suppress(OSError):
                            delete(p)

    def size(self):
        """bytes of the downloaded packs"""
        try:
            return sum(e.stat().st_size for e in os.scandir(self.path / 'objects' / 'pack') if e.is_file())
        except OSError:
            return 0

    def packs(self):
        return set((self.path / 'objects' / 'pack').glob('pack-*.idx'))

    def drop(self, packs, oids):
        """deletes packs that hold nothing but `oids`"""
        for idx in packs:
            with suppress(OSError, GitError):
                have = {x.split()[1] for x in self.git('show-index', data=idx.read_bytes()).decode().split('\n')[:-1]}
                if have <= oids:
                    for p in {idx, *idx.parent.glob(idx.stem + '.*')}:
                        delete(p)

    def owners(self):
        """official first, then the forks in use"""
        rows = self.db.all("select key from cache where key like 'fork:%' and value='true' order by key")
        return [OFFICIAL_OWNER] + [r['key'][5:] for r in rows]

    def remote(self, owner):
        """name of the configured remote; the owner must have passed check_owner"""
        assert OWNER.match(owner)
        name = 'origin' if owner == OFFICIAL_OWNER else 'fork-' + owner
        want = {'url': f'{self.base_url}{owner}/{REPO_NAME}.git', 'promisor': 'true', 'partialclonefilter': 'blob:none'}
        for k, v in want.items():
            try:
                have = self.git('config', '--local', '--get', f'remote.{name}.{k}').decode().strip()
            except GitError:
                have = None
            if have != v:
                self.git('config', '--local', f'remote.{name}.{k}', v)
        return name

    def check_owner(self, owner):
        """the owner's MEIOUandTaxes must be public and in the official repository's fork network. Without the API:
        readable without an account and sharing the official history."""
        if owner == OFFICIAL_OWNER:
            return
        assert OWNER.match(owner)
        ok = self.db.cached(f'fork:{owner}', 86400)
        if ok is None:
            try:
                r = self.github.get(f'repos/{owner}/{REPO_NAME}') or {}
                ok = bool(r.get('fork') and not r.get('private') and (r.get('source') or {}).get('id') == OFFICIAL_ID
                          and r.get('name', '').lower() == REPO_NAME.lower()
                          and r.get('owner', {}).get('login', '').lower() == owner.lower())
            except Unreachable:
                ok = self.shares_history(owner)
            self.db.put(f'fork:{owner}', ok)
        if not ok:
            raise Fail(422, 'this repository is not a public fork of MEIOUandTaxes')

    def shares_history(self, owner):
        try:
            out = self.git('ls-remote', '--end-of-options', f'{self.base_url}{owner}/{REPO_NAME}.git', 'HEAD', timeout=30)
            sha = out.decode().split()[0]
            tips = [r['sha'] for r in self.refs(f'refs/r/{OFFICIAL_OWNER}/heads/')]
            if FULL.match(sha) and not self.sha(sha):       # only the official network can hand out its commits
                with self.download():
                    self.git('fetch', '--no-tags', '--no-write-fetch-head', '--filter=blob:none', '--end-of-options',
                             self.remote(OFFICIAL_OWNER), sha, timeout=60, net=True)
            return bool(tips and self.sha(sha))
        except (GitError, IndexError):
            raise Fail(502, 'GitHub could not be reached', 'try again in a minute') from None

    def fetch(self, owner, what, max_age, *refspecs, timeout=120):
        """fetches refspecs of an owner unless that was begun less than max_age seconds before this call. Waiting callers share one
        download; after a failure GitHub is left alone for a few seconds."""
        key, called = (owner, what), time.time()
        with self.lock:
            now = time.time()
            if self.fetched.get(key, 0) > called - max_age:
                return False
            when, why = self.failed.get(key, (0, ''))
            if now - when < 10:
                raise GitError(why)
            try:
                if what == 'refs' and owner != OFFICIAL_OWNER and not self.db.cached(f'refs:{owner}', 86400):
                    self.git('ls-remote', '--heads', '--tags', '--end-of-options', self.remote(owner), timeout=30, most=MAX_FORK_REFS)
                    self.db.put(f'refs:{owner}', True)                  # not a repository with a million branches
                with self.download():
                    self.git('fetch', '--no-tags', '--no-write-fetch-head', '--no-recurse-submodules', '--filter=blob:none',
                             *(['--prune'] if what == 'refs' else []), '--end-of-options', self.remote(owner), *refspecs,
                             timeout=timeout, net=True)
            except GitError as e:
                self.failed[key] = time.time(), str(e)
                if what == 'refs':
                    self.strikes[owner] = self.strikes.get(owner, 0) + 1
                raise
            self.strikes.pop(owner, None)
            self.fetched[key] = now
            return True

    def refresh(self, owner=OFFICIAL_OWNER, max_age=0, timeout=120):
        self.check_owner(owner)
        return self.fetch(owner, 'refs', max_age, f'+refs/heads/*:refs/r/{owner}/heads/*',
                          f'+refs/tags/*:refs/r/{owner}/tags/*', timeout=timeout)

    def first(self, owner):
        """the branches of an owner in use were not asked for yet, or they are on their way"""
        return owner in self.owners() and not {(owner, 'refs')} & {*self.fetched, *self.failed}

    def fetch_pr(self, owner, n, merge=False, max_age=20):
        self.check_owner(owner)
        kind = 'merge' if merge else 'head'
        self.fetch(owner, f'pull/{n}/{kind}', max_age, f'+refs/pull/{int(n)}/{kind}:refs/r/{owner}/pull/{int(n)}/{kind}')

    def fetch_sha(self, sha):
        """a single commit, kept by a ref of its own. The official repository hands out every commit of its fork network,
        and only those, so no other repository is ever asked."""
        assert FULL.match(sha)
        self.fetch(OFFICIAL_OWNER, sha, 600, f'+{sha}:refs/r/{OFFICIAL_OWNER}/sha/{sha}')
        return self.sha(sha)

    def open_pr_numbers(self):
        """pull requests that can be merged, without the API (GitHub keeps refs/pull/N/merge for those)"""
        out = self.git('ls-remote', '--end-of-options', self.remote(OFFICIAL_OWNER), 'refs/pull/*/merge', timeout=30)
        return sorted({int(m[1]) for m in re.finditer(r'refs/pull/(\d+)/merge', out.decode())}, reverse=True)

    def fetch_blobs(self, oids, progress=None, step=3000, most=MAX_PACK):
        """downloads file contents in batches (GitHub shares objects between a repository and its forks). Their sizes are not
        known before; when more than `most` compressed bytes have come the source is refused"""
        assert all(FULL.match(o) for o in oids)
        remotes, end, big = [self.remote(o) for o in self.owners()], time.time() + 1800, Fail(422, 'this source is too large')
        for i in range(0, len(oids), step):
            part = oids[i:i + step]
            for r in remotes:
                try:
                    with self.blob_lock, self.download():
                        before, had = self.size(), self.packs()
                        self.git('-c', 'fetch.negotiationAlgorithm=noop', 'fetch', '--no-tags', '--no-write-fetch-head',
                                 '--no-recurse-submodules', '--filter=blob:none', '--stdin', '--end-of-options', r,
                                 data='\n'.join(part).encode() + b'\n', timeout=max(5, end - time.time()), net=True)
                        most -= max(0, self.size() - before)
                        if most < 0:
                            self.drop(self.packs() - had, set(oids))
                            raise big
                    break
                except GitError as e:
                    if 'File too large' in str(e) or 'signal 25' in str(e):
                        raise big from None
                    if r == remotes[-1]:
                        raise Fail(502, 'GitHub could not be reached', 'try again in a minute') from None
            if progress:
                progress(min(i + step, len(oids)) / len(oids))


HOME = str(Path.home())
OURS = {}                       # name -> folder of this installation (Core): they can lie anywhere, and hold blanks


def redact(text):
    """no local paths in anything stored with a run or sent to a browser"""
    text = str(text)
    for p in sorted({x for x in (*OURS.values(), HOME) if len(x) > 3}, key=len, reverse=True):
        for form in {p, p.replace('\\', '/'), p.replace('\\', '\\\\')}:
            text = re.sub(re.escape(form) + r'[^\s\'",;)]*', '<path>', text, flags=re.I if WINDOWS else 0)
    return re.sub(r'(?<![\w.:/])(?:~|/(?:home|Users|tmp|usr|var|root|run|mnt|media|etc|opt|proc|dev))[/\\][^\s\'",;)]*'
                  r'|(?<![A-Za-z])[A-Za-z]:(?:\\|/(?!/))[^\s\'",;)]*|\\\\[\w.$?-]+\\[^\s\'",;)]*', '<path>', text)
