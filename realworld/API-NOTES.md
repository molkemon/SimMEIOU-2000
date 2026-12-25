# Real history in the server and the web app

`realworld/compare.py` is a library: numpy and the standard library, no web framework, no paths outside the repository. It writes nothing. Contract: `docs/API.md`, addition 7.

```python
from realworld import compare                       # the repository root must be on sys.path; the module finds tools/ itself

H = compare.History()                               # once per process, 0.1 s: checks all files, raises ValueError if they are broken
M = compare.Map(static, H.places)                   # per source tree; static = parsed static.json. Rebuilds the places from area and region names
D = compare.from_columns(ids, column, M, label=run) # per state; column(key) -> decimal values in the order of ids, or None if the state has no such key
R = compare.compare(H, M, D, metrics=None, places=None)
R.json()                                            # {data, rows, summary, reasons}: plain numbers, no NaN
```
A comparison takes about 0.1 s after the keys are read. `D` keeps its columns: drop it with the run.

| state | reader |
|---|---|
| run of the server | `from_columns(run.ids['province'], column, M)`. `column` reads one key of the final state **as the game shows it** (thousandths / 1000). Return None for a key that is not there. The engine leaves out keys that are 0 everywhere: return zeros for a key name the source knows (`keys.txt`), otherwise the metric turns into `no_value` |
| engine output folder, commit, folder with POP_Init, `popinit.npz` | `from_result(source, M)` (`tools/popinit.py`, `tools/engine_result.py`; a commit needs `MEIOU_REPO`) |
| MEIOU's population tables | `from_tables(src, M)`, `src` = the folder that holds `history/`. A `Tables`: only the people metrics, every year |
| save game | `from_save(path, M, keys)`: 4 to 10 s and about 100 MB: read piece by piece, only the keys of `metrics.json` are kept. `keys` = `keys.txt` of the version that wrote it, or `{code: name}`. Wrong version, ironman and broken files raise ValueError with a sentence for the user. **Local listener only** |

## Routes
| route | from |
|---|---|
| GET /history/metrics | `H.metric_list()`: id, label, group, unit, description, comparability, role, watch, expr, n |
| GET /history/observations?metric=&place=&from=&to= | `H.observations(metric, place, year_from, year_to, confidence)`: rows as dicts. A metric with `n` = 1,600 rows is about 1 MB: page or gzip |
| GET /history/sources | `H.sources.values()`: id, authors, year, title, publication, doi, url, isbn, licence, note, evidence |
| GET /runs/:id/history?metric=&scope= | `compare(...).json()`. Without `metric` send only `summary` and `places()`, not 4,600 rows. `scope` = part of the world: filter `rows` and `summary` by `region` |
| POST /history/save | `from_save`; its columns are all that has to be kept, not the save |

`compare.py` present is also what switches `features.history` on (`history.ready()`): add the routes in the same release.

## Row
All columns of the CSV, plus:

| field | |
|---|---|
| `sim` | the game's value in the unit of the source, null if there is none. Relative numbers are already scaled (`factor`) |
| `sim_raw` | before scaling, in the unit of the game |
| `ratio` | sim / best; null for temperatures (use sim - best) |
| `verdict` | inside, near, low, high (the **game** is below or above the source), not_comparable |
| `reason` | null, or a key of `reasons` (texts for people are in the answer) |
| `weight` | after one vote per place; 0 = not scored |
| `sigma` | distance in standard errors of the source, signed |
| `confidence`, `checked` | A to D; false = nobody compared the row with its source |
| `evidence` | works with a common origin share this word: count them once |
| `echo` | the game has exactly Chandler's number: it probably took it from there |
| `region` | part of the world, the batches of `places.json` |
| `set`, `factor` | which rows were scaled together, by how much |
| `plague` | pre_plague, post_plague, no_plague, no_plague_shift, plague_unknown or null |

- Rows outside the period have `sim` too (for time lines), with `not_comparable` and `reason: period` or `before_plague`. Draw them pale, never as a miss.
- `summary[]`: one entry per metric (`region` null) and per metric and part of the world. `coverage` = share of the game's people who live in compared places, `coverage_solid` = the same without D. **Show both, and `confidence`, beside every
  verdict count.** `weighted` has the shares of the verdicts by weight. For temperatures `median_difference` replaces `median_ratio`.
- `R.places(metric)`: joined per place with `finding`: `off`, `above`, `disputed`, `edge`, `wider`, `thin`, `fits` (docstring). Good for a "what stands out" list and for the inspector of a province. `unit: "game = 1"` means that the rows have
  different units and everything is given in multiples of the game's value.
- `R.around(metric)`: places with figures from about 1300 and 1400 only.
- `row['provinces']` (not in `json()`) is the list of province ids for the map. `M.provinces(place_type, place)` gives the same for any observation.

## For the view
- Map: colour by `ratio` of `places()`, on a scale symmetric in log, hatching for D, grey for no evidence. Grey will be most of the world: that is the message.
- City rows need the sentence "the game counts all towns of the province".
- Citation on every value: `sources[row.source]` with `locator`; `method`, `basis` and `note` in the detail panel.
- No total score. `metrics.json` has `watch` for the trap of each metric.
- The factor of a relative set belongs in the chart ("scaled by one factor so that only the differences count").
