import type { KeyInfo } from '../api/types'
import { isFilter } from './expr'
import { TEXT_FIELDS } from './keys'
import { type Names, plainWords } from './nomatch'

/** What fits at the caret of a filter: a field or key, the names of a field after "=", "and" after a complete condition, and nothing where a number belongs. */
export interface Option { /** What is put in. */ put: string; label: string; note?: string; group: string; code?: string }
export interface Suggestion { from: number; to: number; options: Option[]; /** The condition is complete with it. */ full?: boolean }

const FIELDS = TEXT_FIELDS.filter(f => f !== 'name'), WHAT: Record<string, string> = { name: 'province', trade_node: 'trade node' }, MOST = 40
/** Keys that nothing uses are of no help here. */
const DEAD = /\(old\)|\bread nowhere|nobody (?:calls|reads)|nothing (?:reads|writes|touches|uses)/i
const field = (f: string) => (TEXT_FIELDS as readonly string[]).includes(f), quote = (s: string) => (/^[A-Za-z_]\w*$/.test(s) ? s : `"${s}"`)
/** 0: starts with it, 1: a word in it does, 2: it is somewhere inside. */
export const fit = (name: string, q: string) => { const n = name.toLowerCase(), w = q.toLowerCase().trim(), i = n.indexOf(w); return i < 0 ? 9 : i === 0 ? 0 : /[\s\-_'(]/.test(n[i - 1]) ? 1 : 2 }
const best = <T,>(l: T[], score: (x: T) => number, text: (x: T) => string, most = MOST) => l.map(x => [score(x), text(x), x] as const).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0] || a[1].length - b[1].length || a[1].localeCompare(b[1])).slice(0, most).map(x => x[2])

/** A country is meant by its name first: “fr” is France, and only then Fermo with the tag FRM. A complete tag is always right. */
const land = (tag: string, name: string, q: string) => { const t = fit(tag, q), n = fit(name, q); return tag.toLowerCase() === q.toLowerCase().trim() ? -1 : n === 0 ? 0 : t === 0 ? 0.5 : Math.min(n, t === 9 ? 9 : t + 0.5) }
const score = (o: Option, q: string) => (o.code ? land(o.code, o.label, q) : fit(o.label, q))
function values(f: string, q: string, names: Names): Option[] {
  if (f === 'owner') return best(names.countries.filter(c => names.of('owner').includes(c.tag)), c => land(c.tag, c.name, q), c => c.name).map(c => ({ put: c.tag, label: c.name, code: c.tag, group: 'country' }))
  return best([...names.of(f)], n => fit(n, q), n => n).map(n => ({ put: quote(n), label: n, group: WHAT[f] ?? f }))
}
/** "Fran" at the start of a condition: France the country, France the superregion ... */
const places = (q: string, names: Names): Option[] => best(TEXT_FIELDS.flatMap(f => values(f, q, names).slice(0, 6).filter(o => score(o, q) < 2).map(o => ({ ...o, put: `${f} = ${o.put}` }))), o => score(o, q), o => o.label, 10)
const known = (keys: KeyInfo[], q: string, most: number): Option[] => best(keys.filter(k => !field(k.key) && !DEAD.test(`${k.label ?? ''} ${k.description ?? ''}`)), k => { const a = fit(k.key, q), b = k.label ? fit(k.label, q) : 9; return Math.min(a === 2 ? 9 : a, b === 2 ? 9 : b + 0.5) }, k => k.key, most).map(k => ({ put: k.key, label: k.label ?? k.key, code: k.label ? k.key : undefined, note: k.description, group: 'number' }))

export function suggest(text: string, caret: number, keys: KeyInfo[], names: Names): Suggestion | null {
  // a name in quotation marks alone is a search for that name
  if (/^\s*["“„]/.test(text) && !isFilter(text)) { const bare = plainWords(text), s = suggest(bare, bare.length, keys, names); return s && { ...s, from: 0, to: text.length } }
  const left = text.slice(0, caret), right = text.slice(caret)
  const asked = left.match(/(\w+)\s*(?:!=|=|~)\s*(["']?)([^"'=<>~(),]*)$/) ?? left.match(/(\w+)\s+in\s*\((?:[^()]*,)?\s*(["']?)([^"'(),]*)$/)
  if (asked && field(asked[1])) {
    const [, f, q, typed] = asked, end = q ? right.match(/^[^"'=<>~]*["']?/)![0] : right.match(/^\w*/)![0]
    // without a quotation mark the name ends at the first space: region = France and ...
    if (!q && /\s/.test(typed.trimStart())) return after(typed.trimStart().split(/\s+/).slice(1).join(' '), caret)
    const options = values(f, typed, names)
    if (options.length === 1 && (options[0].label === typed.trim() || options[0].code === typed.trim())) return null
    return { from: caret - typed.trimStart().length - q.length, to: caret + end.length, options, full: true }
  }
  // a name in quotation marks that is closed, or a number: only another condition can follow
  const done = left.match(/(?:[<>=~]\s*(?:"[^"]*"|'[^']*'|-?[\d.]+%?|\w+)|\))\s+(\w*)$/)
  if (done && !/\b(?:and|or|not)\s+\w*$/i.test(left)) return after(done[1], caret)
  const l = left.match(/[A-Za-z_]\w*$/)?.[0] ?? '', from = caret - l.length, to = caret + (right.match(/^\w*/)?.[0].length ?? 0), before = left.slice(0, from).trimEnd()
  if (/["'][^"']*$/.test(left.replace(/"[^"]*"|'[^']*'/g, ''))) return null                          // inside a name of something else
  if (/[<>=~+\-*/]$/.test(before)) return l.length > 1 ? { from, to, options: known(keys, l, 12) } : null
  const plain = !/[<>=~()"]/.test(text), q = plain ? text.trim() : l                                     // several words can be one name: new france
  if (!q) return /(?:\b(?:and|or|not)|\()$/i.test(before) ? { from, to, options: FIELDS.map(f => ({ put: `${f} = `, label: f.replace('_', ' '), group: 'choose by' })) } : null
  const start = FIELDS.filter(f => f.startsWith(q.toLowerCase())).map(f => ({ put: `${f} = `, label: f.replace('_', ' '), group: 'choose by' }))
  const options = [...start, ...(q.length > 1 ? places(q, names) : []), ...(q.length > 1 && !q.includes(' ') ? known(keys, q, 12).map(o => ({ ...o, put: `${o.put} > ` })) : [])]
  return { ...(plain ? { from: 0, to: text.length } : { from, to }), options }
}
function after(word: string, caret: number): Suggestion | null {
  const options = ['and', 'or'].filter(w => w.startsWith(word.toLowerCase()) && w !== word.toLowerCase()).map(w => ({ put: `${w} `, label: w, note: w === 'and' ? 'both must be true' : 'one of them is enough', group: 'another condition' }))
  return options.length ? { from: caret - word.length, to: caret, options } : null
}
export const EXAMPLES: Option[] = [
  { put: 'paris', label: 'paris', note: 'any name: province, country, region, culture, religion', group: 'a name' },
  { put: 'superregion = "France"', label: 'superregion = "France"', note: 'also: region, continent, trade_node, culture, religion', group: 'a place' },
  { put: 'owner = FRA', label: 'owner = FRA', note: 'the country at the start', group: 'a country' },
  { put: 'Land_Soil > 80 and continent = "Europe"', label: 'Land_Soil > 80 and continent = "Europe"', note: 'numbers, and several conditions', group: 'a condition' },
]
