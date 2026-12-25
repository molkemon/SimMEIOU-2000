import type { Override, Run, RunSpec } from '../api/types'
import { store } from './store'

/** The run being built. Kept in the browser, so nothing is lost on a reload. */
export interface Draft { name: string; ref: string; iters: number; seed: number; seeds: number; patches: string[] | null; changes: Record<string, { op: Override['op']; value: number }>; notes: string; every: number; finalise: boolean; rulers?: number; base_run?: string; climate?: string; /** Keys whose course over the iterations is kept too. */ also?: string[]; /** null or missing: as this person's settings say */ visibility?: 'private' | 'shared' }
export const EMPTY: Draft = { name: '', ref: '', iters: 350, seed: 1, seeds: 1, patches: null, changes: {}, notes: '', every: 10, finalise: true }
export const draft = store<Draft>(EMPTY, { key: 'simmeiou-draft', pick: s => s })

export function change(target: string, value: number | null, op: Override['op'] = 'set', def?: number) {
  draft.set(s => {
    const c = { ...s.changes }
    if (value == null || (op === 'set' && value === def) || (op === 'scale' && value === 1)) delete c[target]; else c[target] = { op, value }
    return { changes: c }
  })
}
export const specOf = (d: Draft, patches: string[], name: string): RunSpec => ({
  name, ref: d.ref, iters: d.iters, seed: d.seed, ...(d.seeds > 1 && { seeds: d.seeds }), patches: d.patches ?? patches, overrides: Object.entries(d.changes).map(([target, c]) => ({ target, ...c })), finalise: d.finalise,
  record: { province_every: d.every, ...(d.also?.length && { also: d.also }) }, ...(d.rulers && { rulers: d.rulers }), ...(d.notes && { notes: d.notes }), ...(d.base_run && { base_run: d.base_run }), ...(d.climate && { climate: d.climate }), ...(d.visibility && !/^(folder|local):/.test(d.ref) && { visibility: d.visibility }),
})
/** Keeps the course of a key in the next runs. */
export const recordAlso = (keys: string[]) => draft.set(d => ({ also: [...new Set([...(d.also ?? []), ...keys])].slice(0, 40) }))
/** The same run once more, for example after the script of a folder was repaired. */
export const specOfRun = (r: Run): RunSpec => ({
  name: r.name, ref: r.ref, iters: r.iters, seed: r.seed, ...(r.seeds && { seeds: r.seeds }), patches: r.patches, overrides: r.overrides, finalise: r.finalise, ...(r.record && { record: r.record }), ...(r.rulers && { rulers: r.rulers }), ...(r.notes && { notes: r.notes }), ...(r.base_run && { base_run: r.base_run }), ...(r.climate && { climate: r.climate }),
  ...((r.visibility === 'private' || r.visibility === 'shared') && !/^(folder|local):/.test(r.ref) && { visibility: r.visibility }),
})
export const cloneRun = (r: Run) => draft.set({ name: '', ref: r.ref, iters: r.iters, seed: r.seed, seeds: Array.isArray(r.seeds) ? r.seeds.length : r.seeds ?? 1, patches: r.patches, changes: Object.fromEntries(r.overrides.map(o => [o.target, { op: o.op, value: o.value }])), notes: '', every: r.record?.province_every ?? 10, finalise: r.finalise, rulers: r.rulers || undefined, base_run: r.id, climate: r.climate, visibility: r.visibility === 'private' ? 'private' : undefined })
