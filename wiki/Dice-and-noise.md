# Dice and noise

**The simulation rolls dice.** Which industry grows, which building is built: in many places the script picks at random. Two runs of exactly the same version never end the same.
World values differ a little, prices of rare goods more, and a single province can look very different.

So if you change a number, run it once and see "+3 % in Burgundy", you have learned nothing yet. Maybe it was your change. Maybe it was the dice.

## The answer: throw several times
Choose how sure you need to be:

| | runs | good for |
|---|---|---|
| **Quick look** | 1 | is it broken? roughly the right direction? |
| **Solid** | 4 | comparing two versions. **The normal choice** |
| **Thorough** | 8 | small effects, or a decision that matters |

Maps, tables and charts then show the **middle** result (the median). Every run is worked out to the end first, a region or a formula too, and the middle is taken last. Some charts also draw a band behind the line: that is how far the runs were apart.

## Clear, weak, noise
Both sides use the same dice, so run 1 of A is compared with run 1 of B, run 2 with run 2, and so on. SimMEIOU looks at these four differences. If all of them point the same way, it is your change.
If they point in all directions, it is dice.

| word | what it means | what to do |
|---|---|---|
| **clear** | more than dice can explain (99 % limit) | believe it |
| **weak** | probably, but not sure (90 % limit) | run it again as *Thorough* |
| **noise** | no difference shown | your change did nothing you can measure here |
| **unknown** | nothing to measure the dice with | use *Solid* on both sides |

With only one run on a side the dice are measured elsewhere: on an unchanged version that you ran several times, if there is one. It says which. The button *Run both with 4 seeds* gives a real answer.

This is what luck looks like. Wheat yield was raised, and here are the prices of naval products, such as sails and ropes. "+4.3 % in Central India" sounds like a discovery. But all 42 superregions are *only noise*:

![A comparison in which everything is noise](images/noise.webp)

On maps and in tables noise is faded. You can hide it completely, which is a good idea for screenshots.

## Traps
- **A few "clear" provinces are always luck.** The map has about 4,000 provinces, and the 99 % limit lets 1 % through. Look for whole areas that change, and at world values. One clear province in Siberia means nothing.
- **"clear" is not "big".** A change of 0.1 % can be clear. Ask yourself if it matters.
- **"noise" is not "zero".** It means: too small to see with this many runs.
- **Same length, same number of runs** on both sides. Comparing 50 iterations with 350 compares two different things, so then nothing is judged at all.

For the curious: it is a paired t-test. The exact rule is at the top of [`ensembles.py`](../server/simlab/ensembles.py).
