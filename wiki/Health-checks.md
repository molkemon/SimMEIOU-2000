# Health checks

**Check & export** asks 36 questions about run A. What is wrong (red) or worth a look (yellow) stands at the top, everything without a mark is fine. What is **wrong in every sim since** a certain day stands apart, with its reason: that is MEIOU as it is now, and not your doing. With a run in B you see both, and what is *newly wrong* in B.

![Checks of the unchanged v3.0-dev, and of a run with better wheat](images/checks.webp)

Click a line to read why it matters. From there you get to the cause: **Where** opens the map with the provinces that count, **Since when** draws it over time, and the knobs that move it are one click away. The expected ranges come from the sims the MEIOU devs committed and were happy with, and from the ones that went wrong.

## How to use it
**Compare with the unchanged version, not with "nothing red".** In the picture run A is v3.0-dev as it is, and some lines are red. That is the state of MEIOU, not your fault. Ask: *what is red now that was not red before?*

| if this is red | it usually means |
|---|---|
| **Savings of all classes**, or money created minus taken | money appears from nowhere or vanishes. Do not go on before you know why |
| **... leak test** | a payment arrives nowhere, or twice. This is a bug in the script, not a matter of balance |
| **Largest world price change over the last 50 iterations** | prices are still moving. Try more iterations. If they never settle, two goods push each other up and down |
| **World price of food** | food carries wages and nearly every other price. Fix this one first |
| **... at the price cap**, **... minimum of 1** | the script stops prices at 80 and at 1. Many provinces at the edge: that market does not work |
| **Peasants / Nomads whose number shrinks** | more people will die than are born once the campaign starts |
| **Negative wealth, price or population** | something broke. Look at the table, sort by that value |
| **Largest value near the variable limit** | EU4 cannot count higher than about 2.1 million. Close to that, numbers turn into nonsense |

**Grey with a clock** means *too early to judge*. The expected ranges are those of settled sims of about 350 iterations. A run of 50 still moves, so it is not wrong, it is only short. Unless the other run is as short and inside the range: then the difference is yours, and it counts.

Nothing red is not yet a good balance. It only says that nothing is obviously broken.
