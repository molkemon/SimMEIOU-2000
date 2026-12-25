# First findings: MEIOU's start of 1356 beside real history

Compared: the finished sim `0e3c3aa4d` (23 December 2026) and MEIOU's population tables of 1300 to 1850 (`history/provinces`, tree `4fb336787`), with the data and rules of this folder.
Repeat it with `python -m realworld.compare` (README.md, "Comparing"). Works are named by their id in `sources.json`.

**Read first**: 237 rows count for 1356, 98 of them guesses. Only 8 % of the game's people live where a population figure better than a guess exists (README.md, "Coverage and limits").
Silence about a region means "no evidence", not "fine". Nothing here says what to change.

In numbers: of the 139 scored rows better than a guess (98 pairs of place and metric), 75 lie inside the range of the source, 42 just outside, 16 above, 6 below. Without the English counties, which are one witness, it is 49 / 42 / 16 / 6.

## 1. MEIOU likely off: the 15 best supported
"In range" is what the sources give as likely. People in thousands. **Sure**: *good* = counts or price series, or several independent works; *fair* = one careful work, or several
estimates; *some* = one estimate, or a doubt named in the row.

| # | place, year | MEIOU 1356 | history [range] | sources | sure |
|---|---|---|---|---|---|
| 1 | **Grain price in Flanders**, 1351-1375, England = 1 | Bruges, Ghent and all Flanders 0.99 | Bruges wheat 1.49 [1.24, 1.79], Flanders wheat 1.23 [1.03, 1.48], Ghent rye 1.67 | espeel-2024, allen-unger-commodities (yearly prices) | good |
| 2 | **Florence, what a town labourer's day buys in grain**, 1351-1375, England = 1 | 0.32 | 1.2 to 1.5; farm labourer: game 0.46, history 0.83 [0.67, 1.04] | allen-2001, clark-gpih-2006 | good |
| 3 | **Catalonia**, people, 1359-60 and 1365-66 | 282 | 429 [382, 477] and 383 [340, 425] (hearths x 4.5); another reading 468 [374, 562] | feliu-1999, rubio-pesta-fam-guerra | good |
| 4 | **Mallorca** (island), people, about 1350 | 79 | 48 [38, 58]; before the plague 63 [50, 76] | rubio-pesta-fam-guerra | fair |
| 5 | **'s-Hertogenbosch**, townspeople, 1374 | 6.4 for all towns of the province | 14.5 [11, 18] for this town alone, without Breda and Bergen op Zoom | blockmans-1984 (tax count) | fair |
| 6 | **China, share of townspeople** | 6.0 % | 12 % [8, 15] in 1290 and 10 % [8, 12] in 1391, places above 2,000 people | xu-vanleeuwen-vanzanden-2018 | fair |
| 7 | **Florence**, townspeople, 1352 | 77 | 42 [38, 50] in 1352, 60 [39, 81] in 1373, 55 [49, 60] in 1380; before the plague 90 to 110 | munro-2013, malanima-urban | fair: the province holds smaller towns too |
| 8 | **Bruges and Ypres** (one province), townspeople | 97 | Bruges 46 [30, 50] about 1350 and 40 to 45 after 1384; Ypres 20 to 30 in 1300, 10.5 in 1412 | blockmans-1984, lambert-sicking-2024, derville-2002 | fair: smaller towns |
| 9 | **Hamburg**, townspeople | 13.8 | 10 [7.5, 12] before the plague, 4 [2.5, 6] after it, 7.9 [7, 9] in 1376 | reincke-1951 | fair: one author; smaller towns |
| 10 | **Hungary** (kingdom), people | 3,294 | 1,500 to 2,400 [1,200, 3,000] for 1300 to 1330, before any plague | kubinyi-1996, national-atlas-hungary-2021 | fair: nothing for 1356 itself |
| 11 | **Spain** (modern borders), people, 1351 | 6,104 | 3,750 [2,440, 5,060]; before the plague 5,000 [3,250, 6,750] | alvarez-nogal-prados-santiago-2020 | some: one group of authors |
| 12 | **Silesia**, people | 705 | 326, 377 and 488 [212, 659] in 1340 | guzowski-2015 (three scholars' estimates) | some: borders |
| 13 | **Little Poland with Mazovia**, people | 1,147 | 690 [450, 930] in 1340 | guzowski-2021 | some: the region also holds Podlachia; the kingdom as a whole fits |
| 14 | **Kyoto, what a labourer's day buys in grain**, 1351-1375, England = 1 | 0.68 | 0.18 [0.13, 0.24] | saito-takashima-2020, clark-gpih-2006 | some: rice against wheat |
| 15 | **Japan**, people, 1356 | 11,033 | 7,570 [6,500, 9,000] | bassino-2017 | some: drawn between 1280 and 1450; see section 3 |

In all of these the people are **input** (the start script prescribes them, the run hardly changes them); prices and wages (1, 2, 14) are the **result** of the simulation.

## 2. Patterns
**Too full or too empty.** Of the 13 countries and regions of Europe and Japan with a scored figure better than a guess, 10 hold more people than the best estimate and three fewer
(Catalonia, Brabant, Poland; Italy as a whole and its south also stand lower, but the source counts more land there). Most stay within the ranges: England 1.06 of the best figure, Tuscany 1.15,
Portugal 1.22, Centre-North Italy 1.24, Denmark 1.30, Navarre 1.37, Sweden 1.45, Japan 1.46, Spain 1.63, Mallorca 1.65. **Within Spain the people sit in other places**: too few in Catalonia, too many in the rest.

**The plague takes less than the sources say.** For Europe and the Near East 52 loss figures can be set beside the script's `POP_DeathFactor`. 48 are higher, and in 41 cases the script lies below the lowest
value of the source. For whole countries and regions the middle case is 31 % in the sources against 14 % in the script (England 46 against 16, Denmark 45 against 10, Norway 38 to 60 against 7, Navarre 36 to 50 against
14, Egypt 29 to 41 against 11); cities stand further apart. This is not simply "too many people in 1356": England's table of 1350 already holds a loss of 22 %, and MEIOU's Italy, Sweden and Denmark
start from fewer people before the plague than the sources have, so that the result after it comes out within their ranges. Plague figures are shown, never scored.

**Between 1300 and 1356** MEIOU loses 35 % in England, 20 % in France, 19 % in Italy, 21 % in Spain, 10 % in Denmark, 6 % in Sweden. The sources give 28 % (to 1350) to 42 % (to the 1360s) for Centre-North Italy,
about 45 % for England and about 40 % for Denmark. The question whether the start should lie nearer to MEIOU's own table of 1400 has no single answer: Italy and England fit as they are, Spain, Denmark, Sweden and Hungary
lean towards fewer people.

**Towns.** In the tables of 1350 and 1400 Europe's country people fall by 27 %, its townspeople by 2 % (6.87 to 6.75 million). The share of townspeople in 1400 therefore jumps above the estimates: Italy 28 % against 14 [9, 19],
its south 29 against 8.5 [5.5, 11.5], Tuscany 28 against 15 [10, 20], Spain 14 against 7.5 [5, 10], Portugal 14 against 4 [3, 6], France 10.5 against 5 [3, 6]. Some of those sources leave out small towns, so part of the gap is
definition. The Low Countries go the other way (the Netherlands 17 % against 31.5 [25, 38], all places with town rights), China too (row 6), while single Chinese giants look large: Nanjing with 400 is far above 95 [76, 114] in 1290
and more like the capital it became after 1368; Hangzhou with 846 stands above 575 [374, 776] in 1290.

**Prices of grain are almost flat across northwest Europe.** In the game Flanders, Strasbourg, Frankfurt and England differ by 1 to 2 %. The price series of 1351-1375 spread from 0.84 (Strasbourg wheat) to 1.49 (Bruges wheat)
of the English price. Florence is dearer than England in both, but by 2.4 times in the game and 1.53 [1.28, 1.84] in the accounts, which explains about a third of the gap in row 2. Cairo and Damascus fit.

**Product per head** fits in relation: England, Holland, France, Spain, Sweden and Centre-North Italy stand inside or near. Only Anatolia is high (twice its place in the Maddison figures; one estimate for 1348).

**MEIOU's tables recover from the plague too early in many countries.** From 1750 on they follow the estimates closely (middle ratio 1.00 to 1.02, half of the places within about 10 %). Around 1450 the middle place stands 15 % too high
and 6 of 15 countries and regions more than 25 %; around 1500 it is 14 % and 9 of 33. The sources see the low point last until about 1500 there:

| place, year | MEIOU's table | history [range] | source |
|---|---|---|---|
| England 1450, 1522 | 2,934, 3,660 | 1,900 [1,600, 2,400], 2,350 [1,840, 2,920] | broadberry-campbell-leeuwen-2011 (B) |
| France 1440 | 13,797 | 9,500 [7,000, 10,000] | le-roy-ladurie-1975 (C) |
| Tuscany 1450, 1500 | 716, 844 | 420 [336, 504], 561 [449, 673] | breschi-malanima-2002 (B) |
| Kingdom of Naples 1450 | 1,928 | 1,035 [874, 1,380] | ryder-1998 (C) |
| Sicily 1439, 1500 | 614, 797 | 420 [350, 450], 525 [500, 630] | morreale-2020 (C) |
| Valencia 1489 to 1510 | 374 to 379 | 230 to 250 [200, 300] | ladero-2004, rubio-pesta-fam-guerra (B) |
| Hungary 1495 | 4,248 | 2,239 to 3,109 [2,000, 3,500] | kubinyi-1996, fugedi-1992 (B, C) |
| Sweden 1570 | 669 | 440 [352, 528] | palm-2016 (B) |
| Denmark 1525 | 907 | 550 [450, 650] | aarhus-reformation (C) |
| Norway 1520 | 468 | 150 [110, 200] | lokalhistoriewiki-befolkning (C) |

The Netherlands, Holland, Flanders and Centre-North Italy fit in the same years. A start in 1356 uses the table of 1350 for the people (the table of 1850 also enters the size of the farmland), so this does not touch it.

## 3. Historians disagree
- **Japan** 1300 to 1400: 7,000 to 12,500 depending on the author. MEIOU's 11,033 is near the top, but inside the range of mcevedy-jones-1978 (seen only second hand).
- **China** 1340 to 1351: 85,000 to 124,000 before the wars, about 60,000 in 1368. MEIOU's 78,085 lies between. All six figures are second hand (D).
- **India**: 190,000 [95,000, 380,000] in 1360 (D) against 90,422. Durand, who reports it, calls it insubstantial himself.
- **Cairo**: 79 to 450 before the plague. MEIOU has 351, far above 175 [150, 200] in 1420.
- **Great Zimbabwe**: 1.6 [1.1, 2.0] by houses against 11 to 20 in the older literature; MEIOU 12.4.
- **Paris** 1328: 80 or 210 to 228. MEIOU 187 after the plague.
- **Korea**: 3,250 (HYDE, D) or 4,800 to 7,500 for 1392; MEIOU 6,132.
- **Castile** 1300: 3,000 to 4,500 (the ranges reach 6,075); MEIOU 4,789 in 1356.

## 4. Not comparable, or too thin
- **Cities that look too big by a lot** (Bari 71 against 6 to 13, Ancona 65 against 10 to 25): the game counts all towns of a province. Rows 7 to 9 are in the list because the sources there cover the main towns.
- **Agreement with Chandler's cities** proves nothing: 21 of 52 are the same numbers.
- **Poland's townspeople**, 5 % against 15 [10, 20]: the source counts every chartered place, many with a few hundred people.
- **France's soldiers**, 132 against 45 [31, 50]: men in royal pay in September 1340, not everybody who could be called up. The same source gives England 14 to 32, the game 22, so the relation of the two is far apart (6 against 1.4 to 3.3). Unchecked.
- **England's state revenue**, 5.3 % of the output against 1.7 to 2.6 [1.3, 3.9] in four rows of two works: three of the rows leave out the crown lands.
- **Vienna and Krakow grain** (dearer in the game by 3 to 5 times): old measures in the data set are doubtful.
- **Mali, all of Africa, armies of Ethiopia's neighbours, the southern Amazon**: orders of magnitude at best (D). Ontario: 159 against 10 to 24 for one of several peoples there, second hand, unchecked.
- **Nothing to say** about the people of Germany, Bohemia, Russia, the Ottoman lands, Syria, Egypt, the Maghreb, Persia, Central Asia and Southeast Asia in 1356.

## 5. What the climate means for 1356
- The script's maps show about **1961 to 1990**. The years 1340 to 1370 were cooler by 0.4 to 0.6 degC in most of Europe, Russia, the Near East, Central Asia, Japan and Korea and by 0.2 to 0.4 in the tropics and China (`climate/README.md`;
  confidence C, for China and Tibet B; the methods disagree from +0.1 to -0.8 for Central Europe).
- The **maps' own error is larger**: at the measured places the yearly mean is off by +3.3 in the British Isles, +2.7 in Italy and the Balkans, +2.0 in Japan, -1.9 in India (middle cases). Winters are too mild by about 5 to 6 in Britain, Eastern Europe and Japan, partly
  because the script puts January at the mean minus 0.4 of the yearly range. Rain is right (middle case 1.02).
- So the start stands on a climate that is too warm for 1356 in most of Europe, more by the maps than by the Little Ice Age.
- **On the harvest**, worked out with the script's own rules for the scenario `1356` (mean over provinces, land and yield together): Scandinavia -15 %, Russia -15 %, Germany to Poland -11 %, Central Asia -10 %, North China -8 %, France and the British Isles -3 %, Iberia, Italy
  and the Balkans -3 %, India and most of the tropics about 0. Harvests change in steps: most provinces lose nothing, a few a whole crop.
- What this does to prices, industries and the plague was **not tested**: no complete run with the scenario exists yet. The number of people would not follow, it is input. Rain is unchanged in all scenarios for lack of evidence.
