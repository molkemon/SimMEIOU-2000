# Engine design

`simlab-engine` runs MEIOU's start simulation from the script itself: it parses the mod's files, compiles the effects and triggers that the simulation reaches, and
executes them with EU4's arithmetic, order and dice. Nothing of MEIOU's rules is written down in C++. How exact the result is: `docs/VALIDATION.md`. How it is called:
`server/ENGINE-PROTOCOL.md`, or `simlab-engine` without arguments.

| folder | what |
|---|---|
| `include/simlab/` | shared headers: fixed point (`fx.hpp`), names (`symbols.hpp`), files with overrides (`files.hpp`), the state of the game (`world.hpp`) |
| `src/front/` | tokens, parser, library of definitions with macro arguments |
| `src/vm/` | `compile.cpp` script to instructions, `triggers.cpp` questions about the state of the game, `run.cpp` the interpreter |
| `src/world/` | state at the start date from the history files, sums of all modifiers, effects on that state. Own small parser (`world::`) |
| `src/app/` | one whole simulation (`sim.cpp`), result files, list of numbers |
| `src/cli/` | the commands |

## Rules
- **Entities**: provinces and countries share one index space (`Ent`): province = its id, country = `nProv` + place in country_tags. NONE = -1.
- **Numbers**: `Fx` = int32 thousandths (`fx.hpp`). No floating point anywhere on the way of the simulation, so every compiler and system gives the same bytes.
- **Order is part of the result**: provinces, countries, lists, draws.
- **Variables, flags, modifier lists and event targets belong to the interpreter.** The loader only lists what the history files set (`World::initVars` / `initFlags` /
  `initMods`, `globalTargets`). `WorldOps::modifierAdded/Removed` follows each real change of a list.
- **Triggers**: yes/no and name triggers are answered from the arrays in `World` (owner, terrain, reforms, religion ...). Every numeric figure (exports, `treasury = 7500`,
  `has_X >= n`) goes through `WorldOps::bind/value`.
- **Nothing is ignored silently.** A statement the engine does not know becomes an instruction that ends the run with its place and scope when it is reached;
  `check` lists all of them. `IGNORED` in `compile.cpp` names the statements without a reader in the simulation (names, tooltips, opinions, units, estates' display).
- **What cannot be known is an input** (`rolls`), never a hidden guess. Observed values are marked as observed (`src/world/defaults.cpp`).

## From script to instructions
1. `Files::read` splices number overrides into the text, so every part of the engine sees them, and `params` lists every number with its byte position.
2. `Library` finds definitions without parsing their bodies; a body is parsed at its first use. Arguments (`$x$`, `[[x] ...]`) are substituted on tokens.
3. A definition is compiled once per distinct set of arguments, events at their first call. Small ones go straight into the caller; the site of every instruction keeps
   file and line.
4. Instructions are 16 bytes: operation and up to three operands (variable, constant, jump). Variables are numbered by first use, so what is used together lies together.
5. A condition that depends only on the map or on the political state (owner, religion, reforms ...) becomes a set: one bit per entity, calculated when it is first
   asked and again after `World::epoch` has moved. Loops walk the members of such a set directly. Flags are stored by flag, one bit per entity, so a loop over
   "provinces with flag X" is a scan over words.
6. The interpreter jumps from instruction to instruction by address (GCC, Clang) or through a switch (`SIMLAB_SWITCH` tests that form).

A generated back end could take the same instructions: they have no hidden state besides `Machine`. There is none, the interpreter is fast enough.

## One simulation
`loadStart` -> `makeWorldOps` -> variables, flags and modifiers of the history -> effects of `decision = X` in history files -> `on_conquest` for provinces with a dated change
of owner -> `on_new_monarch` for countries without a ruler in the history -> `on_startup` for every country, AAA first -> option "Run Sim" of POP_StartUp.009 in the scope of MAP, with the seed of the job -> option "Finalise". An iteration ends with POP_Census.109, whose log lines
are the world series. `cede_province`, `set_capital`, the end of a country, a new overlord and `define_ruler` run their on_actions at once.
Options of events run after the click that caused them, also those of popups: the AI takes the option with the largest `ai_chance`.
**Side script** (`Machine::runReaction`: on_new_monarch, on_annexed, on_dependency_*): it reaches hundreds of flavour events, so a statement the engine does not know is skipped there and
reported (`warnings`, kind `skipped`). In the simulation itself it ends the run.
Everything stays in memory until the result is written; nothing is cached on disk (starting takes about 3 seconds of a run of minutes).

## Counting the work (`profile`)
`simlab-engine profile --src DIR [--eu4 DIR] [--iters 12] [--skip N] [-o FILE]` runs a short simulation and says for every scripted effect, trigger and event how often it ran and what it did. The program
is compiled for it (`CompileOptions::profile`): conditions are asked one by one in the order of the script, loops walk every member of their list as the game does, and every instruction knows the definition it was
written in, also when that was pasted into another one (`Program::places`). The results are the same, the run takes a few times as long (14 iterations: 36 s); a normal run is not touched.
```
{"format": 1, "engine": "...", "years": 3, "kinds": ["arith", "check", "scope", "modifier", "idle", "flag", "export", "event", "other"],
 "start": {PART}, "year": {PART}, "final": {PART}}
PART = "POP_Census.002": {"n": 1, "defs": {"Modi_Main": [times entered, [own work by kind], [work with everything it called]]},
                          "calls": [["Modi_Main", "Modi_Province", times, [work of these calls]]]}
```
- `year`: the loop of the simulation, averages of the iterations after `--skip`; `final`: Finalise, run a second time so that nothing is set up any more; `start`: everything else. A definition that is only in `start` or `final` does not belong to the yearly calculation.
- A part is an event called by the loop, with all that it calls; `POP_StartUp.007` is the loop itself. The game starts some of these events at other times or more often than once a year: multiply by part.
- Events are called `event:<id>`, their options and `after` belong to them. Key wrappers (`set_key` ...) count for the function that uses them.
- `arith` changed variables, `check` conditions, `scope` changes of scope and steps of loops, `modifier` modifiers really added or removed, `idle` the same statements where nothing
  changed (the game works then too), `flag` flags and event targets, `export` figures of the game read into
  a variable, `event` events fired. What it costs in the game: `server/simlab/cost.py`.

## Rolls (inputs that the game rolls)
JSON, everything optional; missing countries use the shipped defaults, then neutral values. All parts are described in `src/world/inputs.hpp`: `rulers`, `ai`, `threatened`,
`average_autonomy`, `power_projection`, `modifiers`, `army_size`, `top_faction`, `capitals`, `opinions` and a few more.
With the job field `rulers` they are rolled: shipped values < rolled ones < the rolls file. Own generator per country; the script's dice are not touched.
`tools/infer_inputs.py` recovers them for a committed simulation.

## Facts about the game that are easy to miss
Observed by comparing with the start states in MEIOU's repository. More in `docs/recon/` and `docs/VALIDATION.md`.
- `effect = { }` of a government reform runs when the script adds the reform, at once, in the country's scope, unless the country has the reform already. In a history file it runs only
  when a reform of the same or a later level is there before it. Reforms of the history whose `trigger` fails (also by the country's keys and absolutism) are gone before the first script.
- `on_new_monarch` runs while the game loads for the 94 countries without a ruler in the history, but the events it calls are lost. `decision = X` in a history file runs the effect of the
  decision without asking its conditions; `add_ruler_modifier` there is a country modifier.
- The junior of a personal union has its lord's ruler.
- `is_in_capital_area` is the land connection to the capital (straits count), not the capital's area.
- `trade_range = X` in a province: the central province of its trade node is within the trade range of X, measured from X's cored provinces. One unit = 7/4 pixels (observed
  between 1.55 and 1.84). `knows_country`: the other capital is discovered by the country or its technology group. Triggered modifiers hold from the start.
- Culture penalties of a province follow its controller, not its owner; government rank 6 accepts its whole culture group.
- A ceded province is a territory unless its new owner has a state in the area; `min_local_autonomy` holds whenever autonomy changes.
- When a country dies, `on_annexed` runs for the country that took its last province while the subjects are still there; MEIOU's script hands them over (Dali, vassal of Lingnan, becomes one
  of the Yuan). What it leaves passes to that country too. Then `on_dependency_lost` runs, and `is_subject_of_type` still answers. Provinces lose their non-permanent modifiers when they are ceded.
- `export_to_variable` from a scope that does not exist leaves the variable as it was. `government = X` is answered from the attributes of the reforms.
- A `while` ends after 100,000 passes, as in the game. The engine reports each such loop (`warnings` in index.json).
- Region lists with an area named twice count its provinces once.

## Tests
`ctest`: `test_script` (every statement and rule of arithmetic on a tiny world), `test_world` (loader and modifier model on a made-up mod), `test_zlib`, `test_job` (the program
from outside: same job = same bytes, overrides, warnings). `tests/expand_digest.py ENGINE SRC` compares the macro expansion of all simulation events with `tools/expand.py`.
