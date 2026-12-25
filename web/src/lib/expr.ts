/**
 * One small expression language for map values, table columns, charts and filters.
 *   Class_Total / km2                      any key or province field, + - * / % ^
 *   100 * Class_Urban / sum(Class_Urban)   aggregates over all shown rows
 *   Class_Total / sum(Class_Total, region) or within a group
 *   B.TN_ProvPrc1 - A.TN_ProvPrc1          explicit run, @n an explicit iteration (Class_Total@0, @last)
 *   {Global Food Price} * 2                 a world value of MEIOU's own log, by its name
 *   superregion = "France" and Land_Soil > 80  comparisons, and / or / not, ~ (contains), in (a, b)
 */
export type Node =
  | { t: 'num'; v: number } | { t: 'str'; v: string }
  | { t: 'id'; name: string; side?: 'A' | 'B'; iter?: number | 'first' | 'last'; at: number }
  | { t: 'un'; op: '-' | 'not'; x: Node }
  | { t: 'bin'; op: string; a: Node; b: Node }
  | { t: 'in'; x: Node; list: Node[] }
  | { t: 'if'; c: Node; a: Node; b: Node }
  | { t: 'call'; fn: string; args: Node[]; at: number }
export interface Ref { name: string; side?: 'A' | 'B'; iter?: number | 'first' | 'last' }
export type Column = ArrayLike<number> | readonly string[]
export interface Env { n: number; column(ref: Ref): Column | undefined; suggest?(name: string): string | undefined }

export class ExprError extends Error { at: number; constructor(m: string, at = 0) { super(m); this.at = at } }

const ELEMENT: Record<string, [number, number]> = {
  abs: [1, 1], sqrt: [1, 1], log: [1, 1], ln: [1, 1], log2: [1, 1], exp: [1, 1], floor: [1, 1], ceil: [1, 1], round: [1, 2], sign: [1, 1],
  min: [2, 9], max: [2, 9], clamp: [3, 3], if: [3, 3],
}
const AGG = ['sum', 'mean', 'avg', 'median', 'stdev', 'count', 'lowest', 'highest', 'rank', 'share'] as const
export const FUNCTIONS: Record<string, string> = {
  sum: 'sum(x) or sum(x, region): total over all rows, or within the group', mean: 'mean(x, group?): average', median: 'median(x, group?)', stdev: 'stdev(x, group?): standard deviation',
  count: 'count(x, group?): rows with a value', lowest: 'lowest(x, group?)', highest: 'highest(x, group?)', rank: 'rank(x, group?): 1 = largest', share: 'share(x, group?): percent of the total',
  if: 'if(condition, then, else)', clamp: 'clamp(x, low, high)', min: 'min(a, b, …)', max: 'max(a, b, …)', abs: 'abs(x)', sqrt: 'sqrt(x)', log: 'log(x): base 10', ln: 'ln(x)', exp: 'exp(x)', round: 'round(x, digits?)',
}

interface Tok { k: 'num' | 'str' | 'id' | 'op' | 'end'; v: string; at: number }
function lex(s: string): Tok[] {
  const re = /\s*(?:(\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|\.\d+)([kKM](?![\w]))?|"([^"]*)"|'([^']*)'|([A-Za-z_]\w*|\{[^{}]+\})|(<=|>=|!=|==|!~|&&|\|\||[-+*\/%^()<>=~!,?:.@\u2212×÷]))/y
  const out: Tok[] = []
  let i = 0
  while (i < s.length) {
    if (/^\s*$/.test(s.slice(i))) break
    re.lastIndex = i
    const m = re.exec(s)
    if (!m) throw new ExprError(`Unexpected character "${s.slice(i).trim()[0]}"`, i + (s.slice(i).length - s.slice(i).trimStart().length))
    const at = i + m[0].length - m[0].trimStart().length
    if (m[1] != null) out.push({ k: 'num', v: String(Number(m[1]) * (m[2] === 'M' ? 1e6 : m[2] ? 1e3 : 1)), at })
    else if (m[3] != null || m[4] != null) out.push({ k: 'str', v: m[3] ?? m[4], at })
    else if (m[5]) out.push({ k: 'id', v: m[5].replace(/^\{\s*|\s*\}$/g, ''), at })
    else out.push({ k: 'op', v: ({ '\u2212': '-', '×': '*', '÷': '/', '&&': 'and', '||': 'or', '==': '=' } as Record<string, string>)[m[6]] ?? m[6], at })
    i = re.lastIndex
  }
  out.push({ k: 'end', v: '', at: s.length })
  return out
}

export function parse(src: string): Node {
  const T = lex(src)
  let p = 0
  const is = (v: string) => (T[p].k === 'op' || (T[p].k === 'id' && /^(and|or|not|in)$/i.test(T[p].v))) && T[p].v.toLowerCase() === v
  const eat = (v: string) => (is(v) ? (p++, true) : false)
  const need = (v: string) => { if (!eat(v)) throw new ExprError(T[p].k === 'end' ? `Missing "${v}" at the end` : `Expected "${v}" before "${T[p].v}"`, T[p].at) }
  const chain = (next: () => Node, ops: string[]) => { let a = next(); for (let o; (o = ops.find(is));) { p++; a = { t: 'bin', op: o, a, b: next() } } return a }
  const ternary = (): Node => { const c = or(); if (!eat('?')) return c; const a = ternary(); need(':'); return { t: 'if', c, a, b: ternary() } }
  const or = (): Node => chain(and, ['or'])
  const and = (): Node => chain(not, ['and'])
  const not = (): Node => (eat('not') || eat('!') ? { t: 'un', op: 'not', x: not() } : cmp())
  const cmp = (): Node => {
    const a = add()
    const o = ['=', '!=', '<=', '>=', '<', '>', '~', '!~'].find(is)
    if (o) { p++; return { t: 'bin', op: o, a, b: add() } }
    if (eat('in')) { need('('); const list = [add()]; while (eat(',')) list.push(add()); need(')'); return { t: 'in', x: a, list } }
    return a
  }
  const add = (): Node => chain(mul, ['+', '-'])
  const mul = (): Node => chain(unary, ['*', '/', '%'])
  const unary = (): Node => (eat('-') ? { t: 'un', op: '-', x: unary() } : eat('+') ? unary() : pow())
  const pow = (): Node => { const a = prim(); return eat('^') ? { t: 'bin', op: '^', a, b: unary() } : a }
  const prim = (): Node => {
    const t = T[p]
    if (t.k === 'num') { p++; return { t: 'num', v: Number(t.v) } }
    if (t.k === 'str') { p++; return { t: 'str', v: t.v } }
    if (eat('(')) { const x = ternary(); need(')'); return x }
    if (t.k !== 'id' || /^(and|or|not|in)$/i.test(t.v)) throw new ExprError(t.k === 'end' ? 'The formula ends too early' : `Unexpected "${t.v}"`, t.at)
    p++
    if (is('(')) {
      p++
      const fn = t.v.toLowerCase(), args: Node[] = []
      if (!eat(')')) { do args.push(ternary()); while (eat(',')); need(')') }
      const agg = (AGG as readonly string[]).includes(fn), ar = ELEMENT[fn]
      if (!agg && !ar) throw new ExprError(`Unknown function ${t.v}()`, t.at)
      const [lo, hi] = agg ? [1, 2] : ar
      if (args.length < lo || args.length > hi) throw new ExprError(`${t.v}() takes ${lo === hi ? lo : `${lo} to ${hi}`} argument${hi > 1 ? 's' : ''}`, t.at)
      return { t: 'call', fn, args, at: t.at }
    }
    const id: Extract<Node, { t: 'id' }> = { t: 'id', name: t.v, at: t.at }
    if (/^[abAB]$/.test(t.v) && is('.')) {
      p++
      if (T[p].k !== 'id') throw new ExprError(`Name a key after "${t.v}."`, T[p].at)
      id.side = t.v.toUpperCase() as 'A' | 'B'; id.name = T[p++].v
    }
    if (eat('@')) {
      const i = T[p++]
      if (i.k === 'num' && Number.isInteger(+i.v)) id.iter = +i.v
      else if (i.k === 'id' && /^(first|last)$/i.test(i.v)) id.iter = i.v.toLowerCase() as 'first' | 'last'
      else throw new ExprError('After "@" goes an iteration number, first or last', i.at)
    }
    return id
  }
  const r = ternary()
  if (T[p].k !== 'end') throw new ExprError(`Unexpected "${T[p].v}"`, T[p].at)
  return r
}

export function walk(n: Node, f: (n: Node) => void): void {
  f(n)
  switch (n.t) {
    case 'un': walk(n.x, f); break
    case 'bin': walk(n.a, f); walk(n.b, f); break
    case 'in': walk(n.x, f); n.list.forEach(x => walk(x, f)); break
    case 'if': walk(n.c, f); walk(n.a, f); walk(n.b, f); break
    case 'call': n.args.forEach(x => walk(x, f)); break
  }
}
/** Names used in the expression, each combination once. */
export function refs(n: Node): Ref[] {
  const m = new Map<string, Ref>()
  walk(n, x => { if (x.t === 'id') m.set(`${x.side ?? ''}.${x.name}@${x.iter ?? ''}`, { name: x.name, ...(x.side && { side: x.side }), ...(x.iter != null && { iter: x.iter }) }) })
  return [...m.values()]
}

type Num = { k: 'n'; f: (i: number) => number }
type Str = { k: 's'; f: (i: number) => string }
type Val = Num | Str
const EPS = 1e-9

export function compile(root: Node, env: Env): Val {
  const num = (x: Node): ((i: number) => number) => {
    const v = go(x)
    if (v.k === 's') throw new ExprError(x.t === 'id' ? `"${x.name}" is text, a number is needed here` : 'Text cannot be used as a number', x.t === 'id' ? x.at : 0)
    return v.f
  }
  const lookup = (x: Extract<Node, { t: 'id' }>): Val | undefined => {
    const c = env.column(x)
    if (!c) return
    return typeof c[0] === 'string' ? { k: 's', f: i => (c as string[])[i] } : { k: 'n', f: i => (c as ArrayLike<number>)[i] }
  }
  const unknown = (x: Extract<Node, { t: 'id' }>) => { const s = env.suggest?.(x.name); return new ExprError(`Unknown key "${x.name}"${s ? `. Did you mean ${s}?` : ''}`, x.at) }
  /** In a comparison with text a bare unknown word is text: owner = FRA */
  const word = (x: Node): Val => { if (x.t !== 'id' || x.side || x.iter != null) return go(x); const v = lookup(x); return v ?? { k: 's', f: () => x.name } }
  const groups = (x: Node | undefined): ((i: number) => string | number) => (x ? go(x).f : () => 0)

  function agg(fn: string, x: Node, by: Node | undefined): Num {
    const f = num(x), g = groups(by), m = new Map<string | number, number[]>()
    for (let i = 0; i < env.n; i++) {
      const v = f(i)
      if (Number.isNaN(v)) continue
      const k = g(i), a = m.get(k)
      if (a) a.push(v); else m.set(k, [v])
    }
    const total = (a: number[]) => { let s = 0; for (const v of a) s += v; return s }
    if (fn === 'rank') {
      const pos = new Map<string | number, Map<number, number>>()
      for (const [k, a] of m) { const r = new Map<number, number>(); a.sort((p, q) => q - p).forEach((v, i) => { if (!r.has(v)) r.set(v, i + 1) }); pos.set(k, r) }
      return { k: 'n', f: i => pos.get(g(i))?.get(f(i)) ?? NaN }
    }
    const one: Record<string, (a: number[]) => number> = {
      sum: total, share: total, mean: a => total(a) / a.length, avg: a => total(a) / a.length, count: a => a.length,
      lowest: a => a.reduce((p, q) => (q < p ? q : p), Infinity), highest: a => a.reduce((p, q) => (q > p ? q : p), -Infinity),
      median: a => { const s = a.sort((p, q) => p - q), h = (s.length - 1) / 2; return (s[Math.floor(h)] + s[Math.ceil(h)]) / 2 },
      stdev: a => { const mu = total(a) / a.length; return Math.sqrt(a.reduce((p, q) => p + (q - mu) ** 2, 0) / a.length) },
    }
    const r = new Map([...m].map(([k, a]) => [k, one[fn](a)] as const))
    const none = fn === 'sum' || fn === 'count' ? 0 : NaN
    if (fn === 'share') return { k: 'n', f: i => { const t = r.get(g(i)); return t ? (100 * f(i)) / t : NaN } }
    return { k: 'n', f: i => r.get(g(i)) ?? none }
  }

  function go(n: Node): Val {
    switch (n.t) {
      case 'num': return { k: 'n', f: () => n.v }
      case 'str': return { k: 's', f: () => n.v }
      case 'id': { const v = lookup(n); if (!v) throw unknown(n); return v }
      case 'un': { const f = num(n.x); return { k: 'n', f: n.op === '-' ? i => -f(i) : i => { const v = f(i); return Number.isNaN(v) ? 1 : v ? 0 : 1 } } }
      case 'if': {
        const c = num(n.c), a = go(n.a), b = go(n.b)
        if (a.k !== b.k) throw new ExprError('Both results of if() must be of the same kind')
        return { k: a.k, f: (i: number) => (c(i) > 0 || c(i) < 0 ? a.f(i) : b.f(i)) } as Val
      }
      case 'in': {
        const x = word(n.x), l = n.list.map(word)
        if (x.k === 's') { const s = new Set(l.map(v => String(v.f(0)).toLowerCase())); return { k: 'n', f: i => +s.has(x.f(i).toLowerCase()) } }
        return { k: 'n', f: i => +l.some(v => Math.abs((v.f(i) as number) - x.f(i)) < EPS) }
      }
      case 'bin': {
        if (n.op === 'and' || n.op === 'or') { const a = num(n.a), b = num(n.b), y = (v: number) => v > 0 || v < 0; return { k: 'n', f: n.op === 'and' ? i => +(y(a(i)) && y(b(i))) : i => +(y(a(i)) || y(b(i))) } }
        if (/^(=|!=|~|!~|<|>|<=|>=)$/.test(n.op)) {
          const a = word(n.a), b = word(n.b)
          if (a.k === 's' && n.a.t === 'id' && !lookup(n.a) && (n.b.t !== 'id' || !lookup(n.b))) throw unknown(n.a)
          if (a.k === 's' || b.k === 's' || n.op.endsWith('~')) {
            const s = (v: Val, i: number) => String(v.f(i)).toLowerCase()
            if (a.k === 'n' && n.b.t === 'id' && !lookup(n.b)) throw unknown(n.b)
            switch (n.op) {
              case '=': return { k: 'n', f: i => +(s(a, i) === s(b, i)) }
              case '!=': return { k: 'n', f: i => +(s(a, i) !== s(b, i)) }
              case '~': return { k: 'n', f: i => +s(a, i).includes(s(b, i)) }
              case '!~': return { k: 'n', f: i => +!s(a, i).includes(s(b, i)) }
            }
            throw new ExprError(`"${n.op}" compares numbers, not text`)
          }
          const f = a.f, g = b.f, near = (i: number) => Math.abs(f(i) - g(i)) <= 1e-7 * Math.max(1, Math.abs(g(i)))
          switch (n.op) {
            case '=': return { k: 'n', f: i => +near(i) }
            case '!=': return { k: 'n', f: i => +!near(i) }
            case '<': return { k: 'n', f: i => +(f(i) < g(i)) }
            case '>': return { k: 'n', f: i => +(f(i) > g(i)) }
            case '<=': return { k: 'n', f: i => +(f(i) <= g(i)) }
            default: return { k: 'n', f: i => +(f(i) >= g(i)) }
          }
        }
        const a = num(n.a), b = num(n.b)
        switch (n.op) {
          case '+': return { k: 'n', f: i => a(i) + b(i) }
          case '-': return { k: 'n', f: i => a(i) - b(i) }
          case '*': return { k: 'n', f: i => a(i) * b(i) }
          case '/': return { k: 'n', f: i => { const d = b(i); return d === 0 ? NaN : a(i) / d } }
          case '%': return { k: 'n', f: i => { const d = b(i); return d === 0 ? NaN : a(i) % d } }
          default: return { k: 'n', f: i => a(i) ** b(i) }
        }
      }
      case 'call': {
        if ((AGG as readonly string[]).includes(n.fn)) return agg(n.fn, n.args[0], n.args[1])
        if (n.fn === 'if') return go({ t: 'if', c: n.args[0], a: n.args[1], b: n.args[2] })
        const a = n.args.map(num), x = a[0]
        const F: Record<string, (i: number) => number> = {
          abs: i => Math.abs(x(i)), sqrt: i => Math.sqrt(x(i)), log: i => pos(Math.log10(x(i))), ln: i => pos(Math.log(x(i))), log2: i => pos(Math.log2(x(i))),
          exp: i => Math.exp(x(i)), floor: i => Math.floor(x(i)), ceil: i => Math.ceil(x(i)), sign: i => Math.sign(x(i)),
          round: i => { const d = 10 ** (a[1]?.(i) ?? 0); return Math.round(x(i) * d) / d },
          min: i => Math.min(...a.map(f => f(i))), max: i => Math.max(...a.map(f => f(i))), clamp: i => Math.min(a[2](i), Math.max(a[1](i), x(i))),
        }
        return { k: 'n', f: F[n.fn] }
      }
    }
  }
  const pos = (v: number) => (Number.isFinite(v) ? v : NaN)
  return go(root)
}

/** Evaluates to one number per row. Not-a-number means "no value". */
export function evaluate(root: Node, env: Env): Float64Array {
  const v = compile(root, env)
  if (v.k === 's') throw new ExprError('The result is text, a number is needed')
  const out = new Float64Array(env.n)
  for (let i = 0; i < env.n; i++) out[i] = v.f(i)
  return out
}

/** Does the text look like a filter expression, or is it a plain search? */
export const isFilter = (s: string) => /[<>=~]|\bin\s*\(/.test(s)

export function tryParse(src: string): { node?: Node; error?: string } {
  if (!src.trim()) return {}
  try { return { node: parse(src) } } catch (e) { return { error: (e as Error).message } }
}

/** Closest name by edit distance, for "did you mean". */
export function closest(name: string, names: Iterable<string>): string | undefined {
  const a = name.toLowerCase()
  let best: string | undefined, d = Math.max(2, Math.floor(a.length / 3)) + 1
  for (const n of names) {
    const b = n.toLowerCase()
    if (Math.abs(a.length - b.length) >= d) continue
    let row = Array.from({ length: b.length + 1 }, (_, i) => i)
    for (let i = 1; i <= a.length; i++) {
      const next = [i]
      for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1))
      row = next
    }
    if (row[b.length] < d) { d = row[b.length]; best = n }
  }
  return best
}
