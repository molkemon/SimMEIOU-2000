import { useQueries } from '@tanstack/react-query'
import { useMemo } from 'react'
import { api } from '../api'
import type { GeoScope, KeyInfo, Scope, SeriesResult } from '../api/types'
import { unsetAsZero } from '../lib/combine'
import { closest, evaluate, type Node, parse, refs, walk } from '../lib/expr'
import { bandOf } from '../lib/signal'
import { FIELDS } from '../lib/keys'
import { type ColScope, isEnsemble, type Side, type World } from './data'

export interface SeriesSpec { side: Side | undefined; scope: Scope; ids: (string | number)[]; expr: string }
/** bands: how far the single seeds lie apart, for runs with several. */
export interface SeriesOut { x: number[]; byId: Map<string | number, Float64Array>; bands?: Map<string | number, { lo: Float64Array; hi: Float64Array }>; error?: string; loading: boolean }
const none = (o: Partial<SeriesOut> = {}): SeriesOut => ({ x: [], byId: new Map(), loading: false, ...o })
const FIXED = ['km2', 'provinces', 'lat', 'lon']

/** What to ask the server for: values of MEIOU's own log (every iteration), and values of provinces, which it combines. */
interface Plan { node?: Node; error?: string; /** The names of the keys are still on their way. */ wait?: boolean; ask: { scope: ColScope | 'world'; keys: string[] }[] }
export function plan(s: SeriesSpec, keys: Map<string, KeyInfo>): Plan {
  const no = (error?: string): Plan => ({ ask: [], error })
  if (!s.expr) return no('Choose a key')
  // before the list of keys has arrived nothing can be said about a key, least of all that it does not exist
  if (!keys.size || (keys.size === FIELDS.length && keys.has('km2'))) return { ask: [], wait: true }
  try {
    const node = parse(s.expr)
    let agg = ''
    walk(node, x => { if (x.t === 'call' && /^(sum|mean|avg|median|stdev|count|lowest|highest|rank|share)$/.test(x.fn)) agg = `${x.fn}()`; if (x.t === 'id' && (x.side || x.iter != null)) agg = `${x.side ? `${x.side}.` : ''}${x.name}` })
    if (agg) return no(`No course over the iterations for a formula with ${agg}`)
    const S = s.side, ask = new Map<ColScope | 'world', string[]>(), put = (scope: ColScope | 'world', k: string) => (ask.get(scope) ?? ask.set(scope, []).get(scope)!).push(k)
    if (!S) return no()
    for (const k of new Set(refs(node).map(r => r.name))) {
      if (FIXED.includes(k)) continue
      const log = S.world.keys.has(k), info = keys.get(k)
      if (s.scope === 'world' && log) { put('world', k); continue }
      if (log && !info) return no(`${k} only exists for the whole world`)
      if (!info) { const c = closest(k, keys.keys()); return no(`Unknown key "${k}"${c ? `. Did you mean ${c}?` : ''}`) }
      if (s.scope === 'country' && !S.province.has(k) && S.country.has(k)) { if (S.keptCountry && !S.keptCountry.has(k)) return no(`${k} is only kept for the end of this run`); put('country', k) }
      else if (S.kept && !S.kept.has(k)) return no(`${k} is only kept for the end of this run`)
      else put(s.scope === 'world' ? 'everything' : s.scope === 'country' ? 'owner' : s.scope, k)
    }
    return { node, ask: [...ask].map(([scope, keys]) => ({ scope, keys })) }
  } catch (e) { return no((e as Error).message) }
}

/** Courses of formulas over the iterations. The server combines the provinces, the formula is applied to every seed by itself, the median comes last. */
export function useSeries(specs: SeriesSpec[], keys: Map<string, KeyInfo>, world: World | undefined): SeriesOut[] {
  const plans = useMemo(() => specs.map(s => plan(s, keys)), [specs.map(s => `${s.side?.run.id}${s.side?.run.iter}${s.side?.run.state}${s.side?.kept?.size ?? ''}/${s.side?.iters.length ?? ''}${s.scope}${s.ids.join()}${s.expr}`).join('|'), keys]) // eslint-disable-line react-hooks/exhaustive-deps
  const jobs = useMemo(() => plans.flatMap((p, i) => p.ask.map(a => ({ ...a, i }))), [plans])
  const res = useQueries({
    queries: jobs.map(a => {
      const s = specs[a.i], r = s.side!.run, ids = a.scope === 'world' ? [] : a.scope === 'everything' ? ['world'] : s.ids
      return { queryKey: ['series', r.id, r.state === 'done' ? 'done' : Math.floor(r.iter / 10), a.scope, ids.join(), a.keys.join()], queryFn: () => api.series(r.id, a.scope, ids, a.keys, isEnsemble(r)), enabled: a.scope === 'world' || ids.length > 0, staleTime: Infinity }
    }),
  }), stamp = res.map(r => `${r.dataUpdatedAt}${r.status}`).join()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  return useMemo(() => specs.map((s, i) => {
    const got = res.filter((_, k) => jobs[k].i === i), bad = got.find(r => r.error)
    if (plans[i].wait) return none({ loading: true })
    if (plans[i].error || !s.side) return none({ error: plans[i].error })
    if (bad) return none({ error: (bad.error as Error).message })
    if (got.some(r => !r.data)) return none({ loading: got.some(r => r.isFetching) })
    return combined(s, plans[i], got.map(r => r.data!), world)
  }), [stamp, plans, world])
}

export function combined(s: SeriesSpec, p: Plan, data: SeriesResult[], world: World | undefined): SeriesOut {
  const S = s.side!
  if (!world || (s.scope !== 'world' && !s.ids.length)) return none({ loading: !world })
  const ids: (string | number)[] = s.scope === 'world' ? ['world'] : s.ids, all = world.rows('province'), rows = s.scope === 'world' ? null : world.rows(s.scope as GeoScope)
  // provinces are recorded less often than the log of the world: their iterations are those of the course
  const x = p.ask.length ? data[Math.max(0, p.ask.findIndex(a => a.scope !== 'world'))].iters : S.iters
  const byId = new Map<string | number, Float64Array>(), bands = new Map<string | number, { lo: Float64Array; hi: Float64Array }>()
  try {
    ids.forEach((id, j) => {
      const at = rows?.index.get(s.scope === 'province' ? +id : id), fixed = (k: string) => (rows && at != null ? rows.num[k][at] : k === 'lat' || k === 'lon' ? NaN : all.num[k].reduce((a, b) => a + (b || 0), 0))
      // [key][seed][iteration]
      const got = new Map<string, Float64Array[]>()
      data.forEach((d, n) => { const pos = new Map(d.iters.map((v, i) => [v, i])); for (const k of p.ask[n].keys) { const o = d.series.find(q => q.key === k && (p.ask[n].scope === 'world' || p.ask[n].scope === 'everything' || String(q.id) === String(id))); if (o) got.set(k, (o.seeds ?? [o.values]).map(v => Float64Array.from(x, i => v[pos.get(i) ?? -1] ?? NaN))) } })
      const count = Math.min(...[...got.values()].map(v => v.length), got.size ? Infinity : 1), out: Float64Array[] = []
      for (let m = 0; m < count; m++) {
        const cols = new Map([...got].map(([k, v]) => [k, v[m]]))
        unsetAsZero([...cols.values()])
        out.push(evaluate(p.node!, { n: x.length, column: c => cols.get(c.name) ?? new Float64Array(x.length).fill(FIXED.includes(c.name) ? fixed(c.name) : NaN) }))
      }
      if (out.length > 1) { const b = bandOf(out); byId.set(id, b.mid); bands.set(id, b) } else byId.set(id, out[0])
      void j
    })
  } catch (e) { return none({ error: (e as Error).message }) }
  return { x, byId, bands: bands.size ? bands : undefined, loading: false }
}
