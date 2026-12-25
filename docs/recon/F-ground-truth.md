# F: ground truth and determinism

Tags: [data] measured in the committed POP_Init files, [code] read in the script, [assumed] not proven.

## 0. Short version
- **Committed sims can be validated exactly, not only statistically.** The seed of a finished sim can be recovered from its
  result (`tools/find_seed.py`). Done for 29 sims; each fits perfectly and predicts the trade choices of the last iteration,
  about 9,000 draws later, better than any other of the 131,072 possible values. This also proves the generator, the scope
  rules and the event-call counting of A-semantics.md 4.3-4.5, 350 iterations in one go, and the event structure of the source tree.
- What stays unknown per sim is the start state the engine rolls: ruler skills of ~130 of the 699 countries (they
  differ between any two sims), and ruler and AI personalities. The skills are in the result (`Ruler_SkillADM/DIP/MIL`), the
  personalities show in `Modi_*` (C-modifiers.md 5). Take them from the truth file when validating.
- `tools/popinit.py` reads and writes the files byte for byte (35 of 36 sim commits from June to December 2026; the 36th was hand-edited).
- Source tree = tree of the sim commit: 4,551 of 4,561 constants read back from the data equal that commit's script (the 10 misses
  are all in 35caf77e2, which is not a sim), and every one that changed since the previous sim has the new value.

## 1. File format (`tools/popinit.py`)
| fact | detail |
|---|---|
| macros | `common/scripted_effects/000-meta-effects.txt`: `_v` set_variable, `_pf`/`_cf` set_province_flag/set_country_flag, `_pm`/`_pmh` add_province_modifier (h = hidden), `_ppm`/`_ppmh` add_permanent_province_modifier, `_cm`/`_cmh` add_country_modifier; all with `duration = -1` |
| encoding | pure ASCII. CRLF from Windows (Corlis, Mazutaki), LF from Mepper's older runs |
| block | 4 lines: `ID = {`, variables, flags, modifiers + `}`. The first `ID = {` of each file has 4 tabs, the file ends with newline, tab and no newline |
| variables | sorted by code (ASCII), always 3 decimals, 0 is never written, so missing = 0. `-0.000` never occurs |
| flags | order of the save; no rule found, no meaning. A block without flags gets the flag `foo` (1 province: 5154, 52 countries) |
| modifiers | order of the save (probably the order they were added in [assumed]). The script does not look at end dates: a timed modifier would become permanent |
| provinces, countries | file names of `history/provinces`, then `history/countries`, in NTFS order (upper-cased name); without sea, lake, random-only and impassable ids. `export_order(ref)` reproduces 33 of 36; the three others are LF runs of June 2026, same rows in another order |
| split | a new file when the block text (counted with LF) would pass 48024 KiB |
| size | 4027 provinces x ~4700 keys, 1119 tags x ~880 keys, 6.3 M non-zero cells. 419 tags are empty shells (not on the map) |
| Mepper's sims | 4527 provinces, 1181 tags: the Traveller branch with another map. Not comparable with the main branch |

```python
import popinit                                   # tools/
p = popinit.load('0e3c3aa4d')                    # cached in data/truth/<sha>/popinit.npz (17 MB)
p.get('p', 'SF_Total'), p.prov.ids, p.prov.val   # int64 thousandths, [rows x codes]; .codes, .keys (names)
p.prov.flags(row), p.prov.mods(row), p.prov.dense_flags()
q.save('out.npz'); popinit.dump(q)               # an engine result in the same layout -> file contents (list of bytes)
```
Codes are reused between commits: compare by key **name**. Round trip (parse, npz, write, compare bytes): `popinit.py roundtrip SHA...` = IDENTICAL for
35 of 36 commits, among them 0e3c3aa4d, 7eebc8bbb, ae15cecaf, df78512ab (4 files), c96933eea and 32a8b59c9 (LF).
Exception 7055b0534: industry slots renamed by hand in place, so the codes are not sorted any more.

## 2. The sim commits (`tools/sim_commits.py`)
All 177 commits that touch the files were scanned. `iter` = `iter_max` everywhere, so every sim ran to its end, and all 36 loaded ones
have `Done_SimFinal`, so "Finalise" was always clicked. Other counts than 350: **7eebc8bbb 50**, ce6849991 (2024-07) 100, 89fd14198 and aca666305
175, several 500 (Nov 2023 - May 2024), 0ac66d1fc 1000. `POP_Year` is unset: no yearly tick ran.

changed = scripted effects, triggers and events the sim can reach that differ from the previous sim in the same history (key wrappers
not counted), by name prefix; other = other relevant files (modifiers, ideas, reforms, history, map ...); same commit = non-POP_Init source
files in the sim commit; before = last source commit and its distance in time (a 350 sim takes about an hour); lit = constants of the
script found in the data; new/old = constants changed since the previous listed sim and which value the data has. File lists: `simreach.py diff A B`.

| sha | 2026 | author | parent | iter | previous | changed | other | same commit | before | lit | new/old | seed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0e3c3aa4d | 12-23 21:56 | Gabriel | e532f3076 | 350 | 5d0c65be2 | 9: Prod 4 America POP Infra Mil StartUp | 1 | - | e532f3076, 100 min | 169/169 | 0/0 of 0 | 174078378 |
| 5d0c65be2 | 12-22 16:16 | Gabriel | 0030482e4 | 350 | d47c39ef4 | 10: POP 4 Prod 3 Nat 2 Immunity | 0 | - | 0030482e4, 164 min | 176/176 | 0/0 of 0 | 250677945 |
| d47c39ef4 | 12-20 23:57 | Gabriel | 8e10e5d04 | 350 | 6bb495464 | 2: Modi Prod | 0 | - | 8e10e5d04, 54 min | 176/176 | 8/0 of 8 | 263408987 |
| 6bb495464 | 12-20 22:14 | Gabriel | 390301f8f | 350 | 2d0b8b7ff | 21: Plague 4 Inst 4 Prod 3 America 2 Infra 2 SYS Immunity | 1 | - | 390301f8f, 78 min | 169/169 | 2/0 of 2 | 298482829 |
| 2d0b8b7ff | 12-19 16:35 | Gabriel | 56e758767 | 350 | ae15cecaf | 27: Prod 6 TN 5 StartUp 4 Modi 3 POP 2 Tax 2 Infra | 34 | - | 56e758767, 92 min | 169/169 | 1/0 of 1 | 402675869 |
| ae15cecaf | 12-18 04:33 | Mazutaki | 5a4f95086 | 350 | 296a610e9 | 18: Infra 12 POP 3 Prov TN ce | 1 | - | 5a4f95086, 374 min | 176/176 | 53/0 of 53 | 726049424 |
| a251532e4 | 12-13 13:48 | Mazutaki | 7f938e160 | 350 | 296a610e9 | 13: Prod 13 | 0 | - | 7f938e160, 1321 min | 176/176 | 53/0 of 53 | 1049820740 |
| df78512ab | 12-11 19:07 | Micha | bd6a9921f | 350 | 296a610e9 | 64: distance 11 Modi 9 Privilege 6 StartUp 6 POP 4 Tax 3 Inst 2 | 1940 | - | bd6a9921f, 42 min | 169/169 | 0/0 of 0 | - |
| 296a610e9 | 12-11 12:08 | Gabriel | c2cb5ced1 | 350 | e8bb039d8 | 16: POP 3 Infra 3 Nat 2 Atlas DisplayNew mtui Growth | 15 | SYS-misc.txt | c2cb5ced1, 688 min | 169/169 | 0/0 of 0 | 742999831 |
| e8bb039d8 | 12-05 16:34 | Gabriel | 97aca25d2 | 350 | 4e44be15d | 245: Tax 101 TN 27 Growth 18 America 14 Inst 11 POP 10 Prod 10 | 7 | SYS-Prod_Misc.txt | c48f98bb4, 1026 min | 169/169 | 2/0 of 2 | 676166999 |
| 4e44be15d | 11-15 15:01 | Mazutaki | 8450b52eb | 350 | 86123c892 | 119: Prod 87 Plague 7 Inst 6 TopBar 5 Growth 3 Modi 2 Public 2 | 5 | - | fb5046bdd, 1329 min | 169/169 | 0/0 of 0 | 421180338 |
| 7055b0534 | 11-11 15:02 | Mazutaki | 95e5b1b47 | 350 | 86123c892 | 9: TopBar 5 Inst 2 Promotion Tax | 1 | - | 95e5b1b47, 0 min | 169/169 | 0/0 of 0 | - |
| 86123c892 | 11-09 14:08 | Gabriel | eae129219 | 350 | cdaaba517 | 40: PieChart 9 Nat 5 TopBar 5 Admin 4 Atlas 4 Prov 4 MN 3 | 20 | - | eae129219, 760 min | 169/169 | 0/0 of 0 | 468867026 |
| cdaaba517 | 11-07 13:33 | Mazutaki | 4121e3be1 | 350 | 4dd16aba6 | 254: Rights 150 Tax 22 Privilege 17 Modi 13 Prov 7 Admin 6 setup 6 | 5 | - | 4121e3be1, 638 min | 169/169 | 0/0 of 0 | 264993721 |
| 4dd16aba6 | 11-05 17:43 | Gabriel | da6baae0d | 350 | a478eb947 | 24: Privilege 10 Infra 2 MN 2 Modi 2 TN 2 CE CityCenters | 4 | - | 0de8b67c7, 98 min | 169/169 | 0/0 of 0 | 336472518 |
| a478eb947 | 10-26 21:44 | Gabriel | 2836fd126 | 350 | 405d2ebdd | 43: Infra 18 Tax 13 POP 6 MN 5 Modi | 0 | - | 2836fd126, 76 min | 169/169 | 0/0 of 0 | 585173186 |
| 405d2ebdd | 10-25 11:36 | Gabriel | 34c84f246 | 350 | 489900775 | 34: ce 12 Modi 10 Tax 3 Dev 2 POP 2 CE Growth | 1 | - | 0b37ed44f, 791 min | 169/169 | 0/0 of 0 | 686862881 |
| 489900775 | 10-22 20:40 | Gabriel | 0e021311e | 350 | 61aca7fda | 15: Prod 8 Growth 5 SYS POP | 0 | - | e56869149, 136 min | 169/169 | 0/0 of 0 | 501140836 |
| 61aca7fda | 10-19 01:23 | Gabriel | 9c8e5c446 | 350 | 4be31cf08 | 55: Privilege 30 Modi 7 Prov 5 MN 4 Nat 2 Rights 2 POP | 4 | - | 9c8e5c446, 168 min | 169/169 | 0/0 of 0 | 442267388 |
| 35caf77e2 | 10-10 13:05 | Gabriel | 90d8d8ee7 | 50 | 4be31cf08 | 12: Privilege 10 Rights 2 | 2 | - | 4be31cf08, 42 min | 166/176 | 0/0 of 0 | - |
| 4be31cf08 | 10-10 12:22 | Gabriel | 6d9c6eed2 | 350 | 72c959ccb | 8: Prod 2 Prov 2 TN 2 POP Infra | 1 | - | 6d9c6eed2, 175 min | 176/176 | 0/0 of 0 | 575344704 |
| 72c959ccb | 10-09 15:29 | Gabriel | 1ae8d258f | 350 | 2c42b6ff6 | 21: Prod 14 Modi 2 StartUp 2 Infra Rights TN | 2 | - | 1ae8d258f, 21 min | 169/169 | 8/0 of 8 | 974541318 |
| 7eebc8bbb | 10-06 23:16 | Gabriel | ad647d857 | 50 | 2c42b6ff6 | 16: Privilege 10 Rights 2 StartUp 2 Infra TN | 2 | - | ad647d857, 41 min | 175/175 | 0/0 of 0 | 518039163 |
| 2c42b6ff6 | 09-24 22:13 | Gabriel | 7c14538b1 | 350 | 4545b74db | 24: Prod 8 TN 5 Prov 3 Tax 3 Modi 2 Growth Public | 1 | SYS-Prov_UI.txt, 3750 - Caslavsko.txt | 7c14538b1, 102 min | 160/160 | 5/0 of 5 | 299862378 |
| 4545b74db | 09-11 19:43 | Gabriel | 00c2dac15 | 350 | 067d5d1e1 | 12: Prod 9 Growth 2 Modi | 2 | - | 00c2dac15, 1257 min | 160/160 | 2/0 of 2 | 496156860 |
| 067d5d1e1 | 08-30 16:39 | Mazutaki | 11ec5f4c2 | 350 | 957699ba8 | 31: Prod 18 Infra 4 StartUp 3 POP SYS setup Fish | 21 | - | 11ec5f4c2, 430 min | 150/150 | 22/0 of 22 | 1006836984 |
| 957699ba8 | 08-22 11:40 | Gabriel | 8796eeaa7 | 350 | 1dbd1520d | 15: Prod 7 Modi 4 Infra 3 POP | 4 | - | 8796eeaa7, 987 min | 156/156 | 5/0 of 5 | 841135367 |

Not sims: 7055b0534 (hand edit), 35caf77e2 (restores 7eebc8bbb's files on a newer tree: the only row whose constants do not fit),
46625032e and 5ea512f9e (purge). Doubts:
- 72c959ccb: committed 21 min after "small idea select tweaks", which is therefore probably not in it. "refix cottage" (112 min) can be.
- 296a610e9, e8bb039d8, 2c42b6ff6: a script file changed in the sim commit itself; it may have changed after the run.
- d47c39ef4 looked tight (54 min) but has all 8 new constants.
- Uncommitted local edits can never be excluded. Nothing points to any.

### Recommended targets
1. **0e3c3aa4d**, seed 174078378: newest, closest to the reference ref.
2. **7eebc8bbb**, seed 518039163: only 50 iterations, 7 times cheaper and errors have less time to spread. Older script: river routes still use
   `random_province` (`ce_do_river`, gone since 405d2ebdd), constants are divided by 10 afterwards.
3. **6bb495464** (298482829) and 4. **d47c39ef4** (263408987): sources differ in two effects (`Modi_ElitePowerCountry`, industry 8). Good test
   that a small change has the right effect.
5. **ae15cecaf**, seed 726049424: another person's machine, script before the skill refactor.

Keep 5d0c65be2 (250677945) and 2d0b8b7ff (402675869) back as untouched final tests.

## 3. Determinism
### Every random source the sim reaches (`simreach.py random REF`, macros expanded, 43,300 definitions, 91 events)
| source | where | effect |
|---|---|---|
| `random_list` 3 x 10 | `POP_GetRandomNumber`, from `StartUp_InitClass` in POP_StartInit.008, once per owned province with peasants (or capital) | 0.000-0.099 (thousand) extra townsmen |
| `random_list` 1/1 | `Set_Offer_And_Bid` in POP_Census.0015, per trade sector and good, every iteration, if the stockpile is >= 3 times the demand (>= 2 with a surplus) | merchants risk up to 90 % of the stock instead of 50 %. 6,500-7,700 draws per iteration. Main source of spread |
| `random` 50 % | `Infra_CheckInfra` in POP_Census.0017, 6 types, when decay >= 1 | loses one infrastructure level |
| `random_owned_province` | `StartUp_InitNavy` (setup and iteration 5) for countries whose capital has no port | where the fleet starts |
| event calls | every `country_event` | a new base seed for that event, taken from the caller |
| engine, before the script | new game | ruler skills and personalities, AI personality, advisors, heirs |

Behind `NOT POP_Sim`, never drawn: POP_Census.0019 (immunity), SYS_Colony.001, all of the plague chain. YUA's `define_ruler` has fixed skills.

### Would two sims of the same source differ? Yes [data]
651e01f0b and 7435336df (2024) have identical scripts; three provinces changed their trade node. Differences:
cells equal 45 % (provinces), 81 % (countries); 721 of 4781 province keys and 450 of 859 country keys fully equal; error per key
(sum of differences / sum) quartiles 0.9 % / 5 % / 11 %. World sums: classes +-0.1 %, townsmen 0.1 %, burghers 0.3 %,
wealth 0.2-0.7 %, development 0.7-1.8 %, food supply 0.9 %. Single provinces: burgher wealth 17 %, burghers 8 %.
Rulers in five current sims: skills differ in 129 countries, the military tax weight in 298.
For the app: one run is one sample. A balancing change below ~2 % in a world total, or ~10 % in one province, needs several seeds.

### Proof of the generator and seed recovery
1. `RE + BG` before Finalise = fixed part + the draw. 17 sims with equal starting population show 17 values spread over 0-99 for each province, and exactly
   0 spread where the script clamps to 0 or 2.5. That gives a window for each of the first 120 drawing provinces.
2. All 2^32 seeds against 76-79 windows: exactly one is left (plus its twin with bit 31 flipped, which never matters), with 0 misses, in all 29 sims.
   It is always below 2^30, as a base seed made by a draw must be.
3. Backwards over the nested event calls (9 in POP_StartUp.001, 5 in the option) to the option's base seed: 1 to 5 candidates.
4. Forwards 12 calls to POP_StartUp.007 and 9,456 (or 9,107; 1,335 for 50 iterations) to POP_Census.0015 of the last iteration. Its
   low 17 bits fix the choices of `Set_Offer_And_Bid`, and these can be read in the data: (offer left + sold) / stock is 0.500 or the risk formula.
   The predicted value ranks 1st of 131,072 in all 29. Agreement is 0.74-0.84, not 1, probably because the stock before trade is only
   approximately known from the result; the engine will know it.

The data shows the consequence A describes: the k-th draw is (nearly) the same choice in all 155 regions of an iteration. Independent random numbers
would give wrong statistics: the share of risk takers per iteration swings between 43 % and 60 %.
`RunSpec.seed` = this base seed, 0 to 2^30 - 1.

## 4. What the keys hold (0e3c3aa4d; `simreach.py order`, static, conditions not evaluated)
| class | province keys | country keys | use |
|---|---|---|---|
| start state (history, never written by the sim) | 26 | 22 | must be equal before anything runs |
| written in setup only | 270 | 167 | **check of the setup alone**: Coord, Land, crops, ID, POP_DeathFactor, Pol |
| recomputed every iteration | 1832 | 523 | result of the last iteration |
| carried from iteration to iteration | 2210 | 100 | the real state: Prod_S* (1852), TN stockpiles, wealth, Infra, Building, power and loyalty |
| the same two, written again by Finalise | 307 | 65 | hides the last iteration, see section 5 |
| Finalise only | 40 | 0 | births, migration, unrest |

- Leftovers: `Tmp_*`, `Public_Tmp*`, `export`, `*_Tmp*` (17 keys) keep whatever came last. Low weight in reports, but good fingerprints of the last branch taken.
- 84 keys are written and never read in the sim (display). After loading, "Play" overwrites 1195 keys before reading them; 3407 are not touched by its
  startup events (many are read later by the yearly census).

**State of earlier iterations inside the final file:**
- The loop runs iter = 0..349; `iter` is raised at the end. **The milestone block for 350 never runs in a 350 sim.** Keys written only there are from
  **iter 300** (40 in the 50-iteration sim): all `Tax_Cost*HighAI`, `Tax_Cost*Rate`, `Tax_CostScore/Sum/Allocation/Min*`, `Tax_AssignADM/DIP/MIL`, flags `Tax_Delegate*`.
- `StartUp_InitNavy/Galley/Transp/Light` (412 countries without a usable port) and `SP_Galley/Transport/Light` are from **iter 5**: the fleet targets.
- `*_prefinal` populations (section 5): SF and NM do not change during the loop, so they check **setup** (99.3 % equal between two different sims; the rest is the 3-decimal share factor reacting to the draw). NO and CL also (99.7 % within 0.002).
- `Prod_S<n>SpendPrev`, `*GDDSave`, `Mil_BUSliderSave`: value one iteration back.
- `Infra_*Decay` integrates over ~20 iterations.
- Nothing else is per iteration. A log (GAME-QUESTIONS E) or snapshots (F) would be.

## 5. What happens after the last iteration
Option "Finalise" = POP_StartUp.008, in this order [code]:
1. clears the flags TN_Port, TN_Major, TN_Important, TN_Minor
2. **POP_Growth.001 + .002: one round of births and one of migration.** All `<class>_Total` change. Undo:
   `prefinal = Total - Birth - In + Out` (`compare_truth.py` adds these columns)
3. `Tax_Update` per country, two years of sailors
4. POP_MP.001: `<class>_MP`, `_MPPerc`, Class_MP
5. SYS_Pulse.014: institutions (flags)
6. CE of all countries again (pv_*, CE_*, Land_Travel, CE modifiers)
7. POP_Census.0093 (tax costs, admin efficiency), POP_Census.110
8. POP_Census.105: Dev_* and development modifiers from the changed population
9. SYS_Pulse.009 four times: Class_Army*, Unrest_* (first pass works on the update flags, the others find them cleared)
10. **clears the global flag POP_Sim**
11. per province POP_SetClass (sums, ratios, religion shares), development, infrastructure ranks
12. POP_Building.201: buildings
13. POP_Census.0021 again, now **without** POP_Sim: Admin_* and what follows from it take the non-sim branch
    (`Admin_SetEfficType`, `Admin_SetSupplyType`); POP_* and income figures are recalculated

So compare totals, MP, Dev, CE, Unrest, POP_*, Admin_* only after running 008. All other keys are straight from iteration 349.
Saving: only variables, flags and modifiers reach the file. Lost: treasury, corruption, autonomy, development, buildings, armies, trade goods, global flags,
event targets. Values are exact (three decimals = the fixed point). An engine that exports needs those three things and the modifier list with its
permanent/hidden bits.

## 6. Comparing (`tools/compare_truth.py CANDIDATE TRUTH`)
Matches by key name and id; per key exact %, mean relative error, wape, natural noise, worst provinces; per subsystem summary; deviating keys **in the order the
script first writes them**, with event and effect names, so the first line is the place to debug. Also flags and modifiers. Exit code 1 if anything deviates.
```
compare_truth.py run.npz 0e3c3aa4d --phase setup --strict      # after setup
compare_truth.py run.npz 0e3c3aa4d --strict --first 40         # with the recovered seed and the truth's rulers: must reach 0
compare_truth.py run.npz 0e3c3aa4d                             # other seed: only keys worse than 2 x natural noise
compare_truth.py run.npz 0e3c3aa4d --deterministic             # keys no random number reaches
```
Tested on real pairs: 5d0c65be2 against 0e3c3aa4d with `--deterministic` starts with `Mil_BUSliderSave` / `Mil_DoBudgetBU`, a real script change
between the two; 6bb495464 against d47c39ef4 starts with the values set by ruler personality.
Order comes from a static walk: right for the first write, blind to conditions.

## 7. Open
1. Start state per sim: skills and personalities must be fed in from the truth; AI personality (`ai_militarist`) only via `Modi_TaxAI_*_RatioSpendingMulti`.
2. Setup is only seen after 350 iterations; keys that are carried cannot be checked after setup. Snapshots: GAME-QUESTIONS F.
3. Order of flags in a save: unknown, irrelevant for the game; an exported file will not be byte-equal to a game-made one because of it.
4. Seed recovery needs about 5 sims with the same starting population. After a change of starting populations, new sims need their windows from the engine itself.
