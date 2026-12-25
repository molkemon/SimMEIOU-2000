# Architecture

How the parts fit together. Details stand next to the code; this page only says where.

```
 MEIOU on GitHub ──> mirror.git ──┐                                     ┌──> web app (browser)
 folder or checkout of this PC ───┼──> source tree ──> job ──> engine ──> result ──┼──> command line, MCP
 EU4 installation (read only) ────┘        │                      │    └──> API, tokens
                                      overrides, fixes,       progress
                                      climate, seed           on stdout
```

| part | language | job | details |
|---|---|---|---|
| `engine/` | C++20, no dependencies | reads the mod's script, compiles it to instructions, executes them with EU4's arithmetic, order and dice. One process per simulation | [engine/DESIGN.md](../engine/DESIGN.md) |
| `server/` | Python, Starlette | finds versions, queues simulations, stores results, answers HTTP, holds the command line and MCP | [server/README.md](../server/README.md) |
| `web/` | TypeScript, React, WebGL | map, charts, tables, comparison. Formulas are calculated in the browser | [web/README.md](../web/README.md) |
| `launcher/`, `packaging/` | Python, standard library | what a double click does; packages for both systems | [INSTALL.md](INSTALL.md), [RELEASING.md](RELEASING.md) |
| `knobs/`, `realworld/` | data | explained numbers, graphs, health checks; historical observations and climate | [realworld/README.md](../realworld/README.md) |
| `tools/` | Python | validation against committed sims, generators of the data, checks of this repository | top of each file |

The contract between server and web app is [API.md](API.md), the one between server and engine [ENGINE-PROTOCOL.md](../server/ENGINE-PROTOCOL.md).

## What happens when somebody presses "Queue"
1. The **source** is pinned to a commit, or a folder is copied (equal files are stored once). Later edits cannot mix into the run.
2. The description of the run (tree, numbers, iterations, seed, fixes, climate) gives its **key**. If a result with that key exists, it is used.
3. Several seeds become several jobs. The **queue** gives turns to people, not to jobs.
4. The **engine** starts in a sandbox, puts the changed numbers into the text of the script before anything is parsed, loads the start state from the history files, and runs. It works in memory, reports progress on standard output and writes its
   result once.
5. The server reads the result files; medians, bands and *clear / weak / noise* over the seeds are calculated when somebody asks.

## Decisions that everything else follows from
- **The script is the truth.** No formula of MEIOU is written down in our code. What the engine does not know ends a run with an error, never with a guess.
- **Same job, same bytes**, on Windows and Linux. No floating point on the way of the simulation.
- **What the game rolls before the simulation is an input**, not a hidden default.
- **One run is one sample.** Comparisons are paired over the same seeds and say when they cannot tell.
- **Two listeners.** Whether a request comes from the owner is decided by the port it arrived on, never by an address or a header.
- **Everything from outside is data.** Nothing from a source is executed except by our interpreter.
- **Only one piece of code writes outside the data folder**: `server/simlab/apply.py`, for the owner's own local work. Who may do what: [the wiki](../wiki/Hosting-it-for-others.md#who-can-do-what), as rules for the code: [API.md](API.md), additions 8 and 9.

How we know that it is right: [VALIDATION.md](VALIDATION.md).
