# Glossary

## Words of this program
| | |
|---|---|
| **Source** | the MEIOU version that is simulated: a branch, pull request, commit or folder |
| **Run** | one simulation, or several with different dice, with its settings and results |
| **Iteration** | one round of the simulation, meant as one year. MEIOU uses 350 |
| **Seed** | the number that decides how the dice fall. Same seed, same dice |
| **Solid, Thorough** | the same simulation 4 or 8 times with different dice. Technical name: ensemble |
| **Knob** | an important number of the script with a name and an explanation |
| **Key** | the name of a value in MEIOU's script, such as `TN_ProvPrc1` |
| **Fix** | a repair of the script that is not in MEIOU yet. On by default, and never written into your files unless you say so |
| **Function** | a named piece of the script that calculates something. [The Code page](The-code-page.md) tells it in words |
| **Patch** | a text file with changed lines |
| **Sweep** | one run for each of several values of a knob |
| **Finalise** | the last step of the sim: births, deaths, tidying up |
| **POP_Init** | the files in which MEIOU stores a finished sim |
| **src** | the folder with MEIOU's script. The game loads a built copy of it |

## Classes
In names of values: `SF_Wealth` is the wealth of the peasants.

| | | |
|---|---|---|
| `SF` | Peasants | most people, on the land |
| `NM` | Nomads | live from their herds |
| `RE` | Residents | common people of the towns |
| `BG` | Burghers | merchants and rich townspeople |
| `NO` | Nobles | |
| `CL` | Clergy | |
| `LT` | Literati | scholars |
| `BU` | State | the bureaucracy, no people |
| `Class` | everybody together | |

## Goods
Price is `TN_ProvPrc` and the number, supply `TN_ProvSply`, demand `TN_ProvDmnd`. So `TN_ProvPrc1` is the price of food.

| | | | |
|---|---|---|---|
| 1 | Food | 21 | Consumer products |
| 2 | Salt | 22 | Military products |
| 4 | Fibre (wool, hemp, cotton, silk) | 23 | Naval products |
| 5 | Fuel | 24 | Industrial products |
| 6 | Raw materials | 25 | Luxury products |
| 9 | Exotics (spices, sugar, tea, incense) | 41 | Knowledge |
| 10 | Timber | 51 | Commerce capacity |

## Values you meet often
| value | what it is |
|---|---|
| `Class_Total` | people, in thousands. `SF_Total` only peasants |
| `Class_Urban` | people in towns, in thousands |
| `SF_Wealth`, `NM_Wealth`, `RE_Wealth` … | savings of a class, in ducats (¤) |
| `Class_Wealth` | all savings **and** the fund for infrastructure (`Infra_Wealth`) in one number. For the money of the people add up the six classes |
| `SF_Wealth / SF_Total` | savings per 1000 peasants |
| `SF_FillLifeC` | how well the needs of the peasants are met. **0.825 is the line**: above it they grow, below it they shrink. Also for the other classes |
| `Prov_NOLoy` | loyalty of the nobles |
| `ProdT_Size` | size of all industries together, farms included |
| `ProdT_ProfitPerc` | their profit in percent |
| `Land_Size` | farmland |
| `Land_Soil` | how good the soil is, up to 100 |
| `Land_AvgTemp`, `Land_Rain` | temperature, rain |
| `Land_CropOutput` | how much food a unit of farmland gives |
| `km2`, `lat`, `lon` | real size and place of the province |

**The number of people does not change during the sim.** Only burghers come and go; births and deaths happen once, at the very end. If you want to know whether a class would grow, look at `..._FillLifeC`.

There are about 12,500 names. `Ctrl K` searches them with their explanation, and [the Code page](The-code-page.md) shows who writes and reads each one.

## What do the numbers mean?
- **¤** is the ducat of the simulation. It has no exchange rate to real money.
- **K** means thousand: 57.4K = 57,400. **¤ x100** is counted in hundreds of ducats, as in MEIOU's own log.
- `Class_Total` counts in thousands of people. Where a unit stands beside a number it is worked out for you: 419.8 million.
