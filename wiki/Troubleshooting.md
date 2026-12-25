# Troubleshooting

Problems with installing, EU4, git, Windows warnings or ports: [INSTALL.md](../docs/INSTALL.md#troubleshooting).

**"Made up numbers" at the top.** The simulation engine is missing and the program plays with invented results. Nothing you see is true. Download the release again, or start a git clone with `--build`.

**"This run cannot be shown".** The address names a run that was deleted, or that its author has not shared. SimMEIOU never shows another run in its place.

**"No connection, trying again".** The program was closed, or the network is away. Leave the page open: it goes on by itself.

**The map takes long the first time.** Every new version gets its map drawn once, about 20 seconds.

**Could not refresh from GitHub.** No internet, or GitHub is busy. Versions you used before still work.

**My link is not accepted.** Only MEIOUandTaxes and its forks work.

**A run failed.** Open it in *Runs*, the reason stands there with the place in the script. In your own folder: repair it and press *Run again*. If it is a branch somebody is working on, it is probably their bug, and they will be happy to hear about it. If unchanged `v3.0-dev` fails, tell us.

**My run waits for ever.** Open the queue (`Q`). Is it paused? On somebody else's SimMEIOU: is your daily allowance used up?

**Two runs with the same settings are exactly the same.** Right. Same seed, same dice, same result. Change *Seed*, or use *Solid*.

**My change does nothing.** Look into the open knob: *No effect: script numbers have three decimals*? Or the script overwrites the number a line later. A sweep with a perfectly flat line shows that.

**Everything is "unknown" in Compare.** One of the sides has only one run, or the runs have different lengths. Press *Run both with 4 seeds*, or *Compare both at iteration ...*.

**There is no "Save to src" button.** The run comes from GitHub, or you are not at the PC itself. [Why](Export-and-Save-to-src.md).

**A value is empty ("–").** The simulation does not set it, or not in every province. `Prov_Income`, for example, is in MEIOU's list of names, but nothing fills it: use the income of the classes (`SF_Income`, `NO_Income` ...). If a name is empty everywhere, the map and the command line say so.

**It is different from my sim in the game.** Different dice, different start values of rulers, and small gaps in our copy of EU4. Compare it with several seeds before you worry: [How exact is it](How-exact-is-it.md).

**It is slow, or the PC gets loud.** Set `"parallel": 2` in the settings file (`config.local.json` in the data folder, or in the clone) and start again.

## Report a problem
Open an issue with: what you did, what you expected, what you saw, the version (it is in the name of the file you downloaded), and the address of the page. For crashes use **Copy details** or **Show log** in the small window.
Look at the log before you post it. It contains names of folders on your PC.
