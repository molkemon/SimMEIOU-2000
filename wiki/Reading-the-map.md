# Reading the map

![Food prices in Europe, Paris selected](images/map.webp)

## What do you want to see?
Top left is a **topic**: *People*, *Prices*, *Savings*, *Unrest*, *Climate* and more. Click it to choose another one. The buttons below are its values, for *Prices* one for every good. Or type a name from the script into the box. You can also calculate:
`SF_Wealth / SF_Total` is the savings of 1000 peasants. *Keep it* saves your own formula: then there is a topic *Your formulas*. What the names mean: [Glossary](Glossary.md).

![The list of topics](images/map-topics.webp)

The topic *Political* shows owners, cultures, religions, terrain or trade nodes instead. Above the little bar chart stands the full name with its unit. What it means stands below it, or behind *Meaning* on a small screen.

## Moving around
| | |
|---|---|
| drag, mouse wheel | move, zoom. `0` shows the whole world |
| click | select a province. Its numbers appear on the right |
| `Ctrl` click | add another one to compare them |
| `Shift` drag | select everything in a box |
| `Ctrl K` | type "Paris", press Enter, and you are there. "Moscow" works too, although the game says Moskva |
| `Space` | play the years like a film |
| `P` | hide the panel for a nice picture |

The bar at the bottom is time: drag it to see the world after 50, 100 or 200 iterations. The curve in it is the world value of what you are looking at.

## Your own campaign
On your own PC there is **Open save** at the top. *Newest autosave* shows the game you are just playing. Below it are all your saves, and *Choose a file* takes any other one. If you have EU4 for Windows (Proton) and for Linux, each has its own tab. After about ten seconds the map shows your world: borders, people, prices, communication efficiency, everything MEIOU knows about a province. Tables and Compare work too, for example an old save as **A** and a new one as **B**.

The bar at the bottom now counts years. Press `Space` and watch who conquered whom. The curve is the number of provinces of your country, or of the country you have selected. EU4 keeps owners, cultures and religions of the past in a save. Numbers like prices or population it only knows for the date of the save.

SimMEIOU finds the version of MEIOU that fits the save by itself. It looks through the whole history of MEIOU, so campaigns of older versions work too. Other mods and ironman games cannot be read. Your saves stay on your PC: people you invite do not see them.

## Provinces or regions?
**By province** opens the choice of groups: areas, regions, superregions, continents, trade nodes or countries. This calms the map down. Single provinces jump around with the dice, regions much less.
**Goods** and **Industries** below a selected place show the whole economy there: price, supply, demand and stock of every good. That is where "why is food so expensive in Moscow?" is answered.

People, goods and money are added up. Prices are averaged by people, and what is about one class by the people of that class. *Provinces as* in the same list changes that.

France, by the way, is a **superregion**. Its regions are called *Est France*, *Ouest France*, *Languedoc* and so on.

## Colours
![The palettes, each with a word on colour blindness](images/palettes.webp)

- The little bar chart shows how many provinces have which value. Drag over it to light up only those.
- The two number boxes set the ends of the scale. One extreme province can make everything else look the same; then make the range smaller or choose the *Quantile scale* (beside *By province*; *Auto* finds one by itself).
- **Quantile** gives every colour the same number of provinces. Good to see order, bad to see size.
- **Log** is for things where the biggest are a thousand times the smallest, like population.
- Land without colour has no value: deserts, or nobody lives there.
- The small colour button between the number boxes opens all palettes. *Reverse* swaps the ends. Beside each stands for which colour blindness it is safe.
- **Every value remembers its own look**: palette, direction, scale and ends. Make *Communication efficiency* red to blue and reverse *Autonomy*, and both are still so when you come back, also tomorrow. The difference of two runs has a look of its own.
- The round arrow makes the scale automatic again. *Reset this value* also forgets the colours, *Forget all* does it for every value.
- A link shows others what you see. What they have chosen for themselves stays: *Show it my way* goes back to it.

Other colours for everything, a set for colour blindness and your own palettes: [Colours](Colours.md).

## Two runs on one map
With a run in slot **B** you get five more buttons (or press `M`):

![What better wheat does to food prices in France](images/map-difference.webp)

- **A**, **B**: one of them.
- **B − A**, **Change %**: the difference. **Green is higher in B, purple is lower in B**, grey is the same. Neither is good or bad: purple here means cheaper bread. Blue and orange mean run A and run B. You can [choose other colours](Colours.md).
- **Swipe**: a curtain between both that you can drag.

**A at 350, B at 100**: the runs have different lengths. Prices go on moving, so their ends do not compare. *Compare at 100* shows both at the same iteration. The bar at the bottom is as long as the longer run.

![Two runs of different length](images/lengths.webp)

What is a percentage already, like autonomy, changes in **points**: from 58 % to 52 % is −6 points.

Faded provinces are only noise. In the panel of a selected place every line has a small dot, when that can be known: full is *clear*, half is *weak*, empty is *noise*. See [Dice and noise](Dice-and-noise.md).

## Filter
The box *Filter* dims everything else. Type `paris`, or a condition: `superregion = "France"`, `Land_Soil > 80`, `owner = FRA`. Several conditions go together with `and`.
`Enter` filters with what you typed, `Tab` puts the first suggestion in. More examples: [Tables and filters](Tables-and-filters.md#filters).

## Take it with you
- **Layers and image** below the panel saves what you see, or the whole world in full size, with title and legend. It also hides names, borders, relief or the small overview map.
- *Copy a link to this view* in the menu at the top right (or `L`) copies the address of exactly this view, and says who can open it.
