import { follow } from '../state/ready'
import { store } from '../state/store'

/** Versions whose map the server is drawing right now. */
export const drawing = store<{ of: Record<string, boolean> }>({ of: {} })
const jobs = new Map<string, Promise<void>>(), say = (ref: string, on: boolean) => drawing.set(s => ({ of: { ...s.of, [ref]: on } }))

/**
 * Waits until the server has the map of a version. Everything that needs it asks here first: a browser opens only six connections
 * to a server, and when all of them wait for the same map the one that could say why does not get through any more.
 */
export function mapReady(ref: string): Promise<void> {
  let p = jobs.get(ref)
  if (!p) {
    p = new Promise<void>(go => {
      let late = 0, off = () => {}
      const end = () => { clearTimeout(late); clearTimeout(silent); say(ref, false); go(); off() }
      const silent = setTimeout(end, 2500)                                 // no answer: the requests themselves will say what is wrong
      off = follow(ref, e => {
        clearTimeout(silent); clearTimeout(late)
        if (e.phase === 'map') late = window.setTimeout(() => say(ref, true), 600)        // a map that is there is ready sooner
        else if (e.phase === 'done' || e.error) end()
        else late = window.setTimeout(end, 2500)
      }, end)
    })
    jobs.set(ref, p)
    void p.then(() => setTimeout(() => jobs.delete(ref), 60_000))
  }
  return p
}
