/** The code of one MEIOU version (GET /api/code): keys, functions, classes, systems and how they hang together. Everything is looked up by number, `of*` give the readable side. */

export type Kind = 'effect' | 'trigger' | 'event' | 'decision' | 'interface' | 'text' | 'on_action' | 'disaster' | string
export type Op = '=' | '+' | '-' | '*' | '/' | 'r'
export type ScopeLetter = 'c' | 'p' | '?'
/** Where the keys of a class live. node: a province that stands for its trade node; world: the hidden country AAA. */
export type Scope = 'province' | 'country' | 'both' | 'node' | 'world' | 'scratch'

export interface RawCode {
  systems: { id: string; name: string; text: string }[]; /** Functions that belong to another system than their file. */ moved?: Record<number, string>
  sets: Record<string, Record<string, string>>
  year: YearPart[]; build: BuildMap | null
  classes: RawClass[]
  files: [path: string, system: string, text: string][]
  items: [name: string, kind: Kind, file: number, line: number, scopes: string, text: string, title?: string][]
  keys: [name: string, code: string, line: number, format: string, texts: number, cls: number, field: number, label: string, text: string][]
  calls: [from: number, to: number, places: number][]
  touch: [item: number, key: number, op: Op, scope: ScopeLetter, places: number][]
  /** Functions whose script changed since their words were written. */
  old?: number[]
  /** What is probably a mistake: a key, function or event that does not exist, an argument a call leaves out, a function started in the wrong kind of place. */
  checks?: [kind: Check['kind'], what: string, item: number, by: number[]][]
  cost: { items: Record<string, Cost>; [k: string]: unknown } | null
  /** The engine is counting the cost of this version: ask again in a minute. */
  counting?: boolean
  /** Address of the folder src at this commit, with a slash at its end. */
  blob?: string | null
  /** A function writes a key whose name comes in as an argument, and this one calls it with that name. */
  /** Those who call most come first. */ via?: [key: number, fn: number, caller: number][]; /** Functions and events that files name which are not walked: missions, units. */ elsewhere?: Record<number, string>
}
interface RawClass { id: string; name: string; system: string; scope: Scope; text: string; count?: string; life?: string; fields: (Omit<Field, 'keys' | 'members'> & { keys: [number, ...string[]][] })[]; links?: Link[] }
export interface Link { to: string; kind: 'has' | 'part of' | 'feeds' | 'reads' | 'sums into' | 'copies' | 'refers to'; text?: string }
export interface Field { key: string | string[]; /** The same with the letters themselves where a set is small: Edict_<adm|dip|mil>_Cost. */ raw?: string[]; name: string; text: string; unit?: string; group?: string; role?: 'id' | 'input' | 'state' | 'result' | 'display' | 'scratch' | 'unused'; scope?: Scope; sets: string[]; keys: Key[]; /** per key: the member of each set, e.g. ['SF', '3'] */ members: string[][] }
export interface YearPart { id: string; name: string; when: string; text?: string; steps: YearStep[] }
export interface YearStep { event: string; day?: string; name: string; text: string; system?: string; only?: string }
export interface BuildMap {
  scripts: { id: string; file: string; name: string; group: string; text: string; run?: string; reads: string[]; writes: string[]; makes?: string; state: string; why?: string }[]
  steps: { n: number; name: string; text: string; script?: string; reads?: string[]; writes?: string[] }[]
  generated: { file: string; by: string; from: string[]; edit?: string; part?: string }[]
  families: { pattern: string; text: string; by: string; example?: string }[]
}
/** What a function costs. ms per game year, or per run where `per` is 'run'. own: without what it calls. how: measured in the game, counted by the engine, or estimated. */
export interface Cost { n?: number; own?: number; total?: number; how: 'measured' | 'counted' | 'estimated'; per?: 'run' | 'year'; kinds?: Record<string, number>; /** ms a year per caller, by the number of its item. */ by?: Record<string, number> }

export interface Key { i: number; name: string; code: string; line: number; format: string; texts: number; label: string; text: string; cls: Class | null; field: Field | null; touches: Touch[]; /** where it is written: c, p, ? */ scopes: string }
export interface Fn { i: number; /** Files that are not walked use it: missions, units. */ elsewhere?: string; name: string; kind: Kind; file: File; line: number; scopes: string; text: string; title: string; touches: Touch[]; callers: Call[]; calls: Call[]; cost: Cost | null; system: System; /** The script changed since `text` was written. */ old: boolean }
export interface Touch { fn: Fn; key: Key; op: Op; scope: ScopeLetter; places: number }
export interface Call { from: Fn; to: Fn; places: number }
export interface File { i: number; path: string; system: System; text: string; fns: Fn[]; generated?: BuildMap['generated'][number] }
export interface System { i: number; id: string; name: string; text: string; files: File[]; classes: Class[]; fns: Fn[] }
export interface Class { i: number; id: string; name: string; system: System; scope: Scope; text: string; count?: string; life?: string; fields: Field[]; links: Link[]; keys: Key[] }

/** syntax: brackets or quotes that do not match; what = file:line: words, without fn and by. owner, twice, branch: what = line: words, in the file of `by`. flag: what = its name, perhaps with (meant: name?). price: what = 'adm 50 25, …': asked, taken; fn takes it, by asks for it. flagmod: what = name of a flag that only exists as a modifier. again, mixup: as twice. idle: fn = an event that nothing starts. */
export interface Check { kind: 'key' | 'function' | 'event' | 'argument' | 'scope' | 'syntax' | 'owner' | 'twice' | 'branch' | 'flag' | 'price' | 'flagmod' | 'again' | 'mixup' | 'idle'; what: string; fn: Fn | null; by: Fn[] }
export interface Code {
  checks: Check[]
  systems: System[]; classes: Class[]; files: File[]; fns: Fn[]; keys: Key[]; sets: RawCode['sets']; year: YearPart[]; build: BuildMap | null; cost: RawCode['cost']; counting: boolean
  system: Map<string, System>; cls: Map<string, Class>; key: Map<string, Key>
  /** Functions by name. An effect and a trigger may share one. */
  fn: Map<string, Fn[]>
  /** Files the build scripts make that hold no script the map knows: texts, windows, lists. */
  made: File[]; blob: string | null; /** Functions that write a key by a name they are given, with those who call them with it. */ via: Map<Key, { fn: Fn; from: Fn[] }[]>
}

export const isWrite = (op: Op) => op !== 'r'

/** Texts of the game carry signs for colours and icons: \u00a7Y, \u00a7!, \u00a3name\u00a3. */
export const uncolour = (s: string) => (s.includes('\u00a7') ? s.replace(/\u00a7[A-Za-z!]?/g, '') : s)
/** The same for a title, which may begin with what is left of an icon. */
export const unsign = (s: string) => (/[\u00a7\u00a3]/.test(s) ? uncolour(s.replace(/^[^\u00a3]*\u00a3(?=\s)/, '').replace(/\u00a3\w+\u00a3?/g, '').replace(/\u00a3/g, '')).replace(/ {2,}/g, ' ').trim() : s)
const spell = (key: string, sets: RawCode['sets']) => key.replace(/<(\w+)>/g, (all, id: string) => { const l = Object.keys(sets[id] ?? {}); return /_(or|but)_/.test(id) && l.length > 1 && l.length < 5 && l.join('|').length < 25 ? `<${l.join('|')}>` : all })
export function readCode(r: RawCode): Code {
  const systems: System[] = r.systems.map((s, i) => ({ i, id: s.id, name: s.name, text: s.text, files: [], classes: [], fns: [] })), system = new Map(systems.map(s => [s.id, s]))
  const none: System = { i: systems.length, id: 'other', name: 'Other', text: 'What belongs to no other part.', files: [], classes: [], fns: [] }
  const sys = (id: string) => system.get(id) ?? (systems.push(none), system.set(none.id, none), none)
  const made = new Map(r.build?.generated.filter(g => !g.part).map(g => [g.file, g]))
  const old = new Set(r.old)
  const files: File[] = r.files.map(([path, s, text], i) => ({ i, path, text, system: sys(s), fns: [], generated: made.get(path) }))
  const fns: Fn[] = r.items.map(([name, kind, f, line, scopes, text, title], i) => ({ i, elsewhere: r.elsewhere?.[i], name, kind, file: files[f], line, scopes, text, title: title ? unsign(title) : '', touches: [], callers: [], calls: [], cost: r.cost?.items[i] ?? null, system: r.moved?.[i] ? sys(r.moved[i]) : files[f].system, old: old.has(i) }))
  const keys: Key[] = r.keys.map(([name, code, line, format, texts, , , label, text], i) => ({ i, name, code, line, format, texts, label, text, cls: null, field: null, touches: [], scopes: '' }))
  const classes: Class[] = r.classes.map((c, i) => {
    const out: Class = { i, id: c.id, name: c.name, system: sys(c.system), scope: c.scope, text: c.text, count: c.count, life: c.life, links: c.links ?? [], fields: [], keys: [] }
    out.fields = c.fields.map(f => { const field: Field = { ...f, raw: [f.key].flat().map(k => spell(k, r.sets)), keys: f.keys.map(k => keys[k[0]]), members: f.keys.map(k => k.slice(1) as string[]) }; for (const k of field.keys) { k.cls = out; k.field = field; out.keys.push(k) } return field })
    out.system.classes.push(out)
    return out
  })
  for (const f of files) f.system.files.push(f)
  for (const f of fns) { f.file.fns.push(f); f.system.fns.push(f) }
  for (const [a, b, places] of r.calls) { const c = { from: fns[a], to: fns[b], places }; c.from.calls.push(c); c.to.callers.push(c) }
  for (const [i, k, op, scope, places] of r.touch) { const t = { fn: fns[i], key: keys[k], op, scope, places }; t.fn.touches.push(t); t.key.touches.push(t) }
  for (const k of keys) k.scopes = [...new Set(k.touches.filter(t => isWrite(t.op)).map(t => t.scope))].sort().join('')
  const fn = new Map<string, Fn[]>()
  for (const f of fns) { const l = fn.get(f.name); if (l) l.push(f); else fn.set(f.name, [f]) }
  const checks = (r.checks ?? []).map(([kind, what, i, by]) => ({ kind, what, fn: fns[i] ?? null, by: by.map(b => fns[b]) }))
  const via: Code['via'] = new Map()
  for (const [k, f, from] of r.via ?? []) { let l = via.get(keys[k]); if (!l) via.set(keys[k], (l = [])); let o = l.find(x => x.fn === fns[f]); if (!o) l.push((o = { fn: fns[f], from: [] })); if (fns[from] && !o.from.includes(fns[from])) o.from.push(fns[from]) }
  const paths = new Set(files.map(f => f.path)), helper = system.get('helpers') ?? systems[0], homes = new Map(files.filter(f => f.generated).map(f => [f.generated!.by, f.system]))
  const rest: File[] = (r.build?.generated ?? []).filter((g, i, a) => !paths.has(g.file) && !g.file.endsWith('/') && a.findIndex(x => x.file === g.file) === i).map((g, i) => ({ i: files.length + i, path: g.file, text: '', system: homes.get(g.by) ?? helper, fns: [], generated: g }))
  return { made: rest, blob: r.blob ?? null, via, checks, systems, classes, files, fns, keys, sets: r.sets, year: r.year, build: r.build, cost: r.cost, counting: !!r.counting, system, cls: new Map(classes.map(c => [c.id, c])), key: new Map(keys.map(k => [k.name, k])), fn }
}

/** What is open on the page: `sel` in the address. k:SF_Wealth, f:effect:Prod_DoMain, c:industry, s:trade, d:common/scripted_effects/SYS-Prod.txt */
export type Sel = { t: 'key'; key: Key } | { t: 'fn'; fn: Fn } | { t: 'class'; cls: Class } | { t: 'system'; system: System } | { t: 'file'; file: File }
export function readSel(c: Code, s: string): Sel | null {
  const at = s.indexOf(':'), kind = s.slice(0, at), id = s.slice(at + 1)
  if (kind === 'k') { const key = c.key.get(id); return key ? { t: 'key', key } : null }
  if (kind === 'c') { const cls = c.cls.get(id); return cls ? { t: 'class', cls } : null }
  if (kind === 's') { const system = c.system.get(id); return system ? { t: 'system', system } : null }
  if (kind === 'd') { const file = c.files.find(f => f.path === id) ?? c.made.find(f => f.path === id); return file ? { t: 'file', file } : null }
  if (kind === 'f') { const n = id.indexOf(':'), l = c.fn.get(id.slice(n + 1)), fn = l?.find(f => f.kind === id.slice(0, n)) ?? l?.[0]; return fn ? { t: 'fn', fn } : null }
  return null
}
export const selOf = (x: Key | Fn | Class | System | File): string => 'touches' in x && 'code' in x ? `k:${x.name}` : 'kind' in x ? `f:${x.kind}:${x.name}` : 'path' in x ? `d:${x.path}` : 'fields' in x ? `c:${x.id}` : `s:${x.id}`

export const SCOPES: Record<Scope, { name: string; text: string }> = {
  country: { name: 'Country', text: 'Every country has its own.' }, province: { name: 'Province', text: 'Every province has its own.' }, both: { name: 'Country and province', text: 'Provinces have it, and countries have it too, mostly as the sum or the mean of their provinces.' },
  node: { name: 'Trade sector', text: 'Stored on the one province that stands for its trade node or sector.' }, world: { name: 'World', text: 'Exists once, on the hidden country AAA.' }, scratch: { name: 'While a function runs', text: 'A helper: it means something only while a function runs.' },
}
export const KINDS: Record<string, string> = { effect: 'Effect', trigger: 'Trigger', event: 'Event', decision: 'Decision', interface: 'Interface element', text: 'Text', on_action: 'On action', disaster: 'Disaster' }

// ---- one function told in words (GET /api/code/explain)
export type Part = string | { k: string; of?: string } | { d: string } | { n: string; text?: string }
export type Expr = number | { k: string; of?: string } | { x: string } | ['fn', string, Expr] | ['+' | '-' | '*' | '/', Expr, Expr]
export type Cond = ['and' | 'or', ...Cond[]] | ['not', Cond] | ['cmp', Expr, '>=' | '<' | '=' | '!=' | '>' | '<=', Expr] | ['say', Part[]] | ['in', Part[], Cond | null] | /** if a: b; otherwise: c */ ['when', [Cond | null, Cond][]] | ['some', number | string, Cond[], 'at least' | 'fewer than'] | /** at least n owned provinces where … */ ['count', string, number | string, string, Cond | null] | /** Script without words. */ ['raw', string]
export type Node =
  | { t: 'math'; key: string; of?: string; op: '=' | '+' | '-' | '*' | '/'; e: Expr; line: number; helper?: boolean; /** The caller goes on with it. */ result?: 1; /** A variable of the game, not a key. */ var?: 1 }
  | { t: 'say'; s: Part[]; line: number; call?: 1; /** A text the player gets to see. */ quiet?: 1 }
  | { t: 'raw'; s: string; line: number }
  | { t: 'if' | 'while'; arms: { c: Cond | null; b: Node[] }[]; line: number }
  | { t: 'in'; s: Part[]; at?: string; c?: Cond; b: Node[]; loop?: 1; /** By chance. */ dice?: 1; /** Its chance times a number, if. */ more?: [string | number, Cond | null][]; /** Only shown to the player, not done. */ shown?: 1; line: number }
export interface Told { item: number; /** An event: when it comes. */ about?: { when: string; once?: true; hidden?: true; /** What changes the waiting time: [factor, condition]. */ more?: [string | number, Cond | null][] }; args: Record<string, string>; calls: Record<string, string>[]; /** Arguments that other calls use. */ left?: string[]; sections: { title: string; name?: { n: string; text?: string } | null; c?: Cond; b?: Node[]; line?: number; /** How much the computer likes this choice. */ ai?: number | string ; /** What changes that weight: [factor, condition]. */ aiMore?: [string | number, Cond | null][]}[]; file: string; from: number; to: number; script: string }

// ---- two versions compared (GET /api/code/diff)
export interface CodeDiff {
  /** numbers: only numbers differ; same: it reads the same in words (another order, a text); raw: then the lines of its script. lines: as in a diff, … = left out. */
  changed: { name: string; kind: Kind; numbers: boolean; same: boolean; lines: [' ' | '+' | '-' | '…', string][]; raw?: [' ' | '+' | '-' | '…', string][]; /** Lines that were left out. */ cut?: number }[]
  more: number; new: { name: string; kind: Kind }[]; gone: { name: string; kind: Kind }[]; keys: { new: string[]; gone: string[] }
  /** The commit both versions come from: the other one has gone on since, and this is compared instead. */ base?: string
  /** Changed files that hold no functions, by folder. */ other?: Record<string, string[]>
}
