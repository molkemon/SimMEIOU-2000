import type { Run } from '../api/types'

/** Where two runs stand beside each other: a and b are the iterations whose values are shown. common: the last one that both have. */
export interface Lengths { a: number; b: number; common: number; /** They are not of the same iteration. */ uneven: boolean; /** One of them is still being calculated. */ going: boolean }
type R = Pick<Run, 'iter' | 'state' | 'save'>
/** null: there are not two runs, or one of them is a saved game, which knows no iterations. iter: the chosen iteration, null for the end of each. */
export function lengths(a: R | undefined, b: R | undefined, iter: number | null = null): Lengths | null {
  if (!a || !b || a.save || b.save) return null
  const at = (r: R) => Math.min(iter ?? r.iter, r.iter), x = at(a), y = at(b)
  return { a: x, b: y, common: Math.min(a.iter, b.iter), uneven: x !== y, going: [a, b].some(r => r.state === 'queued' || r.state === 'running') }
}
/** Two runs may be held against each other at their ends: a table of runs asks this for every line. */
export const alike = (a: R | undefined, b: R | undefined) => { const l = lengths(a, b); return !l || !l.uneven }
/** “A at 60, B at 350”, for the head of a column or the end of a time line. */
export const lengthsText = (l: Lengths) => `A at ${l.a}, B at ${l.b}`
