# Real history beside the simulation

What people, prices, wages, mines, states and the weather were like, with a source for every number, and how to compare it
with a finished start simulation. The start of the simulation stands for 31 December 1356.

| file | what |
|---|---|
| `metrics.json` | what can be compared, how it is read from the sim, units, how to weigh it |
| `places.json` | 360 cities, mines, salt sites and ports and 235 historical units as MEIOU provinces, by batch and priority |
| `data/<batch>.csv` | the observations, one row each |
| `sources.json` | the works they come from |
| `merged.csv` | rows that two batches had both taken from one source: which was dropped, which stayed |
| `climate/` | temperature and rainfall shifts for the climate scenarios (own format) |
| `compare.py` | the comparison with a finished sim, MEIOU's population tables or a save game |
| `FINDINGS.md` | what the first comparison shows |
| `API-NOTES.md` | how the server and the web app use `compare.py` |
| `../tools/realworld_check.py` | checks all of it, lists gaps |

## Coverage and limits: read this before believing a number
4,610 observations from 375 works, 4,354 of them not about the weather. That sounds like more than it is.

- **Only 237 count against the start of 1356**, and 98 of those are guesses (confidence D). History has little to say about the ten years after the plague.
  Everything else serves the long view and the population tables.
- **Only 8 % of the game's people live in places with a population figure for that time better than D**: England and its counties, Brabant, Spain with Catalonia, Navarre and Mallorca, Portugal,
  Italy, Denmark, Sweden, Poland, Japan. The 63 % in the summary come from single guesses for China, India and Africa.
- **No population figure to score at all** for the Ottoman lands, Syria, Egypt, the Maghreb, Persia, Central Asia, Southeast Asia, Germany, Bohemia, Russia and Hungary around 1356;
  one weak third-hand figure for France; one for the Americas (a corner of the Amazon).
- **Cities outside Europe rest almost entirely on Chandler 1987** (all D), read in the table of Reba et al. 2016. He seldom says how he got a figure.
  **MEIOU seems to use the same list**: of 52 places with his figure for 1350, 21 have that number in the game (within 4 %) and 10 more are within 12 %. Such a match proves nothing. `compare.py` marks the
  21 as `echo`.
- **The 26 English counties are one witness**, not 26: shares of the poll tax of 1377 times a national total. Together they have the weight of one row. Nearly all stand at 1.06 of it in the game,
  which suggests that MEIOU's table comes from the same tax lists.
- **Model figures are not observations.** 332 rows come from models: HYDE, Our World in Data (which is HYDE before 1800), climate grids. HYDE's numbers for 1300 and 1400 rest on older handbooks. For large
  parts of Asia, Africa and America there is nothing else.
- **Many works, few witnesses.** Italy leans on Malanima and co-authors, Spain on one group around Prados de la Escosura, the Hanse towns on one article of 1951, prices on the data set of Allen and
  Unger, the product per head on the Maddison project. `evidence` in `sources.json` marks works with a common origin; they count once.
- **Checked against the source**: the rows of 1340 to 1375 and of the most important places. 579 rows say `unchecked` in their note and have confidence C at best. A check says that the number stands in the
  source, not that the source is right.
- **Second hand**: Japanese regional figures through tables of the Japanese Wikipedia, six totals for China in 1340 to 1368 through the Chinese one. The notes say so.
- **Too little to compare**: salt, iron, silver and cloth output; salt, iron and cloth prices; state revenue in silver; literacy. Wages of the time only for England, Florence, Bruges, Cairo and
  Kyoto; grain prices for northwest Europe, Florence, Crete, Constantinople, Cairo, Damascus, Delhi, Krakow (doubtful) and one weak series for China. `--coverage` lists what cannot be scored.

## Comparing
```
python -m realworld.compare --map static.json --result 0e3c3aa4d               summary per metric; --regions, --places, --rows, --json FILE
python -m realworld.compare --map static.json --tables <MEIOU src folder>      MEIOU's population tables of 1300 to 1850
python -m realworld.compare --map static.json --save x.eu4 --keys keys.txt     a save game; keys.txt of the version that wrote it
```
`static.json` is the map file the server keeps for a source tree. In a program: `from realworld import compare`, see the head of `compare.py`.

- **Verdict**: `inside` the range, `near` (just outside, see `near` in `metrics.json`), `low` or `high` (the game is below or above), `not_comparable` with a reason.
- **Which year**: the start of the game is compared with 1340 to 1380, weighted by closeness (1 for 1351-1365, 0.7 to 1375, 0.5 to 1380 for the sake of the English poll tax of 1377, 0.3 before 1351). People counted before the plague are shown, not scored. A save game is compared with what lies within
  25 years. The population tables are compared with every year: within 10 years of a table directly, otherwise on a line between two tables, but never on a line through the plague; the table of 1350
  stands for the time just before it, as the script uses it.
- **Weight**: confidence (A 1, B 0.7, C 0.4, D 0.15) x closeness in time x weight of the metric. All rows of one metric and place together have one vote; parts worked out from one national figure
  share the vote of one row.
- **Relations**: prices, wages, product per head and output have no common unit with the game. Rows of the same kind are scaled by one common factor, then the differences between places are judged.
  That needs three places. The factor swallows part of every error: with few places a single wrong one pushes the others the other way.
- **Cities**: the game has one number for all towns of a province. `low` is a clear miss, `high` may be the other towns; `places()` calls it `wider`.
- **`places()`** joins the rows of one place: `off`, `above` (more people than any figure from before the plague), `disputed`, `edge`, `wider`, `thin` (only guesses), `fits`.
  **`around()`** adds places with figures from about 1300 and about 1400 but none for 1356: a value outside both ranges says something, one between them does not.
- There is no total score, on purpose. A summary always shows how many places and how many of the game's people stand behind it.

## Collecting: the short version
1. Take the places of your batch in `places.json`, priority 1 first. Groups (England, Lower Yangzi) are worth more than single towns.
2. Write `data/<batch>.csv` and add your works to `sources.json` (several people at once: `sources/<batch>.json`, merged afterwards). Give a work that repeats an
   older one the same word in `evidence`.
3. Years: 1340 to 1380 first, because only they are scored. Then 1300, 1400, 1450 ... 1850 where a good series exists.
4. Copy numbers from a source you have opened. No number from memory, none without a page, table or data column in `locator`.
5. Several sources disagree: one row each. Do not average them.
6. Do not look up the sim's value before you have written your row. It must not steer which source you believe.
7. `python tools/realworld_check.py <batch>` until it reports no errors, then `--coverage` for what is missing.

"No usable evidence" is a result: say in your report which priority 1 places have none, never fill them with a guess.

## One row
`id,metric,place_type,place,place_label,year,year_to,low,best,high,unit,source,locator,method,confidence,basis,note`

The two rows below only show the format, their numbers are made up.
```csv
italy-balkans-001,city_population,group,venice,Venice,1338,,90,110,120,thousand,example-2000,p. 12 table 3,estimate,B,city+suburbs; pre_plague,converted from men able to bear arms
italy-balkans-002,grain_price,group,florence,Florence,1351,1365,5.1,6.4,8.0,g Ag/hl,example-2000,appendix 2 column 4,record,B,abs:g Ag/hl wheat,15 yearly prices; range = quartiles
```
- `id`: file name, dash, running number. Never reuse one.
- `place_type`, `place`: normally `group` and an id of `places.json`, for single cities too. `province` with a MEIOU number, `area`, `region`, `country`
  (tag) only for something that is not in the list.
- `year`, `year_to`: one year, or a period for averages and for "around 1350" (1340 to 1360).
- `low`, `best`, `high`: see "Ranges". Decimal point, no thousands separators. People are in **thousands**.
- `unit`: for direct metrics exactly the unit of `metrics.json`.
- `method`: `count` (census, hearth list), `record` (prices, wages, accounts), `reconstruction` (built from several records), `estimate` (a scholar's
  judgement), `model` (computed, such as HYDE).
- `basis`: what exactly is counted. Useful words: `walls`, `city`, `city+suburbs`, `towns>=5000`, `hearths*4.5`, `taxpayers*5`, `pre_plague`, `post_plague`,
  `borders=1300`, `baseline=1961-1990`, `field_army`, `paper_strength`. Several with `; `.
- For **relative** metrics `basis` starts with one of these, and rows with the same metric, source and basis form a set:
  - `abs:g Ag/hl wheat`: the plain number in the unit of the source. A set needs three places or more to be of use. Spell it the same in every row.
    Grams of silver per hectolitre and kilograms of grain a day are compared across sources (`across_sources` in `metrics.json`), the rest within one source.
  - `rel:london`: this place divided by London, unit `ratio`.
  - `share:europe`: percent of the total of Europe, unit `%`. Only for output metrics.

A source: `{"id": "broadberry-2015", "authors": "...", "year": 2015, "title": "...", "publication": "...", "doi": "..."}`, plus `url`, `isbn`, `note` where useful.
Facts are free, sentences are not: never copy text or whole tables.

## Ranges and confidence
`low` to `high` is where the truth lies in about four of five cases in the eyes of the source, or your widening of it. No range in the source: A 10 %, B 20 %,
C 35 %, D a factor of two, to both sides.

| | when | examples |
|---|---|---|
| **A** | counted close to the time for this place, or a measured series; conversion small and agreed | Florentine catasto 1427, price series from accounts, instrument temperatures |
| **B** | good records with a conversion people argue about, or careful modern reconstruction with stated error | England from the poll tax of 1377, France from the hearths of 1328, city figures from tax rolls |
| **C** | a scholar's estimate from thin or indirect evidence, or a value carried over from another time or place | most countries around 1350, most cities outside Europe and China |
| **D** | a guess, a contested order of magnitude, a chronicler's number, a gridded model for one province | the Americas before contact, Africa, HYDE for one city |

One step down for each of: counted more than 25 years away, borders that fit only `fair`, a second-hand number whose origin you could not see. A figure
repeated by many handbooks is still one source.

## Borders
- `fit` says how well the provinces match the unit. For most modern countries the true area of the provinces was compared with the real one
  (`map_km2`, `reference_km2`): France 0.99, Germany 1.00, Japan 1.00, England 1.01, Zhejiang 0.96. Large gaps are wasteland (Iran, Brazil), which costs no people.
- Choose the group whose borders the source uses. `france-modern` and `france-1328`, `denmark` and `denmark-modern`, `poland-kingdom` and `poland-modern` exist
  for that reason. Authors mean different things by "Germany", "China" or "India": write the borders in `basis`.
- Source covers more or less than the group: rescale only when the part is known (put the factor in `note`), otherwise leave it and lower the confidence.
- A city is compared with all townspeople of its province. `shares_province_with` marks places that share one.

## The plague, 1346 to 1356
The start date is a few years after the first wave and before the second (1361 to 1363). A figure for "1350" can mean either side of a loss of a third or more.
- Write `pre_plague` or `post_plague` for every count of people between 1340 and 1370, judged by the month it reached that place, not by the year alone.
- Rough arrival (confirm it for your places): lower Volga and Crimea 1346; Constantinople, Sicily, Alexandria, Marseille 1347; Italy, Spain, most of France,
  southern England, Syria, Cairo, Tunis 1348; northern England, Ireland, the Rhine, Austria, Norway 1349; Scotland, Denmark, northern Germany 1350;
  Novgorod 1352, Moscow 1353. For Bohemia, Poland, Milan and parts of the Low Countries the size of the loss is disputed. For India, China and
  Africa south of the Sahara it is not established that this plague came at all; China's loss belongs to wars, floods and epidemics from the 1330s to the 1360s.
- Not known whether the plague came (China, India): `no_plague_shift`. The source does not say which side it means: `plague_unknown`.
- `pre_plague` people are kept for the long view and not scored against 1356. Do not lower them yourself. If the source gives a mortality, add a
  `plague_mortality` row.
- Best are counts of 1351 to 1365. Next best is one of 1366 to 1380 (England 1377): record it for its own year.
- Prices and wages: 1351 to 1360 is a time of shortage and wage laws. Prefer averages of 1351 to 1375, and give one of 1331 to 1345 as well if you can.

## What the sim's numbers mean
Proven with the source tree 4fb336787 and the finished sim 0e3c3aa4d.
- **People are thousands.** The script that wrote MEIOU's tables divides persons by 1,000, and the game prints the keys with a "k". Paris: table 1350 rural 368.193,
  urban 222.5; the start script makes 294.6 + 186.9 = 481.4 of it; `Class_Total` at the end is 482.2.
- **Classes count everybody, families included**: SF peasants + NM nomads + RE townspeople + NO nobles + BG burghers + CL clergy = `Class_Total`. Men fit for war are a
  separate key (`NO_MP` = a quarter of `NO_Total`, 10 % for commoners). Literati (LT) are 1 % of RE and inside it. BG is a small elite of merchants, 0.1 % of all people.
- **Townspeople**: nobles, clergy and burghers are taken out of town and country alike. `Class_Total * RE / (SF + NM + RE)` undoes that. It gives back the
  city figure of the start data within -1 to +13 % (98 % of the 805 provinces with 10,000 or more; the plus is the 1 % of peasants the script adds).
- **Money** is ducats a year in a closed economy, without an exchange rate. **Goods** have no unit of weight. The script's yearly need of 1,000 common people is
  food 0.11, salt 0.018, fibre 0.03, fuel 0.01, consumer goods 0.02. That is the basket of `gdp_per_head`.
- **Wages** are prices of a labour unit that differs by class: only the same wage in different places can be compared.
- **Bullion** is income of the mines in money. The three goods "raw materials", "consumer products" and "exotics" are mixtures; there is no wine, iron or wool of its own.
- **Soldiers** are thousands of men in EU4's manpower unit (`*_MPMaint`, "current manpower" in the script).
- **Climate**: `Land_AvgTemp` in degC, `Land_SeasonalTemp` = warmest minus coldest month, read from maps of about 1961-1990. In many places the maps are wrong by more than the whole Little Ice Age
  (`climate/README.md`): use climate scenarios as shifts, and judge absolute values place by place. `Land_Rain`: 1.0 is 4,000 mm, printed on the scale picture. The start script itself changes it in West
  Africa (x 1.2) and Yucatan (x 0.6).

`role` in `metrics.json` says who is to blame for a miss. People, class shares and climate are **input** that the start script prescribes. Prices, wages,
output, revenue and soldiers are the **result** of the simulation.

## Where the people of 1356 come from
`POP_Setup.001`, before the first iteration, for every land province:
1. **Country people, by regional totals** (2,061 owned provinces, 249 million): `POP_1350_distributions` spreads a total per region (Egypt 3,320, Japan 10,630, India 90,500
   thousand) over its provinces, by `pop_level` of the province file times the pixel size of the province. A corrected map therefore moves people within a region, not between regions.
2. **By table** (794 owned provinces, 61 million, mostly Europe): `starting_rural_pop_1350` replaces that. In Europe and East Africa it is multiplied by
   (`POP_DeathFactor` - 0.02), the town figure by (`POP_DeathFactor` + 0.02). The factor lies between 0.75 and 1 in Europe, 0.87 in the middle. Elsewhere the factor takes nobody away, it only sets devastation.
3. **China** (261 provinces, 78 million): `base_tax` x 10 replaces both, without a plague factor. In other places `base_tax` is ignored.
4. **Townspeople**: `starting_urban_pop_1350`; where that is below 1, `base_production` x 10 (Cairo 35 -> 350, Nanjing 40 -> 400).
5. `StartUp_InitClass`: at least 5 (thousand) country people, towns below 2.5 raised to 2.5, plus 1 % of the peasants as townspeople; then nobles (80 % of 1.5 % and
   regional extras), clergy (0.8 % and extras) and burghers are taken out in proportion.
6. The iterations leave these numbers alone, except burghers. "Finalise" adds one year of births, deaths and moves.

Check of steps 2 and 3 against the finished sim: Europe 766 provinces, middle ratio 1.009 (694 within 5 %; the rest are very small or were given a new town);
China 261 of 261 within 5 %.

**The tables 1300 to 1850** (rural and urban in steps of 50 years) exist for about 790 provinces, nearly all in Europe. Totals, in millions:

| | 1300 | 1350 | 1400 | 1500 | sim start |
|---|---|---|---|---|---|
| England | 4.24 | 3.30 | 2.50 | 3.59 | 2.74 |
| France (modern) | 16.58 | 15.96 | 11.67 | 15.92 | 13.20 |
| Italy (modern) | 10.11 | 10.04 | 7.09 | 10.15 | 8.22 |
| Germany (modern) | 9.06 | 8.92 | 6.54 | 9.06 | 7.75 |
| Western Europe | 57.1 | 54.7 | 39.9 | 54.7 | 45.9 |

So outside England the 1350 table is still nearly the level of 1300, and the start of 1356 lies about 20 % below 1300 while the same table loses 30 % by 1400. What the
data say about that: `FINDINGS.md`. The tables are MEIOU's own reading of the literature: something to compare, never a source.
```
python tools/realworld_check.py --tables <MEIOU src folder> --out data/realworld/meiou_population_tables.csv      one line per place
python tools/realworld_check.py --sim <sim commit or result.npz> --map <static.json> --out data/realworld/sim.csv    every metric at every place
```

## Limits
- Three fifths of the world's people in the sim come from totals per region. Comparing single provinces there tests the spreading rule, not history.
- MEIOU leaves out wasteland and part of inner Africa (its comments put about 12 million people outside the provinces).
- Tolerances, weights and `fit` are judgement. Never quote one total score, always coverage and spread.
- History knows little around 1356 for most of the world. Empty is better than invented.
