/** The address holds the whole state: #/view/arg?name=value. Everything is text here, codecs give it a type. */
export interface Loc { view: string; arg: string; params: Record<string, string> }

const PLAIN: Record<string, string> = { '%20': '+', '%2C': ',', '%3A': ':', '%2F': '/', '%40': '@', '%3B': ';', '%24': '$' }
/** Like encodeURIComponent, but keeps what is legal and readable in a fragment. */
const enc = (s: string) => encodeURIComponent(s).replace(/%(20|2C|3A|2F|40|3B|24)/g, m => PLAIN[m])
const dec = (s: string) => { try { return decodeURIComponent(s.replace(/\+/g, ' ')) } catch { return s } }

export function parseHash(hash: string): Loc {
  const h = hash.replace(/^#?\/?/, ''), q = h.indexOf('?')
  const [view = '', ...rest] = (q < 0 ? h : h.slice(0, q)).split('/')
  const params: Record<string, string> = {}
  if (q >= 0) for (const part of h.slice(q + 1).split('&')) {
    if (!part) continue
    const e = part.indexOf('=')
    params[dec(e < 0 ? part : part.slice(0, e))] = e < 0 ? '' : dec(part.slice(e + 1))
  }
  return { view: dec(view), arg: dec(rest.join('/')), params }
}
/** Addresses from before the page Code had a parameter of its own: what is open there (`k:…`, `f:…`) stood in `sel`, which is the selection of the map. */
export function modern(l: Loc): Loc {
  const { sel, ...rest } = l.params
  return /^[a-z]:/.test(sel ?? '') ? { ...l, params: { ...rest, see: rest.see ?? sel } } : l
}
export function formatHash({ view, arg, params }: Loc): string {
  const q = Object.keys(params).filter(k => params[k] !== '' && params[k] != null).map(k => `${enc(k)}=${enc(params[k])}`).join('&')
  return `#/${enc(view)}${arg ? `/${enc(arg)}` : ''}${q ? `?${q}` : ''}`
}

export interface Codec<T> { read(s: string): T | undefined; write(v: T): string }
export const text: Codec<string> = { read: s => s, write: v => v }
export const number: Codec<number> = { read: s => (s !== '' && Number.isFinite(+s) ? +s : undefined), write: v => String(Number(v.toPrecision(7))) }
export const flag: Codec<boolean> = { read: s => s === '1', write: v => (v ? '1' : '0') }
export const list: Codec<string[]> = { read: s => (s ? s.split(',').map(x => x.replace(/%2C/g, ',')) : []), write: v => v.map(x => x.replace(/,/g, '%2C')).join(',') }
export const numbers: Codec<number[]> = { read: s => { const a = s ? s.split(',').map(Number) : []; return a.every(Number.isFinite) ? a : undefined }, write: v => v.map(x => Number(x.toFixed(4))).join(',') }
export const json = <T>(): Codec<T> => ({ read: s => { try { return JSON.parse(s) as T } catch { return undefined } }, write: v => JSON.stringify(v) })
export const oneOf = <T extends string>(...o: T[]): Codec<T> => ({ read: s => (o.includes(s as T) ? (s as T) : undefined), write: v => v })
