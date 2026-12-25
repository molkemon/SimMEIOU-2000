# Comparing runs

Put the old run into slot **A** and the new one into slot **B**, open **Compare**.

![Food price with and without better wheat](images/compare.webp)

## Read it from top to bottom
1. **Set differently**: what you really changed. If something stands here that you did not expect, stop. The comparison answers another question than yours.
2. **Health checks**: what is newly wrong in B.
3. **The world at the end**: the most important values, the prices, and how well the needs of each class are met. The bars show how big a change is, the last column if it is more than luck. Rows with *noise* did not change as far as anybody can tell. Click a row to look closer. Measures that you marked with the star on the map stand here too.
4. **On the right**: the value you clicked, over time and on the map.
5. **Higher in B / Lower in B**: the winners and losers. Choose *Superregions* or *Regions* first, single provinces are mostly dice.
   *Change %* also has **From almost nothing** and **From nothing**: places whose value in A was tiny or 0. +900 % of nearly nothing is still nearly nothing, so look at the two values there.
6. **Changes in the script**: when the two runs come from different versions, every number that was changed, is new or is gone. Tick the ones you suspect and press **Build B with values of A**: if the difference goes away, you have found it.

*Clear*, *weak* and *noise* are explained in [Dice and noise](Dice-and-noise.md).

## The example in the picture
Wheat was raised from 2.6 to 2.9. World food got 8 % cheaper, and that is *clear*. The biggest changes are in India, North China and Persia, where much wheat grows. In southern Africa food got more expensive.
Industry as a whole shrinks by 0.3 %, but only *weak*, so do not build a theory on it.

For France it says −10 %, but only *weak*. Four throws were not enough to be certain about one corner of the world. If France is your question, run both again with *Thorough*.

## Fair comparisons
- same length. If the runs differ, one click compares both at the last year they share,
- same number of runs, same *Finalise* tick on both sides,
- **one idea at a time**. Two changes at once: you will never know which one did it,
- compare with the version you started from, not with some run from last month.

`X` swaps A and B. **Build on this** in Runs continues from the better one. **Download B's numbers** gives you its changes as files; for work in your own folder the button is called **Take B's numbers** and
[saves them there](Export-and-Save-to-src.md).
