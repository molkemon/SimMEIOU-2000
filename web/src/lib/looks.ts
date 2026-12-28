import { known } from './palettes'
import type { ScaleKind } from './scales'

/** How somebody wants to see one value. What is missing is automatic. */
export interface Look { sc?: ScaleKind; pal?: string; rev?: boolean; dom?: [number, number] }
/** A value by itself and the difference of two runs have looks of their own. Points and percent share theirs, but never the ends of the scale. */
interface Kept { plain?: Look; diff?: Look; /** Ends in percent. */ pct?: [number, number] }
/** Formula and look, the last used one at the end. */
export type Memory = readonly (readonly [string, Kept])[]
export type LookMode = 'a' | 'b' | 'diff' | 'ratio' | 'swipe'

/** Enough for years of looking around, and far from what a browser stores for a page. */
const MOST = 300, LETTERS = 60_000, LONGEST = 1500
const KINDS: readonly string[] = ['linear', 'log', 'quantile', 'diverging'] satisfies ScaleKind[]
const ends = (x: unknown): [number, number] | undefined => (Array.isArray(x) && x.length === 2 && x.every(v => typeof v === 'number' && Number.isFinite(v)) ? [x[0], x[1]] : undefined)
export function cleanLook(x: unknown): Look {
  const r = (x && typeof x === 'object' ? x : {}) as Record<string, unknown>, dom = ends(r.dom)
  return { ...(typeof r.sc === 'string' && KINDS.includes(r.sc) && { sc: r.sc as ScaleKind }), ...(typeof r.pal === 'string' && known(r.pal) && { pal: r.pal }), ...(r.rev === true && { rev: true }), ...(dom && { dom }) }
}
const some = (o: object) => Object.keys(o).length > 0
function cleanKept(x: unknown): Kept {
  const r = (x && typeof x === 'object' ? x : {}) as Record<string, unknown>, plain = cleanLook(r.plain), diff = cleanLook(r.diff), pct = ends(r.pct)
  return { ...(some(plain) && { plain }), ...(some(diff) && { diff }), ...(pct && { pct }) }
}
/** Whatever was found in the browser: what makes no sense is left out, the rest stays. */
export function cleanMemory(x: unknown): Memory {
  const m = new Map<string, Kept>()
  if (Array.isArray(x)) for (const e of x) if (Array.isArray(e) && typeof e[0] === 'string' && e[0] && e[0].length <= LONGEST) { const k = cleanKept(e[1]); m.delete(e[0]); if (some(k)) m.set(e[0], k) }
  return cut([...m])
}
function cut(l: [string, Kept][]): Memory {
  let from = Math.max(0, l.length - MOST), n = 2
  for (let i = l.length - 1; i >= from; i--) if ((n += JSON.stringify(l[i]).length + 1) > LETTERS) { from = i + 1; break }
  return from ? l.slice(from) : l
}
const isDiff = (m: LookMode) => m === 'diff' || m === 'ratio'
export function recall(m: Memory, expr: string, mode: LookMode): Look {
  const k = m.find(e => e[0] === expr)?.[1]
  if (!k) return {}
  if (mode !== 'ratio') return (isDiff(mode) ? k.diff : k.plain) ?? {}
  const { dom: _, ...l } = k.diff ?? {}
  return { ...l, ...(k.pct && { dom: k.pct }) }
}
export function remember(m: Memory, expr: string, mode: LookMode, look: Look): Memory {
  if (!expr || expr.length > LONGEST) return m
  const was = m.find(e => e[0] === expr)?.[1] ?? {}, l = cleanLook(look), { dom, ...rest } = l, points = was.diff?.dom
  const now = mode === 'ratio' ? { ...was, diff: { ...rest, ...(points && { dom: points }) }, pct: dom } : isDiff(mode) ? { ...was, diff: l } : { ...was, plain: l }
  const k = cleanKept(now), others = m.filter(e => e[0] !== expr).map(e => [e[0], e[1]] as [string, Kept])
  return cut(some(k) ? [...others, [expr, k]] : others)
}
/** How many values show themselves in this palette. */
export const usedBy = (m: Memory, pal: string) => m.filter(([, k]) => k.plain?.pal === pal || k.diff?.pal === pal).length
/** An own palette was changed: every value that uses it follows. */
export const repaint = (m: Memory, from: string, to: string): Memory => m.map(([v, k]) => { const f = (l?: Look) => (l?.pal === from ? { ...l, pal: to } : l); return [v, cleanKept({ ...k, plain: f(k.plain), diff: f(k.diff) })] as const })

// --- the same in the address
type Params = Record<string, string | null | undefined>
/** What the address says, or nothing if it says nothing. "sc=auto" alone says: everything automatic. */
export function fromParams(p: Params): Look | null {
  if (p.sc == null && p.pal == null && p.rev == null && p.dom == null) return null
  const dom = p.dom?.split(',').map(x => (x.trim() ? Number(x) : NaN))
  return cleanLook({ sc: p.sc, pal: p.pal, rev: p.rev === '1', dom })
}
export const toParams = (l: Look): Record<'sc' | 'pal' | 'rev' | 'dom', string | null> => ({ sc: l.sc ?? null, pal: l.pal ?? null, rev: l.rev ? '1' : null, dom: l.dom ? l.dom.map(x => Number(x.toPrecision(7))).join(',') : null })
export const sameLook = (a: Look, b: Look) => JSON.stringify(toParams(a)) === JSON.stringify(toParams(b))
/** Parts of the address that belong to the value on the map: another value, or the difference instead of the value, starts without them. */
export const OF_VALUE = ['sc', 'pal', 'rev', 'dom', 'br'] as const
const group = (m?: string | null) => (m === 'diff' || m === 'ratio' ? m : '')
export const otherValue = (now: Params, next: Params) => ('v' in next && (next.v ?? '') !== (now.v ?? '')) || ('m' in next && group(next.m) !== group(now.m))
