# Changelog

What changes for users. The newest version is on top.

## 0.2.0 (28 December 2026, in the morning)
- **Code**, a new page: a guide to MEIOU's script, made from the script of any branch, commit or pull request.
  - All 12,500 keys in plain words, sorted into classes such as *industry slot*, *estate* or *religious minority*, with the level they live on. The same words now stand in the map, the tables, Build and the search.
  - Every function told as formulas and sentences instead of script, with helper variables put in, and with real numbers of a run and place if you like.
  - Who writes, reads and calls what, as a map; when it runs in the year; what it costs in milliseconds.
  - **Changes**: what a version does differently, before and after in words. **Doctor**: what probably cannot work.
- **Colours**: the map remembers palette, direction, scale and ends for every value. Choose other colours for lower and higher, good and bad and lines, make your own, or take a set for red-green or blue-yellow blindness with one click; safe palettes are marked in every list.
- **Calmer pages**: every page shows less at first sight. What is needed seldom stands behind one click, nothing was cut off, and every old link still works.
- **Map**: the drop-down chooses a topic (*Prices*, *Savings*, *Wages*, *State* ...), and the buttons below show its values: about 90 instead of 17.
- **Filters** suggest what fits: names after `region =`, *and* / *or* after a condition. `Enter` filters with what you typed.
- **Runs of different length** say so on every page, with a button to compare them at the same iteration.
- **Fixed**: *Spent* in Tables > Goods added up a price once per province. *Savings* in Runs were shown 100 times too small. Charts load about ten times faster.
- **Runs**: *Select* marks several runs and deletes them together, in the list and in the table.
- Command line and MCP: `code NAME` tells what a key or function means and does.

## 0.1.4 (28 December 2026)
- **MEIOU's newest versions run again.** Since the new attrition rules of 28 December every run of `v3.0-dev` stopped with "statement the engine does not support: has_climate = tropical". The engine now knows the climate of a province, how many ideas of a group a country has, and modifiers that wait for a siege or a peace.

## 0.1.3 (25 December 2026, at night)
- **Saved games**: *Open save* at the top shows your own campaigns on the map, in Tables and in Compare: the newest autosave with one click, any save of the list, or a file. With several installed versions of EU4 (Proton and Linux) each has its own tab, the Windows one first. Saves of games without MEIOU are left out. The borders are those of the save, and the bar below plays the history of the world year by year. Only on your own PC; nobody you invite can see your saves.
- **Communication efficiency and autonomy** are on the map, in Compare, in the infographic and in the facts of a place. Means count only land that belongs to a country. Autonomy needs a new run: older runs do not have it.
- **Write into src**: on your own PC, Check & export writes the start state (`00-POP_Init`) of a run straight into the MEIOU folder of that run, with a backup and undo. On the command line: `apply RUN --start`.

## 0.1.2 (25 December 2026, in the evening)
- **In-game sims**: every sim that somebody ran in EU4 and committed to MEIOU, about 150 since 2023, can be chosen as A or B. One click compares it with SimMEIOU's own sim of the same version.
- Error messages could name a folder of a Windows PC. They no longer do.
- Right after a start a branch could be "unknown" until GitHub had answered. Now SimMEIOU waits for the answer.
- A version that cannot be read says so at once. Sometimes the progress stood still for ever.

## 0.1.1 (25 December 2026, later that day)
- **Compare** shows more, in groups that open: savings, income, needs and population of every class, prices in ten cities, what the state earns and spends. *What else changed the most* finds the rest.
- **Copy infographic** in Compare: the whole comparison as one picture for Discord.
- **What has this version changed?** Build, Runs and Check & export show which numbers a branch or pull request has different from run A or from `v3.0-dev`, and give it to you as a patch.
- **Closer to the game**: trade reaches inland provinces through the right port, countries begin with the right legitimacy and autonomy. Tested on two sims that were made after ours. Results of 0.1.0 and 0.1.1 differ a little, so compare runs of the same version; Compare says when they are not.
- *Savings* no longer contain the fund for infrastructure. Before, a rising fund could look like richer people.
- Two runs of the same branch at different commits are now compared with the files they really used.
- Installed from source with Python 3.11, the server or a `--direct` command could hang for ever when it ended. Fixed.
- The login page asks for a personal code only if a name belongs to somebody.

## 0.1.0 (25 December 2026)
The first version.

- Runs MEIOU's start simulation without the game: any branch, pull request, commit, or a folder on your PC.
- About 150 explained knobs, every other number of the script, sweeps over several values.
- Several dice per run; comparisons say *clear*, *weak* or *noise*.
- Map, charts with MEIOU's own graphs, tables, formulas and filters.
- Compare says what is newly wrong, which numbers of the script differ, and builds a run with the ones you suspect.
- 35 health checks, comparison with real history, climates from the Little Ice Age to today.
- Numbers go back into your own MEIOU folder (*Save to src*) or are downloaded as a patch.
- Can be shared with others through an address, with personal codes or, if you want, just a nickname. *Only for me* hides a run from the others. Command line, API and MCP for scripts and assistants.
- Packages for Windows and Linux that bring everything they need.
