import { useMemo, useRef } from 'react'
import type { GeoScope } from '../api/types'
import type { Agg } from '../lib/keys'
import { change } from '../lib/movers'
import { TEXT_FIELDS } from '../lib/keys'
import { categoryColor, palette, type RGB } from '../lib/palettes'
import { autoDomain, guessScale, makeScale, type Scale, type ScaleKind, sortedFinite } from '../lib/scales'
import { colours } from '../state/colours'
import { type Ctx, type Rows, type Sides, usePairs, type World } from '../state/data'

/** How strongly a province shows whose difference is only noise. Land without any value has no colour at all. */
export const FAINT = 0.32
export type Mode = 'a' | 'b' | 'diff' | 'ratio' | 'swipe'
export interface View { rows: Rows; a?: Float64Array; b?: Float64Array; shown?: Float64Array; category?: string[]; error?: string; loading: boolean }
export interface Paint { scale: Scale; pal: Uint8Array; palName: string; /** Changes with the colours, for things that are painted only when something is new. */ stamp: string; kind: ScaleKind; domain: [number, number] }

const hexRgb = (h: string): RGB => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)) as RGB
export const isCategory = (v: string) => v !== 'name' && (TEXT_FIELDS as readonly string[]).includes(v)
/** Keys are only words, anything else is a formula that deserves its own name. */
export function compare(a: Float64Array | undefined, b: Float64Array | undefined, mode: Mode): Float64Array | undefined {
  if (mode === 'a' || mode === 'swipe') return a
  if (mode === 'b') return b
  if (!a || !b) return
  return Float64Array.from(a, (x, i) => (mode === 'diff' ? b[i] - x : 100 * change(x, b[i])))
}

/** Values of the chosen measure per row. While new ones load the old ones stay. */
export function useView(world: World | undefined, expr: string, scope: GeoScope, agg: Agg | null, sides: Sides, iter: number | null, mode: Mode, keys: Ctx['keys']): View | null {
  const rows = world?.rows(scope)
  const ctx = useMemo<Ctx | null>(() => (world && rows && keys.size > 30 && (sides.a || sides.b) ? { world, rows, agg, sides, iter, keys } : null), [world, rows, agg, sides, iter, keys])
  const cat = isCategory(expr), pair = usePairs([cat || !expr ? '0' : expr], ctx)[0], last = useRef<View | null>(null)
  return useMemo(() => {
    if (!world || !rows) return null
    if (cat) return (last.current = { rows, category: rows.text[expr], loading: false })
    const need = mode === 'a' ? [pair.a] : mode === 'b' ? [pair.b] : [pair.a, pair.b], error = need.map(x => x?.error).find(Boolean) ?? (need.includes(null) ? 'Choose a run B to compare' : undefined)
    if (error) return { rows, error, loading: false }
    if (need.some(x => x?.loading)) return last.current?.rows === rows && !last.current.category ? { ...last.current, loading: true } : { rows, loading: true }
    const a = pair.a.values, b = pair.b?.values
    return (last.current = { rows, a, b, shown: compare(a, b, mode), loading: false })
  }, [world, rows, cat, expr, pair, mode])
}

export interface PaintOptions { kind: ScaleKind | 'auto'; /** Empty: the general colours of this browser. */ pal: string; rev: boolean; lo: number | null; hi: number | null; dark: boolean; guess?: 'log' | 'linear' }
export function usePaint(v: View | null, mode: Mode, o: PaintOptions): Paint | null {
  const general = colours.use()
  return useMemo(() => {
    if (!v?.shown) return null
    const cmp = mode === 'diff' || mode === 'ratio', data = mode === 'swipe' && v.a && v.b ? Float64Array.from([...v.a, ...v.b]) : v.shown, sorted = sortedFinite(data)
    const kind = o.kind !== 'auto' ? o.kind : cmp ? 'diverging' : o.guess ?? guessScale(sorted), auto = autoDomain(sorted, kind), domain: [number, number] = [o.lo ?? auto[0], o.hi ?? auto[1]]
    const wantDiv = kind === 'diverging', palName = o.pal || (wantDiv ? general.diff : general.seq), rev = o.rev !== (!o.pal && wantDiv && general.swap)
    return { kind, domain, palName, stamp: `${palName}${rev}`, scale: makeScale(kind, domain[0], domain[1], sorted), pal: palette(palName, o.dark, rev) }
  }, [v, mode, o.kind, o.pal, o.rev, o.lo, o.hi, o.dark, o.guess, general.diff, general.swap, general.seq])
}

/** Colours per province for the renderer. */
export function fillOf(v: View, data: Float64Array | undefined, p: Paint | null, slots: number, world: World, expr: string, dark: boolean, opacity?: (row: number) => number): Uint8Array {
  const out = new Uint8Array(slots * 4), { rows } = v
  if (v.category) {
    const memo = new Map<string, RGB>(), col = categoryColors(world, expr, dark)
    for (let r = 0; r < rows.n; r++) {
      const k = v.category[r]
      if (!k) continue
      let c = memo.get(k)
      if (!c) memo.set(k, (c = col(k)))
      for (const id of rows.members[r]) out.set([...c, 255], id * 4)
    }
  } else if (data && p) for (let r = 0; r < rows.n; r++) {
    const t = p.scale.t(data[r])
    if (Number.isNaN(t)) continue
    const i = Math.round(t * 255) * 3, a = opacity ? Math.round(255 * opacity(r)) : 255
    for (const id of rows.members[r]) { const o = id * 4; out[o] = p.pal[i]; out[o + 1] = p.pal[i + 1]; out[o + 2] = p.pal[i + 2]; out[o + 3] = a }
  }
  return out
}
export function categoryColors(world: World, field: string, dark: boolean): (name: string) => RGB {
  const m = new Map<string, string>()
  if (field === 'owner') for (const c of world.countries) m.set(c.tag, c.color)
  else for (const g of Object.values(world.groups[field] ?? {})) if (g.color) m.set(g.name, g.color)
  return k => { const h = m.get(k); if (!h) return categoryColor(k, dark); const c = hexRgb(h); return dark ? (c.map(x => Math.round(x * 0.78 + 8)) as RGB) : (c.map(x => Math.round(x * 0.8 + 45)) as RGB) }
}
