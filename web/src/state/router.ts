import { useCallback, useMemo, useSyncExternalStore } from 'react'
import { OF_VALUE, otherValue } from '../lib/looks'
import { type Codec, formatHash, type Loc, modern, parseHash, text } from '../lib/url'

const read = () => modern(parseHash(location.hash))
let loc: Loc = read()
/** A note on this entry of the history. It is not in the address: it survives a reload, but a copied link comes without it. */
let note: unknown = history.state
export const getNote = () => note
const subs = new Set<() => void>()
const tell = () => subs.forEach(f => f())
let timer = 0
const url = () => location.pathname + location.search + formatHash(loc)
/** Fine changes (camera, sliders) replace the entry with a short delay, steps of the user add one to the history. */
function commit(push: boolean) {
  clearTimeout(timer)
  if (push) history.pushState(note, '', url())
  else timer = window.setTimeout(() => history.replaceState(note, '', url()), 180)
  tell()
}
addEventListener('popstate', () => { clearTimeout(timer); loc = read(); note = history.state; tell() })
addEventListener('hashchange', () => { const n = read(); if (formatHash(n) !== formatHash(loc)) { loc = n; note = history.state; tell() } })

export const getLoc = () => loc
export const useLoc = () => useSyncExternalStore(f => (subs.add(f), () => subs.delete(f)), getLoc)

type Patch = Record<string, string | null | undefined>
function merged(p: Patch) {
  const params = { ...loc.params }
  if (otherValue(params, p)) for (const k of OF_VALUE) delete params[k]
  for (const k in p) { const v = p[k]; if (v == null || v === '') delete params[k]; else params[k] = v }
  return params
}
export function setParams(p: Patch, push = false, n?: string) { loc = { ...loc, params: merged(p) }; if (n) note = n; commit(push) }
export function go(view: string, arg = '', p: Patch = {}) { loc = { view, arg, params: merged(p) }; commit(true) }
export const link = (view: string, arg = '', p: Patch = {}) => formatHash({ view, arg, params: merged(p) })
/** The complete address, also when a replace is still waiting. p: what has to stand in it for others; at: another address of this server. */
export const shareUrl = (p: Patch = {}, at = '') => (at || location.origin) + location.pathname + location.search + formatHash({ ...loc, params: merged(p) })

/** One typed value of the address. The default is never written, so links stay short. */
export function useParam<T>(name: string, codec: Codec<T>, def: T): [T, (v: T | null, push?: boolean) => void] {
  const raw = useLoc().params[name], d = def == null ? '' : codec.write(def)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const value = useMemo(() => (raw == null ? def : codec.read(raw) ?? def), [raw, d])
  const set = useCallback((v: T | null, push = false) => { const s = v == null ? null : codec.write(v); setParams({ [name]: s === d ? null : s }, push) }, [name, codec, d])
  return [value, set]
}
export const useText = (name: string, def = '') => useParam(name, text, def)
