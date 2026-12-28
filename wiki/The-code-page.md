# The Code page

**Code** is a guide to MEIOU's script: what every variable ("key") means, what every function does, and how it all hangs together. It is made from the script itself, so it works for every branch, commit and pull request. A version that nobody has opened yet takes up to half a minute, two versions to compare up to a minute.

| tab | what it answers |
|---|---|
| [Search](#search) | Where is it, and what does it mean? |
| [Year](#year) | When does it run, and what takes the time? |
| [Changes](#changes) | What does this version do differently from another one? |
| [Classes](#classes) | What is an industry, an estate or a religious minority made of? |
| [Connections](#connections) | Which parts of the code work together? |
| [Doctor](#doctor) | What probably cannot work? |
| [How it is built](#how-it-is-built) | How do the files get into the game? |

*Search*, *Year* and *Changes* are for everybody, the four behind "For modders" help those who write the script.

![A question, its answers, and one function told in words](images/code.webp)

Click any name and it opens at the side. The address holds everything, so *Copy a link* shows others exactly what you see.

## Search
Finds keys, functions, events, classes and files by name or by plain words: *peasant income*, `TN_DoTrade`, *grain*. Questions work too, for example *Why are my nobles disloyal?* or *How does the plague kill?*. The start page has some to click, later they are under **Questions**. The numbers in the answers are those of the run A at the top; for your own campaign press *Open save*.

- The tabs above the list choose the kind. **Filters** narrows it down: part of the mod, scope, role, file, what is written but never read, what nothing calls.
- A click on a column sorts. Sorted by time, a bar shows how the times compare.
- **View** chooses the columns, **...** copies the list or saves it as CSV.
- Names that the build makes lead to their key: `GV43_SF_Wealth`, `set_key_value_SF_Wealth`.

## Classes
Everything the mod knows, as things with their keys: an industry slot has a size, inputs, workers and a profit. They stand under their scope: country, province, trade sector, world, or only while a function runs. Click a class for its keys and what it feeds.

**Words / Keys** in the bar switches from plain words to the names in the script. Then every class shows how its keys begin (`Prod_S<slot>…`), and its table shows the names as the script writes them: `Prod_S<slot>Size` stands for `Prod_S0Size` to `Prod_S15Size`. Open a row for the real keys and to copy them; the button beside *List the keys* copies all names of the class. The choice counts for the whole Code page and is remembered. *Highlight* finds both sorts of names.

![Classes with the names of the script, an industry slot is open](images/code-classes.webp)

## Connections
The whole mod as one map. Every part of the mod is an island, every file and every class a round field on it, every single function and key a mark in its field. Parts, fields and marks keep their places, so you can learn the way: trade is always in the east.

![The whole mod from far away](images/code-connections.webp)

- **Move** by dragging, **zoom** with the wheel or two fingers, always at the pointer. A double click goes one level deeper. After a click on the map `+`, `-` and `0` (all) work too, and so do the buttons below it.
- **Closer means more names**: first the parts, then files and classes, then every function and key. Point at one for its card, click it to open it at the side.
- **Shape and colour** say what a mark is: keys are round, effects square, triggers a diamond, events a triangle. Keys lie in the middle of a part, the functions around them. A larger mark is used more.
- **Arrows between the parts** are the keys that one part writes and another one reads. *Calls* shows who starts whom instead. The strongest are drawn, and the strongest one of every part. Click a part for all of its own.
- **With something open at the side** its lines are drawn: purple for what is written, teal for what is read, grey for calls. The arrow shows the way the number or the call goes. Far out the lines are bundled, closer they end at the single function or key. What lies outside of the picture is named at its edge: click the name to go there.
- **View** colours by time, or shows what nothing uses, and sets how many flows are drawn.

The list at the left says in words what the map shows: the flows and parts, what is in a part, what is in a file. On a phone it stands alone. With the keyboard: the arrow keys go from one thing to the next, Enter goes in or opens it, Shift with an arrow key moves the map, Escape goes back out. The address holds the place you look at, so a copied link shows it to others.

![Zoomed in to single functions, one is open at the side](images/code-zoom.webp)

**Around one thing** starts with a key or function you choose, **Path between two** looks for the way from one to another.

## Year
What runs when: the start of the game, the January census step by step, every month, and what happens on events. Type a key or a function and only the steps that touch it are left. The time at the right is what the step takes in this part of the year. A step that runs every month shows one of its runs under January, not all twelve.

![The January census, step by step](images/code-year.webp)

## Changes
Compares this version with another branch, commit or pull request, in words: what a function did before and what it does now. Good for reviewing a pull request: it is compared with the version it began with, so only its own work is shown. *Compare with it as it is now* adds what the other side got since then. *Compared with* also holds the pull request that was merged last. If a function reads the same in words although its script changed, the changed lines of the script are shown. Files that hold no functions, such as ideas, modifiers and texts, are only listed, with a link to GitHub.

![What a pull request does differently](images/code-changes.webp)

## Doctor
Looks for slips a program can prove or suspect: a bracket too many, names that do not exist, a country function started in a province, a flag that is only a modifier, events nobody starts, keys nobody reads. Every group says how sure it is and why it matters.

![Slips in the script, the surest first](images/code-doctor.webp)

It finds slips, not wrong ideas. A clean list does not mean that there are no bugs. The app does not read missions, so it leaves out events that a mission may start.

## How it is built
The steps from `src` to `build`, all 95 scripts of the build folder with what they read and write, and every generated file with the file that has to be edited instead.

## Functions in words
Open a function and you read what it calculates instead of its script:

> Birth = (growth − deaths) × peasants × 0.01

Helper variables (`Tmp_0` and the like) are followed and put in where they are used. *View* has two choices. *Names: Words / Keys* switches between plain words and the names in the script. *Show values of a run* puts the numbers of a run and a place next to the keys, so you can check a formula with Paris.

- What has no words stands there as script. A program compares the words with the script, but it does not see everything: before you rely on a line, look at the script beside it (*Both*).
- Conditions are not judged. *Written by* means: this function **can** write the key.
- The values are those at the end of the run. A key that the function has changed before that line shows none, because its value there would be another one.
- The game keeps three decimals. The formulas do not show where it cuts off, except where the script does it on purpose.
- Interface files and missions are not read. *Nothing calls it* can be wrong for functions used only there.

## What a function costs
Milliseconds per game year on plain EU4 1.37.5. *Details* says how it is known: **measured** in the game, **counted** (our engine ran the script and counted the steps) or **estimated** from the script. "≈" stands before everything that was not measured. Trust the order more than the last digit: another PC, another save, another number.

*Called by* says how much of the time belongs to each caller. That is calculated, not measured, so it always has a "≈": the time is shared out by how often each one calls, and nobody gets more than it takes itself for everything it calls. What does not fit there goes to the other callers.

It is the time *inside* functions, about 23 of the 85 to 90 seconds that a year of 1359 took at speed 5. What the game does by itself is not in it: its own work for every event, conditions of events, the daily updates, armies, computer countries, the interface. The January census takes about 17 seconds on the clock, 12 of them stand here.

## Who wrote the words
The sentences and the meaning of the keys were written by AI agents that read the script, and checked by others. Formulas, relations, scopes, changes and the Doctor's list come from the script by program: they are always up to date. A mark shows functions whose script has changed since their sentence was written. If a text is wrong, please [open an issue](https://github.com/molkemon/SimMEIOU-2000/issues).

On the command line: `./simmeiou.sh cli code SF_Wealth -s v3.0-dev`.
