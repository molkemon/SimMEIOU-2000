"""File helpers that mean the same on Linux and Windows."""
import contextlib, errno, os, stat, time
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None


@contextlib.contextmanager
def locked(path, wait=600):
    """only one process at a time holds the lock file `path`"""
    with open(path, 'a+b') as f:
        end = time.monotonic() + wait
        while True:
            try:
                if fcntl:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                elif msvcrt:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() > end:
                    raise TimeoutError(f'{path} stays locked') from None
                time.sleep(0.1)
        try:
            yield
        finally:
            if fcntl:
                fcntl.flock(f, fcntl.LOCK_UN)
            elif msvcrt:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


class InUse(Exception):
    """another program holds the data folder"""


def hold(path):
    """the open lock file `path`, held until it is closed or this process ends (however it ends); InUse when somebody else has it"""
    f = open(path, 'a+b')
    try:
        if fcntl:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif msvcrt:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        raise InUse(f'{Path(path).parent} is in use: SimMEIOU 2000 is running already, or a command line with --direct') from None
    return f


def replace(a, b, tries=20):
    """os.replace that waits a moment for virus scanners and open readers (Windows refuses while a file is open)"""
    for n in range(tries):
        try:
            return os.replace(a, b)
        except PermissionError:
            if os.name != 'nt' or n == tries - 1:
                raise
            time.sleep(0.1)


def create(path):
    """a new file to write into, never one that is there. A link that leads nowhere counts: Windows would make a file at its end"""
    if os.path.lexists(path):
        raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(path))
    return open(path, 'xb')


def delete(path):
    """also a read-only file, as git makes them: Windows refuses that. One that is gone already is fine"""
    with contextlib.suppress(FileNotFoundError):
        try:
            os.unlink(path)
        except PermissionError:
            if os.name != 'nt':
                raise
            os.chmod(path, stat.S_IWRITE)
            os.unlink(path)


def used(st):
    """bytes a file takes on the disk (Windows does not tell: whole blocks of 4 KiB)"""
    blocks = getattr(st, 'st_blocks', None)
    return blocks * 512 if blocks is not None else (st.st_size + 4095) // 4096 * 4096
