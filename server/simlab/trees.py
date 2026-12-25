"""Prepared source trees: data/src/<key>/ holds the folders the simulation needs from one version of the mod's src.

The key is a hash over (path, git blob id) of those files, so a branch, a commit and a clean local folder with the same
content share one tree. File contents live once in data/blobs/<id> (read-only) and are hard-linked into the trees.
Nothing in a tree is ever executed, and no symbolic link is ever followed or created."""
import hashlib, itertools, json, os, re, shutil, stat, threading, time
from contextlib import contextmanager, suppress
from pathlib import Path

from .errors import Fail
from .files import replace, used
from .gitio import TooMuch

SRC = 'MEIOUandTaxes1/src'
DIRS = {'common', 'events', 'map', 'history', 'decisions', 'customizable_localization', 'localisation'}
ART = ('.dds', '.tga', '.mesh', '.anim', '.ogg', '.wav', '.psd', '.py', '.exe', '.dll', '.sh')
MAX_FILES, MAX_FILE, MAX_BYTES = 40000, 200 << 20, 1500 << 20
MAX_LIST = 16 << 20     # bytes of the file list of a commit (MEIOU: 2 MB)
VERSION = 1             # raise when the file selection or the layout of data/meta/<key> changes


UNUSED = {'map/terrain_vanilla.bmp', 'map/world_normal.bmp', 'map/terrain_vanilla.txt'}
START_STATE = 'events/00-POP_Init-'     # generated files, a third of the whole source


def wanted(path):
    low = path.lower()
    if '/' in path:
        return path.split('/', 1)[0] in DIRS and not low.endswith(ART) and path not in UNUSED
    return low.endswith(('.txt', '.csv', '.png')) or path == 'descriptor.mod'


def safe(path):
    """a plain relative path (git trees made by hand can hold anything)"""
    if os.name == 'nt' and (re.search(r'[<>:"|?*]|[ .](/|$)', path) or re.search(r'(^|/)(con|prn|aux|nul|com\d|lpt\d)(\.|/|$)', path, re.I)):
        return False
    return (len(path) < 400 and '\\' not in path and path.isprintable()
            and all(p not in ('', '.', '..') and p.lower() != '.git' and len(p.encode()) < 250 for p in path.split('/')))


def tree_key(entries):
    h = hashlib.sha256(b'simlab tree %d\n' % VERSION)
    for path, oid in sorted(entries):
        h.update(f'{oid} {path}\n'.encode())
    return h.hexdigest()[:40]


def blob_id(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


class Trees:
    def __init__(self, data, db):
        self.src, self.meta, self.store, self.db = data / 'src', data / 'meta', data / 'blobs', db
        self.maps = data / 'static'         # map images and lists per tree (static_data), made by the job manager
        self.tmp = data / 'tmp'
        shutil.rmtree(self.tmp, ignore_errors=True)
        for d in (self.src, self.meta, self.store, self.tmp):
            d.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.preparing = 0
        self.busy = {}                      # key -> users that keep a tree from being cleaned up
        self.start_state = False            # set for an engine that wants the committed start state (the mock)
        self.stat_cache = {}                # (path, size, mtime, ctime, inode) -> blob id

    # ---- blobs
    def blob(self, oid):
        return self.store / oid[:2] / oid[2:]

    def add_blob(self, oid, data):
        p = self.blob(oid)
        if p.exists():
            return
        p.parent.mkdir(exist_ok=True)
        tmp = p.with_name(f'{p.name}.{threading.get_ident()}.tmp')
        tmp.write_bytes(data)
        if os.name != 'nt':                 # a read-only file cannot be deleted on Windows
            tmp.chmod(0o444)
        replace(tmp, p)

    def wanted(self, path):
        return wanted(path) and (self.start_state or not path.startswith(START_STATE))

    # ---- git
    def git_entries(self, repo, sha):
        """(entries, warnings) of a commit"""
        try:
            rows = repo.tree(sha, SRC, MAX_LIST)
        except TooMuch:
            raise Fail(422, 'this source has too many files') from None
        if not rows:
            raise Fail(422, 'this version has no MEIOUandTaxes1/src folder', 'versions from before the src folder cannot be simulated')
        out, links = [], 0
        for mode, oid, path in rows:
            if not self.wanted(path):
                continue
            if mode not in ('100644', '100755', '100664') or not safe(path):
                links += 1
                continue
            out.append((path, oid))
        self.check(out)
        return out, [f'{links} symbolic links or unusual file names were left out'] if links else []

    def check(self, entries):
        if len(entries) > MAX_FILES:
            raise Fail(422, 'this source has too many files')
        if not any(p == 'keys.txt' for p, _ in entries) or not any(p.startswith('events/') for p, _ in entries):
            raise Fail(422, 'this is not a MEIOU src folder', 'keys.txt or events/ is missing')
        names = [p.lower() if os.name == 'nt' else p for p, _ in entries]
        if len(set(names)) != len(names):               # the second one would be written over the first one, which is shared
            raise Fail(422, 'this source has two files with the same name')

    def fill(self, entries, repos, mirror, progress):
        """every blob into the store: from our store, a local repository, the mirror, then GitHub"""
        need = sorted({o for _, o in entries if not self.blob(o).exists()})
        total = len(need) or 1

        def take(repo, oids, lo, hi):
            size = repo.sizes(oids)
            here = [o for o in oids if size[o] is not None]
            if any(size[o] > MAX_FILE for o in here):
                raise Fail(422, 'this source has a file that is too large')
            if sum(size[o] for o in here) > MAX_BYTES:
                raise Fail(422, 'this source is too large')
            for n, (oid, data) in enumerate(repo.blobs(here)):
                self.add_blob(oid, data)
                if n % 200 == 0:
                    progress('extract', lo + (hi - lo) * n / total)
            return [o for o in oids if size[o] is None]

        for r in [*repos, mirror]:
            if need:
                need = take(r, need, 0, 0.4)
        if need:
            mirror.fetch_blobs(need, lambda f: progress('fetch', f))
            if take(mirror, need, 0.4, 1):
                raise Fail(502, 'GitHub did not send all files', 'try again')

    # ---- folders
    @staticmethod
    def find_src(path):
        top = path.resolve()
        for p in (path / SRC, path / 'src', path):
            if (p / 'keys.txt').is_file() and (p / 'events').is_dir() and p.resolve().is_relative_to(top):
                return p
        raise Fail(422, 'no MEIOU src folder found there', 'choose src itself or a folder that contains MEIOUandTaxes1/src')

    def scan(self, root):
        """[(relative path, stat)] without following symbolic links"""
        out, skipped, size = [], 0, 0

        def walk(rel, top):
            nonlocal skipped, size
            with os.scandir(root / rel if rel else root) as it:
                for e in it:
                    p = f'{rel}/{e.name}' if rel else e.name
                    if e.is_symlink():
                        skipped += self.wanted(p) or (top and e.name in DIRS)
                    elif e.is_dir():
                        if not top or e.name in DIRS:
                            walk(p, False)
                    elif e.is_file() and self.wanted(p):
                        if not safe(p):
                            skipped += 1
                            continue
                        st = e.stat(follow_symlinks=False)
                        size += st.st_size
                        if st.st_size > MAX_FILE or size > MAX_BYTES or len(out) >= MAX_FILES:
                            raise Fail(422, 'this folder is too large')
                        out.append((p, st))
        walk('', True)
        return sorted(out, key=lambda x: x[0]), skipped

    def snapshot(self, folder):
        """copies the folder's current content into the store; (entries, warnings). A file edited meanwhile restarts it,
        so the snapshot is one consistent state."""
        root = self.find_src(Path(folder))
        for _ in range(4):
            files, skipped = self.scan(root)
            entries, changed = [], False
            for path, st in files:
                sig = (str(root / path), st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino)
                oid = self.stat_cache.get(sig)
                if not oid or not self.blob(oid).exists():
                    try:
                        fd = os.open(root / path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0))
                    except OSError:
                        changed = True
                        break
                    with open(fd, 'rb') as f:
                        now = os.fstat(fd)
                        if not stat.S_ISREG(now.st_mode) or now.st_size > MAX_FILE:
                            changed = True
                            break
                        data = f.read()
                    oid = blob_id(data)
                    self.add_blob(oid, data)
                    if time.time_ns() - st.st_mtime_ns > 3e9:       # a file written just now may change within one tick
                        self.stat_cache[sig] = oid
                entries.append((path, oid))
            if not changed:
                again, _ = self.scan(root)
                if [(p, s.st_size, s.st_mtime_ns, s.st_ino) for p, s in again] == [
                        (p, s.st_size, s.st_mtime_ns, s.st_ino) for p, s in files]:
                    self.check(entries)
                    return entries, [f'{skipped} symbolic links or unusual file names were left out'] if skipped else []
            time.sleep(0.3)
        raise Fail(409, 'the folder keeps changing', 'wait until the editor or git is done and try again')

    # ---- prepared trees
    def path(self, key):
        return self.src / key

    def has(self, key):
        return bool(key) and (self.meta / key / 'ready').exists() and (self.src / key).is_dir()

    def hold(self, key):
        with self.lock:
            self.busy[key] = self.busy.get(key, 0) + 1

    def release(self, key):
        with self.lock:
            self.busy[key] = self.busy.get(key, 1) - 1
            if self.busy[key] <= 0:
                del self.busy[key]

    def link(self, key, entries):
        """builds data/src/<key> from the store"""
        dst = self.src / key
        size = sum(self.blob(o).stat().st_size for _, o in entries)
        if size > MAX_BYTES:                                    # equal files are stored once, but read, and maybe copied, each time
            raise Fail(422, 'this source is too large')
        if not dst.is_dir():
            tmp = self.tmp / f'{key}.{threading.get_ident()}'
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir()
            made = set()
            for path, oid in entries:
                d = path.rpartition('/')[0]
                if d not in made:
                    (tmp / d).mkdir(parents=True, exist_ok=True)
                    made.add(d)
                try:
                    os.link(self.blob(oid), tmp / path)
                except OSError:                                  # too many links to one file, other file system
                    with open(self.blob(oid), 'rb') as a, open(tmp / path, 'xb') as b:      # never into a file that is there
                        shutil.copyfileobj(a, b)
            try:
                replace(tmp, dst)
            except OSError:                                         # someone else finished the same tree first
                shutil.rmtree(tmp, ignore_errors=True)
                if not dst.is_dir():
                    raise
        meta = self.meta / key
        meta.mkdir(exist_ok=True)
        (meta / 'files.json').write_text(json.dumps(dict(sorted(entries))))
        now = time.time()
        self.db.run('insert into trees(key, root, bytes, files, created, last_used) values(?,?,?,?,?,?) '
                    'on conflict(key) do update set last_used=excluded.last_used', key, SRC, size, len(entries), now, now)

    def ready(self, key, reader=''):
        (self.meta / key / 'ready').write_text(reader, encoding='ascii')

    def outdated(self, reader):
        """prepared trees that another version of the reader has read, the last used first"""
        def by(key):
            try:
                return (self.meta / key / 'ready').read_text(encoding='ascii')
            except (OSError, ValueError):
                return ''
        return [r['key'] for r in self.db.all('select key from trees order by last_used desc') if self.has(r['key']) and by(r['key']) != reader]

    def is_public(self, key):
        r = self.db.one('select public from trees where key=?', key)
        return bool(r and r['public'])

    def publish(self, key):
        """notes that a version everybody can reach has this content (until then only the local listener says "prepared")"""
        self.db.run('update trees set public=1 where key=?', key)

    def touch(self, key):
        """notes the use of a tree, to the hour: reading must not write to the disk all the time"""
        now = time.time()
        self.db.run('update trees set last_used=? where key=? and last_used<?', now, key, now - 3600)

    def files(self, key):
        return json.loads((self.meta / key / 'files.json').read_text())

    def read(self, key, file):
        """bytes of one file of a prepared tree; only names from its own file list are accepted"""
        if not isinstance(file, str) or file not in self.files(key):
            raise Fail(404, 'no such file in this source')
        return (self.src / key / file).read_bytes()

    def lines(self, key, file, a, b):
        """(lines a to b, number of lines) of a file, without holding all of it in memory"""
        if not isinstance(file, str) or file not in self.files(key):
            raise Fail(404, 'no such file in this source')
        with open(self.src / key / file, 'rb') as f:
            total, end = 1, b''
            while part := f.read(1 << 20):
                total, end = total + part.count(b'\n'), part
            f.seek(0)
            rows = [x.decode('latin-1').rstrip('\r\n') for x in itertools.islice(f, a - 1, b)]
        return rows + [''] * (a <= total <= b and len(rows) == total - a and (end[-1:] == b'\n' or not end)), total

    def remove(self, key):
        """(under the lock) drops a tree nobody holds, and the contents only it used"""
        if self.busy.get(key):
            return False
        try:
            mine = set(self.files(key).values())
        except (OSError, ValueError):
            mine = set()
        maps = self.map_folder(key)
        (self.meta / key / 'ready').unlink(missing_ok=True)
        self.db.run('delete from trees where key=?', key)
        self.db.run('delete from shas where tree=?', key)
        shutil.rmtree(self.src / key, ignore_errors=True)
        shutil.rmtree(self.meta / key, ignore_errors=True)
        self.drop(self.blob(o) for o in mine)
        if maps and maps not in {self.map_folder(d.name) for d in self.meta.iterdir()}:
            shutil.rmtree(maps, ignore_errors=True)
            self.drop((self.maps / '_assets').glob('*-*'))
        return True

    def map_folder(self, key):
        """folder with the map images of a tree if it was made: only a direct child of data/static is accepted"""
        try:
            p = Path(json.loads((self.meta / key / 'static.json').read_text(encoding='utf-8')))
            return p if p.parent == self.maps and p.name.startswith('tree-') else None
        except (OSError, ValueError, TypeError):
            return None

    @staticmethod
    def drop(blobs):
        for p in blobs:
            try:
                if p.stat().st_nlink == 1:
                    p.unlink()
            except OSError:             # already gone, or still open somewhere (Windows)
                pass

    def usage(self):
        seen = {}                           # images are linked into several folders
        for d in (self.store, self.meta, self.maps):
            for p in d.rglob('*'):
                with suppress(OSError):
                    st = p.stat()
                    if stat.S_ISREG(st.st_mode):
                        seen[st.st_dev, st.st_ino] = used(st)
        return sum(seen.values())

    def clean(self, quota):
        """drops the least recently used trees until everything fits; does nothing while a source is being prepared"""
        with self.lock:
            if self.preparing or self.usage() <= quota:
                return
            self.drop(p for p in self.store.rglob('*') if p.is_file())      # left over from interrupted work
            for r in self.db.all('select key from trees order by last_used'):
                if self.usage() <= quota * 0.9:
                    return
                self.remove(r['key'])

    @contextmanager
    def preparation(self):
        with self.lock:
            self.preparing += 1
        try:
            yield
        finally:
            with self.lock:
                self.preparing -= 1
