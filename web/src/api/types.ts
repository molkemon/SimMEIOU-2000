import type { CodeDiff, RawCode, Told } from '../lib/code'
/** Types of docs/API.md, version 1 plus contract addition 1 (sources). */
export type Scope = 'province' | 'country' | 'world' | 'area' | 'region' | 'superregion' | 'continent' | 'trade_node'
export type GeoScope = Exclude<Scope, 'world'>

/** local: this browser talks to the server on its own machine. Only then local folders, local branches and publishing exist. */
export interface Me { name: string; admin: boolean; local: boolean; features: { local_sources: boolean; publish: boolean; git?: boolean; /** false: the server has no such part, so it is not asked. */ tokens?: boolean; history?: boolean; /** Changed numbers can be written into a MEIOU folder of this machine. */ save?: boolean; /** Saved games of this machine can be opened. */ saves?: boolean }; /** New runs of this person are only for himself unless he says something else. */ private_runs?: boolean; /** On the machine itself: where others open this server. */ public_address?: string }

export type SourceKind = 'folder' | 'local_branch' | 'remote_branch' | 'commit' | 'pr' | 'tag'
export interface Source {
  id: string; kind: SourceKind; label: string; repo: string; sha?: string; base_sha?: string; /** What it is compared with, when that is not simply the commit before, and how many commits lie between. */ base_label?: string; commits?: number | null; sim?: boolean; dirty?: boolean; snapshot?: string
  date: string; author: string; subject: string; url?: string
  pr?: { number: number; title: string; state: string; base: string; head: string }
  prepared: boolean; warnings: string[]
}
export interface Repo { id: string; label: string; kind: 'local' | 'remote'; url?: string }
export interface Folder { id: string; label: string; path?: string }
/** stale: the server could not fetch from GitHub, the list is the last known state. */
export interface SourceList { items: Source[]; repos: Repo[]; folders: Folder[]; stale?: { since?: string; error?: string } | boolean | null }
export interface PrepareEvent { phase: string; progress: number; error?: string; warning?: string }
/** A sim that somebody ran in the game and committed. run: its id as a run, state: how far it is, null = nobody has opened it yet. */
export interface GameSim { sha: string; date: string; author: string; subject: string; run: string; state: RunState | null }
/** A value of MEIOU's own log in two runs. */
export interface WorldItem { key: string; a: number | null; b: number | null; diff: number | null; rel: number | null; signal: 'unknown' | 'noise' | 'weak' | 'clear' }
export interface SourceDiff { files: (string | { file: string; added?: number; removed?: number })[]; /** from null: new, to null: gone. */ literals: { id: string; from: number | null; to: number | null; key?: string | null; file?: string; line?: number; def?: string; stmt?: string; of?: string }[]; /** All of them, also those a long list leaves out. */ counts?: { changed: number; new: number; gone: number }; script_changes: boolean }

export interface KnobGroup { id: string; label: string; description?: string }
export interface KnobEdit { sha: string; date: string; author: string; message?: string; from: number; to: number }
export interface Knob {
  id: string; label: string; group: string; description: string; unit?: string
  value: number; min: number; max: number; step: number; log?: boolean
  targets: string[]; impact?: number; edits: number; history: KnobEdit[]; affects: string[]; available?: boolean
  /** scale: value is a factor on all targets, not a number of the script. */
  mode?: 'set' | 'scale'; impact_reason?: string; note?: string
}
export interface Literal { id: string; file: string; line: number; col?: number; def: string; stmt: string; /** Where in the statement the number stands. */ at?: number | null; text?: string; value: number; /** The key or argument the number belongs to. */ key?: string | null; used_by: number; /** Class of people a call is about (SF, NM …). */ of?: string }
export interface Patch { id: string; title: string; description: string; default: boolean }

export interface KeyInfo { key: string; code?: string; scopes: string[]; group: string; label?: string; description?: string; unit?: string; /** How the provinces of a group combine; none: it has no value for a group. */ agg?: 'sum' | 'mean' | 'none'; /** Key a mean is weighted by. */ weight?: string; /** Provinces count only where this key is at least 1. */ only?: string }
export interface Province {
  id: number; name: string; area: string; region: string; superregion: string; continent: string; trade_node: string
  terrain: string; owner: string; culture: string; religion: string; sea: boolean; wasteland: boolean; lake?: boolean
  x: number | null; y: number | null; lat: number | null; lon: number | null; km2: number; px?: number; bbox?: [number, number, number, number] | null
  climate?: string; winter?: string | null; capital?: string
}
export interface Label { x: number; y: number; angle: number; w: number; h: number }
export interface Country { tag: string; name: string; color: string; capital: number; provinces?: number; km2?: number; label?: Label }
export interface Group { name: string; color?: string; sea?: boolean; km2?: number; label?: Label; group?: string; members?: number[] }
/** server/STATIC.md. groups.industry (id -> name) is optional: MEIOU names its industries only in script comments. */
export interface StaticData { provinces: Province[]; countries: Country[]; groups: Record<string, Record<string, Group>> }

export interface Override { target: string; op: 'set' | 'scale'; value: number }
export interface RunSpec {
  name: string; ref: string; iters: number; seed: number; /** Seed of the rulers the game rolls at the start; 0 or missing: the fixed set. */ rulers?: number; /** More than one seed makes an ensemble: a number of seeds, or the seeds themselves. */ seeds?: number | number[]; /** null: those that are on by default in its version */ patches: string[] | null; overrides: Override[]
  base_run?: string; notes?: string; visibility?: 'local' | 'shared' | 'private'; /** Id of a climate scenario, left out for the script as it stands. */ climate?: string; record?: { province_every: number; keys?: string[]; /** Kept beside the usual ones. */ also?: string[] }; finalise: boolean
}
/** Who owned what in a saved game. history: [province, day or null when it is not known, value], the oldest first. */
export interface Politics {
  date: string; day: number; player: string; country: string; provinces: Record<string, [owner: string, culture: string, religion: string, controller: string]>
  countries: Record<string, { name?: string; color?: string; overlord?: string }>; history: Record<'owner' | 'culture' | 'religion', [number, number | null, string][]>
}
/** A saved game on this machine. run: it was opened before. */
export interface SaveFile { path: string; name: string; /** Which installed game it belongs to. */ install: string; folder: string; bytes: number; time: string; auto: boolean; date?: string; country?: string; meiou?: boolean; error?: string; run?: string | null }
export type RunState = 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
export interface Run extends RunSpec {
  id: string; author: string; created: string; state: RunState; iter: number
  started?: string | null; finished?: string | null; seconds?: number | null; error?: string | null
  pinned: boolean; tags: string[]; summary: Record<string, number>; sha?: string; sweep_id?: string | null; phase?: string | null
  /** The source as it was when the run was queued. */
  source?: Source; moved?: boolean | string | null
  /** Name and version of the program that computed it. */
  engine?: string | null
  /** Made in the game itself, not here: only the end state is known. */
  ingame?: boolean
  /** A saved game: its date, the player's country and the file. */
  save?: { date: string; player: string; country: string; file: string }
  /** On the machine itself: own work on a folder or branch of this machine, so its numbers can go back into src. */
  savable?: boolean
  /** The entry stands for several runs that differ only in the seed. */
  ensemble?: boolean; ensemble_id?: string; members?: { total: number; queued?: number; running?: number; done?: number; failed?: number; cancelled?: number }
  /** local: made from a local source, only visible on this machine until published. private: only for its author and the person at the server. Missing: how somebody else set it is not told. */
  visibility?: 'local' | 'shared' | 'private'
}
export type RunPatch = Partial<Pick<Run, 'name' | 'notes' | 'pinned' | 'tags' | 'visibility'>>
export interface RunProgress { iter: number; iters: number; phase?: string; eta_s?: number; sample?: Record<string, number> }
export interface RunListener { progress?: (p: RunProgress) => void; state?: (s: RunState) => void; log?: (line: string) => void }
/** keys: what the final state holds. series: what was recorded on the way, with its iterations. ids: row order of the tables. */
export interface RunIndex {
  iters: number[]; keys: { province?: string[]; country?: string[]; world?: string[] }; final?: boolean
  series?: Partial<Record<'province' | 'country' | 'world', { iters: number[]; keys: string[] }>>; ids?: { province?: number[]; country?: (string | number)[] }
}
export interface SeriesResult { iters: number[]; series: { key: string; id: string | number | null; values: (number | null)[]; /** The single seeds, when they were asked for. */ seeds?: (number | null)[][] }[] }
/** cols: one per key, or with several seeds one per key for the first seed, then for the second ... names: ids of the rows of groups and countries. */
export interface TableResult { ids: Int32Array; keys: string[]; cols: Float32Array[]; names?: string[] }
export interface GraphInfo { id: string; title: string; page?: string | number; doc?: string; group?: string; unit?: string; what?: string; look?: string }
export interface Graph { title: string; unit?: string; scale?: 'linear' | 'log'; format?: string; x: number[]; series: { name: string; color?: string; values: (number | null)[]; style?: string; low?: (number | null)[]; high?: (number | null)[] }[] }
export interface Check { id: string; label: string; group?: string; unit?: string; why?: string; status: 'ok' | 'warn' | 'bad' | 'na'; value: unknown; expected?: unknown; detail?: string; /** Too early to judge: a short run that still moves. */ early?: boolean; log?: string[]; where?: { key: string; filter: string } }
export interface Sweep { id: string; knob: string; values: number[]; runs: Run[] }
export interface SweepRaw { sweep_id: string; knob: string; values: number[]; runs: Run[] }
export type EtaQuality = 'measured' | 'estimated' | 'unknown'
/** A place in the queue. Private sims of the host come without id, name, author and source. */
export interface Job {
  run_id?: string | null; name?: string | null; author?: string | null; mine: boolean; private?: boolean; phase?: string | null; source_label?: string | null
  /** Missing for a private sim. */ iters?: number; iter?: number; pos?: number | null; state: RunState
  eta_start_s?: number | null; eta_done_s?: number | null; eta_quality: EtaQuality; sweep_id?: string | null; ensemble_id?: string | null; seed?: number
}
export interface Queue {
  slots: number; running: Job[]; waiting: Job[]; paused?: boolean
  totals: { running: number; waiting: number; eta_all_done_s?: number | null }
  you: { running: number; waiting: number; next_start_s?: number | null; /** Computing time of the last 24 hours, null for the person at the machine. */ allowance?: Allowance | null }
}
export interface Allowance { core_hours: number; used: number; left: number; state: 'free' | 'others first' | 'used up' }
export interface Estimate { eta_start_s: number | null; eta_done_s: number | null; eta_quality: EtaQuality }
export interface Status { engine: string; /** The numbers are made up. */ mock?: boolean; cores: number; version: string; /** Id of the source a new run starts from. */ base_ref?: string }

/** direct: the numbers themselves, relative: only relations between places or goods, context: shown but never scored. */
export type Comparable = 'direct' | 'relative' | 'context'
export interface HistoryMetric { id: string; label: string; unit?: string; description?: string; comparability: Comparable; expr?: string; group?: string; n?: number }
export interface HistorySource { id: string; title: string; authors?: string; year?: number | string; url?: string; note?: string; licence?: string }
export type Confidence = 'A' | 'B' | 'C' | 'D'
/** One statement of one source about one place and time (docs/API.md, addition 7). */
export interface Observation {
  id: string; metric: string; place_type: 'province' | 'group' | 'area' | 'region' | 'country' | 'world'; place: string | number; place_label: string; year: number; year_to?: number | null
  low: number | null; best: number | null; high: number | null; unit?: string; source: string; locator?: string; method?: string; confidence: Confidence; basis?: string; note?: string
}
/** A place of the collection on the map of a version, with the names people know. */
export interface HistoryPlace { id: string; label: string; names?: string[]; kind?: string; provinces: number[] }
export type Verdict = 'inside' | 'near' | 'low' | 'high' | 'not_comparable'
/** low and high say how the sim stands against the source: below or above its range. */
export interface HistoryRow extends Observation { sim: number | null; ratio: number | null; verdict: Verdict; weight?: number; reason?: string }
export interface HistorySummary { metric: string; region?: string | null; label?: string; observations: number; compared: number; places?: number; coverage?: number | null; /** The same without what rests only on confidence D. */ coverage_solid?: number | null; median_ratio?: number | null; inside?: number; near?: number; low?: number; high?: number }
export interface HistoryResult { rows: HistoryRow[]; summary: HistorySummary[] }
/** A climate the sim can be run with: shifts of the climate numbers of the provinces, by region. */
export interface ClimateScenario { id: string; label: string; period?: string; description?: string; default?: boolean; regions?: { region: string; label?: string; temp?: number; temp_low?: number; temp_high?: number; rain?: number; source?: string; confidence?: Confidence }[]; sources?: string[] }
export interface Token { id: string; name: string; scopes: ('read' | 'run')[]; created: string; last_used?: string | null; expires?: string | null }
export interface SeedPreset { seed: number; sha: string; date: string; iters: number }
export interface Detected { path: string; label: string; kind: 'folder' | 'repo'; detail?: string; registered?: boolean; /** Suggested by the setup page: false below Downloads. */ ticked?: boolean }
export interface DirList { path: string; parent: string | null; dirs: { name: string; path: string; meiou?: boolean; eu4?: boolean }[] }
/** First start of a home install (local listener only). */
export interface Setup { done: boolean; private_runs?: boolean; eu4: { path: string; ok: boolean; detail?: string } | null; eu4_candidates: string[]; git?: { ok: boolean; detail?: string; help?: string } }

export class ApiError extends Error {
  status: number; hint?: string; code?: string
  constructor(message: string, status = 0, hint?: string, code?: string) { super(message); this.status = status; this.hint = hint; this.code = code }
}

/** What changed numbers do to the script files. what = a run, or the run that is being built. */
export interface Wanted { run?: string; draft?: RunSpec; patches?: string[]; climate?: boolean; choices?: Record<string, string> }
export interface ChangedNumber { id: string | null; line: number; col: number; from: string; to: string; by: string; label: string; note?: string }
export interface ChangedFile { path: string; numbers: number; lines: number; diff: string; literals: ChangedNumber[]; cut?: string; generated?: { by: string; source: string }; summary?: { key: string; numbers: number; lowest: number; mean: number; highest: number }[] }
export type ConflictKind = 'value' | 'moved' | 'missing' | 'constant_differs' | 'constant_partial' | 'constant_values' | 'generated'
export interface Conflict { id: string; kind: ConflictKind; text: string; options: { id: string; label: string }[]; choice: string | null; file?: string; line?: number; stmt?: string; name?: string }
export interface Changes { files: ChangedFile[]; numbers: number; already: number; open: number; conflicts: Conflict[]; warnings: string[]; parts: { patches: { id: string; title: string; on: boolean }[]; climate: { id: string; on: boolean } | null } }
export interface SaveTarget { id: string; label: string; path: string; branch?: string | null; sha?: string | null; dirty?: boolean | null }
export interface SavePreview extends Changes { token: string; folder: SaveTarget; differs: { total: number; files: string[] } }
/** The start state of a run, before (token) and after (id, seed) it is written into the folder of the run. */
export interface StartState { token?: string; id?: string | null; seed?: number; folder: SaveTarget; files: string[]; warnings?: string[]; next?: string[]; summary?: string }
export interface SaveRecord { /** A start state, not numbers. */ start?: boolean; id: string; folder: string; run?: string | null; name?: string | null; state: string; numbers: number; created: string; files: { path: string; numbers: number }[]; can_undo: boolean }
export interface Saved { id: string | null; folder: SaveTarget; files: { path: string; numbers: number; lines: number }[]; numbers: number; summary: string; warnings: string[]; next: string[]; simulate: RunSpec }

/** Everything the interface needs from a backend. http.ts talks to the server, mock/ plays it in the browser. */
export interface Api {
  me(): Promise<Me>
  /** open: a name alone is enough */
  door(): Promise<{ open: boolean }>
  login(name: string, code: string): Promise<Me>
  logout(): Promise<void>
  status(): Promise<Status>
  queue(): Promise<Queue>
  /** link: whether the server can be reached. */
  queueEvents(on: (q: Queue) => void, link?: (up: boolean) => void): () => void
  /** What queueing this many runs of this length now would mean. */
  estimate(iters: number, runs: number): Promise<Estimate>
  /** New place of a waiting job among one's own, counted from 0. front: before everybody (admins). */
  moveJob(runId: string, to: number | 'first' | 'last' | 'front'): Promise<void>
  pauseQueue(paused: boolean): Promise<void>
  sources(q?: string, kind?: string): Promise<SourceList>
  resolveSource(input: string): Promise<Source>
  /** One source with its base. Unlike resolveSource it leaves no trace in the list of recent ones. */
  lookSource(id: string): Promise<Source>
  prepareSource(id: string): Promise<Source | void>
  sourceEvents(id: string, on: (e: PrepareEvent) => void, end: () => void): () => void
  refreshSources(repo?: string): Promise<void>
  setup(): Promise<Setup | null>
  saveSetup(s: { eu4?: string; private_runs?: boolean; /** The proposed folders were looked at. */ seen?: boolean }): Promise<Setup>
  detectFolders(): Promise<Detected[]>
  listDir(path: string): Promise<DirList>
  addRepo(path: string, label: string): Promise<Repo>
  removeRepo(id: string): Promise<void>
  addFolder(path: string, label: string): Promise<Folder>
  removeFolder(id: string): Promise<void>
  sourceDiff(id: string, against: string): Promise<SourceDiff>
  /** From the other version to this one, for `git apply`. */
  sourcePatch(id: string, against: string): Promise<Blob>
  /** The log of two runs side by side, at their end or at an iteration. */
  compareWorld(a: string, b: string, iter?: number | null): Promise<WorldItem[]>
  knobs(ref: string): Promise<{ groups: KnobGroup[]; knobs: Knob[] }>
  patches(ref: string): Promise<Patch[]>
  literals(ref: string, q: { q?: string; file?: string; def?: string; limit: number; offset: number }): Promise<{ total: number; items: Literal[] }>
  /** Single numbers by their id. */
  literalsById(ref: string, ids: string[]): Promise<Literal[]>
  source(ref: string, file: string, from: number, to: number): Promise<{ lines: string[]; from: number }>
  keys(ref: string): Promise<KeyInfo[]>
  /** Keys, functions, classes and their relations of a version. The first time takes about ten seconds. */
  code(ref: string): Promise<RawCode>
  /** One function in sentences and formulas; args: those of one of its calls. */
  /** What `ref` does differently from `against`, function by function in words. */
  codeDiff(ref: string, against: string, /** Also what the other one got since both were one. */ tip?: boolean): Promise<CodeDiff>
  explain(ref: string, name: string, kind?: string, args?: Record<string, string>): Promise<Told>
  staticData(ref: string): Promise<StaticData>
  /** provinces.png, relief.webp, rivers.json (server/STATIC.md). Only provinces.png is required. */
  mapUrl(ref: string, file: string): string
  runs(): Promise<Run[]>
  run(id: string): Promise<Run>
  /** The single runs of an ensemble, one per seed. */
  members(id: string): Promise<Run[]>
  /** The ensemble that says how large plain dice noise is, if one was chosen. */
  baseline(): Promise<Run | null>
  gameSaves(): Promise<{ items: SaveFile[]; /** The default one first. */ installs: { name: string; path: string }[]; open: Run[] }>
  openSave(w: { path: string } | { newest: 'auto' | 'any' }): Promise<Run>
  uploadSave(f: File): Promise<Run>
  politics(id: string): Promise<Politics>
  gameSims(): Promise<GameSim[]>
  /** Has the server read a sim of the game. The run is there at once, its values follow after some seconds. */
  openSim(sha: string): Promise<Run>
  setBaseline(id: string | null): Promise<void>
  historyMetrics(): Promise<HistoryMetric[]>
  historySources(): Promise<HistorySource[]>
  historyPlaces(ref: string): Promise<HistoryPlace[]>
  observations(q: { metric?: string; place?: string | number; from?: number; to?: number }): Promise<Observation[]>
  runHistory(id: string, q?: { metric?: string; scope?: string }): Promise<HistoryResult>
  /** Empty when this server or source has none. */
  climates(ref: string): Promise<ClimateScenario[]>
  /** null: this server has no tokens. */
  tokens(): Promise<Token[] | null>
  createToken(t: { name: string; scopes: Token['scopes']; expires_days?: number | null }): Promise<Token & { token: string }>
  revokeToken(id: string): Promise<void>
  /** The dice of sims that MEIOU committed. */
  seeds(): Promise<SeedPreset[]>
  createRun(spec: RunSpec): Promise<Run>
  patchRun(id: string, patch: RunPatch): Promise<Run>
  deleteRun(id: string): Promise<void>
  cancelRun(id: string): Promise<void>
  runEvents(id: string, on: RunListener): () => void
  runIndex(id: string): Promise<RunIndex>
  /** owner: the provinces of each country at the start, combined; everything: all provinces. seeds: every seed as well. */
  series(id: string, scope: Scope | 'owner' | 'everything', ids: (string | number)[], keys: string[], seeds?: boolean): Promise<SeriesResult>
  table(id: string, scope: GeoScope | 'owner' | 'everything', keys: string[], iter?: number, how?: { agg?: 'sum' | 'mean' | 'plain' | 'median' | 'max' | null; seeds?: boolean; land?: string }): Promise<TableResult>
  graphs(id: string): Promise<GraphInfo[]>
  /** band: with the spread of the single runs, for an ensemble. */
  graph(id: string, gid: string, band?: boolean): Promise<Graph>
  checks(id: string): Promise<Check[]>
  /** The changed numbers in the script files, for everybody. */
  changes(w: Wanted): Promise<Changes>
  changesFile(w: Wanted, as: 'patch' | 'files'): Promise<Blob>
  /** On the machine itself: earlier saves, what a save into the folder of the numbers would do, the save, and back. */
  saves(): Promise<{ saves: SaveRecord[] }>
  savePreview(w: Wanted): Promise<SavePreview>
  save(token: string): Promise<Saved>
  undoSave(id: string): Promise<SaveRecord>
  /** What the start state of a run would replace in its MEIOU folder, or with a token: replace it. */
  startState(w: { run: string } | { token: string }): Promise<StartState>
  exportUrl(id: string, what: 'popinit' | 'patch' | 'csv' | 'files', query?: Record<string, string>): string
  createSweep(base: RunSpec, knob: string, values: number[]): Promise<{ sweep_id: string; runs: Run[] }>
  sweep(id: string): Promise<Sweep>
}
