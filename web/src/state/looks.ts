import { useCallback, useEffect } from 'react'
import { cleanMemory, fromParams, type Look, type LookMode, type Memory, OF_VALUE, recall, remember, repaint, sameLook, toParams } from '../lib/looks'
import { USUAL } from '../lib/scheme'
import { colours, follow } from './colours'
import { getNote, setParams, useLoc } from './router'
import { store } from './store'

const KEY = 'simmeiou-looks', load = (s: string | null): Memory => { try { return cleanMemory(JSON.parse(s ?? '[]')) } catch { return [] } }
export const looks = store<{ of: Memory }>({ of: load((() => { try { return localStorage.getItem(KEY) } catch { return null } })()) })
const keep = (of: Memory) => { looks.set({ of }); try { localStorage.setItem(KEY, JSON.stringify(of)) } catch { /* storage full or blocked: it lives as long as the page */ } }
follow(KEY, x => looks.set({ of: cleanMemory(x) }))

/** The note on an entry of the history whose look came from the memory here, and not with a link. */
const MINE = 'look'
let shown: Record<string, string | null> | null = null
/** The look of the map with everything that is needed to see the same elsewhere, for a copied link. */
export const lookForLink = () => shown ?? {}

export interface UsedLook { look: Look; /** It came with a link and is not what is remembered here. */ guest: boolean; set: (p: Partial<Look>) => void; /** Everything automatic again for this value, also for a link. */ forget: () => void; /** Away from the look of a link, back to the own one. */ back: () => void }
/** The look of the value on the map: what the address says, else what was chosen for this value before. */
export function useLook(expr: string, mode: LookMode): UsedLook {
  const { params } = useLoc(), of = looks.use(s => s.of), url = fromParams(params), kept = recall(of, expr, mode), guest = !!url && getNote() !== MINE && !sameLook(url, kept), look = guest ? url : kept
  const text = JSON.stringify(look), same = sameLook(url ?? {}, look), mine = !url || getNote() === MINE
  // the address always shows what is on the map, so that a copied one is right
  useEffect(() => { if (!guest && (!same || !mine)) setParams(toParams(JSON.parse(text) as Look), false, MINE) }, [guest, same, mine, text])
  const put = useCallback((l: Look) => { keep(remember(looks.get().of, expr, mode, l)); setParams(toParams(l), false, MINE) }, [expr, mode])
  const set = useCallback((p: Partial<Look>) => { const l = { ...(JSON.parse(text) as Look), ...p }; for (const k in l) if (l[k as keyof Look] == null || l[k as keyof Look] === false) delete l[k as keyof Look]; put(l) }, [text, put])
  const c = colours.use(), diff = look.sc ? look.sc === 'diverging' : mode === 'diff' || mode === 'ratio', own = look.pal ?? (diff ? (c.diff !== USUAL.diff || c.swap ? c.diff : undefined) : c.seq !== USUAL.seq ? c.seq : undefined)
  useEffect(() => {
    const l = JSON.parse(text) as Look, p = toParams({ ...l, pal: own, rev: !!l.rev !== (!l.pal && diff && c.swap) })
    shown = { ...p, sc: p.sc ?? 'auto' }
    return () => { shown = null }
  }, [text, own, diff, c.swap])
  return { look, guest, set, forget: useCallback(() => put({}), [put]), back: () => setParams(toParams(kept), false, MINE) }
}
export const forgetAll = () => { keep([]); setParams(Object.fromEntries(OF_VALUE.filter(k => k !== 'br').map(k => [k, null])), false, MINE) }
/** Follows an own palette that was changed. */
export const repaintAll = (from: string, to: string) => keep(repaint(looks.get().of, from, to))
