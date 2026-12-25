import type { Check } from '../api/types'

export type Mark = Check['status'] | 'early'
/** What a check really says. Expected ranges come from settled sims: a short run that still moves is not wrong, it is too early. */
export const markOf = (c: Check): Mark => (c.early && (c.status === 'bad' || c.status === 'warn') ? 'early' : c.status)
/** The same beside another run. Outside the range where a run of the same length is inside: that is no matter of time, so it counts. */
export const markBeside = (c: Check, other: Check | undefined, alike: boolean): Mark => (alike && c.early && c.status === 'bad' && (other?.status === 'ok' || other?.status === 'warn') ? 'bad' : markOf(c))
/** Checks that are wrong in one run and not in the other. */
export const newlyWrong = (l: Check[], old: Check[], alike: boolean) => { const was = new Map(old.map(c => [c.id, c])); return l.filter(c => { const o = was.get(c.id); return o && markBeside(c, o, alike) === 'bad' && o.status !== 'bad' }) }
