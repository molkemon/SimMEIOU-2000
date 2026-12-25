# Recon B: the start state

Tools: `tools/startstate.py` (builds the state from a source tree + vanilla, 3 s, pickle/JSON), `tools/startstate_compare.py`
(comparison with a save made after "Play").

```
python3 tools/startstate.py --src SRC --out state.pkl [--json state.json] [--compare SAVE.eu4 --report report.txt]
python3 tools/startstate.py --ref origin/v3.0-ProjectionFix --repo ../meiou-a --work SCRATCH --out state.pkl
```
SRC needs `common map history keys.txt descriptor.mod` (the shared `srcx` copy lacks `descriptor.mod`, use `--ref`).
Checked against: (S) `Basileia_Rhomaion1356_12_31.eu4`, played from source 818815cbf (its history and map differ from the reference
ref only in province 1402's walls and `provincegroup.txt`); (P) the committed `00-POP_Init-*.txt` of the reference ref, which show the
state of a real sim run. Marks: **proven** = checked against S or P; **code** = read in script; **assumed**.

## 1. Files and order
- Start date `NGame.START_DATE` = 1356.12.31 (`common/defines.lua`); all bookmarks the same date, no bookmark effects.
- `descriptor.mod` replaces (mod files only): all `common/*` folders the sim needs, `events`, `decisions`, `history/{advisors,countries,
  diplomacy,provinces,wars}`. There is no `history/advisors` in the mod: no historical advisors, all are random. NOT replaced, so merged
  with vanilla by file name: `common/{defines,scripted_functions,imperial_incidents (descriptor has the typo imperical_), ...}`, all of `map/`
  (the mod has every file it needs), `common/technology.txt`, `common/defines.lua` (mod's copy wins).
- Folder order: file names in byte order (known engine fact, notes/skill). Text is cp1252. `10feudal_monarchy` as a number (SVP,
  a dead tag) is the only malformed literal.
- No undefined tags, cultures, religions, goods, modifiers, reforms or keys are used by the history (tool prints them).

## 2. How history is applied (all proven on S: the save echoes the parsed history of every province and country)
- Undated entries first, then `Y.M.D` blocks up to the start date by date. Last value wins. Effects run as effects: `set_key` (36 keys,
  30 of them 100 % equal in S, the other 6 (`Infra_*`) and `NM_Ratio` are overwritten by POP_Init), `set_province_flag`,
  `add_(permanent_)province_modifier`, `AddCardinal` (33 calls, `MN_Curia_Cur` = 33, 33 cardinals).
- `owner = X` also sets the controller to X; a later `controller` changes it. `owner = ---` = no owner. No owner: `is_city` = no, any
  owner: yes, whatever the file says.
- `every_owned_province` order (**proven**, 718/720; YUA and CYU differ by the ceded 701 only): first the undated owners in id order, then
  province by province (id order) all its dated owner changes; a gained province goes to the END of the owner's list. So SWE is
  `4 5 7 8 11 1259 1260 26`. Not id order. A `cede_province` later appends too (701 is last in CYU's list).
- Country order (`every_country`) = `common/country_tags/*.txt` order after `--- REB PIR NAT`; dynamic tags (C.., D..) follow at the end.
  `every_subject_country` = country order (74/74), not the order of history/diplomacy.
- Area order in the save = `area.txt` order. The order of provinces inside `X_region = { }`, `X_area = { }`, `every_trade_node_member_province`
  is NOT visible in a save: **assumed** file order (game question B2).
- `history/diplomacy`: relations with start <= date < end between existing countries (248/248 dependencies incl. type). Wars: side lists
  after all dated add/rem up to the start, non-existing tags dropped (70 countries at war, all right).

## 3. Attributes: source, state in the tool, check
| state | source | check |
|---|---|---|
| owner, controller, cores (ordered), culture, religion, trade_goods, HRE, base tax/production/manpower, natives, unrest, buildings | `history/provinces` | 100 % of 5044 against the save's echo; live value differences all explained (section 5) |
| province flags, modifiers, variables | same | flags 100 %; modifiers 100 % except the ones the startup script deletes; variables see above |
| area, region, superregion, continent, province groups, climate | `map/*.txt`, file order | every land province has all four |
| trade node | `common/tradenodes` | 5657/5657 |
| terrain | first `terrain_override` list in `terrain.txt`, else the most frequent type of the pixels: a tree on `trees.bmp` replaces the ground (not `forest`, `woods`; tree pixel = ((x+1)/6, (y+5)/6) from below) | 3981 of 4027 land provinces have an override. The 46 others: checked in two POP_Init versions by running the setup with every terrain; the rule gives 44, 1035 and 1038 (unowned Siberia, taiga) are inputs |
| adjacency | `provinces.bmp`, pixels sharing an edge (one is enough), x wraps; no diagonals; plus `adjacencies.csv` | neighbour lists of all 720 countries equal: borders + sea/river rows of the csv. Canal rows: only when dug |
| has_port | land province touching a `sea_starts` province (lakes do not count) | 4027/4027 and 720/720 countries |
| `sea_zone` scope | sea under the pixel floor(port position, 4th entry of `positions.txt`), else the sea at +x, then +y, -x, -y | 1397/1397, incl. 4 ports with the default position (6,6): Para 3491, Sankola 5028, Nauru 5234, Taxisco 5281 get sea 2524 on the other side of the world |
| is_island | no land neighbour (wasteland is land: 15 provinces that touch only wasteland are none in P; straits do not matter) | 60/60 single-province islands yes, 176 provinces on islands of 2-67 provinces no. Exceptions seen as yes: Tidore 648, Ternate 649, Janjira 4056 (cause unknown, table in the tool); only read as `OR = { island is_island }` |
| states | every owned area is a state of each owner | 734/734 areas after Play |
| government, tech group, culture, religion, mercantilism | `history/countries` | 1120/1120 |
| reform stack | basic reform + one per level (last added wins) + reforms of no level | 400/400 non-existing countries (untouched by events) |
| lost reforms | a reform of the history whose `trigger` is provably false is gone when the game has started (Identity1 from `NM_Ratio` 20 of the capital, Identity2 from 50 or altaic / tartar) | 22 of 22 empty slots in S; only AAA and MAP differ |
| embraced institutions | present in provinces with a tenth of the development; the `history` blocks see no province variables yet | 719/719 |
| is_nomad / is_tribal | reform attribute `nomad = yes` / government tribal | matches which countries have horde unity (368/368); **assumed** for the triggers |
| national ideas | first free group in file order whose trigger holds, all ideas | 720/720 |
| idea groups | see below | 720/720 |
| technology | `technology.txt` `start_level` + `add_*_tech` | 1120/1120 |
| capital | history; engine moves it when it is not owned | section 4 |
| corruption at the sim's start | 0 + `add_corruption` | P: 697 of 698 (DLI has 14.7, unexplained) |
| stability | 0 + history (S shows 1 more, from Play; Modi_Birth of P proves 0); `Stab_Add/Subtract<n>` = n steps | 717/720 |
| legitimacy / republican tradition / horde unity / devotion | 100 for the one the reforms use, + history | 100 % on non-existing countries |
| prestige | 5 + 2 per `add_accepted_culture` of the history + `add_prestige` | non-existing countries |
| treasury | 50 before the history | non-existing countries; existing ones after Play 50 + about one month of income: when the engine adds it is unknown |
| institutions | `history` trigger blocks in `common/institutions` (Legalism, Meritocracy, Banking): 100 where true | never contradicts S, which also has the script's additions |
| emperor / emperor of China | dated `emperor`, `celestial_emperor` in `history/diplomacy` | BOH, YUA |
| great projects, colonial and trade company regions | `common/*` | lists only; no trade company, colonial nation or client state exists at the start |

Idea groups: the number of slots comes from `allowed_idea_groups` in `adm.txt` (techs 4 and 6: two for everybody but the natives at
tech 2). Slot by slot the first of the country's `historical_idea_groups` that is allowed (trigger, `ai_will_do` not 0) and of a category
not taken yet; if none, the first one left (that is how aristocracy, `ai_will_do` 0, still gets in). Ideas in them: 7 in total at
tech 6, 11 at tech 8, 14 from tech 11 on.

## 4. Things taken from observation, not derived
- **Moved capitals** (43 tags, 33 of them existing): the pick is identical in four saves (three players, several versions) and 697 of
  698 countries of P have exactly this province as root of the communication tree, so it is right for the sim. The rule is not
  understood (not simply development, distance or list order). If another ref has a new case the tool marks it `GUESS`.
- **Accepted cultures over the limit** are dropped from the end, at most two (14 existing tags, table).
- **Random at every start**: rulers of the 94 existing countries without a `monarch` (skills and personality), advisors, heirs, rebels. The sim
  reads personalities in `Modi_TaxCountry` and `Modi_ExecutiveAuthorityCountry` (5 uses) and skills in `Tax_ManaAI`: small run-to-run
  differences are inherent to the game.

## 5. Differences between the save and the built state, and why
701 ceded to CYU and YUA's capital 701 -> 708 -> 2248 (POP_StartUp.019); 5 CHU provinces held by WHI are back at CHU (event); `fort_no`
everywhere, `urban_goods_* fur_* ivory_* pearls_* oasis_route` gone and `small/medium_university` flags gone (POP_StartUp.018/.020);
country flags `title_N` (titles script); culture lists of MNG CNG BNG DLH BOH ARA; FRA and NAV stability -1.
Unexplained, no use in the sim: `unrest` 0.166 lower in the 24 provinces that have it; alliances FRL-Hansa and FRA-FLA missing.

## 6. What runs before "Run Sim" (code + P)
`on_startup` runs once per existing country and REB, PIR, NAT (proven: `Mil_BUBudgetMult` on exactly those 723). There is no
`on_game_start`. Order that matters:
1. ROOT = AAA (first; proven: only AAA carries `iter_max` 350 and the institution dates): institution date keys, `Modi_Global`,
   event POP_StartInit.001 (`TN_PassApply`: `TN_Pass`, flags `TN_PassJoint`), human countries get `Ai_Invest_Budget` 20 + 2 flags.
2. Same call, "System Setup" (once, flag POP_RanInit): province flags `ColonyBecomesOwner` (919) and `NoRandomSpread` (49), using
   the modifiers `trading_post_province`, `remote_island`. The player must play **MAP**: then `MAP = { ai = yes }` fails, AAA gets `iter` 0,
   `iter_max` 350 and MAP gets the popup POP_StartUp.009. None of POP_Init.*, .018-.020 run.
3. Still AAA: `not_[scn]america_smallpox`, `POP_RanInit`, then Rights/Privilege `...Apply` for YUA's provinces in east/west Manchuria and
   inner/outer Mongolia (34 calls each). They run BEFORE POP_StartUp.021.
4. The block with `has_country_flag = Done_SimInit` runs only when a sim save is loaded again: a sim that was saved, loaded and continued
   is not the same as one run through (POP_DG.007, `ID_TN`, POP_Census.002, distance_calc.1, `Land_PSize` 0 for wastelands).
5. Every country: global targets `Emperor`, `EmperorOfChina`; difficulty modifier (flag set by the lobby); `Mil_BUBudgetMult` 60 for the AI;
   event `government_reforms.1` (ruler skills -> `pol_succession2_legitimacyN`, reads random rulers). Knights/Teutonic order swaps need a
   human KNI/TEU/LVO. Events with `days =` never fire: the clock stands still.
Then POP_StartUp.009 copies `iter`, `iter_max` to MAP, the click sets `POP_Sim`, and POP_StartUp.021 begins by giving all provinces of 22
Chinese tags to YUA (`cede_province`, id order), sets its capital to 701, its ruler to 4/4/4, +2 stability, and exports `StartingCorruption`.
The 22 tags stop existing: their moved capitals do not matter for the sim.

## 7. Engine state the reached script touches
Static crawl from the entry events: 91 events, 770 definitions (templated names not followed, see D-knobs). Reads, by number of uses:
- **Province**: province_id, area/region/superregion/continent/group membership, owner, religion(+group), culture(+group), trade_goods (31, only
  StartUp_Init*), has_terrain (88), has_port (45), is_capital (244), is_city/is_colony, is_wasteland, is_sea, is_island, is_part_of_hre, is_state, is_overseas,
  controlled_by, is_core, has_building (27 uses, see note), has_cardinal, has_discovered (plague), base_tax/production/manpower,
  local_autonomy, devastation, unrest, nationalism, province_trade_power, `modifier:*` exports, flags, modifiers.
- **Country**: exists, tag, government (83), is_tribal/is_nomad, has_reform, government_rank, primary_culture, religion, secondary_religion,
  tech levels, tech group, has_idea (248, mostly `Modi_*Country`), institutions, stability, corruption, war_exhaustion, prestige, treasury, manpower,
  army_size, mercenaries, force limits, factions' influence (500), overlord/subject type/subjects, allies, opinions, is_at_war, dynasty, advisors, personality.
- **Written**: the same plus development (`Dev_Set`), autonomy, devastation, corruption, stability, manpower, treasury, reforms, buildings, institutions,
  trade modifiers, modifiers/flags/variables, `change_trade_goods` (sea to `smm_default` only after the sim), units (`StartUp_InitArmy/Navy`).
- **Order sensitive loops**: `every_owned_province`, `every_country`, `every_province` (id order), trade node members. `every_neighbor_province` is not:
  Growth_CapitalPull only adds up, CE breaks ties by province id (notes/08).
- `modifier:x` and `province_trade_power` need the engine's modifier sums: national and generic ideas, reforms, static modifiers, tech, religion, terrain,
  event modifiers. That is the largest part of the engine state not covered here.
- Note: which buildings exist depends on the source tree (UI branch 818815cbf has forts only, the reference ref has the tier buildings).

## Open
B1 start values the save cannot show (treasury, army, `modifier:` sums before the first script); B2 order of provinces in area, region and trade
node scopes; B3 terrain of the 46; B4 DLI corruption; see `docs/GAME-QUESTIONS.md`.
