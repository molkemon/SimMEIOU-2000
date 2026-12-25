# Installing SimMEIOU 2000

Works on Windows 10/11 and on Linux (x86-64, glibc 2.28 or newer: Debian 10, Ubuntu 20.04, Fedora 29 and later). You need:

- **Europa Universalis IV.** SimMEIOU reads names, borders and the map from your own copy. The game itself is never started or changed.
- **git**, to load MEIOU branches, pull requests and commits from GitHub. Without it you can only simulate a folder on your computer.
  The first start offers to install it.
- About 500 MB of disk space for the program and the first MEIOU version, more as you keep results.

There are two ways to get it. Most people want the first.

## 1. Download (nothing to install)

**Windows**
1. Download `SimMEIOU-2000-<version>-windows-x64.zip` from the Releases page.
2. Right-click the zip, choose **Extract All...** and pick any folder. (Starting it from inside the zip does not work.)
3. Double-click `SimMEIOU.bat`.

**Linux**
```sh
tar xf SimMEIOU-2000-<version>-linux-x64.tar.gz
cd SimMEIOU-2000-<version>-linux-x64
./simmeiou.sh
```
Many file managers open scripts in an editor instead of starting them. `./simmeiou.sh --add-to-menu` puts SimMEIOU into the application menu
(`--remove-from-menu` takes it out).

The download brings its own Python and everything else it needs. It does not need administrator rights.

### The first start
1. SimMEIOU looks for EU4 in all Steam libraries and the usual places of other shops. If it finds nothing, press **Browse...** and show it `eu4.exe`
   (Linux: `eu4`), or choose the game's folder.
2. If git is missing you can choose **Install git**, **Continue without git** or **Exit**. Nothing is installed without that click, and the
   window shows the exact command first.
   - Windows: `winget` installs Git for Windows; Windows asks for your permission. If that is not possible, SimMEIOU offers the
     portable git of the Git for Windows project. It is only used when its SHA-256 is the one written in our source code, is kept in SimMEIOU's data folder
     and changes nothing else.
   - Linux: the package manager of your system, after your password. Systems with a read-only base (Silverblue, SteamOS, NixOS, ...) only get instructions.
3. The browser opens. The small window keeps SimMEIOU running: **Open** shows the page again, **Show log** helps when something is wrong, **Quit** ends it.
   Simulations that were still running start again next time.

From the second start on it takes a second or two. Starting it twice just opens the page of the first one.

### Where your data is
| | settings, downloads, results |
|---|---|
| Windows | `%LOCALAPPDATA%\SimMEIOU 2000` |
| Linux | `~/.local/share/simmeiou-2000` (or below `$XDG_DATA_HOME`) |

The program folder itself is never written to. `--data <folder>` uses another place.

**Updating:** SimMEIOU tells you when there is a new release (it asks GitHub once a day; `--no-update-check` or `"updates": false` in `data/launcher.json` in the data folder
turns that off). It never updates itself: unpack the new version anywhere and delete the old folder. **Removing:** delete the program folder and the data folder.

### Checking the download
Every release has a file `SHA256SUMS`. Linux: `sha256sum -c --ignore-missing SHA256SUMS`. Windows (PowerShell): `Get-FileHash <file>`.

## 2. git clone (to change it)

```sh
git clone <address of this repository>
cd SimMEIOU-2000
./simmeiou.sh          # Windows: SimMEIOU.bat
```
Needs Python 3.11 or newer (Windows: from python.org; Debian, Ubuntu and Mint also need `python3-venv`). The first start creates `.venv`, installs the
packages in it (exact versions, checked by hash) and downloads the engine and the web app of the release that belongs to your checkout (`VERSION`), checked against
its `SHA256SUMS`. A clone keeps its settings and data in the clone (`config.local.json`, `data/`; git ignores both).

| option | |
|---|---|
| `--build` | builds the engine (CMake and a C++20 compiler: GCC 13, Clang 17 or Visual Studio 2022) and the web app (Node.js 22 or newer) from your checkout instead |
| `--mock` | goes on without the engine. **All numbers are made up**; only good for working on the web app |
| `--check` | does the checks and the setup, then ends |
| `--headless` | plain text in the terminal, no window, no browser. Without a terminal it asks nothing and ends with code 3 when EU4 is missing |
| `--eu4`, `--port`, `--data`, `--no-git`, `--no-browser` | answer the questions in advance; `--help` lists everything |

**Command line, scripts, assistants**: `./simmeiou.sh cli --help` (Windows: `SimMEIOU.bat cli --help`), in the clone and in the download; examples in `docs/AGENT-RECIPES.md`.

`SIMLAB_PYTHON=/path/to/python` chooses another Python. After `git pull` just start it again; it fetches what the new version needs.
For a server without a desktop use `run.sh` (see [Hosting it for others](../wiki/Hosting-it-for-others.md)).

## Troubleshooting

**"Windows protected your PC" (SmartScreen).** The program is not signed; a certificate costs more than this hobby project does. Click **More info**, then **Run anyway**.
To avoid the question, right-click the zip before unpacking, **Properties**, tick **Unblock**.

**The virus scanner complains, or files are missing.** Scanners distrust new, rare programs. Compare the checksum (above), restore the files or add the folder as an exception, and unpack
the zip again. If you would rather not, use the git clone: there you can read and build everything yourself.

**"No EU4 installation found".** Choose the folder that contains `eu4.exe` (or `eu4`) as well as `common`, `map` and `history`. In Steam: right-click the game, **Manage**, **Browse local
files**. A mod folder is not enough. If the window says that files are missing, let Steam verify the game files.

**The game was moved.** SimMEIOU notices, looks for it again and asks if it cannot find it.

**git was installed but is not found.** Press **Look again**. If that does not help, git is in an unusual place: put it on the `PATH` and restart SimMEIOU.

**"Continue without git" with "Do not ask again", and now you want git.** Install git; SimMEIOU finds it by itself at the next start.

**A port is in use.** SimMEIOU uses 8900 and takes the next free port if another program has it. `--port 9000` starts looking elsewhere. Everything only listens on your own computer
(127.0.0.1); no firewall rule is needed.

**The page does not open.** Type the address from the small window into your browser. A proxy or a privacy extension must not touch `localhost`.

**"The server did not start".** The window shows the last lines of the log; **Copy details** copies them for a bug report. The log is `data/logs/server.log` in the data folder (at most 2 MB).

**"The data folder is not writable".** Your user may not write there, or the disk is full. `--data <folder>` uses another one.

**Linux: no window appears.** Without a display SimMEIOU goes on in plain text. In a clone whose Python has no Tk it uses kdialog or zenity.
