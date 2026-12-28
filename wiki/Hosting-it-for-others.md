# Hosting it for others

You can let other people use your SimMEIOU in their browser. They install nothing. It is **off** until you switch it on.

## Who can do what

| | you, at the PC | visitor | stranger |
|---|---|---|---|
| **open it** | yes, no login | with a name ([one link for everybody](#one-link-for-everybody)) or with name and personal code | sees only the login page |
| **MEIOU from GitHub** (branches, pull requests, commits) | yes | yes | no |
| **folders and local branches of the PC** | yes | no. They never leave the PC, not even their names | no |
| **see runs** | all | everybody's runs of GitHub versions, yours too, except those marked *Only for me*. Of your folders only what you publish | no |
| **start runs** | yes, no limit | yes, with a daily allowance | no |
| **queue** | see all, change the order of your own, pause | see it, change the order of their own | no |
| **cancel, rename, delete** | everybody's runs | only their own | no |
| **mark a run *Only for me*** | your own | their own. You still see it | no |
| **publish a run of a folder, take it back** | yes | no | no |
| **download** patch, files, CSV, POP_Init | yes | yes, of every run they can see | no |
| **Save to src** | [your own local work](Export-and-Save-to-src.md) | never | no |
| **settings, folders, EU4 path** | yes | no, they do not exist there | no |
| **API tokens** | their own | their own | no |

**Admins** (`--admin`) are visitors who may also pause the queue and cancel, rename or delete everybody's runs of GitHub versions. They see nothing more of your PC than other visitors, and no private runs.

### API tokens
A token is a key for a script or an AI assistant. It acts for the person who made it, but it can always do less:

| | read token | run token |
|---|---|---|
| look at runs, compare, search, download | yes | yes |
| start runs, change the order, cancel or delete **own** runs | no | yes |
| rename, cancel or delete runs of others, pause the queue | no | no |
| hide **own** runs | no | yes |
| show hidden runs, publish, settings, more tokens | no | no |
| save into MEIOU folders | no | no |

A visitor's token sees what the visitor sees. A token you made yourself, used on your PC, sees your private runs and folders too, so do not give it away.
How to use them: [Command line, API, MCP](Command-line-API-MCP.md).

## Private runs
### Runs of your folders
They never leave the PC by themselves. In the queue others see only **private sim**: no name, no version, no owner.
**Publish** in *Runs* shows one of them to everybody who can log in: its results, name, notes and changed numbers, and the script around them. Not the folder, its path or its other files. *Take back* hides it again, but not what somebody has already copied.

### Runs of GitHub versions
These are **not** private: every visitor sees them, with name and notes. Think of that before you name one "stupid idea of ...".

Tick **Only for me** in *Build* before you queue, or later in *Runs*. Then only the person who made the run sees it, and you as the owner of the PC. For everybody else it does not exist; in the queue it is a **private sim**. Your visitors have the same tick for their own runs.
You can hide a visitor's run, but you cannot show one they hid.

If you want that for all your new runs: *Folders and settings* in the menu at the top right, *New runs*, **Only for me, unless I say otherwise**. Runs that exist already stay as they are.

## The daily allowance
A visitor has 6 core hours in 24 hours. Four runs of 350 iterations need about 10 minutes of that. After 6 hours others go first, after 12 the runs wait. You at the PC have no limit.
People take turns, and nobody can fill the queue.

## Set it up
**Use Linux with [bubblewrap](https://github.com/containers/bubblewrap) installed.** Pull requests come from strangers, and bubblewrap locks everything that reads them into a box: no network, no home folder. On Windows this box does not exist. Host there only for
people you would also let run a program on your PC.

1. Take the [git clone](../docs/INSTALL.md) and write into `config.local.json`:
   ```json
   {"owner": "Your name", "public": true, "public_origin": "https://sim.example.org"}
   ```
   `public_origin` is the address your visitors type.
2. Start it with `./run.sh`.
3. Send your tunnel or reverse proxy to **`127.0.0.1:8901`**.

> **There are two doors. Never send a tunnel to port 8900.** That is your own door: no login, all rights. Whoever comes in there is you. SimMEIOU refuses requests that look like a tunnel on that port, but do not rely on it.
> Only 8901 is made for others.

Both only listen on your own PC. Nothing is open to the internet without your tunnel.

## Add and remove people
In the folder `server/`:
```sh
../.venv/bin/python -m simlab.admin add Anna         # shows a personal code, once
../.venv/bin/python -m simlab.admin list
../.venv/bin/python -m simlab.admin revoke Anna      # out at once, tokens too. The runs stay
```
Give every person their own code. A new code for the same name makes the old one useless.

## One link for everybody
Too many people for codes? Add `"open": true` to `config.local.json` and restart. Then **everybody who has the address** enters with just a name, so share it only where you trust the people.

- They can do what a visitor with a code can, no more. Your folders stay hidden.
- Nobody can take a name that is in use, or yours. The browser remembers people for a year. On a second device they need another name.
- Only 3 new names in 24 hours from one connection, and 40 from everybody.
- `revoke NAME` throws one person out. Without `"open"` all of them are out after a restart; people with a code stay.

All settings (parallel runs, limits, disk space) and how the protection works: [server/README.md](../server/README.md).
