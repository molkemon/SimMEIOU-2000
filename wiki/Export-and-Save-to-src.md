# Export and Save to src

You like your numbers. Now they have to get into MEIOU. There are two ways, and which one you get depends on **where the numbers came from**:

| the run is from | Save to src | download |
|---|---|---|
| a folder or local branch on this PC, and it is your own run | **yes**, back into that folder | yes |
| GitHub: a branch, pull request or commit | no, not even for the owner of the PC | yes |
| anything, when you visit somebody else's SimMEIOU through its address | no | yes |

**Why so strict?** So that nobody else can change your files, and nothing from a stranger's branch lands in them by accident.

## The patch of a whole version
**What this version changed** in *Check & export* compares the version of run A with another one, for example a pull request with `v3.0-dev`, and gives you the difference as a patch for `git apply`.
It holds the script files the simulation reads (`common`, `events`, `history` and so on), without the result files of a sim (`00-POP_Init`) and without texts and interface.

## Save to src
The button writes the changed numbers into your MEIOU folder, exactly where they stand in the script. It appears only when **all four** are true:
1. you sit at the PC that runs SimMEIOU,
2. the numbers belong to a folder or local branch of this PC ([how to add one](Choosing-a-source.md)),
3. the run is your own, not one of a visitor,
4. it goes back into the same folder. You cannot choose another one. A local branch must be the one that is checked out right now.

You find it in **Check & export**, in **Build** (for the numbers you are just trying) and in **Compare** (*Take B's numbers*).

![The save dialog](images/save.webp)

Look through the lines before you press the button: red is old, green is new. Good to know:

- **Only digits change.** Everything else in the files stays, also comments. A comment like `# 2.6 base` will still say 2.6.
- **One knob can stand in several places.** The wheat yield stands in two, so two lines change.
- **Only your own numbers** are written. A climate scenario you chose is written, untick it if you do not want it.
- **`constants.txt`** is written along. Some numbers of MEIOU have a second home there, and the next run of `constants.py` would bring the old value back.
- **It never commits, never pushes, never switches branches.** Look at it with git and commit it yourself, as always.
- **Undo** puts the files back, as long as nobody changed them since. Older saves are listed under *Saved before*.

### When it asks you something
If the folder has another number than the run started from, somebody changed it in the meantime. SimMEIOU does not guess. It shows both values, and you choose: *write mine*, *keep the folder's*, or leave it out.
It also asks when it is not certain about the place, and when a file is made by one of MEIOU's own scripts: then your change would be lost the next time that script runs.
Either all files are written or none.

### Afterwards
1. **Simulate this folder now** repeats the run with the files as they are. The result must be exactly the same. If it is not, something else in the folder is different.
2. Build the mod again (`apply_scripts`), so that the game sees the new numbers.
3. The start state (`00-POP_Init-*.txt`) still belongs to the old numbers. MEIOU needs a **new sim in the game**.

## Download instead
For runs from GitHub, and for visitors: *Check & export*, then *Look at the changes*.

- **Download patch**: a small text file with only the changed lines. In your MEIOU folder:
  ```
  git apply simmeiou-....patch
  git diff
  ```
  Look at it, then commit it yourself. If git says *patch does not apply*, your version has other numbers there. Use the files below, or change the few numbers by hand.
- **Download changed files**: a zip with the complete files of *the version you simulated*. Careful: copying them over a newer version throws away what others changed since.

You can also send the patch to a dev on Discord. It is readable without any tool.

## Other downloads
- **Sim files for the game** (`POP_Init`): the state of the whole world after the run, in the format of MEIOU's own sim. *Download the zip* works everywhere. On your own PC, *Write into src* puts the files straight into the MEIOU folder or branch the run came from: it shows you the folder first, keeps a backup and can be undone. For testing. For a MEIOU release run the sim in the game: [How exact is it](How-exact-is-it.md).
  A run with several dice gives the files of its most typical member, because a middle value of everything would be a world that never existed. If you changed numbers, the script needs them too.
- **Values as CSV**: any values for a spreadsheet.
- **Image** on the map.

From the command line: [Command line, API, MCP](Command-line-API-MCP.md).
