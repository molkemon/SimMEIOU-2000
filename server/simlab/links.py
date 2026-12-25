"""Turns what a user types or pastes into a strict request. Pure text work: nothing here touches git, disk or network.

parse(text) -> Want(kind, ...):
  pr      owner, number, merge        commit  owner?, sha (7-40 hex)      tag    owner, name
  tree    owner, name (branch, maybe followed by a path)                  compare owner, head=(owner, name), base=...
  name    name, owner? (branch, tag or fork:branch)                       folder  path
Only github.com, only repositories called MEIOUandTaxes; whether the owner's repository belongs to the official fork
network is checked later, before anything is fetched."""
import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from .config import OFFICIAL_OWNER, REPO_NAME
from .errors import Fail

OWNER = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}\Z')
SHA = re.compile(r'[0-9a-f]{7,40}\Z')
FULL = re.compile(r'[0-9a-f]{40}\Z')
BAD_REF = re.compile(r'[\x00-\x20\x7f~^:?*\[\\]|\.\.|@\{|//')
HINT = ('Paste a GitHub link (pull request, commit, branch, tag, compare) of MEIOUandTaxes or a fork, or type a branch '
        'name, a commit sha, #123 or fork:branch.')


@dataclass(frozen=True)
class Want:
    kind: str
    owner: str = None
    name: str = None
    number: int = 0
    merge: bool = False
    base: tuple = None              # (owner, name) of a comparison


def bad(why):
    return Fail(422, why, HINT)


def ref_ok(name):
    """git's own rules for a branch or tag name, and a little stricter."""
    return (isinstance(name, str) and 0 < len(name) <= 200 and name.isprintable() and not BAD_REF.search(name)
            and name[0] not in '-/' and name[-1] not in '/.' and name != '@'
            and not any(p.startswith('.') or p.endswith('.lock') for p in name.split('/')))


def ref(name):
    if not ref_ok(name):
        raise bad('that is not a valid branch or tag name')
    return name


def owner_ok(o):
    if not OWNER.match(o or ''):
        raise bad('that is not a valid GitHub account name')
    return OFFICIAL_OWNER if o.lower() == OFFICIAL_OWNER.lower() else o


def repo_ok(r):
    if r.lower().removesuffix('.git') != REPO_NAME.lower():
        raise bad('only MEIOUandTaxes and its forks can be used')


def number(s):
    if not re.fullmatch(r'[1-9][0-9]{0,6}', s):
        raise bad('that is not a pull request number')
    return int(s)


def side(s, owner):
    """One side of a comparison: branch, owner:branch or owner:repo:branch."""
    p = s.split(':')
    if len(p) == 3:
        repo_ok(p[1])
        p = [p[0], p[2]]
    if len(p) == 2:
        return owner_ok(p[0]), ref(p[1])
    if len(p) > 2:
        raise bad('cannot read this comparison')
    return owner, ref(p[0])


def compare(owner, rest):
    a, dots, b = rest.partition('...')
    if not dots:
        a, dots, b = rest.partition('..')
    if not dots:
        a, b = '', rest
    return Want('compare', *side(b, owner), base=side(a, owner) if a else None)


def url(text):
    if '\\' in text:
        raise bad('cannot read this link')
    try:
        u = urlsplit(text)
        host, port = u.hostname, u.port
    except ValueError:
        raise bad('cannot read this link') from None
    if u.scheme not in ('https', 'http') or host not in ('github.com', 'www.github.com') or port or '@' in u.netloc:
        raise bad('only links to github.com can be used')
    parts = [p for p in unquote(u.path, errors='strict').split('/') if p]
    if len(parts) < 2:
        raise bad('this link does not name a repository')
    owner = owner_ok(parts[0])
    repo_ok(parts[1])
    what, rest = (parts[2] if len(parts) > 2 else None), parts[3:]
    if what is None:
        return Want('name', owner)                                      # the default branch
    if what in ('pull', 'pulls') and rest:
        if len(rest) >= 3 and rest[1] in ('commits', 'changes') and SHA.match(rest[2].lower()):
            return Want('commit', owner, rest[2].lower())
        return Want('pr', owner, number=number(rest[0]), merge=u.fragment == 'merge')
    if what in ('commit', 'commits') and rest:
        sha = re.sub(r'\.(patch|diff)$', '', rest[0]).lower()
        if len(rest) == 1 and SHA.match(sha):
            return Want('commit', owner, sha)
        if what == 'commit':
            raise bad('that is not a commit sha')
        return Want('tree', owner, ref('/'.join(rest)))
    if what in ('tree', 'blob') and rest:
        return Want('tree', owner, ref('/'.join(rest)))
    if what == 'compare' and rest:
        return compare(owner, '/'.join(rest))
    if what == 'releases' and rest[:1] == ['tag'] and len(rest) > 1:
        return Want('tag', owner, ref('/'.join(rest[1:])))
    raise bad('this kind of GitHub link is not a version of the mod')


def parse(text):
    if not isinstance(text, str) or len(text) > 1000:
        raise bad('nothing to look up')
    text = text.strip().strip('<>').strip()
    if not text or not text.isprintable():
        raise bad('nothing to look up')
    if re.match(r'(www\.)?github\.com/', text, re.I):
        text = 'https://' + text
    if '://' in text:
        try:
            return url(text)
        except UnicodeDecodeError:
            raise bad('cannot read this link') from None
    if text[0] in '/~' or re.match(r'[A-Za-z]:\\', text):
        return Want('folder', name=text)
    if m := re.fullmatch(r'(?:([^/\s#:]+)/([^/\s#:]+)|(?:pr|pull request)?\s*)#?\s*([0-9]{1,7})(#merge)?', text, re.I):
        if m[1] and '#' in text or not m[1] and (len(m[3]) < 7 or '#' in text):
            if m[2]:
                repo_ok(m[2])
            return Want('pr', owner_ok(m[1]) if m[1] else OFFICIAL_OWNER, number=number(m[3]), merge=bool(m[4]))
    if '...' in text:
        return compare(OFFICIAL_OWNER, text)
    if SHA.match(text.lower()):
        return Want('commit', None, text.lower())
    if ':' in text:
        return Want('name', *side(text, None))
    return Want('name', None, ref(text))
