# Changing numbers

Everything happens in **Build**. Left: what you can change. Right: *This run*, your shopping list.

![The wheat knob, opened](images/build.webp)

## Knobs: the numbers people really turn
A **knob** is a number of the script with a proper name, an explanation and a sensible range. There are about 150. Search with your own words (`peasants eat less`, `wage`, `luxury`) or pick a group on the left. When no knob moves one class alone, a line above the list says so.

- **Impact**: how strongly the knob usually works, 1 to 5 bars.
- **Changed by devs**: open a knob to see when it was changed, from what to what, and in which commit. Click an old value to use it. Sort by *Most often changed* or *Changed last*, and every knob shows its course over the years and how often it was changed.
- **Slider or box**: set the value. Double-click the slider to go back to the default.
- **What happens** when you turn it up or down stands in the opened knob, and on wide screens beside the name.
- **Unit** (the small arrows): click it to multiply instead of setting a value. Some knobs are always a factor, because they stand for several numbers at once.
- **The script** is shown next to it, so you see what you are really changing.
- *No effect: script numbers have three decimals* means the change is too small for EU4. It would be cut off.

## Every number
The tab **Every number** has all numbers the simulation reads, about 145,000 of them. Search for a name, a file or a value. Here nobody explains anything, so read the lines around it first.
The script uses short names: peasants are `SF`, food is good 1. The [Glossary](Glossary.md) has them all.

Every line says what the number belongs to (`Land_Wheat ×`: wheat is multiplied by it) and marks it in the script, because one line can hold many. If a knob moves it too, that stands there. Set both, and the single number wins.

![Every number of the script](images/every-number.webp)

## What has this version changed?
Choose a branch or pull request as the source, and *This run* shows what it has **different from run A**: first the knobs, then all other numbers, old value and new value. In the list of knobs the changed ones say it too, and the tick **Different** shows only those.
The box beside *Different from* also offers the point where a pull request began and `v3.0-dev`.

## This run
| | |
|---|---|
| **Changes** | what you changed. The × takes one back |
| **Iterations** | one iteration is one simulated year. 350 is what MEIOU uses. 50 is a very quick look: prices are still moving, so compare it only with another run of 50 |
| **How sure do you need to be?** | *Quick look* = 1 run, *Solid* = 4, *Thorough* = 8. Why: [Dice and noise](Dice-and-noise.md) |
| **Dice, rulers, climate** | click it for the rest of this list. The line below it says *standard*, or what you set differently |
| **Seed** | the number that decides the dice. Leave it alone and all your runs use the same dice, which makes comparisons better. You can also take the dice of a sim the devs committed |
| **Keep every** | how often the values of all provinces are kept for playback. 10 is fine |
| **Finalise** | the closing step of the sim, with births and deaths. Leave it on |
| **Climate** | see [Climate and the Little Ice Age](Climate-and-the-Little-Ice-Age.md) |

Without a **name** the run is called after what you changed. **Add a note** if you want to remember what you were looking for.

Press **Queue**, or `Ctrl Enter` from anywhere in Build, also while you are typing a number. A message tells you when the run is done and offers the comparison with the one before it. The list of changes stays, so you can move one more slider and queue the next idea.

## Try several values at once
Open a knob and press **Sweep this knob**: from, to, number of values. You get one run per value and a page that shows how the world answers.

![A sweep over the wheat yield](images/sweep.webp)

Look for the shape. A straight line: turn it as far as you like. A cliff: something breaks there. A flat line: this knob does not do what you hoped.
The grey band shows how far two runs lie apart by luck alone. *No answer beyond the dice* means just that. Use *Solid* in "This run" before you start the sweep if the band is wide; that is four times the work.
What else you changed applies to every run of the sweep, and stands in its name. So two knobs against each other are two sweeps, one for each value of the second knob.

## Going on from an older run
Open it in **Runs** and press *Build on this*. Source, changes and settings are taken over.

What to do with numbers you like: [Export and Save to src](Export-and-Save-to-src.md).
