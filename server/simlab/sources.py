"""Sources: every version of the mod a run can use, under a stable id.

  remote:<owner>:<branch>      branch of the official repository or a fork     (from our mirror)
  tag:<owner>:<name>           pr:<owner>:<n>  pr:<owner>:<n>#merge (merged into its base)      commit:<sha>
  run:<id>                     exactly the files a run used
  local:<repo>:<branch>        branch of a registered checkout on this machine
  folder:<n>                   registered folder on this machine, uncommitted edits included
Branch, tag and pull request ids mean "now"; `<id>@<sha>` pins them (a folder: `folder:<n>@<tree key>`).

`local` in the calls below is True only for requests that arrived on the local listener. Without it, folders, checkouts
and commits that exist only in them do not exist: every way to name one ends in the same error as a made-up name."""
import json, os, re, shutil, threading, time
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path

from . import ingame
from .config import OFFICIAL_OWNER, REPO_NAME
from .errors import Fail, NotPrepared
from .gitio import GitError, GitHub, Mirror, Repo, Unreachable, have_git, visible
from .links import FULL, HINT, bad, owner_ok, parse, ref_ok
from .trees import SRC, tree_key

KINDS = {'folder': 'folder', 'local': 'local_branch', 'remote': 'remote_branch', 'tag': 'tag', 'pr': 'pr', 'commit': 'commit'}
POP_INIT = 'MEIOUandTaxes1/src/events/00-POP_Init-0.txt'
PIN = re.compile(r'(.+)@([0-9a-f]{40})\Z', re.S)
WEB = f'https://github.com/%s/{REPO_NAME}'
STALE = 'could not refresh from GitHub: this is the last known state'


def unknown():
    return Fail(404, 'unknown source')


def need_git():
    if not have_git():
        raise Fail(503, 'git is not installed on the server', 'versions from GitHub need it: https://git-scm.com')


def nothing():
    """the one answer to any text that leads nowhere"""
    return Fail(422, 'nothing was found for this', HINT)


def split_id(id):
    """(kind, owner or repo, name or number, merge, pin); strict"""
    if not isinstance(id, str) or len(id) > 400 or not id.isprintable():
        raise unknown()
    m = PIN.match(id)
    body, pin = (m[1], m[2]) if m else (id, None)
    p = body.split(':', 2)
    try:
        if p[0] in ('remote', 'tag') and len(p) == 3 and ref_ok(p[2]):
            return p[0], owner_ok(p[1]), p[2], False, pin
        if p[0] == 'local' and len(p) == 3 and ref_ok(p[2]) and re.fullmatch(r'[\w.-]{1,60}', p[1]):
            return 'local', p[1], p[2], False, pin
        if p[0] == 'pr' and len(p) in (2, 3) and (n := re.fullmatch(r'([1-9][0-9]{0,6})(#merge)?', p[-1])):
            return 'pr', owner_ok(p[1]) if len(p) == 3 else OFFICIAL_OWNER, int(n[1]), bool(n[2]), pin
        if p[0] == 'commit' and len(p) == 2 and FULL.match(p[1]) and not pin:
            return 'commit', None, p[1], False, None
        if p[0] == 'folder' and len(p) == 2 and re.fullmatch(r'[0-9]{1,9}', p[1]):
            return 'folder', None, int(p[1]), False, pin
        if p[0] == 'run' and len(p) == 2 and re.fullmatch(r'[a-z0-9]{8,40}', p[1]) and not pin:
            return 'run', None, p[1], False, None
    except Fail:
        pass
    raise unknown()


class Sources:
    def __init__(self, cfg, db, trees, github=None, base_url=None):
        self.cfg, self.db, self.trees = cfg, db, trees
        self.github = github or GitHub(cfg.gh)
        self.mirror = Mirror(cfg.data / 'mirror.git', db, self.github, base_url or cfg.github)
        self.run_source = lambda run_id, local: None        # set by the job manager: (Source, tree key) of a visible run
        self.memo, self.making, self.memo_lock = {}, {}, threading.Lock()
        self.mirror.room = self.room

    def room(self):
        """refuses downloads while the disk is nearly full or the mirror has reached its quota"""
        if shutil.disk_usage(self.cfg.data).free < self.cfg.min_free:
            raise Fail(507, 'the disk of the server is full')
        if self.mirror.size() > self.cfg.quota_mirror:
            raise Fail(507, 'the server has no space for more versions from GitHub', 'versions that are here already still work')

    def remember(self, key, seconds, make):
        """make(), at most once in that many seconds; callers that come meanwhile wait for the one that is at it"""
        def known():
            with self.memo_lock:
                hit = self.memo.get(key)
                return hit if hit and time.time() - hit[0] < seconds else None
        if hit := known():
            return hit[1]
        with self.memo_lock:
            if len(self.making) > 2000:
                self.making.clear()
            lock = self.making.setdefault(key, threading.Lock())
        with lock:
            if hit := known():
                return hit[1]
            val = make()
            with self.memo_lock:
                self.memo[key] = (time.time(), val)
            return val

    def forget(self):
        with self.memo_lock:
            self.memo.clear()

    # ---- checkouts on this machine
    def repos(self):
        return {r['id']: Repo(Path(r['path']), r['id'], r['label']) for r in self.db.all('select * from repos order by id')}

    def add_repo(self, path, label=None):
        p = local_dir(path)
        repo = Repo(p, 'new')
        try:
            top = Path(repo.git('rev-parse', '--show-toplevel').decode().strip())
            repo.git('cat-file', '-e', 'HEAD:MEIOUandTaxes1')
        except (GitError, OSError):
            raise Fail(422, 'that folder is not a git checkout of MEIOU and Taxes') from None
        old = self.db.one('select id, label from repos where path=?', str(top))
        if old:
            return old
        slug = re.sub(r'[^\w.-]+', '-', top.name).strip('-.')[:40] or 'repo'
        id, n = slug, 2
        while self.db.one('select 1 from repos where id=?', id) or self.db.cached(f'place:repo:{id}', 1e12) not in (None, str(top)):
            id, n = f'{slug}-{n}', n + 1
        self.db.run('insert into repos values(?,?,?)', id, label or top.name, str(top))
        self.db.put(f'place:repo:{id}', str(top))                   # runs name it: the id never means another checkout later
        return {'id': id, 'label': label or top.name}

    def remove_repo(self, id):
        if r := self.db.one('select path from repos where id=?', id):
            self.db.put(f'place:repo:{id}', r['path'])
        if not self.db.run('delete from repos where id=?', id).rowcount:
            raise unknown()

    def where(self, sha, local):
        """repository that has this commit (mirror first), or None"""
        for r in (self.mirror, *(self.repos().values() if local else ())):
            if r.sha(sha) == sha:
                return r
        return None

    def is_local(self, s):
        """True for a source only this machine has"""
        return s['kind'] in ('folder', 'local_branch') or bool(s.get('local'))

    def base_of(self, repo, sha):
        """the commit a branch started from: merge base with the development branch"""
        if repo is self.mirror and not repo.sha(f'refs/r/{OFFICIAL_OWNER}/heads/{self.cfg.base_branch}'):
            self.refresh_soft(OFFICIAL_OWNER, 20)
        for name in (f'refs/r/{OFFICIAL_OWNER}/heads/{self.cfg.base_branch}', f'refs/remotes/origin/{self.cfg.base_branch}'):
            if tip := repo.sha(name):
                b = repo.merge_base(tip, sha)
                return b if b != sha else None
        return None

    def commit_source(self, id, kind, sha, repo, label, for_local, **extra):
        i = repo.info(sha)
        return self.finish({'id': id, 'kind': kind, 'label': label, 'repo': extra.pop('repo_id', repo.id), 'sha': sha,
                            'date': i['date'], 'author': i['author'], 'subject': i['subject'], 'warnings': [], **extra}, for_local)

    def finish(self, s, local):
        key = s.get('snapshot') if s['kind'] == 'folder' else self.tree_of_sha(s.get('sha'))
        s['prepared'] = self.trees.has(key) and bool(local or self.trees.is_public(key))
        return s

    def tree_of_sha(self, sha):
        r = self.db.one('select tree from shas where sha=?', sha)
        return r['tree'] if r else None

    # ---- ids
    def get(self, id, local, fresh=None):
        """live Source of an id. fresh = seconds a fetched branch or pull request may be old (None: use what is here)"""
        kind, owner, name, merge, pin = split_id(id)
        if kind in ('folder', 'local') and not local:
            raise unknown()
        if kind == 'folder':
            return self.folder(name, pin)
        if kind != 'run':
            need_git()
        if kind == 'run':
            hit = self.run_source(name, local)
            if not hit:
                raise unknown()
            return hit[0]
        if kind == 'commit':
            repo = self.where(name, local)
            if not repo:
                raise unknown()
            i = repo.info(name)
            return self.commit_source(id, 'commit', name, repo, f"{name[:9]} {i['subject']}"[:120], local,
                                      **self.before(name, i['parents']),
                                      **({'url': self.commit_url(name)} if repo is self.mirror else {'local': True}))
        if kind == 'local':
            repo = self.repos().get(owner)
            sha = repo and (pin or repo.sha(f'refs/heads/{name}'))
            if not sha or not repo.sha(sha):
                raise unknown()
            return self.commit_source(id, 'local_branch', sha, repo, name, local, base_sha=self.base_of(repo, sha), local=True)
        if kind == 'pr':
            return self.pr(id, owner, name, merge, pin, fresh, local)
        stale = self.refresh_soft(owner, fresh) if fresh is not None and not pin else False
        space = 'heads' if kind == 'remote' else 'tags'
        sha = pin or self.mirror.sha(f'refs/r/{owner}/{space}/{name}')
        if not sha or not self.mirror.sha(sha):
            raise unknown()
        url = WEB % owner + ('/tree/' if kind == 'remote' else '/releases/tag/') + name
        s = self.commit_source(id, KINDS[kind], sha, self.mirror, name if owner == OFFICIAL_OWNER else f'{owner}:{name}',
                               local, repo_id=owner, url=url, base_sha=self.base_of(self.mirror, sha))
        if stale:
            s['warnings'].append(STALE)
        return s

    def look(self, id, local):
        """get() for an id somebody asks for, maybe before the first download since the start has ended: then after it"""
        kind, owner, *_ = split_id(id)
        first = kind in ('remote', 'tag') and self.mirror.first(owner)          # asked before: it may end meanwhile
        try:
            return self.get(id, local)
        except Fail as e:
            if e.status != 404 or not first:
                raise
        self.refresh_soft(owner, 20)
        return self.get(id, local)

    def refresh_soft(self, owner, max_age):
        """fetches an owner's branches; True when GitHub could not be reached and the old state has to do"""
        self.mirror.check_owner(owner)
        try:
            if self.mirror.refresh(owner, max_age, timeout=60):
                self.forget()
        except GitError:
            return True
        return False

    @staticmethod
    def commit_url(sha):
        return WEB % OFFICIAL_OWNER + '/commit/' + sha

    def pr_meta(self, owner, n):
        """title, state, base ... from the API or its last answer; None when there never was one"""
        def load():
            try:
                r = self.github.get(f'repos/{owner}/{REPO_NAME}/pulls/{int(n)}')
            except Unreachable:
                return self.db.cached(f'pr:{owner}:{n}', 1e10)
            if r:
                r = pr_brief(r)
                if self.db.cached(f'pr:{owner}:{n}', 1e10) != r:
                    self.db.put(f'pr:{owner}:{n}', r)
            return r
        return self.remember(('pr', owner, n), 60, load)

    def pr(self, id, owner, n, merge, pin, fresh, local):
        self.mirror.check_owner(owner)
        space = f'refs/r/{owner}/pull/{n}/'
        warn, sha = [], pin
        if not pin:
            sha = self.mirror.sha(space + ('merge' if merge else 'head'))
            if not sha or fresh is not None:
                try:
                    self.mirror.fetch_pr(owner, n, merge, 0 if not sha else fresh or 0)
                    sha = self.mirror.sha(space + ('merge' if merge else 'head'))
                except GitError as e:
                    gone = "couldn't find remote ref" in str(e)
                    if gone and merge:
                        raise Fail(422, f'#{n} cannot be merged into its base',
                                   'it has conflicts, or is closed; use the pull request itself') from None
                    if gone:
                        raise nothing() from None
                    if not sha:
                        raise Fail(502, 'GitHub could not be reached', 'try again in a minute') from None
                    warn.append(STALE)
        if not sha or not self.mirror.sha(sha):
            raise unknown()
        meta = self.pr_meta(owner, n) or {}
        if merge:
            base = (self.mirror.info(sha)['parents'] or [None])[0]
        else:
            into = f"refs/r/{owner}/heads/{meta.get('base') or self.cfg.base_branch}"
            if not self.mirror.sha(into):
                self.refresh_soft(owner, 20)
            tip = self.mirror.sha(into)
            if not tip and meta.get('base_sha'):            # that branch is gone
                with suppress(GitError):
                    tip = self.mirror.fetch_sha(meta['base_sha'])
            base = self.mirror.merge_base(tip, sha) if tip else None
            if base == sha:                     # merged: the branch it went into contains it, so ask for the old base
                old = self.mirror.sha(meta['base_sha']) if meta.get('base_sha') else None
                base = self.mirror.merge_base(old, sha) if old else None
            if not base:
                warn.append('the base of this pull request is unknown')
        if meta.get('state') in ('closed', 'merged'):
            warn.append(f"this pull request is {meta['state']}")
        title = f"#{n} {meta.get('title') or ''}".strip()[:140]
        s = self.commit_source(id, 'pr', sha, self.mirror, title + (' (merged into its base)' if merge else ''), local,
                               repo_id=owner, url=f'{WEB % owner}/pull/{n}', base_sha=base,
                               pr={'number': n, **{k: meta.get(k) for k in ('title', 'state', 'base', 'head')}})
        s['author'] = meta.get('author') or s['author']
        s['warnings'] = warn
        return s

    # ---- folders on this machine
    def folder_row(self, n):
        r = self.db.one('select * from folders where id=?', n)
        if not r:
            raise unknown()
        return r

    def folder(self, n, pin=None):
        r = self.folder_row(n)
        s = {'id': f'folder:{n}' + (f'@{pin}' if pin else ''), 'kind': 'folder', 'label': r['label'], 'path': r['path'], 'repo': None,
             'snapshot': pin or r['tree'], 'date': iso(r['snapped']) if r['snapped'] else None, 'author': None,
             'subject': None, 'warnings': [], 'local': True, **self.remember(('git', r['path']), 5, lambda: folder_git(r['path']))}
        return self.finish(s, True)

    def known_folder(self, path):
        """a registered folder by its path, for those who may only look. The path is only compared as text: the answer does not say whether a
        folder exists, and none is touched (on Windows that alone can send the login to a server named in the path)"""
        def form(p):
            return os.path.normcase(os.path.abspath(os.path.expanduser(p)))
        if '\0' not in path:
            for r in self.db.all('select id, path from folders'):
                if form(r['path']) == form(path):
                    return self.folder(r['id'])
        raise Fail(403, 'only known folders can be used here', 'a person has to add it first: in the web app, or for the MCP server with --folder')

    def add_folder(self, path, label=None):
        p = local_dir(path)
        self.trees.find_src(p)
        old = self.db.one('select id from folders where path=?', str(p))
        if old:
            return self.folder(old['id'])
        # runs name folders by number, and their numbers can be saved back there: a number never means another folder later
        before = [int(r['key'].rpartition(':')[2]) for r in self.db.all("select key, value from cache where key like 'place:folder:%'")]
        was = self.db.one("select key from cache where key like 'place:folder:%' and value=?", json.dumps(str(p)))
        used = self.db.one("select max(cast(substr(json_extract(source, '$.id'), 8) as integer)) as n from runs where json_extract(source, '$.kind')='folder'")['n']
        n = int(was['key'].rpartition(':')[2]) if was else 1 + max(self.db.one('select max(id) as n from folders')['n'] or 0, used or 0, *before)
        self.db.run('insert into folders(id, label, path) values(?,?,?)', n, label or p.name, str(p))
        self.db.put(f'place:folder:{n}', str(p))
        return self.folder(n)

    def remove_folder(self, n):
        self.db.put(f'place:folder:{n}', self.folder_row(n)['path'])
        self.db.run('delete from folders where id=?', n)

    # ---- lists
    def listing(self, user, local, q='', kind=''):
        items = []
        repos = self.repos() if local else {}
        if local:
            items += [self.folder(r['id']) for r in self.db.all('select id from folders order by id')]
        for rid, repo in repos.items():
            for b in self.remember(('heads', rid), 5, lambda: quiet(lambda: repo.refs('refs/heads/'), [])):
                items.append(self.row(f"local:{rid}:{b['ref']}", 'local_branch', rid, b, b['ref'], local, local=True))
        for owner in self.mirror.owners():
            for space, k in (('heads', 'remote'), ('tags', 'tag')):
                for b in self.remember((space, owner), 20, lambda: quiet(lambda: self.mirror.refs(f'refs/r/{owner}/{space}/'), [])):
                    label = b['ref'] if owner == OFFICIAL_OWNER else f"{owner}:{b['ref']}"
                    items.append(self.row(f"{k}:{owner}:{b['ref']}", KINDS[k], owner, b, label, local,
                                          url=WEB % owner + ('/tree/' if k == 'remote' else '/releases/tag/') + b['ref']))
        for p in self.open_prs():
            items.append(self.finish({'id': f"pr:{OFFICIAL_OWNER}:{p['number']}", 'kind': 'pr',
                                      'label': f"#{p['number']} {p.get('title') or ''}".strip(), 'repo': OFFICIAL_OWNER,
                                      'sha': p.get('head_sha'), 'date': p.get('date'), 'author': p.get('author'),
                                      'subject': p.get('title'), 'url': f"{WEB % OFFICIAL_OWNER}/pull/{p['number']}", 'warnings': [],
                                      'pr': {k: p.get(k) for k in ('number', 'title', 'state', 'base', 'head')}}, local))
        for c in self.remember('sims', 120, self.sim_commits):
            items.append(self.row(f"commit:{c['sha']}", 'commit', 'github', c, f"{c['sha'][:9]} {c['subject']}", local, sim=True,
                                  **c['before'], url=self.commit_url(c['sha'])))
        items.sort(key=lambda s: utc(s.get('date')), reverse=True)
        items.sort(key=lambda s: s['kind'] != 'folder')
        have = {s['id']: s for s in items}
        for r in self.db.all('select id, source, used from recent where user=? order by used desc limit 30', user):
            if r['id'] in have:
                have[r['id']]['used'] = iso(r['used'])
                continue
            s = json.loads(r['source'])
            if s['kind'] == 'folder' or not local and (self.is_local(s) or not self.mirror.sha(s['sha'])):
                continue
            items.append(self.finish({**s, 'used': iso(r['used'])}, local))
        if kind:
            want = set(kind.split(','))
            items = [s for s in items if s['kind'] in want or ('recent' in want and s.get('used'))]
        if q:
            words = q.lower().split()
            items = [s for s in items if all(w in f"{s['label']} {s.get('subject')} {s.get('author')} {s.get('sha')}".lower() for w in words)]
        failed = self.mirror.failed.get((OFFICIAL_OWNER, 'refs'), (0, ''))[0]
        good = self.mirror.fetched.get((OFFICIAL_OWNER, 'refs'), 0)
        return {'items': items, 'stale': {'since': iso(good) if good else None, 'error': 'GitHub could not be reached'} if failed > good else None,
                'repos': [{'id': r.id, 'label': r.label, 'kind': 'local'} for r in repos.values()]
                + [{'id': o, 'label': f'{o}/{REPO_NAME}', 'kind': 'remote', 'url': WEB % o} for o in self.mirror.owners()],
                'folders': self.folder_list() if local else []}

    def folder_list(self):
        return self.db.all('select id, label, path from folders order by id')

    def row(self, id, kind, repo, b, label, for_local, **extra):
        return self.finish({'id': id, 'kind': kind, 'label': label, 'repo': repo, 'sha': b['sha'], 'date': b['date'],
                            'author': b['author'], 'subject': b['subject'], 'warnings': [], **extra}, for_local)

    def sim_commits(self):
        """commits that changed the generated start state: the "new SIM" commits, each with a real result inside"""
        rows = quiet(lambda: self.mirror.log_touching(POP_INIT, 60, [f'--glob=refs/r/{OFFICIAL_OWNER}/heads/*']), [])
        for n, c in enumerate(rows):
            c['only'] = all('/00-POP_Init' in f for f in c.pop('files'))
        for n, c in enumerate(rows):
            old = next((o for o in rows[n + 1:] if quiet(lambda: self.mirror.merge_base(o['sha'], c['sha']), None) == o['sha']), None) if c['only'] else None
            c['before'] = {'base_sha': old['sha'], 'base_label': f"the sim before ({old['sha'][:9]})", 'commits': quiet(lambda: self.mirror.count(old['sha'], c['sha']), None)} if old else {
                'base_sha': (c['parents'] or [None])[0]}
        return rows

    def versions_for(self, built, when):
        """(source id, text of its keys.txt) of the versions a save may belong to, the likeliest first. built: folders the game loads mods from,
        which can be the `build` beside a `src`"""
        for r in self.db.all('select id, path from folders order by id'):
            with suppress(Fail, OSError):
                src = self.trees.find_src(Path(r['path'])).resolve()
                if any(src in (b, b.parent / 'src') for b in built):
                    yield f"folder:{r['id']}", (src / 'keys.txt').read_text(encoding='latin-1')
        if not self.fetched():                                      # right after the very first start
            self.refresh_soft(OFFICIAL_OWNER, 20)
        day = datetime.fromtimestamp(when, timezone.utc).isoformat()
        for args in ((f'--before={day}',), ()):
            for branch in dict.fromkeys((self.cfg.base_branch, 'master')):
                with suppress(GitError, Fail, OSError):
                    if sha := self.mirror.git('rev-list', '-1', *args, f'refs/r/{OFFICIAL_OWNER}/heads/{branch}').decode().strip():
                        yield f'commit:{sha}', self.keys_of(sha)
        # an old campaign: every list of variables MEIOU ever had, the newest first
        with suppress(GitError, Fail, OSError):
            log = self.mirror.git('log', '--first-parent', '--format=%H', '-200', f'refs/r/{OFFICIAL_OWNER}/heads/{self.cfg.base_branch}', '--', f'{SRC}/keys.txt', timeout=120)
            files = [(sha, next((oid for _, oid, path in self.mirror.tree(sha, SRC) if path == 'keys.txt'), None)) for sha in log.decode().split()]
            self.trees.fill([('keys.txt', oid) for _, oid in files if oid], [], self.mirror, lambda *a: None)     # all with one question to GitHub
            for sha, oid in files:
                if oid:
                    yield f'commit:{sha}', self.trees.blob(oid).read_text(encoding='latin-1')

    def fetched(self):
        """whether the branches of MEIOU were ever loaded from GitHub"""
        try:
            return bool(self.mirror.git('rev-parse', '--verify', '-q', f'refs/r/{OFFICIAL_OWNER}/heads/{self.cfg.base_branch}').strip())
        except GitError:
            return False

    def keys_of(self, sha):
        """text of keys.txt in a commit"""
        oid = next((oid for _, oid, path in self.mirror.tree(sha, SRC) if path == 'keys.txt'), None)
        if oid is None:
            return None
        self.trees.fill([('keys.txt', oid)], [], self.mirror, lambda *a: None)
        return self.trees.blob(oid).read_text(encoding='latin-1')

    def sims(self):
        """every sim somebody made in the game and committed (ingame.py)"""
        return self.remember('ingame', 120, lambda: ingame.commits(self.mirror))

    def sim_files(self, sha, folder):
        """the start state of a commit as files in a new folder"""
        rows = [(oid, path) for mode, oid, path in self.mirror.tree(sha, SRC) if re.fullmatch(re.escape(ingame.FILES) + r'\d{1,2}\.txt', path) and mode.startswith('100')]
        if not rows:
            raise Fail(422, 'this commit holds no sim')
        entries = [(path, oid) for oid, path in rows]
        self.trees.fill(entries, [], self.mirror, lambda *a: None)
        folder.mkdir(parents=True)
        for path, oid in entries:
            (folder / path.split('/')[-1]).write_bytes(self.trees.blob(oid).read_bytes())

    def before(self, sha, parents):
        """what a commit is compared with: its parent. A commit that holds nothing but the result of a sim has the same script as its parent, so
        there it is the sim before: between the two lie the changes whose effect it shows"""
        c = next((c for c in self.remember('sims', 120, self.sim_commits) if c['sha'] == sha), None)
        return c['before'] if c else {'base_sha': (parents or [None])[0]}

    def open_prs(self):
        def load():
            try:
                rows = self.github.get(f'repos/{OFFICIAL_OWNER}/{REPO_NAME}/pulls?state=open&per_page=50&sort=updated&direction=desc')
                rows = [pr_brief(r) for r in rows or []]
                for r in rows:
                    if self.db.cached(f"pr:{OFFICIAL_OWNER}:{r['number']}", 1e10) != r:
                        self.db.put(f"pr:{OFFICIAL_OWNER}:{r['number']}", r)
                return rows
            except Unreachable:             # numbers from git, titles as far as they were seen before
                nums = quiet(self.mirror.open_pr_numbers, [])
                return [self.db.cached(f'pr:{OFFICIAL_OWNER}:{n}', 1e10) or {'number': n} for n in nums]
        return self.remember('prs', 120, load)

    # ---- free text
    def resolve(self, text, local=False, register=True):
        """the Source somebody typed or pasted. What is not found may have been pushed a second ago: fetch and look again"""
        w = parse(text)
        try:
            return self._resolve(w, local, register)
        except Fail as e:
            if w.kind not in ('name', 'tree', 'tag', 'compare') or e.error != nothing().error:
                raise
        self.refresh_soft(w.owner or OFFICIAL_OWNER, 0)
        return self._resolve(w, local, register)

    def _resolve(self, w, local, register=True):
        if w.kind == 'folder':
            if not local:
                raise nothing()
            return self.add_folder(w.name) if register else self.known_folder(w.name)
        need_git()
        try:
            if w.kind == 'pr':
                return self.get(f"pr:{w.owner}:{w.number}{'#merge' if w.merge else ''}", local, 20)
            if w.kind == 'commit':
                return self.resolve_sha(w.name, w.owner, local)
            if w.kind == 'tag':
                return self.get(f'tag:{w.owner}:{w.name}', local, 20)
            if w.kind == 'compare':
                s = self.find(w.name, w.owner, local)
                if w.base:
                    b = self.find(w.base[1], w.base[0], local)
                    s = {**s, 'base_sha': b['sha'], 'base_id': b['id'], 'base_label': b['label'][:60], 'commits': quiet(lambda: (self.where(s['sha'], local) or self.mirror).count(b['sha'], s['sha']), None)}
                return s
            if w.kind == 'tree':                                # branch names may hold slashes: longest match wins
                parts = w.name.split('/')[:20]
                for n in range(len(parts), 0, -1):
                    try:
                        return self.find('/'.join(parts[:n]), w.owner, local, 20 if n == len(parts) else None)
                    except Fail as e:
                        if e.error != nothing().error:
                            raise
                raise nothing()
            return self.find(w.name or self.cfg.base_branch, w.owner, local)
        except Fail as e:
            raise nothing() if e.status == 404 else e

    def find(self, name, owner, local, fresh=20):
        """a branch, tag or sha by name: official branches first, then those on this machine, forks in use, tags"""
        if owner:
            tries = [f'remote:{owner}:{name}', f'tag:{owner}:{name}']
        else:
            tries = [f"remote:{OFFICIAL_OWNER}:{name.removeprefix('origin/')}",
                     *(f'local:{r}:{name}' for r in (self.repos() if local else ())),
                     *(f'remote:{o}:{name}' for o in self.mirror.owners()[1:]), f'tag:{OFFICIAL_OWNER}:{name}']
        found = []
        for n, id in enumerate(tries):
            try:
                found.append(self.get(id, local, fresh if n == 0 else None))
            except Fail as e:
                if e.status != 404:
                    raise
        if found:
            others = [s for s in found[1:] if s['sha'] != found[0]['sha']]
            if others:
                found[0]['warnings'].append('also found: ' + ', '.join(f"{s['kind'].replace('_', ' ')} {s['label']} ({s['sha'][:9]})" for s in others))
                found[0]['alternatives'] = [s['id'] for s in others]
            return found[0]
        if re.fullmatch(r'[0-9a-f]{7,40}', name):
            return self.resolve_sha(name, owner, local)
        raise nothing()

    def resolve_sha(self, sha, owner, local):
        if owner:
            self.mirror.check_owner(owner)
        for r in (self.mirror, *(self.repos().values() if local else ())):
            if full := r.sha(sha):
                return self.get(f'commit:{full}', local)
        if len(sha) < 40:
            start, sha = sha, None
            for o in [owner] if owner else self.mirror.owners():
                try:
                    full = (self.github.get(f'repos/{o}/{REPO_NAME}/commits/{start}') or {}).get('sha') or ''
                except Unreachable:                 # without the API: it may be on a branch pushed just now
                    self.refresh_soft(o, 20)
                    full = self.mirror.sha(start) or ''
                if FULL.match(full) and full.startswith(start):
                    sha = full
                    break
            if not sha:
                raise nothing()
        try:
            if self.mirror.fetch_sha(sha):
                return self.get(f'commit:{sha}', local)
        except GitError as e:
            if 'not our ref' not in str(e):
                raise Fail(502, 'GitHub could not be reached', 'try again in a minute') from None
        raise nothing()

    def moved(self, s, local):
        """True when a branch or pull request points somewhere else now than when a run took it (as far as fetched)"""
        if s['kind'] not in ('remote_branch', 'local_branch', 'pr', 'tag') or PIN.match(s['id']):
            return False
        try:
            kind, owner, name, merge, _ = split_id(s['id'])
            if kind == 'local':
                repo = self.repos().get(owner) if local else None
                now = repo and repo.sha(f'refs/heads/{name}')
            else:
                space = f"pull/{name}/{'merge' if merge else 'head'}" if kind == 'pr' else f"{'heads' if kind == 'remote' else 'tags'}/{name}"
                now = self.mirror.sha(f'refs/r/{owner}/{space}')
            return now != s['sha']
        except (Fail, GitError):
            return False

    # ---- content
    def freeze(self, id, local):
        """fixes a source for a run: (Source as of now, tree key or None if its files still have to be fetched)"""
        kind, _, n, _, pin = split_id(id)
        if kind == 'run':
            hit = self.run_source(n, local)
            if not hit:
                raise unknown()
            if self.is_local(hit[0]) and not local:
                raise Fail(422, 'this version can be looked at, but not simulated again')
            return hit
        if kind != 'folder' or not local:
            s = self.get(id, local, 60)
            return s, self.tree_of_sha(s['sha'])
        if pin:
            s = self.folder(n, pin)
            if not s['prepared']:
                raise Fail(410, 'this folder snapshot is no longer stored')
            return s, pin
        r = self.folder_row(n)
        with self.trees.preparation():
            entries, warnings = self.trees.snapshot(r['path'])
            key = self.key_and_link(entries)
        self.db.run('update folders set tree=?, snapped=? where id=?', key, time.time(), n)
        with self.memo_lock:
            self.memo.pop(('git', r['path']), None)
        s = self.folder(n)
        s['warnings'] += warnings
        return s, key

    def key_and_link(self, entries):
        key = tree_key(entries)
        if not self.trees.has(key):
            self.trees.link(key, entries)
        return key

    def fetch_tree(self, sha, progress):
        """the files of a commit as a tree (maybe not parsed yet); returns its key"""
        key = self.tree_of_sha(sha)
        if key and self.trees.has(key):
            return key
        repo = self.where(sha, True)
        if not repo:
            raise unknown()
        with self.trees.preparation():
            entries, _ = self.trees.git_entries(repo, sha)
            self.trees.fill(entries, list(self.repos().values()), self.mirror, progress)
            key = self.key_and_link(entries)
        self.db.run('insert or replace into shas values(?,?)', sha, key)
        return key

    def tree(self, id, local):
        """key of the prepared tree an id means right now, for the read-only endpoints"""
        kind, _, n, _, pin = split_id(id)
        if kind == 'run':
            hit = self.run_source(n, local)
            if not hit:
                raise unknown()
            key = hit[1]
        elif kind == 'folder' and local:
            key = pin or self.folder_row(n)['tree']
        else:
            key = self.tree_of_sha(self.get(id, local)['sha'])
            if not local and key and not self.trees.is_public(key):
                raise NotPrepared()
        if not self.trees.has(key):
            raise NotPrepared()
        self.trees.touch(key)
        return key

    def used(self, user, s):
        keep = {k: v for k, v in s.items() if k not in ('path', 'warnings', 'alternatives', 'prepared')}
        self.db.run('insert or replace into recent values(?,?,?,?)', user, s['id'], json.dumps({**keep, 'warnings': []}), time.time())
        self.db.run('delete from recent where user=? and id not in (select id from recent where user=? order by used desc limit 100)', user, user)


def local_dir(path):
    if not isinstance(path, str) or '\0' in path or len(path) > 4000:
        raise Fail(422, 'that folder does not exist')
    p = Path(path).expanduser()
    if not p.is_absolute() or not p.is_dir():
        raise Fail(422, 'that folder does not exist')
    return p.resolve()


def pr_brief(r):
    head = r['head'].get('label') or r['head']['ref']
    return {'number': r['number'], 'title': visible(r['title'])[:300], 'state': 'merged' if r.get('merged_at') else r['state'],
            'base': r['base']['ref'], 'base_sha': r['base']['sha'], 'head': head.removeprefix(OFFICIAL_OWNER + ':'),
            'head_sha': r['head']['sha'], 'author': (r.get('user') or {}).get('login'), 'date': r.get('updated_at')}


def folder_git(path):
    """commit, branch and "has uncommitted edits" of the checkout a folder belongs to"""
    try:
        r = Repo(path, 'folder')
        sha = r.sha('HEAD')
        if not sha:
            return {}
        i = r.info(sha)
        branch = r.git('rev-parse', '--abbrev-ref', 'HEAD').decode().strip()
        dirty = r.dirty()
        return {'sha': sha, 'base_sha': sha if dirty else (i['parents'] or [None])[0], 'dirty': dirty, 'author': i['author'],
                'subject': f"{branch}: {i['subject']}"}
    except (GitError, ValueError, OSError):
        return {}


def quiet(f, default):
    try:
        return f()
    except GitError:
        return default


def utc(date):
    """comparable text of an ISO date with any offset; '' for none and for what is no date (git takes the year 30000)"""
    try:
        return datetime.fromisoformat(date).astimezone(timezone.utc).strftime('%Y%m%d%H%M%S') if date else ''
    except (ValueError, OverflowError):
        return ''


def iso(t):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
