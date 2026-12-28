# Recipes: questions about MEIOU's balance, answered with SimMEIOU

For agents and people at a command line. `sm` stands for `./simmeiou.sh cli` (Windows: `SimMEIOU.bat cli`). Everything also exists over HTTP (`GET /api/guide.md`) and as MCP tools (`sm mcp`).
The outputs shown are shortened and from quick looks (60 to 100 iterations) with an early engine: they show what an answer looks like, not what is true about MEIOU today.

Three rules carry all recipes:
- **mock = made up.** If an answer says so, stop: there is nothing to conclude.
- **Several seeds on both sides**, the same number, `seed` left alone. Then both sides roll the same dice and `compare` judges pairs: `clear`, `weak`, `noise`.
- **Equal length.** Prices still move at iteration 100. Settle a question with the usual 350.

## 1. What did this commit do?
"Why did grain prices fall in France with this commit?" First what was changed, then what it did:
```sh
sm sources list new SIM --kind commit                      # commits with a committed simulation; or name any branch, "#224", commit, GitHub link
sm sources diff e876e91c7                                  # with one version: what it changed itself. With two: from the first to the second
sm run e876e91c7^ --seeds 4 --name before                  # ^ = the version it is based on
sm run e876e91c7 --seeds 4 --name after --wait
sm status before --wait
sm compare before after                                    # the world values that differ most
sm compare before after TN_ProvPrc1 --in France            # food price by region, only in France
sm checks after
```
```
21 numbers and 2 files differ; the script itself changed too, not only numbers
    3    3.5  common/scripted_effects/SYS-TN_Misc.txt#TN_GetDmndBudgetAll#TN_DirectBuyPriceMath.BasePrice#0
0.154   0.15  common/scripted_effects/SYS-TN_Misc.txt#TN_GetDmndBudgetAll#TN_GetDmndBudget.mul#0
TN_ProvPrc1 by region: 7 clear
    A      B    B - A          signal  where
6.887  6.446  -0.4464  -6.5 %  clear   all of it
```
**Which of the 21 numbers was it?** Put them back one at a time: `--like` takes a run over with everything, `--set` changes one number of it. The id comes from `sources diff`.
```sh
sm run --like after --name "after, old village price" --set "common/scripted_effects/SYS-TN_Misc.txt#TN_GetDmndBudgetAll#TN_DirectBuyPriceMath.BasePrice#0=3" --wait
sm compare "after, old village price" after -m 'mean("TN_ProvPrc1", place="France")'
```
What this one number explains is the difference here; the sum over all numbers need not be the whole, because they work on each other. Changed script (not only numbers) can only be judged as a whole.

## 2. Find the value that gives a wanted result
"Which spending keeps the nomads at neutral growth?" People do not grow during the simulation; whether they would says `NM_FillLifeC`, and 0.825 is neutral.
```sh
sm knobs list nomad -s v3.0-dev                            # what could do it
sm knobs show needs.budget.NM -s v3.0-dev                  # range, history: who set it to what, and when
sm query base -m 'mean("NM_FillLifeC")'                    # where are we
sm optimize v3.0-dev --iters 60 --knob needs.budget.NM=0.05:0.4 --metric 'mean("NM_FillLifeC")' --want 0.825 --budget 8
```
```
needs.budget.NM  metric         +-  run
           0.15  0.5872  0.0004785  1ddca85c2d807ee8
           0.05  0.5214  0.0005266  e6032b5955d2eedf
            0.4  0.7431   0.001295  eb3026adcd415149
best: needs.budget.NM = 0.4   metric 0.7431 +- 0.001295, goal NOT reached
stopped: the goal is out of reach in these ranges; 3 of 8 points used, 4 seeds each
```
That is an answer too: this knob alone cannot do it. Add a second one (`--knob needs.common_steps=0.5:1.5`), or look for the cause somewhere else (recipe 5).
`optimize` is a simple search and says what it does not know: read `stopped` and the lines with `!`. `--want` takes the first crossing next to the present value; `--max` and `--min` find the nearest hump. The best point is checked once more with other dice.
Finished points are kept: an interrupted or repeated command goes on where it was. When it is found, run it once with 350 iterations against the unchanged version and look at everything else (`compare`, `checks`): a goal reached by
wrecking three other numbers is no solution.

## 3. How strongly does a knob work?
```sh
sm sweep v3.0-dev --iters 60 --seeds 4 --knob needs.direct_food_SF --values 0.75:0.95:3 --metric 'mean("TN_ProvPrc1")'
```
A table of value, metric and spread between the seeds. Rows closer together than the spread are the same. Sweeps show thresholds that `optimize` would run past, and numbers that do nothing: some are
overwritten by a later line of the script, then every row is exactly the same and the command says so.

## 4. A tuning loop
1. Write the goal as a formula and the limits as others: `growth(world="Total Wealth", since=-50)` near 0, `mean("TN_ProvPrc1")` between 3 and 5, `sm checks` without new `bad`.
2. `sm run v3.0-dev --seeds 4 --name base --wait`, note all values.
3. One idea at a time: `sm knobs list ...`, a guess in writing, then `sm run --like base --set ... --name "what I tried" --wait`.
4. `sm compare base "what I tried"` and the formulas. `noise`: the idea did nothing measurable, do not stack the next one on top. `weak`: again with `--seeds 8`.
5. Keep it only if the goal moved and the limits hold. Go on from the new run with `--like`.
6. At the end a full run against `base`, and the change as a patch for a person to read: `sm export "what I tried" patch`. Say what got worse, too.

## 5. Where does a number come from?
```sh
sm code Prov_DoLoy -s v3.0-dev                             # what a function or key means: formulas, who writes, reads and calls it
sm keys search nomad life -s v3.0-dev                      # names of variables; how they combine in regions
sm query base NM_FillLifeC NM_Total TN_ProvPrc1 --in "Eastern Steppe" --top 10
sm query base NM_FillLifeC NM_Total --scope superregion --where "NM_FillLifeC<0.825,NM_Total>1" --sort NM_FillLifeC
sm query base TN_ProvPrc1 --scope superregion --points 6   # the course over time, only for recorded keys (run --record KEY,... adds some)
sm literals search 0.825 --file SYS-Growth -s v3.0-dev     # single numbers of the script; their ids work in --set
sm graphs base --search price                              # MEIOU's own sim graphs, as numbers: sm graphs base prices
```

## 6. The Little Ice Age
```sh
sm run v3.0-dev --seeds 4 --climate maunder --name cold --wait
sm compare base cold Land_AvgTemp Land_CropOutput TN_ProvPrc1 --scope superregion
```
Scenarios shift the climate numbers of the provinces by region, with sources (`realworld/climate`): `1356`, `spoerer`, `maunder`, `coldest`, `modern`; without `--climate` the script stands as it is. The shifts are smaller than the errors of MEIOU's
temperature map in many places (London +2.6 degC, Mecca -4), so read them as "how sensitive is it", not as weather of a province.

## 7. Through HTTP with a token
A person makes the token (web app, "API tokens", or on the machine itself: `sm tokens create "my agent" --scope run --days 30`) and gives it to the agent in an environment variable.
```sh
H="Authorization: Bearer $SIMMEIOU_TOKEN"; J="Content-Type: application/json"; U=${SIMMEIOU_SERVER:-http://127.0.0.1:8900}
curl -s -H "$H" $U/api/me
curl -s -H "$H" -H "$J" $U/api/sources/resolve -d '{"input": "v3.0-dev"}'
curl -s -H "$H" -H "$J" $U/api/runs -d '{"ref": "remote:MEIOU-and-Taxes:v3.0-dev", "name": "base", "seeds": 4}'
curl -s -H "$H" "$U/api/runs/<id>?wait=60&fields=state,iter,error,mock"
curl -s -H "$H" "$U/api/runs/<id>/query?scope=superregion&keys=NM_FillLifeC&top=5"
curl -s -H "$H" -G $U/api/compare/metric -d a=<id> -d b=<id> --data-urlencode 'expr=mean("TN_ProvPrc1", place="France")'
```
On the machine itself no token is needed: leave `$H` out.

## 8. Against real history
```sh
sm history                                                 # what can be compared, and how many observations there are
sm history base                                            # how a run stands against the sources around 1356, with coverage
sm history base --places --top 15                          # where the sources together disagree most with the run
sm history base --metric grain_price --top 10
```
`input` (people, climate) is prescribed by the start script: a miss there is a matter for the start data. `result` (prices, wages, output, soldiers) comes out of the simulation. There is no total score on purpose: say how much of the world is
covered and how sure the sources are (confidence A to D). `realworld/README.md` has the rules, `realworld/FINDINGS.md` what stood out so far.

## Before you report
Say which versions, how many iterations and seeds; which differences are `clear`; what got worse; what you did not check. Give the run ids: anybody with access can open them. The engine has known gaps (`docs/VALIDATION.md`): a finding that matters
is confirmed by a simulation in the game before it goes into MEIOU.
