import { type Class, type Code, type Cost, type Field, type File, type Fn, isWrite, type Key, type ScopeLetter, type System } from './code'
import { asked } from './codewords'
import { fold } from './search'

/** Everything of a version in one list, ready to be searched: keys, functions, classes, systems and files. */
export type RowType = 'key' | 'fn' | 'class' | 'system' | 'file'
export type Thing = Key | Fn | Class | System | File
export interface Row {
  t: RowType; x: Thing; kind: string; /** In the script. */ name: string; /** In plain words. */ label: string; text: string; code: string; system: System; file: File | null; line: number
  scope: string; cls: Class | null; role: string; /** Functions that write or read it; for a function the keys it writes or reads. */ writes: number; reads: number
  /** Places that call it, and how many functions it calls. */ callers: number; calls: number; /** How much of the mod hangs on it. */ used: number; cost: Cost | null; only: number
}
export interface Index { code: Code; rows: Row[]; names: string[]; heads: string[]; labels: string[]; more: string[]; at: Map<Thing, number>; words: Map<string, number>; /** Classes a function touches. */ of: (Class[] | null)[]; /** Files a key is used in. */ used: (File[] | null)[] }

export const ONLY = [
  { id: 'nocall', label: 'Never called', hint: 'Effects and triggers that no other part of the script names' }, { id: 'unread', label: 'Written, never read', hint: 'Keys that get a value nobody asks for, and no text shows. Every key is counted: the Doctor puts keys of one kind into one row' },
  { id: 'unset', label: 'Read, never written', hint: 'Keys that are asked for but never get a value: they are always 0. The Doctor leaves out those that are set at the start' }, { id: 'free', label: 'Free key slots', hint: 'Keys that nothing writes, nothing reads and no text shows: they can get a new meaning. The Doctor lists those with an old name apart' }, { id: 'clean', label: 'Could be cleaned up', hint: 'Keys nothing depends on any more, but the script still touches them: take these lines out before the slot is used for something new' },
  { id: 'old', label: 'Changed since described', hint: 'The script changed after its sentence was written: read the formulas, not only the sentence' }, { id: 'mute', label: 'No description', hint: 'Nobody has written down yet what it is for' }, { id: 'made', label: 'Written by a build script', hint: 'Change the script, not the file' },
] as const
export type Only = (typeof ONLY)[number]['id']
export const ROLES: Record<string, { name: string; text: string }> = {
  id: { name: 'Which one', text: 'A number that says which one it is' }, input: { name: 'Set at the start', text: 'Set once or by the player, the yearly work only reads it' }, state: { name: 'State', text: 'Kept from year to year' }, result: { name: 'Result', text: 'Worked out anew each time' },
  display: { name: 'Shown only', text: 'Only for windows and tooltips' }, scratch: { name: 'Helper', text: 'Means something only while a function runs' }, unused: { name: 'Given up', text: 'Nothing depends on it any more. If the script still touches it, those lines have to go first' },
}
export const SCOPE_NAMES: Record<string, string> = { country: 'Country', province: 'Province', both: 'Country and province', node: 'Trade sector', world: 'World', scratch: 'While a function runs', any: 'Where it is called' }
/** Where a function runs. Without a letter it runs on whatever its caller stands on. */
export const fnScope = (s: string) => (s.includes('c') ? (s.includes('p') ? 'both' : 'country') : s.includes('p') ? 'province' : 'any')
const letters = new WeakMap<Key, string>()
/** Scopes a key is written in. A write that stands in the scope of the caller has that of its function. */
function writers(k: Key): string { let s = letters.get(k); if (s == null) letters.set(k, (s = [...new Set(k.touches.filter(t => isWrite(t.op)).flatMap(t => (t.scope === '?' ? [...t.fn.scopes].filter(x => x !== '?') : [t.scope])))].join(''))); return s }
/** Where a key lives: its own writes say it, the family only when they do not. */
export const keyScope = (k: Key): string => { const of = k.field?.scope ?? k.cls?.scope, own = fnScope(writers(k)); return of && ((of !== 'both' && of !== 'province' && of !== 'country') || own === 'any') ? of : own }
export const letterName = (s: ScopeLetter) => (s === 'c' ? 'country' : s === 'p' ? 'province' : '')

/** The words of a name: Prod_S3SizeCur is prod s 3 size cur. */
export const split = (s: string) => s.replace(/([a-z])([A-Z])/g, '$1 $2').replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2').replace(/([A-Za-z])(\d)/g, '$1 $2').replace(/(\d)([A-Za-z])/g, '$1 $2').replace(/[_.\-/]+/g, ' ').toLowerCase().trim()

/** The words the course of the year has for a function: many of the dearest events have no others. */
const said = new WeakMap<Code, Map<Fn, { name: string; text: string }>>()
export function yearWords(code: Code): Map<Fn, { name: string; text: string }> {
  let m = said.get(code)
  if (!m) { said.set(code, (m = new Map())); for (const p of code.year) for (const s of p.steps) { const l = code.fn.get(s.event), f = l?.find(x => x.kind === 'event') ?? l?.[0]; if (f && !m.has(f)) m.set(f, { name: s.name, text: s.text }) } }
  return m
}
/** Who makes a file, and where to change it instead. */
export function madeSay(g: NonNullable<File['generated']>, code: Code): string {
  const s = code.build?.scripts.find(x => x.id === g.by), by = g.by === 'outside_tools' ? 'a script that is not in the repository' : s?.file.split('/').pop() ?? g.by, edit = (g.edit ?? '').replace(/\.$/, ''), none = /^nothing(?: by hand)?(?:: *(.*))?$/s.exec(edit)
  return `Made by ${by}. ${none ? `Do not edit it by hand${none[1] ? `: ${none[1]}` : ''}` : edit && !/^the script is not/.test(edit) ? `Edit instead: ${edit}` : 'Change the script, not this file'}.`
}
/** A text of the guide with its names as links. "hierarchy (Concern_HierarchyTreatR)" links the word before the brackets to the key; a function keeps its name. */
export type Linked = string | { text: string; x: Key | Fn; /** The name itself is what is shown. */ name?: boolean }
const NAMED = /([\p{L}\d][\p{L}\d'’-]*) \(([A-Za-z]\w*_\w+)\)|[A-Za-z]\w*[_.]\w*\w/gu
export function linked(code: Code, s: string): Linked[] {
  const out: Linked[] = []
  let at = 0
  const put = (from: number, to: number, x: Linked) => { if (from > at) out.push(s.slice(at, from)); out.push(x); at = to }
  for (const m of s.matchAll(NAMED)) {
    const end = m.index + m[0].length, key = m[2] ? code.key.get(m[2]) : undefined
    if (key) { put(m.index, end, { text: m[1], x: key }); continue }
    const name = m[2] ?? m[0], from = m[2] ? end - 1 - name.length : m.index, x = code.key.get(name) ?? code.fn.get(name)?.[0]
    if (x) put(from, from + name.length, { text: name, x, name: true })
  }
  if (at < s.length) out.push(s.slice(at))
  return out
}
/** The same text for places without links: names of keys in brackets are left out. */
export const plain = (code: Code, s: string) => (s.includes('_') ? linked(code, s).map(p => (typeof p === 'string' ? p : p.text)).join('') : s)
/** Kinds that somebody should describe. Texts, windows and names speak for themselves. */
const TELL = new Set(['key', 'class', 'effect', 'trigger', 'event', 'decision'])

export function buildIndex(code: Code): Index {
  const rows: Row[] = [], of: (Class[] | null)[] = [], used: (File[] | null)[] = [], at = new Map<Thing, number>()
  const add = (r: Omit<Row, 'only'>, cls: Class[] | null = null, files: File[] | null = null) => {
    let only = 0
    const bit = (id: Only, on: boolean) => { if (on) only |= 1 << ONLY.findIndex(o => o.id === id) }
    if (r.t === 'key') { const k = r.x as Key; bit('clean', r.role === 'unused' && r.used > 0); bit('unread', r.writes > 0 && !r.reads && !k.texts); bit('unset', r.reads > 0 && !r.writes); bit('free', !r.writes && !r.reads && !k.texts) }
    if (r.t === 'fn') { bit('nocall', !r.callers && !(r.x as Fn).elsewhere && r.name[0] !== '_' && (r.kind === 'effect' || r.kind === 'trigger')); bit('old', (r.x as Fn).old) }
    bit('mute', !r.text && TELL.has(r.kind) && !(r.t === 'fn' && r.label)); bit('made', !!r.file?.generated)
    at.set(r.x, rows.length); rows.push({ ...r, only }); of.push(cls); used.push(files)
  }
  for (const s of code.systems) add({ t: 'system', x: s, kind: 'system', name: s.id, label: s.name, text: s.text, code: '', system: s, file: null, line: 0, scope: '', cls: null, role: '', writes: 0, reads: 0, callers: 0, calls: 0, used: s.fns.length, cost: null })
  for (const c of code.classes) add({ t: 'class', x: c, kind: 'class', name: c.id, label: c.name, text: plain(code, c.text), code: '', system: c.system, file: null, line: 0, scope: c.scope, cls: c, role: '', writes: 0, reads: 0, callers: 0, calls: 0, used: c.keys.length, cost: null })
  const none = code.system.get('other') ?? { i: -1, id: 'other', name: 'Other', text: '', files: [], classes: [], fns: [] }
  for (const k of code.keys) {
    const w = new Set<Fn>(), r = new Set<Fn>(), files = new Set<File>()
    for (const t of k.touches) { (isWrite(t.op) ? w : r).add(t.fn); files.add(t.fn.file) }
    for (const v of code.via.get(k) ?? []) w.add(v.fn)
    add({ t: 'key', x: k, kind: 'key', name: k.name, label: k.label, text: plain(code, k.text), code: k.code, system: k.cls?.system ?? none, file: null, line: k.line, scope: keyScope(k), cls: k.cls, role: k.field?.role ?? '', writes: w.size, reads: r.size, callers: 0, calls: 0, used: w.size + r.size + k.texts, cost: null }, null, [...files])
  }
  const year = yearWords(code)
  for (const f of code.fns) {
    const step = f.text ? undefined : year.get(f)
    const w = new Set<Key>(), r = new Set<Key>(), c = new Set<Class>()
    for (const t of f.touches) { (isWrite(t.op) ? w : r).add(t.key); if (t.key.cls) c.add(t.key.cls) }
    const callers = f.callers.reduce((a, x) => a + x.places, 0)
    add({ t: 'fn', x: f, kind: f.kind, name: f.name, label: f.title || step?.name || '', text: f.text || step?.text || '', code: '', system: f.system, file: f.file, line: f.line, scope: fnScope(f.scopes), cls: null, role: '', writes: w.size, reads: r.size, callers, calls: f.calls.length, used: callers + f.calls.length, cost: f.cost }, [...c])
  }
  for (const f of [...code.files, ...code.made]) add({ t: 'file', x: f, kind: 'file', name: f.path, label: f.path.split('/').pop()!, text: f.text || (f.generated ? madeSay(f.generated, code) : ''), code: '', system: f.system, file: f, line: 0, scope: '', cls: null, role: '', writes: 0, reads: 0, callers: 0, calls: 0, used: f.fns.length, cost: null })
  const names = rows.map(r => r.name.toLowerCase()), heads = rows.map(r => ` ${split(r.name)}`), labels = rows.map(r => ` ${fold(r.label)}`), words = new Map<string, number>()
  const more = rows.map(r => ` ${fold([r.text, r.t === 'key' ? r.cls?.name ?? '' : r.t === 'fn' ? r.file!.text : '', r.system.name].join(' '))}`)
  for (const l of [heads, labels]) for (const s of l) for (const w of s.split(/[^\p{L}\d]+/u)) if (w.length > 3) words.set(w, (words.get(w) ?? 0) + 1)
  return { code, rows, names, heads, labels, more, at, words, of, used }
}

/** How well one word fits a row, 0 = not at all. Whole words come before beginnings, beginnings before what stands inside a word. */
function fit(ix: Index, i: number, w: string): number {
  const n = ix.names[i]
  if (n === w) return 120
  if (w.length === 3 && ix.rows[i].code === w) return 110
  const whole = word(ix, i, w)
  if (whole >= 34) return Math.max(whole, n.startsWith(w) ? 60 : 0)
  if (w.length > 1) { if (n.startsWith(w)) return 60; if (n.includes(w)) return w.length > 3 ? 20 : 3; if (ix.labels[i].includes(w)) return w.length > 3 ? 14 : 3 }
  return whole || (w.length > 3 && ix.more[i].includes(w) ? 2 : 0)
}
/** The same for the beginnings of words only: other forms of a word and other words for it are never looked for inside of one. */
function word(ix: Index, i: number, w: string): number {
  const h = ix.heads[i], l = ix.labels[i], m = ix.more[i]
  let p = 0
  for (let a = l.indexOf(` ${w}`); a >= 0 && p < 57; a = l.indexOf(` ${w}`, a + 1)) { const e = a + w.length + 1; p = Math.max(p, (ends(l, e) ? 49 : 36) + (a === 0 ? 8 : 0)) }
  for (let a = h.indexOf(` ${w}`); a >= 0 && p < 46; a = h.indexOf(` ${w}`, a + 1)) { const e = a + w.length + 1; p = Math.max(p, e === h.length || h[e] === ' ' ? 46 : 38) }
  if (p) return p
  const a = m.indexOf(` ${w}`)
  return a < 0 ? 0 : ends(m, a + w.length + 1) ? 8 : 6
}
const ends = (s: string, at: number) => at >= s.length || !/[\p{L}\d]/u.test(s[at])
/** Letters that have to change to get from a to b, more than max counts as max + 1. Two letters swapped are one change. */
export function distance(a: string, b: string, max: number): number {
  if (Math.abs(a.length - b.length) > max) return max + 1
  let p2: number[] = [], p = Array.from({ length: b.length + 1 }, (_, i) => i)
  for (let i = 1; i <= a.length; i++) {
    const c = [i]
    let low = i
    for (let j = 1; j <= b.length; j++) {
      let v = Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1))
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) v = Math.min(v, p2[j - 2] + 1)
      c.push(v); low = Math.min(low, v)
    }
    if (low > max) return max + 1
    p2 = p; p = c
  }
  return p[b.length]
}
/** The word of this version that was probably meant. */
export function meant(ix: Index, w: string): string | null {
  if (w.length < 4) return null
  const max = w.length > 7 ? 2 : 1
  let best: string | null = null, points = Infinity
  for (const [x, n] of ix.words) {
    const d = distance(w, x, max)
    if (d > max) continue
    const p = d * 10 + (x[0] === w[0] ? 0 : 5) - Math.log2(n)
    if (p < points) { points = p; best = x }
  }
  return best
}

export interface Hits { /** Points per row, 0 = does not fit. */ score: Float32Array; n: number; /** What was found, for the marks. */ words: string[]; /** What was read instead of what was typed. */ instead: [typed: string, used: string][]; /** The question was what costs time: the dearest functions come first. */ slow?: boolean }
/** The key behind a name that the build makes of it: set_key_value_SF_Wealth, [This.GV43_SF_Wealth], GV_SF_Wealth. */
export function keyBehind(code: Code, s: string): Key | null {
  const n = s.replace(/^[["']+|[\]"',;]+$/g, '').replace(/^.*\.(?=GV)/i, '').replace(/^(?:\w+\.)*([a-z]{3})\.GetValue$/i, '$1')
  if (/^[a-z]{3}$/.test(n) && n !== s) return code.keys.find(k => k.code === n) ?? null
  const m = /^(?:(?:[a-z]+_)+key_(?:equal_)?(?:value|lhs|rhs|which)_|GV[A-Z\d]*_)(\w+)$/i.exec(n)
  if (!m) return null
  const low = m[1].toLowerCase()
  return code.key.get(m[1]) ?? code.keys.find(k => k.name.toLowerCase() === low) ?? null
}
/** Free slots, old keys and what nothing uses: only worth a place at the end, unless it was asked for by name. */
const late = (r: Row) => r.role === 'unused' || /\(old\)/.test(r.label) || (r.t === 'key' && (!r.used || /\bold\b|free slot|not in use/i.test(r.label) || /not in use/i.test(r.text)))
const known = new WeakMap<Index, Map<string, Float32Array>>()
/** Points of every row for one word, its forms and its relatives. Kept, because a sentence is typed letter by letter. */
function fits(ix: Index, w: string, forms: string[], same: string[], sentence: boolean): Float32Array {
  let m = known.get(ix)
  if (!m) known.set(ix, (m = new Map()))
  const id = sentence ? `${w}?` : w
  let s = m.get(id)
  if (!s) {
    const n = ix.rows.length
    let good = 0
    s = new Float32Array(n)
    for (let i = 0; i < n; i++) { let p = fit(ix, i, w); if (p < 100) for (const x of forms) { const v = word(ix, i, x) * 0.9; if (v > p) p = v } s[i] = p; if (p >= 30) good++ }
    // other words for it: in a question, or when the word itself is hardly there
    if (sentence || good < 8) for (let i = 0; i < n; i++) if (s[i] < 30) for (const x of same) { const v = word(ix, i, x) * 0.65; if (v > s[i]) s[i] = v }
    // three letters inside of longer words are chance as long as a word begins with them
    if (w.length < 4 && s.some(x => x >= 20)) for (let i = 0; i < n; i++) if (s[i] === 3) s[i] = 0
    if (m.size > 80) m.clear()
    m.set(id, s)
  }
  return s
}
export function find(ix: Index, q: string): Hits | null {
  const behind: [string, string][] = [], ask = asked(q.split(/\s+/).map(w => { const k = w.length > 5 ? keyBehind(ix.code, w) : null; if (k) behind.push([w, k.name]); return k ? k.name : w }).join(' '))
  if (!ask.words.length) return null
  const N = ix.rows.length, words: string[] = [], instead = behind, parts: Float32Array[] = [], dear = ask.slow ? ix.rows.reduce((a, r) => Math.max(a, perYear(r.cost, true) || 0), 0) : 0
  if (dear > 0) {
    const score = new Float32Array(N)
    let n = 0
    for (let i = 0; i < N; i++) { const v = perYear(ix.rows[i].cost, true); if (v >= dear / 2000) { score[i] = 1 + (v / dear) * 100; n++ } }
    return { score, n, words: [], instead, slow: true }
  }
  for (const { w, forms, same } of ask.words) {
    let s = fits(ix, w, forms, same, ask.question), any = s.some(x => x > 0)
    if (!any) {
      const m = meant(ix, w)
      if (m) { instead.push([w, m]); words.push(m); s = fits(ix, m, [], [], false); any = true }
      // a word that is nowhere does not spoil a question
      if (!any && ask.question) continue
      if (!any) return { score: new Float32Array(N), n: 0, words: [...words, w], instead }
    } else words.push(w, ...forms, ...(ask.question ? same : []))
    parts.push(s)
  }
  if (!parts.length) return { score: new Float32Array(N), n: 0, words, instead }
  // rare words say more than common ones
  const weight = parts.map(p => { let n = 0; for (const x of p) if (x >= 30) n++; return 1 / Math.log2(8 + n) }), all = weight.reduce((a, x) => a + x, 0), typed = ask.words.map(x => x.w), whole = typed.join(' '), glued = typed.join('_')
  const run = (strict: boolean): Hits & { best: number } => {
    const score = new Float32Array(N)
    let n = 0, best = 0
    for (let i = 0; i < N; i++) {
      let s = 0, got = 0, top = 0
      parts.forEach((p, k) => { if (p[i]) { s += p[i]; got += weight[k]; top = Math.max(top, p[i]) } })
      if (!s || (strict ? got < all * 0.999 : top < 28)) continue
      n++
      const r = ix.rows[i], l = ix.labels[i], name = ix.names[i], share = got / all
      s = (s / parts.length) * (0.5 + 0.5 * share)
      if (l === ` ${whole}`) s += 70; else if (typed.length > 1 && l.includes(` ${whole}`)) s += 20
      if (typed.length > 1 && name === glued) s += 90; else if (typed.length > 1 && name.startsWith(glued)) s += 40
      // a short name says more of what was typed; what much hangs on comes before what nothing uses
      const v = s - Math.min(12, (r.name.length + r.label.length) / 12) + Math.min(9, Math.log2(1 + r.used)) + ((r.t === 'class' || r.t === 'system') && s > 30 ? (ask.question ? 12 : 26) : 0) - (r.role === 'scratch' ? 6 : 0) + (ask.question ? (r.t === 'key' ? (top > 28 ? 8 : 0) : r.t === 'fn' && !TELL.has(r.kind) ? -25 : 0) : 0)
      score[i] = Math.max(0.01, top < 120 && late(r) ? (top > 100 ? 25 : v / 1000) : v)
      if (score[i] > best) best = score[i]
    }
    return { score, n, words: [...new Set(words)], instead, best }
  }
  if (parts.length === 1) return run(true)
  if (ask.question) return run(false)
  const strict = run(true)
  // all words are there, but only somewhere in long texts: what holds one of them in its name may be better
  return strict.best >= 28 ? strict : run(false)
}

/** In the filter on kinds: every kind of function, text and window. */
export const FN = 'fn'
export const isFnKind = (k: string) => k !== 'key' && k !== 'class' && k !== 'system' && k !== 'file'
export const FACETS = ['kind', 'system', 'scope', 'cls', 'role', 'file', 'only', 'touch', 'call'] as const
export type Facet = (typeof FACETS)[number]
export interface Filters { kind: string[]; system: string[]; scope: string[]; cls: string[]; role: string[]; file: string[]; only: string[]; /** Name of a key, name of a function. */ touch: string; call: string }
export const NO_FILTER: Filters = { kind: [], system: [], scope: [], cls: [], role: [], file: [], only: [], touch: '', call: '' }
export const filtered = (f: Filters) => FACETS.some(k => f[k].length > 0)
export interface Found { rows: number[]; counts: Record<Exclude<Facet, 'touch' | 'call'>, Map<string, number>>; /** Without the filter on kinds. */ all: number }
/** The rows that pass, and for every choice of a filter how many it would show beside the other filters. */
export function sift(ix: Index, hits: Hits | null, f: Filters): Found {
  const set = (l: string[]) => (l.length ? new Set(l) : null), kinds = set(f.kind), anyFn = !!kinds?.has(FN), systems = set(f.system), scopes = set(f.scope), roles = set(f.role), files = set(f.file), cls = set(f.cls), want = f.only.reduce((a, id) => a | (1 << ONLY.findIndex(o => o.id === id)), 0)
  const key = f.touch ? ix.code.key.get(f.touch) : undefined, touch = f.touch ? new Set<Thing>(key?.touches.map(t => t.fn)) : null, call = f.call ? new Set<Thing>(ix.code.fn.get(f.call)?.flatMap(x => x.callers.map(c => c.from))) : null
  const counts = { kind: new Map(), system: new Map(), scope: new Map(), cls: new Map(), role: new Map(), file: new Map(), only: new Map() } as Found['counts'], up = (m: Map<string, number>, k: string) => m.set(k, (m.get(k) ?? 0) + 1), rows: number[] = []
  let all = 0
  for (let i = 0; i < ix.rows.length; i++) {
    if (hits && !hits.score[i]) continue
    const r = ix.rows[i]
    if ((touch && !touch.has(r.x)) || (call && !call.has(r.x))) continue
    let miss = 0, bad: Facet | '' = ''
    const no = (k: Facet) => { miss++; bad = k }
    if (kinds && !kinds.has(r.kind) && !(anyFn && r.t === 'fn')) no('kind')
    if (systems && !systems.has(r.system.id)) no('system')
    if (scopes && !scopes.has(r.scope)) no('scope')
    if (roles && !roles.has(r.role)) no('role')
    if (files && !(r.file ? files.has(r.file.path) : ix.used[i]?.some(x => files.has(x.path)))) no('file')
    if (cls && !(r.cls ? cls.has(r.cls.id) : ix.of[i]?.some(c => cls.has(c.id)))) no('cls')
    const lack = want & ~r.only
    if (lack) no('only')
    if (miss > 1) continue
    const on = (k: Facet) => !bad || bad === k
    if (on('kind')) { up(counts.kind, r.kind); all++ }
    if (on('system')) up(counts.system, r.system.id)
    if (on('scope') && r.scope) up(counts.scope, r.scope)
    if (on('role') && r.role) up(counts.role, r.role)
    if (on('file')) { if (r.file) up(counts.file, r.file.path); else for (const x of ix.used[i] ?? []) up(counts.file, x.path) }
    if (on('cls')) { if (r.cls) up(counts.cls, r.cls.id); else for (const c of ix.of[i] ?? []) up(counts.cls, c.id) }
    if (!bad) { ONLY.forEach((o, b) => { if (r.only & (1 << b)) up(counts.only, o.id) }); rows.push(i) }
  }
  return { rows, counts, all }
}

/** ms per game year. What chance or a player starts has no year: it comes after everything that has. */
export const perYear = (c: Cost | null, own = false) => { const v = c && (own ? c.own : c.total ?? c.own); return v == null || c!.per === 'run' ? NaN : v }
const CO = new Intl.Collator('en', { numeric: true, sensitivity: 'base' }), ranks = new WeakMap<Index, Map<string, Int32Array>>()
/** Place of every row in the alphabet of a column, made once. Empty ones come last. */
function rank(ix: Index, id: string, get: (r: Row) => string): Int32Array {
  let m = ranks.get(ix)
  if (!m) ranks.set(ix, (m = new Map()))
  let o = m.get(id)
  if (!o) {
    const l = ix.rows.map((r, i) => [get(r), i] as const).sort((a, b) => Number(!a[0]) - Number(!b[0]) || CO.compare(a[0], b[0]))
    o = new Int32Array(l.length)
    let n = 0
    l.forEach(([s, i], k) => { if (k && s !== l[k - 1][0]) n++; o![i] = s ? n : 1 << 30 })
    m.set(id, o)
  }
  return o
}
export interface By { id: string; desc: boolean; text?: (r: Row) => string; num?: (r: Row) => number }
/** Order of the rows. Without columns the best hit comes first, then what most hangs on. Rows without a value come last either way. */
export function sortRows(ix: Index, rows: number[], hits: Hits | null, by: By[]): number[] {
  const cmp = by.map(b => {
    const d = b.desc ? -1 : 1
    if (b.num) { const v = new Float64Array(ix.rows.length); for (const i of rows) v[i] = b.num(ix.rows[i]); return (a: number, c: number) => { const x = v[a], y = v[c], nx = x !== x, ny = y !== y; return nx || ny ? (nx === ny ? 0 : nx ? 1 : -1) : (x - y) * d } }
    const o = rank(ix, b.id, b.text!), last = 1 << 30
    return (a: number, c: number) => (o[a] === last || o[c] === last ? (o[a] === o[c] ? 0 : o[a] === last ? 1 : -1) : (o[a] - o[c]) * d)
  })
  return [...rows].sort((a, c) => {
    for (const f of cmp) { const r = f(a, c); if (r) return r }
    return (hits ? hits.score[c] - hits.score[a] : Number(ix.rows[a].role === 'scratch') - Number(ix.rows[c].role === 'scratch')) || ix.rows[c].used - ix.rows[a].used || a - c
  })
}

/** The words of a text that were searched for, as [from, to]. Only where a word begins: Wage in SetWage, but not state in estate. */
export function marks(text: string, words: string[]): [number, number][] {
  if (!words.length || !text) return []
  const t = text.toLowerCase(), out: [number, number][] = [], starts = (i: number) => !i || !/[\p{L}\d]/u.test(text[i - 1]) || (/\d/.test(text[i]) !== /\d/.test(text[i - 1])) || (/\p{Lu}/u.test(text[i]) && (/\p{Ll}/u.test(text[i - 1]) || /\p{Ll}/u.test(text[i + 1] ?? '')))
  for (const w of words) {
    if (!w || (w.length < 2 && !/\d/.test(w))) continue
    for (let i = t.indexOf(w); i >= 0; i = t.indexOf(w, i + w.length)) if (starts(i)) { let e = i + w.length; while (/\p{Ll}/u.test(text[e - 1]) && /\p{Ll}/u.test(text[e] ?? '')) e++; out.push([i, e]) }
  }
  out.sort((a, b) => a[0] - b[0])
  const m: [number, number][] = []
  for (const [a, b] of out) { const l = m[m.length - 1]; if (l && a <= l[1]) l[1] = Math.max(l[1], b); else m.push([a, b]) }
  return m
}

/** Time in the unit that fits: 0.4 ms, 38 ms, 1.24 s. */
export function ms(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return ''
  const a = Math.abs(v)
  return a >= 1000 ? `${(v / 1000).toFixed(a >= 10_000 ? 1 : 2)} s` : a >= 10 ? `${v.toFixed(0)} ms` : a >= 1 ? `${v.toFixed(1)} ms` : a >= 0.01 ? `${v.toFixed(2)} ms` : a > 0 ? '< 0.01 ms' : '0 ms'
}
export const HOW: Record<Cost['how'], { name: string; text: string }> = {
  measured: { name: 'measured', text: 'Timed in the game itself' }, counted: { name: 'counted', text: 'Every step was counted in a simulated year, times what one step takes in the game' }, estimated: { name: 'estimated', text: 'Reckoned from the script: how long it is and how often it is called' },
}
/** How often: once, twice, 3,116 times. */
export const often = (n: number) => (n === 1 ? 'once' : n === 2 ? 'twice' : `${n >= 10 ? Math.round(n).toLocaleString('en-US') : Number(n.toFixed(1))} times`)
/** The names of a field as the script writes them: Prod_S<slot>Size. */
export const patterns = (f: Field): string[] => f.raw ?? [f.key].flat()
const BITS = /<[^>]+>|_|[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+|./g
/** What the names of the keys of a class have in common: Prod_S<slot>…, or its two largest families when there is no such thing. */
export function stem(c: Class): string {
  const used = c.fields.filter(f => f.role !== 'unused' && f.keys.length), l = (used.length ? used : c.fields).flatMap(f => { const p = patterns(f); return p.map(n => ({ bits: n.match(BITS) ?? [n], n: f.keys.length / p.length })) })
  if (!l.length) return ''
  if (l.length === 1) return l[0].bits.join('')
  /** The longest beginning that at least this share of them has. */
  const common = (of: typeof l, share: number): string => {
    const all = of.reduce((a, x) => a + x.n, 0)
    let best = '', left = of
    for (let n = 0; ; n++) {
      const m = new Map<string, number>()
      for (const x of left) if (x.bits.length > n) m.set(x.bits[n], (m.get(x.bits[n]) ?? 0) + x.n)
      const top = [...m].sort((a, b) => b[1] - a[1])[0]
      if (!top || top[1] < all * share) return best
      best += top[0]; left = left.filter(x => x.bits[n] === top[0])
    }
  }
  for (const share of [0.9, 0.6]) { const one = common(l, share); if (one.length > 2) return `${one}\u2026` }
  const m = new Map<string, typeof l>()
  for (const x of l) { const k = x.bits.slice(0, x.bits[1] === '_' ? 2 : 1).join(''), g = m.get(k); if (g) g.push(x); else m.set(k, [x]) }
  return [...m.values()].sort((a, b) => b.reduce((s, x) => s + x.n, 0) - a.reduce((s, x) => s + x.n, 0)).slice(0, 2).map(g => (g.length === 1 ? g[0].bits.join('') : `${common(g, 0.9)}\u2026`)).join(', ')
}
