# Tuning recipes

Short ways to a decision. All of them start with a run of the unchanged version, *Solid*, named so that you find it again.

## "What does my change do to France?"
1. Base run, changed run, both *Solid*. A = base, B = changed.
2. **Compare**: is anything *clear* for the whole world?
3. **Map**, topic *Prices*, *Food*. Change *By province* to *Superregion*, and press *Change %*. Click France. On the right you see all its values before and after.
4. *Hide it* for the noise. If France is gone now, you do not know yet. Run both with *Thorough*.

## "Which value is right?"
1. Say in one sentence what you want, as a number: "food price in the world between 3 and 4".
2. Open the knob, *Sweep this knob*, five values around the present one.
3. Look where the curve crosses your goal. Sweep again between the two best points if you need it finer.
4. Run the winner *Solid* and look at [Health checks](Health-checks.md). A goal that is reached by breaking three other things is not reached.

## "Something is wrong with this good"
1. **Tables**, tab *Goods*: supply, demand, price.
2. Demand higher than supply: who makes it? Tab *Industries*, sort by output. Who uses it?
3. In **Build** search for the good. Knobs of the industry that makes it work directly. *Price swing* only changes how fast the price reacts, not where it ends.

## "What did this commit do?"
Paste the commit or pull request under *Source*, press *Before vs after* or *PR vs its base*. In **Compare**, *Changes in the script* shows which numbers it touched.
If there were several, put them back one at a time: *Build on this*, set one number to its old value, run, compare.

## "Prices go up and down for ever"
1. **Charts**, *Prices*. Which good starts it? The first big wave is usually the cause, the others follow.
2. Try a lower *Price swing* for that group.
3. Still waves after 600 iterations? Then two goods or industries push each other. Look for the pair with opposite waves.

## "The start wealth looks odd"
Knobs in *Start wealth & pacing* mostly change the first 80 iterations. After 350 the classes have what they earn. If you want richer burghers in 1356, give them income, not a gift.

## Rules that save time
- **One idea per run.** Write it into the name: "wheat 2.9", not "test 4".
- **Guess first, then look.** If you are always surprised, you have the wrong picture of the mechanic. Read the script next to the knob.
- **Quick look to throw away, Solid to keep.** Most ideas are bad. Find that out cheaply.
- **Stop at noise.** A change that does nothing measurable is not worth a line in the changelog.
- **The last word has the game.** New sim in EU4 before it goes to players.

You use an AI assistant? The same recipes for machines: [AGENT-RECIPES.md](../docs/AGENT-RECIPES.md).
