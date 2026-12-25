"""Read access to a MEIOU source tree (a folder or a git ref) with the vanilla game as fallback, plus a small
Paradox script and localisation reader. Read only: git is only asked for objects, never touched."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

SRC_IN_REPO = "MEIOUandTaxes1/src"
DEFAULT_VANILLA = Path(os.path.expanduser("~/.steam/steam/steamapps/common/Europa Universalis IV"))     # Path.home() fails without a home

# ---------------------------------------------------------------------------------------------------- file access


class DirTree:
    """Files of a folder on disk."""

    def __init__(self, root):
        self.root = Path(root)

    def list(self, folder: str, recursive=False) -> list[str]:
        base = self.root / folder
        if not base.is_dir():
            return []
        it = base.rglob("*") if recursive else base.iterdir()
        return sorted(p.relative_to(self.root).as_posix() for p in it if p.is_file())

    def read_many(self, paths) -> dict[str, bytes]:
        return {p: (self.root / p).read_bytes() for p in paths if (self.root / p).is_file()}


class GitTree:
    """Files of one commit of a git repository."""

    def __init__(self, repo, ref, prefix=SRC_IN_REPO):
        self.repo, self.prefix = str(repo), prefix.strip("/")
        self.sha = git(self.repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()
        self._files: dict[str, str] | None = None

    @property
    def files(self) -> dict[str, str]:
        if self._files is None:
            out = git(self.repo, "ls-tree", "-r", "-z", self.sha, "--", self.prefix + "/")
            self._files = {}
            for rec in out.split(b"\0"):
                if rec:
                    meta, name = rec.split(b"\t", 1)
                    self._files[name.decode("utf-8", "replace")[len(self.prefix) + 1:]] = meta.split()[2].decode()
        return self._files

    def list(self, folder, recursive=False):
        folder = folder.rstrip("/") + "/"
        return sorted(f for f in self.files
                      if f.startswith(folder) and (recursive or "/" not in f[len(folder):]))

    def read_many(self, paths):
        paths = [p for p in paths if p in self.files]
        if not paths:
            return {}
        p = subprocess.run(["git", "-C", self.repo, "cat-file", "--batch"], check=True, capture_output=True,
                           input="".join(self.files[p] + "\n" for p in paths).encode())
        out, pos, data = p.stdout, 0, {}
        for path in paths:
            nl = out.index(b"\n", pos)
            size = int(out[pos:nl].split()[2])
            data[path] = out[nl + 1:nl + 1 + size]
            pos = nl + 1 + size + 1
        return data


def git(repo, *args) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


class Source:
    """The mod's tree over the vanilla game, like the engine sees it: a mod file replaces the vanilla file of the same
    name, and folders under `replace_path` in descriptor.mod hide the vanilla folder."""

    def __init__(self, tree, vanilla=DEFAULT_VANILLA):
        self.mod = tree
        self.vanilla = DirTree(vanilla) if vanilla and Path(vanilla).is_dir() else None
        desc = self.mod.read_many(["descriptor.mod"]).get("descriptor.mod", b"").decode("latin-1")
        self.replaced = {m.strip("/") for m in re.findall(r'^[^\S\n]*replace_path\s*=\s*"([^"\n]+)"', desc, re.M)}
        if not desc:        # an extracted tree without descriptor: MEIOU has always replaced these
            self.replaced = {"common/countries", "common/country_tags", "common/country_colors", "common/cultures",
                             "common/religions", "common/tradenodes", "history/countries", "history/provinces"}
        self.sha = getattr(tree, "sha", None)

    def folder(self, folder: str, suffix=".txt") -> list[tuple[str, bytes]]:
        """[(path, content)] in the engine's (file name) order."""
        mod = [p for p in self.mod.list(folder) if p.endswith(suffix)]
        data = self.mod.read_many(mod)
        if self.vanilla and folder not in self.replaced:
            own = {p.lower() for p in mod}
            data.update(self.vanilla.read_many(
                p for p in self.vanilla.list(folder) if p.endswith(suffix) and p.lower() not in own))
        return sorted(data.items(), key=lambda kv: kv[0].lower())

    def read(self, path: str) -> bytes:
        data = self.mod.read_many([path])
        if not data and self.vanilla and path.rsplit("/", 1)[0] not in self.replaced:
            data = self.vanilla.read_many([path])
        if not data:
            raise FileNotFoundError(path)
        return data[path]

    def localisation(self) -> dict[str, str]:
        """English texts: vanilla, then the mod's replace/ folder, then the mod's own files (a key of its own wins)."""
        loc: dict[str, str] = {}
        if self.vanilla:
            names = [p for p in self.vanilla.list("localisation", True) if p.endswith("_l_english.yml")]
            for _, raw in sorted(self.vanilla.read_many(names).items()):
                read_loc(raw, loc)
        names = [p for p in self.mod.list("localisation", True) if p.endswith("_l_english.yml")]
        files = self.mod.read_many(names)
        for want_replace in (True, False):
            for p in sorted(files):
                if ("/replace/" in p) == want_replace:
                    read_loc(files[p], loc)
        return loc


def tree_of(source, ref=None):
    """A folder, or a git ref of the repository `source` when `ref` is given."""
    return GitTree(source, ref) if ref else DirTree(source)


# ----------------------------------------------------------------------------------------------------- script

TOKEN = re.compile(r'#[^\n]*|"([^"]*)"|([{}=])|([^\s{}="#]+)')
DATE = re.compile(r"^(\d{1,5})\.(\d{1,2})\.(\d{1,2})$")


def parse(raw) -> list:
    """Paradox script as nested lists of (key, value). A bare word is (None, word); a block is a list."""
    text = raw.decode("latin-1") if isinstance(raw, bytes) else raw
    root: list = []
    stack, cur, pending, key = [], root, None, None     # pending: a word that may still become a key
    for m in TOKEN.finditer(text):
        op = m.group(2)
        if op is None:
            word = m.group(1) if m.group(1) is not None else m.group(3)
            if word is None:
                continue                                # comment
            if key is not None:
                cur.append((key, word))
                key = None
            else:
                if pending is not None:
                    cur.append((None, pending))
                pending = word
        elif op == "=":
            key, pending = pending, None
        elif op == "{":
            if pending is not None:                     # "word {" without "=": the engine takes it as a key
                key, pending = pending, None
            block: list = []
            cur.append((key, block))
            key = None
            stack.append(cur)
            cur = block
        else:
            if pending is not None:
                cur.append((None, pending))
                pending = None
            key = None
            if stack:
                cur = stack.pop()
    if pending is not None:
        cur.append((None, pending))
    return root


def first(block, key, default=None):
    for k, v in block:
        if k == key:
            return v
    return default


def words(block) -> list[str]:
    return [v for k, v in block if k is None and isinstance(v, str)] if isinstance(block, list) else []


def ints(block) -> list[int]:
    return [int(w) for w in words(block) if w.lstrip("-").isdigit()]


def color(block):
    """An RGB colour as #rrggbb, or None."""
    try:
        rgb = [float(w) for w in words(block)[:3]]
    except ValueError:
        return None
    if len(rgb) < 3:
        return None
    if max(rgb) <= 1 and any(c != int(c) for c in rgb):
        rgb = [c * 255 for c in rgb]
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(c))) for c in rgb)


def date(text):
    m = DATE.match(text or "")
    return tuple(int(g) for g in m.groups()) if m else None


def at_date(block, when) -> dict[str, str]:
    """Plain `key = word` statements of a history file at a date (later dated blocks override earlier ones)."""
    out = {k: v for k, v in block if k and isinstance(v, str)}
    dated = [(date(k), v) for k, v in block if k and isinstance(v, list) and date(k)]
    for _, b in sorted((d for d in dated if d[0] <= when), key=lambda d: d[0]):
        out.update({k: v for k, v in b if k and isinstance(v, str)})
    return out


LOC = re.compile(r'^[^\S\n]*([^\s:#"]+):\d*\s*"(.*)"', re.M)          # no \s in front: endless on a file of empty lines
MAX_TEXT, MAX_REFS = 2000, 200              # characters of a name, $KEY$ references in it: they could grow without end


def read_loc(raw: bytes, into: dict):
    into.update(LOC.findall(raw.decode("utf-8-sig", "replace")))


def clean(text: str, loc: dict, depth=0, left=None) -> str:
    """Localisation as plain text: $KEY$ references resolved, colour codes and icons dropped."""
    left = left or [MAX_REFS]                   # references that may still be followed
    left[0] -= 1
    if depth < 3 and left[0] > 0:
        text = re.sub(r"\$([^$\s|]+)(?:\|[^$]*)?\$", lambda m: clean(loc.get(m[1], m[1]), loc, depth + 1, left), text[:MAX_TEXT])[:MAX_TEXT]
    return re.sub(r"§.|£[^£\s]*£?", "", text).replace("\\n", " ").strip()


def digest(*parts) -> str:
    h = hashlib.sha1()
    for p in parts:
        p = p if isinstance(p, bytes) else str(p).encode()
        h.update(b"%d:" % len(p))
        h.update(p)
    return h.hexdigest()[:16]
