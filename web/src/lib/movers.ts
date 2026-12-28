import { signed, signedPct } from './format'

/** The relative change, with the sign of the difference also where the first value is negative. From nothing there is none. */
export const change = (a: number, b: number) => (a === 0 ? NaN : (b - a) / Math.abs(a))
/** A difference of two percentages. */
export const points = (d: number) => (Math.abs(d) >= 0.01 ? `${signed(Number(d.toFixed(Math.abs(d) < 1 ? 2 : 1)))} points` : d ? 'under 0.01 points' : '0 points')
/** The change from a to b in the words that suit the unit: what is a percentage already changes in points, everything else in percent. */
export const changeText = (a: number | null | undefined, b: number | null | undefined, unit?: string): string => (a == null || b == null || Number.isNaN(a) || Number.isNaN(b) ? '–' : unit === '%' ? points(b - a) : a === 0 ? signed(b - a) : signedPct(change(a, b)))

export interface Mover { i: number; d: number }
export interface Moved { up: Mover[]; down: Mover[]; /** Rows that had almost nothing in A: a large percentage of a tiny value says little. */ faint: Mover[]; faintTotal: number; /** Rows that had nothing at all in A. */ born: Mover[]; bornTotal: number; /** Value below which a base counts as almost nothing. */ limit: number; max: number }
const MOST = 12, FEW = 5

/** The largest changes in both directions. Nothing is left out in silence: in percent, tiny and empty starting values stand in a list of their own. */
export function movers(a: ArrayLike<number>, b: ArrayLike<number>, by: 'diff' | 'ratio', show: (i: number) => boolean = () => true): Moved {
  const l: Mover[] = [], faint: Mover[] = [], born: Mover[] = [], n = Math.min(a.length, b.length)
  let limit = 0
  if (by === 'ratio') { const s = Array.from(a, Math.abs).filter(v => v > 0 && Number.isFinite(v)).sort((x, y) => x - y); limit = (s[s.length >> 1] ?? 0) / 100 }
  for (let i = 0; i < n; i++) {
    const x = b[i] - a[i]
    if (!Number.isFinite(x) || x === 0 || !show(i)) continue
    if (by === 'diff') l.push({ i, d: x })
    else if (a[i] === 0) born.push({ i, d: x })
    else (Math.abs(a[i]) < limit ? faint : l).push({ i, d: change(a[i], b[i]) })
  }
  l.sort((x, y) => y.d - x.d)
  const size = (x: Mover, y: Mover) => Math.abs(b[y.i] - a[y.i]) - Math.abs(b[x.i] - a[x.i]), up = l.filter(x => x.d > 0).slice(0, MOST), down = l.filter(x => x.d < 0).slice(-MOST).reverse()
  return { up, down, faint: [...faint].sort(size).slice(0, FEW), faintTotal: faint.length, born: [...born].sort(size).slice(0, FEW), bornTotal: born.length, limit, max: Math.max(...[...up, ...down].map(x => Math.abs(x.d)), 1e-12) }
}
