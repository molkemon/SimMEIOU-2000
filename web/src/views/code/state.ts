import { useMemo } from 'react'
import type { Code } from '../../lib/code'
import { buildIndex, type Filters, type Index } from '../../lib/codesearch'
import { list } from '../../lib/url'
import { setParams, useLoc, useText } from '../../state/router'
import { store } from '../../state/store'
import { type Sort, sortCodec } from '../../ui/Grid'

export { HOME } from '../../lib/runs'
/** Names of the search in the address. */
export const P = { q: 'xq', kind: 'xk', system: 'xs', scope: 'xp', cls: 'xc', role: 'xr', file: 'xd', only: 'xt', touch: 'xx', call: 'xf', sort: 'xo' } as const
export type Ask = Partial<Record<keyof typeof P, string | null>>
const NONE = Object.fromEntries(Object.values(P).map(p => [p, null])) as Record<string, null>
const patch = (a: Ask) => Object.fromEntries(Object.entries(a).map(([k, v]) => [P[k as keyof typeof P], v ?? null]))
/** Changes a part of the search. */
export const ask = (a: Ask, push = false) => setParams({ tab: null, ...patch(a) }, push)
/** A new search: everything that is not named is forgotten. sel: what stands open at the side. */
export const only = (a: Ask, sel?: string | null) => setParams({ tab: null, ...NONE, ...patch(a), ...(sel !== undefined && { see: sel, xi: null }) }, true)
export function useSearch(): { q: string; f: Filters; sort: Sort; idle: boolean } {
  const p = useLoc().params, key = Object.values(P).map(k => p[k] ?? '').join('\n')
  return useMemo(() => {
    const [q, kind, system, scope, cls, role, file, on, touch, call, sort] = key.split('\n')
    return { q, f: { kind: list.read(kind)!, system: list.read(system)!, scope: list.read(scope)!, cls: list.read(cls)!, role: list.read(role)!, file: list.read(file)!, only: list.read(on)!, touch, call }, sort: sortCodec.read(sort), idle: !key.trim() }
  }, [key])
}

const made = new WeakMap<Code, Index>()
/** The search index of a version, made when somebody first searches. */
export function indexOf(code: Code): Index { let i = made.get(code); if (!i) made.set(code, (i = buildIndex(code))); return i }
/** What the header asks the list of results to do. */
export const results = { open: () => {}, focus: () => {} }
/** width: of the panel at the side, 0 = as wide as suits the window. values: numbers of a run stand in the formulas. place: whose, a province or a country. cols: the chosen columns per kind of list. names: keys stand with their name in the script. */
export const panel = store({ width: 0, values: false, place: '', cols: {} as Record<string, string[]>, names: false }, { key: 'simmeiou-code', pick: s => s })

/** Whether keys stand with their names in the script instead of plain words: one choice for the whole page, kept in the browser, and in the address for others. */
export function useNames(): [boolean, (v: boolean) => void] {
  const [p, set] = useText('xl'), kept = panel.use(s => s.names)
  return [p === '' ? kept : p === '1', v => { panel.set({ names: v }); set(v ? '1' : '0') }]
}

/** Good questions with one click: what a player wonders about, and what somebody who changes the script wants to know. cost: it needs the times of this version. */
export interface Question { label: string; hint: string; cost?: boolean; ask: Ask; sel?: string; /** The answer stands on another tab. */ at?: Record<string, string> }
export const PLAYER: Question[] = [
  { label: 'Why are my nobles disloyal?', hint: 'Their loyalty, and everything that moves it', ask: { q: 'Why are my nobles disloyal?' }, sel: 'k:Prov_NOLoy' },
  { label: 'What does state reach do?', hint: 'What it is, and what depends on it', ask: { q: 'What does state reach do?' }, sel: 'k:Prov_BUPow' },
  { label: 'Why does my development not grow?', hint: 'Where the three development values come from', ask: { q: 'Why does my development not grow?' }, sel: 'c:development' },
  { label: 'How does the plague kill?', hint: 'The five diseases, how they spread and who dies', ask: { q: 'How does the plague kill?' }, sel: 'c:plague' },
  { label: 'Where does my trade income come from?', hint: 'What the countries get of the trade, and what the classes get', ask: { q: 'Where does my trade income come from?' }, sel: 'f:effect:TN_SetTradeIncome' },
  { label: 'What slows the game down?', hint: 'The January census above all: step by step, with the time of each', ask: {}, at: { tab: 'year', yp: 'jan' } },
]
export const MAKER: Question[] = [
  { label: 'Where is the work itself?', hint: 'Time without what they call, worst first', cost: true, ask: { kind: 'fn', sort: '-own' } },
  { label: 'What takes the most time?', hint: 'In a game year, with everything it calls, worst first', cost: true, ask: { kind: 'fn', sort: '-ms' } },
  { label: 'Which functions are called most?', hint: 'In how many places of the script they stand', ask: { kind: 'effect,trigger', sort: '-callers' } },
  { label: 'Which keys are used most?', hint: 'Read by the most functions, without helpers', ask: { kind: 'key', role: 'state,result,input', sort: '-readers' } },
  { label: 'What does nothing call?', hint: 'Effects and triggers that no other part of the script names', ask: { only: 'nocall' } },
  { label: 'Which keys does nobody read?', hint: 'They get a value, but nothing asks for it: work for nothing', ask: { kind: 'key', only: 'unread' } },
  { label: 'Which key slots are free?', hint: 'Nothing writes, reads or shows them: they can get a new meaning', ask: { kind: 'key', only: 'free' } },
  { label: 'Which keys could be cleaned up?', hint: 'Given up, but the script still touches them', ask: { kind: 'key', only: 'clean' } },
]
export const PLACES: Question[] = [
  { label: 'Industry slots', hint: 'What an industry of a province is made of', ask: {}, sel: 'c:industry' }, { label: 'Estates', hint: 'Estates, concerns, rights and privileges', ask: {}, sel: 's:estates' }, { label: 'Dei Gratia', hint: 'Religion: minorities, churches, teachings', ask: {}, sel: 's:religion' },
]
export const put = (x: Question) => (x.at ? setParams({ ...NONE, see: null, xi: null, ...x.at }, true) : only(x.ask, x.sel))
/** When the page last had to wait for a version to be read. */
export const waited = { at: 0 }
/** What the page calls a function. */
export const FUNCTION = 'A function is a named piece of script: an effect, a trigger or an event'
