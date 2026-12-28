# Choosing a source

A **source** is the MEIOU version that gets simulated. Click the box under *Source* in **Build**.

![The source picker](images/source.webp)

## One box for everything
Type or paste any of these:

| you have | you type |
|---|---|
| a branch | `v3.0-dev` |
| a pull request | `#224`, or its link |
| a single commit | its number (`0e3c3aa4d`), or its link |
| a tag | the link from GitHub |
| two versions to compare | `6bb495464...d47c39ef4`, or the compare link from GitHub |
| a fork | `name:branch`, or its link |
| a folder on your PC | its path, for example `D:\MEIOUandTaxes` |

While you type, *Everything* lists what fits, and Enter takes the first. `Ctrl K` takes links and numbers too, from any page.

GitHub versions work for everybody, without a GitHub account. Something pushed a minute ago works too: paste the link and it is fetched.

## What did this pull request do?
Paste the pull request and press **PR vs its base**. SimMEIOU queues two runs, with the change and without it, and opens the comparison. For a commit the button says **Before vs after**.
For a "new SIM" commit it says **Since the last sim**: such a commit holds only a result, its script is the same as before. So the two sims are compared, with everything that was changed between them.

A pull request can be simulated as its author wrote it, or *merged into* its target branch as GitHub would do it now. If the target has moved on, the second one is what players will get.
Choose *Solid* in Build first: the button uses the length and the number of dice you set there.

## Your own folder
Only when you sit at the PC that runs SimMEIOU. The button *Folders and checkouts of this machine* (at the bottom left of the dialog) adds them:
- **Folder**: exactly what is in it now, unsaved git work included. It is copied when you queue, so you can go on editing. When you come back to the page, the script is read again.
- **Git checkout**: offers all its local branches.

Runs from your folders are private. Nobody else sees them, not even their names, until you press *Publish*. See [Hosting it for others](Hosting-it-for-others.md).
Numbers from your own folder can also be [saved back into it](Export-and-Save-to-src.md).

## The branch has moved
A run remembers the exact commit. When the branch gets newer commits later, the run says so. Queue it again to get the new state.

## Some knobs are grey
Older versions do not have every number. *n knobs do not exist in this source* lists them.
