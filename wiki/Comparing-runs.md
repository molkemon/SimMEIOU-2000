# Comparing runs

Put the old run into slot **A** and the new one into slot **B**, open **Compare**.

![Food price with and without better wheat](images/compare.webp)

## Read it from top to bottom
1. **Set differently**: what you really changed, and whether length and dice are the same. If something stands here that you did not expect, stop. The comparison answers another question than yours.
2. **Health checks**: what is newly wrong in B. The line stands there for the end of the runs only, not for an iteration in between.
3. **The world at the end**: people, wealth, the state, the economy and prices. A line with an arrow opens: savings into the six classes, a price into ten cities. *Open all* at the top of the table does it for every line. The bars show how big a change is, the last column if it is more than luck. When that cannot be told, there is one line about it above the table instead of the column, with a button that runs both again with more seeds. Rows with *noise* did not change as far as anybody can tell. Click a row to look closer. Measures that you marked with the star on the map stand here too.
   **What else changed the most** lists clear changes in MEIOU's own log that no line above shows.
4. **On the right** the value you clicked: first the map, below it the winners and losers, then the course over time.
5. **Higher in B / Lower in B**: the winners and losers. Choose *Superregions* or *Regions* first, single provinces are mostly dice.
   *Change %* also has **From almost nothing** and **From nothing**: places whose value in A was tiny or 0. +900 % of nearly nothing is still nearly nothing, so look at the two values there.
6. **Changes in the script**: when the two runs come from different versions, every number that was changed, is new or is gone. Tick the ones you suspect and press **Build B with values of A**: if the difference goes away, you have found it.

*Clear*, *weak* and *noise* are explained in [Dice and noise](Dice-and-noise.md).

## Against the sims from the game
Click slot **A** or **B** and choose the tab **In-game sims**. There is every sim that somebody ran in EU4 and committed to MEIOU, back to 2023. Choose one, and after some seconds it stands in the slot like any other run: map, tables, comparison, infographic.

- The **flask** beside a sim answers "how close is SimMEIOU?": it puts the game's sim into A and our own of the same version into B. If nobody has computed that one yet, it starts it for you.
- Two sims from the game next to each other show what really changed between them.
- Only the end of such a sim is known. So it has no curves over the years, and MEIOU's own log is missing too (prices of single cities, *What else changed the most*).
- It is one throw of the dice. Single provinces differ a lot between two sims, in the game too.

## Show it to others
**Copy infographic** puts the whole comparison into your clipboard as one picture: the big numbers, a map of who gets richer and poorer, all classes and prices, and what was changed. Paste it into Discord with `Ctrl V`.
The first time takes a few seconds, after that it is there at once. If your browser does not allow it, you get the picture as a file.

![The infographic](images/infographic.webp)

## The first picture on this page
Wheat was raised from 2.6 to 2.9. World food got 7 % cheaper, and that is *clear*. The biggest changes are in North China, France and the Eastern Steppe. Salt got 1.4 % more expensive, but only *weak*, so do not build a theory on it.

For East India it says +4.5 %, and the line is faded: that is *noise*. Four throws were not enough to be certain about one corner of the world. If India is your question, run both again with *Thorough*.

## Fair comparisons
- same length. If the runs differ, a yellow line and the headings say so (*A at 350*, *B at 100*), and one click compares both at the last year they share,
- same number of runs, same *Finalise* tick on both sides,
- **one idea at a time**. Two changes at once: you will never know which one did it,
- compare with the version you started from, not with some run from last month.

What is a percentage already, such as autonomy or urbanisation, changes in *points*: from 58.5 % to 52.5 % are −6 points.

`X` swaps A and B. **Build on this** in Runs continues from the better one. **Download B's numbers** gives you its changes as files; for work in your own folder the button is called **Take B's numbers** and
[saves them there](Export-and-Save-to-src.md).
