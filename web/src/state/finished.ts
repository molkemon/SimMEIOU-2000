import { useEffect, useRef } from 'react'
import type { Run, RunState } from '../api/types'
import { busy, useMe, useRuns } from './data'
import { getLoc, go } from './router'
import { toast, toasts, ui } from './store'

/** Says when a run of this person is over, on whatever page he is. A failure stays until it was looked at. */
export function useFinished() {
  const runs = useRuns().data, me = useMe().data?.name, was = useRef<Map<string, RunState> | null>(null)
  useEffect(() => {
    if (!runs) return
    const old = was.current
    was.current = new Map(runs.map(r => [r.id, r.state]))
    if (!old) return
    const at = getLoc(), told = new Set<string>(), over = runs.filter(r => r.author === me && !busy(r) && r.state !== 'cancelled' && (old.has(r.id) ? /^(queued|running)$/.test(old.get(r.id)!) : r.state === 'failed'))
    if (over.length) toasts.set(s => ({ list: s.list.filter(t => !over.some(r => t.text === `“${r.name}” is queued`)) }))
    for (const r of over) {
      const here = (at.view === 'runs' && at.arg === r.id) || (at.view === 'compare' && (at.params.a === r.id || at.params.b === r.id))
      if (r.state === 'failed') {
        if (here) continue
        ui.set(s => ({ failed: [...s.failed.filter(x => x !== r.id), r.id].slice(-20) }))
        toast(`“${r.name}” failed. ${(r.error ?? '').split('\n')[0].slice(0, 160)}`, 'bad', { label: 'Look at it', run: () => go('runs', r.id) }, true)
        tell(r.name, r.error ?? 'The run failed.'); continue
      }
      if (r.sweep_id) {
        if (told.has(r.sweep_id) || runs.some(x => x.sweep_id === r.sweep_id && busy(x))) continue
        told.add(r.sweep_id)
        const name = r.name.replace(/ (·|=) [^·=]*$/, '')
        if (at.arg !== `sweep:${r.sweep_id}`) toast(`“${name}” is done`, 'ok', { label: 'Open it', run: () => go('runs', `sweep:${r.sweep_id}`) })
        tell(name, 'All runs of the sweep are done.'); continue
      }
      if (!here) toast(`“${r.name}” is done`, 'ok', openers(r, runs))
      tell(r.name, 'The run is done.')
    }
  }, [runs, me])
}
/** What to do with a finished run: hold it against the one it was made from, or look at it. */
export function openers(r: Run, runs: Run[]) {
  const base = runs.find(x => x.id === r.base_run && x.state === 'done')
  return [...(base ? [{ label: `Compare with “${base.name.length > 26 ? `${base.name.slice(0, 25)}…` : base.name}”`, run: () => go('compare', '', { a: base.id, b: r.id, it: null }) }] : []), { label: 'Open on the map', run: () => go('map', '', { a: r.id, it: null }) }]
}
function tell(name: string, body: string) {
  if (!ui.get().notify || typeof Notification === 'undefined' || Notification.permission !== 'granted' || document.visibilityState === 'visible') return
  new Notification(`SimMEIOU 2000: ${name}`, { body })
}
