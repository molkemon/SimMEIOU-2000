import { useMemo } from 'react'
import { isFilter, parse } from '../lib/expr'
import { type Hint, type Names, plainWords, whyNone } from '../lib/nomatch'
import { type Ctx, outcome, type Rows, useColumnVersion, type World } from './data'

export interface Mask { keep: Uint8Array | null; count: number; error?: string; /** Nothing matches: why. */ hint?: Hint }
const names = new WeakMap<World, Map<string, string[]>>()
/** Every name a filter can ask for. */
export function namesOf(w: World): Names {
  const memo = names.get(w) ?? names.set(w, new Map()).get(w)!, p = w.rows('province')
  return { of: f => memo.get(f) ?? memo.set(f, [...new Set(p.text[f] ?? [])].filter(Boolean)).get(f)!, countries: w.countries }
}
const why = (t: string, w: World): Hint | undefined => { try { return whyNone(t, namesOf(w)) } catch { return } }
/** A condition (Land_Soil > 1 and region = "France") or plain words found in any name of the row. */
export function useFilter(text: string, rows: Rows | undefined, ctx: Ctx | null): Mask {
  const v = useColumnVersion()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  return useMemo(() => {
    const t = text.trim()
    if (!t || !rows) return { keep: null, count: rows?.n ?? 0 }
    const keep = new Uint8Array(rows.n)
    let count = 0
    if (isFilter(t)) {
      if (!ctx) return { keep: null, count: rows.n }
      try {
        const o = outcome(parse(t), ctx.sides.a ? 'A' : 'B', ctx)
        if (o.error) return { keep: null, count: rows.n, error: o.error }
        if (!o.values) return { keep: null, count: rows.n }
        o.values.forEach((x, i) => { if (x > 0 || x < 0) { keep[i] = 1; count++ } })
      } catch (e) { return { keep: null, count: rows.n, error: (e as Error).message } }
    } else {
      const w = plainWords(t).toLowerCase().split(/\s+/), f = ['name', 'owner', 'area', 'region', 'superregion', 'trade_node', 'culture', 'religion'].map(k => rows.text[k])
      for (let i = 0; i < rows.n; i++) { const s = `${rows.ids[i]} ${f.map(c => c[i]).join(' ')}`.toLowerCase(); if (w.every(x => s.includes(x))) { keep[i] = 1; count++ } }
    }
    return { keep, count, ...(!count && ctx && { hint: why(t, ctx.world) }) }
  }, [text, rows, ctx, v])
}
