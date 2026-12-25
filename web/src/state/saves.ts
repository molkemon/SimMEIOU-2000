import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { api } from '../api'
import type { Politics, Run } from '../api/types'
import { withPolitics } from '../lib/politics'
import { client, makeWorld, useWorld, type World } from './data'

/** Saved games of this machine. Only its owner has them. */
export const useSaves = (on = true) => useQuery({ queryKey: ['saves-of-the-game'], queryFn: () => api.gameSaves(), enabled: on, staleTime: 0, refetchOnWindowFocus: true })
/** Opens a save: one of the list, the newest autosave, or a file. The first time it is read, which takes about ten seconds. */
export async function openSave(what: { path: string } | { newest: 'auto' | 'any' } | File, say?: (t: string) => void): Promise<Run> {
  say?.(what instanceof File ? 'Loading the file' : 'Looking at the save')
  let r = what instanceof File ? await api.uploadSave(what) : await api.openSave(what)
  if (r.state !== 'done') say?.('Reading the save')
  for (let i = 0; i < 600 && r.state !== 'done' && r.state !== 'failed'; i++) { await new Promise(f => setTimeout(f, 500)); r = await api.run(r.id) }
  void client.invalidateQueries({ queryKey: ['saves-of-the-game'] })
  if (r.state !== 'done') throw new Error(r.error ? `This save cannot be shown: ${r.error}` : 'Reading this save takes too long. Try it again.')
  client.setQueryData(['run', r.id], r)
  return r
}
export const usePolitics = (r: Run | undefined): Politics | undefined => useQuery({ queryKey: ['politics', r?.id], queryFn: () => api.politics(r!.id), enabled: !!r?.save && r.state === 'done', staleTime: Infinity }).data

const made = new WeakMap<Politics, Map<string, World>>(), KEPT = 24
/** The map data for a run: of a save with its own borders, on a day of its past if one is given. */
export function useRunWorld(r: Run | undefined, day: number | null = null): { data: World | undefined; error: Error | null } {
  const { data: base, error } = useWorld(r?.ref ?? ''), p = usePolitics(r)
  const data = useMemo(() => {
    if (!base || !r?.save) return base
    if (!p) return
    const all = made.get(p) ?? made.set(p, new Map()).get(p)!, k = String(day)
    let w = all.get(k)
    if (!w) { w = makeWorld(withPolitics(base, p, day)); all.set(k, w); if (all.size > KEPT) all.delete(all.keys().next().value!) }
    return w
  }, [base, p, day, r?.save])
  return { data, error }
}
