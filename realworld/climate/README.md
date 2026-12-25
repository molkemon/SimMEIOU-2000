# Climate: the maps of the mod, the Little Ice Age, and the scenarios

| file | what |
|---|---|
| `anomalies.json` | change of the yearly mean temperature against 1961-1990 for 27 climate regions and 13 periods: low, best, high, confidence, every piece of evidence; winters and summers of Europe; droughts and glaciers |
| `scenarios.json` | six climates for the run builder: `script` (default), `1356`, `spoerer`, `maunder`, `coldest`, `modern`; one row per superregion |
| `temperature_scale.json` | the three temperatures of every province as the script has them and with the scales read right, **our fix, not part of MEIOU** (below) |
| `../data/climate.csv` | measured means of 1961-1990 at 43 places (rain at 36), to check the maps |
| `../../tools/climate_scenario.py` | scenario -> overrides of the climate numbers of any source tree; harvest tables; checks |
| `../../tools/climate_build.py` | builds the climate files above from the published data |
| `../../tools/temperature_scale.py` | builds `temperature_scale.json`; the fix as overrides for any source tree |

## Which climate the script has
`provsize.py` turns six pictures into numbers per province: every pixel takes the value of the nearest colour of a scale picture, a province the mean of its pixels.

| picture | key | scale | what it shows |
|---|---|---|---|
| `AvgTemp.png` | `Land_AvgTemp` | -20 to 31 degC | mean yearly temperature |
| `SeasonalTemp.png` | `Land_SeasonalTemp` | 0 to 58 degC | warmest minus coldest **monthly mean** (not the range of extremes, which would be 10 degC more) |
| `DailyTemp.png` | `Land_DailyTemp` | 0 to 20 degC | daily highest minus lowest, yearly mean |
| `Rainfall_simple.png` | `Land_Rain` | 0 to 1 | yearly rain, **1.0 = 4,000 mm**: the numbers are printed on the scale picture |
| `inundation.png` | `Land_Inundation` | 0 to 1.5 | share of flood land, classes 1 / 2 / 3 count 1 / 1.5 / 1.5 |
| `soil.png` | `Land_Soil` | 0 to 1 | soil class divided by 7 |

**Period: 1961 to 1990.** Nearly certain for the daily range: the map shows a spot of 13 to 15 degC over Poland where 7 to 8 are right. That is a known mistake of the
0.5 degree climatology 1961-1990 of the Climatic Research Unit (`cru-cl-1-quality`: Polish stations with monthly extremes instead of means), passed on to its
monthly series 1901-1995. CRU CL 2.0 and WorldClim 2.1 do not have it. The seasonal map fits the same family (correlation 0.98 over 3,994 provinces against CRU CL 2.0, middle difference +0.5). For the yearly mean and the rain the period cannot be proven: 1961-1990 and 1970-2000 fit
equally well, they differ by less than the reading error of the colours. We take 1961-1990 for all of them.

**How good the numbers are.** Against CRU CL 2.0 the yearly mean of a province is typically off by 1.4 degC; one in ten is more than 2.1 too cold, one in ten more than 3.0 too warm. It is not noise:
- 12 to 18 on the map is too warm by about 2 (France +2.7, Italy +3.2, British Isles and Japan +3.5), 18 to 28 too cold by 1 to 2 (West Africa, India), below -4 too cold by 2 to 3.
  This is a reading error with a known cause, see "The temperature scales".
- Coasts read the colour painted into the sea (Venice +5, Constantinople +4).
- Rain is good: middle case 1.02 of the measured value, half of the places within 0.97 and 1.09.

This is more than the whole Little Ice Age. So the scenarios are **shifts** and never replace a province's number by a historical one.
`python tools/climate_scenario.py SRC --baseline` prints the comparison.

The commented line `subtract_key = { lhs = Land_AvgTemp value = 1 } ## GLOBAL WARMING` in `SYS-Land.txt` would have cooled the whole world by 1 degC. The evidence gives 0.2 to 0.7 around 1356,
depending on the region, and about 1 degC or more only for Russia, Siberia, Central Asia and western North America in their single coldest decade.

## The temperature scales: a reading error, and our fix
The scale pictures of the three temperature maps are drawn 10 % darker than the maps (brightest yellow 229 against 254). `AverageRange.png` is a pixel-exact cut-out of the bar inside `AvgTemp.png`, so it is in the original
picture. The nearest colour in RGB therefore lies too far towards bright yellow on the cold side (too warm) and not far enough beyond yellow on the warm side (too cold). In addition the bars are dithered, and `provsize.py` takes a single pixel row.
The pictures alone show it: dividing the scale by 0.9 brings the colours of the land from 17 to 6 (yearly mean), 22 to 5 (seasons) and 34 to 1 (daily range) of the nearest scale colour; the rain scale fits best without a factor.
Straightening the corrected reading against CRU CL 2.0 gives scale ends of -20 and 31 degC: the range in `provsize.py` is right. The map is not shifted either (best fit at 0 to 2 pixels in 13 regions).

`tools/temperature_scale.py` averages each column of the scale and divides by 0.9; no measured climate goes into the numbers. Error against CRU CL 2.0 in 4,000 provinces, before -> after:

| | mean error | rms | worst tenth |
|---|---|---|---|
| yearly mean | 1.53 -> 1.11 | 1.90 -> 1.38 | 3.14 -> 2.30 |
| summer minus winter | 1.89 -> 1.45 | 2.28 -> 1.82 | 3.58 -> 2.90 |
| daily range | 0.73 -> 0.74 | 1.11 -> 1.12 | 1.55 -> 1.60 |

A curve fitted to CRU CL 2.0 on top (tested on held-out blocks of 15 degrees) would only reach 1.05 for the yearly mean: what is left is in the map, not in the scale. Better: Europe, Japan, Korea, China, the tropics. **Worse**: Persia, Central Asia,
western North America, the Andes and above all the Mexican highlands (0.4 too warm -> 2.2 too cold), where the old error hid one of the map itself; the seasons of Europe and Anatolia (about 0.6 further off).

It is **not harmless in a run**: the script's thresholds were set with the wrong temperatures. The maize of the valley of Mexico (2,350 degree days) fails, and dry provinces that drop below 15 degC gain land (below).
```
python tools/temperature_scale.py --report
python tools/temperature_scale.py --overrides SRC --out overrides.json
```
Numbers of a version that differ from the ones this was built for are left alone.

## How the shifts were made
1. **Fields**: Neukom et al. 2019, six methods, 8 of 100 members each. A region is the mean over its provinces by area. Median, 10th and 90th percentile of the 48 members.
2. **Independent regional series**, each against its own 1961-1990: PAGES 2k 2013, Luterbacher 2004 and 2016, Dobrovolny 2010, Wilson 2016, Wang 2018, Ge 2013.
   Two of them are not independent: the Europe series of PAGES 2k is the one of Luterbacher 2016 (equal in all 2,003 common years, so it is used once), and Wang 2018 is a composite that
   contains the Asia series of PAGES 2k (Cook et al. 2013) and Ge 2013. Series in ten year steps count with the decades whose middle lies in the period, and say nothing about a single year.
3. best = middle between the median of 1 and the mean of 2; low and high = the outermost of everything. `modern` is measured (GISTEMP, 1991-2020 minus 1961-1990).

In degC against 1961-1990, best [low, high] and confidence:

| | 1340-1370 | 1450-1540 | 1645-1715 | coldest decade |
|---|---|---|---|---|
| France and the British Isles | -0.4 [-0.6, -0.1] C | -0.3 [-0.6, -0.1] C | -0.4 [-0.8, -0.2] B | 1810s: -0.7 [-1.0, -0.1] B |
| Germany, Austria, Bohemia, Poland | -0.5 [-0.8, 0.1] C | -0.4 [-0.8, 0.1] C | -0.6 [-1.1, -0.1] C | 1690s: -0.8 [-1.5, 0.0] C |
| Scandinavia and Finland | -0.6 [-0.9, 0.0] C | -0.5 [-1.1, 0.0] C | -0.6 [-1.3, -0.3] C | 1810s: -0.9 [-2.1, 0.2] C |
| Iberia, Italy, Balkans | -0.5 [-0.7, -0.1] C | -0.4 [-0.7, -0.1] C | -0.5 [-0.9, -0.2] B | 1810s: -0.7 [-1.5, -0.2] C |
| Russia and the western steppe | -0.6 [-1.1, -0.1] C | -0.7 [-1.3, -0.2] C | -0.7 [-1.4, -0.3] C | 1810s: -1.1 [-2.7, -0.4] C |
| Anatolia, Levant, Arabia, Persia | -0.5 [-0.6, -0.2] C | -0.5 [-0.6, -0.2] C | -0.5 [-0.6, -0.2] C | 1640s: -0.6 [-0.7, -0.3] C |
| Central Asia | -0.6 [-1.3, -0.3] C | -0.6 [-1.2, -0.4] C | -0.6 [-1.5, -0.4] C | 1810s: -1.0 [-2.1, -0.7] C |
| Siberia | -0.7 [-1.4, -0.1] C | -0.7 [-1.4, -0.4] C | -0.8 [-1.6, -0.5] C | 1810s: -1.3 [-2.7, -0.7] C |
| Mongolia and Manchuria | -0.6 [-1.0, -0.3] C | -0.6 [-1.0, -0.4] C | -0.7 [-1.3, -0.4] C | 1810s: -0.9 [-1.7, -0.5] C |
| Tibet | -0.4 [-0.7, -0.3] B | -0.5 [-0.8, -0.3] B | -0.5 [-0.8, -0.3] B | 1810s: -0.6 [-1.1, -0.3] B |
| North China | -0.4 [-0.7, 0.0] B | -0.4 [-0.7, -0.1] B | -0.4 [-0.9, 0.0] B | 1810s: -0.6 [-1.1, -0.1] B |
| South China | -0.4 [-0.6, -0.2] B | -0.4 [-0.5, -0.2] B | -0.5 [-0.6, -0.3] B | 1810s: -0.6 [-0.7, -0.3] B |
| Japan and Korea | -0.5 [-0.9, -0.2] C | -0.5 [-1.0, -0.3] C | -0.6 [-1.0, -0.4] C | 1810s: -0.7 [-1.2, -0.5] C |
| India | -0.2 [-0.4, -0.1] C | -0.3 [-0.5, -0.2] C | -0.3 [-0.6, -0.1] C | 1640s: -0.4 [-0.6, -0.1] C |
| Mainland Southeast Asia | -0.2 [-0.5, 0.0] C | -0.2 [-0.5, -0.1] C | -0.3 [-0.5, -0.1] C | 1810s: -0.4 [-0.7, -0.1] C |
| Maritime Southeast Asia | -0.2 [-0.4, 0.0] C | -0.2 [-0.4, -0.1] C | -0.3 [-0.4, -0.1] C | 1810s: -0.3 [-0.7, -0.1] C |
| Australia and Oceania | -0.2 [-0.5, -0.1] C | -0.3 [-0.5, -0.2] C | -0.4 [-0.6, -0.2] C | 1810s: -0.5 [-0.8, -0.2] C |
| North Africa | -0.4 [-0.6, -0.1] C | -0.4 [-0.7, -0.2] C | -0.5 [-0.7, -0.2] C | 1640s: -0.6 [-0.8, -0.2] C |
| West Africa | -0.3 [-0.5, -0.1] C | -0.3 [-0.5, -0.1] C | -0.3 [-0.5, -0.1] C | 1810s: -0.4 [-0.7, -0.1] C |
| East Africa | -0.2 [-0.4, 0.0] C | -0.2 [-0.5, 0.0] C | -0.2 [-0.5, 0.0] C | 1810s: -0.3 [-0.7, 0.0] C |
| Southern Africa | -0.3 [-0.6, -0.1] C | -0.4 [-0.6, -0.1] C | -0.4 [-0.6, -0.1] C | 1810s: -0.6 [-0.8, -0.1] C |
| Northern North America | -0.5 [-1.0, 0.3] C | -0.5 [-0.9, 0.1] C | -0.6 [-1.0, -0.2] C | 1640s: -0.8 [-1.1, -0.1] C |
| Eastern North America | -0.3 [-0.8, -0.1] C | -0.3 [-0.8, 0.0] C | -0.4 [-0.8, -0.1] C | 1810s: -0.7 [-1.1, -0.1] C |
| Western North America | -0.6 [-1.3, -0.3] C | -0.6 [-1.2, -0.2] C | -0.6 [-1.2, -0.3] C | 1810s: -1.1 [-1.6, -0.5] C |
| Mexico, Central America, Caribbean | -0.3 [-0.6, -0.1] C | -0.3 [-0.7, -0.1] C | -0.5 [-0.6, -0.1] C | 1810s: -0.5 [-0.8, -0.1] C |
| Andes | -0.2 [-0.5, -0.1] C | -0.4 [-0.5, -0.1] C | -0.4 [-0.5, -0.1] C | 1640s: -0.5 [-0.6, -0.1] C |
| Eastern South America | -0.2 [-0.5, 0.1] C | -0.4 [-0.5, 0.0] C | -0.4 [-0.5, 0.1] C | 1640s: -0.5 [-0.6, 0.1] C |

Read with care:
- **Confidence B** needs two regional series that do not contain each other, a spread below 1 degC and a clear sign. Around 1356 only China and Tibet have that. Europe has one series before 1500, and it is
  a summer series: C. Wilson 2016 is a mean of the whole hemisphere and never counts as a second regional series.
- **The method matters more than the decade.** Around 1356 the medians of the six methods of Neukom et al. reach from +0.1 to -0.8 for Central Europe and from -0.2 to -1.3 for Central Asia. Eight other
  members of each method move the medians of the regions by up to 0.13, most of them to the cold side.
- **Not one global step.** The coldest decades differ by region, and in most of the tropics the change is as small as its error. Neukom et al. find no cold period common to the whole globe before 1850.
- Most series are summer temperatures of trees. Europe is the exception: thermometers and diaries show winters cooler by 0.7 to 1.3 in 1645-1715 and summers by 0 to 0.4. The scenarios
  `maunder` and `coldest` therefore also widen `Land_SeasonalTemp` in Europe. For 1356 there is no such evidence.
- The series share many tree-ring records, so their agreement proves less than it seems. Reconstructions by regression tend to show too little change: the truth may be nearer to `low`.
- `coldest` puts every region into its own worst decade at once. It is a stress test, not a year of history.
- **Rain is not changed** in any scenario. Droughts are known (`other_evidence`: Southeast Asia in the mid 1300s, Europe 1360-1362 and 1437-1473), but no source found gives a change of yearly rain in percent for a
  region. An invented number would look like knowledge.

## What the script does with it
`climate_scenario.py` repeats `Land_CalcCrops` in the game's three decimals. With the climate stored in the finished sim 0e3c3aa4d it gives the stored degree days, suitabilities and outputs of all 3,771
provinces to the thousandth (`--truth`). Two parts of the script react to the yearly mean:
- **Harvests** are steps, not slopes: a crop needs a fixed sum of degree days per half year. Half a degree less changes nothing in most provinces and takes a whole harvest in some.
- **Land**: below 15 degC every degree less takes a fifteenth of the arable land (`SYS-StartUp.txt`; 10 degC where potatoes grow). In northern and eastern Europe this weighs as much as the harvests.
  At the same 15 degC there is a step the other way: only from 15 on does dryness reduce the land (`Special water conditions`, down to a twenty-fifth). A desert province that falls from 15.1 to 14.9 gets many times the land. `climate_scenario.py` does not show this.

It also moves the plague (thresholds at 13 to 23.5 degC in `SYS-Plague.txt`) and the industries with a growing period. Only a run shows those.
```
python tools/climate_scenario.py SRC --table           # 20 provinces in every scenario
python tools/climate_scenario.py SRC --summary         # harvests won and lost per region
python tools/climate_scenario.py SRC --scenario 1356 --out overrides.json
```
A scenario changes about 5,000 numbers (4,000 without the seasons).
Two oddities of the script to know when reading the tables:
- The half year from March to August is checked for its degree days, but its growing period is taken from September to February, and the other way round (`Land_GrowingPeriodSpring`, `Land_GrowingPeriodAutumn`).
- The degree days of a failed first harvest are carried over in full to the second. So a little cooling can turn one harvest into the other and raise the output (Mongolia, Norway).
