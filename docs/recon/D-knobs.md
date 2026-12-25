# Recon D: which numbers the MEIOU devs turn

Files: `knobs/curated.py` (the hand-written list, edit this one), `knobs/knobs.json` (built from it: values, ranges, pinned locators,
history), `tools/pdxlit.py` (numbers of a script file with context), `tools/knobs_mine.py` (git history -> `data/knobs/changes.jsonl`),
`tools/knobs_build.py` (curated list + history -> knobs.json), `tools/knobs_resolve.py` (check against any source tree).

```
python3 tools/knobs_mine.py  --repo ../meiou-a --out data/knobs/changes.jsonl     # about 5 minutes, all branches
python3 tools/knobs_build.py --repo ../meiou-a                                    # pins at origin/v3.0-ProjectionFix
python3 tools/knobs_resolve.py SRC [--json out.json]     or     --repo ../meiou-a --ref REF
```

## State (proven by the tools)
- 150 knobs over 624 numbers, 322 locators. At the reference ref (4fb336787) all resolve, by folder and by git ref: 0 missing, 0 ambiguous, 0 changed.
- Other refs: v3.0-dev (merge base 14b7ca524): all found, 60 with other values. Sim of 2026-09-24 (2c42b6ff6): 1 missing, 1 ambiguous.
  2025-08 and older lose a few more (budget shares used to be divisors, clergy and noble resting points are new). A knob that cannot
  be resolved is reported, never guessed: show it as unavailable in that source.
- The list covers numbers the simulation reaches (own crawl from POP_StartUp.021 ... .008: 976 definitions incl. events; the industry
  definitions, `Infra_GetCostMaint/Build$type$`, `Prod_GetWorker$class$` and `Prov_DoTax$estate$` are only reached through templated
  names, which a plain name crawl misses: the 770 definitions in the brief are too few).

## Extensions to the Knob shape in API.md
- `mode`: `set` (every target gets the value) or `scale` (default 1, factor on every target's own default). 36 knobs are factors.
- `locators` (how the targets are found, fields documented in knobs_resolve.py), `constant` (name in MEIOU's constants.txt), `impact_reason`, `note`,
  history entries also carry `message`, `sim` (first simulation commit that contains the change), `what` (which number, factor knobs only).
- `targets` are `<file>#<definition>#<statement, numbers as #>@<parameter>#<n-th such statement>`. If the engine uses other literal ids, map by
  `file` + `line` + `col` (1-based, first character of the number) from `knobs_resolve.py --json`.
- Two knobs may share numbers (all urban outputs / textile output, all start prices / exotics). Rule to implement: first `set`, then multiply by every `scale`.
- At another ref a `set` knob whose numbers differ there turns into a factor (happens for barley: v3.0-dev has 2.1 in one season and 2.0 in the other).

## Things the engine and UI must know
- **Three decimals.** Script numbers and variables are 1/1000 fixed point, so a factor on a small number is quantised: 0.008 x 1.05 = 0.008.
  Affects mainly `land.labour.*`, `infra.upkeep`, noble, clergy and burgher shares. Show the effective numbers next to the slider.
- **Start-only numbers.** Industry definitions (`Prod_AddProduceHelper*`), start prices, start property, land and crop numbers are read before the
  loop (industries: when a slot opens). A run that continues from a stored state of another run ignores them: warm starts are only valid for
  loop knobs.
- Births and migration (POP_Growth.001/.002) run once, in POP_StartUp.008 (Finalise), not in the loop. Burgher promotion (POP_Growth.004) starts at
  iteration 15. The two growth knobs therefore have impact 1.
- Pacing knobs must stay in order (15 < 26 < 41 < 61 < 81). The three class shares of trade value should add up to 1. The UI should warn.
- **constants.txt** is the devs' own knob list (name : value # comment); `constants.py` writes the values into the script behind tag comments
  (`# \`NAME~value\``). The patch export should also change constants.txt when a knob has `constant`, or the next run of constants.py reverts it.
- **Finding:** `Growth_PointNeutralFill` is 0.85 in constants.txt but 0.825 in SYS-Growth.txt (2 places). The file demands neutral x 0.689 + 0.414 = 1;
  that holds for 0.85 (0.9997), not for 0.825 (0.982). Either the script was edited by hand or the other two were forgotten. Worth telling Corlis.

## What is turned most (636 commits with 7050 changed numbers reach the simulation and are in the history of the reference ref)
Method: every non-merge commit of all branches (2665 with relevant files) is parsed before and after; statements of a definition are aligned, so moved,
re-indented or renamed code does not count, only a number that changed inside the same statement. Rebased copies count once. Excluded: province data, generated files, POP_Init, the four commits that imported whole branches in 2023/2024 (marked `import`).

| commits | numbers | where | |
|---|---|---|---|
| 153 | 1373 | SYS-Prod_Misc `Prod_AddProduceHelper*` | industry inputs, outputs, labour: by far the main lever |
| 37 | 148 | SYS-StartUp_Produce `StartUp_InitProduce` | regional crop shares, start prices |
| 30 | 106 | SYS-TN_Misc `TN_GetDmndBudgetAll` | budget share per class, direct buying |
| 26 | 506 | SYS-TN_Misc `TN_GetDmndAll` | need steps per class |
| 23 | 51 | SYS-StartUp_Building `StartUp_InitBuilding` | start property per region |
| 23 / 22 / 22 | 402 / 110 / 34 | SYS-API `Modi_ProdCountry`, `Modi_ProdProvince`, `Modi_DemandProvince` | modifiers of ideas, buildings, regions |
| 19 | 51 | SYS-Infra `Infra_SetMaintHelper` | growth and shrinking of industries |
| 19 | 40 | SYS-Prod `Prod_SetSply` | output corrections |
| 16 | 109 | SYS-CensusNew `POP_Census.001` | property upkeep mix and rates |
| 13 | 24 | SYS-Trade `TN_SpreadStockpile` | stockpile size |

By industry (commits): tailors 31, cash crops 29, luxury cloth 27, tableware 26, furniture 26, houseware 24, timber 24, shipyards 23, metalwork 23,
textile 23, tools 21, carpentry 21, armaments 19, furs 19, commerce 17.
By author (commits / numbers): Gabriel Brune 195 / 2077 (plus 103 / 578 as "Corlis"), FireKahuna 147 / 2684, William 53 / 771, Beorsferth 33 / 147, Mepper 52 / 429, Mazutaki 9 / 70.
Most turned knobs: All urban workshops: goods made (44), All urban workshops: goods used (43), Forestry: fuel made (20), Houseware: consumer products made (15), Textile: consumer products made (15), Forestry: timber made (14), Cash crops: exotics made (14), Shipyards: naval products made (12), Settled pastures: fibre made (11), Sericulture: fibre made (11), All rural industries: hands needed (11), Settled pastures: food made (10), Clergy: share of wealth spent (9), Salt works: salt made (9), Textile: fibre used (9).

### Between the last simulations (reference history)
| sim | by | commits / numbers since the sim before | mostly |
|---|---|---|---|
| 2026-08-30 | Mazutaki | 3 / 187 | fishing grounds, urban outputs |
| 2026-09-24 | Brune | 6 / 48 | budget shares, need steps, skill caps |
| 2026-10-09 | Brune | 5 / 61 | skill, cash crops, cottage industry |
| 2026-10-10 | Brune | 3 / 26 | need steps, commerce, trade value |
| 2026-10-26 | Brune | 1 / 42 | infrastructure level sizes |
| 2026-11-07 | Mazutaki | 3 / 43 | tax and promotion modifiers |
| 2026-12-05 | Brune | 20 / 224 | fishing grounds, migration, promotion |
| 2026-12-18 | Mazutaki | 3 / 80 | infrastructure money, sizes and upkeep, travel cost |
| 2026-12-19 | Brune | 3 / 333 | all skill modifiers cut to about a quarter |
| 2026-12-23 | Brune | 2 / 10 | state army budget, industry growth |

The heavy phases were August to October 2023 (new economy), February 2025, June to August 2025 and August 2026 until now. Median step of a number is 20 % (half of all steps lie between 11 % and 43 %).

## Assumed, not proven
- `impact` (1 to 5) and the "higher means" sentences come from reading the code, not from runs. Replace impact by measured sensitivity once the engine runs
  (one sweep of +-20 % per knob, 60 iterations, is enough to rank them).
- Ranges are judgement, wide enough for every value the history shows in the same unit.
- History follows a number's value backwards through its statement. Where a rewrite replaced the statement (not only its numbers), the trace ends there, so
  `edits` is a lower bound. Factor knobs list one number per commit.

## Every knob

### Population needs & consumption

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `needs.budget.SF` | Peasants: share of wealth spent | 0.15 | 0.01 to 0.4 | 5 | 8 | 2026-09-11 Gabriel: 0.154 -> 0.15 |
| `needs.budget.NM` | Nomads: share of wealth spent | 0.15 | 0.01 to 0.4 | 3 | 8 | 2026-09-11 Gabriel: 0.154 -> 0.15 |
| `needs.budget.RE` | Residents: share of wealth spent | 0.125 | 0.01 to 0.4 | 5 | 4 | 2026-09-11 Gabriel: 0.111 -> 0.125 |
| `needs.budget.NO` | Nobles: share of wealth spent | 0.075 | 0.01 to 0.4 | 4 | 8 | 2026-09-11 Gabriel: 0.06 -> 0.075 |
| `needs.budget.BG` | Burghers: share of wealth spent | 0.1 | 0.01 to 0.4 | 5 | 7 | 2026-09-11 Gabriel: 0.05 -> 0.1 |
| `needs.budget.CL` | Clergy: share of wealth spent | 0.05 | 0.01 to 0.4 | 4 | 9 | 2026-09-11 Gabriel: 0.063 -> 0.05 |
| `needs.comfort_elites` | Elites: comfort wanted per head | x1 (3 numbers) | 0.1 to 5 | 3 | 3 | 2025-07-28 Gabriel: 15 -> 20 |
| `needs.luxury_elites` | Elites: luxury wanted per head | x1 (3 numbers) | 0.1 to 5 | 4 | 4 | 2026-09-11 Gabriel: 25 -> 40 |
| `needs.common_steps` | Commoners: demand per head | x1 (12 numbers) | 0.25 to 4 | 5 | 1 | 2026-10-10 Gabriel: 0.333 -> 0.5 |
| `needs.direct_food_SF` | Peasants: food grown for themselves | 0.85 | 0 to 1 | 4 | 7 | 2023-09-25 FireKahuna: 0.75 -> 0.85 |
| `needs.direct_fibre_fuel_SF` | Peasants: fibre and fuel made for themselves | 0.5 | 0 to 1 | 3 | 6 | 2023-09-25 FireKahuna: 0.65 -> 0.5 |
| `needs.direct_food_elite` | Nobles and clergy: food taken from peasants | x1 (2 numbers) | 0.25 to 4 | 2 | 5 | 2023-09-25 FireKahuna: 2.5 -> 2 |
| `needs.direct_price` | Village prices | x1 (4 numbers) | 0.1 to 5 | 4 | 3 | 2026-09-11 Gabriel: 3 -> 4 |

### Rural industries

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `rural.crops.out1` | Crop farms: food made | 1.3 | 0.26 to 6.5 | 5 | 2 | 2025-02-21 William: 1.2 -> 1.3 |
| `rural.fishery.out1` | Fisheries: food made | 1.9 | 0.38 to 9.5 | 3 | 2 | 2025-02-21 William: 1.8 -> 1.9 |
| `rural.pasture.out1` | Settled pastures: food made | 1.5 | 0.3 to 7.5 | 3 | 10 | 2025-02-21 William: 1.4 -> 1.5 |
| `rural.pasture.out4` | Settled pastures: fibre made | 1 | 0.2 to 5 | 3 | 11 | 2025-02-23 William: 1.2 -> 1 |
| `rural.metal.out6` | Metal mines: raw materials made | 2.4 | 0.48 to 12 | 3 | 7 | 2025-02-08 William: 2 -> 2.4 |
| `rural.gold.out9` | Gold mines: exotics made | 2.5 | 0.5 to 12.5 | 4 | 4 | 2025-06-17 William: 1.8 -> 2.5 |
| `rural.silver.out9` | Silver mines: exotics made | 2 | 0.4 to 10 | 4 | 5 | 2025-07-03 Gabriel: 1.8 -> 2 |
| `rural.silk.out4` | Sericulture: fibre made | 3.8 | 0.76 to 19 | 2 | 11 | 2025-02-27 William: 4.2 -> 3.8 |
| `rural.crops.fibre` | Crop farms: fibre made | x1 (4 numbers) | 0.25 to 4 | 4 | 2 | 2025-08-01 Gabriel: 0.775 -> 0.7 |
| `rural.timber.fuel` | Forestry: fuel made | x1 (7 numbers) | 0.25 to 4 | 4 | 20 | 2025-03-03 William: 2.4 -> 2 |
| `rural.timber.timber` | Forestry: timber made | x1 (7 numbers) | 0.25 to 4 | 4 | 14 | 2025-08-01 William: 1.4 -> 1.5 |
| `rural.salt` | Salt works: salt made | x1 (3 numbers) | 0.25 to 4 | 2 | 9 | 2026-12-22 Gabriel: 1.7 -> 1.5 |
| `rural.spices.exotics` | Spices: exotics made | x1 (6 numbers) | 0.25 to 4 | 3 | 3 | 2025-03-13 William: 0.32 -> 0.45 |
| `rural.cashcrop.exotics` | Cash crops: exotics made | x1 (4 numbers) | 0.25 to 4 | 3 | 14 | 2025-03-13 William: 0.9 -> 0.12 |
| `rural.labour` | All rural industries: hands needed | x1 (17 numbers) | 0.25 to 4 | 4 | 11 | 2025-07-01 Corlis: 0.5 -> 0.6 |
| `rural.gold_income` | Precious metal mines: coin per bullion | 10 | 1 to 50 | 5 | 1 | 2024-08-11 Beorsferth: 5 -> 10 |

### Urban industries

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `urban.houseware.out` | Houseware: consumer products made | 2 | 0.4 to 10 | 4 | 15 | 2026-08-30 Gabriel: 2.1 -> 2 |
| `urban.houseware.in` | Houseware: fuel used | 1.15 | 0.23 to 5.75 | 3 | 8 | 2026-08-29 Corlis: 0.4 -> 1.15 |
| `urban.textile.out` | Textile: consumer products made | 2 | 0.4 to 10 | 5 | 15 | 2026-08-30 Gabriel: 2.1 -> 2 |
| `urban.textile.in` | Textile: fibre used | 3 | 0.6 to 15 | 4 | 9 | 2026-08-29 Corlis: 2.1 -> 3 |
| `urban.metalwork.out` | Metalwork: industrial products made | 1.45 | 0.29 to 7.25 | 4 | 6 | 2026-08-21 Gabriel: 1.65 -> 1.45 |
| `urban.metalwork.in` | Metalwork: raw materials used | 0.4 | 0.08 to 2 | 3 | 8 | 2026-08-29 Corlis: 0.35 -> 0.4 |
| `urban.ships.out` | Shipyards: naval products made | 2 | 0.4 to 10 | 3 | 12 | 2026-08-30 Gabriel: 2.25 -> 2 |
| `urban.cottage.out` | Cottage industry: goods made | 1.1 | 0.22 to 5.5 | 4 | 4 | 2026-10-09 Gabriel: 1.8 -> 1.1 |
| `urban.commerce.out` | Urban commerce: trade capacity made | 1.8 | 0.36 to 9 | 5 | 6 | 2025-02-27 William: 2 -> 1.8 |
| `urban.religious.out` | Religious learning: knowledge made | 0.65 | 0.13 to 3.25 | 3 | 6 | 2026-12-05 Gabriel: 0.7 -> 0.65 |
| `urban.all.out` | All urban workshops: goods made | x1 (57 numbers) | 0.25 to 4 | 5 | 44 | 2026-11-23 Gabriel: 2.2 -> 2.8 |
| `urban.all.in` | All urban workshops: goods used | x1 (119 numbers) | 0.25 to 4 | 5 | 43 | 2026-09-24 Gabriel: 1.5 -> 1.3 |
| `urban.all.labour` | All urban workshops: hands needed | x1 (27 numbers) | 0.25 to 4 | 4 | 3 | 2026-08-29 Corlis: 1 -> 1.35 |

### Labour, wages & skill

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `labour.wage.R` | Peasants: base wage | 4 | 0.5 to 60 | 5 | 1 | 2023-09-27 FireKahuna: 6 -> 4 |
| `labour.wage.UL` | Residents: base wage | 7 | 0.5 to 60 | 5 | 2 | 2026-09-10 Gabriel: 6 -> 7 |
| `labour.wage.BG` | Burghers: base wage | 10 | 0.5 to 60 | 4 | 2 | 2026-05-11 Corlis: 6 -> 10 |
| `labour.participation` | Share of people who work | 0.666 | 0.1 to 1.5 | 5 | 0 |  |
| `labour.profit_share.R` | Peasants: share of the profits | 0.15 | 0 to 0.9 | 4 | 4 | 2023-09-27 FireKahuna: 0.1 -> 0.15 |
| `labour.profit_share.other` | Residents: share of the profits | 0.2 | 0 to 0.9 | 4 | 3 | 2023-09-27 FireKahuna: 0.15 -> 0.2 |

### Prices

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `prices.start_all` | Start prices: all goods | x1 (13 numbers) | 0.1 to 5 | 2 | 6 | 2025-07-02 Gabriel: 2 -> 2.5 |
| `prices.start.9` | Start price: exotics | 30 | 1 to 80 | 2 | 4 | 2025-07-02 Gabriel: 40 -> 30 |
| `prices.speed.basic` | Price swing: food, salt, fibre and fuel | 0.666 | 0.05 to 5 | 4 | 0 |  |
| `prices.speed.building` | Price swing: raw materials and timber | 0.8 | 0.05 to 5 | 3 | 4 | 2024-07-20 Corlis: 1.333 -> 0.8 |
| `prices.speed.consumer` | Price swing: consumer products | 1.25 | 0.05 to 5 | 3 | 2 | 2026-05-16 Gabriel: 1.5 -> 1.25 |
| `prices.speed.state` | Price swing: military, naval and industrial products | 1.5 | 0.05 to 5 | 3 | 1 | 2023-09-23 FireKahuna: 2 -> 1.5 |
| `prices.speed.fine` | Price swing: exotics, luxuries and knowledge | 1.666 | 0.05 to 5 | 3 | 2 | 2026-05-16 Gabriel: 1.5 -> 1.666 |
| `prices.speed` | Price swing: all goods | 11 | 1 to 50 | 5 | 6 | 2023-09-27 Alejandro: 10 -> 11 |
| `prices.brake` | High prices: brake on further rises | 0.02 | 0.001 to 0.2 | 3 | 0 |  |

### Trade & merchants

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `trade.stock_size` | Stockpile per trade capacity | 200 | 5 to 1000 | 5 | 9 | 2024-01-05 Alejandro: 80 -> 200 |
| `trade.stock_price` | Stockpile: size loss from price | x1 (13 numbers) | 0.1 to 5 | 3 | 5 | 2026-05-16 Gabriel: 0.2 -> 0.1 |
| `trade.stock_min` | Stockpile: least size | x1 (13 numbers) | 0.1 to 5 | 4 | 7 | 2024-07-28 Corlis: 3 -> 4 |
| `trade.stock_drift` | Stockpile: size kept each year | 0.8 | 0.1 to 0.99 | 3 | 0 |  |
| `trade.value` | Trade value from commerce | 3 | 0 to 12 | 5 | 2 | 2025-06-17 William: 1.33 -> 3 |
| `trade.to_state` | Trade value: share for the base game | 0.17 | 0 to 1 | 3 | 2 | 2025-06-17 William: 0.38 -> 0.17 |
| `trade.to_BG` | Trade value: share for burghers | 0.5 | 0 to 1 | 4 | 1 | 2025-06-17 William: 0.6 -> 0.5 |
| `trade.to_RE` | Trade value: share for residents | 0.3 | 0 to 1 | 3 | 1 | 2024-08-22 Beorsferth: 0.25 -> 0.3 |
| `trade.to_NO` | Trade value: share for nobles | 0.2 | 0 to 1 | 3 | 2 | 2025-06-17 William: 0.1 -> 0.2 |

### Land & crops

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `land.density` | Arable land per square kilometre | 0.5 | 0.05 to 3 | 5 | 0 |  |
| `land.area_unit` | Size of one area unit | 5.117 | 1 to 12 | 4 | 0 |  |
| `land.sf_bonus` | Extra land for peasants | 0.55 | 0 to 3 | 4 | 0 |  |
| `land.yield.Wheat` | Wheat: yield | 2.6 | 0.5 to 10 | 5 | 2 | 2025-02-21 William: 2.4 -> 2.6 |
| `land.yield.Barley` | Barley: yield | 2.1 | 0.5 to 10 | 4 | 3 | 2026-12-18 Gabriel: 2 -> 2.1 |
| `land.yield.Millet` | Millet: yield | 2.1 | 0.5 to 10 | 4 | 2 | 2025-02-21 William: 1.9 -> 2.1 |
| `land.yield.Rice` | Rice: yield | 5 | 0.5 to 12 | 5 | 3 | 2025-02-21 William: 4.8 -> 5 |
| `land.yield.RiceIndia` | Rice in India: yield | 4.5 | 0.5 to 12 | 4 | 4 | 2025-02-21 William: 4.3 -> 4.5 |
| `land.labour.Wheat` | Wheat: hands needed | 0.01 | 0.001 to 0.1 | 4 | 0 |  |
| `land.labour.other` | Barley, millet, maize, potato: hands needed | x1 (8 numbers) | 0.1 to 5 | 4 | 0 |  |
| `land.labour.Rice` | Rice: hands needed | x1 (6 numbers) | 0.1 to 5 | 4 | 1 | 2026-12-18 Gabriel: 0.015 -> 0.018 |
| `land.crop_labour_all` | All industries: size of one unit | 0.1 | 0.01 to 0.5 | 5 | 0 |  |
| `land.water_need` | Crops: rain needed | x1 (7 numbers) | 0.25 to 4 | 3 | 0 |  |
| `land.gdd` | Crops: warmth needed | x1 (6 numbers) | 0.25 to 4 | 4 | 0 |  |

### Property & industry growth

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `property.upkeep_rate` | Upkeep: all property | 0.01 | 0.001 to 0.1 | 4 | 0 |  |
| `property.build_factor` | Cost of growth | 0.5 | 0.05 to 5 | 4 | 2 | 2023-10-06 Beorsferth: 0.1 -> 0.5 |
| `property.mix.Agriculture.timber` | Farms: timber in upkeep | 0.12 | 0 to 1 | 4 | 2 | 2025-03-03 Gabriel: 0.25 -> 0.12 |
| `property.mix.Industrial.indust` | Workshops: industrial products in upkeep | 0.15 | 0 to 1 | 4 | 3 | 2025-03-03 Gabriel: 0.3 -> 0.15 |
| `property.mix.Commercial.indust` | Commerce: industrial products in upkeep | 0.15 | 0 to 1 | 3 | 4 | 2025-03-03 Gabriel: 0.3 -> 0.15 |
| `property.grow_margin` | Growth: profit needed | 0.04 | 0.001 to 0.5 | 4 | 1 | 2023-09-19 Beorsferth: 0 -> 0.04 |
| `property.grow_small` | Growth: push for small industries | 33 | 1 to 200 | 4 | 1 | 2023-10-06 Beorsferth: 100 -> 33 |
| `property.grow_large` | Growth: size share | 0.3 | 0.02 to 2 | 4 | 8 | 2026-12-23 Gabriel: 0.2 -> 0.3 |
| `property.grow_speed` | Growth: overall speed | 0.15 | 0.01 to 1 | 5 | 2 | 2023-09-27 FireKahuna: 0.2 -> 0.15 |
| `property.max_up` | Growth: yearly limit | 1 | 0.05 to 5 | 3 | 0 |  |
| `property.max_down` | Shrinking: yearly limit | -0.25 | -1 to -0.01 | 3 | 0 |  |
| `property.shrink_div` | Shrinking: slower than growth | 2 | 0.5 to 10 | 3 | 0 |  |
| `property.sim_up` | First 100 iterations: growth | 1.5 | 0.1 to 5 | 3 | 7 | 2025-02-22 Gabriel: 1 -> 1.5 |
| `property.sim_down` | First 100 iterations: shrinking | 0.5 | 0.1 to 5 | 3 | 7 | 2025-02-22 Gabriel: 0.333 -> 0.5 |

### Infrastructure

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `infra.invest.NO` | Money for infrastructure: nobles | 0.125 | 0.005 to 1 | 4 | 5 | 2026-12-17 Gabriel: 0.11 -> 0.125 |
| `infra.invest.BG` | Money for infrastructure: burghers | 0.175 | 0.005 to 1 | 4 | 5 | 2026-08-21 Gabriel: 0.155 -> 0.175 |
| `infra.invest.CL` | Money for infrastructure: clergy | 0.135 | 0.005 to 1 | 3 | 3 | 2026-12-17 Gabriel: 0.1 -> 0.135 |
| `infra.invest.SF` | Money for infrastructure: peasants | 0.1 | 0.005 to 1 | 4 | 4 | 2026-12-17 Gabriel: 0.055 -> 0.1 |
| `infra.invest.RE` | Money for infrastructure: residents | 0.16 | 0.005 to 1 | 3 | 4 | 2026-12-17 Gabriel: 0.055 -> 0.16 |
| `infra.maint_share` | Pool: share for upkeep | 0.2 | 0.02 to 1 | 4 | 0 |  |
| `infra.decay` | Decay when upkeep is missing | 3 | 0.5 to 20 | 3 | 0 |  |
| `infra.upkeep` | All infrastructure: upkeep | x1 (19 numbers) | 0.1 to 10 | 4 | 9 | 2026-12-17 Gabriel: 0.07 -> 0.04 |
| `infra.cost` | All infrastructure: building cost | x1 (19 numbers) | 0.1 to 10 | 3 | 6 | 2026-11-01 Gabriel: 3 -> 2.25 |
| `infra.goal.Pathing` | Roads: size of a level | x1 (7 numbers) | 0.1 to 10 | 3 | 5 | 2026-12-17 Gabriel: 8 -> 6 |
| `infra.goal.Amenities` | Amenities: size of a level | x1 (7 numbers) | 0.1 to 10 | 4 | 4 | 2026-12-17 Gabriel: 3 -> 2 |
| `infra.goal.Irrigation` | Irrigation: size of a level | x1 (7 numbers) | 0.1 to 10 | 3 | 5 | 2026-12-17 Gabriel: 2 -> 1 |
| `infra.goal.other` | Harbours, capitals, garrisons: size of a level | x1 (21 numbers) | 0.1 to 10 | 2 | 5 | 2026-12-17 Gabriel: 5 -> 4 |
| `infra.amenities_cap` | Amenities: people per level | x1 (8 numbers) | 0.1 to 10 | 4 | 1 | 2026-08-03 Corlis: 10 -> 15 |

### Taxes & state

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `tax.land` | Land tax: rate | 6.5 | 0 to 40 | 4 | 4 | 2025-10-29 Gabriel: 7 -> 6.5 |
| `tax.property` | Property tax: rate | 5 | 0 to 40 | 3 | 0 |  |
| `tax.poll` | Poll tax: rate | 10 | 0 to 60 | 4 | 1 | 2025-05-08 Gabriel: 5 -> 10 |
| `tax.noble_dues` | Noble dues: rate | x1 (3 numbers) | 0 to 4 | 3 | 3 | 2025-05-08 Gabriel: 5 -> 10 |
| `tax.mana` | Power points spent on taxes | x1 (3 numbers) | 0 to 4 | 4 | 1 | 2024-08-18 Beorsferth: 0 -> 0.2 |

### Military upkeep

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `military.upkeep` | Armies: goods for upkeep | x1 (7 numbers) | 0.1 to 10 | 4 | 0 |  |
| `military.ship_naval` | Fleets: naval products | x1 (4 numbers) | 0.1 to 10 | 3 | 6 | 2026-08-17 Gabriel: 0.018 -> 0.021 |
| `military.budget` | Classes: money for their troops | 0.04 | 0.005 to 0.5 | 4 | 0 |  |
| `military.cost.BU` | State troops: cost | 0.75 | 0.1 to 4 | 3 | 0 |  |

### Class sizes & urbanisation

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `promotion.noble_share` | Nobles: share of the people | 0.015 | 0.001 to 0.1 | 5 | 1 | 2026-11-27 Gabriel: 0.0125 -> 0.015 |
| `promotion.clergy_share` | Clergy: share of the people | 0.008 | 0.001 to 0.05 | 4 | 1 | 2026-12-04 Gabriel: 0.01 -> 0.008 |
| `promotion.burgher_start` | Burghers: share of residents at the start | 0.003 | 0.001 to 0.05 | 4 | 0 |  |
| `promotion.burgher_speed` | Burghers: yearly change | 0.02 | 0.001 to 0.2 | 3 | 0 |  |

### Start wealth & pacing

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `startup.wealth.SF` | Start wealth: peasants | 4 | 0.5 to 2000 | 3 | 0 |  |
| `startup.wealth.RE` | Start wealth: residents | 16 | 0.5 to 2000 | 3 | 1 | 2023-09-25 FireKahuna: 20 -> 16 |
| `startup.wealth.BG` | Start wealth: burghers | 500 | 0.5 to 2000 | 3 | 2 | 2023-09-25 FireKahuna: 1000 -> 500 |
| `startup.wealth.NO` | Start wealth: nobles | 240 | 0.5 to 2000 | 4 | 1 | 2024-08-21 Beorsferth: 250 -> 240 |
| `startup.wealth.CL` | Start wealth: clergy | 160 | 0.5 to 2000 | 3 | 0 |  |
| `startup.wealth_all` | Start wealth: all classes | 1.15 | 0.1 to 5 | 4 | 2 | 2023-09-25 FireKahuna: 1.1 -> 1.15 |
| `startup.pace1` | Pacing: wealth fixed until | 15 | 1 to 300 | 3 | 2 | 2023-09-25 FireKahuna: 11 -> 15 |
| `startup.pace2` | Pacing: 1/2 anchor until | 26 | 1 to 300 | 3 | 3 | 2023-08-28 FireKahuna: 21 -> 26 |
| `startup.pace5` | Pacing: free from | 81 | 1 to 300 | 3 | 0 |  |
| `startup.wealth_leak` | Early wealth loss | 0.999 | 0.9 to 1.1 | 2 | 4 | 2023-09-23 FireKahuna: 0.998 -> 0.999 |

### Start property

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `buildup.commercial` | Commerce per 1000 burghers | 66 | 5 to 500 | 4 | 4 | 2025-06-23 Corlis: 55 -> 66 |
| `buildup.industrial` | Workshops per 1000 residents | 1.75 | 0.1 to 10 | 4 | 1 | 2023-09-10 FireKahuna: 2 -> 1.75 |
| `buildup.cottage` | Peasants per unit of cottage industry | x1 (3 numbers) | 0.1 to 5 | 3 | 1 | 2023-09-04 FireKahuna: 16 -> 17 |
| `buildup.farm_all` | Farms: hands per unit, all | 0.4 | 0.05 to 4 | 4 | 0 |  |

### Regional multipliers

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `regional.crop_share.mena` | Crop farms at the start: Middle East, North and South Africa, Oceania | 0.65 | 0.02 to 1 | 4 | 6 | 2023-09-24 FireKahuna: 0.7 -> 0.65 |
| `regional.crop_share.europe` | Crop farms at the start: Europe, Russia, Persia, West Africa | 0.54 | 0.02 to 1 | 5 | 5 | 2023-09-04 FireKahuna: 0.65 -> 0.54 |
| `regional.crop_share.north_america` | Crop farms at the start: North America | 0.4 | 0.02 to 1 | 2 | 8 | 2024-07-26 Gabriel: 0.6 -> 0.4 |
| `regional.crop_share.asia` | Crop farms at the start: China, Japan, Southeast Asia | 0.275 | 0.02 to 1 | 5 | 8 | 2023-09-04 FireKahuna: 0.4 -> 0.275 |
| `regional.crop_share.india` | Crop farms at the start: India | 0.225 | 0.02 to 1 | 5 | 6 | 2023-09-08 FireKahuna: 0.25 -> 0.225 |
| `regional.farm_hands.india` | Hands per farm unit at the start: India, Central America | 2.5 | 0.2 to 10 | 4 | 1 | 2023-09-04 FireKahuna: 17 -> 2.5 |
| `regional.farm_hands.asia` | Hands per farm unit at the start: East and Southeast Asia | 2.2 | 0.2 to 10 | 4 | 2 | 2023-09-08 FireKahuna: 2 -> 2.2 |
| `regional.farm_hands.rest` | Hands per farm unit at the start: everywhere else | 1.75 | 0.2 to 10 | 4 | 1 | 2023-08-28 FireKahuna: 17 -> 1.75 |
| `regional.forest.europe` | Forestry at the start: Europe and the Middle East | 1.25 | 0.05 to 5 | 4 | 1 | 2023-09-13 Micha: 0.65 -> 1.25 |
| `regional.forest.all` | Forestry at the start: whole world | 0.4 | 0.02 to 4 | 3 | 2 | 2026-12-19 Gabriel: 0.3 -> 0.4 |
| `regional.demand.india_food` | India: extra food per head | 0.2 | 0 to 2 | 5 | 2 | 2023-09-24 FireKahuna: 0.15 -> 0.2 |
| `regional.demand.europe_food` | Europe and Middle East: food per head | 0.9 | 0.2 to 3 | 5 | 0 |  |
| `regional.land.asia` | Arable land: China | 0.8 | 0.1 to 4 | 5 | 0 |  |

### Births (final step only)

| id | what | value | range | impact | edits | last change |
|---|---|---|---|---|---|---|
| `growth.birth` | All classes: birth rate | x1 (6 numbers) | 0.1 to 4 | 1 | 5 | 2026-11-27 Gabriel: 0.8 -> 1.25 |
| `growth.death` | All classes: death rate | x1 (6 numbers) | 0.1 to 4 | 1 | 6 | 2026-11-27 Gabriel: 1.5 -> 1.05 |
