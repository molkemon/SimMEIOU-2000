import type { Check } from '../api/types'

export type Mark = Check['status'] | 'early'
/** What a check really says. Expected ranges come from settled sims: a short run that still moves is not wrong, it is too early. */
export const markOf = (c: Check): Mark => (c.early && (c.status === 'bad' || c.status === 'warn') ? 'early' : c.status)
/** The same beside another run. Outside the range where a run of the same length is inside: that is no matter of time, so it counts. */
export const markBeside = (c: Check, other: Check | undefined, alike: boolean): Mark => (alike && c.early && c.status === 'bad' && (other?.status === 'ok' || other?.status === 'warn') ? 'bad' : markOf(c))
/** A line that is wrong in every sim of MEIOU since a commit: the reason names the day, the commit and the value it has had since. Another value is something new. */
export function knownSince(c: Check): { date: string; sha: string } | null {
  const m = /until (\d{4}-\d\d-\d\d)[,.;]? ?(?:about )?([\d.]+)(?: to ([\d.]+))?.{0,12}? in (?:every|the) sims? since ([0-9a-f]{9})/.exec(c.why ?? '')
  if (!m || c.status !== 'bad' || typeof c.value !== 'number') return null
  const lo = +m[2], hi = +(m[3] ?? m[2])
  return c.value >= lo * 0.85 && c.value <= hi * 1.15 ? { date: m[1], sha: m[4] } : null
}
/** “20 December 2026” */
export const longDay = (d: string) => new Date(`${d}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
/** Checks that are wrong in one run and not in the other. */
export const newlyWrong = (l: Check[], old: Check[], alike: boolean) => { const was = new Map(old.map(c => [c.id, c])); return l.filter(c => { const o = was.get(c.id); return o && markBeside(c, o, alike) === 'bad' && o.status !== 'bad' }) }
