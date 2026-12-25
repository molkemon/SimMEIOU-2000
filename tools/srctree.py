"""A MEIOU source tree: a folder (.../MEIOUandTaxes1/src, or a checkout holding it) or a git ref of the checkout.

    Tree('/path/to/src')              read files from disk
    Tree(ref='origin/v3.0-dev')       read them from the MEIOU repository without a checkout
read(rel) -> str (latin-1, so byte positions are character positions), exists(rel), ls(dir)."""
import os, subprocess

REPO = os.environ.get('MEIOU_REPO') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'meiou-a'))
PRE = 'MEIOUandTaxes1/src/'


class Tree:
    def __init__(self, path=None, ref=None, repo=None):
        self.repo, self.ref, self.path = repo or REPO, ref, None
        if ref is None:
            path = os.path.abspath(os.path.expanduser(path))
            for p in (path, os.path.join(path, 'src'), os.path.join(path, 'MEIOUandTaxes1', 'src')):
                if os.path.exists(os.path.join(p, 'keys.txt')):
                    self.path = p
                    break
            else:
                raise SystemExit(f'{path}: no MEIOU source tree (keys.txt not found)')
        self.name = ref or self.path

    def _git(self, *a):
        return subprocess.run(['git', '-C', self.repo, *a], capture_output=True)

    def bytes(self, rel):
        if self.path:
            with open(os.path.join(self.path, rel), 'rb') as f:
                return f.read()
        r = self._git('show', f'{self.ref}:{PRE}{rel}')
        if r.returncode:
            raise FileNotFoundError(f'{self.ref}:{rel}')
        return r.stdout

    def read(self, rel):
        return self.bytes(rel).decode('latin-1')

    def exists(self, rel):
        if self.path:
            return os.path.exists(os.path.join(self.path, rel))
        return self._git('cat-file', '-e', f'{self.ref}:{PRE}{rel}').returncode == 0

    def ls(self, rel):
        if self.path:
            p = os.path.join(self.path, rel)
            return sorted(os.listdir(p)) if os.path.isdir(p) else []
        r = self._git('ls-tree', '-z', '--name-only', self.ref, PRE + rel.rstrip('/') + '/')
        return sorted(os.path.basename(x) for x in r.stdout.decode().split('\0') if x)

    def sha(self):
        if self.path:
            return None
        return self._git('rev-parse', self.ref).stdout.decode().strip()

    def keys(self):
        """key name -> variable code"""
        out = {}
        for line in self.read('keys.txt').split('\n'):
            if ':' in line:
                a, b = line.split(':', 1)
                out[a.strip()] = b.strip()
        return out


def add_args(ap):
    ap.add_argument('--src', help='MEIOU source folder (.../MEIOUandTaxes1/src)')
    ap.add_argument('--ref', help='git ref of the MEIOU checkout')
    ap.add_argument('--repo', help='MEIOU checkout (default ../meiou-a or $MEIOU_REPO)')


def from_args(a, default_ref='origin/v3.0-ProjectionFix'):
    return Tree(a.src, repo=a.repo) if a.src else Tree(ref=a.ref or default_ref, repo=a.repo)
