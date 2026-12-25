# How exact is it?

**Short answer: about as close to the game as a second sim in the game would be. The exported files work in the game as they are.**

## What is the same, what is not
SimMEIOU does not imitate MEIOU. It reads MEIOU's own script and executes it line by line, with the same way of cutting off decimals that EU4 has. So it knows every formula, also the one somebody pushed an hour ago.

What we had to rebuild is EU4 around the script: what a government reform is worth, which countries know each other, how far a trader sails with and against the wind. We measured these rules in the running game. A few things are rolled anew by the game each time, such as
the first rulers and who is whose rival. SimMEIOU rolls them too.

## Measured
We ran the real sim in the real game, 350 rounds in one click, and compared it with SimMEIOU. The yardstick is important: **two real sims of the same version never give the same numbers either**, because EU4 rolls dice. So we also measured how far those lie apart.

<!-- accuracy:start -->
The 395 world figures that MEIOU writes into its own log (people, prices, wealth, taxes, industries, needs), rounds 341 to 350:

| | SimMEIOU against the game | one real start against others |
|---|---|---|
| off by less than 5 % | 373 of 395 (94 %) | 356 to 376 |
| off by less than 10 % | 386 of 395 (98 %) | |
| typical (median) | 0.6 % | |

The largest that are more than dice: the price of fuel in Mogadishu (-24 %), raw materials in Mexico (-16 %), fibre in Malacca (-13 %) and food in Paris (-10 %).

**By province**, size of commerce in 775 provinces: SimMEIOU is 0.23 and 0.26 away from two real games. Those two are 0.27 apart (root mean square of the logarithm; smaller is closer).

**One round from a real save**: all but 6 of 5.6 million numbers are equal to the last digit. After 350 rounds 48 % are still equal, and between two of our own runs with other dice 47 %.

**A test on a sim nobody had looked at** while the engine was made (MEIOU's sim of 19 December 2026): 78 of 88 world totals are inside the range of our own dice, 79 off by less than 5 %. A perfect copy would have about 85 inside. In that sim we make townspeople and burghers 8 to 11 % too rich. In the two sims below they are right within 5 %.

**Two sims that were made after ours** (MEIOU's sims of 25 December 2026, the crop rework and the one after it). We had written down what the crop rework would do before anybody knew the result. Of 44 world totals 44 and 42 are off by less than 5 %.
Price of food in Moscow: 27 before the change, 3.63 foretold, 3.65 in the game. Trade in Lübeck: 64 foretold, 61 in the game. Price of food in Mexico: 5.4 foretold, 6.8 in the game, so single cities can still be off.

**Export**: the POP_Init files of a run load in EU4, and a game started with them ran past its first census.
<!-- accuracy:end -->

How this is measured, all numbers, and what is still open: [VALIDATION.md](../docs/VALIDATION.md).

## What that means for you
- **Two runs in SimMEIOU against each other: good.** Both have the same small errors, so they cancel out. This is what the program is for.
- **World and regions: good.** Look at the table for the few values that are worse than the rest.
- **One province: a rough idea.** The dice alone move it a lot, here and in the game.
- **A new start state for MEIOU: good.** Export it, put it into `src/events`, play. If you want to be completely sure before a release, run one real sim too. If the game says something else than SimMEIOU, the game is right. Please tell us, with the version and the numbers. That is how it gets better.
- It covers the **start** only. What wars, AI and 400 years do to your numbers, nobody can see here.
