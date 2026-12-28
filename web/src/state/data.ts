import { readCode } from '../lib/code'
import { QueryClient, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useSyncExternalStore } from 'react'
import { api } from '../api'
import type { ApiError, GeoScope, KeyInfo, Literal, Queue, Run, RunIndex, StaticData } from '../api/types'
import { type Env, evaluate, ExprError, closest, type Node, parse, refs } from '../lib/expr'
import { overSeeds, unsetAsZero } from '../lib/combine'
import { type Agg, FIELDS, NUM_FIELDS, TEXT_FIELDS } from '../lib/keys'
import { mapReady } from '../map/ready'
import { whenRead } from './ready'
import { net } from './store'

export const client = new QueryClient({ defaultOptions: { queries: { staleTime: 60_000, refetchOnWindowFocus: false, retry: (n, e) => n < 2 && !((e as { status?: number }).status! >= 400) } } })

export const useMe = () => useQuery({ queryKey: ['me'], queryFn: () => api.me(), staleTime: Infinity, retry: false })
export const useLocal = () => useMe().data?.features.local_sources ?? false
export const busy = (r: Run) => r.state === 'running' || r.state === 'queued'
export const useRuns = () => useQuery({ queryKey: ['runs'], queryFn: () => api.runs(), staleTime: 2000, refetchInterval: q => (q.state.data?.some(busy) ? 2500 : 20_000) })
/** A run by its id. The list holds the newest ones and no single seeds: what is not in it is asked for. lost: it does not exist, or it is not shared with this person. */
export function useRunState(id: string): { run?: Run; lost: boolean } {
  const l = useRuns().data, hit = l?.find(r => r.id === id), one = useQuery({ queryKey: ['run', id], queryFn: () => api.run(id), enabled: !!id && !!l && !hit, staleTime: 20_000, retry: false })
  return { run: hit ?? (id ? one.data : undefined), lost: !!id && !!l && !hit && (one.error as ApiError | null)?.status === 404 }
}
export const useRun = (id: string): Run | undefined => useRunState(id).run
export const useKnobs = (ref: string) => useQuery({ queryKey: ['knobs', ref], queryFn: () => whenRead(ref, () => api.knobs(ref)), enabled: !!ref, staleTime: Infinity })
export const usePatches = (ref: string) => useQuery({ queryKey: ['patches', ref], queryFn: () => whenRead(ref, () => api.patches(ref)), enabled: !!ref, staleTime: Infinity })
/** Single numbers of the script by their ids, for lists of changes. Knobs among the ids are left out. */
export function useNumbers(ref: string, ids: string[]): Map<string, Literal> {
  const want = ids.filter(i => i.includes('#')).slice(0, 40), { data } = useQuery({ queryKey: ['literal', ref, want.join('|')], queryFn: () => whenRead(ref, () => api.literalsById(ref, want)), enabled: !!ref && want.length > 0, staleTime: Infinity, placeholderData: p => p })
  return useMemo(() => new Map(data?.map(l => [l.id, l])), [data])
}
/** Names of the climate scenarios, whatever version they were run with. */
export function useClimateName(): (id: string | undefined | null) => string {
  const { data } = useQuery({ queryKey: ['climates', ''], queryFn: () => api.climates(''), staleTime: Infinity })
  return id => (!id ? 'as the script stands' : data?.find(c => c.id === id)?.label ?? id)
}
export const useSources = () => useQuery({ queryKey: ['sources'], queryFn: () => api.sources(), staleTime: 30_000 })
export const useIndex = (id: string, run?: Run) => useQuery({ queryKey: ['index', id, run ? stampOf(run) : ''], queryFn: () => api.runIndex(id), enabled: !!id && (run?.iter ?? 0) > 0, placeholderData: p => p })
export const useKeys = (ref: string) => useQuery({ queryKey: ['keys', ref], queryFn: () => whenRead(ref, () => api.keys(ref)), enabled: !!ref, staleTime: Infinity })
/** The code map of a version. It is large, so one version at a time stays in memory. */
export const useCode = (ref: string) => useQuery({ queryKey: ['code', ref], queryFn: async () => readCode(await whenRead(ref, () => api.code(ref))), enabled: !!ref, staleTime: Infinity, gcTime: 300_000, structuralSharing: false, refetchInterval: s => (s.state.data?.counting && s.state.dataUpdateCount < 6 ? 45_000 : false) })
export const useAllKeys = (ref: string) => { const k = useKeys(ref).data; return useMemo(() => (k ? [...FIELDS, ...k] : FIELDS), [k]) }

/** Live queue: one event stream for the whole app, kept fresh by the server. */
export function useQueueFeed() {
  const c = useQueryClient()
  useEffect(() => {
    let mine = new Set<string>()
    return api.queueEvents(q => {
      const now = new Set([...q.running, ...q.waiting].filter(j => j.mine && j.run_id).map(j => j.run_id!))
      if ([...mine].some(i => !now.has(i))) void c.invalidateQueries({ queryKey: ['runs'] })
      mine = now
      c.setQueryData(['queue'], q)
    }, up => {
      if (net.get().down === !up) return
      net.set({ down: !up })
      // what failed while the server was away is asked for again
      if (up) { void c.invalidateQueries({ queryKey: ['runs'] }); void c.refetchQueries({ predicate: q => q.state.status === 'error' }) }
    })
  }, [c])
}
export const useQueue = () => useQuery<Queue>({ queryKey: ['queue'], queryFn: () => api.queue(), staleTime: 10_000 }).data

// --- geography -------------------------------------------------------------------------------------------------------
export interface Rows {
  scope: GeoScope; n: number; ids: (string | number)[]; names: string[]; index: Map<string | number, number>
  text: Record<string, string[]>; num: Record<string, Float64Array>
  /** Province ids of each row. */
  members: number[][]
  color?: string[]
}
export interface World extends StaticData { max: number; land: number[]; byId: Map<number, StaticData['provinces'][number]>; country: Map<string, StaticData['countries'][number]>; rows(s: GeoScope): Rows; /** The world as a single row. */ whole: Rows; label(kind: string, key: string | null | undefined): string }
const DUMMY = 5154
export const SCOPES: { id: GeoScope; one: string; many: string }[] = [
  { id: 'province', one: 'Province', many: 'Provinces' }, { id: 'area', one: 'Area', many: 'Areas' }, { id: 'region', one: 'Region', many: 'Regions' }, { id: 'superregion', one: 'Superregion', many: 'Superregions' },
  { id: 'continent', one: 'Continent', many: 'Continents' }, { id: 'trade_node', one: 'Trade node', many: 'Trade nodes' }, { id: 'country', one: 'Country', many: 'Countries' },
]
export function makeWorld(s: StaticData): World {
  const byId = new Map(s.provinces.map(p => [p.id, p])), country = new Map(s.countries.map(c => [c.tag, c])), max = s.provinces.reduce((m, p) => Math.max(m, p.id), 0)
  const landP = s.provinces.filter(p => !p.sea && !p.lake && !p.wasteland && p.x != null && p.id !== DUMMY), cache = new Map<GeoScope, Rows>()
  const label = (kind: string, key: string | null | undefined) => (!key ? '' : kind === 'country' || kind === 'owner' ? country.get(key)?.name ?? key : s.groups[kind]?.[key]?.name ?? key)
  const textOf = (p: (typeof landP)[number], f: string) => (f === 'name' ? p.name : f === 'owner' ? p.owner ?? '' : label(f, (p as unknown as Record<string, string>)[f]))
  function rows(scope: GeoScope): Rows {
    let r = cache.get(scope)
    if (r) return r
    const text: Record<string, string[]> = {}, num: Record<string, Float64Array> = {}
    if (scope === 'province') {
      for (const f of TEXT_FIELDS) text[f] = landP.map(p => textOf(p, f))
      for (const f of NUM_FIELDS) num[f] = Float64Array.from(landP, p => (f === 'provinces' ? 1 : (p as unknown as Record<string, number | null>)[f] ?? NaN))
      r = { scope, n: landP.length, ids: landP.map(p => p.id), names: text.name, members: landP.map(p => [p.id]), text, num, index: new Map() }
    } else {
      const g = new Map<string, typeof landP>()
      for (const p of landP) { const k = scope === 'country' ? p.owner : p[scope]; if (k) (g.get(k) ?? g.set(k, []).get(k)!).push(p) }
      const ids = [...g.keys()], of = ids.map(i => g.get(i)!)
      text.name = ids.map(i => label(scope, i)); if (scope === 'country') text.owner = ids
      // a group has the text of its members where they agree, else that of most of them
      for (const f of TEXT_FIELDS) text[f] ??= of.map(ps => { const c = new Map<string, number>(); for (const p of ps) { const t = textOf(p, f); c.set(t, (c.get(t) ?? 0) + 1) } return [...c].sort((a, b) => b[1] - a[1])[0][0] })
      for (const f of NUM_FIELDS) num[f] = Float64Array.from(of, (ps, i) => (f === 'provinces' ? ps.length : f === 'id' ? i : f === 'km2' ? ps.reduce((a, p) => a + p.km2, 0) : ps.reduce((a, p) => a + ((p as unknown as Record<string, number>)[f] ?? 0), 0) / ps.length))
      r = { scope, n: ids.length, ids, names: text.name, members: of.map(ps => ps.map(p => p.id)), text, num, index: new Map(), color: scope === 'country' ? ids.map(i => country.get(i)?.color ?? '#888888') : undefined }
    }
    r.ids.forEach((id, i) => r!.index.set(id, i)); cache.set(scope, r)
    return r
  }
  const p = rows('province'), total = (a: Float64Array) => a.reduce((x, y) => x + (y || 0), 0)
  const whole: Rows = { scope: 'continent', n: 1, ids: ['world'], names: ['World'], index: new Map([['world', 0]]), members: [p.ids as number[]], text: { name: ['World'] }, num: { km2: Float64Array.of(total(p.num.km2)), provinces: Float64Array.of(p.n) } }
  return { ...s, whole, max, byId, country, land: landP.map(p => p.id), rows, label }
}
export const useWorld = (ref: string) => useQuery({ queryKey: ['static', ref], queryFn: async () => { await mapReady(ref); return makeWorld(await whenRead(ref, () => api.staticData(ref))) }, enabled: !!ref, staleTime: Infinity, gcTime: Infinity, placeholderData: p => p })

// --- values ----------------------------------------------------------------------------------------------------------
/** What a column of the server is about: provinces by their id, or groups of them, which the server combines (server/simlab/aggregate.py). owner: the land of each country at the start. */
export type ColScope = GeoScope | 'owner' | 'everything'
/** What is asked for: how provinces combine (null = as the key wants), and whether every seed is wanted or the median of them. */
export interface Ask { agg?: Agg | null; each?: boolean; /** The run whose countries count: a save has other borders than the run it is compared with. */ land?: string }
/** One array per seed, a single one for a plain run and for medians. */
export type Block = Float32Array[]
const columns = new Map<string, Block | Error>(), waiting = new Map<string, Set<string>>(), asked = new Set<string>(), subs = new Set<() => void>()
/** The server's words for them: its mean is the weighted one. */
const AS = { sum: 'sum', mean: 'plain', weighted: 'mean', median: 'median', max: 'max' } as const
/** Row of every group in the tables of a run. */
const places = new Map<string, Map<string, number>>()
let version = 0, armed = false, bytes = 0
const from = (run: string, scope: string, iter: number, o: Ask) => `${run}|${scope}|${iter}|${o.agg ?? ''}|${o.each ? 1 : ''}`, size = (b: Block) => b.reduce((n, a) => n + a.byteLength, 0)
function flush() {
  armed = false
  for (const [k, keys] of waiting) {
    const [run, scope, iter, agg, each] = k.split('|'), [id, land] = run.split('@'), all = [...keys], step = each ? 20 : 60
    for (let i = 0; i < all.length; i += step) {
      const part = all.slice(i, i + step)
      api.table(id, scope as ColScope, part, +iter < 0 ? undefined : +iter, { agg: agg ? AS[agg as Agg] : null, seeds: !!each, land }).then(t => {
        const max = t.names ? t.ids.length - 1 : t.ids.reduce((m, x) => Math.max(m, x), 0), n = t.keys.length
        if (t.names) places.set(`${run}|${scope}`, new Map(t.names.map((x, i) => [x, i])))
        t.keys.forEach((key, c) => {
          const b: Block = []
          for (let s = c; s < t.cols.length; s += n) { const v = t.cols[s]; if (t.names) b.push(v.slice()); else { const a = new Float32Array(max + 1).fill(NaN); for (let r = 0; r < t.ids.length; r++) a[t.ids[r]] = v[r]; b.push(a) } }
          columns.set(`${k}|${key}`, b); bytes += size(b)
        })
        for (const key of part) if (!columns.has(`${k}|${key}`)) columns.set(`${k}|${key}`, new Error(`The run has no values for ${key}`))
      }, e => { for (const key of part) { const id = `${k}|${key}`; columns.set(id, e as Error); setTimeout(() => { columns.delete(id); asked.delete(id) }, 15_000) } }).finally(() => { version++; subs.forEach(f => f()) })
    }
  }
  waiting.clear()
  if (bytes > 400e6) { for (const [k, v] of columns) { if (bytes < 250e6) break; columns.delete(k); asked.delete(k); if (!(v instanceof Error)) bytes -= size(v) } }
}
export function column(run: string, scope: ColScope, iter: number, key: string, o: Ask = {}, ask = true): Block | Error | undefined {
  const g = from(run, scope, iter, o), id = `${g}|${key}`, c = columns.get(id)
  if (c || !ask || asked.has(id)) return c
  asked.add(id); (waiting.get(g) ?? waiting.set(g, new Set()).get(g)!).add(key)
  if (!armed) { armed = true; queueMicrotask(flush) }
  return
}
export const useColumnVersion = () => useSyncExternalStore(f => (subs.add(f), () => subs.delete(f)), () => version)

/** The recorded iteration nearest to the wanted one. */
export const snap = (iters: number[] | undefined, want: number | 'last' | 'first' | null | undefined, last: number) => {
  if (!iters?.length) return last
  if (want == null || want === 'last') return iters[iters.length - 1]
  if (want === 'first') return iters[0]
  return iters.reduce((a, b) => (Math.abs(b - want) < Math.abs(a - want) ? b : a))
}

/** A run with what is known about its data. iters: where province values exist, the final state included. */
export interface Side { run: Run; iters: number[]; final: boolean; world: { iters: number[]; keys: Set<string> }; kept: Set<string> | null; keptCountry: Set<string> | null; province: Set<string>; country: Set<string> }
export interface Sides { a?: Side; b?: Side }
export function sideOf(run: Run, ix: RunIndex): Side {
  const p = ix.series?.province, final = ix.final ?? run.state === 'done', it = p ? p.iters : ix.iters
  return {
    run, final, iters: final && it.at(-1) !== run.iter ? [...it, run.iter] : it, world: { iters: ix.series?.world?.iters ?? ix.iters, keys: new Set(ix.series?.world?.keys ?? ix.keys.world) },
    kept: p ? new Set(p.keys) : null, keptCountry: ix.series?.country ? new Set(ix.series.country.keys) : null, province: new Set(ix.keys.province), country: new Set(ix.keys.country),
  }
}
export const useSide = (id: string): Side | undefined => useSideOf(useRun(id))
export function useSideOf(run: Run | undefined): Side | undefined {
  const ix = useIndex(run?.id ?? '', run).data
  return useMemo(() => (run && ix ? sideOf(run, ix) : undefined), [run, ix])
}
const stampOf = (r: Run) => (r.state === 'done' ? 'done' : Math.floor(r.iter / 20))
/** Several runs at once, in the given order; not yet known ones are undefined. */
export function useSideList(runs: Run[]): (Side | undefined)[] {
  const q = useQueries({ queries: runs.map(r => ({ queryKey: ['index', r.id, stampOf(r)], queryFn: () => api.runIndex(r.id), enabled: r.iter > 0, staleTime: Infinity })) }), key = q.map((x, i) => `${runs[i].id}${runs[i].state}${x.dataUpdatedAt}`).join()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  return useMemo(() => runs.map((r, i) => (q[i].data ? sideOf(r, q[i].data!) : undefined)), [key])
}
/** The single runs behind an ensemble, in the order of their seeds. A plain run has none. */
export const isEnsemble = (r: Run | undefined) => !!r && !r.ensemble_id && (r.ensemble || (r.members?.total ?? 1) > 1 || seedCount(r) > 1)
export const seedCount = (r: Run) => r.members?.total ?? (Array.isArray(r.seeds) ? r.seeds.length : r.seeds ?? 1)
export function useMembers(r: Run | undefined): Run[] {
  const { data } = useQuery({ queryKey: ['members', r?.id, r?.state === 'done' ? 'done' : r?.iter], queryFn: () => api.members(r!.id), enabled: isEnsemble(r), staleTime: Infinity, placeholderData: p => p })
  return useMemo(() => (isEnsemble(r) ? data ?? [] : []), [r, data])
}
/** Values of one key for one run, or why there are none. */
export function valuesAt(S: Side, scope: ColScope, want: number | 'first' | 'last' | null | undefined, key: string, o: Ask = {}, ask = true): Block | Error | undefined {
  const it = snap(S.iters, want, S.run.iter), end = S.final && it === S.run.iter, kept = scope === 'country' ? S.keptCountry : S.kept
  if (!end && kept && !kept.has(key)) return new Error(`${key} is only kept for the end of this run`)
  return column(o.land ? `${S.run.id}@${o.land}` : S.run.id, scope, end ? -1 : it, key, o, ask)
}
export const seedsOf = (r: Run) => (Array.isArray(r.seeds) ? r.seeds.join() : `${r.seeds ?? 1} from ${r.seed}`)

export interface Ctx { world: World; rows: Rows; agg: Agg | null; sides: Sides; iter: number | null; keys: Map<string, KeyInfo>; load?: boolean }
export interface Outcome { values?: Float64Array; error?: string; loading?: boolean }
export interface SeedOutcome { seeds?: Float64Array[]; error?: string; loading?: boolean }

/** What counts only in land that belongs to somebody asks for this key: it is at least 1 there (server/simlab/aggregate.py). */
const OWNED = 'Modi_AutonomyNO'
/** A formula for one run, worked out for every seed by itself. each = false: from medians, which is the same for a single key and spares the way over the seeds. */
export function outcomes(node: Node, side: 'A' | 'B', c: Ctx, each = true): SeedOutcome {
  const { rows } = c, names = refs(node), own = (n: string) => !!(rows.text[n] ?? rows.num[n]), of = (r: { side?: 'A' | 'B' }) => ((r.side ?? side) === 'A' ? c.sides.a : c.sides.b)
  // runs with the same dice go seed by seed, everything else can only be compared by its medians
  const used = [...new Set(names.filter(r => r.side || r.iter != null || !own(r.name)).map(of))].filter((s): s is Side => !!s), many = each && used.length > 0 && used.every(s => isEnsemble(s.run) && seedsOf(s.run) === seedsOf(used[0].run))
  let loading = false, error: string | undefined, count = 0
  const fetched = new Map<string, Block | null>(), at = (r: { name: string; side?: string; iter?: number | string }) => `${r.side ?? ''}.${r.name}@${r.iter ?? ''}`
  const load = (r: { name: string; side?: 'A' | 'B'; iter?: number | 'first' | 'last' }): Block | null | undefined => {
    const info = c.keys.get(r.name), S = of(r)
    if (!info) return
    if (!S) { error ??= `No run ${r.side ?? side} is chosen`; return null }
    const here = S.province.has(r.name), there = S.country.has(r.name), main = c.sides.a ?? c.sides.b, other = !!main && S !== main && !!(S.run.save || main.run.save), scope: ColScope = rows.scope !== 'country' ? (rows === c.world.whole ? 'everything' : rows.scope) : there && !here ? 'country' : 'owner'
    if (!here && there && scope !== 'country') { error ??= `${r.name} only exists for countries`; return null }
    const land = other && scope === 'owner' ? main.run.id : undefined, plain = scope === 'province' || scope === 'country', v = valuesAt(S, scope, r.iter ?? c.iter, r.name, { agg: plain ? null : c.agg, each: many, land }, c.load !== false)
    if (v instanceof Error) { error ??= v.message; return null }
    if (!v) { loading = true; return null }
    const row = scope === 'province' ? null : places.get(`${land ? `${S.run.id}@${land}` : S.run.id}|${scope}`), free = scope === 'province' && info.only === OWNED && !other ? rows.text.owner : null // land without a state: no value instead of 0
    return v.map(a => Float32Array.from(rows.ids, (id, i) => (free && !free[i] ? NaN : (row ? a[row.get(String(id)) ?? -1] : a[id as number]) ?? NaN)))
  }
  try {
    for (const r of names) if (r.side || r.iter != null || !own(r.name)) { const b = load(r); if (b !== undefined) { fetched.set(at(r), b); if (b) count = count && count !== b.length ? -1 : b.length } }
    const dead = names.filter(r => fetched.has(at(r)) && (S => !!S?.final && !S.province.has(r.name) && !S.country.has(r.name))(of(r)))
    if (!error && dead.length && dead.length === fetched.size) return { error: `${dead[0].name} has no value anywhere at the end of this run: nothing sets it, or it is 0 everywhere` }
    if (count < 0) return outcomes(node, side, c, false)                                // one side has lost a seed
    const nothing = new Float64Array(rows.n).fill(NaN), seeds: Float64Array[] = []
    for (let s = 0; s < (loading || error ? 1 : Math.max(1, count)); s++) {
      const cols = new Map([...fetched].map(([k, b]) => [k, b ? Float64Array.from(b[s]) : nothing]))
      if (!loading && !error) unsetAsZero([...cols.values()])
      const env: Env = { n: rows.n, column: r => cols.get(at(r)) ?? (r.side || r.iter != null ? undefined : rows.text[r.name] ?? rows.num[r.name]), suggest: n => closest(n, c.keys.keys()) }
      seeds.push(evaluate(node, env))
    }
    return error ? { error } : loading ? { loading: true } : { seeds }
  } catch (e) { if (e instanceof ExprError) return { error: e.message }; throw e }
}
/** Evaluates a formula for one run. Asks for missing columns and answers "loading" until they are there. */
export function outcome(node: Node, side: 'A' | 'B', c: Ctx): Outcome {
  const o = outcomes(node, side, c, node.t !== 'id')
  return o.seeds ? { values: overSeeds(o.seeds) } : { error: o.error, loading: o.loading }
}

export interface Pair { a: Outcome; b: Outcome | null }
/** Formulas for run A and, when chosen, run B. Keeps the last result while new values are on the way. */
export function usePairs(exprs: string[], c: Ctx | null): Pair[] {
  const v = useColumnVersion(), list = exprs.join('\u0001')
  // eslint-disable-next-line react-hooks/exhaustive-deps
  return useMemo(() => {
    if (!c) return exprs.map(() => ({ a: { loading: true }, b: null }))
    return exprs.map(x => {
      try { const n = parse(x); return { a: outcome(n, 'A', c), b: c.sides.b ? outcome(n, 'B', c) : null } } catch (e) { const error = (e as Error).message; return { a: { error }, b: null } }
    })
  }, [list, c, v])
}
