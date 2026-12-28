# Climate and the Little Ice Age

MEIOU reads temperature and rain from painted maps. They show the climate of about 1961 to 1990. But 1356 was colder, and it got worse later. In **Build**, open *Dice, rulers, climate* on the right. Under *Climate* you can try that:

| choice | what it is |
|---|---|
| **As the script stands** | no change |
| **Around 1356** | the 31 years around the start |
| **Spoerer Minimum** | 1450 to 1540 |
| **Maunder Minimum** | 1645 to 1715, the famous cold time with frozen rivers |
| **Coldest decades** | every region in its own worst decade. They did not happen at the same time: a stress test, not history |
| **Today** | 1991 to 2020 |

When one is chosen, *Shifts by region* below it shows how much is changed where, how uncertain it is and which study says so. It is less than most people think: half a degree here, one degree there.

![Temperature change in the Maunder Minimum](images/climate.webp)

*(Purple is lower, so here purple means colder. The brightest purple is the strongest cooling.)*

## Try it
1. Queue *v3.0-dev* as it is, *Solid*.
2. The same with *Maunder Minimum*.
3. Compare, and look at `Land_CropOutput` (harvest) by superregion.

With v3.0-dev harvests fall by 6 to 8 % in East China, Japan and Scandinavia, by 17 % in Siberia and hardly at all in warm countries. Food prices react much less, and most of that is not more than dice.

## Do not read too much into it
- **MEIOU's temperature map has larger errors than the whole Little Ice Age.** In many places it is off by two degrees or more. So the question you can answer is "how sensitive is my balance to cold?", not "what was the harvest in Kent in 1690?"
- Harvests change in steps. Most provinces lose nothing, a few lose a whole crop.
- People do not starve or move because of it: the number of people is given at the start.
- Rain hardly changes, because good evidence for rain is missing.

Where the numbers come from: [climate/README.md](../realworld/climate/README.md).
