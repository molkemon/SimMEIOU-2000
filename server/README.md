# SimMEIOU 2000: the server

Finds versions of MEIOU and Taxes, queues simulations, runs the engine, stores results and serves the web app. Python 3.11+
with Starlette, uvicorn, numpy and Pillow. The HTTP contract is `docs/API.md`; this file says how to run it and what was added.

## Start
```
./run.sh                      Linux; the first start creates .venv and installs server/requirements.txt
.venv/bin/python -m simlab.serve --help      (in server/) options: --config --data --eu4 --checkout --port --public-port --open-browser
```
The first start looks for the EU4 folder and MEIOU checkouts, asks when it runs in a terminal, and writes `config.local.json`
(git-ignored). Checkouts it finds are only shown: they become sources when their owner adds them (web app, `--checkout FOLDER`, `checkouts` in the settings). It runs in the foreground; Ctrl+C or SIGTERM ends it together with its simulations, which begin again with
the next start. Without git only local folders work; without EU4 some names and map details may be missing; without an engine
binary the mock engine makes up numbers (and says so).

Engine: `engine/build/simlab-engine`, else `engine/bin/<platform>-<machine>/simlab-engine` (`.exe` on Windows), else `mock_engine.py`.
The contract between them is `ENGINE-PROTOCOL.md`.

### config.local.json (all optional; defaults in `simlab/config.py`)
| setting | default | |
|---|---|---|
| `owner` | account name | name of the person at this machine in the run list |
| `eu4` | found | game folder |
| `private_runs` | false | new runs of the owner are only for themselves, on the public listener too; every run can be switched (docs/API.md, addition 10) |
| `checkouts` | [] | MEIOU folders of this machine that are sources from the start |
| `port` | 8900 | local listener |
| `public`, `public_port` | false, 8901 | second listener for other people |
| `public_origin` | | address they use, e.g. `https://sim.example.org`; sets the accepted host, origin and secure cookies |
| `parallel`, `nice` | 6, 10 | simulations side by side and their priority |
| `user_running`, `user_queued` | 3, 200 | parallel runs per person while others wait; waiting jobs per person |
| `user_core_hours` | 6 | computing time per person in 24 hours (not the owner): beyond it others go first, beyond twice that the runs wait |
| `max_seconds` | 2700 | a simulation that takes longer is stopped |
| `user_runs`, `user_pinned` | 5000, 60 | stored and pinned runs per person on the public listener (admins may pin more) |
| `quota_runs`, `quota_sources`, `min_free` | 6 GB, 4 GB, 5 GB | the least recently used unpinned results and sources go first |
| `quota_mirror` | 10 GB | size of `data/mirror.git`; beyond it nothing new is fetched (the owner sees it under `problems`) |
| `max_memory` | 0 | bytes of address space per simulation; 0 = its share of three quarters of the machine's memory, 2.5 to 4 GB (a run needs 1 to 2 GB) |
| `data`, `engine`, `sandbox`, `refresh_seconds`, `session_days` | | |

Environment: `SIMLAB_CONFIG`, `SIMLAB_DATA`, `SIMLAB_PORT`, `SIMLAB_PUBLIC`, `SIMLAB_PUBLIC_PORT`, `SIMLAB_PUBLIC_ORIGIN`, `SIMLAB_PARALLEL`, `SIMLAB_GIT` (path
of git), `SIMLAB_DEV=1` (accept requests of a dev server on another loopback port).

## Two listeners
Both listen on 127.0.0.1 only.
- **local** (8900): no login, whoever sits at the machine is the owner with all rights. Folders, local branches and everything
  made from them exist only here. It refuses foreign host names, other origins and requests that came through a proxy.
- **public** (8901, off by default): the only one a tunnel or reverse proxy may point at. Personal codes:
  `"open": true` lets everybody in who has the address, by name alone (`auth.enter`). Else `python -m simlab.admin invite NAME [--admin]`, `list`, `revoke NAME` (in `server/`). Runs from local sources do not exist here until the owner publishes
  one; then its results, changed numbers and script are visible, its origin is not. In the queue they are "private sim".
  A run of a GitHub version can be `private`: only its author and the owner see it (addition 10).

GitHub sources work on both: the server keeps its own mirror (`data/mirror.git`) and fetches what a pasted link needs. Titles come from
the GitHub API or `gh` when they answer; nothing depends on them.

## Safety
Script, maps and git histories come from anybody who can open a pull request, and visitors of the public listener are not all friends.
- **Files of others are data.** Nothing from a source is executed, no checkout is made, no link or submodule followed. git runs without hooks, filters,
  helpers, lazy fetches and any transport but https, and what it answers is limited (a few small objects can stand for billions of files). Maps must be BMP.
- **The box.** Engine and `work` (all parsing) run in processes of their own. Linux with bubblewrap: no network, no home, no other process, everything
  read-only except the one output folder, only a handful of environment variables. With `prlimit`: memory, file size. A log line says when the sandbox is missing.
  Windows: a job object limits memory and the number of processes and ends them with the server, but such a process can read what the account can read. **Open the public
  listener on Linux with bubblewrap**; on Windows only for people whose branches you would also run yourself, best from an account of its own.
- **Limits.** Three sources are prepared and one map is drawn at a time, two per person. Expensive requests wait for a turn (`TURNS` in `app.py`), per person and
  in total, and each listener has its own threads: visitors cannot make the owner wait. Per person from outside: 1500 requests a minute, 80 at once, 30 live connections, 120 new
  runs or sweeps an hour, 60 look-ups a minute. A source: 40,000 files, 1.5 GB, 1 GB of download.
- **What visitors can do to you.** They share the slots, so hidden runs of the owner wait their turn in the same queue. An admin from outside pauses only what is visible there;
  a pause made on the machine can only be ended on the machine.
- **Assistants (MCP).** What they read here was partly written by strangers, and may try to give them orders. So folders of this machine need a person (`mcp --folder`, `--any-folder`), only
  own runs can be cancelled, files are written into one folder under names made here, invisible characters are taken out of every answer, and each answer names the fields that hold texts of others.
- **Command line.** Such texts are printed without control characters. A server chooses neither file names nor the length of an answer (400 MB, 15 minutes).
- Codes, sessions and tokens are stored as keyed hashes (`secret.key`); a revoked person is out at once, open streams end within seconds. Files in `data/` belong to the account only.
- One more belt for a machine that is always on, against anything all limits together let through (systemd, as your user):
  `systemd-run --user --unit=simmeiou -p MemoryMax=50% -p TasksMax=2000 -p CPUWeight=20 ./run.sh`

## Saving numbers into MEIOU's src
`apply.py`. The only code that writes outside the data folder, and only for the local listener without a token.
- `home()` decides what may be written: numbers whose recorded source is a folder or local branch of this machine, in a run made by the owner, back into exactly that folder (a branch: only while its checkout is on it). Everything from
  GitHub is refused with 403 `not_local`, for the owner too, even when the files are equal to a folder here: a stranger's branch must never be one click away from somebody's working files. `savable` in a run says the same to the web app.
  Ids of folders and checkouts are never given to another place later, because runs name them.
- `plan()` reads and decides, `Saves.write()` writes. Every file gets a temporary neighbour first, all are compared with the preview once more, then renamed; if one fails, the others get their old content back. A crash is taken back at the next
  use, unless somebody has worked on one of the files since. When even taking back fails (disk full), the save is `interrupted` and `undo` finishes it later.
- Bytes in, bytes out: only the digits of a whole number are replaced, by digits, and only in `.txt` files below `src` and `constants.txt`; else nothing is written.
- Real files below `src` only: a link anywhere on the way, or a path that leaves the folder, is refused; so are write-protected files, merge conflicts and folders inside our data folder.
- `GENERATED` lists the files that scripts of MEIOU write, with their real source. A new generator there needs a line here.
- Renaming ends hard links: a build folder that shares files with `src` keeps its old content until the mod is built again.

## Data folder
`saves/` (backups of files that were written into a MEIOU folder), `simlab.sqlite` (users, runs, queue), `mirror.git`, `blobs/` + `src/<key>/` (source trees, equal files stored once), `meta/<key>/` (numbers, knobs, keys of a
tree), `static/` (map), `runs/<key>/` (results), `secret.key`. A run calculates in memory and writes about 40 MB once, at its end; progress
is never written. The same tree, numbers, iterations and seed are never calculated twice.

## Additions to docs/API.md
- Source ids: `remote:<owner>:<branch>`, `tag:<owner>:<name>`, `pr:<owner>:<n>` (`#merge`), `commit:<sha>`, `run:<id>` (the files a run used), `local:<repo>:<branch>`,
  `folder:<n>`; `<id>@<sha>` pins one. Encode them in paths. Reading something of a source that is not prepared: 409 `{code: "not_prepared"}`.
- Lists in `keys=` and `ids=` are split at commas without a blank behind them ("Exceeded Stockpile Size, Good 1" is one name).
- `/runs/:id/table`: rows of `country` are places in `countries` of /static, rows of map groups places in `groups[scope]`, of `owner` places in `countries`; `names=1` adds their ids. `iter` = none or the last iteration: the
  final state. `agg=sum|mean|plain|median|max` for groups (default per key: `agg`, `weight`, `only` in /keys, from `aggregate.py`). `seeds=1`: every seed by itself.
- `/runs/:id/index`: `iters` = iterations the tables can show, `series.<scope> = {iters, keys}` what was recorded, `ids`, `final`. Running: world values only.
- Run: also `source`, `ref`, `phase`, `cached`, `data` (false: removed to free space), `moved` (single run: the branch has newer commits), `sweep`, `visibility` (local listener).
- Ensembles: a run with `seeds` > 1 has `ensemble: true`, `seeds`, `members {total, queued, running, done, failed, cancelled}`; its jobs carry `ensemble_id` and `seed`. Its members:
  `GET /ensembles/:id {ensemble, runs}`. `band=1`: `low`/`high` per series and graph line; in tables two more blocks of columns (`X-Spread: low,high`). Checks: median value and `members` per mark. POP_Init of an ensemble: its
  most typical member. `rulers` = seed of the rolled rulers, 0 = the standard set. `GET /seeds`: standard list and seeds of committed sims.
  `GET /ingame`, `POST /ingame {sha}`: sims made in the game, read from the POP_Init files of their commits (`ingame.py`): runs with `ingame: true`, ids `sim...`, only an end state.
- `GET /compare?a=&b=&scope=&keys=&iter=`: like /table with the blocks `X-Blocks: a,b,diff,spread,signal` (signal = place in `X-Signals`), `X-Basis: paired|groups|baseline|none;n=`.
  `GET /compare/world` and `GET /compare/movers?scope=&keys=<one>&limit=&hide=noise`: JSON. The rule is at the top of `simlab/ensembles.py`.
  `GET/POST /baseline {id}`: the ensemble that measures plain dice noise for comparisons of single runs (admin).
- Queue: `POST /queue/order {run_ids}`, `POST /runs/:id/move {to: "first"|"last"|index|"front" (admin)}`, `POST /queue/pause {paused}` (admin),
  `GET or POST /queue/estimate {iters, runs}`.
- `/status` on the local listener: `git`, `eu4`, `disk {results, results_bytes, results_quota, bytes_per_run, last_run_bytes, free}`, `problems: [text]` (e.g. a failing clean-up).
- Local listener: `GET/POST /setup`, `GET /disk`, `GET /fs/list`, `POST /folders/detect`, `/repos`.
- Streams: run `state`, `progress`, `log {level, text}`; source `progress {phase, progress, error?, warning?}`; queue `queue`.

## Command line, scripts, assistants
`python -m simlab.cli` (in `server/`; `simmeiou.sh cli` and `SimMEIOU.bat cli` do the same from anywhere): see `AGENTS.md` and `docs/AGENT-RECIPES.md`. `client.py` has the two ways to talk to SimMEIOU: `Http`, and `Direct`, which runs
this server's code in the calling process without a port. Both see the same API, so a command cannot behave differently. `in-use.lock` in the data folder keeps a server and direct programs apart. `cli/commands.py` returns JSON objects,
`cli/text.py` shows them, `cli/schema.py` describes them; `mcp.py` offers a few tools over the same calls. `agents.py` holds the endpoints made for them (search, query, metric, compare), `metric.py` the formulas, `optimize.py` the search,
`openapi.py` and `guide.md` the descriptions. What only reads never starts waiting simulations of the folder.

## Modules
`serve` start, `app` HTTP, `auth`, `jobs` runs and processes, `queueing` turns and estimates (pure), `specs` run descriptions, `ensembles`, `rundata` result files, `sources`,
`links` (parsing of pasted text), `gitio`, `trees` (file store), `literals`, `plugins` (knobs, fixes, keys, graphs, checks from `tools/` and `knobs/`), `exports`, `apply` (changed numbers as patch, files or into a folder), `work` (reads untrusted
files in its own process), `static_data`, `static_map`, `pdxsource` (STATIC.md), `setup`, `admin`, `files`,
`threads` (each listener its own), `winjob` (limits on Windows), `tokens` (API tokens), `aggregate` (how provinces combine), `history` (real history and climate from `realworld/`), `client`, `cli/`, `mcp`, `agents`, `metric`,
`optimize`, `openapi`.

## Tests
`pip install -r requirements-dev.txt`, then in `server/`: `python -m pytest` (about 5 minutes; single files are quick; no network, MEIOU or EU4 needed: a small synthetic mod and a fake GitHub).
The leak test in `tests/test_security.py` walks through every route of the public listener: a new route is covered automatically, a new list needs a look there. `tests/little.py` and `toy_engine.py` are a small world with an engine whose answers can be worked out by hand; `test_apply.py` writes only into temporary folders; its comparison with the real engine runs when `engine/build` has one (or `SIMLAB_TEST_ENGINE=<file>`). `test_docs.py` checks the commands in `AGENTS.md` and the recipes.
