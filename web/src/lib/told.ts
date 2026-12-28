import type { Code, Cond, Expr, Node, Part, Told } from './code'

/** Sentences and formulas of a function (lib/code Told) made ready to be set: calls and settings that repeat become one line, sums and products lose their inner brackets. */
export interface CallLine { name: string; args: { name: string; value: Part }[]; /** More words after the call. */ rest: Part[]; line: number }
export type Block =
  | { g: 'one'; n: Node }
  | { g: 'calls'; name: string; /** What all have in common. */ same: { name: string; value: Part }[]; /** What differs, one row per call. */ vary: string[]; rows: CallLine[] }
  | { g: 'sets'; e: number; op: string; helper: boolean; nodes: Extract<Node, { t: 'math' }>[] }

/** "Prod_DoCheck (slot = 15)" as the server says it, taken apart. */
export function callOf(s: Part[], line = 0): CallLine | null {
  const d = s[0]
  if (!d || typeof d === 'string' || !('d' in d)) return null
  const args: CallLine['args'] = []
  if (s[1] === ' (') {
    let i = 2
    for (; i < s.length && s[i] !== ')'; i++) {
      const p = s[i]
      if (typeof p === 'string' && p.endsWith(' = ')) { args.push({ name: p.slice(0, -3), value: s[i + 1] ?? '' }); i++ } else if (p !== ', ') return null
    }
    return { name: d.d, args, rest: s.slice(i + 1), line }
  }
  return { name: d.d, args, rest: s.slice(1), line }
}
const same = (a: unknown, b: unknown) => a === b || JSON.stringify(a) === JSON.stringify(b)
export function blocks(l: Node[]): Block[] {
  const out: Block[] = []
  for (let i = 0; i < l.length;) {
    const n = l[i]
    if (n.t === 'math' && typeof n.e === 'number' && !n.result && !n.var) {
      let j = i + 1
      const of: typeof n[] = [n]
      for (; j < l.length; j++) { const m = l[j]; if (m.t !== 'math' || m.op !== n.op || m.e !== n.e || m.result || m.var || !!m.helper !== !!n.helper) break; of.push(m) }
      if (of.length > 1) { out.push({ g: 'sets', e: n.e, op: n.op, helper: !!n.helper, nodes: of }); i = j; continue }
    }
    const c = n.t === 'say' ? callOf(n.s, n.line) : null
    if (c && !c.rest.length && c.args.length) {
      const rows = [c], sig = (x: CallLine) => `${x.name}(${x.args.map(a => a.name)})`
      let j = i + 1
      for (; j < l.length; j++) { const m = l[j], d = m.t === 'say' ? callOf(m.s, m.line) : null; if (!d || d.rest.length || sig(d) !== sig(c)) break; rows.push(d) }
      if (rows.length > 1) {
        const v = c.args.map((a, k) => rows.some(r => !same(r.args[k].value, a.value)))
        out.push({ g: 'calls', name: c.name, same: c.args.filter((_, k) => !v[k]), vary: c.args.filter((_, k) => v[k]).map(a => a.name), rows }); i = j; continue
      }
    }
    out.push({ g: 'one', n }); i++
  }
  return out
}

/** a + b - c as [+a, +b, -c]. */
export function terms(e: Expr): { minus: boolean; e: Expr }[] {
  if (!Array.isArray(e) || (e[0] !== '+' && e[0] !== '-')) return [{ minus: false, e }]
  const [op, a, b] = e as ['+' | '-', Expr, Expr], r = op === '+' ? terms(b) : terms(b).map(t => ({ ...t, minus: !t.minus }))
  return [...terms(a), ...r].map((t, i) => (i && typeof t.e === 'number' && t.e < 0 ? { minus: !t.minus, e: -t.e } : t))
}
/** a x b x c as [a, b, c]. */
export const factors = (e: Expr): Expr[] => (Array.isArray(e) && e[0] === '*' ? [...factors(e[1] as Expr), ...factors(e[2] as Expr)] : [e])
/** About how many letters it takes. */
export function width(e: Expr, name: (k: string) => string): number {
  if (typeof e === 'number') return String(e).length
  if (Array.isArray(e)) return e[0] === 'fn' ? e[1].length + 3 + width(e[2], name) : 3 + width(e[1], name) + width(e[2], name)
  return 'k' in e ? name(e.k).length + 2 + (e.of ? e.of.length + 4 : 0) : e.x.length
}
export const condWidth = (c: Cond, name: (k: string) => string): number => {
  switch (c[0]) {
    case 'and': case 'or': return (c.slice(1) as Cond[]).reduce((a, x) => a + condWidth(x, name) + 5, 0)
    case 'not': return 4 + condWidth(c[1], name)
    case 'cmp': return width(c[1], name) + width(c[3], name) + 3
    case 'say': return partsWidth(c[1], name)
    case 'when': case 'some': return 999
    case 'count': return c[1].length + 16 + (c[4] ? condWidth(c[4], name) : 0)
    case 'raw': return c[1].length
    case 'in': return partsWidth(c[1], name) + 2 + (c[2] ? condWidth(c[2], name) : 0)
  }
}
export const partsWidth = (s: Part[], name: (k: string) => string) => s.reduce((a, p) => a + (typeof p === 'string' ? p.length : 'k' in p ? name(p.k).length + 2 : 'd' in p ? p.d.length : (p.text ?? p.n).length), 0)

/** What an argument stands for: class = SF is Peasants. */
export function argLabel(code: Code, name: string, v: string): string | null {
  const n = name.toLowerCase().replace(/[ _]/g, ''), own = Object.entries(code.sets).find(([s]) => s.toLowerCase() === n)?.[1][v]
  if (own) return own === v ? null : own
  if (!/[A-Za-z]/.test(v)) return null
  // SF is Peasants in most sets of names: what most of them say counts
  const seen = new Map<string, number>(), all = Object.values(code.sets).map(s => s[v]).filter(Boolean)
  for (const s of all) seen.set(s.toLowerCase(), (seen.get(s.toLowerCase()) ?? 0) + 1)
  const [top, second] = [...seen].sort((a, b) => b[1] - a[1])
  if (!top || (second && second[1] >= top[1])) return null
  return all.filter(s => s.toLowerCase() === top[0]).sort()[0]
}
/** A short name for every way a function is called: only what tells them apart. */
export function choices(code: Code, calls: Record<string, string>[]): string[] {
  if (calls.length < 2) return calls.map(() => '')
  const names = [...new Set(calls.flatMap(c => Object.keys(c)))], val = (c: Record<string, string>, n: string) => c[n] ?? '–', apart = (l: string[]) => new Set(calls.map(c => l.map(n => val(c, n)).join('|'))).size
  const goal = apart(names), known = (n: string) => calls.filter(c => c[n] && argLabel(code, n, c[n])).length, vary = names.filter(n => new Set(calls.map(c => val(c, n))).size > 1).sort((a, b) => apart([b]) - apart([a]) || known(b) - known(a))
  const use: string[] = []
  for (const n of vary) { if (use.length && apart(use) === goal) break; if (!use.length || apart([...use, n]) > apart(use)) use.push(n) }
  return calls.map(c => use.map(n => (c[n] == null ? `no ${n}` : (l => l ?? (use.length > 1 || !/[A-Za-z]/.test(c[n]) || c[n] === 'yes' ? `${n} ${c[n]}` : c[n]))(argLabel(code, n, c[n])))).join(', '))
}
/** The arguments of a call with the names the function gives them. The sentence writes "Base Wage" for Base_Wage. */
export function realArgs(args: CallLine['args'], script: string): Record<string, string> {
  const flat = (s: string) => s.toLowerCase().replace(/[ _]/g, ''), real = new Map([...script.matchAll(/\$(\w+)\$|\[\[!?(\w+)\]/g)].map(m => m[1] ?? m[2]).map(n => [flat(n), n])), out: Record<string, string> = {}
  for (const a of args) {
    const v = typeof a.value === 'string' ? a.value : 'k' in a.value ? a.value.k : 'd' in a.value ? a.value.d : a.value.n, n = real.get(flat(a.name))
    if (n && /^[\w.:@-]{1,120}$/.test(v)) out[n] = v
  }
  return out
}

/** A line of script in coloured pieces. name: a word that may be a key or a function, hole: one with $arguments$ in it. */
export type Token = { t: 'text' | 'num' | 'str' | 'note' | 'name' | 'hole' | 'word'; s: string }
export function tokens(line: string): Token[] {
  const out: Token[] = []
  let quote = false, at = line.length
  for (let i = 0; i < line.length; i++) { if (line[i] === '"') quote = !quote; else if (line[i] === '#' && !quote) { at = i; break } }
  const code = line.slice(0, at), put = (t: Token['t'], s: string) => { if (!s) return; const l = out[out.length - 1]; if (l && l.t === t && t === 'text') l.s += s; else out.push({ t, s }) }
  let from = 0
  for (const m of code.matchAll(/"[^"]*"?|[A-Za-z_$][\w.$]*|-?\b\d+(?:\.\d+)*\b/g)) {
    put('text', code.slice(from, m.index)); from = m.index + m[0].length
    const s = m[0]
    put(s[0] === '"' ? 'str' : s.includes('$') ? 'hole' : /^-?\d/.test(s) ? 'num' : /^\s*=\s*\{?/.test(code.slice(from)) && /^(if|else|else_if|limit|while|AND|OR|NOT|NOR|trigger|immediate|option|hidden_effect|random_list|switch|trigger_switch)$/.test(s) ? 'word' : 'name', s)
  }
  put('text', code.slice(from)); put('note', line.slice(at))
  return out
}
/** The branches of a chance with their share of it, or null when the steps are no branches. */
export interface Share { share: number; b: Node[]; line: number; c?: Cond; more?: [string | number, Cond | null][] }
export function shares(l: Node[]): Share[] | null {
  const out = l.map((n): Share | null => { const m = n.t === 'in' && typeof n.s[0] === 'string' ? n.s[0].match(/^([\d.]+) parts? of the chance/) : null; if (!m) return null; const x = n as Extract<Node, { t: 'in' }>; return { share: +m[1], b: x.b, line: n.line, ...(x.c && { c: x.c }), ...(x.more && { more: x.more }) } })
  if (!out.length || out.some(x => !x)) return null
  const all = out.reduce((a, x) => a + x!.share, 0)
  return all > 0 ? out.map(x => ({ ...x!, share: x!.share / all })) : null
}
/** Functions that differ only in a number, such as Prod_SortClear0 to 15, as one. */
export function alike<T>(l: T[], name: (x: T) => string): { first: T; more: number }[] {
  const by = new Map<string, { first: T; more: number }>()
  for (const x of l) { const k = name(x).replace(/\d+/g, '#'), o = by.get(k); if (o) o.more++; else by.set(k, { first: x, more: 0 }) }
  return [...by.values()]
}

const PLACES: [RegExp, string][] = [[/the (?:place|province|country) the event runs in \(ROOT\)|the starting place/g, 'ROOT'], [/the place it is called from/g, 'PREV'], [/the place before that/g, 'PREV_PREV'], [/the place it came from/g, 'FROM'], [/the owner\b/g, 'owner'], [/the controller\b/g, 'controller'], [/the capital\b/g, 'capital_scope'], [/the overlord\b/g, 'overlord'], [/the emperor\b/g, 'emperor'], [/the world \(AAA\)/g, 'AAA'], [/the mother country/g, 'colonial_parent']]
/** Scopes as the script writes them: "In the owner" becomes "In owner". */
export const scopeWords = (s: string) => PLACES.reduce((a, [r, w]) => a.replace(r, w), s)
/** Words that stand for more than one thing in this function: there the script name has to say which. */
export function clashes(t: Told, label: (k: string) => string | undefined): Set<string> {
  const seen = new Map<string, Set<string>>(), add = (text: string | undefined, n: string) => { if (!text || text === n) return; const s = seen.get(text); if (s) s.add(n); else seen.set(text, new Set([n])) }
  const walk = (x: unknown): void => {
    if (Array.isArray(x)) { x.forEach(walk); return }
    if (!x || typeof x !== 'object') return
    const o = x as Record<string, unknown>
    if (typeof o.k === 'string') add(label(o.k), o.k)
    if (typeof o.key === 'string') add(label(o.key), o.key)
    if (typeof o.n === 'string' && typeof o.text === 'string') add(o.text, o.n)
    for (const v of Object.values(o)) if (v && typeof v === 'object') walk(v)
  }
  walk(t.sections)
  return new Set([...seen].filter(([, s]) => s.size > 1).map(([w]) => w))
}
