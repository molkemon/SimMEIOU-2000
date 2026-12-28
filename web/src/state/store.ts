import { useSyncExternalStore } from 'react'

export interface Store<T> { get(): T; set(v: Partial<T> | ((s: T) => Partial<T>)): void; use(): T; use<U>(pick: (s: T) => U): U }
export function store<T extends object>(init: T, persist?: { key: string; pick: (s: T) => Partial<T> }): Store<T> {
  let s = init
  if (persist) try { s = { ...init, ...JSON.parse(localStorage.getItem(persist.key) ?? '{}') } } catch { /* unreadable or blocked */ }
  const subs = new Set<() => void>(), sub = (f: () => void) => (subs.add(f), () => { subs.delete(f) })
  return {
    get: () => s,
    set(v) {
      s = { ...s, ...(typeof v === 'function' ? v(s) : v) }
      if (persist) try { localStorage.setItem(persist.key, JSON.stringify(persist.pick(s))) } catch { /* storage full or blocked */ }
      subs.forEach(f => f())
    },
    use: <U,>(pick?: (s: T) => U) => useSyncExternalStore(sub, () => (pick ? pick(s) : s)) as never,
  }
}

export type Panel = 'none' | 'palette' | 'help' | 'queue' | 'setup' | 'places' | 'tokens' | 'wiki' | 'source' | 'colours'
export const ui = store(
  { theme: 'dark' as 'dark' | 'light', panel: 'none' as Panel, /** What the source dialog looks up when it opens. */ ask: '', notify: false, /** The start without git was chosen once, do not ask again. */ noGit: false, /** The line that says what this site is was closed. */ met: false, borders: true, labels: true, minimap: true, relief: true, side: true, recent: [] as string[], /** Own runs that failed and were not looked at yet. */ failed: [] as string[], presets: [] as { label: string; expr: string }[] },
  { key: 'simmeiou-ui', pick: ({ panel: _, ask: __, ...s }) => s },
)
/** down: the server has not answered for a few seconds. */
export const net = store({ down: false })
export const isDark = () => ui.use(s => s.theme) === 'dark'

export interface Toast { id: number; text: string; kind: 'info' | 'ok' | 'bad'; actions: { label: string; run: () => void }[] }
/** Event of the window: SimMEIOU wrote numbers into a folder of this machine. */
export const FOLDER_SAVED = 'simmeiou:folder-saved'
export const toasts = store({ list: [] as Toast[] })
let n = 0
/** stay: until somebody closes it. */
export function toast(text: string, kind: Toast['kind'] = 'info', action?: Toast['actions'][number] | Toast['actions'], stay = false): number {
  const actions = action ? [action].flat() : []
  const id = ++n
  toasts.set(s => ({ list: [...s.list.filter(t => t.text !== text).slice(-3), { id, text, kind, actions }] }))
  if (!stay) setTimeout(() => drop(id), kind === 'bad' ? 9000 : actions.length ? 8000 : 5000)
  return id
}
export const drop = (id: number) => toasts.set(s => ({ list: s.list.filter(t => t.id !== id) }))
export const fail = (e: unknown) => toast((e as Error).message || 'Something went wrong', 'bad')
