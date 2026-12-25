import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { api } from '../api'
import type { Knob, Literal, Run, Source, SourceDiff } from '../api/types'
import { numberName } from '../lib/number'
import { useKnobs } from './data'
import { whenRead } from './ready'

/** The files a run used, whatever has happened to its branch since. */
export const filesOf = (r: Run) => `run:${r.id}`
/** The same script, as far as the ids and commits say. */
export const sameFiles = (a: Run, b: Run) => a.id === b.id || (a.ref === b.ref && a.sha === b.sha && !!a.sha)

/** What has changed from the version `against` to the version `id`. */
export const useVersionDiff = (id: string, against: string) => useQuery({ queryKey: ['srcdiff', id, against], queryFn: () => whenRead(id, () => whenRead(against, () => api.sourceDiff(id, against))), enabled: !!id && !!against && id !== against, staleTime: Infinity, retry: false })
const SIM = /00-POP_Init/, nameOf = (f: SourceDiff['files'][number]) => (typeof f === 'string' ? f : f.file)
/** Files that somebody changed by hand: without those that a sim writes. */
export const ownFiles = (d: SourceDiff) => d.files.map(nameOf).filter(f => !SIM.test(f))

export interface Base { id: string; label: string }
/** What a version can be measured against, the likeliest first: run A, the point a pull request started from, the version everybody works on. */
export function useBases(ref: string, src: Source | undefined, a: Run | undefined, std: string | undefined, self?: Run): Base[] {
  return useMemo(() => {
    const l: Base[] = [], sha = self?.sha ?? src?.sha
    if (a && !(self ? sameFiles(a, self) : a.ref === ref && (!sha || a.sha === sha))) l.push({ id: filesOf(a), label: `A, “${a.name}”` })
    if (src?.kind === 'pr' && src.base_sha) l.push({ id: `commit:${src.base_sha}`, label: 'where the pull request began' })
    if (std && std !== ref) l.push({ id: std, label: std.split(':').at(-1)! })
    return l
  }, [ref, src, a, std, self])
}

/** A knob that another version has set differently. One number: from and to; many: how many of them changed. */
export interface KnobMove { knob: Knob; from?: number; to?: number; factor?: number; count: number }
export interface VersionChanges { knobs: KnobMove[]; /** Changed numbers no knob stands for. */ rest: SourceDiff['literals']; added: number; gone: number; total: number; files: string[]; script: boolean }
/** Sorts the changed numbers under the knobs that move them. */
export function changesOf(d: SourceDiff, knobs: Knob[]): VersionChanges {
  const changed = new Map(d.literals.filter(l => l.from != null && l.to != null).map(l => [l.id, l])), used = new Set<string>(), moves: KnobMove[] = []
  for (const knob of knobs) {
    if (knob.available === false) continue
    const l = knob.targets.map(t => changed.get(t)).filter(x => !!x)
    if (!l.length) continue
    for (const x of l) used.add(x.id)
    const one = knob.mode !== 'scale' && l.every(x => x.from === l[0].from && x.to === l[0].to), f = l.map(x => x.to! / x.from!), same = l.length === knob.targets.length && f.every(x => Number.isFinite(x) && Math.abs(x - f[0]) < 0.02 * Math.abs(f[0]))
    moves.push({ knob, count: l.length, ...(one ? { from: l[0].from!, to: l[0].to! } : same && { factor: f[0] }) })
  }
  moves.sort((x, y) => (y.knob.impact ?? 0) - (x.knob.impact ?? 0) || y.count - x.count)
  const files = ownFiles(d)
  return { knobs: moves, rest: [...changed.values()].filter(l => !used.has(l.id)), added: d.counts?.new ?? d.literals.filter(l => l.from == null).length, gone: d.counts?.gone ?? d.literals.filter(l => l.to == null).length, total: d.counts?.changed ?? changed.size, files, script: d.script_changes }
}
export function useVersionChanges(id: string, against: string): { data?: VersionChanges; error: Error | null; loading: boolean } {
  const d = useVersionDiff(id, against), k = useKnobs(id && against ? id : ''), data = useMemo(() => (d.data && k.data ? changesOf(d.data, k.data.knobs) : undefined), [d.data, k.data])
  return { data, error: d.error ?? k.error, loading: !!id && !!against && !data && !d.error && !k.error }
}
export const literalName = (l: SourceDiff['literals'][number]) => numberName(l.id, { key: l.key, of: l.of, file: l.file ?? '', line: l.line ?? 0 } as Literal)
