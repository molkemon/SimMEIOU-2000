# HTTP contract (server <-> web). Version 1

JSON unless noted. Errors: `{error: string}` + status. All under `/api`, session cookie required except `/api/login`.
Scopes: `province` (id), `country` (tag index), `world`, plus aggregates `area region superregion continent trade_node`.

| call | returns |
|---|---|
| POST /login {name, code} | sets cookie; GET /me -> {name, admin}; POST /logout |
| GET /status | {engine, queue: [...], running: [...], cores, version}; version = the file VERSION; engine = its name and version, the same number with a hash of its sources |
| GET /refs | [{ref, sha, date, author, subject, prepared: bool}] branches + recent sim commits |
| POST /refs/fetch | git fetch of the MEIOU repo (admin or rate limited) |
| GET /knobs?ref= | {groups:[{id,label,description}], knobs:[Knob]} |
| GET /literals?ref=&q=&file=&def=&limit=&offset= | {total, items:[Literal]} every number in reachable script |
| GET /source?ref=&file=&from=&to= | {lines:[string], from} (script viewer next to a literal) |
| GET /keys?ref= | [{key, code, scopes:[...], group, label?, description?}] |
| GET /code?ref= | everything the page Code shows: {systems, sets, year, build, classes, files, items, keys, calls, touch, via, checks, moved, cost, blob?}; `via`: who hands a key's name to a shared function that writes it, `cost.items[n].by`: ms a year per caller, `blob`: the folder on GitHub; rows are lists, their order stands in `web/src/lib/code.ts` (`RawCode`). Made on the first request of a version (10 s) |
| GET /code/diff?ref=&against= | {changed: [{name, kind, numbers, same, lines: [[' ', '+', '-' or '…', text]]}], new, gone, keys: {new, gone}}: what a version does differently. numbers: only numbers changed; same: it reads the same in words, then `raw` has the changed lines of the script. cut: lines left out. other: {folder: [files]} that changed and hold no functions |
| GET /code/about?ref=&name= | a key or a function in a few lines: meaning, scope, who writes, reads and calls it, formulas as text. For command line and agents |
| GET /code/explain?ref=&name=&kind=&args= | {item, args, calls, sections, about?, file, from, to, script}: one function as sentences and formulas (`server/simlab/explain.py`). about: when an event comes. What has no words stands there as raw script, nothing is left out |
| GET /static?ref= | {provinces:[{id,name,area,region,superregion,continent,trade_node,terrain,owner,culture,religion,sea,wasteland,x,y,lat,lon,km2}], countries:[{tag,name,color,capital}], groups:{...}} |
| GET /map/provinces.png?ref= | 5632x2304, province id = R*65536+G*256+B |
| POST /runs RunSpec | Run |
| GET /runs?q=&mine=&pinned= | [Run] ; GET /runs/:id ; PATCH {name,notes,pinned,tags} ; DELETE ; POST /runs/:id/cancel |
| GET /runs/:id/events | SSE: progress {iter,iters,phase,eta_s,sample:{key:value}}, state, log |
| GET /runs/:id/index | {iters:[...recorded], keys:{province:[...],country:[...],world:[...]}} |
| GET /runs/:id/series?scope=&ids=&keys= | {iters:[...], series:[{key,id,values:[...]}]} aggregates via scope=region etc. |
| GET /runs/:id/table?scope=&keys=&iter= | binary: `u32 nrows, u32 ncols`, then i32 row ids, then Float32 columns (little endian); keys in header `X-Keys` |
| GET /runs/:id/graphs | catalogue of MEIOU's own sim graphs [{id,title,page,doc}] ; GET /runs/:id/graphs/:gid -> {title, unit, x, series:[{name,color,values,style}]} |
| GET /runs/:id/checks | sanity checks [{id,label,status:ok|warn|bad,value,expected,detail}] |
| GET /runs/:id/export/popinit | zip with 00-POP_Init-0..2.txt ready for src/events |
| GET /runs/:id/export/patch | unified diff of the changed literals against the ref, constants.txt included; `/export/files`: the changed files as zip |
| GET /runs/:id/export/csv?scope=&keys= | csv |
| POST /sweeps {base: RunSpec, knob, values:[...]} | {sweep_id, runs:[...]} ; GET /sweeps/:id |

RunSpec = {name, ref, iters (1-1000), seed, patches:[patchId], overrides:[{target: knobId | literalId, op:"set"|"scale", value}], base_run?: id, notes?, record?: {province_every: n, keys?:[...]}, finalise: bool}
Run = RunSpec + {id, author, created, state: queued|running|done|failed|cancelled, iter, started, finished, seconds, error?, pinned, tags, summary:{key: value}}
Knob = {id, label, group, description, unit?, value (default at ref), min, max, step, log?: bool, targets:[literalId], impact?: 1-5, edits: number (times changed in git history), history:[{sha,date,author,from,to}], affects:[text], available: bool}
Literal = {id, file, line, def (scripted effect/event), stmt (short text), value, key?, used_by: n, of (class of people the call is about, or '')}
Patch = {id, title, description, default: bool} at GET /patches?ref=
Literal ids are stable across refs where possible: `<file>#<def>#<statement path>#<ordinal>`.

# Contract addition 1: sources (user requirement, supersedes "ref" as a bare branch name)

Wherever this document says `ref`, it is a **source id** (string) returned by the sources API. A user picks the source
in the UI: any local MEIOU src folder (including uncommitted edits), any local git branch, any remote git branch, or a
pasted link (pull request, single commit, branch, tag, compare).

| call | returns |
|---|---|
| GET /sources?q=&kind= | {items:[Source], repos:[{id,label,kind:local|remote,url?}], folders:[{id,label,path?}]} : branches of all repos (newest first), recent sim commits, registered folders, recently used |
| POST /sources/resolve {input} | Source, or 422 {error, hint}. `input` = free text, see below |
| POST /sources/:id/prepare | starts extraction + parsing; SSE GET /sources/:id/events: {phase, progress, error?} |
| POST /sources/refresh {repo?} | git fetch (rate limited) |
| POST /folders {path,label} , DELETE /folders/:id | register a local folder: ADMIN ONLY |
| GET /sources/:id/diff?against= | {files:[...], literals:[{id,from,to}], script_changes: bool}: what differs between two sources |

Source = {id, kind: folder|local_branch|remote_branch|commit|pr|tag, label, repo, sha?, base_sha?, dirty?: bool,
snapshot?: hash, date, author, subject, url?, pr?: {number,title,state,base,head}, prepared: bool, warnings:[...]}

- `resolve` accepts: `https://github.com/<owner>/<repo>/pull/N` (also /files, /commits, /commits/<sha>, `#N`,
  `owner/repo#N`), `/commit/<sha>` , `/tree/<branch or path>`, `/compare/a...b` (uses b, base a), `/releases/tag/x`,
  bare or short sha, branch name, `fork:branch`, and (admin) an absolute folder path.
- PR: simulate the PR head by default; offer "merged into its base" (GitHub `refs/pull/N/merge`) as an option
  (`#merge` suffix of the id) and one-click "PR vs its base" that queues both runs and opens Compare.
- Commit: the tree at that commit; one click "before vs after" (commit vs first parent).
- A branch id is resolved to a sha when a run is queued; the run stores the sha and shows "branch moved since".
- Folder: src folder, or a parent that contains `MEIOUandTaxes1/src`. Snapshotted (content hash, copy or hard-link-free
  reflink) when a run is queued, so edits during a run cannot mix. Same snapshot hash = same cache.
- Git access: our OWN bare mirror `data/mirror.git` (blobless is fine) for GitHub; user checkouts are only read
  (`git -C <repo> for-each-ref`, `archive`), never fetched into or checked out. The one thing that is ever written into them are the numbers of *Save to src* (additions 8 and 9).
- Security (tunnel): only hosts github.com; only repositories named MEIOUandTaxes in the official repo's fork network;
  parsed strictly into owner/repo/number/sha and never passed as options (`--end-of-options`, no ext/file protocols:
  GIT_ALLOW_PROTOCOL=https). Folder paths are shown and accepted only for admins; other users see registered folders by
  label. Symlinks that leave the folder are not followed. Source size limits. Script is data for our engine; nothing from a
  source (python generators etc.) is ever executed.
- UI: one source picker component used everywhere (run builder, compare, knob browser): a single box to type/paste
  anything, tabs Folders / Local branches / Remote branches / Pull requests / Recent, badges for kind, sha, date,
  author, dirty; shows preparation progress and which knobs do not exist in this source.

# Contract addition 2: local sources only on the machine itself (supersedes the admin/folder rules of addition 1)

"Local" always means the machine Sim Lab runs on. Nobody uploads anything. Every dev who installs Sim Lab at home gets
his own local folders and branches there.

- The server opens TWO loopback listeners: **local** (default 127.0.0.1:8900) and, only when enabled, **public**
  (default 127.0.0.1:8901), the only one cloudflared may point at. Local or public is decided by the LISTENER a request
  arrived on, never by peer address or headers (cloudflared also connects from 127.0.0.1).
- Local listener: no login, user = the owner (name from config), full rights. Accept only Host localhost / 127.0.0.1 /
  [::1] with that port (DNS rebinding) and same-origin writes. As defence in depth reject requests that carry Cf-* or
  X-Forwarded-* headers with 421 (tunnel pointed at the wrong port).
- Public listener: login with a personal code, or by name alone while `open` is set (`GET /login` -> `{open}`; `POST /login {name}`). Local folders and local branches do not exist there, for admins too: not listed,
  not resolvable, not counted, same 404/422 as any unknown source, no labels, no paths, no hints.
- Runs from a local source are `visibility: "local"`: runs, sweeps, tables, source snippets, diffs, exports, SSE, queue
  entries and search results are hidden on the public listener (the queue only shows "busy"). The owner can publish a
  single run (PATCH {visibility:"shared"} on the local listener; the UI says what becomes visible: results, changed
  numbers and source snippets). Cache hits must not leak: a public user queueing an identical public tree gets a normal
  run of his own.
- GET /me -> {name, admin, local: bool, features:{local_sources: bool, publish: bool}}. The web app shows the Folders and
  Local branches tabs, folder management and publish controls only when `local_sources` is true, and otherwise does not
  mention that they exist.
- Endpoints for the local listener only: GET/POST/DELETE /folders, GET/POST/DELETE /repos (register a local git checkout),
  POST /folders/detect (looks in usual places for MEIOU checkouts), GET /fs/list?path= (folder browser, directories only).

## Installing it at home
Other devs clone the repo and run it themselves, most of them on WINDOWS (some Linux). So: no hard-coded paths, users or
ports; first start asks for or detects the EU4 folder and MEIOU checkouts and writes config.local.json; without a local
checkout everything still works from GitHub (each dev's own git credentials). Python >= 3.11, pathlib, no POSIX-only calls
without a fallback (nice, reflink, fcntl, signals, SSE over proactor loop). One start command per platform
(run.sh / run.bat). web/dist and the engine binary are provided as build artefacts so that devs need neither node nor a compiler.

# Contract addition 3: GitHub sources always work for everyone

Remote branches, pull requests (head and merged), single commits, tags and compare links are first-class for EVERY user:
visitors, the owner, and home installs. Only local folders and local branches are restricted.
- Same list, same resolver, same one-click comparisons on both listeners. Never requires the visitor's own GitHub account
  or a checkout: the server's own mirror does the fetching. Pasting a link to something newer than the mirror fetches
  exactly that ref/sha on demand (coalesced, with a timeout), so a fresh push or PR works at once.
- Do not hide a remote branch because a local branch with the same name or sha exists; the public side shows it as remote.
- Prefer plain git (ls-remote, fetch refs/pull/N/head and /merge) over the GitHub API; use the API only for PR titles and
  states, and keep working without them (rate limits, no token). Unreachable GitHub: already fetched sources stay usable,
  with a clear "could not refresh" note.
- Closed, merged and force-pushed PRs, deleted branches with a known sha, and commits from forks work as long as GitHub
  still serves the sha.

# Contract addition 4: name, address, shared queue

- Product name everywhere a human reads it: **SimMEIOU 2000** (title, header, login, README, export file headers).
  Internal package/folder names may stay `simlab`. The public address is host configuration (`public_origin` in
  config.local.json, never in the repo; Secure cookies and Origin check follow it).

## Queue (visible to every logged-in user, on every page)
- GET /queue and SSE /queue/events: {slots, running:[Job], waiting:[Job], totals:{running, waiting, eta_all_done_s},
  you:{running, waiting, next_start_s}}. Job = {run_id?, name?, author?, mine, source_label?, iters, iter, pos,
  state, eta_start_s, eta_done_s, eta_quality: measured|estimated|unknown, sweep_id?}.
- Runs from local sources (addition 2) count in slots, positions, totals and ETAs so the numbers are honest, but on the
  public listener they appear only as an anonymous "private sim" without name, author, source or id.
- Order: fair share between people, not plain first come first served. Round robin over users with waiting jobs; inside
  one user oldest first. A sweep counts as ONE turn per job, so 20 sweep runs never block someone's single run. A
  user's limit applies to parallel runs only while others wait; an idle machine may be used fully. No starvation.
- The owner of a job can cancel it and reorder his own waiting jobs; an admin can pause the queue, move and cancel any.
- Identical request already queued or running: attach to it instead of computing twice (respecting visibility).
- ETA: running jobs from their own measured iteration speed (smoothed; phases before and after the loop included),
  waiting jobs by simulating the scheduler over all slots with per-iteration speeds learned from finished runs (by number of
  parallel jobs, since more parallel sims are slower each). Say "unknown" until there is data; never a made-up number.
- Survives a server restart: waiting jobs keep their order, interrupted ones are requeued at the front of their owner's.
- UI: compact always-visible indicator ("2 running, 5 waiting, yours starts in about 6 min"), opening a queue drawer with
  progress bars, positions, ETAs and cancel/reorder for one's own. Before queueing, the run builder shows the expected
  start and finish. Optional browser notification when one's run is done.

# Contract addition 5: ensembles (dice are not balance)

Measured on committed sims: two sims of the same script agree in only ~45 % of province values, median difference per key ~5 %,
world totals 0.1-2 % (docs/recon/F-ground-truth.md). One run is one sample, so a small effect must not be shown as a result.
- RunSpec gets `seeds`: n (1-16, default 1) or an explicit list. `seeds > 1` = an **ensemble**: one entry in lists and URLs, n queue jobs
  (one fair-share turn each, like sweeps). Members: GET /ensembles/:id {runs:[...]}. Everything that reads a run also accepts an ensemble id and returns
  the median; `&band=1` adds low/high (min/max below 8 members, else 10/90 %), `X-Spread` columns in /table.
- Common random numbers: comparisons use the SAME seed list and the same rolled rulers on both sides by default. That reduces but
  does not remove noise, because one changed decision shifts later draws. Rolled rulers are an input (default set fixed, option to re-roll).
- Compare: every difference gets `signal`: clear | weak | noise | unknown, from the paired per-seed differences against their spread (documented
  formula, no invented certainty; unknown with 1 seed per side). Movers, tables and the difference map can hide or fade what is noise.
- Noise floor: once available, per key and scope from a stored baseline ensemble of the reference source; used as the fallback when a
  comparison has one run per side ("smaller than normal run-to-run variation").
- UI: run builder choice Quick look (1 seed) / Solid (4) / Thorough (8) with the resulting queue time; charts draw median + band.
  Sweeps may combine values x seeds; show the job count before queueing.
- seed = 32-bit integer as recovered by tools/find_seed.py (below 2^30). The seeds of committed sims are offered as presets ("same dice as the sim of 23 Dec").

# Contract addition 6: driving it from agents and scripts

Everything the web app can do must be possible without a browser, with stable, compact, documented output.
- **CLI** `simmeiou` (`python -m simlab.cli`; also `simmeiou.sh cli ...` / `SimMEIOU.bat cli ...`): `sources resolve|list|diff`, `knobs list|show`,
  `literals search`, `run` (source, iters, seeds, `--set knob=value`, `--scale`, `--patch`, `--wait`), `status`, `show`, `query` (keys x scope x iteration, filters, top N),
  `compare`, `checks`, `graphs`, `history` (addition 7), `sweep`, `optimize` (simple search over a few knobs against a stated target, with a run budget), `export popinit|patch|csv`, `queue`.
  Works in two modes with the same commands and output: `--direct` (runs the engine in-process of the CLI, no server) and against a server (`--server URL`, default: the
  running local one). `--json` on everything (schema documented), human tables otherwise, exit codes that mean something, `--help` with examples, no prompts, progress on stderr.
- **HTTP for agents**: personal API tokens (`Authorization: Bearer`), created and revoked by a user for himself (web app and CLI), stored hashed, shown once,
  optional expiry, scopes `read` / `run`; same visibility and queue rules as their owner; never admin rights, never local sources on the public listener.
  Bearer requests need no Origin; cookies are ignored when a token is sent. `GET /api/openapi.json` + `GET /api/guide.md` (short how-to written for an LLM).
  Answers stay small by default: limits, `top`, `fields`, summaries, always saying what was cut and how to get more. Long waits: `?wait=seconds` on runs instead of busy polling.
- **MCP server** (`simmeiou mcp`, stdio, standard library or one small dependency) with a handful of well described tools (find source, list/search knobs, run and wait, query, compare,
  checks, compare with history, export), working in both modes.
- `AGENTS.md` starts with "use it" (5 commands that work after a clone), then "change it". `docs/AGENT-RECIPES.md`: tuning loops, e.g. "why did grain prices rise in France
  between these two commits", "find the peasant food need that keeps nomads at neutral growth", always with several seeds and the noise rules of addition 5.
- Every number that comes from the mock engine is marked `"mock": true` in every output, and the CLI says so.

## As built (the full list with parameters and answers: `GET /openapi.json`, checked against the routes by a test)
| call | returns |
|---|---|
| GET /tokens | [{id, name, scopes: ["read"] or ["read","run"], created, last_used, expires (null = until revoked), expired}] of the user himself |
| POST /tokens {name, scopes, expires_days} | the same plus `token`, shown only here. At most 20 per person |
| DELETE /tokens/:id | {ok} |
| GET /runs/:id?wait=s, POST /sources/:id/prepare?wait=s | answer when it has ended, or after that many seconds (up to 60) |
| any JSON answer `?fields=a,b.c` | only these fields (of the objects in a list, or in `items`) |
| GET /search?ref=&q=&kinds=knobs,keys,numbers&group=&limit= | {knobs, keys, numbers: {total, items, note?}}, without q the groups of knobs |
| GET /knob?ref=&id= | one knob with history and script lines |
| GET /runs/:id/query?scope=&keys=&in=&ids=&where=&sort=&top=&iter=&points=&band=&agg= | rows with names, cut to `top`, `totals` of all rows, `cut` says what is missing |
| GET /runs/:id/metric?expr= | {value, mean, spread, members: [{seed, value}]}; formulas: `server/simlab/metric.py` |
| GET /compare/query?a=&b=&scope=&keys=&in=&top=&hide=noise or none | {basis, n, differs (what was set differently), counts per signal, items} or per key {whole, counts, items, caution?} |
| GET /compare/metric?a=&b=&expr= | one number on both sides with signal |
| GET /openapi.json, GET /guide.md | description, how-to for language models; on the public listener without what is local |

- Token: `smt_...`, only a keyed hash is stored. A request with `Authorization: Bearer` counts as its owner without admin rights; cookies are ignored, no Origin is needed (a foreign one is still refused). A token cannot
  make, see or revoke tokens, publish a run or change the setup; what it may write is a list in `server/simlab/tokens.py`, everything else is closed. On the local listener only tokens of the machine's owner work, and only one with the scope
  `run` that was made there may register a folder. 300 requests a minute; 30 wrong tokens per address in 10 minutes. A new personal code or a revoked person ends all tokens of that person.
- `/me`: `features.tokens`, `features.history` (false: the parts of the web app that need them are not asked for), and `token` when one was sent.
- Made-up numbers: header `X-Mock: true`, `"mock": true` in every JSON object made of them, `MOCK` in the names of downloads, `engine` and `mock` in every run.
- **How provinces combine**: `/keys` has `agg` (sum, mean, none), `weight` (the key a mean is weighted by) and `only` (provinces count only where this key is at least 1) for every key. `/table`, `/series`, CSV, comparisons, queries and formulas all follow
  it (`server/simlab/aggregate.py`); `X-Agg` and `agg` in the answer say what was done. `agg=sum|mean|plain|median|max` overrides it (plain = every province counts the same; median and max of the provinces with a value).
- **Several seeds**: every seed is worked out completely by itself, provinces combined and formulas applied, and the median over the seeds comes last, everywhere: tables, courses, CSV, queries, formulas, comparisons, real history and the web app. `diff` is the
  difference of the two medians, so A, B and B - A fit together. `/table?seeds=1` gives one block of columns per seed (`X-Seeds`), `/series?seeds=1` adds `seeds: [[...], ...]` to every line: for formulas of one's own.
- **More groups of provinces** for `/table`, `/series`, CSV and `/compare`: `scope=owner` (the provinces each country has at the start; `country` stays the values of the countries themselves) and `scope=everything` (one row, id `world`). Row numbers of groups are
  places in `groups[scope]` of /static, for `owner` in `countries`; `/table?names=1` puts the ids of the rows behind the numbers as a JSON list (`X-Names` = its length in bytes), which holds for any version.
- **No values**: a key that exists but has no value anywhere at the end is named in `no_values` and `note` of `/runs/:id/query`, in `note` of /metric and of its part in /compare/query. `differs` of a comparison counts the default fixes as the same, whether a run named them or not.
- `/status` `base_ref`: the source a new run starts from (`base_branch` of the settings).
- `GET /queue` `you.allowance`: {core_hours, used, left, state: free, others first, used up} of the last 24 hours; null for the person at the machine.
- `POST /folders/detect`: each item has `ticked`: whether the setup page should suggest it. Nothing found on the machine becomes a source before its owner says so.
  `GET /setup` `done` stays false until they were looked at once (`POST /setup {seen: true}`) or one was added.
- `GET /history/metrics`, `/history/sources`, `/history/observations?metric=&place=&from=&to=&confidence=&limit=&offset=`: {items}. `GET /runs/:id/history?metric=&scope=&compared=1&limit=`: {rows, summary}, `&by=place`: {places} = the joint
  finding of all sources per place, strongest first. Rules and verdicts: `realworld/compare.py`; the server only hands over the run (`history.py`). Not built: `POST /history/save`, and a comparison of MEIOU's own population tables (compare.py can do both).
- `RunSpec.climate` = id of a scenario of `GET /history/climate?ref=` ({items: [ClimateScenario]}), applied before the user's own overrides.

# Contract addition 7: real history


- Folder `realworld/`: `metrics.json`, `sources.json`, `data/*.csv`, `climate/*.json`, `README.md` (method, limits). One row = one observation:
  `id, metric, place_type (province|group|area|region|country|world), place (ids/names as in /static), place_label, year, year_to, low, best, high, unit, source, locator, method
  (count|record|reconstruction|estimate|model), confidence (A-D), basis, note`. Ranges are honest: scholarship disagrees, keep several sources for the same place side by side.
- A metric defines how it maps to the sim: expression over keys and scope, unit conversion, and comparability: `direct` (people, urban share, temperature), `relative` (ratios only: price relations, wage in
  grain, wealth relations between regions; MEIOU money has no exchange rate to history), `context` (shown, never scored).
- Year matters: the start sim stands for 31 Dec 1356, a few years after the Black Death. It is scored only against observations valid for then (defaults to 1340-1380, plague-aware, weighted). Other years are compared with
  MEIOU's own per-province population tables (rural/urban for several years in history/provinces) and, on the local listener, with save games of a campaign at that date.
- GET /history/metrics | /history/observations?metric=&place=&from=&to= | /history/sources | /runs/:id/history?metric=&scope= -> per observation {sim, low, best, high, ratio, verdict: inside|near|low|high|not_comparable, weight}
  and a summary per metric/region with coverage. POST /history/save (local only) registers a save file as a data set.
- **Little Ice Age**: `climate/` holds temperature (and, where evidence allows, rainfall/growing season) anomalies by region and period relative to the baseline of MEIOU's climate maps, with sources and uncertainty. They are offered as
  climate scenarios in the run builder (as the script stands | 1356 | Spoerer Minimum | Maunder Minimum / coldest decades | modern), applied as overrides of the per-province climate literals, default = as the script stands.
- UI: History view (map of sim/real, scatter with error bars, table, time lines with several sources, filter by confidence), history overlay in charts and province inspector, citation on every value, clear
  "not comparable" states. Never one flattering total score without coverage and uncertainty.

# Contract addition 8: save changed numbers into MEIOU's src

One click from "I like these numbers" to the files where they are used.
- **Where**: (what may be saved, and where to, is decided by addition 9.) Only on the machine itself (local listener, CLI, never on the public listener, never with a token): writes into the working files of the
  registered local MEIOU folder or checkout the numbers came from. We never commit, stage, switch branches, stash or push; the person reviews with git as usual. Everybody else (visitors) gets the
  same result as a patch or as a zip of the changed files.
- **What**: exactly the changed literals of a run or of the run builder's current draft: overrides, source patches (tick boxes), climate scenarios. Scale operations are written as the resulting number with the
  script's three decimals; the preview shows where rounding changes the value. Nothing else in a file changes: encoding (latin-1 / UTF-8 BOM), CRLF/LF, tabs, comments and final newline stay byte for byte.
- **`constants.txt`**: numbers tagged `NAME~value` have a second home there. Both places are written together (all places carrying the tag), or the next run of constants.py would revert the change. If the script
  and constants.txt disagree already (Growth_PointNeutralFill), show it and ask. The patch export gets the same rule.
- **Generated files**: numbers in files that a MEIOU generator writes (00-Province_Setup.txt from provsize.py, SYS-Rights* from the csv files, ...) are marked "will be overwritten by <script>" with the real source named; they are
  written only after an extra tick.
- **Flow**: POST /apply/preview {run|draft} -> {files:[{path, diff, literals:[{id, line, from, to, note}]}], conflicts, warnings, token}. The folder may have been edited since the run: every literal is located again in
  it by its locator and its old value must match; otherwise it is a conflict (shown with both values; the person picks ours / theirs / skip), never a guess. POST /apply {token, choices} writes atomically
  (temp file + rename, all or nothing, refuses if a file changed since the preview) and keeps a backup in our data folder. POST /apply/undo {id} restores if the files are still as we left them.
- After saving: show the files, the `git diff --stat` like summary, what the game still needs (rebuild with apply_scripts, a new sim: the POP_Init files are old now) and offer "simulate this folder now" to confirm the same result.
- **UI**: "Save to src" next to export in Check & export, in the tray of changed numbers in Build, and in Compare ("take B's numbers"). CLI: `sm apply RUN [--dry-run]`, `sm apply --set ... --to FOLDER`. MCP: preview only; writing
  needs a person or an explicit start flag.

## As built
| call | returns |
|---|---|
| POST /changes {run or draft, patches?, climate?, choices?} | everybody: {files, numbers, already, open, conflicts, warnings, parts}. What the numbers do to the files of their own version |
| POST /changes/patch, /changes/files | the same as `git apply` patch or zip; GET /runs/:id/export/patch and /export/files for a run |
| POST /apply/start | this machine only: {run} shows what the start state of the run would replace in its folder, {token} writes events/00-POP_Init-*.txt with a backup (undo as above; the two newest are kept). 409 when keys.txt of the folder is another one |
| GET, POST /saves; POST /saves/upload | this machine only: list of saved games, each with its `install`, and `installs` (Windows version first); {path} or {newest: "auto" or "any"} (of the first install that has one) opens one as a run `save...` (visibility local, `save` = date, player, country, file); upload takes the file itself. The 12 newest stay |
| GET /runs/:id/politics | of a saved game: owners, cultures and religions now, and every change with its day |
| GET /apply | this machine only: {saves: the last 20 with `can_undo`} |
| POST /apply/preview {...} | as /changes, against the folder the numbers came from as it is now, plus {token (1 hour), folder, differs: {total, files} = other files that differ from the run's version}. `folder` may be sent (`folder:<n>`, `repo:<id>`, path): another one than that is refused |
| POST /apply {token, choices?} | {id, folder, files, numbers, summary, warnings, next, simulate: a RunSpec that confirms the result}. 409 with `code`: `stale` (a file changed since the preview) or `open` (conflicts without a choice) |
| POST /apply/undo {id} | the save; 409 when a file is not as it was left. Also finishes a save whose `state` is `interrupted` (it could be neither completed nor taken back, for example on a full disk) |

- `draft` = a RunSpec. `patches` and `climate: false` leave out fixes or the climate scenario of the run.
- **Conflicts** {id, kind, text, options: [{id, label}], choice}. `choices` = {conflict id: option}, or {kind: option} for all of a kind (not for places). Kinds: `value` (ours, theirs, scaled = the run's factor on the folder's
  value), `moved` (at:<n>, skip), `missing` (skip), `constant_differs` (both, script, skip), `constant_partial` (all, script, skip), `constant_values` (all:<value>, script, skip), `generated` (write, skip). Downloads need no answers:
  they do exactly what the run did and write constants.txt too.
- **Found again**: same definition, same statement without its numbers, same blocks around it. With equal statements the numbers beside it must agree as well, else it is `moved` and a person picks the place.
- **constants.txt**: the rule of MEIOU's `constants.py` itself decides which numbers carry a tag. All places of a constant get the same text. Disagreements about other constants are only a warning. A download sees only the files of a prepared
  version (common, events, decisions, history, map, localisation), a folder is searched completely.
- **Very many numbers**: a file with more than 400 has a `summary` (how far each key moves) and shows the first 8.
- **Tokens** can use /changes, never /apply. `/me` `features.save` exists on the local listener only; on the public one every /apply address answers like one that does not exist.
- `simulate` leaves out what was saved: a fix or a climate shift applied to saved numbers would move them a second time.
- Backups: `data/saves/<id>`, the last 100. A save that a crash cut off is taken back at the next use, unless a file was edited since: then it stays as it is and shows as `interrupted`.

# Contract addition 9: only local work can be saved into src (user decision, supersedes the wider rule of addition 8)

"Save to src" exists only when ALL of this is true, checked on the server for preview and for writing, in web app, CLI and MCP alike:
1. the request comes over the local listener (or the CLI / MCP on the machine itself, with their existing switches);
2. the numbers belong to a **local source** of this machine: a registered local folder or a local branch of a registered local checkout. Runs and drafts from GitHub (remote branch, PR, commit, tag, compare link)
   can not be saved into a folder, not even by the owner: they offer the patch and the changed files as a download, and `git apply` stays a deliberate step of a person;
3. the run was made by the owner on this machine, not by a visitor and not with a visitor's token, even if its source tree happens to be identical to a local one (decide by the recorded source kind and author, never by tree hash);
4. the target is the folder (or the checkout of the local branch) the numbers came from. No free choice of another target.
Refusals say why in one sentence and point to the download. Compare "Take B's numbers" follows the same rule for B.

## As built (addition 9)
- The rule is `home()` in `server/simlab/apply.py`, asked for the preview and again for writing. It looks only at the source and the author recorded with the run (a draft: at its `ref`, author = who asks). Refusals: 403, `code: "not_local"`,
  one sentence why, and the way to the download as hint. /changes, patch and files stay open for everything.
- Refused too: a single commit, even one that only a checkout here has; a folder or checkout that is no source any more; a branch whose checkout is on another branch now. An id of a folder or checkout is never given to another place
  later, and the same place gets its old id back.
- A run on the local listener has `savable`: own work on a folder or local branch. The web app shows "Save to src" only with it (a draft: when its `ref` is `folder:` or `local:`), else "Download changes". CLI: exit code 5. MCP: `preview_save {run}` and `save {run, choices}`.

# Contract addition 10: runs only for me

Runs of versions from GitHub are visible to everybody with access, with name and notes. `visibility` of a run says who sees it:

| | on the public listener | on the machine itself |
|---|---|---|
| `shared` | everybody who can log in | the owner |
| `private` | its author, and the owner when logged in there | the owner |
| `local` | nobody. Made from a folder or local branch, until published | the owner |

- `POST /runs` and the `base` of `POST /sweeps` take `visibility: "private" | "shared"` (on the machine itself also `"local"`). Without it: `shared`, or `private` for the owner when `private_runs` is set (`config.local.json`, `POST /setup {private_runs}`; `/me`
  `private_runs` says what holds for the person who asks).
- `PATCH /runs/:id {visibility}`: only the author, on both listeners. The owner may hide a shared run of a visitor, but never show a private one. All seeds of an ensemble are switched together, single ones not.
- What comes from a folder or local branch stays `local` whatever is asked for, until it is published on the machine itself; `private` takes it back.
- For everybody else a private run does not exist: the same 404 as for a made-up id in every call that takes a run, a sweep, an ensemble or `run:<id>`, no trace in lists, searches and `base_run`; open event streams end. In the queue it is an anonymous "private sim", as
  local ones are. Its result has a key of its own, so an equal run of somebody else is calculated again instead of ending at once. An admin from outside is not the owner and sees none of it.
- `visibility` is part of a run only for its author and the owner. A token may hide a run, not show it.
- The rule is `Side.sees` in `server/simlab/auth.py`, asked by `Jobs.visible`; the leak test (`test_security.py`) walks through every route with private runs of the owner and of another visitor.

# Contract addition 11: from a result to its cause
- `GET /sources/:id/diff`: the scripts are aligned line by line before numbers are compared, so an inserted block does not make what follows look changed. Every entry of `literals` also has `key` (the key or argument the number belongs to), `file`, `line`, `def`, `stmt`.
  `from: null` = new in this source, `to: null` = gone. Changed numbers come first, in the order of the script.
- `Number` (`GET /literals`): `key` names the number itself, also where a line holds many; `at` = where in `stmt` it stands. `?id=` (several times for several) gives just these.
- A commit that holds only the result of a sim (`00-POP_Init-*`) has the same script as its parent. Its `base_sha` is therefore the sim before it, with `base_label` and `commits` (how many lie between). A comparison `a...b` has `base_label` and `commits` too.
- `Check.early`: the run is shorter than 300 iterations and still moves (savings or prices), so ranges taken from settled sims say nothing yet. Checks that are rules of the script never have it. `Check.log` = the values of the log behind a check,
  `Check.where` = {key, filter}: the provinces that count.
- `GET /history/places?ref=`: {items: [{id, label, names, kind, provinces}]}, the places of the collection on the map of a version.
- `/me` `public_address`, on the machine itself while the public listener is open: the address under which others open this server.
- `RunSpec.record.also`: keys to record beside the usual ones (`record.keys` replaces them). Stored as `record.keys`.
