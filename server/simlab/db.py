"""SQLite store (WAL): users, sessions, runs, results, sweeps, folders, prepared trees, small caches."""
import json, sqlite3, threading, time

SCHEMA = """
create table if not exists users(id integer primary key, name text not null unique collate nocase, code text not null,
  admin int not null default 0, disabled int not null default 0, created real not null, last_seen real, turn int not null default 0);
create table if not exists sessions(token text primary key, user int not null references users on delete cascade,
  created real not null, expires real not null);
create table if not exists tokens(id text primary key, user int not null references users on delete cascade, hash text not null unique,
  name text not null, scopes text not null, created real not null, expires real, last_used real,
  here int not null default 0);
create table if not exists folders(id integer primary key, label text not null, path text not null unique,
  tree text, snapped real);
create table if not exists repos(id text primary key, label text not null, path text not null unique);
create table if not exists trees(key text primary key, root text not null, bytes int not null, files int not null,
  created real not null, last_used real not null, public int not null default 0);
create table if not exists shas(sha text primary key, tree text not null);
create table if not exists runs(id text primary key, seq integer, author int not null references users, name text not null,
  spec text not null, source text not null, tree text, result text, state text not null, phase text, iter int not null
  default 0, created real not null, started real, finished real, seconds real, error text, pinned int not null default 0,
  tags text not null default '[]', notes text not null default '', summary text not null default '{}', cached int not null
  default 0, sweep text, visibility text not null default 'local',
  pos real not null default 0, boost int not null default 0, ensemble text, engine text);
create index if not exists runs_ensemble on runs(ensemble);
create index if not exists runs_state on runs(state, seq);
create index if not exists runs_result on runs(result);
create table if not exists results(key text primary key, bytes int not null, created real not null, last_used real not null);
create table if not exists sweeps(id text primary key, author int not null, created real not null, knob text not null,
  spec text not null, "values" text not null);
create table if not exists recent(user int not null, id text not null, source text not null, used real not null,
  primary key(user, id));
create table if not exists speeds(id integer primary key, engine text not null, parallel real not null, per_iter real not null,
  around real not null, iters int not null, time real not null);
create table if not exists spent(user int not null, time real not null, seconds real not null);
create index if not exists spent_time on spent(time);
create table if not exists cache(key text primary key, value text not null, time real not null);
"""


class DB:
    def __init__(self, path):
        self.lock = threading.RLock()
        self.con = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=30)
        self.con.row_factory = sqlite3.Row
        self.con.execute('pragma journal_mode=wal')
        self.con.execute('pragma synchronous=normal')
        self.con.execute('pragma foreign_keys=on')
        self.upgrade()
        self.con.executescript(SCHEMA)

    def upgrade(self):
        """adds the columns an older version did not have yet"""
        want = sqlite3.connect(':memory:')
        want.executescript(SCHEMA)
        for (table,) in want.execute("select name from sqlite_master where type='table'").fetchall():
            have = {r['name'] for r in self.con.execute(f'pragma table_info("{table}")')}
            for _, name, kind, notnull, default, _ in want.execute(f'pragma table_info("{table}")').fetchall() if have else ():
                if name not in have:
                    default = default or ("''" if kind.lower() == 'text' else '0') if notnull else default
                    self.con.execute(f'alter table "{table}" add column "{name}" {kind}' + (' not null' if notnull else '')
                                     + (f' default {default}' if default is not None else ''))
        want.close()

    def run(self, sql, *args):
        with self.lock:
            return self.con.execute(sql, args)

    def all(self, sql, *args):
        with self.lock:
            return [dict(r) for r in self.con.execute(sql, args)]

    def one(self, sql, *args):
        with self.lock:
            r = self.con.execute(sql, args).fetchone()
            return dict(r) if r else None

    def cached(self, key, max_age):
        r = self.one('select value, time from cache where key=?', key)
        return json.loads(r['value']) if r and time.time() - r['time'] < max_age else None

    def put(self, key, value):
        self.run('insert or replace into cache values(?,?,?)', key, json.dumps(value), time.time())

    def close(self):
        with self.lock:
            self.con.close()
