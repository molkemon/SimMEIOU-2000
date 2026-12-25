# Recon C: values the engine computes

Ref `origin/v3.0-ProjectionFix`. Complements A (semantics) and B (start state). Labels: **[data]** = checked against the committed
POP_Init (P, HEAD = "new SIM" 0e3c3aa4d, 699 countries, 3116 populated provinces) or a day-0 "Play" save (S); **[code]** = read in script;
**[assumed]**. Coverage: a parameter-aware crawl of all 91 events, so names built from `$type$` / `$Autonomy$` are resolved.

## 0. Corrections and additions (found while building `engine/src/world`; they win over the text below)
- **Two monthly steps run before any script**, with the history's reforms, ideas and modifiers, but without the bonus of institutions: tradition starts at 5 + 2 * skill of the
  history's ruler (MIL, DIP; 3 without one) and decays by 5 % a year; prestige (5, 10 less for a subject), legitimacy, horde unity, devotion move by a twelfth of their yearly
  modifiers (100 -> 99.8); absolutism is cut to `max_absolutism`; war exhaustion falls by 0.1 in peace; being ahead in a technology gives 0.05 innovativeness, reaching the highest one by history 3.
- **Stability is 0 at the start**, not 1: the +1 of a played save comes from Play. **Rank**: 2 when the history gives none, 6 for the emperor of the HRE. Celestial emperor: no FC faction.
- **Reforms**: one whose `potential` or `trigger` is false is gone at the start (settled tribes lose Identity1/2 by `NM_Ratio`); `effect` runs only for reforms the script adds.
- **Ships are not 0** (3.3): `naval_forcelimit` = whole number of (3 + modifiers); `StartUp_InitNavy` builds ships at setup and iteration 5, if the technology enables one. Light ships and
  galleys count in `TN_SectorScore`. What looked like 0 were countries too small or too early for one.
- **`average_autonomy`** (3.3): a cached mean that the game computes again when a country gets a ship; that explains the coastal values. All others keep a start value: 0, or what `ProvConquest` (30) and
  missing cores (75) set as a minimum. A rest of 2 to 14 points in about 60 countries is still unexplained, so these come from the inverted table.
- `power_projection` (AI rivals 1 to 3, great powers up to 25) feeds `global_trade_power`: an input. Source of `development_cost` -0.10: `free_city_in_hre`.
- `nationalism`: the history's entries are capped at `MAX_NATIONALISM` (10); a province ceded to a country without a core gets `YEARS_OF_NATIONALISM` (75) + the terrain's years.
- `opinion` at the start is a rule for 98 % of all pairs: same religion 25, heretic -25 or -40, heathen -50 (republics and dictatorships 10 / -5 / -20 / -10), 10 less with a common border.
- **`min_local_autonomy` is the floor whenever autonomy is changed**, and ceded provinces are territories (`territory_core`, 50) unless the new owner has a state in the area: all ceded Chinese
  provinces have exactly 50 in the truth.
- **More sources of autonomy**: `national_defense`, `republican_tradition` beside `horde_unity`, `Pol_Provincial3` without effect, `define_ruler` = legitimacy 50: docs/VALIDATION.md. KOR's autonomy
  is `Pol_Provincial3`; only its build time stays unexplained.
- `DLI` (section 8.5) is a subject whose overlord dies in the cession: script, not engine.

## 1. Short version
1. POP_Init stores the last iteration's `Modi_*` keys. A small interpreter running the real `Modi_*` script on my modifier model reproduces them, so
   the model is proven key by key, not guessed.
2. Of the 88 exported engine values only **about 18 `modifier:` totals change inside the loop**, all through event modifiers that the script itself adds. The rest are
   constants of the start state. `modifier:x` = sum of a fixed source list, exact in 3-decimal fixed point (section 2).
3. Four values do **not** follow the state while the game is paused: `average_autonomy`, `army_size`, ship counts, the dominant faction (section 3).
4. MN_A_* (minority autonomy) is in P but was **not** active during the loop. Applying it early raises autonomy by 7-15 points everywhere.
5. Ruler personalities (84 kinds, 12 of them matter) are rolled at every game start for most countries: S and P disagree
   for that reason in up to 246 of 699 countries. Validation must take the rolls as input, or infer them from P (section 5).

## 2. How `modifier:x` is computed [data]
`total = sum over sources of trunc3(value * trunc3(scale))`. Scale and product are both truncated to 3 decimals, then added. (Removes the 141 off-by-0.001
residuals of a float sum in manpower_recovery_speed.) Technology levels are left out, but `ahead_of_time` counts.

Country sources and scale:

| source | scale / rule | status |
|---|---|---|
| static `base_values` | 1 | data |
| `stability` | s (sim: 0 for nearly all; S shows +1, that is from Play) | data |
| `negative_stability` | s itself, negative, only if s < 0 (so `production_efficiency 0.005` is a malus) | data |
| `corruption` | c/100. Sim value = `StartingCorruption` + `Ruler_CrptImpact` cut to 0.1 | data: `Modi_TaxMana` exact for 603/699, rest personalities |
| `war_exhaustion`, `inflation` | value | data / assumed (inflation is 0) |
| `prestige`, `absolutism`, `army_tradition`, `power_projection`, `innovativeness` | value/100 | data; power projection fits to 0.002, innovativeness assumed |
| `legitimacy`, `horde_unity` | (value - 50)/100, **not** /50 | data |
| `devotion` | (value - 50)/100 | data (49 provinces) |
| `republican_tradition` | value/100 | data |
| `states_in_hre` | number of member states, emperor only | BOH shows 0.882 = 118 members if its rank is 3 or more; one country, assumed |
| government reforms | `modifiers` of every reform in the stack | data |
| government rank | entry of the rank. In the sim the **history** rank (1 if none); ranks of titles come only with Play | data, except `Pol_NominalEmpire` tags CXC GCC GMR DLI ...: 8 countries behave as rank 2 |
| national + group ideas | `start`, each unlocked idea, `bonus` when complete. An idea name defined twice uses the **first** definition in file order (`children_of_corn_idea`: 37 countries) | data |
| `ahead_of_time` (adm/dip/mil) | 1 when the tech's year is after 1356 (tech 16 = 1360 and up) | data (72 countries) |
| religion `country`, second religion `country_as_secondary` | 1 | data |
| institutions `bonus` | embraced ones | data (Legalism, Meritocracy) |
| dominant faction `modifier` | see 3.4 | data |
| ruler personality | 1 | data |
| event modifiers | 1 each | data |

Province sources used by the sim: `city` (`local_production_efficiency` -10, `local_autonomy` 1.8), `local_autonomy` (LA/100), `nationalism` (years), `occupied`, `non_core`,
culture (`same_culture_group` or `non_accepted_culture`, nothing for primary/accepted), climate (`tropical`, `arctic`, `arid`: `local_build_cost`), event modifiers. A trade
good's `province` block exists too, but day-0 goods are `smm_default`/subsistence and give nothing. Terrain, buildings, great projects, edicts, subject types, policies,
advisors, triggered modifiers and trade centre levels contribute nothing to any value the sim reads at 1356.

Result against P: `Modi_BuildingCost`, `Modi_BuildingTime`, `Modi_RuralSkill`, `Modi_ResourceSizeIneffic`, `Modi_Manpower` equal in all 2819 provinces tested
(YUA area excluded because it changes owner), `Modi_TaxMana` in 2805,
`Modi_UrbanSkill` in 2748 (61 of the 71 misses are one script condition, `same_trade_node_as`, that my interpreter did not have; same for `Modi_ExtractionMax`).

## 3. State behind the values

### 3.1 local_autonomy: exact, and the most used engine value
Loop end: `Tmp = modifier:local_autonomy + owner modifier:global_autonomy`, `/1.5`, added in steps of 0.1. The static `local_autonomy` gives -1.5 * LA/100, so the
province lands in one step on `LA = clamp(0..100, (S + G)/1.5 * 100)`, S and G without that static. Checks: S 2698 of 3116 within 0.15 (rest: horde unity, legitimacy and
privileges that Play changes afterwards); P via `Stat_NFL` of 237 harbour provinces: 192 within 0.5, 223 within 1.5.
- `min_local_autonomy` (30 for ProvConquest, 75 non-core) is not applied by itself while paused (34 provinces of S sit below it), but it is the floor of every `add_local_autonomy` / `set_local_autonomy`: see section 0. [data]
- `add_local_autonomy` clamps to 0..100. Province flags `add_local_autonomy_10..100` add on top each iteration.
- Changing terms: `Stat_LAVal_*` (every iteration), `Stat_CE_*` (CE_Main at iter 5, 10, 20 ...), `Privilege_*`, `ProvConquest`, culture. `Sim_Mod` (-0.60) for YUA DLH FEZ MAD.
- `MN_A_*`: without it the P check hits, with it every province is 7.3 / 12 / 14.7 too high. Cause: the option of hidden event POP_DG.007 is deferred to the end of the click (A, 4.3).
- Readers: tax cost and loyalty divider, `Stat_NFL`, tariffs, `Admin_SetDemand`, `Prov_PowInit` (class power), `Tax_Centralized` (>= 99), unrest in Finalise.

### 3.2 Values that are fresh
| value | formula | check |
|---|---|---|
| `max_manpower` | max(1, sum of `local_manpower` of owned provinces). `BASE_MP_TO_MANPOWER` is 0. Provinces held by an enemy give 0 | P: 697 of 698 to the last digit, S: all but the occupied ones |
| `manpower` | after `MP_LossGainRecalc` equal to `max_manpower`; `MP_MP` = that + `MP_RaisedReg` | same |
| `base_tax/production/manpower`, `development` | written by `Dev_Set` (whole numbers) | S |
| `province_trade_power` | proportional to sum of `province_trade_power_value` (`Stat_TPVal_*`) * (1 + modifiers). Not zero, not stale | picks the right `TN_SectorCent` in 535 of 543 sectors |
| `trade_value` | sum of `TN_TradeVal_*` (Finalise only) | code |
| `num_of_merchants` | sum of `merchants` (`Stat_Merchants_*`) | `TN_SectorScore` |

### 3.3 Values that do not move while paused
- **`army_size` = 1** for 693 of 699 countries, 0 for BRT ISF MHR MNH OIR ORO, in every one of 20 POP_Init versions since 2024, although `StartUp_InitArmy` runs at iter 5. The one
  regiment is the engine's own start unit (fits BYZ's army in S: forcelimit 3.8 - 1 = 1 cavalry + 1 infantry spawned, 3 regiments). Either the count or `land_forcelimit` is cached; the result for the script is the same.
- **ship counts = 0**: `TN_SectorScore` matches with 0 ships (580 of 699 within 0.03 before power projection, coastal countries included).
- `num_of_mercenaries` 0, `artillery_fraction` 0, `num_of_loans` 0, `land/naval_maintenance` 1 (not even read when `POP_Sim` is set).
- **`average_autonomy`** (tax mana of the AI, `* (1 + 0.005 A)`): inverting `Tax_Assign*` gives the same A in all four P versions tried, 0 for more than half of the countries with a
  readable value, and unrelated to their true autonomy (Kongo 0, true ~80; Livonian Order 83; ANC 26; YUA 60 from all three mana types). So it is a cached figure from
  before the loop. Its origin is **not solved**: it moved between November and December in coastal and Mexican countries, so something in setup feeds it. In S it is the
  plain mean of the provinces' autonomy, truncated.

### 3.4 Dominant faction [data]
`top_faction` of S (1-based over all factions in file order: 4 CL, 5 NO, 6 BU, 7 BG, 8 TR) decides whose modifier counts. It is chosen once at game start: largest `FC_x_influence` total from ideas and
reforms, ties go to FC_BU (order BU NO CL BG TR). In practice: aristocracy ideas or French feudalism (FRA) = NO, plutocracy or malayan ideas = BG, civic religion = CL, else BU; YUA none.
The influences written by `FC_Census` do **not** change it: countries with TR on top still have `land_maintenance` 1.0 and `build_cost` -0.10 from BU. Effects: BU
`build_cost` -0.10, NO/CL `global_autonomy` +0.05, BG `trade_efficiency` and `global_trade_power` +0.10. `faction_influence` compares whole numbers and feeds only
`Stat_Legitimacy` modifiers, which nothing reads.

## 4. Every value the script reads

Impact 5 = drives the economy everywhere, 1 = marginal, 0 = display or write-only. "loop" = changes during the loop.

| value | goes to | impact | model |
|---|---|---|---|
| `local_autonomy`, `modifier:local_autonomy`, `modifier:global_autonomy` | 3.1 | 5 | exact, loop |
| `modifier:local_production_efficiency` | `Modi_UrbanSkill` -> output of all urban sectors | 5 | exact, loop (`PN_*`) |
| `modifier:production_efficiency`, `global_trade_goods_size_modifier`, `center_of_trade_upgrade_cost` | urban, rural, trade skill | 5 | constant + `Privilege_BGLicensing3` |
| `modifier:trade_goods_size_modifier` | rural skill | 4 | constant (0 today) |
| `modifier:local_build_cost`, `build_cost`, `build_time`, `local_build_time` | cost and speed of infrastructure and buildings | 4 | exact, loop (`preeminent_*_city`) |
| `ADM` `DIP` `MIL` | tax mana `12*(skill+5)`, capped 20..40 | 5 | constant: history, 93 countries random |
| `average_autonomy` | same | 3 | per-country table inverted from P (floor: any A that still caps) |
| `modifier:all_power_cost`, `expand_administration_cost`, `local_gold_depletion_chance_modifier` | `Modi_TaxMana`: price of every tax | 4 | constant + `Privilege_CLImmunity3/4` |
| `modifier:administrative_efficiency` | `Tax_AdminEffic` | 4 | constant + privileges |
| `modifier:envoy_travel_time`, `movement_speed_onto_off_boat_modifier` | `Modi_CE`, `Modi_CEEmbark` | 4 | constant |
| `modifier:trade_efficiency`, `global_trade_power`, `num_of_merchants`, ship counts | `TN_SectorScore` (efficiency and power squared) | 4 | constant, merchants loop |
| `opinion`, `has_opinion`, `alliance_with`, `trade_embargo*`, `transfers_trade_power_to` | trade partner weight `(2.01 + 0.005*(oAB+oBA))^2`, 0..16 | 4 | constant table from a start save |
| `province_trade_power`, `base_production` | which province is the sector centre | 3 | exact, loop |
| `modifier:province_trade_power_modifier`, `global_prov_trade_power_modifier` | trade centres | 3 | constant (nationalism, absolutism, ideas) |
| `max_manpower`, `manpower` | `MP_MP`, military upkeep | 3 | exact, loop |
| `modifier:manpower_recovery_speed`, `reinforce_cost_modifier` | `Modi_MilRecovery`, `Modi_MilRecruit` | 3 | constant + `Rights_NOSer4-6` |
| `modifier:land_maintenance_modifier` | `Modi_MilTrain` | 3 | exact; the script subtracts its own `Mil_Maint_*` again |
| `army_size`, `development` (POP_Census.0024, SYS_Pulse.005) | share of manpower in the field, misc expenses modifier | 2 | 1; exact |
| `stability`, `war_exhaustion`, `dip_tech`, `mil_tech`, `has_institution`, `has_idea`, `has_reform`, `corruption` | births, deaths, risk, tech factors | 3 | constant after setup |
| `nationalism` | `Modi_Manpower`, loyalty | 2 | constant (0 almost everywhere) |
| `modifier:development_cost`, `local_development_cost*`, `development_cost_modifier` | resource size, extraction maximum | 2 | constant (19 free cities) |
| `trigger_value:absolutism`, `revanchism` | state property, burgher power, loyalty | 2 | constant; revanchism 0 |
| `treasury` >= 7500 with `land_forcelimit` >= 35 | cuts tax mana | 1 | never true in P (YUA's three mana values fit without it); keep a counter that warns |
| `land_forcelimit`, `naval_forcelimit`, `modifier:cav_to_inf_ratio` | `StartUp_InitArmy/Navy` only | 0 | needed only for unit spawning, which has no reader |
| `modifier:local_core_creation` | DiploAnnex, reads back its own modifier | 1 | exact |
| `modifier:tolerance_heretic/heathen`, `global_missionary_strength`, `local_missionary_maintenance_cost`, `unrest`, `religion` | `MN_Missionary` keys at setup | 1 | constant, section 2 rule |
| `prestige`, `num_of_cardinals`, `piety` | papacy keys at setup | 1 | constant |
| `discipline`, `land_morale`, `naval_morale`, `ship_durability`, `navy_tradition`, `monthly_income`, `average_unrest`, `army_size` in `Diplomacy_Do_Yearly` | `Diplo_*` keys: stored in POP_Init, never read by the sim | 0 | any plausible value; the only cells of P that need `land_morale` etc. |
| `modifier:FC_*_influence` | `FC_x_Inf`, faction display | 1 | constant + privileges |
| `average_home_autonomy`, `AtlasBudget_*`, `TopBar_*` | display | 0 | skip |

### Modifier totals that change in the loop
`local_autonomy` (Stat_LAVal, Stat_CE, later MN_A), `global_autonomy`, `administrative_efficiency`, `production_efficiency`, `expand_administration_cost`, `FC_{BG,BU,CL,NO}_influence`,
`tolerance_*` (all from `Privilege_*_mod`), `manpower_recovery_speed` (`Rights_NOSer4-6_mod`), `local_production_efficiency` (`PN_*`), `local_build_cost` (`preeminent_*_city`),
`land_maintenance_modifier` (`Mil_Maint_*`), `land_morale` (penalties, unread), `local_core_creation`, `local_manpower`, `province_trade_power_value`, `merchants`, `trade_value`, forcelimits.
Everything else the script adds (`Stat_TaxVal`, `Stat_SailorVal`, `misc_expenses_*`, `SP_*`, `Stat_Crpt`, `Stat_Stab`, `Stat_Legitimacy`, `Ruler_*`) is write-only: keep the
modifier lists for `has_*_modifier` and for POP_Init, do not sum them.

## 5. Randomness
- 93 of 699 countries have no `monarch` in the history: the engine rolls skills and personality. All others without `add_ruler_personality` (36 have it) get a random personality.
- 12 personalities touch a value the sim reads: architectural_visionary, obsessive_perfectionist (build cost and time -/+0.10), hopeless_spender, industrious (+0.015 urban and
  rural skill), entrepreneur (+0.025 trade), pacifist (+0.015), mad, drunkard, naive, energetic (tax mana), lawgiver (autonomy -0.025), inspiring_leader (manpower). The triggers
  `ruler_has_personality` read conqueror, martial_educator, tough_soldier, energetic, lazy.
- Size: between two POP_Init commits `Modi_BuildingCost` differs in 77-90 countries, `Modi_TaxMana` in ~165, `Ruler_CrptImpact` in ~100, `Tax_AssignADM` in ~150. Part of the last three is balancing.
- For validation infer the roll from P (`Modi_BuildingTime`, `Modi_RuralSkill`, `Modi_TradeSkill`, `Modi_TaxMana`, `Tax_Assign*` residuals are unique per personality, except
  pairs that cancel). For normal runs roll with the seed or use a neutral ruler. Both must be the same between two compared runs, or noise hides the knob.

## 6. Effects that change engine state

| effect | where | matters because |
|---|---|---|
| `cede_province` 22 tags -> YUA, `set_capital`, `define_ruler` 4/4/4, `add_stability` 2, `Sim_Mod`, `YUA_Sim` | POP_StartUp.021 | ownership, culture status, all YUA totals |
| `add_corruption` (0.1 steps) | POP_StartUp.001 | `all_power_cost`, `global_trade_power` |
| `add_horde_unity` -20/-50, `add_legitimacy` -20/-50, `add_stability` -2 (FRA) | .021 | `global_autonomy`, manpower recovery |
| `add_government_reform` (1807 sites) | POP_StartInit.006, `Rights_Presim` | `has_reform`, reform modifiers. Constant after setup |
| `add_institution_embracement` | POP_StartInit.003, .004 | bonuses only when the country embraces: B's start state decides |
| `add_devastation` | StartUp.001 | `devastation` trigger, population growth |
| `add_local_autonomy` | StartUp.001, every iteration | 3.1. First call uses no `/1.5` |
| `add_base_tax/production/manpower` | `Dev_Set` at iter 5, 10, 20 ..., POP_Census.105 every iteration, Finalise | sector centre, misc expenses, `total_development` tiers. Whole steps |
| `add_manpower` | POP_Census.0024 | sets `manpower` to `max_manpower` |
| `add_faction_influence` | POP_Census.0024 | whole-number read back only; the fraction left by the engine stays |
| `add_treasury`, `add_years_of_income` (iter 5, 60) | StartUp_InitArmy, loop | only the 7500 test |
| `infantry`, `cavalry`, ships | StartUp.005 (no-op, forcelimit 1), iter 5 | no reader sees them: skip |
| `add_building` / `remove_building` | `Tax_SetRateDisplay*` (AI_Tax.003), POP_Building.201 | tax display and infrastructure tier buildings; `has_building` is read by Modi_* for `road_network`, `harbour_infrastructure_*`, `local_fortification_*`, `bureaucracy_*`. No effect on modifier totals |
| `add_trade_modifier` | StartUp_SimMerchants (640), SYS_Post.001 | node power only; no reader in `modifier:`. `is_strongest_trade_power` may see it: unverified |
| SYS_Pulse.005 | every iteration, first event | writes `Mil_Maint_*`, `misc_expenses_*`; reads `army_size`, `max_manpower` |

## 7. Proposed model
1. Per country and province keep a base sum for each of the ~40 keys of section 4 (source list of section 2), computed after setup and recomputed only when the state behind it changes.
2. On add/remove of an event modifier add or subtract its precompiled `(key, value)` pairs. Integer thousandths; no rescan. Only the keys of "change in the loop" need this.
3. LA as thousandths with clamp 0..100. MN_A_* after the loop.
4. Frozen: `average_autonomy` (table), `army_size` 1/0, ships 0, dominant faction, opinions.
5. Detect errors: compare `Modi_*`, `Tax_AdminEffic`, `Tax_Assign*`, `MP_MP`, `TN_SectorScore`, `Stat_NFL` with P after any full run. They sit close to the engine values, so a mismatch
   there names the wrong source directly. `Modi_*` compares even without running the loop, if the rest of P is loaded as state.

## 8. Open
1. Origin of `average_autonomy` (3.3). Error if set to 0: up to 20 % less tax mana for the uncapped countries with high A; 408 of 699 are at the ADM cap anyway.
2. `army_size` or `land_forcelimit` cached? Only matters if a later script reads units.
3. Opinions: only as a table from a save (`opinion_cache`, index 0 is `---`, so tag index + 1). The table of S is after Play; a save from before the click is better (B1 in GAME-QUESTIONS).
4. `is_strongest_trade_power`, `has_most_province_trade_power` (+3 and x1.1 on `TN_SectorScore`): not checked, the province key is overwritten after use.
5. `Pol_NominalEmpire` and rank 2: 8 countries, `reinforce_cost_modifier` only.
6. POP_Init has no engine state: autonomy, development, reforms, corruption are rebuilt by POP_StartUp.019/.020 at Play. For working POP_Init files the variables, flags and modifiers are enough, but
   MN_A_* and the tier buildings' flags must be in them as the game leaves them after Finalise.
