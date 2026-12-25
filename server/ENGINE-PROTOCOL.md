# Engine process contract (server <-> simulation engine), format 1

The engine is one executable. The server starts one process per run, at low priority, with nothing but this contract.
`server/mock_engine.py` implements it with made-up movement around the committed start state.

## Commands
| command | does |
|---|---|
| `engine version` | prints one JSON line `{"engine": "simlab-engine", "version": "0.1.0+1a2b3c4d", "params": true, "start_state": false}`: the number of the file VERSION, then a hash of the engine's sources. `version` must change whenever results can change: it is part of the result cache key. `params: false` = no `params` command. `start_state: true` = it wants the committed `events/00-POP_Init-*.txt` in `src`; otherwise those 130 MB are left out of the trees |
| `engine params --src DIR --out FILE` | writes the numeric literals of the reachable script, one JSON object per line |
| `engine run --job FILE` | runs one simulation |

Exit code 0 = success. Anything else = failure; the last `error` line (or the end of stderr) is shown to the user.
The source folder is read-only and not trusted: any syntax error, cycle, absurd size or missing file must end in an
error message, never in a crash or an endless loop. Never execute or open anything a script names outside `src` (and `eu4`).

### Literal (line of the params file)
`{"id", "file", "def", "line", "col", "pos", "text", "stmt", "key"?, "used_by"}`
- `id`: any string that stays the same across versions of the mod where possible, no control characters, at most 400
  characters. Suggested: `<file>#<definition>#<statement path>#<ordinal>`. The server never takes it apart.
- `file` relative to `src`, with `/`. `line`, `col` from 1. `pos` = byte offset in the file, `text` = the number exactly as written.
  The server replaces `text` at `pos` to make the patch export and refuses the export when it is not there.
- `stmt` short text of the statement, `key` the MEIOU key it works on, `used_by` how often the definition is used.

## job.json
```json
{"format": 1, "src": "/abs/data/src/<key>", "eu4": "/abs/Europa Universalis IV or null", "out": "/abs/data/runs/<key>.part",
 "iters": 350, "seed": 1, "rulers": 0, "finalise": true,
 "overrides": [{"id": "<literal id>", "file": "...", "line": 12, "col": 40, "pos": 812, "text": "0.5", "value": "0.35"}],
 "record": {"province_every": 10, "keys": ["Class_Total", "..."]}}
```
- `overrides`: already resolved (knobs, fixes and factors are plain numbers here), at most one per literal. `value` is decimal text;
  treat it as if it stood in the script instead of `text`. An unknown id is an error.
- `seed` (0 to 2^30 - 1): base seed of the script's dice, as recovered by `tools/find_seed.py`. `rulers`: seed of the ruler skills the
  game rolls before the script runs; 0 = the fixed default set. The same rulers with other dice, and the other way round, must be possible.
- `rolls` (optional): path of a JSON file with the inputs a real game had (rulers, personalities, average autonomy ...; `tools/infer_inputs.py`
  recovers them for a committed simulation). Laid over the default set and over `rulers`.
- `state` (optional): path of a state file to go on from instead of the first day (a game saved by EU4, `tools/save_state.py`; needs the `rolls` of the same save).
  `iters` then counts from the start of that game: 16 with a save after 6 iterations runs 10.
- `record.province_every`: write the recorded province and country keys every n iterations (and after the last); 0 = never.
  Keys that do not exist in this version are skipped. The world series has every iteration.
- Same job + same engine version = same output, byte for byte.

## stdout: one JSON object per line, UTF-8, flushed
| line | when |
|---|---|
| `{"t":"start","iters":350,"world":["Total Wealth", "..."]}` | script compiled; `world` = names of the world values |
| `{"t":"phase","phase":"startup"}` | `parse`, `compile`, `startup`, `iterate`, `finalise`, `write` |
| `{"t":"progress","iter":12,"iters":350,"sample":{"Total Wealth":51234.5},"world":[51234.5, 0]}` | after each iteration; `sample` = up to 12 values for the progress line, `world` = all of them in the order of `start` (feeds the live graphs; the server keeps them in memory) |
| `{"t":"log","level":"info","msg":"..."}` | rarely: at most a few hundred lines (`info`, `warn`, `error`) |
| `{"t":"error","msg":"..."}` | before a failing exit |
| `{"t":"done"}` | output complete |

Lines over 128 KiB and unknown `t` are ignored. stderr goes to `log.txt` (only its last 200 KB are kept).
stdin is empty. Working memory is RAM: **nothing is written to disk before the run is finished** (no temporary files, no
per-iteration files, no checkpoints). The server stops a run with SIGTERM, then SIGKILL (Windows: TerminateProcess); nothing has to be saved. If
stdout breaks (write error), the server is gone: exit.

## Output folder
Three files, written once, after the last step. `out` exists and is empty apart from `job.json` and `log.txt`; the engine makes a missing folder, and
checks before it starts that it can write there.

`index.json`:
```json
{"format": 1, "engine": "simlab-engine 1.4.0", "iters": 350,
 "ids": {"province": [1, 2, 3], "country": ["SWE", "DAN"]},
 "final":  {"province": {"keys": ["Class_Total"], "cols": [[0, 5120, "i32z"]]},
            "country":  {"keys": ["..."], "cols": [["..."]]}},
 "series": {"world":    {"keys": ["Total Wealth"], "iters": [1, 2, 3], "cols": [[5120, 900, "f64z"]]},
            "province": {"keys": ["Class_Total"], "iters": [10, 20], "cols": [[6020, 9000, "f32z"]]},
            "country":  {"keys": ["..."], "iters": [10, 20], "cols": [["..."]]}},
 "summary": {"Total Wealth": 51234.5},
 "warnings": [{"kind": "endless_loop", "def": "Some_Effect", "file": "common/scripted_effects/X.txt", "line": 12, "iter": 3, "count": 350},
              {"kind": "skipped", "def": "on_new_monarch", "file": "common/on_actions/00.txt", "line": 40, "iter": 0, "count": 94, "what": "has_foo = yes  (unknown trigger)"}]}
```
`warnings` (always there, usually empty): things a person must see although the run went on. `endless_loop`: a `while` that was cut off after 100,000
passes, as the game does (the game does not say which one); `skipped`: a statement the engine does not know, in
script beside the simulation (reactions to a new ruler or overlord); it was left out (`what`) and the run went on, while an unknown statement in the simulation itself
ends the run. `iter` = iteration of the first time (0 = before the first, iters + 1 = Finalise), `count` =
how often in the run. The same goes to stdout as `log` lines of level `warn`, at the first time and once more with the count at the end.
`data.bin`: columns one behind the other, no header. `cols[n]` = `[offset, length in bytes, type]` of `keys[n]`:
- type `i32`, `i64` = thousandths (EU4's fixed point), smallest value of the type = "not set"; `f32`, `f64` = the value, NaN = "not set".
  Little endian. With a `z` behind it: one zlib stream (level 1 is enough). Use `i32` wherever a column fits.
- `final`: one number per row of `ids`. ALL variables of the scope that are set anywhere, by key name (keys.txt); a plain script
  variable that is no key (e.g. `export`) by its own name. Leave out columns that are 0 or unset everywhere.
  Provinces also have `local_autonomy` in percent, 0 where nobody owns the land: no variable but the figure of the game, as a script reads it. It can be recorded like a key.
- `series` of province and country: `[frame][row]`, frame n = `iters[n]`; of world: `[frame]`. So one key over time is one read.
- World keys: the names MEIOU's own script logs each iteration in `POP_Census.109` (`knobs/logged.json`), spelled the same; the graphs
  and checks are built on them. Further names are welcome.
- Order of `ids`: the order `saveparse4.py` writes (popinit.export_order), so that POP_Init files come out in it.

`state.json.z` (zlib): flags and modifiers after the last step; what the POP_Init export needs besides `final`:
```json
{"province": {"1": {"flags": ["Building_AgricultureHas"], "modifiers": [["_ppm", "some_modifier"]]}}, "country": {"SWE": {}}}
```
Modifier kinds as in the POP_Init files: `_pm _pmh _ppm _ppmh _cm _cmh`. Flags and modifiers in the order of the save.

A run with everything (4,000 provinces, 4,700 keys, 45 recorded keys, 350 iterations) is about 40 MB this way.
