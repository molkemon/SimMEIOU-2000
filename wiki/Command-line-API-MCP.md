# Command line, API, MCP

Everything the web page can do also works without it: for scripts, for long series of runs over night, and for AI assistants.

## Command line
Windows: `SimMEIOU.bat cli ...`, Linux: `./simmeiou.sh cli ...`. Below we write `sm` for it.

```sh
sm knobs list wheat -s v3.0-dev
sm run v3.0-dev --seeds 4 --name base --wait
sm run v3.0-dev --seeds 4 --name wheat --set land.yield.Wheat=2.9 --wait
sm compare base wheat
sm compare base wheat TN_ProvPrc1 --in France
sm checks wheat
sm export wheat patch
```
Every command explains itself with `--help`. `--json` gives output for programs. If SimMEIOU is running, the command line uses it, and you see the same runs in the browser. If not, it works alone.

Longer examples, such as finding a value automatically: [AGENT-RECIPES.md](../docs/AGENT-RECIPES.md).

## Saving into MEIOU
```sh
sm apply RUN --dry-run      # shows every line, writes nothing
sm apply RUN                # writes
sm apply --undo ID          # takes it back
```
The same rules as for the button: only your own runs of a folder or local branch of this PC, and only back into that folder. A run from GitHub is refused and you get the hint to use `sm export RUN patch`. It never commits.
Open questions end with exit code 3 and are answered with `--choose`. All rules: [Export and Save to src](Export-and-Save-to-src.md).

## API tokens
For scripts on another computer you need a token: *API tokens* in the menu at the top right. It is shown **once**. There are two kinds, *read* and *run*. Neither can ever save into MEIOU's files.
What they may do exactly: [Hosting it for others](Hosting-it-for-others.md#api-tokens).

Keep the token in the environment variable `SIMMEIOU_TOKEN`, never in a command, a file of a repository or a chat.
```sh
sm --server https://sim.example.org runs
```
For your own programs: a running SimMEIOU describes its API at `/api/openapi.json`, and `/api/guide.md` is a short manual written for language models.

## AI assistants (MCP)
MCP is a standard that lets assistants use programs. For Claude Code:
```sh
claude mcp add simmeiou -- <path to SimMEIOU>/simmeiou.sh cli mcp
```
Other programs and Windows: [AGENTS.md](../AGENTS.md). Then you can ask: "Compare v3.0-dev with pull request 224 and tell me what happens to food prices."

What it may do on your PC:
- simulate, read, compare. It can cancel only its own runs,
- use only MEIOU folders you added before, or name with `--folder`,
- **show** what saving would change. **Writing** exists only if you start it with `--allow-save`, and then with the same rules as the button.

**One warning.** An assistant also reads commit messages and pull requests, and anybody can write those. SimMEIOU marks such texts as data, but if your assistant suddenly wants something you did not ask for, say no.

Ask it how many runs with different dice it used. An answer from one run is worth nothing: [Dice and noise](Dice-and-noise.md).
