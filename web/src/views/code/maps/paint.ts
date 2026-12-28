import { hex } from '../../../lib/colour'
import type { Code, Fn } from '../../../lib/code'
import { isWrite } from '../../../lib/code'
import { isKey, kindAt, type Mark, MARKS } from '../../../lib/codeland'
import { perYear } from '../../../lib/codesearch'
import { cssAt, type LineSet, palette, SERIES } from '../../../lib/palettes'

/** What the colour of a function or key says on the map, and what its size says. */
export type ColorBy = 'plain' | 'cost' | 'kind' | 'calls'
export type SizeBy = 'defs' | 'keys' | 'calls' | 'cost'
export interface Paint { of: (m: Mark) => string; legend: { color: string; label: string; /** Number of the shape (gl.ts). */ shape?: number }[]; ramp?: { css: string; lo: number; hi: Fn } }

/** Number of a colour in the chosen set; without one it is a grey: what is shown to the player and calculates nothing. */
const AT = [0, 1, 5, 4, 3], GREY = [['#9db0b7', '#566b73'], ['#60757d', '#8b9ca2'], ['#7d9199', '#6d8188']] as const
/** Only effects and triggers need somebody who calls them; the rest is started by the game. */
export const orphan = (f: Fn) => !f.callers.length && !f.elsewhere && (f.kind === 'effect' || f.kind === 'trigger')
/** ms in a game year, without what it calls. What has only a time per run has no place on a scale of years. */
export const costOf = (f: Fn) => perYear(f.cost, true) || null
export const hasCost = (code: Code) => !!code.cost && code.fns.some(f => costOf(f))
/** A key that nothing reads, written or not. */
const unread = (m: Mark) => isKey(m) && m.touches.every(t => isWrite(t.op))

export function painter(marks: Mark[], by: ColorBy, dark: boolean, lines: LineSet = SERIES): Paint {
  const t = dark ? 0 : 1, [soft, quiet, mid] = GREY.map(g => g[t])
  if (by === 'plain') return { of: () => mid, legend: [] }
  if (by === 'kind') {
    const c = MARKS.map((_, i) => (i < 5 ? lines[AT[i]][t] : [soft, quiet, mid][i - 5])), on = new Set(marks.map(kindAt))
    return { of: m => c[kindAt(m)], legend: MARKS.map((label, i) => ({ color: c[i], label, shape: i })).filter(l => on.has(l.shape)) }
  }
  const faint = dark ? '#41555d' : '#b4c1c4'
  if (by === 'calls') { const bad = lines[4][t]; return { of: m => ((isKey(m) ? unread(m) : orphan(m)) ? bad : isKey(m) || m.callers.length || m.elsewhere ? faint : soft), legend: [{ color: bad, label: 'nothing found that calls or reads it' }, { color: soft, label: 'started by the game or by the interface' }, { color: faint, label: 'in use' }] } }
  const l = marks.filter((m): m is Fn => !isKey(m) && !!costOf(m)).sort((a, b) => costOf(a)! - costOf(b)!), top = l[l.length - 1], hi = top ? costOf(top)! : 1, lo = Math.max(hi / 1e4, l.length ? costOf(l[Math.floor(l.length * 0.05)])! : 0), p = palette('ember', dark), at = (x: number) => 0.12 + 0.88 * Math.min(1, Math.max(0, Math.log(x / lo) / Math.log(hi / lo || Math.E)))
  return { of: m => { const x = isKey(m) ? null : costOf(m); return x ? cssAt(p, at(x)) : faint }, legend: [{ color: faint, label: 'keys, and what has no known time in a year' }], ...(top && { ramp: { css: `linear-gradient(to right, ${[0, 0.25, 0.5, 0.75, 1].map(x => cssAt(p, 0.12 + 0.88 * x)).join(',')})`, lo, hi: top } }) }
}
/** From 0.5 to 1. A key has no callers and no time of its own: there it counts who uses it. */
export function sizeOf(m: Mark, by: SizeBy): number {
  if (by === 'defs') return 0.86
  if (by === 'cost') { const c = isKey(m) ? 0 : costOf(m) ?? 0; return 0.5 + 0.5 * Math.min(1, Math.log1p(c * 20) / Math.log1p(4000)) }
  const n = by === 'calls' && !isKey(m) ? m.callers.length : m.touches.length
  return 0.55 + 0.45 * Math.min(1, Math.log1p(n) / Math.log1p(80))
}
const rgbOf = new Map<string, [number, number, number]>()
/** '#rrggbb' or 'rgb(…)' as three bytes. */
export function rgb(c: string): [number, number, number] { let r = rgbOf.get(c); if (!r) rgbOf.set(c, (r = (c[0] === '#' ? hex(c) : c.match(/\d+/g)!.slice(0, 3).map(Number)) as [number, number, number])); return r }
