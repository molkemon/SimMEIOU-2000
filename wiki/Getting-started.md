# Getting started

From nothing to your first comparison in about ten minutes. Most of that is waiting.

## 1. Install and start
You need your own copy of **Europa Universalis IV**. The game is only read, never started or changed.

- **Windows**: download the zip from the [Releases page](../../../releases), choose *Extract All*, double-click `SimMEIOU.bat`. If Windows says "Windows protected your PC", click *More info*, then *Run anyway*.
- **Linux**: unpack the `.tar.gz`, run `./simmeiou.sh`.

SimMEIOU looks for EU4 by itself. If it cannot find it, show it the folder with `eu4.exe`. If **git** is missing it offers to install it; git is the tool that fetches MEIOU versions from GitHub.
Every step, all options and what to do when something fails: [INSTALL.md](../docs/INSTALL.md).

The page opens in your browser. A small window stays open next to it: close it with *Quit* when you are done.

## 2. The welcome page
It shows whether the game and git were found, and lists MEIOU copies on your PC. Tick the ones SimMEIOU may read, or none: everything on GitHub works without them. Press **Start**, and you are in **Build**.

## 3. Your first run: MEIOU as it is
1. You are in **Build**. (Later: at the top, or press `2`.)
2. On the right, under **Source**, `v3.0-dev` is chosen already. *Change* is for other versions. The first time a version is fetched from GitHub, which takes a moment.
3. Under *How sure do you need to be?* choose **Solid**. That makes four runs with different dice.
4. Give it a name, for example "as it is", and press **Queue 4 runs**.

The hourglass at the top shows how long it takes. On a PC with 16 threads four runs of 350 iterations take two to three minutes. You can watch: open **Runs** and click your run.

## 4. Your second run: change something
1. Back in **Build**, search for `wheat yield`.
2. Move the slider from 2.6 to 2.9.
3. Name it "better wheat" and queue it.

![The wheat knob in Build](images/build.webp)

## 5. What did it do?
When the second run is done, a message offers **Compare with "as it is"**. (Or put the first run into slot **A** and the second into slot **B** at the top, then open **Compare**.) Food got cheaper, and the word *clear* says that this is not luck.
Click *Food* under *Prices*, then *Open on the map*. That is the whole idea.

![Two runs side by side](images/compare.webp)

## Good to know
- `Ctrl K` finds everything: provinces, countries, values, runs, and the pages of this help. Type *noise* or *colour blindness* and the explanation opens. `?` shows all keys.
- The address of the page holds the whole view. *Copy a link to this view* in the menu at the top right (or `L`) copies it, and whoever can open your SimMEIOU sees exactly the same. It tells you if others cannot.
- Nothing is lost when you close the browser. Runs that were still going start again next time.

Next: [Changing numbers](Changing-numbers.md) or [Reading the map](Reading-the-map.md).
