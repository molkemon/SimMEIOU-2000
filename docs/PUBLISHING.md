# Public repository and releases (contract)

The repo is PUBLIC on GitHub as `SimMEIOU-2000`. Write everything for strangers from the first commit on.

## Never in the repo, its history, its releases or CI logs
- The host's domain, home paths, user names of the machine, e-mail addresses, tokens, personal codes, run data. Host specific
  values live in `config.local.json` and `secrets/` (git-ignored). Examples use `example.org` and `<path to ...>`.
- Files or art from EU4 or MEIOU (map images, script, POP_Init, saves). They are read from the user's own game and from the
  public MEIOU repo at run time. Test fixtures are our own small synthetic mod.
- `python tools/check_public.py --history` must say "clean" before every push. The working history up to the first push contains
  such data, so the first push is a fresh, cleaned history.

## Two ways to get it, both must work out of the box on Windows 10/11 and Linux x86-64
1. **Release download (recommended for users)**: `SimMEIOU-2000-<version>-windows-x64.zip` and `-linux-x64.tar.gz`. Contains
   the engine binary, the built web app, the server and its own private Python runtime with all packages. Unpack, start
   `SimMEIOU.bat` / `./simmeiou.sh`, the browser opens. Nothing to install, no compiler, no node, no system Python, no admin rights.
2. **git clone (for people who change it, and for agents)**: the same start scripts. They need Python >= 3.11, create `.venv`,
   and download the engine binary and web build of the matching release (checksum verified); `--build` builds from source.
- Requirement either way: an EU4 installation (vanilla files) that is detected or picked on first start. MEIOU comes from GitHub or a
  local folder. `git` on the PATH is needed for GitHub sources: detect it and say how to get it if it is missing.
- Releases are built by GitHub Actions from a tag, on windows-latest and ubuntu (old glibc baseline), with a smoke test on each
  that starts the unpacked package and runs the synthetic mod end to end. The engine must give bit-identical results on both.
- The public (tunnel) listener is off by default in every install.

## Documentation (user, 2026-12-24: short README, explanations in a GitHub wiki)
- **`README.md`**: the vibecode banner at the very top stays exactly as it is (owner's wish). Then: one paragraph what it is, one good screenshot, feature overview (short list with a few
  pictures), install per platform, first five minutes, how exact it is in two sentences with a link, links to the wiki, licence, "unofficial fan project, not affiliated with Paradox Interactive".
  Fits on about two screens; everything longer goes to the wiki.
- **Wiki** for people: source in `wiki/*.md` in this repo (reviewable, readable for agents and offline), mirrored one way to the GitHub wiki by `tools/publish_wiki.py` and a workflow on
  main; a note in the wiki says where to edit. Pages: Home, Getting started, Choosing a source (branches, PRs, commits, local folders), Changing numbers (knobs, every number, patches), Runs and the queue, Dice
  and noise (seeds, what "clear / weak / noise" means), Reading the map, Charts and MEIOU's graphs, Tables and filters, Comparing runs, Health checks, Real history, Climate and the Little Ice Age, Export and Save to src,
  Tuning recipes for balancers, How exact is it, Hosting it for others, Command line / API / MCP, Troubleshooting, Glossary (MEIOU keys, classes, goods in plain words). Task oriented, simple English (many readers are not native speakers),
  one real screenshot per page where it helps, no page longer than needed. `_Sidebar.md` and `_Footer.md`.
- **In the repo for developers and agents**: `AGENTS.md` (with `CLAUDE.md` pointing to it), `docs/ARCHITECTURE.md`, `docs/API.md`, `docs/VALIDATION.md`, `engine/DESIGN.md`, `docs/AGENT-RECIPES.md`, `CONTRIBUTING.md`, `CHANGELOG.md`.
  Same fact in one place only; the wiki links to them for depth.
- The web app's help button and the "?" at each view open the matching wiki page.
- Every command and claim in README and wiki is tried or measured; screenshots come from the real engine, never from the mock, and are made by a script (`tools/doc_shots.py`) so they can be redone.

## The launcher (what a double click does)
Native dialog windows, before the server starts; the same checks in plain text when there is no display or with `--headless`.
1. **EU4**: search (remembered path, Steam registry key and every `libraryfolders.vdf`, usual Linux paths incl. Flatpak, GOG/Epic
   default paths). Not found or moved: "No EU4 installation found" with **Browse...** and **Exit**. Browse accepts `eu4.exe`,
   the Linux `eu4` binary or the folder. Validate by content (common/, map/, history/ ...), say exactly what is missing if it
   is the wrong folder and let the user try again. Remember the choice.
2. **git**: missing: "SimMEIOU needs git to load MEIOU branches, pull requests and commits from GitHub. Without it you can only
   use local folders." with **Install git**, **Continue without git**, **Exit**. Nothing is installed without that click.
   - Windows: `winget install --id Git.Git -e --source winget` (Windows shows its own admin prompt). No winget or it fails:
     offer the official portable MinGit from the git-for-windows releases, unpacked into the app's data folder, SHA-256
     checked against a value pinned in our repo; last resort: open the official download page.
   - Linux: show the exact command for the detected package manager (apt, dnf, pacman, zypper) and run it through pkexec only
     after the click; immutable or unknown distro: show instructions only.
   - Afterwards look git up again without needing a restart (known install paths; PATH of the running process is stale).
   - Continuing without git and without a local folder: say that a folder is needed and offer to browse for one. "Do not ask
     again" exists only for continuing without git; the web app then shows a small "Install git" reminder at the source picker.
3. Port busy: if our own server already runs, just open the browser; otherwise pick the next free port.
4. Start the server, open the browser when it answers, stay visible (small window or tray: Open, Show log, Quit) so that people
   can quit it. Errors go to a readable dialog with "Copy details", never a window that flashes and vanishes.
5. Second start = skip everything that is already fine; target under 3 s to the browser.
