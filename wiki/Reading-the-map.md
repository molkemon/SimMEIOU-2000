# Reading the map

![Food prices in Europe, Paris selected](images/map.webp)

## What do you want to see?
Top left is the **value** on the map. Click one of the buttons (*Food price*, *Urbanisation*, *Industry size* ...), or type a name from the script into the box. You can also calculate:
`Class_Wealth / Class_Total` is savings per 1000 people. The star keeps your own formula as a button. What the names mean: [Glossary](Glossary.md).

*Political ...* shows owners, cultures, religions, terrain or trade nodes instead.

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

## Provinces or regions?
**By** groups the provinces: areas, regions, superregions, continents, trade nodes or countries. This calms the map down. Single provinces jump around with the dice, regions much less.
**Goods** and **Industries** below a selected place show the whole economy there: price, supply, demand and stock of every good. That is where "why is food so expensive in Moscow?" is answered.

People, goods and money are added up. Prices are averaged by people, and what is about one class by the people of that class. *As* changes that.

France, by the way, is a **superregion**. Its regions are called *Est France*, *Ouest France*, *Languedoc* and so on.

## Colours
- The little bar chart shows how many provinces have which value. Drag over it to light up only those.
- The two number boxes set the ends of the scale. One extreme province can make everything else look the same; then make the range smaller or choose the scale *Quantile*.
- **Quantile** gives every colour the same number of provinces. Good to see order, bad to see size.
- **Log** is for things where the biggest are a thousand times the smallest, like population.
- Land without colour has no value: deserts, or nobody lives there.

## Two runs on one map
With a run in slot **B** you get five more buttons (or press `M`):

![What better wheat does to food prices in France](images/map-difference.webp)

- **A**, **B**: one of them.
- **B − A**, **Change %**: the difference. **Green is higher in B, purple is lower in B**, grey is the same. Neither is good or bad: purple here means cheaper bread. (Blue and orange always mean run A and run B.)
- **Swipe**: a curtain between both that you can drag.

Faded provinces are only noise. In the panel of a selected place every line has a small dot: full is *clear*, half is *weak*, empty is *noise*. See [Dice and noise](Dice-and-noise.md).

## Filter
The box with the funnel dims everything else: `superregion = "France"`, `Land_Soil > 80`, `owner = FRA`. Several conditions go together with `and`. More examples: [Tables and filters](Tables-and-filters.md).

## Take it with you
- **Image** saves what you see, or the whole world in full size, with title and legend.
- The link button at the top copies the address of exactly this view, and says who can open it.
