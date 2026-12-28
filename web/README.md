# SimMEIOU 2000: web app

React, TypeScript and Vite. The server serves the finished build (`dist/`); node is only needed to change the app.

```
npm ci
npm run dev          # http://127.0.0.1:8910, /api goes to the server on 127.0.0.1:8900 (SIMLAB_SERVER=http://… for another)
npm run mock         # the same without a server: a made-up backend in the browser
npm test             # unit tests
npm run build        # type check and dist/
python scripts/e2e.py [--gpu]      # clicks through the running app and measures it (Playwright for Python)
python scripts/shot.py out.png URL # one screenshot with console errors
```
`SIMLAB_TMP=<folder>` puts Vite's cache there, for example on a RAM disk.

## The mock
`?mock=local` (or `npm run mock`) plays the user on the machine itself, `?mock=public` an invited visitor, `?mock=setup` and
`?mock=nogame` the first start, `?mock=login` the login, `?mock=stale` a server that cannot reach GitHub. After a clone it shows a small
made-up world. `npm run mock:data` (Python, numpy, a MEIOU checkout given with `-- --src <path to MEIOUandTaxes1/src>`) fills
`.mock/` with the real map, names, end values and script for a realistic test. That folder is git-ignored and must stay so:
**no file of EU4 or MEIOU may enter this repository.** The course of the iterations and all reactions to knobs are invented.

## Where things are
| | |
|---|---|
| `src/api` | `types.ts` = the contract as types, `http.ts` = the server, `mock/` = the backend in the browser |
| `src/lib` | pure functions with tests: formulas (`expr`), scales, palettes, signal against noise, address, binary tables, PNG, map facts |
| `src/state` | `router` (everything that can be shared is in the address), `data` (runs, geography, values), `series`, `ensemble`, `filter`, `draft` |
| `src/map` | WebGL 2 renderer (`engine`, `shader`), labels, the stage with its gestures, small maps |
| `src/ui` | building blocks: controls, charts, table, source picker, queue, command palette, setup |
| `src/views` | one file per page, parts in the folder of the same name |

## How it works
- **Values** come as columns (`GET /runs/:id/table`), requests of the same moment travel together, and stay in memory (250 to 400 MB at most). Formulas are evaluated in the browser.
- **Groups** (regions, countries, the world) come ready made from the server, which has one rule per key (`server/simlab/aggregate.py`): first every key is combined, then the formula is applied. Nothing is combined here.
- **Several seeds**: formulas are worked out for every seed by itself and the median comes last (`lib/combine.ts`, `outcomes` in `state/data.ts`, `combined` in `state/series.ts`), as on the server. For a single key its median is asked for, which is the same. Two runs with the
  same seeds are compared seed by seed.
- **Not set**: for the game that is 0. In a formula it counts so where another key of the formula has a value. A key without any value gives a message, not an empty map.
- **Courses** come from `/series`: the world log has every iteration, provinces are recorded less often, and a formula with both has the iterations of the provinces.
- **Map**: the province ids are a texture, the colours a table of 256 x n pixels. Recolouring only sends that table. The shader weighs
  4 x 4 ids with a B-spline, which gives smooth borders at any zoom. The id image is decoded by our own PNG reader, because a canvas may
  change colours. `bg_*.webp` and `relief.webp` are optional.
- **Looks** (`lib/looks.ts`, `state/looks.ts`): palette, direction, scale and ends of a map value are remembered in the browser, for the value and for the difference. The address shows them too. An address that came from outside wins over the memory; what this app wrote itself has a note on its entry of the history (`getNote` in `state/router.ts`), and there the memory wins.
- **Signal and noise**: `lib/signal.ts` applies the rule of `server/simlab/ensembles.py` to formulas. Change both together. Where one side has a single seed, `referenceFor` (`state/ensemble.ts`) chooses whose spread stands in: always the same one, never a run with
  changed numbers. Runs of different length are not judged. Every difference shows its verdict: `Mark` in tables, a dot in the panel of a place.
- **A version must be read before its script can be asked for** (`state/ready.ts`): `whenRead` has it read and asks again, `follow` shares one event stream per version. No view handles "not prepared" itself.
- **No run in place of another**: a run of the address that cannot be shown is `lostA` or `lostB` (`useSides`), and the page says so. Only without any run in the address the pinned or newest one stands in.
- **Checks** (`lib/checks.ts`, `ui/Checks.tsx`): `early` from the server means that the range belongs to a settled sim. It is shown grey, except beside a run of the same length that is inside the range.
- **Names of numbers** (`lib/number.ts`): a number of the script is called by the key or argument it belongs to, with its place, everywhere: Build, lists of changes, Compare. `movedBy` knows which knob moves it as well.
- **Fixes** are no change of the person: they are off in every save and download until he ticks them (`start` in `ui/Save.tsx`), and a run that has nothing else is called "version + fix".
- **When a run is over** (`state/finished.ts`) a message says so on every page. Failures stay until they were looked at.
- **No connection**: `net` in `state/store.ts`. A view whose code did not arrive loads the page again as soon as the server answers, because the browser remembers a failed import.
- **Nothing is stored** except small settings and the unfinished run in localStorage. Live progress uses event streams, not polling.

- **History** (`views/HistoryView`, `state/history`): the verdicts come from the server (`GET /runs/:id/history`). Every value is shown with source, range and
  confidence; what cannot be compared is grey and never scored. The mock's rows are invented and say so.
- **Save to src** (`ui/Save.tsx`, `lib/diff.ts`): in Check & export, in the tray of Build and in Compare. Only own work on a folder or branch of this machine (`savable` of a run, the ref of a draft)
  gets the save dialog, always back into that folder; for everything from GitHub, and for visitors, the same change is there to look at and download. Every choice asks for a new preview, so the diff on the screen is what will be written; the server refuses when a file changed since. Numbers of the draft that were saved into a folder leave the list of changes: a factor would be applied twice.
- **New maps** (`ui/MapWait.tsx`): the text about preparing a map appears when the server's events say that it draws one, not after a guess.
- **Help** (`ui/Wiki.tsx`, `lib/wiki.ts`, `lib/markdown.ts`): the "?" of every view opens its page inside the app. The pages of `wiki/` are built into it, with their pictures, so the build needs that folder beside `web/`. The address of the wiki on GitHub stands in `REPO` and nowhere else;
  `python tools/publish_wiki.py --check` and `test/words.test.ts` find links to pages that do not exist.
- **Parts a server may lack** (`/tokens`, `/history/*`): a 404 hides them. `features.tokens` or `features.history` = false in `/me` saves the question.
- **Waiting for a map** (`map/ready.ts`): everything that needs the map asks there first. A browser opens six connections to a server; if all of them wait for the same map, the message why does not arrive any more.
- **Movers** (`lib/movers.ts`): nothing is left out in silence. In percent, places that had almost nothing or nothing in A stand in lists of their own.
- **Filters** that find nothing are explained (`lib/nomatch.ts`): what else is called so, typing mistakes, tags of countries.
- **Only for me**: `visibility` of a run, a tick in Build and in Runs; the default comes with `/me`.

## Rules
- No requests to other hosts, no fonts or scripts from a CDN: the content security policy forbids them.
- Run A is blue, run B orange, everywhere, and nothing else is: a difference is purple (lower in B) to green (higher in B), the verdicts of history have colours of their own (`--h-...`). Somebody may choose others (`lib/scheme.ts`): take `--a`, `--b`, `--lower`, `--higher`, `--good`, `--bad` or `useTones`, `useDiffPalette`, `useLines` of `state/colours.ts`, never a fixed colour. If the chosen ones look like blue or orange, run A and B move. Brass marks what the user touched or chose.
- A palette is called safe for a colour blindness only where `lib/sight.ts` measures it; `test/colours.test.ts` has the distances.
- Colours of series follow `lib/palettes.ts`. There are eight, and lines that somebody could confuse never share a pattern. Run B is drawn thin and dotted. A good looks the same in every graph.
- Land without a value looks different from "no change", and noise is faded, not hidden. Text that is faded still has a contrast of 4.5.
- One scale per value, joined with the unit (`scaled` in `lib/format.ts`): 419.6 million, never "419.6K thousand".
- Local folders, local branches and publishing appear only when `/me` says `features.local_sources`. Visitors must not find a hint of them.
- Say "unknown" when something is unknown.

## Licences
Fonts: IBM Plex Sans Condensed, IBM Plex Mono and Alegreya, all SIL Open Font License 1.1. Libraries: React, TanStack Query and Virtual (MIT),
Lucide icons (ISC). The build writes all licence texts to `dist/licenses.txt`, reachable from the help dialog.
