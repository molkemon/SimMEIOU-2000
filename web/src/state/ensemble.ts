import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { api } from '../api'
import type { KeyInfo, Run } from '../api/types'
import { parse, refs } from '../lib/expr'
import { signals, signalsBy } from '../lib/signal'
import { type Ctx, isEnsemble, outcome, outcomes, seedCount, seedsOf, type Side, useColumnVersion, useRuns, useSideOf, type World } from './data'
import { useSeries } from './series'

/**
 * The runs whose spread stands in for the dice where one side has a single seed. Always the same choice: what somebody chose; else a side that has several
 * seeds itself; else an unchanged version, first of the same source, then of the same length, then the oldest. A run with changed numbers never serves:
 * then a verdict of yesterday would be another one today.
 */
export function referenceFor(a: Run, b: Run, runs: Run[], chosen?: Run | null): Run | undefined {
  if (chosen) return chosen
  const side = [a, b].find(r => isEnsemble(r) && r.state === 'done' && seedCount(r) >= 3)
  if (side) return side
  const far = (r: Run) => Math.min(Math.abs(r.iters - a.iters), Math.abs(r.iters - b.iters)), same = (r: Run) => Number(r.ref !== a.ref) + Number(r.ref !== b.ref && r.ref !== a.ref)
  return runs.filter(r => isEnsemble(r) && r.state === 'done' && seedCount(r) >= 3 && !r.overrides.length && !r.climate).sort((x, y) => same(x) - same(y) || far(x) - far(y) || x.created.localeCompare(y.created))[0]
}
export interface Judged { /** Per expression, per row: 0 unknown, 1 noise, 2 weak, 3 clear. */ of: (Uint8Array | null)[]; basis: 'paired' | 'seeds' | 'reference' | 'length' | 'none'; /** The run whose spread was borrowed. */ from?: Run; text: string; loading: boolean }

/** Which differences between run A and run B are more than the dice? See lib/signal.ts for the rule. */
export function useSignals(exprs: string[], ctx: Ctx | null): Judged {
  const a = ctx?.sides.a?.run, b = ctx?.sides.b?.run, runs = useRuns().data, chosen = useQuery({ queryKey: ['baseline'], queryFn: () => api.baseline(), staleTime: 300_000 }).data
  const ref = useMemo(() => (!a || !b || (isEnsemble(a) && isEnsemble(b)) ? undefined : referenceFor(a, b, runs ?? [], chosen)), [a, b, runs, chosen])
  const base = useSideOf(ref), v = useColumnVersion(), key = exprs.join('\u0001')
  return useMemo(() => {
    const no: Judged = { of: exprs.map(() => null), basis: 'none', text: 'One throw of the dice per run: how much of this is luck is not known.', loading: false }
    if (!ctx || !a || !b) return { ...no, text: 'Waiting for the values.', loading: true }
    if (a.iters !== b.iters && ctx.iter == null) return { ...no, basis: 'length', text: `The runs have different lengths, ${a.iters} and ${b.iters} iterations. A difference can come from that alone, so it is not judged.` }
    const both = isEnsemble(a) && isEnsemble(b)
    if (!both && !base) return { ...no, loading: !!ref, text: ref ? 'Loading the single runs' : no.text }
    let loading = false
    const each = (e: string, s: Side) => { const o = outcomes(parse(e), 'A', { ...ctx, sides: { a: s } }); if (o.loading) loading = true; return o.seeds }, paired = both && seedsOf(a) === seedsOf(b)
    const of = exprs.map(e => {
      try {
        if (refs(parse(e)).some(r => r.side)) return null
        if (both) { const x = each(e, ctx.sides.a!), y = each(e, ctx.sides.b!); return x && y ? signals(x, y, paired && x.length === y.length, ctx.rows.n) : null }
        const f = each(e, base!), x = outcome(parse(e), 'A', ctx), y = outcome(parse(e), 'B', ctx)
        if (x.loading || y.loading) loading = true
        return x.values && y.values && f ? signalsBy(x.values, y.values, f, ctx.rows.n) : null
      } catch { return null }
    })
    const other = both ? [] : [ref!.iters !== a.iters && ref!.iters !== b.iters && `${ref!.iters} iterations`, ref!.ref !== a.ref && ref!.ref !== b.ref && 'another version'].filter(Boolean), odd = other.length ? ` (${other.join(', ')})` : ''
    return { of, loading, basis: both ? (paired ? 'paired' : 'seeds') : 'reference', from: ref, text: both ? `Judged by ${seedCount(a)} and ${seedCount(b)} seeds${paired ? ', paired' : ''}.` : `One throw of the dice on a side, so luck is measured elsewhere: by how far the seeds of “${ref!.name}”${odd} lie apart.` }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, ctx, a, b, base, v])
}

export interface Course { x: number[]; values: number[]; band?: { lo: Float64Array; hi: Float64Array }; error?: string; loading: boolean }
/** World courses of formulas for one run. For an ensemble the median of its runs with their spread. */
export function useCourses(side: Side | undefined, exprs: string[], keys: Map<string, KeyInfo>, world: World | undefined): Course[] {
  const out = useSeries(exprs.map(expr => ({ side, scope: 'world' as const, ids: [], expr })), keys, world)
  return useMemo(() => out.map(o => ({ x: o.x, values: [...(o.byId.get('world') ?? [])], band: o.bands?.get('world'), error: o.error, loading: o.loading })), [out])
}
