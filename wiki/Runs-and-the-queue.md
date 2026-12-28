# Runs and the queue

![The list of runs](images/runs.webp)

## Runs
**Runs** lists everything that was simulated. Click one to see its settings, the changed numbers and a few curves of the world. While it runs, the curves grow. When it is done, the health checks stand at the top in one line.

*This version* lists what its branch or pull request has changed against run A, or against `v3.0-dev`. *Changed in SimMEIOU* are the numbers somebody turned by hand for this run.

**Table** shows one line per run with its changes and results, and how far they are from run A. Sort it when you have many. *against A* stays empty for runs of another length: their prices were still moving, so they do not compare.

- **A** and **B**: every view shows run A. If B is set too, you can compare. The letters at the right end of a line put that run into a slot, `X` swaps them.
- **Pin as base** (under *More*) the version you measure against: it is run A whenever nothing else is chosen. Without a pinned run that is the newest unchanged run of `v3.0-dev` with 350 iterations or more. When the disk space for results is full (6 GB, about 25 MB per run), the ones nobody opened for the longest time go first, never pinned ones.
- **A run has failed?** You get a red message with the first line of the reason, and the queue button says so until you have looked. Repair the script and press **Run again**.
- **Notes and tags**: write down what you tried and what came out. In two weeks you will not remember what "test 7 final" was.
- **Delete** (under *More*) asks once. The settings are gone too.
- **Select** marks several runs to delete them together, in the list and in the table. *Failed and cancelled* and *All mine* mark many of your runs at once (with a search, only what it finds). A click with `Shift` marks everything in between. Pinned runs, and as the person who runs SimMEIOU also the runs of others, are only marked if you click them yourself. A dash instead of a tick: only some runs of this sweep are marked. Below the list stands how many are marked; **Delete** there asks once, `Esc` leaves without deleting.
- **Only for me** (under *More*): other people on the same SimMEIOU do not find this run. Whoever runs the PC still sees it. More: [Hosting it for others](Hosting-it-for-others.md).
- Several runs with different dice are **one line** in the list. "4 seeds" tells you.

![Select: two runs are marked](images/runs-select.webp)

The same version with the same numbers and the same dice is never calculated twice. Asking again gives the old result at once.

## The queue
The hourglass at the top opens it (or press `Q`). It shows what is running, who is next and when yours will be ready. The times are always those of your whole run, with all its seeds. They are learned from earlier runs; when there is nothing to learn from, it says *not known yet*.

- **People take turns.** If somebody queues 25 runs and you queue one, yours comes next, not 26th.
- You can reorder and cancel your own runs. Whoever runs SimMEIOU can also pause the queue.
- A message in the app tells you when your run is done. *Tell me when my run is done* does the same with the notifications of your browser, for when you look at something else.
- **private sim**: somebody is simulating something that is only for them.
- On somebody else's SimMEIOU you have a daily allowance of computing time. When it is used up, others go first. The numbers: [Hosting it for others](Hosting-it-for-others.md).

## It takes too long
- More runs at the same time make each of them slower. Six at once is the default.
- *Quick look* with 150 iterations tells you in about a minute whether an idea goes in the right direction. Then do it properly.
- You can go on working while it calculates. The simulation runs with low priority.
