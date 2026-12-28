# Charts and MEIOU's graphs

## MEIOU's graphs
The devs have a script that draws about a hundred graphs from the log of a sim. They are all here, live, without the log and without the script.

![MEIOU's own sim graphs](images/charts.webp)

Pick a group on the left or search. Click the name of a graph to make it big. Point at one and two buttons appear: big, and its numbers as a table. Below a big graph stands what it shows and what to look for.

- **Start with "Prices".** Lines should become flat in the second half. A line that keeps climbing means that people want more than is made. All lines climbing together means that money is created faster than goods.
- Drag over a graph to zoom into those years. All graphs follow. **All iterations** at the top right does the same by number; *Without the first 50* there hides the warm-up, which is wild and meaningless.
- With a second run in **B**: the strong lines are A, the thin dotted ones B. Small changes disappear in the lines. *B − A* and *Change %* above the graphs show only the difference.
- The world has 13 goods, more than there are colours that everybody can tell apart. So the lines have patterns too, and in a big graph their names stand at the right end. Every good looks the same in all graphs. Hover over a name to bring its line to the front.

## Your own chart
**Own chart** draws anything:

![Food price of two runs](images/own-chart.webp)

| kind | question it answers |
|---|---|
| **Over time** | How did it develop? One or more values, for the world or the places you pick, for as many runs as you like |
| **Scatter** | Do two things go together? For example people against food price. Every dot is a province or a region |
| **Distribution** | Are most provinces alike, or are there two worlds? |
| **Rank and size** | Who is on top, and by how much? The classic for city sizes |

*Add a measure* takes the same names and formulas as the map. In charts for the world you can also use the values of MEIOU's own log in curly brackets, for example `{Global Food Price}`.

## A value has no course?
Only about 45 values are kept over time; for the others you see the end result. Click *Keep it in the next runs* where the course is missing: from then on it is kept. On the command line it is `--record NAME`.
