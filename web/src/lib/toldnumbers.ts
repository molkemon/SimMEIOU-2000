import { type Code, type Cond, type Expr, type Fn, isWrite, type Node, type Part, type Told } from './code'

/** Whose value a key in a sentence has. any: that of the place the key belongs to; null: a place that cannot be known from here. */
export type Where = 'province' | 'country' | 'capital' | 'any' | null
/** "of the owner", "In the owner": where that leads, starting from here. root: where the function itself runs. */
export function go(at: string | undefined, here: Where, root: Where): Where {
  if (!at) return here
  if (at === 'this province' || at === 'this country') return root === 'any' ? (at === 'this country' ? 'country' : 'province') : root
  if (at === 'this place' || at.includes('(ROOT)')) return root
  if (at === 'the owner') return here ? 'country' : null
  if (at === 'the capital') return here ? 'capital' : null
  return null
}
/** Every key a told function names, for one question to the server. */
export function keysIn(t: Told): string[] {
  const out = new Set<string>()
  const parts = (s: Part[]) => { for (const p of s) if (typeof p !== 'string' && 'k' in p) out.add(p.k) }
  const expr = (e: Expr): void => { if (typeof e === 'number') return; if (Array.isArray(e)) { if (e[0] === 'fn') expr(e[2]); else { expr(e[1] as Expr); expr(e[2] as Expr) } } else if ('k' in e) out.add(e.k) }
  const cond = (c: Cond): void => { if (c[0] === 'raw') return; if (c[0] === 'some') c[2].forEach(cond); else if (c[0] === 'count') { if (c[4]) cond(c[4]) } else if (c[0] === 'say') parts(c[1]); else if (c[0] === 'in') { parts(c[1]); if (c[2]) cond(c[2]) } else if (c[0] === 'cmp') { expr(c[1]); expr(c[3]) } else if (c[0] === 'when') for (const [a, b] of c[1]) { if (a) cond(a); cond(b) } else (c.slice(1) as Cond[]).forEach(cond) }
  const nodes = (l: Node[]) => { for (const n of l) { if (n.t === 'raw') continue; if (n.t === 'math') { if (!n.var) out.add(n.key); expr(n.e) } else if (n.t === 'say') parts(n.s); else if (n.t === 'in') { if (n.c) cond(n.c); nodes(n.b) } else for (const a of n.arms) { if (a.c) cond(a.c); nodes(a.b) } } }
  for (const s of t.sections) { if (s.c) cond(s.c); if (s.b) nodes(s.b) }
  return [...out].filter(k => !k.includes('$'))
}
const closed = new WeakMap<Fn, Set<string>>()
/** Everything a function writes, with what it calls. */
function writesOf(f: Fn): Set<string> {
  let out = closed.get(f)
  if (!out) {
    out = new Set()
    const seen = new Set([f]), todo = [f]
    for (let x = todo.pop(); x; x = todo.pop()) { for (const t of x.touches) if (isWrite(t.op)) out.add(t.key.name); for (const c of x.calls) if (!seen.has(c.to)) { seen.add(c.to); todo.push(c.to) } }
    closed.set(f, out)
  }
  return out
}
/** The first line of a told function that writes a key, by itself or through a function it calls. From there on the value at the end of a run is not the one the line sees. In a loop everything counts from its first line. */
export function firstWrites(t: Told, code: Code): Map<string, number> {
  const out = new Map<string, number>(), put = (k: string, line: number) => { if (line < (out.get(k) ?? Infinity)) out.set(k, line) }
  const calls = (s: Part[], line: number) => { for (const p of s) if (typeof p !== 'string' && 'd' in p) for (const f of code.fn.get(p.d) ?? []) if (f.kind === 'effect') for (const k of writesOf(f)) put(k, line) }
  const nodes = (l: Node[], loop?: number) => { for (const n of l) { const at = loop ?? n.line; if (n.t === 'raw') continue; if (n.t === 'math') put(n.key, at); else if (n.t === 'say') calls(n.s, at); else if (n.t === 'in') nodes(n.b, loop ?? (n.loop ? n.line : undefined)); else for (const a of n.arms) nodes(a.b, loop ?? (n.t === 'while' ? n.line : undefined)) } }
  for (const s of t.sections) if (s.b) nodes(s.b)
  return out
}
const cut = (v: number, d: number) => Math.trunc(Number((v * 10 ** d).toFixed(6))) / 10 ** d
/** The result of a formula, or null when a part of it is not known. */
export function result(e: Expr, value: (k: string, of?: string) => number | null): number | null {
  if (typeof e === 'number') return e
  if (!Array.isArray(e)) return 'k' in e ? value(e.k, e.of) : null
  if (e[0] === 'fn') {
    const a = result(e[2], value), w = e[1]
    if (a == null) return null
    const r = /square root/.test(w) ? Math.sqrt(a) : /without sign/.test(w) ? Math.abs(a) : /to the power/.test(w) ? Math.exp(a) : /whole (part|number)/.test(w) ? Math.trunc(a) : /cut to \d/.test(w) ? cut(a, +w.match(/\d/)![0]) : /behind the point/.test(w) ? a - Math.trunc(a) : NaN
    return Number.isFinite(r) ? r : null
  }
  const [op, x, y] = e as ['+' | '-' | '*' | '/', Expr, Expr], a = result(x, value), b = result(y, value)
  if (a == null || b == null) return null
  const r = op === '+' ? a + b : op === '-' ? a - b : op === '*' ? a * b : a / b
  return Number.isFinite(r) ? r : null
}
