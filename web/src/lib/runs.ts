import type { Run } from '../api/types'

/** MEIOU's own newest version. */
export const HOME = 'remote:MEIOU-and-Taxes:v3.0-dev'
/** Prices have settled. */
const SETTLED = 350
/** What a fresh visit shows: the newest pinned run, else the newest settled run of v3.0-dev as it is, else the newest one. runs: the newest first. */
export function defaultRun(runs: Run[] | undefined): Run | undefined {
  const d = runs?.filter(r => r.state === 'done')
  return d?.find(r => r.pinned) ?? d?.find(r => r.ref === HOME && r.iters >= SETTLED && !r.overrides.length && !r.climate && !r.ingame && !r.save) ?? d?.[0]
}
