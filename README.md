<div align="center">

<img src="docs/assets/vibecode.svg" alt="Disclaimer: 100% certified vibecode" width="100%">

### ✨🌈 This entire thing was vibecoded. All of it. Yes, that part too. 🌈✨

🪄 *No artisanal, hand-typed code was harmed in the making of this project.* 🪄<br>
💅 *Written by AI agents, supervised by a human going "lol" and "make it fancy".* 💅<br>
🔮 *If it works: skill. If it doesn't: vibes were off.* 🔮

</div>

---

# SimMEIOU 2000

**Runs the start simulation of [MEIOU and Taxes](https://github.com/MEIOU-and-Taxes/MEIOUandTaxes), the Europa Universalis IV overhaul mod, without the game: 350 years in a few minutes instead of an hour.**
Pick any version of the mod, change any number, and see on a map what it does to France, to food prices, or to the nobles of Bohemia. It does not imitate MEIOU's formulas, it executes the mod's own script.

![What a better wheat harvest does to food prices in France](wiki/images/map-difference.webp)

## What it can do
- **Any version**: branches, pull requests, single commits, or your own folder with unsaved work. [More](../../wiki/Choosing-a-source)
- **Any number**: 149 explained knobs with sliders and their history, and all other numbers of the script. [More](../../wiki/Changing-numbers)
- **Honest comparisons**: several runs with different dice tell you if a difference is real or luck. [More](../../wiki/Dice-and-noise)
- **Map, charts, tables**: every province, every year, your own formulas, and MEIOU's own 102 sim graphs. [More](../../wiki/Reading-the-map)
- **Your own campaign**: open a saved game, or the newest autosave with one click, and see everything MEIOU knows about every province. Watch the borders of the world change year by year. [More](../../wiki/Reading-the-map)
- **The script explained**: what all 12,500 variables mean, every function in plain words, what runs when, and what a pull request really changes. [More](../../wiki/The-code-page)
- **Your colours**: every value on the map keeps its own, with sets for colour blindness. [More](../../wiki/Colours)
- **Health checks** and a comparison with **real history**, with a source for every number. [More](../../wiki/Real-history)
- **Little Ice Age**: how does the world look when it is colder? [More](../../wiki/Climate-and-the-Little-Ice-Age)
- **Save to src**: numbers you tried in your own MEIOU folder go back into its files with one click. Everything from GitHub is a download, so nobody else can touch your files. [More](../../wiki/Export-and-Save-to-src)
- **For friends, scripts and AI assistants**: share it through an address, use the command line, the API or MCP. [More](../../wiki/Command-line-API-MCP)

| | |
|---|---|
| ![Build: a knob with its history and its place in the script](wiki/images/build.webp) | ![Compare: what changed, and is it more than dice](wiki/images/compare.webp) |
| ![MEIOU's own graphs](wiki/images/charts.webp) | ![Population against historical sources](wiki/images/history.webp) |
| ![Code: a question, its answers and a function in plain words](wiki/images/code.webp) | ![Code: the whole mod as one map](wiki/images/code-connections.webp) |

## Install
You need your own copy of **Europa Universalis IV**. It is only read, never started or changed.

**Windows 10/11**: download the `windows-x64.zip` from the [Releases](../../releases), *Extract All*, double-click `SimMEIOU.bat`. If Windows warns you: *More info*, *Run anyway* (the program is not signed).

**Linux** (x86-64): download the `linux-x64.tar.gz`, then
```sh
tar xf SimMEIOU-2000-*-linux-x64.tar.gz && cd SimMEIOU-2000-*-linux-x64 && ./simmeiou.sh
```
Everything else is inside. If git is missing, the first start offers to install it. To change the program itself use a `git clone` and the same start scripts. Details and problems: [docs/INSTALL.md](docs/INSTALL.md).

## The first five minutes
1. **Build**: choose the source `v3.0-dev`, choose *Solid*, queue it. This is MEIOU as it is.
2. Search for `wheat yield`, move the slider, queue again.
3. **Compare**: A is the first run, B the second. Look for the word *clear*.
4. Click *Food* under *Prices*, then *Open on the map*.

Step by step with pictures: [Getting started](../../wiki/Getting-started). Everything else: **[the wiki](../../wiki)** (the same pages are in [`wiki/`](wiki/Home.md) for reading offline).

## How exact is it?
About as close to the game as a second sim in the game would be: compared with a real sim in EU4, 94 % of 395 world figures are off by less than 5 %. Single prices in single cities can be off by 10 to 25 %. The exported POP_Init files work in the game as they are; if you want to be completely sure, run one real sim before a release.
Measured numbers: [How exact is it](../../wiki/How-exact-is-it).

## For developers
[AGENTS.md](AGENTS.md) (build, test, recipes; for people and for AI agents) · [Architecture](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

[MIT licence](LICENSE). Contains no files of the game or the mod.

*Unofficial fan project, not affiliated with Paradox Interactive.*
