# Recon A: script semantics and primitive inventory

Reference tree: MEIOU `origin/v3.0-ProjectionFix` (4fb336787). Game: 1.37.5, Windows build.
Evidence tags: **[engine]** = read from the machine code of the installed 1.37.5 executable (static, no game run),
**[data]** = checked against committed POP_Init files or an in-game save, **[build]** = MEIOU's build script,
**[notes]** = earlier in-game measurements, **[assumed]** = not proven, listed again in section 6.

The engine findings were read from the disassembly by hand and not executed; behaviour is described here, no game code is stored in the repo.

Tools: `tools/expand.py` (loader + macro expander, library and CLI), `tools/expand_check.py` (proof against MEIOU's build),
`tools/primitives.py` (writes `primitives.json`: per primitive count, source sites, operand kinds, scope kinds, in_loop,
2 samples, state touched, ignorable; plus exports, events, queued events).

## 0. What the engine design must not miss
1. Multiply and divide do **not** simply saturate. The 64-bit result is cut to 32 bits first, then only its *sign* is checked (3.2).
2. The RNG is a per-scope LCG. A new scope restarts from the event's base seed, so draws repeat (4.5). One 32-bit seed fixes a run.
3. `every_X` tests the limit of each element right before its body. The trade node iterators are the exception: they test all limits first (4.4).
4. Iteration order differs per iterator: province id, tag index, file order, or acquisition order (4.4).
5. `every_neighbor_province` skips neighbours without an owner. `every_province` contains no sea zones but does contain wasteland (4.4).
6. `sqrt_variable` is an approximation that stops within 1 % of the radicand (3.4). It feeds all distances.
7. Events without `days` run their `immediate` inline. Options and `after` run only after the whole sim call has ended (4.3).
8. The closure has zero unresolved calls, zero orphan `else`, zero limitless `while`, no wrong-scope event calls.

## 1. How the build expands script [build]
`expand.py` gives the same tree as `apply_scripts.py` for **all 213 event files** (`expand_check.py`: 0 different).
- Tokens: per line; comments cut at `#`; a line with `#` followed by a quoted string is cut there. Operators become tokens. ISO-8859-1.
- Call forms: `f = yes` pastes the body; `f = no` pastes `NOT = { body }`; `f = { a = x }` pastes it with arguments; any other
  right side acts like `yes`. A name is a call wherever it appears as a key, in effect or trigger position alike.
- **Argument order**: plain text replace of `$name$`, one parameter after another in the order of the *call*. In keys and values, also inside words.
  A value containing `$q$` is replaced by a later parameter `q`. Never sort or hash the arguments.
- Substitution covers the argument list of nested calls before they are expanded, so nested calls see resolved values.
- `[[p] ... ]`: kept once if `p` is passed, whatever its value (`p = no` keeps it). `[[!p]` would crash the build; none exists.
- Missing argument: `$p$` stays. One case in the closure: `always = $Overflow$` (43x, `Census_DisplayVar` in POP_Census.109). See section 6.
- Unused arguments are ignored silently.
- Scripted triggers with more than one top-level statement get wrapped in `AND = { }`, except those in `00-triggers.txt`. The core
  triggers (`check_key`, `is_key_equal`) have two optional blocks, so they always compile to `AND = { ... }`.
- No duplicate definitions at this ref. If one appears: the last loaded wins, effects before triggers (file order inside a folder is the file system's).
- `common/scripted_effects/SYS-ProdSort.txt` is `noinline`: the game expands it itself. Same rules; the closure does reach it.
- Every statement keeps its order. Only `=` occurs as operator in the closure.
- Size: 43,481 definitions reached (1,439 without the generated key wrappers), 431k distinct (definition, arguments) pairs,
  2.24M statements expanded. Memoise per (definition, ordered arguments): full expansion takes about 15 s in Python.

### Key wrappers: compiled form
`K` = code of the key from `keys.txt`. All five operators work alike (`set/change/subtract/multiply/divide_key`):

| source | compiled |
|---|---|
| `set_key = { lhs = A value = N }` | `set_variable = { which = a value = N }` |
| `... which = B }` (key) | `set_variable = { which = a which = b }`: b in the current scope |
| `... which = PREV` (ROOT, FROM, THIS, owner, OWNER, capital, CAPITAL, emperor, EMPEROR, AAA, listed `event_target:x`) | `set_variable = { which = a which = PREV }`: the variable **a** of that scope |
| `value` and `which` both given | two statements, the `which` one first |
| `check_key`, `is_key_equal` | `AND = { check_variable = {...} }`, `AND = { is_variable_equal = {...} }`, same operand forms |
| `export_to_key = { lhs = A value = V [who] [with] }` | `export_to_variable = { which = export value = V ... }` then `set_variable = { which = a which = export }` |
| `set_var_from_key`, `set_key_from_var` | `set_variable` with a raw name on one side |

- The scratch variable `export` is real state: it stays on the scope and shows up in saves.
- Unknown key, wrong case, unlisted event target or tag as `which`: a leftover call such as `set_key_value_Typo = { ... }`. The engine has no
  such effect and drops the statement [notes]. **None exists in the sim closure today**; the engine should report them, since a ref can add one.
- Operand kinds that really occur: number, variable, PREV, `event_target:x`, owner. Always exactly two fields.

## 2. Inventory (details: primitives.json)
76 events run (34 inside the loop). Three calls have `days` and never fire while paused: POP_DG.002, Plague_Spawner.222, SYS_StateProperty.001.
Every option body and `after` reached from the loop is empty. At init one is not: the option of POP_DG.007 (`MN_Autonomy` for every province, flag DG_Autonomy)
is a deferred command, so it runs once **after the last iteration** of the first "Run Sim" click, not during init (4.3).
`SYS_Colony.001` is called per province but its trigger requires `NOT has_global_flag = POP_Sim`, so it never runs in the sim.

| group | in the closure |
|---|---|
| variable effects | set 1.04M, multiply 64.5k, change 48.2k, subtract 39.0k, divide 22.0k, sqrt 85, export 510 (88 distinct values) |
| flags | province set/clr 28k/28k, country, global |
| modifiers | add/remove province (330/1083), permanent province (93), country (549/441); all with `duration = -1` |
| control | if 112k, else_if 97k, else 64k, trigger_switch 4.7k, while 275 (27 source sites), random_list 18, random 6, hidden_effect. No `break` |
| scopes | tags, province ids, PREV, ROOT, owner, overlord, emperor, capital_scope, sea_zone, event_target:, area/region/superregion/continent names, provincegroups, `area`/`region = {}`, every_* (10 kinds), random_owned_province |
| variable triggers | check_variable 115k, is_variable_equal 89k, flag triggers 51k |
| static triggers | province_id, has_terrain, area, region, superregion, continent, province_group, has_port, is_sea, is_wasteland, is_island, tag, same_trade_node_as, trade_goods |

**Writes real engine state inside the loop** (everything else is variables, flags or modifiers): add_local_autonomy, add_base_tax /
production / manpower, add_manpower, add_treasury, add_years_of_income, infantry / cavalry / ships, add_building, remove_building,
add_faction_influence, add_trade_modifier. (set_local_autonomy sits in SYS_Colony.001, which never runs.)

**Reads engine state inside the loop**: the `exports` list with `in_loop: true` (70 values; hot ones: local_autonomy, dip_tech, mil_tech,
nationalism, army_size, base_*, manpower, corruption, stability, war_exhaustion, max_manpower, province_trade_power, forcelimits, opinion,
35 `modifier:` totals) and the `engine state` triggers (ownership, subjects, war/embargo, opinion, trade_range, unit counts, faction_influence, advisors, ideas).
No war, AI or tick runs, so all of these are constants of the start state unless one of the writers above or a modifier feeds them.

**Can be ignored**: log, custom_tooltip, set_saved_name, clear_saved_name, override_country_name, hidden_effect (transparent),
custom_trigger_tooltip (acts as AND, ignore its `tooltip`), add_yearly_sailors, add_papal_influence, remove_historical_rival.
**Not ignorable although it looks so**: the treasury. `AI_Tax.003` cuts tax power when `treasury = 7500` and divides by the exported treasury.

## 3. Arithmetic
### 3.1 Numbers [engine]
- A variable is a signed 32-bit integer in thousandths: -2,147,483.648 to 2,147,483.647. An unset variable reads 0.
- Literals: `atoi` of the text gives the integer part; up to 3 digits after the point, right-padded; more digits are cut, not rounded
  (0.0125 = 0.012, also **[notes]**). `-0.5` works. value = integer*1000 +- fraction. No float is involved.
- `which = <scope>`: the same variable in that scope. If that scope does not exist (owner of unowned land) the operand is 0 and the statement still runs.

### 3.2 Operations [engine]
Reference implementation; `a` = variable, `b` = operand, both int32 thousandths:
```cpp
int32_t wrap(int64_t x) { return (int32_t)(uint32_t)(uint64_t)x; }           // low 32 bits
int32_t sat(int32_t a, int32_t b, int32_t r) {                               // sign test only, shared by mul and div
    if (a == 0 || b == 0) return r;
    if ((a > 0) == (b > 0)) return r < 0 ? INT32_MAX : r;
    return r > 0 ? INT32_MIN : r;
}
int32_t mul(int32_t a, int32_t b) { return sat(a, b, wrap((int64_t)a * b / 1000)); }      // truncates toward zero
int32_t div(int32_t a, int32_t b) {
    if (b == 0) b = 1;                                                       // 0.001, logged
    int32_t r = wrap((int64_t)a * 1000 / b);                                 // truncates toward zero
    return (b > -1000 && b < 1000) ? sat(a, b, r) : r;                       // |b| >= 1 cannot overflow
}
int32_t add(int32_t a, int32_t b) {
    int32_t r = wrap((int64_t)a + b);
    if (a > 0 && b > 0 && r < 0) return INT32_MAX;
    if (a < 0 && b < 0 && r > 0) return INT32_MIN;
    return r;
}
int32_t sub(int32_t a, int32_t b) {
    int32_t r = wrap((int64_t)a - b);
    if (a > 0 && b < 0 && r < 0) return INT32_MAX;
    if (a < 0 && b > 0 && r > 0) return INT32_MIN;
    return r;
}
```
- Add and subtract therefore saturate, which matches the in-game observation 2,000,000 + 200,000 = 2,147,483.647 **[notes]**.
- **Multiply and divide saturate only while the true result is in the first wrong-sign window.** 1500 x 1500 = 2,250,000 gives
  2,147,483.647, but 3000 x 3000 = 9,000,000 gives **410,065.408**. True results of 4,294,967.296 and above can come back as any smaller number.
  The wiki ("overflows into the negative") predates the 1.35 checks.
- The intermediate product is 64 bit, so nothing is lost before the division by 1000.
- `x * 0.1` then `* 10` loses a digit; fusing or reordering operations is never allowed.
- `savedata.py` (`fx_mul`, `fx_div`) uses float division and a zero quotient on division by zero: do not copy it.
- MEIOU meets overflows in practice: the commit "some overflow fixes" (d78bb75ab) moves a wealth factor behind two small factors.
  The engine should count saturations and wraps per source line, as a check to show users.

### 3.3 Comparison [engine]
- `check_variable`: a >= b on the raw integers. `is_variable_equal`: a == b. With `value` b is the literal, with `which` the variable or
  the same variable of the scope; nothing else differs. Unset = 0 on both sides.
- AND: all true, empty = true. OR: any, empty = false. NOT: **none** true, empty = true. Trigger `if`: limit true -> its body as AND; else
  the next else_if/else; no branch -> true. Evaluation stops early, without side effects.
- `trigger_switch`: first branch from the top whose value makes the trigger true (numeric triggers: >=), then stop. No match: nothing.

### 3.4 sqrt_variable [engine]
Newton iteration on thousandths, not an exact root (0.5 -> 0.708, 2 -> 1.415, 100 -> 10.001, 12345 -> 111.109):
```cpp
int32_t fsqrt(int32_t v) {                       // v <= 0 -> 0
    if (v <= 0) return 0;
    int32_t g = min((int64_t)v * 1000 / 2000, 100000); if (g == 0) g = v;
    const int32_t eps = (int64_t)v * 10 / 1000;  // 1 % of v
    for (;;) {
        int32_t diff = wrap((int64_t)g * g / 1000) - v;
        int32_t step = g ? wrap((int64_t)diff * 1000 / (2 * g)) : -1;
        g -= step;                               // this step is still applied
        if (!((diff > eps || diff < -eps) && step != 0)) return g;
    }
}
```

## 4. Scopes, events, order
### 4.1 A scope [engine]
Holds: province id or country tag, ROOT, FROM, PREV, and an RNG state. If a province is set, variables are the province's, otherwise the country's.
Entering any scope makes a new one with ROOT and FROM copied and PREV = the scope it was entered from. `if`, `while`, `hidden_effect`,
`random`, `random_list` and `trigger_switch` do not create a scope.
- `PREV = { }` is a scope entry too: inside it, PREV is the scope you came from. That is why `PREV = { set_key = { lhs = X which = PREV } }` copies outwards.
  An engine needs a parent pointer per entry, not a "previous" register.
- In an iterator, one scope object serves all elements; PREV is always the surrounding scope, in `limit` and body.
- Single scopes that do not exist (owner of unowned land, overlord of a free country, unsaved event target): the body is skipped.

### 4.2 Event targets [engine]
One table per event chain, kept in the first event's scope and shared by everything it calls. Saving again overwrites. The whole sim is one chain, so
**targets persist across events and iterations**: a name not saved this time still points to its last province or country.

### 4.3 Nested events [engine]
`country_event = { id = X }` without `days`:
1. needs a country scope (an invalid one logs an error and does nothing); 2. advances the caller's RNG by two steps and makes the new event's base seed from it,
even if the trigger then fails; 3. new scope: ROOT = PREV = the country itself, FROM = the caller's **ROOT** (not the calling scope);
4. tests `trigger` now; 5. runs `immediate` completely, now, inside the caller; 6. only posts a command for the option. Options and `after` run when
the game processes commands, after the outermost effect (here: all iterations) has returned.
With `days`: queued on the date, never reached while paused. `random = N` adds 0..N-1 days.
Data agrees: region, continent and trade node ids handed out by a counter across nested scopes match the committed POP_Init exactly.

### 4.4 Iterators [engine], order and membership
"Lazy" = limit of element n is tested after the body of element n-1 ran. "Pre" = all limits first, then the bodies.

| iterator | order | members | limit |
|---|---|---|---|
| every_province | province id, ascending | land provinces that exist on the map, wasteland included, no sea zones. In the start save: 4458 of 5026 land ids; the other 568 are ids without pixels (2 exceptions: 4405, 4415) [data] | lazy |
| every_country | tag index = order of common/country_tags | countries that own something, plus special tags; list rebuilt when ownership changes; `isValidCountry` filters the rest | lazy |
| every_owned_province | the country's own list: ids ascending from the start setup, later gains **appended** (FRA: ..., 5640, 167, 2361, 3375, 3861) [data]. Read `owned_provinces` from a start save; `cede_province` appends | copy taken at loop start | lazy |
| every_neighbor_province | the province's adjacency list | only neighbours **with an owner** | lazy |
| every_subject_country, every_ally | the engine's own lists | copy at loop start | lazy |
| area, region, `area = {}`, `region = {}` | areas in region.txt order, provinces in area.txt order; no filter at all (sea, wasteland included) | all | lazy |
| provincegroup | file order, **not** id order [data: ID_Region, ID_Cont, ID_TN, ID_SR ascend in file order] | all | lazy |
| every_trade_node_member_province | node member list | all | **pre** |
| every_trade_node_member_country | first appearance of the owner in the node member list, each once, no special tags | owners | **pre** |
| random_owned_province, random_province | candidates that pass the limit, in list order; then one draw | no draw if the list is empty | **pre** |

- `any_neighbor_province` also accepts neighbours that have no owner but a second country tag set (likely controller or native owner); the effect does not.
- Limits of `every_X` see changes made by earlier bodies of the same loop. Order matters wherever a body reads what an earlier body wrote (stockpiles, `while` pickers, ties).
- `while`: tests the limit, runs the body, at most 100,000 passes, then an error line. The sim's outer loop is an ordinary `while`.

### 4.5 Random numbers [engine]
```cpp
uint32_t draw(uint32_t& s) {                     // 30-bit result, two LCG steps
    uint32_t lo = s * 214013u + 2531011u;
    s = lo * 214013u + 2531011u;
    return (((s >> 16) & 0x7fff) << 15) | ((lo >> 16) & 0x7fff);
}
```
- Every scope has a **base seed** and a **state**. A child scope takes the parent's *base seed* for both. It does not take the parent's state and gives nothing back.
- New event: base seed = state = draw(caller state). After `immediate`, the state is reset to the base seed for the option.
- `random = { chance = c }`: runs if draw % 100 < c (c cut to an integer).
- `random_list` with plain weights: draw % sum(weights), then walk the entries. Weights are integers. With `modifier` or `trigger` inside the arithmetic
  differs; the sim has none. No draw if the sum is 0.
- `random_owned_province`: draw % number of candidates, on the *surrounding* scope's state.
- Consequence: inside one event, each new loop over provinces starts with the same number sequence, and `owner = { random ... }` always gives the same first draw.
  This correlation is part of the game's behaviour. Do not replace it with independent numbers.

Where the loop draws: `Set_Offer_And_Bid` (POP_Census.0015, 13 goods, weights 1/1), `Infra_CheckInfra` (POP_Census.0017, 6 types, 50 %),
`random_owned_province` (StartUp_InitNavy, iteration 5), and the seed step of every nested event call. POP_Census.0019's `random_list` is behind `NOT POP_Sim`.
At init: `POP_GetRandomNumber` (POP_StartInit.008, 3 lists of 10).
The start seed belongs to the POP_StartUp.009 event the developer clicked, so it is unknown for committed sims: `seed` in the RunSpec = base seed of the option scope.
A committed result can only be matched statistically for the values these draws reach, exactly for the rest.

## 5. Using the expander
```python
from expand import Library
lib = Library.from_ref('path/to/MEIOU', 'origin/v3.0-ProjectionFix')    # or Library.from_dir('.../MEIOUandTaxes1/src')
tree = lib.expand(lib.event('POP_StartUp.007').immediate)                # list of St(key, op, val, file, line, owner)
lib.call('Set_Offer_And_Bid', (('prod', '1'),))                         # memoised, treat as read-only
```
`file:line` points at the hand-written statement (for `set_key` and friends the call, not the generated wrapper). A number passed as a macro
argument is reported at the line inside the macro, not at the call: a literal index has to track arguments itself.

## 6. Open points
1. `always = $Overflow$` (Census_DisplayVar): how the engine reads a word that is neither yes nor no. Affects only census output figures. [assumed: false]
2. Order of a trade node's member list = `members` order in common/tradenodes. [assumed]
3. Order inside area.txt and region.txt is kept at load. [assumed; proven for provincegroups]
4. Adjacency order (every_neighbor_province, every_neighbor_sea_zone): built from the map at load, order not derived. It matters only where bodies are order-dependent (CE walks).
5. `add_trade_modifier` -> `province_trade_power` while paused: not checked. Both occur in the loop.
6. When `modifier:` totals and derived values (forcelimit, max_manpower, average_autonomy, unrest) refresh after a modifier change while paused. The notes say
   province modifiers are recalculated at every add/remove; country totals and cached averages are unproven.
7. The static findings were read, not executed. The unusual one (multiply wrap) deserves the one-line console check in GAME-QUESTIONS.md.
