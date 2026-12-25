# Recon E: MEIOU's sim graphs, sanity checks, industry model

Files: `knobs/graphs.json` (catalogue), `knobs/logged.json` (what each logged name is), `knobs/checks.json` (35 checks),
`knobs/reference.json` (min/median/max of 26 healthy sims). Tools: `tools/simlog.py`, `graphs.py`, `simcheck.py`,
`industries.py`, `srctree.py` (reads a folder or a git ref), `pdxraw.py` (copy of ../tools), `test_graphs.py`.

## Where the numbers come from (code)
- `POP_StartUp.007` fires `POP_Census.109` as the last event of every iteration, after `iter` was raised, the wealth
  start-up weights (iterations < 81) and the infrastructure reset (iter 5 10 20 30 40 60 80 100, then every 50). So
  point n of a graph = state after iteration n, and all 432 names are logged each time. `LogGraphing` does NOT gate
  the sim: it only turns the event on in the yearly tick of a running game (pulse_system.txt).
- 109 (SYS-CensusDisplay.txt) runs two `every_province { isValidProv }` loops, sums into keys of AAA (mostly borrowed
  scratch keys: `tv_port` = fuel production), logs `Name: [GV_key]`, then zeroes the scratch keys. Values are x0.01
  "against overflow". The branch for rights/privileges/loyalty of 16 tags runs only outside the sim (no `POP_Sim`).
- `POP_Census.995` is something else: a population/wealth dump per province every 25 years for observer games
  (`PopulationData:...`), not read by the grapher. `VariablePlottingScript.py` is a one-off scatter plot of save variables (input from
  `SaveGameVariableExtractor.py`), unrelated to the sim graphs.
- `isValidProv` = city or colony, except 5154. Our set: provinces with an owner in history on 1356.12.31.

## How the catalogue was made
- `simlog.py` executes 109 on expressions instead of numbers (works on any ref, 0.2 s), so `logged.json` is derived, not
  typed. `graphs.py` runs every `graph...` function of all_graphs.py on symbols with a recording plot object.
- **Proof 1**: `test_graphs.py` sends a made-up game.log through MEIOU's functions and through ours: 592 of 592 lines equal
  (4 refs tested); the other 4 graphs crash in MEIOU's own grapher.
- **Proof 2**: the POP_Init files keep AAA's variables, so ~50 logged values of the LAST iteration survive in every sim
  commit. Recomputed from the province data: `Tariff_Income` exact to 0.001 in 7 of 7 sims checked, the others within
  about 0.1 % for the big classes (up to 1.2 %), because Finalise (population growth) changes the provinces after 109.
  Hence sum(trunc(x * 0.01)) with truncation toward zero is right.

**For the engine**: simply execute 109 as well and capture its `log` lines: identical series for free, and AAA's leftover
keys are part of the POP_Init output anyway. The ~50 AAA values are a cleaner per-sim target than sums over
provinces. Two fingerprints worth a test:
- `Census_DisplayVar` is often called without `Overflow`; `always = $Overflow$` then counts as FALSE (data: averages are not x0.01).
- `Class_PNO` is never reset: x(n+1) = (x(n) + sum) / NO_Total, 1.013 in the files instead of 1.0.

## Bugs in MEIOU's logging (catalogue has them fixed or noted)
| where | what |
|---|---|
| grapher, Food MENA/SEA/NA/SA | asks for "... Production", script logs "... Supply": error text instead of a graph |
| `<City> Naval Product Price` (10 cities, graph Price Naval) | logs good 24 (industrial), not 23. "Global Naval Product Price" is right |
| `BUTax Revenue` | summed twice: real value is half |
| Total Wage, Property Income, Innate Income, "... Profitability", Exceeded Stockpile | never filled: 0 or another good's timber figures (not graphed) |
| graph "Price Goa" | is Gao, West Africa |
| Prices Log | timber has the colour of food |

## JSON formats
- graphs.json: `pages`, `palette` {entity: colour}, `graphs[]` {id, title, page, row, col, group, unit, what, look (how to judge
  it), scale linear|log, format number|percent (percent = fraction, show x100), notes?, ours?, series[]}; series = {name,
  color (MEIOU's), entity? (use palette for one colour per good/class/region everywhere), style, expr, ast}. ast:
  `["log",name] ["prev",name] ["num",v] ["+|-|*|/",a,b]`. `boards` = MEIOU's two-panel overlays (prices + leaks, wealth +
  causes), `correlations` = its two correlation matrices. 95 graphs are MEIOU's, 7 are ours (page "Sim Lab").
- logged.json: per name `var, code, kind (sum | weighted_average | filtered_sum | province | constant | leftover), expr, ast, keys, notes`.
- `simcheck.py` as a module: `popinit_world(ref)` or `World(get, ids, valid, groups)` for engine output, `names_of(world)`,
  `graph(g, series)`, `checks(series, world)`, `read_log(path)`. Check status is ok|warn|bad|**na** (not enough
  iterations / no province data): API.md has no `na` yet.

## What the devs look at, and what is healthy
Numbers = last iteration of the 26 healthy sims since June 2026 (all 350 iterations), money and goods in the logged unit (x100).
1. **Money creation** ("Leak Test", "Wealth Change"). Best alarm. Expected Wealth Change -23 to +8. Infra leak exactly 0.
   Tax leak 33-49 and Prod leak -35 to 203 are never 0 (the tests miss some flows); only a drift matters.
2. **Price stability** ("Prices"). Food 3.3-4.5, salt 6.8-9.6, fibre 1.5-2.3, fuel 1.5-4.5, raw 4.9-9.0, timber 7.6-11.7,
   consumer 16-28. Each province price is clamped to 1..80. Mexico and Cuzco are always extreme.
3. **Goods balance** ("Prod Diff", "Food"). Supply/demand 0.9-1.2; naval supplies 0.74-2.0. Half of the food is direct buy.
4. **Wealth drift**. Classes 46,000-62,000. Held near the INIT_WEALTH_* constants up to iteration 80.
5. **Labour**. Rural funds/cost 2.15-2.53, wages rural 5.7-6.3, urban 9-12.
6. **Needs**. Peasant life 87-98 %. Growth uses another key: `<C>_FillLifeC` >= 0.825 is the neutral point (real target).
7. **Population** is constant (388 M) except burghers (promotion every iteration from 15).

Known unhealthy commits, used to set the limits: 72c959ccb and 4be31cf08 (9/10 Oct; state infrastructure 210, wealth
inflow +109/+115, food 6.2-6.7; followed by "tweaks to get sim under control" and "SIM Scoping error"), ae15cecaf (18 Dec;
inflow +407, food 8.4; next day "tape a wealth leak"). 7eebc8bbb and 35caf77e2 have only 50 iterations.

## Checks
35 entries in 7 groups. The three unhealthy sims get 7-8 `bad` each. Of the 26 healthy ones 20 get none; 3 get one (naval
supplies, Nov); the last 3 get two (nomads, below). The limits were set on these same sims, so this is a
description, not an independent test. Not calibrated at all: the 3 convergence checks (wealth_drift, price_settled,
price_wobble; basis "estimate"), no per-iteration data exists yet. The fixed projection will move many levels: re-run
`simcheck.py --reference REF ...` and adjust after the first accepted sim on the new map.

**Finding for Corlis**: since d47c39ef4 (20 Dec) 42-44 % of all nomads live below the growth neutral point (0-5 % before),
nomad life 102 -> 45 %, nomad income -30 %. Only two commits lie between: 2e3b1e2c2 "avoid size of industry" (nomadic pasture
output and labour / 4, land 5 -> 1) and 8e10e5d04. Cause inferred, not re-simulated. Still so in 0e3c3aa4d.

## Industries
- Mazutaki's kit: `industry_model.py` extracts definitions (Prod_AddProduceHelper<n>), open conditions (Prod_Can_<n>), skill rows,
  wages, start prices, upgrades, with byte positions for in-place edits; `industry_save.py` sums the 16 slots per industry from
  a save; `industry_editor/*.js` (one page, no framework): app.js = unit economics (`evaluate`), editors for conditions; upgrades.js =
  upgrade tree; checks.js = consistency rules (unproduced inputs, player/AI path mismatch, missing names); save.js = comparison with a save.
  Reusable ideas: the economics formula, break-even price, compare table, upgrade tree, consistency rules. Not reusable as
  is: tied to one checkout (config.SRC) and to writing files; we do edits through literals.
- `tools/industries.py [--src|--ref] [--state REF] [-o]`: the same model from any tree. Per industry: `variants` (each combination of
  terrain/resource conditions with out, in, labour, property and `{file,line,pos}` of every number), skill, open_if, upgrades,
  `start` economics (and `now` with a sim's prices, wages, skill): sales, inputs, wages, profit, margin, main good, break-even price
  and skill. `state(world)`: slots, size, running %, skill, sales, wages, inputs, tax, profit, biggest provinces, goods, labour.
- Verified: definitions equal Mazutaki's for all live industries with one variant; state sums equal the logged Industry Sales / Labor /
  Material Cost within 0.02 / 0.04 / 0.15 % (truncation of the log).
- Limits: unit economics ignore output modifiers (crop, growing season, soil, technology) and slot tax: use `state` for real
  results. Commerce has no price (earns through trade), marked `unpriced`. Gold income is only in `income`, not in `sales`.

## Risks
- `graphs.py` EXECUTES all_graphs.py of the given tree. Never run it on a ref or PR somebody hands to the server: ship the
  committed graphs.json, and use only `simlog.names(tree)` per ref (pure parsing).
- `reference.json` and check limits are end states after Finalise, a run's last logged point is before it (population
  figures differ by up to 1.2 %).
