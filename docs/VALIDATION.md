# Validation

Ground truth = the start states MEIOU's developers committed after a simulation in the game (`POP_Init`). A simulation is repeated with its own seed
(`tools/find_seed.py`) and its own rolls (`tools/infer_inputs.py`), then compared cell by cell (`tools/compare_truth.py`).

## Start state and engine figures (`engine/src/world`)

### Loader
`tools/world_compare.py` compares the C++ loader with the independent Python implementation `tools/startstate.py`, field by field including the order of all lists
(340,767 fields per version): **0 differences** for eleven versions from 89b6ceb14 (August 2025) to 0e3c3aa4d (December 2026). Loading takes 0.25 s, the modifier model 0.01 s; no cache is needed.
The Python side was checked against a save of the first day (recon B).

### Rules that came from comparing with the truth
Every rule was checked in at least two sources (commits or the day-0 save), except where the table says otherwise.

| rule | evidence |
|---|---|
| start steps for tradition, prestige, legitimacy, war exhaustion, absolutism, innovativeness | save: absolutism 697/699, legitimacy 459 of about 560 within 0.001, army tradition 443/699 exact; `Modi_Birth`, `Modi_StatePropertyPerc`, `Modi_MilRecovery` of two commits |
| stability 0, rank 2 when none is given, 6 for the emperor | `Modi_Birth` 695/698, `Modi_MilRecruit`, `Ideal_NobleSize` |
| lost reforms | save 22/22, `Modi_MilRecovery` |
| embraced institutions (a tenth of the development) | save 719/719 |
| dominant faction | save 720/720 |
| terrain without `terrain_override` | 44 of 46 by rule in two commits, 2 as inputs |
| `naval_forcelimit` = whole part of (3 + modifiers) | `SP_Transport` equal in 690 and 694 of 699 countries of two commits |
| a new ship refreshes `average_autonomy` | 221 of 234 countries with ships (7eebc8bbb only) |
| the leader of the defence in a start war has `national_defense` in its own core provinces of its culture group that it controls | autonomy of all provinces of 10 defenders (7eebc8bbb); allies, occupied provinces and other cultures do not have it |
| a horde with an elected leader has `horde_unity` and `republican_tradition` | 13 countries, 0.25 of `global_autonomy`, two commits |
| the -0.15 of `Pol_Provincial3` has no effect; `define_ruler` sets legitimacy to 50 | JAP KOR TMN YUA; in 0e3c3aa4d the value is -0.10 and the differences shrink with it. Why the reform does nothing is unknown |
| a regency's first tradition follows the rolled ruler | `Modi_MilRecovery`, 18 of 18 countries that are not at the lower limit (7eebc8bbb) |
| ceded provinces are territories; `min_local_autonomy` never changes the stored autonomy: script and average see the larger of the two, an increase starts from that, a decrease goes below it | saves: 2,803 + 59 provinces in states and 238 in territories as in the save; `average_autonomy` of 720 of 720 countries |
| what counts is taken when the autonomy is set (a minimum that moves later changes nothing) and, at 50 or more, when the old owner loses its last province in an area where the new owner has no state (the 50 is observed); the -1.5 modifier follows only with the next modifier of the province | game 2 with its own dice: 18, 41, 83 and 76 of 430 logged figures off in iterations 1 to 4 before, 1, 0, 42 and 56 after; 47 of 47 "last" provinces of the cession to YUA, none of 88 others |
| `average_autonomy` is refreshed at the end of a click, not during it | saves after 1, 2 and 6 iterations |
| eight lucky countries (`historial_lucky.txt`, the next one follows when one disappears), sieges of `spawn_rebels`, built great projects, modifiers of the kind of subject | save after one iteration; KOR's +0.25 `build_time` is the siege of 2804, province 2069 a great project |
| prestige: +3 for a royal marriage, -5 for a province held by rebels; tradition a quarter higher at war | saves of the first day: 22 of 22 countries, 4 of 4, about 60 |
| `maintained_forts`: full strength at a fort per 30 development; `over_extension`: 0.5 % a point of development without a core, as the click began | army tradition of about 50 countries; `overextension_percentage` of the 9 countries that have any |
| mandate (100 - 90 for YUA) gives `negative_mandate` at 0.8 strength | YUA: absolutism 9.900 exact, manpower recovery |
| an event with `fire_only_once` runs once, whoever gets it | prestige of CAS and GEN |
| the members of a trade league are its free countries of one province and transfer their trade power to the leader | `trade_league` and `transfer_trade_power_to` of the saves (FRL, HAM, OLD, FRB, FRK) |
| `remove_opinion` takes a modifier of the history out of the opinion at once (`POP_StartUp.006`, before iteration 1): 12 pairs with YUA, 4 of them cross -150 | the modifiers stand in the saves of the first day and are gone after the first click; that they count from iteration 1 on is an assumption |
| `trade_range` measures to the province that asks: a straight line from the nearest cored province, 1 pixel per unit (whole pixels: 220.99 is within 220), the map wraps; or by sea from a cored port to the port of the province; if it has none, to the most developed port of the land it is connected with (same owner, same control), chosen when a province of the owner changes hands | read in the running game for all countries: distances to 123 targets, also with the node centres moved |
| a step at sea costs 9.0 a degree of longitude or 9.2 a degree of latitude, whichever is more; half for each sea province, less or more with its trade wind; 9.1 and 1 more for the way to a port | the running game: all 514 distances to inland provinces fit the port rule; for a save, 302,045 of the 303,505 pairs of country and province in range are right, 827 only ours. The constants are fitted, on two thirds of the pairs (wrong links on the last third 351 before, 323 after); the rest is in the defines |
| `knows_country` asks whether the capital is discovered; on the first day every group and country that has discovered any province of a country in the history gets its capital | four saves, all 517,680 pairs of countries: none too many, 284 to 288 missing, 284 of them KAR (known in the whole Old World, reason unknown); the running game's answers for 15 countries. Game 2 with its own dice: 2, 23 and 60 figures off in iterations 4 to 6 instead of 7, 38 and 99, tariffs of iteration 5 11.026 (game 11.024) |
| `change_government = monarchy` costs a quarter of the legitimacy (`MONARCH_GOV_CHANGE_LEGITIMACY_PENALTY`), even in a monarchy; a province without a core of its owner has `non_core` only in a state, `territory_non_core` in a territory | DLI 75.000 in the save; the autonomy of 2083, 2326 and 661 after two iterations; one province (2731) for the second. Game 2 with its own dice: iteration 1 has no figure off any more |
| `daimyo_nation` (half the trade range) for the daimyo vassals of a shogunate, not for those of other lords | sum of `trade_range_modifier` read in the running game: -0.5 for the 24 vassals of AKG, 694 other countries as computed; tariffs of iteration 4: 0.152 before, 0.088 after, 0.098 in the game |
| opinions also depend on the AI personality of the holder (militarist lowest, then balanced) | 13 saves of the first day: one value per personality in 2,080 of the 2,857 pairs that differ between games; the values are observed, not computed |
| rivals: up to 3, chosen anew in every game; opinion -75 for one's rival, -25 for a country that has chosen one, only if it comes earlier in the list of countries | three saves of the first day: 588 of about 1,300 pairs in all of them; 99.7 % of 2,151 pairs that differ |
| a reform of the history runs its `effect` only when a reform of the same or a later level stands before it in the file | `Pol_Nobility`, `Pol_Organisation`, `Pol_Family`, `Pol_Centralisation`: all countries in four commits |
| adding a reform a country already has runs nothing; reforms of the history whose trigger fails (absolutism, the country's own keys) are gone before the first script | all `Pol_*` keys of all countries in four commits |
| when a country falls, `on_annexed` and `on_dependency_gained/lost` run and its subjects pass to the country that took its last province | DLI is a vassal of YUA (`Vassal_Type`, `Pol_*`, `CE_TreeCount` 342), SHU was a warlord of YUA for a moment (no flag `POP_Init`); nine commits |
| `on_new_monarch` for the countries without a ruler in the history (events called there are lost), and at `define_ruler` | `Vassal_Type` 44 of 44, `AITax_Yearly` 53 of 54, relations and legitimacy modifier of YUA; nine commits |
| a popup is answered by the AI with its `ai_chance`, after the click is over | YUA (`PTM_Politics.005`), CAS (`flavor_spa.8001`); nine commits |
| `decision = X`, `add_ruler_modifier` and `remove_country_modifier` in history files | OTT, HUN, POL, AKG, CHU, SBA |
| the junior of a personal union has its lord's ruler | skills of 19 of 19 |
| `has_monsoon = ...` is false everywhere | 5d0c65be2 only: 130 provinces fit "false", none the climate map, none "always true" |
| nationalism | `Modi_Manpower` 0.1 and 0.9 in two commits |
| `max_manpower` | 697/698 (recon C) |

### Inputs that are rolled in the game
Skills are in the truth file. `infer_inputs.py` recovers personalities, the AI's militarism and feeling of threat, and power projection by
their fingerprint in `Modi_*`, `Tax_Assign*` and `TN_SectorScore`. Several personalities can have the same fingerprint; then any of them gives the same simulation.

### Result
Share of exactly equal cells of the `Modi_*` keys, the ones that depend directly on the modifier model (about 180,000 country and 1,011,000 province cells), with the simulation's own seed:

| simulation | role | iterations | country `Modi_*` | province `Modi_*` |
|---|---|---|---|---|
| 7eebc8bbb | rules developed on it | 50 | 99.98 % | 99.96 % |
| 0e3c3aa4d | rules developed on it | 350 | 99.97 % | 99.84 % |
| 5d0c65be2 | not used for any rule except `has_monsoon` | 350 | 99.97 % | 99.83 % |
| 5d0c65be2, without the fitted inputs | only skills and average autonomy taken from the truth | 350 | 99.72 % | 99.76 % |

Read the first three rows with care: personalities, militarism and threat are recovered from these same keys, so part of that agreement is fitted. The last row is the figure without that.
`Modi_BuildingCost`, `Modi_BuildingTime`, `Modi_RuralSkill` and `Modi_Manpower` are equal in every province of all three. Most province differences follow from the simulation (prices, population), not from the start state.
2d0b8b7ff (seed 402675869) has not been simulated and stays free for a final test; only the loader was compared on it.

The 5d0c65be2 rows are from before the work on local autonomy below; they have not been repeated.

**Local autonomy** drives taxes, power and corruption, so its rules show in the whole simulation. Exactly equal cells and keys that deviate by more than the dice explain, over all keys:

| simulation | | province cells | deviating | country cells | deviating | provinces with another autonomy |
|---|---|---|---|---|---|---|
| 7eebc8bbb | before | 47.3 % | 835 | 85.9 % | 114 | 425 |
| | after | 47.9 % | 714 | 86.2 % | 81 | 135 |
| 0e3c3aa4d | before | 43.9 % | 2009 | 84.7 % | 112 | 1016 |
| | after | 44.4 % | 1777 | 84.8 % | 79 | 726 |

"After" includes the engine's trade range and known countries of the same day. With the autonomy rules alone and everything else equal, 7eebc8bbb went from 835 / 114 to 803 / 100.
After 350 iterations most of the 726 provinces differ because the simulations have drifted apart, not because of an input.

### Rolled rulers (`rulers` of a job)
With a seed, skills are drawn as the sum of two rolls of 0 to 3 for countries without a ruler in the history or with `regent = yes`; that is the distribution in 44 committed
simulations (4,136 rolls per skill). How many personalities a ruler has, the AI's personality, the share of threatened countries and power projection copy the frequencies of a
single save or a single inferred simulation: plausible, not validated. The rulers of a committed simulation could not be derived from its script seed: a search over 3 million generator
steps before the seed with regular spacing found nothing (it was stopped before all spacings were tried).

### Open
- `local_autonomy` of the provinces (`tools/true_autonomy.py`, 7eebc8bbb, before the rules from the saves; not repeated): 135 of 3,116 differ, most of them by the rounding of the stored value or by one rolled personality (`lawgiver_personality`,
  recovered by `infer_inputs.py --run`). Unexplained: ORI +2.2; 2083, 2326, 661 (DLI) +7 to +8; 2360 and 3871 +3; 60 -3; 2069 -7.
- **Observed, no rule known** (the same in three saves of the first day, z0, a0 and b0; shipped as start values): prestige of the HRE's emperor +18 (BOH 24.858) and absolutism of
  HAM 30.032. Effect on the comparison with the game: none that can be measured (two sets of nine full runs with and without them; no figure differs more than by chance).
- **Strongest country of a trade node** (`is_strongest_trade_power`): not computed. The game fixes it on the first day; the default holds the nodes where the start saves agree
  (`trade_top`). Read in the running game it is the same in 101 to 103 of 104 nodes, depending on the start; in `rhein_node` every save names KOL and the game MAI, why is unknown. It counts
  only where the country owns provinces of the node, so another version of the mod gets no country that has left, but may miss a new strongest one. Effect, game 2 with its own dice:
  88, 115, 192 and 213 logged figures off in iterations 5 to 8 with it, 97, 150, 218 and 243 without; too small to show in the figures after 350 iterations.
- **Cost of a step at sea**: about 0.5 % of the pairs of country and province in range are wrong, all near the edge of the range (Dai Viet reaches Aceh in the game, 253 against a range of 250 here).
  Better constants do not help: a search over four of them gained 5 of 323 wrong links on the pairs held back. Tried without finding a pattern: area of the sea province, number of neighbours,
  latitude, listed wind, the positions in `positions.txt`, the centre of the bounding box, exact instead of whole-pixel centres, rounding per step or per half. Not tried: the way from the centre
  to the shared border and on to the next centre.
- One migration step of "Finalise" moves single people more in the provinces of YUA, KOR, DLI and TMN (2,690 of 6.62 million cells, about 240 people); everything else of that step is exact.
- The candidates for rivals come from start saves (`rival_pool`), not from a rule: the game's conditions (distance, strength) are known by name only. A roll gives fewer mutual pairs than the game.
- **One click or several**: the options of events run only when a click is over. `POP_DG.007` gives the provinces the autonomy modifiers `MN_A_*` in its option, so the simulation counts them
  from the second click on, and in a sim of one single click never. Up to iteration 100 game 1 (six clicks) has 9 to 14 % less poll, land and inheritance tax than game 2 (one click). The engine does
  the same: two clicks of 1 and 99 iterations give -12.1 % poll tax (the games: -12.6), without that event -0.2 %. The answers to `PTM_Politics.001` and `.005` (the new ruler of YUA) come after the click too: chattel and alcohol tax
  1 to 2 % lower from the second click on. The saves of a sim in several clicks must be compared with runs from its saves.
- Saves of the first day cover one version of the mod (4fb336787).
- How far the count of figures "within 5 %" can be trusted: two sets of nine full runs with practically the same engine gave 352 and 363 of 395, and 318 and 351 inside the range. Decisions need 18 runs
  or the first iterations, where every deviating figure is a real one.
- `unrest`: exported as the history's value. It only reaches `MN_S*MStrength` (display and missionaries).
- YEM `Modi_TradeSkill` +0.15 (only 7eebc8bbb); ISF war exhaustion; `Modi_TaxMana` of 10 countries in 0e3c3aa4d
  (ARA, FTZ, MAS and others, about +0.1); SHU `Tax_Assign*`.
- `Modi_MilRecovery` off by 0.001 in about 30 countries: their army tradition seems to have moved on by about a year. Not modelled.
- `Stat_NFL` (naval capacity) of some ceded coastal provinces is 10 to 27 % too high (2121, 1053, 680 and others).
- `land_forcelimit` has no confirmed formula: its only reader is the test `treasury` >= 7500.

## Against a whole simulation of the running game
Version 4fb336787, simulated twice in the game itself, with saves on the way and the log of every iteration (about 430 world figures). Of these, 395 are at least 0.05 in size and compared here.

**What the game's own dice give.** The seed of game 2 (one click, 350 iterations) is known: it was one of four candidates that give the same start, chosen because it fits iterations 2 and 3, so
these two are no evidence. With this seed and the rulers, rivals and opinions of its first save, 0, 0, 2, 2, 23, 55, 98 and 130 figures differ in the last digit of the log in iterations 1 to 8. From the save after iteration 1 to the one after iteration 2, 6 of 5,579,922 cells differ. Later the paths part: a single other roll changes everything after it.

**After 350 iterations** (mean of iterations 341 to 350, against game 2, other dice than the game; engine-freeze-1, 16d1733):

| our runs | within 1 % | 2 % | 5 % | 10 % | 20 % | inside their range | median error |
|---|---|---|---|---|---|---|---|
| 10 with the rulers, rivals and opinions of game 2 | 277 | 337 | 375 | 386 | 393 | 365 | 0.46 % |
| 9 with their own rolls, as a user gets them (game 2 left out of the default data) | 223 | 313 | 367 | 385 | 393 | 311 | 0.78 % |

After the freeze, with the three start rules and the port of inland provinces (39b01a2), 18 runs of the first kind have 278, 330, 374, 385 and 393 figures within these limits, 378 inside, median error
0.51 %; nine of the second kind 264, 328, 373, 386, 393, 347 and 0.59 %. That is no difference that can be told from chance; the first iterations are where these rules show.

**The yardstick**: 26 runs from the complete rolls of 13 real starts, two each. One of them held against the runs of the other twelve starts has 356 to 376 figures within 5 % (median 367.5) and 309 to 386
inside their range (median 370.5). The game itself, held against the 24 runs of the twelve other starts in the same way, has 374 and 355. By this count it cannot be told from one of our runs. The rolled
starts have the same medians as the real ones within 5 % for 385 of 395 figures and 0.92 times their spread.

Largest deviations of the first group:

| beyond 10 % | ours against the game (spread of our runs) | what is known |
|---|---|---|
| Mogadishu fuel price | -22 % (3) | from iteration 200 on; in the other game our runs follow it up to iteration 200 within 3 %. Unexplained |
| Malacca fiber, Mogadishu fiber price | -13 % (7), +10 % (7) | |
| Cusco fuel, Mexico raw materials price | +11 % (9), -11 % (11) | vary by as much between runs |
| Delhi food, Paris food price | -11 % (9), -10 % (5) | exact up to iteration 60 to 80, then the sign changes |
| expected income and spending, expected change of wealth | | small remainders of large sums |

**Cell by cell** after 350 iterations, all keys of all provinces and countries that are not 0 on both sides (about 6.6 million; engine-freeze-1):

| | equal | within 1 % | within 5 % | flags | modifiers |
|---|---|---|---|---|---|
| our run with the dice seed of game 2 against the game | 47.9 % | 56.6 % | 73.1 % | 98.5 % | 73.2 % |
| our run with another seed against the game | 47.2 % | 57.0 % | 73.5 % | 98.6 % | 73.1 % |
| the two runs against each other | 47.1 % | 56.4 % | 72.6 % | 98.3 % | 74.1 % |

So the game differs from our runs about as much as they differ from each other. Many of the equal cells are constants or small whole numbers; the share alone would say little without the last line.

**Relations that decide who trades with whom**, against saves of the first day or the running game: overlords (248), transfer of trade power (4) and embargoes (none) equal, wars too (268
pairs; the script ignores them while it simulates);
knowledge of each other 137,430 of 137,714 pairs and none too many; strongest country 101 to 103 of 104 nodes; trade range see the rules above. Opinions are rolled.
**Engine figures**: in the save after 350 iterations 647 of 676 keys made from engine figures and modifiers are equal in every country and province; the other 29 follow the course of the simulation,
apart from the war exhaustion of ISF and the tradition of JOD.

**From a save, without the wealth buffer.** Until iteration 80 the script pulls all wealth back to the start values and hides small errors. Runs from the save at iteration 100 (five, 6ef08c5) and 150
(three, 7253786) against the continuation in the game, the last ten of 50 iterations: within 1 % 316 and 345 figures, 2 % 358 and 375, 5 % 389 and 389, 10 % 394 and 393; median error 0.30 and 0.20 %.

**By province, two real games.** Commercial buildings of 775 provinces, three runs each of 4fb336787 and of the committed simulation of 0e3c3aa4d (7253786): root mean square of ln(ours / game) 0.23 and
0.26; between the two real games it is 0.27. The part of our error that repeats in both games is 0.17: PAS and PTE are too small, SND somewhat, and naval goods are 11 to 16 % too cheap in five nodes of
America and 18 % too dear in the Middle East.

## The whole simulation

Four committed simulations, each repeated with its own seed and its inferred rolls, and four more times with other seeds. The second group is the yardstick: **the same script with
other dice never gives the same numbers either**, so a deviation means something only when it is larger than that. `tools/spread.py` makes these tables, `tools/validate.py` the ones by
subsystem. 7eebc8bbb and 0e3c3aa4d were used to find rules; ae15cecaf and d47c39ef4 were run at the end; no rule was changed because of them. 2d0b8b7ff has not been simulated.

### Sims made after the freeze
85fba2520 is Corlis' sim of the crop rework (script of bf550d4a1), d1b8381a1 the one of 4831ce865, both committed on 25 December 2026, after the engine was frozen. Nine runs each as a user gets them (own rulers, rivals and dice),
44 world totals (`tools/validate.py`), and the distance per province divided by that between two of our own runs (`tools/spread.py`, median of 71 keys):

| sim | engine | within 5 % | within 10 % | inside our range | median error | per province |
|---|---|---|---|---|---|---|
| 85fba2520 | 0.1.0 | 41 | 43 | 43 | 1.55 % | 1.01 |
| 85fba2520 | 0.1.1 | 44 | 44 | 44 | 0.66 % | 1.02 |
| d1b8381a1 | 0.1.0 | 43 | 43 | 44 | 0.94 % | 1.08 |
| d1b8381a1 | 0.1.1 | 42 | 43 | 43 | 0.97 % | 1.08 |

The outliers of the second are the price of exotics (+16 to +18 %, inside our range) and once raw materials (-6 %). 0.1.1 is not told apart from 0.1.0 by these totals; its rules show in the first iterations.

### Is the machinery exact?
Yes, as far as it can be isolated. The Mapuche (trade node of Chile: 3 provinces of theirs, 8 without a state) trade with nobody, so nothing that is
slightly wrong elsewhere reaches them:

| simulation | iterations | equal cells there, original seed | another seed |
|---|---|---|---|
| 7eebc8bbb | 50 | 99.98 % | 59 % |
| 0e3c3aa4d | 350 | 99.96 % | 57 % |
| ae15cecaf | 350 | 99.96 % | 51 % |
| d47c39ef4 | 350 | 99.96 % | 58 % |

(all keys that the loop writes, cells that are 0 on both sides not counted). 350 iterations of population, production, prices, taxes and dice come out digit for digit, on versions the
engine was not developed on. In 7eebc8bbb the same holds for Colombia (2 provinces of CBS, 26 without a state, 99.98 %). Everything written before the loop is equal too, except `MN_S*MStrength` (unrest, see above).
So what differs elsewhere comes from inputs that are not quite right (last section), carried around the world by trade and amplified: whether a town becomes a centre of trade is a
threshold, and a centre attracts commerce. That is why commerce and burghers scatter most.

### World totals
Measured with the engine of commit cd7e8c2 and rolls inferred with it. In each cell: error of the world total (mean of our five runs against the game), in brackets the range of our own five runs, **out** when the error is larger than that range; then the
mean deviation per province, in brackets the same between our own runs.

| | 7eebc8bbb (50) | 0e3c3aa4d (350) | ae15cecaf (350) | d47c39ef4 (350) |
|---|---|---|---|---|
| people | +0.0 % (0.0) / 0.000 (0.000) | +0.0 % (0.0) / 0.000 (0.000) | +0.0 % (0.0) / 0.000 (0.000) | +0.0 % (0.0) / 0.000 (0.000) |
| residents | -0.0 % (0.0) / 0.003 (0.003) | -0.0 % (0.0) / 0.005 (0.003) | +0.0 % (0.1) / 0.005 (0.003) | +0.0 % (0.0) / 0.004 (0.003) |
| burghers | +0.1 % (0.1) / 0.056 (0.025) | +0.6 % (0.7) / 0.230 (0.102) | +1.0 % (1.5) / 0.229 (0.095) | +0.1 % (1.2) / 0.192 (0.081) |
| wealth, all classes | +0.3 % (0.3) / 0.027 (0.013) | -0.4 % (0.5) / 0.049 (0.033) | +1.0 % (1.1) / 0.074 (0.038) | -1.2 % (1.2) / 0.048 (0.035) |
| wealth of peasants | +0.1 % (0.3) / 0.020 (0.010) | -0.3 % (0.5) / 0.028 (0.019) | +1.7 % (1.7) / 0.075 (0.031) | -0.7 % (0.7) / 0.027 (0.021) |
| wealth of residents | -0.3 % (0.4) / 0.032 (0.020) | -2.7 % (4.5) / 0.068 (0.042) | +1.3 % (6.5) / 0.058 (0.054) | -4.0 % (6.7) / 0.073 (0.057) |
| wealth of nobles | +0.5 % (0.3) **out** / 0.031 (0.015) | -0.9 % (0.5) **out** / 0.055 (0.038) | +1.0 % (1.4) / 0.083 (0.045) | -1.5 % (1.3) **out** / 0.055 (0.042) |
| wealth of burghers | +1.4 % (0.9) **out** / 0.081 (0.040) | -1.7 % (3.2) / 0.182 (0.109) | +2.2 % (3.7) / 0.175 (0.105) | -2.5 % (4.4) / 0.183 (0.124) |
| wealth of clergy | +0.4 % (0.3) **out** / 0.040 (0.023) | -1.4 % (0.9) **out** / 0.058 (0.042) | +0.6 % (0.7) / 0.073 (0.042) | -2.9 % (2.1) **out** / 0.063 (0.044) |
| income of residents | +0.1 % (0.7) / 0.044 (0.039) | -3.9 % (5.1) / 0.074 (0.056) | +2.0 % (6.3) / 0.063 (0.062) | -3.4 % (6.9) / 0.085 (0.072) |
| income of burghers | +1.5 % (0.5) **out** / 0.113 (0.081) | -2.3 % (3.6) / 0.180 (0.126) | +1.6 % (4.4) / 0.174 (0.121) | -2.4 % (2.5) / 0.191 (0.145) |
| food fill of peasants | +0.9 % (0.4) **out** / 0.027 (0.017) | +0.3 % (0.5) / 0.027 (0.020) | +1.6 % (0.7) **out** / 0.032 (0.018) | +0.1 % (0.5) / 0.028 (0.024) |
| food fill of residents | +1.8 % (0.5) **out** / 0.047 (0.029) | +0.3 % (0.9) / 0.024 (0.016) | +3.5 % (3.1) **out** / 0.048 (0.028) | -0.6 % (2.1) / 0.036 (0.028) |
| price 1 (food) | -0.4 % (0.5) / 0.042 (0.016) | -1.1 % (2.0) / 0.088 (0.056) | -4.6 % (2.4) **out** / 0.174 (0.066) | -1.7 % (4.7) / 0.094 (0.075) |
| price 2 (salt) | +0.0 % (0.4) / 0.023 (0.013) | -4.0 % (8.5) / 0.070 (0.049) | +1.1 % (2.6) / 0.034 (0.023) | -0.4 % (2.9) / 0.040 (0.038) |
| price 4 (fibre) | -1.1 % (0.3) **out** / 0.037 (0.014) | -0.2 % (1.9) / 0.082 (0.030) | -9.9 % (4.5) **out** / 0.104 (0.043) | -0.7 % (7.2) / 0.076 (0.057) |
| price 5 (fuel) | -0.3 % (0.3) / 0.019 (0.009) | +3.7 % (3.1) **out** / 0.053 (0.027) | +4.7 % (3.8) **out** / 0.056 (0.030) | +1.0 % (4.2) / 0.032 (0.035) |
| price 6 (raw materials) | +0.0 % (0.8) / 0.029 (0.016) | +1.1 % (4.6) / 0.061 (0.039) | +6.2 % (4.3) **out** / 0.097 (0.043) | +1.9 % (6.5) / 0.060 (0.039) |
| price 9 (exotics) | -1.4 % (1.7) / 0.036 (0.023) | -3.9 % (2.7) **out** / 0.061 (0.035) | -0.0 % (5.1) / 0.039 (0.037) | -8.1 % (4.3) **out** / 0.091 (0.043) |
| price 10 (timber) | -0.4 % (0.3) **out** / 0.029 (0.010) | +1.1 % (2.4) / 0.047 (0.020) | +2.8 % (3.1) / 0.037 (0.029) | -0.0 % (3.1) / 0.026 (0.025) |
| price 21 (consumer goods) | +0.2 % (0.3) / 0.024 (0.012) | -2.7 % (5.2) / 0.060 (0.036) | +0.6 % (6.7) / 0.039 (0.043) | -3.3 % (5.5) / 0.048 (0.038) |
| price 22 (military) | -0.8 % (0.8) / 0.025 (0.022) | -4.1 % (3.4) **out** / 0.057 (0.033) | -0.1 % (4.4) / 0.039 (0.037) | -4.5 % (5.1) / 0.066 (0.040) |
| price 23 (naval) | +0.4 % (1.1) / 0.031 (0.024) | -2.8 % (1.5) **out** / 0.074 (0.044) | +8.3 % (6.9) **out** / 0.098 (0.061) | -2.2 % (4.4) / 0.054 (0.046) |
| price 24 (industrial) | +0.1 % (0.4) / 0.027 (0.019) | -2.7 % (2.3) **out** / 0.050 (0.030) | +5.5 % (5.5) / 0.065 (0.045) | -3.4 % (5.3) / 0.057 (0.044) |
| price 25 (luxury) | +0.1 % (0.2) / 0.015 (0.014) | +1.1 % (5.6) / 0.057 (0.036) | +0.3 % (1.1) / 0.026 (0.026) | +4.7 % (6.7) / 0.064 (0.046) |
| price 41 (knowledge) | -0.2 % (0.3) / 0.023 (0.020) | -1.1 % (0.8) **out** / 0.038 (0.026) | +0.7 % (2.1) / 0.030 (0.029) | -1.7 % (1.3) **out** / 0.032 (0.027) |
| supply of food | +0.9 % (0.6) **out** / 0.051 (0.024) | +0.9 % (1.4) / 0.083 (0.062) | +2.7 % (1.3) **out** / 0.081 (0.060) | +0.8 % (2.7) / 0.080 (0.061) |
| demand for food | -0.2 % (0.2) / 0.024 (0.015) | +0.6 % (0.2) **out** / 0.042 (0.030) | +2.5 % (1.5) **out** / 0.051 (0.030) | -0.5 % (1.0) / 0.043 (0.035) |
| agriculture | -0.1 % (0.4) / 0.013 (0.008) | +0.0 % (0.5) / 0.021 (0.016) | +0.3 % (0.3) / 0.021 (0.014) | -0.5 % (0.5) / 0.022 (0.017) |
| forestry | +0.1 % (0.1) / 0.012 (0.007) | -0.6 % (1.0) / 0.061 (0.040) | +0.4 % (1.1) / 0.038 (0.026) | +0.2 % (0.6) / 0.059 (0.041) |
| mining | +0.5 % (0.2) **out** / 0.032 (0.021) | +2.9 % (1.4) **out** / 0.122 (0.080) | +1.4 % (2.7) / 0.073 (0.052) | +3.4 % (3.8) / 0.117 (0.082) |
| fishery | -0.0 % (0.2) / 0.014 (0.007) | +1.5 % (1.3) **out** / 0.084 (0.051) | -1.4 % (2.5) / 0.061 (0.039) | +0.4 % (3.3) / 0.075 (0.051) |
| workshops | -0.1 % (0.3) / 0.023 (0.016) | -0.3 % (1.8) / 0.065 (0.043) | -1.9 % (2.9) / 0.056 (0.037) | -3.8 % (4.5) / 0.076 (0.051) |
| commerce | +0.9 % (0.9) / 0.141 (0.085) | -0.5 % (1.0) / 0.307 (0.178) | +0.8 % (2.9) / 0.288 (0.158) | +0.4 % (1.1) / 0.282 (0.166) |
| academies | +0.2 % (0.3) / 0.037 (0.035) | +0.2 % (1.3) / 0.057 (0.052) | +2.0 % (1.7) **out** / 0.058 (0.051) | -1.2 % (1.5) / 0.057 (0.053) |
| development | +0.5 % (0.5) / 0.027 (0.016) | -0.4 % (0.4) / 0.047 (0.027) | +0.4 % (0.7) / 0.066 (0.034) | -0.4 % (0.7) / 0.042 (0.028) |
| tax | +0.8 % (0.9) / 0.071 (0.055) | -0.5 % (0.8) / 0.126 (0.084) | +0.0 % (1.4) / 0.135 (0.092) | -0.2 % (2.5) / 0.116 (0.091) |
| manpower | +0.2 % (0.7) / 0.047 (0.040) | +1.8 % (1.4) **out** / 0.100 (0.086) | +1.0 % (1.4) / 0.094 (0.081) | +0.5 % (2.9) / 0.091 (0.084) |

How to read it:
- **Population, land use, workshops, food supply and most prices** are right to about 1 to 4 % in total, and mostly inside the range of the dice: 36 of the 152 figures are outside of it. With the engine before
  the rules for subjects and new monarchs it was 53.
- **Per province**, the deviation is 1.5 times what other dice do (median over these 152 figures). A single province is not a forecast, neither here nor in the game.
- **Burghers and commerce**: totals are right to about 1 %, inside the range of the dice. Per province they are the weakest figures: 0.2 to 0.3, twice what the dice do.
- **Prices of single goods** can be off by more in one simulation: fibre 10 %, exotics 8 %, naval goods 8 %, raw materials 6 %, each outside the range of the dice.
- In a comparison of two variants most of this cancels out, because both sides carry the same errors; the noise of the dice does not (run several seeds).

### Known deviations
- China in simulations of 350 iterations had 4 to 5 % too many roads and too little state property. **Solved**: Dali becomes a vassal of the Yuan when Lingnan falls, before the simulation starts.
  Now: roads +0.0 to +0.4 %, the state's share of farmland +0.4 to +0.5 %, `Tax_AssignADM` 0 in the same provinces, `StatePropertyPercCap` of YUA -0.6 to -1.7 % (was -9 %).
- **Centres of trade**: 131 provinces of 0e3c3aa4d have another rank than in all our runs, where 24 to 48 would be expected from dice (7eebc8bbb: 11, expected 3 to 5).
- `Modi_MilRecovery` is off by 0.001 in 37 countries, and with it the manpower figures `*_MPPerc` in their last digit.
- What else is in the committed files and not in our result: next section.
- The flag `foo` in POP_Init is a filler of MEIOU's exporter; our export writes it too.

### Speed
0e3c3aa4d on one core of a Ryzen 7 5800X, desktop in use: 350 iterations in 127 s (median 0.35 s, the iterations that reassign trade take up to 0.8 s), start 3 s, "Finalise" 0.4 s,
about 0.9 GB of memory. Runs in parallel hardly disturb each other: 0.34 s per iteration alone, 0.37 s with four, 0.38 s with six at the same time (60 iterations each). The simulation
is single-threaded on purpose; use the cores for more seeds. The game needs about an hour for the same.

## POP_Init export

The download "POP_Init" (`tools/popinit_export.py`) replaces a simulation in the game: the files go to `src/events` of the same version (with the changed numbers, if the run had any), the mod is built,
"Play" loads them. `tools/export_check.py RESULT SRC --ref SHA` checks a file and compares it with the committed one in everything but amounts.

### The file
| checked | how | result |
|---|---|---|
| the writer | committed state of four versions -> result folder as the engine writes it -> export | the committed bytes, all four; `popinit.py roundtrip` the same |
| form | ASCII, one kind of line end, braces, only the macros `_v _pf _cf _pm _pmh _ppm _ppmh _cm _cmh`, three decimals inside EU4's range, no zero, nothing twice, variables sorted, every variable known | no complaint for the four versions; `tests/test_export.py` breaks files in 15 ways and each is found |
| parsers | engine's own parser with the macros expanded, `tools/startstate.py` | read completely |
| names | every modifier is defined in the version | yes |
| rows | 4,027 provinces and 1,119 tags | the same in the same order |
| files | as many as the script loads (three): never one too many, which nobody would load, never one too few, which would leave an old one in place | 49.1 + 49.2 + 37 to 40 MB, like the committed ones |

### What is in it, compared with the committed files of 7eebc8bbb, 0e3c3aa4d, d47c39ef4, ae15cecaf
Amounts decide whether a cell exists (0 is not written) and which bits of a sum (`Stat_TaxVal_0.64`) are there. That differs as between two simulations with other dice: in 0e3c3aa4d
98.5 % of the province cells and 99.8 % of the country cells of the committed file are in the export too. What remains besides amounts, complete:

| difference | cause | in the game |
|---|---|---|
| order of flags in a block | the game's own order | no meaning |
| order of modifiers in 7 of 10 blocks | order of being added, the same rule here; it follows the amounts | no meaning |
| flag `became_great_power_flag` missing in 8 countries | the game ranks the great powers at the start | only read by the event that sets it; a new game sets it again |
| flag `Had_Heir` missing in DAP FER MAN RIM SAK, and in up to one more country that rolled an heir | heirs the game makes up | "Play" sets it again for every country |
| flag `AITax_Yearly` too much in BIK | not understood | "Play" sets it for every country |
| flag `ce_area_owner` too much in LNG | a country that no longer exists | none |
| flag `cotton` too much in 1149, 3588, 3589 | empty provinces, not understood | their numbers are equal |
| 4966 (empty, Siberia) has farming, in the game it has none | start condition of one province, not understood | one province |
| `Diplo_Econ_Strength` of AAA | needs `monthly_income`, which the engine does not have | "Play" sets it again |
| `TopBar_Autonomy` of MAP | display of the player's country | "Play" sets it again |

Until this check the export also lacked `Vassal_Type` (44 countries), `Pol_*` (90 values), `AITax_Yearly`, `Had_PU`, the relations of the Yuan with their estates, `no_worthy_heir` and others. They
are rules now, not patches of the file: see "Rules" and "The whole simulation". Two of them would have been felt: `Pol_*` decide which government reforms can be chosen, and the -15 of the Yuan's
relations stays in the game.

### What "Play" does with it
Read in the script of 0e3c3aa4d, and with a list of the first access of `POP_StartUp.018` to `.022`, `distance_calc.1`, `POP_DG.001`, `AI_Tax.005` and the other events to every key:
- 1,870 keys are written before they are read: their exported values do not matter. 429 are read first. **All of them are in the export**, in all four versions.
- 3,400 keys are not touched on the first day. They are the state the yearly census goes on with (prices, stocks, wealth, buildings).
- `.018` sets the infrastructure ranks to 0 and clears the university flags, before the files are loaded; `distance_calc.1` sets all coordinates again.
- Tax flags, rights and privileges, trade modifiers and `POP_Init` flags come from the files. A country without the flag `POP_Init` would be set up as a new one: the same 698 countries have it.
- Not in the file and not in MEIOU's own either: treasury, autonomy, development, armies, buildings. "Play" makes them from the keys.
- **Rulers.** A new game rolls its own rulers for the countries without one in the history. Every `Ruler_*` and `Modi_*` key that depends on a ruler is written again by `.019` or `.020`, for the
  new rulers. Two values are read earlier, once: `Ruler_SkillMIL` by `cb_types.1` and `Ruler_Impact` by the ruler's own calculation. What the exported simulation's rulers did to taxes and trade over the
  iterations stays, as with a simulation in the game, whose rulers are not those of the next game either.

### In the game
The files of a run of 0e3c3aa4d were put into `src/events` and loaded by EU4: no error in error.log, 95.4 % of 6.27 million province values unchanged after "Play", and the game ran past its first census (January 1358) with
wealth and population within 0.1 %.
