/**
 * A backend in the browser: real map, names, keys, end values and script from .mock (npm run mock:data), an invented
 * course of the iterations and invented reactions to knobs. ?mock=local plays a user on the machine itself (folders,
 * branches, publishing), ?mock=public a visitor, ?mock=setup a first start, ?mock=nogame one without game and git, ?mock=login the login screen, ?mock=open the one where a name is enough,
 * ?mock=stale a server that cannot reach GitHub.
 */
import { CLIMATES, demo, judge, METRICS as HISTORY, SOURCES as HISTORY_SOURCES } from './history'
import { GOODS } from '../../lib/keys'
import { hash } from '../../lib/palettes'
import { type Api, ApiError, type Check, type DirList, type Folder, type Graph, type KeyInfo, type Knob, type KnobGroup, type Literal, type Job, type Me, type Queue, type Repo, type Run, type RunListener, type RunSpec, type SeriesResult, type Setup, type Source, type StaticData, type Sweep, type TableResult, type Token } from '../types'
import { mockSave } from './save'

/** Only the mock guesses which keys do not add up: the server has a rule for each (server/simlab/aggregate.py). */
const isIntensive = (key: string) => /(Prc|Price|Ratio|Perc|Pct|Loy|Fill|Rate|PC$|PP$|Soph|Soil|Heat|Rain|Temp|Rugged|Effic|Freedom|Pow$|Inundation|Forest|Growth|Factor|Modi_|^Rights|^Privilege|React|Autonomy|Reach|Multi|Speed|Share)/.test(key)
const cache = new Map<string, Promise<unknown>>()
const text = (r: Response) => (r.headers.get('content-type') ?? '').includes('text/html')
/** Without the files of "npm run mock:data" (a fresh clone) everything comes from a small made-up world. */
const real: Promise<boolean> = fetch('/mock-data/status').then(r => r.json()).then(j => !!j.real, () => false)
function load<T>(file: string): Promise<T> {
  let p = cache.get(file)
  if (!p) cache.set(file, (p = (async () => {
    if (await real) { const r = await fetch(`/mock-data/${file}`); if (r.ok && !text(r)) return file.endsWith('.json') ? r.json() : r.arrayBuffer() }
    const x = (await real) ? undefined : await (await import('./synthetic')).synthetic(file)
    if (x === undefined) throw new ApiError(`The mock has no ${file}`, 404)
    return x
  })()))
  return p as Promise<T>
}
const wait = (ms: number) => new Promise(r => setTimeout(r, ms))
const h01 = (s: string) => hash(s) / 4294967296
const clone = <T>(x: T): T => JSON.parse(JSON.stringify(x))
const seen = (r: Run): Run => ({ ...clone(r), ...(r.visibility && { savable: /^(folder|local):/.test(r.ref) && r.author === 'Owner' }) })

const PATCHES = [
  { id: 'growing-period', title: 'Growing period outside the season counts as 0', description: 'Prod_GrowingPeriodHelper gives 0.75 where the crop cannot grow at all. The patch gives 0.', default: true },
  { id: 'tap-water', title: 'Even start of the stockpiles', description: 'Every sector starts with one year of its own output in store.', default: false },
]
const SRC_A = 'remote_branch:origin/v3.0-dev', SRC_B = 'remote_branch:origin/v3.0-ProjectionFix'

interface Model { factor(key: string, p: number): number; tau: number; seed: number }
/** A steady "dice" value of about unit variance from three numbers. */
function dice(a: number, b: number, c: number): number {
  let t = 0
  for (let i = 1; i <= 4; i++) { let h = Math.imul(a ^ (i * 0x9e3779b9), 0x85ebca6b) ^ Math.imul(b ^ (h0(c) + i), 0xc2b2ae35); h = Math.imul(h ^ (h >>> 15), 0x2c1b3c6d); h ^= h >>> 13; t += (h >>> 0) / 4294967296 - 0.5 }
  return t * 1.7
}
const h0 = (x: number) => Math.imul(x + 0x7f4a7c15, 0x9e3779b1) >>> 0

export async function createMock(mode: string): Promise<Api> {
  const isReal = await real, mapBlob = isReal ? '' : await load<string>('map/provinces.png')
  const local = mode !== 'public' && mode !== 'login' && mode !== 'open'
  const KEY = `simmeiou-mock2-${local ? 'local' : 'public'}`
  let me: Me | null = mode === 'login' || mode === 'open' ? null : { name: local ? 'Owner' : 'Guest', admin: local, local, features: { local_sources: local, publish: local, ...(local && { save: true }) } }
  let privateRuns = false
  let setupDone = mode !== 'setup' && mode !== 'nogame', gitChecked = 0
  const folders: Folder[] = local ? [{ id: 'folder:work', label: 'Working copy', path: '/work/MEIOUandTaxes/MEIOUandTaxes1/src' }] : []
  const repos: Repo[] = [{ id: 'origin', label: 'MEIOU-and-Taxes/MEIOUandTaxes', kind: 'remote', url: 'https://github.com/MEIOU-and-Taxes/MEIOUandTaxes' }, ...(local ? [{ id: 'repo:1', label: 'MEIOUandTaxes', kind: 'local' as const, url: '/work/MEIOUandTaxes' }] : [])]
  const listeners = new Map<string, Set<RunListener>>()
  const extra: Source[] = []
  const sweeps = new Map<string, Sweep>()

  const t0 = Date.now()
  const at = (h: number) => new Date(t0 - h * 3600e3).toISOString()
  const base = (o: Partial<Run> & Pick<Run, 'id' | 'name' | 'ref'>): Run => ({
    iters: 350, seed: 1, patches: ['growing-period'], overrides: [], finalise: true, author: 'Ada', created: at(30), state: 'done', iter: 350, started: at(30), finished: at(29.95), seconds: 171, error: null, pinned: false, tags: [], summary: {}, sha: '4fb3367871b8da19312ba161fe466c7b94bbefd5', visibility: 'shared', ...o,
  })
  const seedRuns = (): Run[] => [
    base({ id: 'r-0108', name: 'Projection fix', ref: SRC_B, created: at(3), pinned: true, tags: ['baseline'], notes: 'First full run on the corrected land sizes.' }),
    base({ id: 'r-0107', name: 'v3.0-dev as it is', ref: SRC_A, created: at(4), pinned: true, tags: ['baseline'], patches: [], sha: '0e3c3aa4d1b8da19312ba161fe466c7b94bbefd5', author: 'Bela' }),
    base({ id: 'r-0111', name: 'v3.0-dev, 4 seeds', ref: SRC_A, created: at(2), tags: ['baseline'], patches: [], seeds: [1, 2, 3, 4], author: 'Bela', seconds: 402 }),
    base({ id: 'r-0110', name: 'Projection fix, 4 seeds', ref: SRC_B, created: at(2.2), tags: ['baseline'], seeds: [1, 2, 3, 4], seconds: 396 }),
    base({ id: 'r-0106', name: 'Food demand 10 % lower', ref: SRC_B, created: at(20), tags: ['food'], overrides: [{ target: '@0', op: 'scale', value: 0.9 }, { target: '@1', op: 'scale', value: 1.25 }], author: 'Edda' }),
    base({ id: 'r-0105', name: 'Too much money', ref: SRC_B, created: at(26), state: 'failed', iter: 212, seconds: 103, error: 'Overflow in TN_SectorSpend1 of province 1816 at iteration 212: value above 2,147,483.647', overrides: [{ target: '@2', op: 'scale', value: 8 }] }),
    ...(local ? [base({ id: 'r-0109', name: 'Working copy, wages up', ref: 'folder:work', created: at(1), visibility: 'local' as const, author: 'Owner', overrides: [{ target: '@3', op: 'scale', value: 1.4 }], sha: undefined })] : []),
  ]
  let runs: Run[]
  try { runs = JSON.parse(localStorage.getItem(KEY) ?? 'null') ?? seedRuns() } catch { runs = seedRuns() }
  for (const r of runs) if (r.state === 'running' || r.state === 'queued') r.state = 'cancelled'
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(runs)) } catch { /* private window */ } }
  const seedList = (r: Run) => (Array.isArray(r.seeds) ? r.seeds : Array.from({ length: r.seeds ?? 1 }, (_, i) => r.seed + i))
  /** Single runs of an ensemble are called <id>.<n>. */
  const parts = (r: Run): Run[] => seedList(r).map((seed, i) => ({ ...r, id: `${r.id}.${i + 1}`, seed, seeds: [seed], ensemble_id: r.id, name: `${r.name}, seed ${seed}`, state: r.state === 'running' && r.iter > 0 ? 'done' : r.state }))
  const find = (id: string): Run => { const [head, n] = id.split('.'), e = runs.find(x => x.id === head), r = e && n ? parts(e)[+n - 1] : e; if (!r) throw new ApiError('This run does not exist (any more)', 404); return r }

  const statics = () => load<StaticData>('static.json')
  const knobData = () => load<{ groups: KnobGroup[]; knobs: Knob[] }>('knobs.json')
  const lits = () => load<Literal[]>('literals.json')

  const models = new Map<string, Promise<Model>>()
  function model(r: Run): Promise<Model> {
    let m = models.get(r.id)
    if (m) return m
    m = (async () => {
      const [{ provinces }, { knobs }, all] = await Promise.all([statics(), knobData(), lits()])
      const max = Math.max(...provinces.map(p => p.id)), X = new Float32Array(max + 1), Y = new Float32Array(max + 1), L = new Float32Array(max + 1)
      for (const p of provinces) { X[p.id] = p.x ?? 0; Y[p.id] = p.y ?? 0; L[p.id] = Math.cos(((p.lat ?? 0) * Math.PI) / 180) }
      const val = new Map<string, number>(); for (const k of knobs) val.set(k.id, k.value); for (const l of all) val.set(l.id, l.value)
      const eff = r.overrides.map(o => {
        const t = o.target[0] === '@' ? knobs[+o.target.slice(1)].id : o.target, v = val.get(t) ?? 1
        return { t, ln: Math.max(-3, Math.min(3, Math.log(Math.abs(o.op === 'scale' ? o.value : o.value / (v || 1)) || 0.01))) }
      })
      const fixed = r.ref !== SRC_A
      const memo = new Map<string, Float32Array>()
      const field = (key: string) => {
        let f = memo.get(key)
        if (f) return f
        f = new Float32Array(max + 1)
        const still = /^(ID_|Coord_|Rights|Privilege|S_ID|Land_(?!Crop))/.test(key), size = /^Land_(P?Size|PRad|Usuable)/.test(key)
        for (const e of still ? [] : eff) {
          const s = `${e.t}|${key.replace(/\d+$/, '')}`, a = (h01(s) - 0.42) * 0.9, u = h01(`${s}u`) * 6.3, w = h01(`${s}w`) * 6.3
          for (let p = 0; p <= max; p++) f[p] += e.ln * a * (0.75 + 0.55 * Math.sin(X[p] / 330 + u) * Math.cos(Y[p] / 210 + w))
        }
        if (!fixed && (size || !still)) { const a = size ? 1 : isIntensive(key) ? (h01(key) - 0.5) * 0.3 : 0.25 + 0.4 * h01(key); for (let p = 0; p <= max; p++) f[p] += a * (0.62 - L[p]) * (size ? 1 : 0.6 + 0.6 * Math.sin(X[p] / 260 + a * 9)) }
        if (!still && !/^Prod_S\d+$/.test(key)) { const kh = hash(key), own = hash(r.ref + JSON.stringify(r.overrides)), all = 0.004 * dice(r.seed, kh, 1) + 0.002 * dice(r.seed, kh ^ own, 2); for (let p = 0; p <= max; p++) f[p] += all + 0.034 * dice(r.seed, kh, p) + 0.018 * dice(r.seed, kh ^ own, p) }
        memo.set(key, f)
        return f
      }
      return { factor: (k, p) => Math.exp(field(k)[p]), tau: 28 + 20 * h01(r.id.split('.')[0]), seed: r.seed }
    })()
    models.set(r.id, m)
    return m
  }
  const STILL = /^(ID_|Coord_|Rights|Privilege|S_ID|Land_|Infra_\w+Goal|km2)/
  /** Course of an iteration: a damped swing towards the end value. */
  const course = (key: string, zone: number, it: number, m: Model) => {
    if (STILL.test(key)) return 1
    const a = (h01(key) - 0.45) * 0.9, f = h01(`${key}f`) * 6.3
    return 1 + a * Math.exp(-it / m.tau) * Math.cos(it / 17 + f + zone * 0.5) + 0.0035 * Math.sin(it * 1.7 + zone * 2.1 + m.seed) * Math.exp(-it / 400)
  }
  const zones = statics().then(s => { const z = new Uint8Array(6000); for (const p of s.provinces) z[p.id] = hash(p.region ?? '') % 11; return z }).catch(() => new Uint8Array(6000))
  const raw = (scope: string, key: string) => load<ArrayBuffer>(`${scope === 'country' ? 'ckeys' : 'keys'}/${key}.f32`).then(b => new Float32Array(b))
  const itersOf = (r: Run) => { const n = r.state === 'done' ? r.iters : r.iter, step = r.record?.province_every ?? 10, out: number[] = []; for (let i = 0; i < n; i += step) out.push(i); out.push(n); return out }

  type How = NonNullable<Parameters<Api['table']>[4]>
  async function table(id: string, scope: string, keys: string[], iter?: number, how: How = {}): Promise<TableResult> {
    const r = runs.some(x => x.id === id.split('.')[0]) ? find(id) : runs[0]
    if (seedList(r).length > 1) {
      const t = await Promise.all(parts(r).map(p => table(p.id, scope, keys, iter, how)))
      if (how.seeds) return { ...t[0], cols: t.flatMap(x => x.cols) }
      return { ...t[0], cols: t[0].cols.map((c, k) => c.map((_, i) => { const v = t.map(x => x.cols[k][i]).sort((a, b) => a - b), h = (v.length - 1) / 2; return (v[Math.floor(h)] + v[Math.ceil(h)]) / 2 })) }
    }
    const it = Math.min(iter ?? r.iter, r.iter), [m, z, s] = await Promise.all([model(r), zones, statics()])
    const rows = scope === 'country' ? s.countries.map((_, i) => i) : s.provinces.filter(p => !p.sea && !p.lake && !p.wasteland).map(p => p.id)
    const cols = await Promise.all(keys.map(async k => {
      let a: Float32Array
      try { a = await raw(scope, k) } catch { throw new ApiError(`Unknown key ${k}`, 400) }
      return Float32Array.from(rows, p => (scope === 'country' ? a[p] * course(k, p % 11, it, m) : a[p] * m.factor(k, p) * course(k, z[p], it, m)))
    }))
    if (scope === 'country') return { ids: Int32Array.from(rows), keys, cols, names: s.countries.map(c => c.tag) }
    if (scope === 'province') return { ids: Int32Array.from(rows), keys, cols }
    // groups of provinces
    const of = new Map(s.provinces.map(p => [p.id, scope === 'everything' ? 'world' : scope === 'owner' ? p.owner : (p as unknown as Record<string, string>)[scope]])), names = [...new Set(rows.map(p => of.get(p)).filter((x): x is string => !!x))], at = new Map(names.map((n, i) => [n, i])), people = await raw('province', 'Class_Total')
    return { ids: Int32Array.from(names, (_, i) => i), keys, names, cols: cols.map((c, k) => {
      const l = names.map(() => [] as [number, number][]), as = how.agg ?? (isIntensive(keys[k]) ? 'mean' : 'sum')
      rows.forEach((p, i) => { const g = at.get(of.get(p) ?? ''); if (g != null && c[i] === c[i]) l[g].push([c[i], as === 'mean' ? people[p] || 0 : 1]) })
      return Float32Array.from(l, v => { if (!v.length) return NaN; if (as === 'max') return Math.max(...v.map(x => x[0])); if (as === 'median') { const o = v.map(x => x[0]).sort((a, b) => a - b); return (o[(o.length - 1) >> 1] + o[o.length >> 1]) / 2 } const t = v.reduce((a, x) => a + x[0] * x[1], 0); return as === 'sum' ? t : t / v.reduce((a, x) => a + x[1], 0) })
    }) }
  }
  async function world(r: Run, key: string, its: number[], ids: number[]) {
    const [m, z, a] = await Promise.all([model(r), zones, raw('province', key)]), w = isIntensive(key) ? await raw('province', 'Class_Total') : null
    const sums = new Float64Array(11); let W = 0
    for (const p of ids) { if (!a[p]) continue; const k = w ? w[p] : 1; sums[z[p]] += a[p] * m.factor(key, p) * k; W += k }
    return its.map(i => { let t = 0; for (let q = 0; q < 11; q++) t += sums[q] * course(key, q, i, m); return Math.round((w ? t / (W || 1) : t) * 1000) / 1000 })
  }

  // two slots, shared with somebody else's jobs that crawl along
  const SLOTS = 2, SPEED = 45, turns = (r: Run) => r.iters * seedList(r).length, others: { name: string; author: string; iters: number; iter: number; priv: boolean }[] = [
    { name: 'Wages of burghers 0.8', author: 'Edda', iters: 350, iter: 118, priv: false }, { name: 'Wages of burghers 1.2', author: 'Edda', iters: 350, iter: 0, priv: false }, ...(local ? [] : [{ name: '', author: '', iters: 350, iter: 0, priv: true }]),
  ]
  setInterval(() => { const o = others[0]; if (!o) return; o.iter += 3; if (o.iter >= o.iters) others.shift() }, 1000)
  const order: string[] = []
  const waitingMine = () => runs.filter(r => r.state === 'queued').reverse().sort((a, b) => (order.indexOf(a.id) + 1 || 1e6) - (order.indexOf(b.id) + 1 || 1e6))
  const tokens: Token[] = [{ id: 't0', name: 'tuning script', scopes: ['read', 'run'], created: at(200), last_used: at(5), expires: null }]
  let paused = false, base0: string | null = null
  function queueNow(): Queue {
    const job = (r: Run, start: number, pos?: number): Job => ({ run_id: r.id, name: r.name, author: r.author, mine: true, source_label: r.ref.replace(/^\w+:(origin\/)?/, ''), iters: r.iters, iter: r.iter, state: r.state, pos, eta_start_s: start, eta_done_s: start + ((r.iters - r.iter) * seedList(r).length) / SPEED, eta_quality: r.state === 'running' ? 'measured' : 'estimated', sweep_id: r.sweep_id })
    const mine = runs.filter(r => r.state === 'running'), other = (o: (typeof others)[number], i: number): Job => ({ ...(o.priv ? {} : { name: o.name, author: o.author, source_label: 'v3.0-dev', run_id: null }), mine: false, iters: o.iters, iter: o.iter, state: i ? 'queued' : 'running', eta_start_s: i ? 80 * i : 0, eta_done_s: i ? null : (o.iters - o.iter) / 3, eta_quality: i ? 'unknown' : 'measured' })
    let t = mine.length ? (mine[0].iters - mine[0].iter) / SPEED : 0
    const w = waitingMine().map(r => { const j = job(r, t); t += turns(r) / SPEED; return j }), o = others.map(other), waiting: Job[] = []
    for (let i = 0; i < Math.max(w.length, o.length); i++) { if (w[i]) waiting.push(w[i]); if (o[i + 1]) waiting.push(o[i + 1]) }
    waiting.forEach((j, i) => { j.pos = i + 1 })
    return { slots: SLOTS, paused, running: [...mine.map(r => job(r, 0)), ...o.slice(0, 1)], waiting, totals: { running: mine.length + Math.min(1, o.length), waiting: waiting.length, eta_all_done_s: o.length > 1 ? null : t }, you: { running: mine.length, waiting: w.length, next_start_s: w.length ? w[0].eta_start_s : null, allowance: local ? null : { core_hours: 6, used: 1.8, left: 4.2, state: 'free' as const } } }
  }
  let working = false
  async function work() {
    if (working) return
    working = true
    for (let r; !paused && (r = waitingMine()[0]);) {
      const run = r, tell = (f: (l: RunListener) => void) => listeners.get(run.id)?.forEach(f)
      run.state = 'running'; run.started = new Date().toISOString(); tell(l => l.state?.('running')); tell(l => l.log?.('Compiled 91 events, 770 effects'))
      const goods = ['TN_ProvPrc1', 'TN_ProvPrc21', 'TN_ProvPrc25'], ids = (await statics()).provinces.filter(p => !p.sea).map(p => p.id), all = Array.from({ length: run.iters + 1 }, (_, i) => i)
      const names = ['Class_Total', 'Class_Wealth', 'ProdT_Size', ...goods], cur = await Promise.all(names.map(k => world(run, k, all, ids)))
      const start = performance.now()
      while (run.state === 'running' && run.iter < run.iters) {
        await wait(90)
        if (run.state !== 'running') break
        run.iter = Math.min(run.iters, Math.round((((performance.now() - start) / 1000) * SPEED) / seedList(run).length))
        run.seconds = (performance.now() - start) / 1000
        const sample = Object.fromEntries(names.map((k, i) => [k, cur[i][run.iter]]))
        tell(l => l.progress?.({ iter: run.iter, iters: run.iters, phase: run.iter < run.iters ? 'Simulating' : 'Finalising', eta_s: ((run.iters - run.iter) * seedList(run).length) / SPEED, sample }))
      }
      if (run.state === 'running') { run.state = 'done'; run.finished = new Date().toISOString(); await summarise(run) }
      tell(l => l.state?.(run.state)); save()
    }
    working = false
  }
  async function summarise(r: Run) {
    const ids = (await statics()).provinces.filter(p => !p.sea).map(p => p.id), g = async (k: string) => (await world(r, k, [r.iter], ids))[0]
    const [pop, urb, w, f, c] = await Promise.all(['Class_Total', 'Class_Urban', 'Class_Wealth', 'TN_ProvPrc1', 'TN_ProvPrc21'].map(g))
    r.summary = { 'World population': pop, 'Urban share': (100 * urb) / pop, 'Savings per 1000': w / pop, 'Food price': f, 'Consumer goods price': c }
  }
  void (async () => { try { for (const r of runs) if (!Object.keys(r.summary).length && r.state === 'done') await summarise(r) } catch { /* data missing, shown elsewhere */ } })()

  const make = (spec: RunSpec, more: Partial<Run> = {}): Run => {
    const n = 1 + Math.max(...runs.map(r => +r.id.slice(2) || 0), 100)
    const isLocal = /^(folder|local_branch)/.test(spec.ref)
    const r: Run = { ...clone(spec), id: `r-${String(n).padStart(4, '0')}`, author: me?.name ?? '?', created: new Date().toISOString(), state: 'queued', iter: 0, started: null, finished: null, seconds: 0, pinned: false, tags: [], summary: {}, visibility: isLocal ? 'local' : spec.visibility ?? (privateRuns ? 'private' : 'shared'), ...more }
    runs.unshift(r); save(); setTimeout(() => void work(), 350)
    return clone(r)
  }

  async function allSources(): Promise<Source[]> {
    const { items } = await load<{ items: Source[] }>('sources.json')
    const fold: Source[] = folders.map((f, i) => ({ id: f.id, kind: 'folder', label: f.label, repo: '', dirty: i === 0, date: at(0.4), author: '', subject: f.path ?? '', prepared: i === 0, warnings: i === 0 ? ['3 changed files are not committed'] : [] }))
    return [...extra, ...fold, ...items].filter(s => local || (s.kind !== 'folder' && s.kind !== 'local_branch'))
  }

  const kn = await knobData()
  const api: Api = {
    async me() { if (!me) throw new ApiError('Not logged in', 401); return { ...me, private_runs: privateRuns } },
    async door() { return { open: mode === 'open' } },
    async login(name, code) { await wait(250); if (mode === 'open' && !code ? name === 'Taken' : code.length < 4) throw new ApiError('name or code is wrong', 401); return (me = { name, admin: false, local: false, features: { local_sources: false, publish: false } }) },
    async logout() { me = null },
    async status() { return { engine: 'mock', mock: true, cores: 16, version: '0.1.0 mock', base_ref: SRC_A } },
    async queue() { return queueNow() },
    queueEvents(on) { const t = setInterval(() => on(queueNow()), 500); return () => clearInterval(t) },
    async estimate(iters, n) { const q = queueNow(), t = q.you.running || q.you.waiting ? Math.max(0, ...[...q.running, ...q.waiting].filter(j => j.mine).map(j => j.eta_done_s ?? 0)) : 0; return { eta_start_s: t, eta_done_s: t + (iters * n) / SPEED, eta_quality: 'estimated' } },
    async moveJob(id, to) { const w = waitingMine().map(r => r.id).filter(x => x !== id); w.splice(to === 'last' ? w.length : typeof to === 'number' ? to : 0, 0, id); order.splice(0, order.length, ...w) },
    async pauseQueue(p) { paused = p; if (!p) void work() },
    async sources(q, kind) {
      const l = (q ?? '').toLowerCase()
      return { items: (await allSources()).filter(s => (!kind || s.kind === kind) && (!l || `${s.label} ${s.subject} ${s.author}`.toLowerCase().includes(l))), repos, folders: clone(folders), stale: mode === 'stale' ? { since: at(7), error: 'Could not resolve host: github.com' } : null }
    },
    async lookSource(id) { const s = (await allSources()).find(x => x.id === id || `commit:${x.sha}` === id); if (!s) throw new ApiError('unknown source', 404); return s },
    async resolveSource(input) {
      await wait(450)
      const s = input.trim(), all = await allSources(), pr = s.match(/(?:\/pull\/|#)(\d+)/), c = s.match(/(?:\/commit\/|\.\.\.|^)([0-9a-f]{7,40})$/i)
      if (/^https?:/.test(s) && !/^https:\/\/github\.com\/[^/]+\/MEIOUandTaxes(\/|$)/i.test(s)) throw new ApiError('Only MEIOUandTaxes repositories on github.com can be used', 422, 'Paste a link to a pull request, commit, branch, tag or comparison of MEIOU-and-Taxes/MEIOUandTaxes or a fork of it.')
      const hit = pr ? all.find(x => x.pr?.number === +pr[1]) : c ? all.find(x => x.sha?.startsWith(c[1].toLowerCase())) : all.find(x => x.label === s.replace(/^.*\/tree\//, '') || x.id === s)
      if (hit) return hit
      if (/^(\/|[A-Z]:\\)/.test(s) && local) { const f: Source = { id: `folder:${hash(s)}`, kind: 'folder', label: s.split(/[\\/]/).filter(Boolean).at(-1) ?? s, repo: '', date: at(0), author: '', subject: s, prepared: false, warnings: [] }; extra.unshift(f); folders.push({ id: f.id, label: f.label, path: s }); return f }
      if (pr) throw new ApiError(`There is no pull request #${pr[1]} in MEIOU-and-Taxes/MEIOUandTaxes`, 422, 'Pull requests of a fork need the full link.')
      const near = all.filter(x => x.label.toLowerCase().includes(s.toLowerCase().slice(0, 6))).slice(0, 3).map(x => x.label)
      throw new ApiError(`Nothing found for "${s}"`, 422, near.length ? `Similar branches: ${near.join(', ')}` : 'Paste a link from GitHub, or type a branch, tag or commit.')
    },
    async prepareSource() {},
    sourceEvents(id, on, end) {
      let stop = false
      void (async () => {
        if ((await allSources()).find(x => x.id === id)?.prepared !== false) { on({ phase: 'done', progress: 1 }); return end() }
        for (const [phase, p] of [['Fetching the commit', 0.15], ['Extracting script', 0.4], ['Parsing 1,204 files', 0.7], ['Compiling', 0.9], ['ready', 1]] as const) { await wait(420); if (stop) return; on({ phase, progress: p }) }
        const s = (await allSources()).find(x => x.id === id); if (s) s.prepared = true
        end()
      })()
      return () => { stop = true }
    },
    async refreshSources() { await wait(900); if (mode === 'stale') throw new ApiError('Could not reach github.com', 502) },
    async setup(): Promise<Setup | null> { return local ? { done: setupDone, private_runs: privateRuns, eu4: setupDone ? { path: '/games/Europa Universalis IV', ok: true, detail: '1.37.5' } : null, eu4_candidates: mode === 'nogame' ? [] : ['/games/steamapps/common/Europa Universalis IV'], git: mode === 'nogame' && !gitChecked++ ? { ok: false } : { ok: true, detail: '2.52.0' } } : null },
    async saveSetup(s) { await wait(300); if (s.private_runs != null) { privateRuns = s.private_runs; return (await api.setup())! } if (s.seen) return { done: true, eu4: { path: '/games/Europa Universalis IV', ok: true }, eu4_candidates: [], git: { ok: true } }; if (!s.eu4 || !/europa/i.test(s.eu4)) throw new ApiError('No EU4 in this folder', 422, 'Choose the folder that contains map, common and events of the game.'); setupDone = true; return { done: true, eu4: { path: s.eu4, ok: true, detail: '1.37.5' }, eu4_candidates: [], git: { ok: true, detail: '2.52.0' } } },
    async detectFolders() { await wait(500); return [{ path: '/work/MEIOUandTaxes', label: 'MEIOUandTaxes', kind: 'repo', detail: 'git checkout, branch v3.0-dev, 4 branches' }, { path: '/work/Documents/Paradox Interactive/Europa Universalis IV/mod/MEIOU_dev', label: 'MEIOU_dev', kind: 'folder', detail: 'src folder without git' }, { path: '/work/Downloads/MEIOUandTaxes-main', label: 'MEIOUandTaxes-main', kind: 'folder', ticked: false }] },
    async listDir(path): Promise<DirList> {
      await wait(80)
      const tree: Record<string, string[]> = { '/': ['work', 'games'], '/work': ['Documents', 'MEIOUandTaxes', 'Projects'], '/work/MEIOUandTaxes': ['MEIOUandTaxes1'], '/work/MEIOUandTaxes/MEIOUandTaxes1': ['src'], '/games': ['Europa Universalis IV'] }
      const p = path || '/work'
      return { path: p, parent: p === '/' ? null : p.replace(/\/[^/]*$/, '') || '/', dirs: (tree[p] ?? []).map(name => ({ name, path: `${p === '/' ? '' : p}/${name}`, meiou: /MEIOU|^src$/.test(name), eu4: /Europa/.test(name) })) }
    },
    async addRepo(path, label) { const r: Repo = { id: `repo:${hash(path)}`, label, kind: 'local', url: path }; repos.push(r); return r },
    async removeRepo(id) { repos.splice(repos.findIndex(r => r.id === id), 1) },
    async addFolder(path, label) { const f = { id: `folder:${hash(path)}`, label, path }; folders.push(f); return f },
    async removeFolder(id) { folders.splice(folders.findIndex(f => f.id === id), 1) },
    async sourceDiff(id, against) {
      if (id === against) return { files: [], literals: [], script_changes: false }
      const all = await lits(), n = 6 + (hash(id + against) % 9), pick = [...new Set(Array.from({ length: n }, (_, i) => all[hash(`${id}${against}${i}`) % all.length]))]
      return { files: [...new Set(pick.map(l => l.file)), 'events/00-Province_Setup.txt'], literals: pick.map(l => ({ id: l.id, from: l.value, to: Number((l.value * (0.5 + h01(l.id)) + 0.1).toFixed(3)) })), script_changes: true }
    },
    async sourcePatch() { return new Blob(['diff --git a/x b/x\n']) },
    async compareWorld(a, b) { const x = runs.find(r => r.id === a)?.summary ?? {}, y = runs.find(r => r.id === b)?.summary ?? {}; return Object.keys(x).filter(k => k in y).map(k => ({ key: k, a: x[k], b: y[k], diff: y[k] - x[k], rel: x[k] ? (y[k] - x[k]) / Math.abs(x[k]) : null, signal: 'clear' as const })) },
    async knobs() { return knobData() },
    async patches() { return clone(PATCHES) },
    async literalsById(_r, ids) { const l = await lits(); return ids.map(i => l.find(x => x.id === i)).filter(x => !!x) },
    async literals(_r, o) {
      const all = await lits(), w = (o.q ?? '').toLowerCase().split(/\s+/).filter(Boolean), num = /^-?\d+(\.\d+)?$/
      const hit = all.filter(l => (!o.file || l.file === o.file) && (!o.def || l.def === o.def) && w.every(x => (num.test(x) && l.value === +x) || `${l.file} ${l.def} ${l.stmt}`.toLowerCase().includes(x)))
      return { total: hit.length, items: hit.slice(o.offset, o.offset + o.limit) }
    },
    async source(_r, file, from, to) { const t = ((await real) ? await (await fetch(`/mock-data/src/${file}`)).text() : await load<string>(`src/${file}`)).split('\n'), a = Math.max(1, from); return { from: a, lines: t.slice(a - 1, to) } },
    async code() { return (await import('./code')).code },
    async codeDiff() { return (await import('./code')).diff },
    async explain(_ref, name) { return (await import('./code')).explain(name) },
    async keys() { return load<KeyInfo[]>('keys.json') },
    async staticData() { return statics() },
    mapUrl: (_r, f) => (isReal ? `/mock-data/map/${f}` : f === 'provinces.png' ? mapBlob : 'data:,'),
    async runs() { return runs.map(seen) },
    async members(id) { return clone(parts(find(id))) },
    async run(id) { return seen(find(id)) },
    async historyMetrics() { const o = await demo(await statics(), (sc, k) => table('r-0108', sc, k)); return HISTORY.map(m => ({ ...m, n: o.filter(x => x.metric === m.id).length })) },
    async historySources() { return HISTORY_SOURCES },
    async historyPlaces() { return [] },
    async observations(o) { return (await demo(await statics(), (sc, k) => table('r-0108', sc, k))).filter(x => (!o.metric || x.metric === o.metric) && (o.place == null || String(x.place) === String(o.place)) && x.year >= (o.from ?? -1e4) && x.year <= (o.to ?? 1e4)) },
    async runHistory(id, o) { const s = await statics(); await demo(s, (sc, k) => table('r-0108', sc, k)); return judge(s, (sc, k) => table(id, sc, k), o?.metric) },
    async climates() { return CLIMATES },
    async tokens() { return clone(tokens) },
    async createToken(t) { const x: Token = { id: `t${tokens.length + 1}`, name: t.name, scopes: t.scopes, created: new Date().toISOString(), expires: t.expires_days ? new Date(Date.now() + t.expires_days * 864e5).toISOString() : null, last_used: null }; tokens.push(x); return { ...x, token: `demo_${hash(x.id + x.created).toString(36)}${hash(x.created).toString(36)}` } },
    async revokeToken(id) { tokens.splice(tokens.findIndex(t => t.id === id), 1) },
    async gameSaves() { return { items: [], installs: [], open: [] } },
    async openSave() { throw new ApiError('no saved games in the demo', 404) },
    async uploadSave() { throw new ApiError('no saved games in the demo', 404) },
    async politics() { throw new ApiError('only a saved game has this', 404) },
    async gameSims() { return [{ sha: '0e3c3aa4dbeb8dc4bc0701d8417d229c2854edfa', date: '2026-12-23T21:56:52+01:00', author: 'Corlis', subject: 'new SIM', run: 'r-0107', state: 'done' }, { sha: '5d0c65be2f4e4823caddac52afc73a5486e9fcd4', date: '2026-12-22T16:16:00+01:00', author: 'Corlis', subject: 'new SIM', run: 'r-0108', state: null }] },
    async openSim(sha) { await wait(900); return clone(runs.find(r => r.id === (sha.startsWith('0') ? 'r-0107' : 'r-0108'))!) },
    async baseline() { return runs.find(r => r.id === base0) ?? null },
    async setBaseline(id) { base0 = id },
    async seeds() { return [{ seed: 174078378, sha: '0e3c3aa4d', date: '2026-12-23', iters: 350 }, { seed: 250677945, sha: '5d0c65be2', date: '2026-12-22', iters: 350 }] },
    async createRun(spec) { return make(spec) },
    async patchRun(id, p) { const r = find(id); Object.assign(r, p); save(); return clone(r) },
    async deleteRun(id) { runs = runs.filter(r => r.id !== id); save() },
    async cancelRun(id) { const r = find(id); r.state = 'cancelled'; listeners.get(id)?.forEach(l => l.state?.('cancelled')); save() },
    runEvents(id, on) { const s = listeners.get(id) ?? new Set(); listeners.set(id, s.add(on)); return () => s.delete(on) },
    async runIndex(id) { const k = await load<KeyInfo[]>('keys.json'); const its = itersOf(find(id)), have = (c: string) => k.filter(x => x.scopes.includes(c)).map(x => x.key); return { iters: its, final: find(id).state === 'done', ids: { country: (await statics()).countries.map(c => c.tag) }, series: { province: { iters: its, keys: have('province') }, country: { iters: its, keys: have('country') }, world: { iters: its, keys: ['Global Food Price', 'Class Pop Total'] } }, keys: { province: k.filter(x => x.scopes.includes('province')).map(x => x.key), country: k.filter(x => x.scopes.includes('country')).map(x => x.key), world: k.filter(x => x.scopes.includes('province')).map(x => x.key) } } },
    async series(id, scope, ids, keys, seeds): Promise<SeriesResult> {
      if (seeds && seedList(find(id)).length > 1) {
        const l = await Promise.all(parts(find(id)).map(p => api.series(p.id, scope, ids, keys)))
        return { ...l[0], series: l[0].series.map((x, i) => ({ ...x, seeds: l.map(o => o.series[i].values) })) }
      }
      const r = seedList(find(id)).length > 1 ? parts(find(id))[1] : find(id), s = await statics(), its = itersOf(r)
      const land = s.provinces.filter(p => !p.sea && !p.lake)
      const members = (x: string | number) => (scope === 'world' || scope === 'everything' ? land : scope === 'province' ? land.filter(p => p.id === +x) : scope === 'country' || scope === 'owner' ? land.filter(p => p.owner === x || p.owner === s.countries[+x]?.tag) : land.filter(p => p[scope as 'area'] === x)).map(p => p.id)
      const series = await Promise.all((ids.length ? ids : ['world']).flatMap(x => { const mem = members(x); return keys.map(async key => ({ key, id: x, values: await world(r, ({ 'Global Food Price': 'TN_ProvPrc1', 'Class Pop Total': 'Class_Total' } as Record<string, string>)[key] ?? key, its, mem) })) }))
      return { iters: its, series }
    },
    table: (id, scope, keys, iter, how) => table(id, scope, keys, iter, how),
    async graphs() { return (await load<{ graphs: { id: string; title: string; page: number; group: string; unit: string; what: string; look: string }[] }>('graphs.json')).graphs.map(({ id, title, page, group, unit, what, look }) => ({ id, title, page, group, unit, what, look })) },
    async graph(id, gid): Promise<Graph> {
      const r = find(id), g = (await load<{ graphs: { id: string; title: string; unit: string; scale: 'linear' | 'log'; format: string; series: { name: string; color: string; style: string; entity?: string }[] }[] }>('graphs.json')).graphs.find(x => x.id === gid)
      if (!g) throw new ApiError('This graph does not exist', 404)
      const x = Array.from({ length: Math.floor(r.iter / 2) + 1 }, (_, i) => i * 2), m = await model(r), land = (await statics()).provinces.filter(p => !p.sea).map(p => p.id)
      const base = 4 + 60 * h01(gid), ent: Record<string, string> = { food: '1', salt: '2', fiber: '4', fuel: '5', raw: '6', exotics: '9', timber: '10', consumer: '21', military: '22', naval: '23', industrial: '24', luxury: '25', knowledge: '41' }
      const price = /price/i.test(gid)
      return { title: g.title, unit: g.unit, scale: g.scale, format: g.format, x, series: await Promise.all(g.series.map(async s => {
        const good = s.entity && GOODS.some(q => q[0] === ent[s.entity!]) ? ent[s.entity] : ''
        const lvl = (g.format === 'percent' ? h01(gid + s.name) * 0.8 + 0.1 : base * (0.3 + 1.6 * h01(gid + s.name))) * m.factor(`${gid}${s.name}`, 183)
        return { name: s.name, color: s.color, style: s.style, values: price && good ? await world(r, `TN_ProvPrc${good}`, x, land) : x.map(i => Math.round(lvl * course(`${gid}${s.name}`, 3, i, m) * 1e4) / 1e4) }
      })) }
    },
    async checks(id): Promise<Check[]> {
      const { checks } = await load<{ checks: { id: string; group: string; label: string; unit: string; ok: (number | null)[]; warn: (number | null)[]; why: string }[] }>('checks.json')
      return checks.map(c => {
        const lo = c.ok[0] ?? (c.ok[1] ?? 1) * 0.5, hi = c.ok[1] ?? (lo || 1) * 2, z = h01(id + c.id), v = z > 0.94 ? hi + (hi - lo) * 0.7 : z > 0.86 ? hi + (hi - lo) * 0.1 : lo + (hi - lo) * (0.2 + 0.6 * z)
        return { id: c.id, group: c.group, label: c.label, unit: c.unit, why: c.why, status: z > 0.94 ? 'bad' : z > 0.86 ? 'warn' : 'ok', value: Number(v.toPrecision(4)), expected: `${c.ok[0] ?? '…'} to ${c.ok[1] ?? '…'}`, detail: z > 0.94 ? 'Outside the tolerated range' : '' } as Check
      })
    },
    ...mockSave(w => w.draft ?? runs.find(r => r.id === w.run)!, t => { const k = kn.knobs.find(x => x.id === t) ?? kn.knobs[+t.slice(1)]; return { label: k?.label ?? t.split('#')[1] ?? t, value: k?.value ?? 1 } }, local, PATCHES),
    exportUrl: (id, what, q = {}) => `/mock-data/export-${id}-${what}?${new URLSearchParams(q)}`,
    async createSweep(b, knob, values) {
      const id = `s-${Date.now().toString(36)}`, rs = values.map(v => make({ ...b, name: `${b.name} · ${v}`, overrides: [...b.overrides.filter(o => o.target !== knob), { target: knob, op: 'set', value: v }] }, { sweep_id: id }))
      sweeps.set(id, { id, knob, values, runs: rs })
      return { sweep_id: id, runs: rs }
    },
    async sweep(id) {
      const s = sweeps.get(id), rs = runs.filter(r => r.sweep_id === id).reverse()
      if (!s && !rs.length) throw new ApiError('This sweep does not exist (any more)', 404)
      const knob = s?.knob ?? rs[0].overrides.at(-1)!.target
      return { id, knob, values: rs.map(r => r.overrides.at(-1)!.value), runs: clone(rs) }
    },
  }
  return api
}
