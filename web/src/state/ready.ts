import { api } from '../api'
import { ApiError, type PrepareEvent } from '../api/types'

interface Listener { on: (e: PrepareEvent) => void; end: () => void }
const feeds = new Map<string, { last?: PrepareEvent; to: Set<Listener>; off: () => void }>()
/** How far the server is with a version. One stream per version, whoever asks: a browser opens only six connections to a server. */
export function follow(ref: string, on: Listener['on'], end: () => void): () => void {
  const me = { on, end }
  let f = feeds.get(ref)
  if (f) { f.to.add(me); if (f.last) { const e = f.last; queueMicrotask(() => { if (f!.to.has(me)) on(e) }) } } else {
    const n = f = { to: new Set([me]), off: () => {} } as { last?: PrepareEvent; to: Set<Listener>; off: () => void }
    feeds.set(ref, n)
    n.off = api.sourceEvents(ref, e => { n.last = e; for (const x of [...n.to]) x.on(e) }, () => { if (feeds.get(ref) === n) feeds.delete(ref); for (const x of [...n.to]) x.end() })
  }
  return () => { f!.to.delete(me); if (!f!.to.size && feeds.get(ref) === f) { feeds.delete(ref); f!.off() } }
}

const jobs = new Map<string, Promise<void>>()
/** Has a version read and waits until its script is there. */
export function read(ref: string): Promise<void> {
  let p = jobs.get(ref)
  if (!p) {
    p = api.prepareSource(ref).then(() => new Promise<void>((go, no) => {
      let off = () => {}
      off = follow(ref, e => { if (e.error) { off(); no(new ApiError(e.error)) } else if (e.phase === 'map' || e.phase === 'done') { off(); go() } }, go)
    })).finally(() => jobs.delete(ref))
    jobs.set(ref, p)
  }
  return p
}
/** Asks for something out of a version's script. A version that nobody has used yet is read first, instead of an error that would stay. */
export async function whenRead<T>(ref: string, ask: () => Promise<T>): Promise<T> {
  try { return await ask() } catch (x) { if (!(x instanceof ApiError) || x.code !== 'not_prepared') throw x }
  await read(ref)
  return ask()
}
