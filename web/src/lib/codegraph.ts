/** Graphs and layouts of the Code page: who feeds whom, layered diagrams, neighbours, ways. Pure functions, no drawing. */
import { type BuildMap, type Call, type Class, type Code, type Cost, type Fn, isWrite, type Key, type Link, type System, type Touch, type YearPart, type YearStep } from './code'

const once = <T>(make: (c: Code) => T) => { const m = new WeakMap<Code, T>(); return (c: Code): T => { let r = m.get(c); if (!r) m.set(c, (r = make(c))); return r } }
const by = <T>(f: (x: T) => number) => (a: T, b: T) => f(b) - f(a)
function push<K, V>(m: Map<K, V[]>, k: K, v: V) { const l = m.get(k); if (l) l.push(v); else m.set(k, [v]) }
export const isHelper = (k: Key) => k.cls?.scope === 'scratch' || k.field?.role === 'scratch'

// ---- systems
export interface Flow { from: System; to: System; /** Keys that `from` writes and `to` reads. */ keys: Key[]; /** Functions of `from` that call functions of `to`. */ calls: Call[] }
/** Flows between systems. A key that means something only inside one function carries nothing from one system to another, so helpers do not count. */
export const systemFlows = once((c): Flow[] => {
  const n = c.systems.length, m: (Flow | undefined)[] = new Array(n * n), at = (a: System, b: System) => (m[a.i * n + b.i] ??= { from: a, to: b, keys: [], calls: [] })
  for (const k of c.keys) {
    if (isHelper(k)) continue
    const w = new Set<System>(), r = new Set<System>()
    for (const t of k.touches) (isWrite(t.op) ? w : r).add(t.fn.system)
    for (const a of w) for (const b of r) if (a !== b) at(a, b).keys.push(k)
  }
  for (const f of c.fns) for (const x of f.calls) if (x.from.system !== x.to.system) at(x.from.system, x.to.system).calls.push(x)
  return m.filter(f => !!f)
})

// ---- classes
/** Which way the numbers go in a link that somebody wrote down: "A reads B" is a flow from B to A. */
export const LINK_WAY: Record<Link['kind'], 'out' | 'in' | 'whole' | 'part' | 'ref'> = { feeds: 'out', 'sums into': 'out', reads: 'in', copies: 'in', has: 'whole', 'part of': 'part', 'refers to': 'ref' }
export type Bond = 'flow' | 'part' | 'ref' | 'script'
export interface ClassEdge { id: string; from: Class; to: Class; /** flow: numbers go from -> to. part: `from` is the whole. ref: from names to. script: found in the functions only. */ bond: Bond; both: boolean; links: { of: Class; to: Class; link: Link }[]; /** Functions that read keys of `from` and write keys of `to`. */ fns: Fn[]; back: Fn[] }
/** The links of the class guide, one line per pair of classes and meaning: "A feeds B" and "B reads A" are the same line. */
export const classEdges = once((c): ClassEdge[] => {
  const m = new Map<string, ClassEdge>()
  for (const a of c.classes) for (const link of a.links) {
    const b = c.cls.get(link.to)
    if (!b || a === b) continue
    const way = LINK_WAY[link.kind] ?? 'ref', bond: Bond = way === 'out' || way === 'in' ? 'flow' : way === 'ref' ? 'ref' : 'part', [from, to] = way === 'in' || way === 'part' ? [b, a] : [a, b]
    const id = `${bond}:${from.id}:${to.id}`, other = bond === 'part' ? undefined : m.get(`${bond}:${to.id}:${from.id}`), e = m.get(id)
    if (e) e.links.push({ of: a, to: b, link })
    else if (other) { other.both = true; other.links.push({ of: a, to: b, link }) }
    else m.set(id, { id, from, to, bond, both: false, links: [{ of: a, to: b, link }], fns: [], back: [] })
  }
  return [...m.values()]
})
/** What the script says: functions that read keys of class A and write keys of class B, for every pair. Helper values carry nothing. */
export const scriptLinks = once((c): Map<string, { from: Class; to: Class; fns: Fn[] }> => {
  const m = new Map<string, { from: Class; to: Class; fns: Fn[] }>()
  for (const f of c.fns) {
    const r = new Set<Class>(), w = new Set<Class>()
    for (const t of f.touches) if (t.key.cls && !isHelper(t.key)) (isWrite(t.op) ? w : r).add(t.key.cls)
    for (const a of r) for (const b of w) if (a !== b) { const id = `${a.id}>${b.id}`, e = m.get(id); if (e) e.fns.push(f); else m.set(id, { from: a, to: b, fns: [f] }) }
  }
  return m
})
/** The links of a set of classes: those of the guide, and with `least` those of the script that at least so many functions make. */
export function edgesAmong(c: Code, on: ReadonlySet<Class>, least = 0): ClassEdge[] {
  const s = scriptLinks(c), out = classEdges(c).filter(e => on.has(e.from) && on.has(e.to)).map(e => ({ ...e, fns: s.get(`${e.from.id}>${e.to.id}`)?.fns ?? [], back: s.get(`${e.to.id}>${e.from.id}`)?.fns ?? [] }))
  if (least > 0) {
    const have = new Set(out.flatMap(e => [`${e.from.id}>${e.to.id}`, `${e.to.id}>${e.from.id}`]))
    for (const [id, l] of s) {
      if (!on.has(l.from) || !on.has(l.to) || have.has(id)) continue
      const back = s.get(`${l.to.id}>${l.from.id}`)?.fns ?? []
      if (Math.max(l.fns.length, back.length) < least || back.length > l.fns.length || (back.length === l.fns.length && l.from.i > l.to.i)) continue
      out.push({ id: `script:${id}`, from: l.from, to: l.to, bond: 'script', both: back.length >= least, links: [], fns: l.fns, back })
    }
  }
  return out
}
/** Classes within so many steps of one. */
export function around(c: Code, x: Class, steps: number): Set<Class> {
  const on = new Set([x])
  for (let s = 0, last = [x]; s < steps; s++) { const next: Class[] = []; for (const e of classEdges(c)) for (const [a, b] of [[e.from, e.to], [e.to, e.from]]) if (last.includes(a) && !on.has(b)) { on.add(b); next.push(b) } last = next }
  return on
}
export interface Lane { id: string; x: number; y: number; w: number; h: number; n: number }
export interface LaneGroup { lane: string; system: System; x: number; y: number; w: number; h: number; classes: { cls: Class; x: number; y: number }[] }
/** The overview: lanes by scope, in them the classes of one system as a stack, the stacks filled into columns. Lanes in the same row share its width. */
export function lanes(rows: { id: string; classes: Class[] }[][], width: number, o: { cw: number; ch: number; /** More height for a class whose name needs a second line. */ more?: (c: Class) => number; gap: number; head: number; title: number; pad: number }): { lanes: Lane[]; groups: LaneGroup[]; w: number; h: number } {
  const out: Lane[] = [], groups: LaneGroup[] = [], step = o.cw + o.gap, tall = (c: Class) => o.ch + 4 + (o.more?.(c) ?? 0), stack = (l: Class[]) => l.reduce((a, c) => a + tall(c), 0)
  let y = 0
  for (const row of rows) {
    const all = row.filter(l => l.classes.length), total = Math.max(all.length, Math.floor((width + o.gap - all.length * o.pad * 2) / step)), sum = all.reduce((a, l) => a + l.classes.length, 0)
    let x = 0, high = 0, left = total, rest = sum
    all.forEach((l, li) => {
      const cols = li === all.length - 1 ? left : Math.max(1, Math.min(left - (all.length - 1 - li), Math.round((l.classes.length / rest) * left)))
      left -= cols; rest -= l.classes.length
      const per = new Map<System, Class[]>(), at = new Array<number>(cols).fill(o.head)
      for (const k of l.classes) push(per, k.system, k)
      const aim = [...per.values()].reduce((a, k) => a + o.title + stack(k), 0) / cols, most = Math.max(5, Math.ceil((aim - o.title) / (o.ch + 4)) + 1)
      const parts = [...per].flatMap(([system, k]) => { const n = Math.ceil(k.length / most), size = Math.ceil(k.length / n); return Array.from({ length: n }, (_, i) => ({ system, k: k.slice(i * size, (i + 1) * size) })) })
      for (const { system, k } of parts.sort((a, b) => b.k.length - a.k.length || a.system.i - b.system.i)) {
        const c = at.indexOf(Math.min(...at)), gx = x + o.pad + c * step, gy = y + at[c], h = o.title + stack(k)
        groups.push({ lane: l.id, system, x: gx, y: gy, w: o.cw, h, classes: k.map((cls, i) => ({ cls, x: gx, y: gy + o.title + stack(k.slice(0, i)) })) })
        at[c] += h + 8
      }
      const w = li === all.length - 1 ? width - x : cols * step - o.gap + o.pad * 2
      out.push({ id: l.id, x, y, w, h: 0, n: l.classes.length })
      x += w + o.gap; high = Math.max(high, ...at)
    })
    for (const l of out.slice(out.length - all.length)) l.h = high + 2
    y += high + 2 + o.gap
  }
  return { lanes: out, groups, w: width, h: y - o.gap }
}

// ---- layered diagrams
export interface Box { id: string; w: number; h: number }
export interface Placed extends Box { x: number; y: number; rank: number }
export type Pt = [number, number]
export interface Wire { i: number; pts: Pt[] }
export interface Diagram { nodes: Map<string, Placed>; wires: Wire[]; w: number; h: number }
/** The closest positions to `want` that keep the order and the distance `gap` between neighbours (pool adjacent violators). */
export function spread(want: number[], weight: number[], gap: (i: number) => number): number[] {
  const off: number[] = [0]
  for (let i = 1; i < want.length; i++) off.push(off[i - 1] + gap(i))
  const pool: { s: number; w: number; n: number }[] = []
  want.forEach((v, i) => {
    let b = { s: (v - off[i]) * weight[i], w: weight[i], n: 1 }
    while (pool.length && pool[pool.length - 1].s / pool[pool.length - 1].w > b.s / b.w) { const a = pool.pop()!; b = { s: a.s + b.s, w: a.w + b.w, n: a.n + b.n } }
    pool.push(b)
  })
  return pool.flatMap(b => new Array<number>(b.n).fill(b.s / b.w)).map((v, i) => v + off[i])
}
/** A layered drawing from left to right (Sugiyama): edges point to the right as far as they can, long ones go through free places between the boxes. Parts without a link between them are drawn below each other. */
export function layered(boxes: Box[], edges: { from: string; to: string }[], o: { gapX?: number; gapY?: number; /** A column higher than this is split. */ tall?: number; /** Parts stand side by side up to this width. */ wide?: number } = {}): Diagram {
  const { gapX = 90, gapY = 18, tall = Infinity, wide = 0 } = o, n = boxes.length, ix = new Map(boxes.map((b, i) => [b.id, i])), E = edges.map((e, i) => ({ i, a: ix.get(e.from)!, b: ix.get(e.to)! })).filter(e => e.a != null && e.b != null && e.a !== e.b)
  const part = boxes.map((_, i) => i), root = (i: number): number => (part[i] === i ? i : (part[i] = root(part[i])))
  for (const e of E) part[root(e.a)] = root(e.b)
  const parts = new Map<number, number[]>()
  for (let i = 0; i < n; i++) push(parts, root(i), i)
  const out: Diagram = { nodes: new Map(), wires: [], w: 0, h: 0 }, drawn = [...parts.values()].filter(p => p.length > 1).sort(by(p => p.length)).map(p => one(p)), alone = [...parts.values()].filter(p => p.length === 1).map(p => boxes[p[0]])
  const width = Math.max(wide, ...drawn.map(d => d.w), 1)
  let x = 0, y = 0, high = 0
  const place = (d: Diagram) => {
    if (x && x + d.w > width) { x = 0; y += high + gapY * 2.4; high = 0 }
    for (const b of d.nodes.values()) out.nodes.set(b.id, { ...b, x: b.x + x, y: b.y + y })
    for (const w of d.wires) out.wires.push({ i: w.i, pts: w.pts.map(([a, b]) => [a + x, b + y]) })
    out.w = Math.max(out.w, x + d.w); high = Math.max(high, d.h); x += d.w + gapX * 0.8; out.h = y + high
  }
  drawn.forEach(place)
  if (alone.length && drawn.length) { x = 0; y = out.h + gapY * 2.4; high = 0 }
  for (const b of alone) { if (x && x + b.w > width) { x = 0; y += high + gapY; high = 0 } out.nodes.set(b.id, { ...b, x, y, rank: 0 }); high = Math.max(high, b.h); x += b.w + gapY; out.w = Math.max(out.w, x - gapY); out.h = y + high }
  return out

  function one(ids: number[]): Diagram {
    const mine = E.filter(e => ids.includes(e.a)), outs = new Map<number, number[]>(ids.map(i => [i, []])), ins = new Map<number, number[]>(ids.map(i => [i, []]))
    for (const e of mine) { outs.get(e.a)!.push(e.b); ins.get(e.b)!.push(e.a) }
    // an order with few edges against it (Eades, Lin, Smyth)
    const left: number[] = [], right: number[] = [], rest = new Set(ids), deg = (l: number[]) => l.reduce((s, v) => s + (rest.has(v) ? 1 : 0), 0)
    while (rest.size) {
      let hit = true
      while (hit) { hit = false; for (const v of rest) if (!deg(outs.get(v)!)) { right.unshift(v); rest.delete(v); hit = true } }
      hit = true
      while (hit) { hit = false; for (const v of rest) if (!deg(ins.get(v)!)) { left.push(v); rest.delete(v); hit = true } }
      if (rest.size) { let best = -1, bd = -Infinity; for (const v of rest) { const d = deg(outs.get(v)!) - deg(ins.get(v)!); if (d > bd) { bd = d; best = v } } left.push(best); rest.delete(best) }
    }
    const seq = [...left, ...right], pos = new Map(seq.map((v, i) => [v, i])), D = mine.map(e => (pos.get(e.a)! < pos.get(e.b)! ? { i: e.i, a: e.a, b: e.b, turn: false } : { i: e.i, a: e.b, b: e.a, turn: true }))
    const next = new Map<number, number[]>(ids.map(i => [i, []])), prev = new Map<number, number[]>(ids.map(i => [i, []]))
    for (const d of D) { next.get(d.a)!.push(d.b); prev.get(d.b)!.push(d.a) }
    const rank = new Map<number, number>()
    for (const v of seq) rank.set(v, Math.max(0, ...prev.get(v)!.map(p => rank.get(p)! + 1)))
    // pull every box to where most of its edges become short
    for (let s = 0; s < 8; s++) for (const v of s % 2 ? seq : [...seq].reverse()) {
      const p = prev.get(v)!, q = next.get(v)!, lo = p.length ? Math.max(...p.map(u => rank.get(u)! + 1)) : -Infinity, hi = q.length ? Math.min(...q.map(u => rank.get(u)! - 1)) : Infinity, r = rank.get(v)!
      rank.set(v, q.length > p.length ? (hi === Infinity ? r : hi) : q.length < p.length ? (lo === -Infinity ? r : lo) : r)
    }
    // a column that is too high becomes several: what only takes in stays near its sources, what gives out moves on
    const cols: number[][] = []
    for (const r of [...new Set(rank.values())].sort((a, b) => a - b)) {
      const l = seq.filter(v => rank.get(v) === r), sum = l.reduce((s, v) => s + boxes[v].h + gapY, 0), k = Math.min(l.length, Math.max(1, Math.ceil(sum / tall)))
      if (k === 1) { cols.push(l); continue }
      l.sort((a, b) => next.get(a)!.length - prev.get(a)!.length - (next.get(b)!.length - prev.get(b)!.length) || pos.get(a)! - pos.get(b)!)
      let c: number[] = [], h = 0
      for (const v of l) { if (c.length && h + boxes[v].h / 2 > sum / k) { cols.push(c); c = []; h = 0 } c.push(v); h += boxes[v].h + gapY }
      cols.push(c)
    }
    cols.forEach((l, r) => l.forEach(v => rank.set(v, r)))
    // nodes of the drawing: the boxes, then one small stand-in per column that a long edge crosses
    interface N { box: number; h: number; up: number[]; down: number[] }
    const N: N[] = [], L: number[][] = cols.map(() => []), of = new Map<number, number>(), chain: number[][] = []
    for (const v of seq) { of.set(v, N.length); L[rank.get(v)!].push(N.length); N.push({ box: v, h: boxes[v].h, up: [], down: [] }) }
    const bundle = new Map<string, number>()
    for (const d of D) {
      const c = [of.get(d.a)!]
      for (let r = rank.get(d.a)! + 1; r < rank.get(d.b)!; r++) { L[r].push(N.length); c.push(N.length); N.push({ box: -1, h: 4, up: [], down: [] }) }
      c.push(of.get(d.b)!)
      for (let k = 1; k < c.length; k++) { const id = `${c[k - 1]}>${c[k]}`; if (!bundle.has(id)) { bundle.set(id, 1); N[c[k - 1]].down.push(c[k]); N[c[k]].up.push(c[k - 1]) } }
      chain.push(c)
    }
    const at = new Array<number>(N.length), index = () => { for (const l of L) l.forEach((v, i) => { at[v] = i }) }
    const crossings = (a: number, b: number, side: 'up' | 'down') => { let s = 0; for (const x of N[a][side]) for (const y of N[b][side]) if (at[x] > at[y]) s++; return s }
    const total = () => { let s = 0; for (const l of L) for (let i = 0; i < l.length; i++) for (let j = i + 1; j < l.length; j++) s += crossings(l[i], l[j], 'up'); return s }
    index()
    let best = L.map(l => [...l]), low = total()
    for (let s = 0; s < 26 && low; s++) {
      const down = s % 2 === 0, side = down ? 'up' : 'down'
      for (let q = 1; q < L.length; q++) {
        const l = L[down ? q : L.length - 1 - q], w = new Map(l.map((v, i) => { const u = N[v][side]; return [v, u.length ? u.reduce((a, x) => a + at[x], 0) / u.length : i] }))
        l.sort((a, b) => w.get(a)! - w.get(b)! || at[a] - at[b]); l.forEach((v, i) => { at[v] = i })
      }
      let better = N.length < 260
      for (let g = 0; better && g < 6; g++) { better = false; for (const l of L) for (let i = 1; i < l.length; i++) { const a = l[i - 1], b = l[i]; if (crossings(a, b, 'up') + crossings(a, b, 'down') > crossings(b, a, 'up') + crossings(b, a, 'down')) { l[i - 1] = b; l[i] = a; at[b] = i - 1; at[a] = i; better = true } } }
      const t = total(); if (t < low) { low = t; best = L.map(l => [...l]) }
    }
    best.forEach((l, i) => { L[i] = l }); index()
    const Y = new Array<number>(N.length), gap = (l: number[]) => (i: number) => (N[l[i - 1]].h + N[l[i]].h) / 2 + (N[l[i]].box < 0 || N[l[i - 1]].box < 0 ? 9 : gapY)
    for (const l of L) { const s = spread(l.map(() => 0), l.map(() => 1), gap(l)); l.forEach((v, i) => { Y[v] = s[i] }) }
    for (let s = 0; s < 40; s++) for (let q = 0; q < L.length; q++) {
      const l = L[s % 2 ? L.length - 1 - q : q], end = s > 34
      const want = l.map(v => { const u = end ? [...N[v].up, ...N[v].down] : s % 2 ? N[v].down : N[v].up; if (!u.length) return Y[v]; let a = 0, w = 0; for (const x of u) { const k = N[x].box < 0 && N[v].box < 0 ? 6 : 1; a += Y[x] * k; w += k } return a / w })
      const y = spread(want, l.map(v => (N[v].box < 0 ? 0.6 : 1 + (N[v].up.length + N[v].down.length) * 0.4)), gap(l)); l.forEach((v, i) => { Y[v] = y[i] })
    }
    const top = Math.min(...N.map((v, i) => Y[i] - v.h / 2)), X: number[] = [], W = L.map(l => Math.max(...l.map(v => (N[v].box < 0 ? 0 : boxes[N[v].box].w))))
    let x = 0
    L.forEach((_, r) => { X.push(x); x += W[r] + gapX + (r + 1 < L.length ? Math.min(gapX * 0.7, L[r].reduce((s, v) => s + N[v].down.length, 0) * 2) : 0) })
    const d: Diagram = { nodes: new Map(), wires: [], w: X[X.length - 1] + W[W.length - 1], h: Math.max(...N.map((v, i) => Y[i] + v.h / 2)) - top }
    for (const v of seq) { const k = of.get(v)!, b = boxes[v], r = rank.get(v)!; d.nodes.set(b.id, { ...b, rank: r, x: X[r] + (W[r] - b.w) / 2, y: Y[k] - top - b.h / 2 }) }
    // where the edges leave and enter a box: in the order of their other ends, so they do not cross at the box
    const ends = (side: 0 | 1) => { const m = new Map<number, { c: number; y: number }[]>(); chain.forEach((c, i) => push(m, side ? c[c.length - 1] : c[0], { c: i, y: Y[side ? c[c.length - 2] : c[1]] })); const p = new Map<number, number>(); for (const [v, l] of m) { l.sort((a, b) => a.y - b.y || a.c - b.c); const s = Math.min(16, (N[v].h - 18) / Math.max(1, l.length)); l.forEach((e, i) => p.set(e.c, Y[v] - top + (i - (l.length - 1) / 2) * s)) } return p }
    const start = ends(0), stop = ends(1)
    chain.forEach((c, i) => {
      const a = d.nodes.get(boxes[N[c[0]].box].id)!, b = d.nodes.get(boxes[N[c[c.length - 1]].box].id)!, pts: Pt[] = [[a.x + a.w, start.get(i)!]]
      for (let k = 1; k < c.length - 1; k++) { const r = a.rank + k; pts.push([X[r], Y[c[k]] - top], [X[r] + W[r], Y[c[k]] - top]) }
      pts.push([b.x, stop.get(i)!])
      d.wires.push({ i: D[i].i, pts: D[i].turn ? pts.reverse() : pts })
    })
    return d
  }
}
/** A smooth line through points that lie to the right (or all to the left) of each other. */
export function smooth(p: Pt[]): string {
  const f = (v: number) => v.toFixed(1)
  let d = `M${f(p[0][0])} ${f(p[0][1])}`
  for (let i = 1; i < p.length; i++) { const [a, b] = p[i - 1], [x, y] = p[i], m = (x - a) / 2; d += Math.abs(y - b) < 0.6 ? `L${f(x)} ${f(y)}` : `C${f(a + m)} ${f(b)} ${f(x - m)} ${f(y)} ${f(x)} ${f(y)}` }
  return d
}

// ---- areas
export interface Rect { x: number; y: number; w: number; h: number }

// ---- neighbours
export type Tone = 'write' | 'read' | 'call'
export type Thing = Key | Fn | Class | System
export interface NRow { id: string; x: Thing; /** What happens, short: the operations or a number. */ note: string; /** Where: country, province. */ at?: string; w: number; /** ids of rows one column further in that it belongs to. */ to: string[] }
export interface NGroup { id: string; head: Class | System | null; rows: NRow[]; w: number }
export interface NBlock { id: string; col: -2 | -1 | 1 | 2; tone: Tone; title: string; /** Where all of it happens, if that is the same for all. */ at: string; n: number; groups: NGroup[] }
export const idOf = (x: Thing) => ('touches' in x && 'code' in x ? `k${x.i}` : 'kind' in x ? `f${x.i}` : 'fields' in x ? `c${x.i}` : `s${x.i}`)
const OPS: Record<string, string> = { '=': '=', '+': '+', '-': '\u2212', '*': '×', '/': '÷' }
/** "= + ×": what one function does with one key. Empty for reading. */
export const opNote = (ts: Touch[]): string => { const on = new Set(ts.map(t => t.op)); return Object.keys(OPS).filter(o => on.has(o as Touch['op'])).map(o => OPS[o]).join(' ') }
const scopeNote = (ts: Touch[]): string => [...new Set(ts.map(t => t.scope))].filter(s => s !== '?').sort().map(s => (s === 'c' ? 'country' : 'province')).join(', ')
function grouped(rows: NRow[], head: (r: NRow) => Class | System | null, id: string): NGroup[] {
  const m = new Map<Class | System | null, NRow[]>()
  for (const r of rows) push(m, head(r), r)
  return [...m].map(([h, l]) => ({ id: `${id}/${h ? idOf(h) : 'none'}`, head: h, rows: l.sort((a, b) => b.w - a.w || ('name' in a.x && 'name' in b.x ? (a.x.name < b.x.name ? -1 : 1) : 0)), w: l.reduce((s, r) => s + r.w, 0) })).sort((a, b) => b.rows.length - a.rows.length || b.w - a.w)
}
/** The neighbourhood of one key, function or class as columns: what goes in on the left, what comes out on the right, with the second step outside. */
export function neighbours(x: Key | Fn | Class): NBlock[] {
  const out: NBlock[] = [], add = (id: string, col: NBlock['col'], tone: Tone, title: string, rows: NRow[], head: (r: NRow) => Class | System | null) => {
    if (!rows.length) return
    const all = new Set(rows.map(r => r.at).filter(Boolean)), at = all.size === 1 ? [...all][0]! : ''
    out.push({ id, col, tone, title, at, n: rows.length, groups: grouped(at ? rows.map(r => ({ ...r, at: '' })) : rows, head, id) })
  }
  const sysOf = (r: NRow) => ('system' in r.x ? r.x.system : null), clsOf = (r: NRow) => (r.x as Key).cls
  if ('kind' in x) {
    const keys = (write: boolean, id: string) => { const m = new Map<Key, Touch[]>(); for (const t of x.touches) if (isWrite(t.op) === write) push(m, t.key, t); return [...m].map(([k, ts]): NRow => ({ id: `${id}/${idOf(k)}`, x: k, note: write ? opNote(ts) : '', at: scopeNote(ts), w: ts.reduce((s, t) => s + t.places, 0), to: [] })) }
    const reads = keys(false, 'r'), writes = keys(true, 'w')
    add('r', -1, 'read', 'Reads', reads, clsOf)
    add('in', -1, 'call', 'Called by', x.callers.map(l => ({ id: `in/${idOf(l.from)}`, x: l.from, note: l.places > 1 ? `${l.places} places` : '', w: l.places, to: [] })), sysOf)
    add('w', 1, 'write', 'Writes', writes, clsOf)
    add('out', 1, 'call', 'Calls', x.calls.map(l => ({ id: `out/${idOf(l.to)}`, x: l.to, note: l.places > 1 ? `${l.places} places` : '', w: l.places, to: [] })), sysOf)
    // the step behind: other functions that write what it reads, or read what it writes. Helper keys would only lead to strangers that use the same helper
    const far = (rows: NRow[], write: boolean, id: string) => { const m = new Map<Fn, string[]>(); for (const r of rows) if (!isHelper(r.x as Key)) for (const f of new Set((r.x as Key).touches.filter(t => isWrite(t.op) === write && t.fn !== x).map(t => t.fn))) push(m, f, r.id); return [...m].map(([f, to]): NRow => ({ id: `${id}/${idOf(f)}`, x: f, note: `${to.length} ${to.length === 1 ? 'key' : 'keys'}`, w: to.length, to })) }
    add('from', -2, 'write', 'Written by', far(reads, true, 'from'), sysOf)
    add('for', 2, 'read', 'Read by', far(writes, false, 'for'), sysOf)
    return out
  }
  const mine = 'fields' in x ? new Set(x.keys) : new Set([x]), touches = 'fields' in x ? x.keys.flatMap(k => k.touches) : x.touches
  const fns = (write: boolean, id: string) => { const m = new Map<Fn, Touch[]>(); for (const t of touches) if (isWrite(t.op) === write) push(m, t.fn, t); return [...m].map(([f, ts]): NRow => { const n = new Set(ts.map(t => t.key)).size; return { id: `${id}/${idOf(f)}`, x: f, note: 'fields' in x ? `${n} ${n === 1 ? 'key' : 'keys'}` : write ? opNote(ts) : '', at: scopeNote(ts), w: 'fields' in x ? n : ts.reduce((s, t) => s + t.places, 0), to: [] } }) }
  const writers = fns(true, 'wb'), readers = fns(false, 'rb')
  add('wb', -1, 'write', 'Written by', writers, sysOf); add('rb', 1, 'read', 'Read by', readers, sysOf)
  const far = (rows: NRow[], write: boolean, id: string) => { const m = new Map<Class, { to: Set<string>; keys: Set<Key> }>(); for (const r of rows) for (const t of (r.x as Fn).touches) { const k = t.key; if (isWrite(t.op) !== write || !k.cls || isHelper(k) || mine.has(k) || k.cls === x) continue; let e = m.get(k.cls); if (!e) m.set(k.cls, (e = { to: new Set(), keys: new Set() })); e.to.add(r.id); e.keys.add(k) } return [...m].map(([k, e]): NRow => ({ id: `${id}/${idOf(k)}`, x: k, note: `${e.keys.size} ${e.keys.size === 1 ? 'key' : 'keys'}`, w: e.to.size * 1000 + e.keys.size, to: [...e.to] })) }
  add('src', -2, 'read', 'These functions read', far(writers, false, 'src'), () => null)
  add('dst', 2, 'write', 'These functions write', far(readers, true, 'dst'), () => null)
  return out
}
/** Shows as much of the groups as fits into `room` px and folds the rest. Every shown group has at least one row; groups that do not fit at all are left out. open: groups that somebody unfolded. */
export function fold(groups: NGroup[], room: number, open: ReadonlySet<string>, o: { row: (r: NRow) => number; head: number; more: number }): { shown: { g: NGroup; show: number }[]; groups: number; rows: number } {
  const out: { g: NGroup; show: number }[] = [], head = (g: NGroup) => (g.head ? o.head : 0), all = (g: NGroup) => g.rows.reduce((a, r) => a + o.row(r), 0)
  let left = room
  for (const g of groups) {
    const whole = open.has(g.id), need = head(g) + (whole ? all(g) : o.row(g.rows[0]) + (g.rows.length > 1 ? Math.min(o.more, all(g) - o.row(g.rows[0])) : 0))
    if (!whole && left < need && out.length) break
    out.push({ g, show: whole ? g.rows.length : 1 }); left -= need
  }
  // one row more for every group in turn, as long as there is room
  for (let hit = true; hit;) { hit = false; for (const e of out) { if (e.show >= e.g.rows.length) continue; const next = o.row(e.g.rows[e.show]), cost = e.show + 1 === e.g.rows.length ? next - o.more : next; if (cost <= left) { e.show++; left -= cost; hit = true } } }
  return { shown: out, groups: groups.length - out.length, rows: groups.slice(out.length).reduce((a, g) => a + g.rows.length, 0) }
}
/** Shares a height between blocks: who needs less than its part gives the rest to the others. */
export function share(need: number[], room: number): number[] {
  const out = need.map(() => 0), wait = new Set(need.keys())
  while (wait.size) { const part = room / wait.size, small = [...wait].filter(i => need[i] <= part); if (!small.length) { for (const i of wait) out[i] = part; break } for (const i of small) { out[i] = need[i]; room -= need[i]; wait.delete(i) } }
  return out
}

// ---- ways
export interface Way { /** Things by distance from the start. */ steps: (Key | Fn)[][]; edges: { a: string; b: string; tone: Tone }[]; length: number; /** More things on ways of the same length than are listed. */ more: number }
/** What follows from a thing: a function calls functions and writes keys, a key is read by functions. */
const after = (x: Key | Fn): [Key | Fn, Tone][] => {
  const m = new Map<Key | Fn, Tone>()
  if ('kind' in x) { for (const l of x.calls) m.set(l.to, 'call'); for (const t of x.touches) if (isWrite(t.op) && !isHelper(t.key)) m.set(t.key, 'write') } else for (const t of x.touches) if (!isWrite(t.op)) m.set(t.fn, 'read')
  return [...m]
}
/** The shortest ways from a to b, all of the same length together. null: there is none within `most` steps. */
export function way(a: Key | Fn, b: Key | Fn, most = 12, perStep = 7): Way | null {
  const dist = new Map<Key | Fn, number>([[a, 0]]), before = new Map<Key | Fn, [Key | Fn, Tone][]>()
  let edge: (Key | Fn)[] = [a]
  for (let d = 1; edge.length && d <= most && !dist.has(b); d++) {
    const next: (Key | Fn)[] = []
    for (const x of edge) for (const [y, t] of after(x)) { const e = dist.get(y); if (e == null) { dist.set(y, d); next.push(y) } if (e == null || e === d) push(before, y, [x, t]) }
    edge = next
  }
  const length = dist.get(b)
  if (length == null || a === b) return null
  const steps: (Key | Fn)[][] = Array.from({ length: length + 1 }, () => []), edges: Way['edges'] = [], links = (x: Key | Fn) => ('kind' in x ? x.callers.length + x.calls.length : x.touches.length)
  steps[length] = [b]
  let more = 0
  for (let d = length; d > 0; d--) {
    const l = new Set<Key | Fn>()
    for (const y of steps[d]) for (const [x] of before.get(y) ?? []) l.add(x)
    const s = [...l].sort((p, q) => links(p) - links(q) || p.i - q.i); more += Math.max(0, s.length - perStep); steps[d - 1] = d === 1 ? [a] : s.slice(0, perStep)
    for (const y of steps[d]) for (const [x, tone] of before.get(y) ?? []) if (steps[d - 1].includes(x)) edges.push({ a: idOf(x), b: idOf(y), tone })
  }
  return { steps, edges, length, more }
}

/** The box beside another one in the direction of an arrow key: the nearest, where a step to the side counts more. null: there is none. */
export function beside<T extends Rect>(l: readonly T[], from: T, key: string): T | null {
  const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[key]
  if (!d) return null
  const x = from.x + from.w / 2, y = from.y + from.h / 2
  let best: T | null = null, low = Infinity
  for (const c of l) {
    const dx = c.x + c.w / 2 - x, dy = c.y + c.h / 2 - y, along = dx * d[0] + dy * d[1], off = Math.abs(dx * d[1]) + Math.abs(dy * d[0]), edge = d[0] ? (d[0] > 0 ? c.x - from.x - from.w : from.x - c.x - c.w) : d[1] > 0 ? c.y - from.y - from.h : from.y - c.y - c.h
    if (c === from || along <= 0 || edge < -1) continue
    const s = along + off * 2.2
    if (s < low) { low = s; best = c }
  }
  return best
}

// ---- the year
const MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december']
/** The months (0 to 11) that a text like "every month", "2 January" or "March to May" names. Empty: it says none. */
export function monthsIn(s: string): number[] {
  const t = s.toLowerCase(), hit: { m: number; at: number; end: number }[] = []
  if (/\b(every|each) month\b|\bmonthly\b/.test(t)) return MONTHS.map((_, i) => i)
  for (const x of t.matchAll(/\b([a-z]{3,9})\b/g)) { const m = MONTHS.findIndex(n => n === x[1] || (n.slice(0, 3) === x[1] && x[1] !== 'may')); if (m >= 0) hit.push({ m, at: x.index, end: x.index + x[0].length }) }
  const out = new Set(hit.map(h => h.m))
  for (let i = 1; i < hit.length; i++) if (/^\s*(to|until|through|[-\u2013])\s*(the\s+)?(\d+\.?\s*)?$/.test(t.slice(hit[i - 1].end, hit[i].at))) for (let m = hit[i - 1].m; m !== hit[i].m; m = (m + 1) % 12) out.add(m)
  return [...out].sort((a, b) => a - b)
}
const SHORT = MONTHS.map(m => m[0].toUpperCase() + m.slice(1, 3))
/** The month a part belongs to, or null: every month, or outside of the calendar. */
export function monthOf(p: YearPart): number | null { const m = MONTHS.findIndex(x => p.id.slice(0, 3).toLowerCase() === x.slice(0, 3)); if (m >= 0) return m; const l = monthsIn(`${p.name} ${p.when}`); return l.length === 1 ? l[0] : null }
export const monthly = (p: YearPart) => /\bevery month\b/i.test(`${p.name} ${p.when}`)
/** "+1" in January is the 2nd of January. Elsewhere it counts the days after the start. */
export function dayOf(p: YearPart, day: string | undefined): string {
  const n = day?.match(/^\+(\d+)$/), m = monthOf(p)
  if (!day || !n) return day ?? ''
  if (m != null) return `${1 + +n[1]} ${SHORT[m]}`
  return +n[1] === 0 ? (monthly(p) ? '1st' : 'at once') : monthly(p) ? `${1 + +n[1]}${['', 'st', 'nd', 'rd'][1 + +n[1]] ?? 'th'}` : `+${n[1]} ${n[1] === '1' ? 'day' : 'days'}`
}
export interface YearSpan { id: string; name: string; title: string; month: boolean; parts: YearPart[] }
/** The parts of the year in the order of a calendar: the start, the months, what comes every month, what comes less often, what waits for something. */
export function yearSpans(year: YearPart[]): YearSpan[] {
  const out: YearSpan[] = [], left = new Set(year), take = (id: string, name: string, month: boolean, f: (p: YearPart) => boolean) => { const parts = [...left].filter(f); for (const p of parts) left.delete(p); if (parts.length || month) out.push({ id, name, title: parts.map(p => `${p.name}: ${p.when}`).join('\n'), month, parts }) }
  const outside = (p: YearPart) => !monthly(p) && monthOf(p) == null
  take('start', 'Start', false, p => outside(p) && /\bstart\b/i.test(p.name))
  SHORT.forEach((s, m) => take(s.toLowerCase(), s, true, p => !monthly(p) && monthOf(p) === m))
  take('month', 'Every month', false, monthly); take('rarer', 'Rarer', false, p => /\bevery\b.*\byears?\b/i.test(p.name)); take('events', 'On events', false, () => true)
  return out
}
/** ms in a year that some steps take together. sure: all of it was measured. What has only a time per run does not count. */
export function yearly(l: StepRef[]): { ms: number; sure: boolean } {
  let v = 0, sure = true
  for (const { cost: c } of l) { const t = c?.per === 'run' ? 0 : c?.total ?? c?.own ?? 0; v += t; if (t && c!.how !== 'measured') sure = false }
  return { ms: v, sure }
}
export interface Reached { fns: Set<Fn>; writes: Map<Class, Set<Key>>; reads: Map<Class, Set<Key>> }
const reached = once((_: Code) => new Map<Fn, Reached>())
/** Everything an event runs, through all calls, and the classes it writes and reads. It does not go on into the events in `stop`: they are steps of their own. */
export function reach(c: Code, f: Fn, stop?: ReadonlySet<Fn>): Reached {
  const m = reached(c)
  let r = m.get(f)
  if (r) return r
  r = { fns: new Set([f]), writes: new Map(), reads: new Map() }
  const todo = [f]
  while (todo.length) {
    const x = todo.pop()!
    for (const l of x.calls) if (!r.fns.has(l.to) && !stop?.has(l.to)) { r.fns.add(l.to); todo.push(l.to) }
    for (const t of x.touches) { if (!t.key.cls || isHelper(t.key)) continue; const s = isWrite(t.op) ? r.writes : r.reads, k = s.get(t.key.cls); if (k) k.add(t.key); else s.set(t.key.cls, new Set([t.key])) }
  }
  m.set(f, r)
  return r
}
export interface StepRef { part: YearPart; step: YearStep; fn: Fn | null; n: number; /** What the step takes in this part of the year. */ cost: Cost | null }
/** Runs of a step in this part and in the whole year. An event that stands in several parts shares its time among them. */
const ONCE = new Set(['start', 'sim', 'events'])
function partOf(part: YearPart, all: YearPart[]): number {
  const months = all.filter(p => !ONCE.has(p.id)), single = months.filter(p => !monthly(p)).length, of = (p: YearPart) => (monthly(p) ? Math.max(1, 12 - single) : 1)
  return of(part) / Math.max(1, months.reduce((a, p) => a + of(p), 0))
}
function stepCost(c: Cost | null | undefined, part: YearPart, all: YearPart[]): Cost | null {
  if (!c || all.length < 2 || c.per === 'run' || c.total == null) return c ?? null
  if (ONCE.has(part.id)) return c.n ? { ...c, total: c.total / c.n, own: (c.own ?? 0) / c.n, per: 'run' } : c
  const s = partOf(part, all)
  return { ...c, total: c.total * s, own: c.own == null ? c.own : c.own * s, n: c.n == null ? c.n : c.n * s }
}
export const yearSteps = once((c): StepRef[] => {
  const at = new Map<string, YearPart[]>()
  for (const p of c.year) for (const s of p.steps) at.set(s.event, [...(at.get(s.event) ?? []), p])
  return c.year.flatMap(part => part.steps.map((step, n) => { const fn = c.fn.get(step.event)?.find(f => f.kind === 'event') ?? c.fn.get(step.event)?.[0] ?? null; return { part, step, n, fn, cost: stepCost(fn?.cost, part, at.get(step.event)!) } }))
})
export const stepEvents = once((c): ReadonlySet<Fn> => new Set(yearSteps(c).map(s => s.fn).filter(f => !!f)))
/** How a step gets to what is selected: the functions from the event to the one that does it, and what that one does. */
export interface Hit { how: 'runs' | 'writes' | 'reads'; via: Fn[]; /** The way leads through an event that chance or a player starts: it happens to single countries, not to all. */ single: boolean }
const story = (f: Fn) => f.kind === 'event' && (!f.cost || f.cost.per === 'run')
/** For every step of the year: does it run the function, or write or read the key (or any key of the class)? */
export function whenRuns(c: Code, x: Key | Fn | Class): Map<StepRef, Hit[]> {
  const stop = stepEvents(c), out = new Map<StepRef, Hit[]>(), aims = (how: Hit['how']): Set<Fn> => ('kind' in x ? new Set(how === 'runs' ? [x] : []) : new Set(('fields' in x ? x.keys : [x]).flatMap(k => k.touches).filter(t => (how === 'writes') === isWrite(t.op) && how !== 'runs').map(t => t.fn)))
  // first the ways that happen every time, then those that need a single event
  for (const how of ['runs', 'writes', 'reads'] as const) for (const single of [false, true]) {
    const to = new Map<Fn, Fn | null>([...aims(how)].map(f => [f, null]))
    for (const f of to.keys()) if (!stop.has(f) && (single || !story(f))) for (const l of f.callers) if (!to.has(l.from)) to.set(l.from, f)
    if (to.size) for (const s of yearSteps(c)) if (s.fn && to.has(s.fn) && !(single && out.get(s)?.some(h => h.how === how))) { const via: Fn[] = []; for (let f: Fn | null | undefined = s.fn; f; f = to.get(f)) via.push(f); const l = out.get(s); if (l) l.push({ how, via, single }); else out.set(s, [{ how, via, single }]) }
  }
  return out
}

// ---- finding
export interface Found { x: Key | Fn | Class; r: number }
const indexed = once(c => [...c.keys.filter(k => k.touches.length || k.label), ...c.fns, ...c.classes].map(x => { const code = 'fields' in x ? x.id : x.name, say = 'label' in x ? x.label : 'title' in x ? x.title : x.name; return { x: x as Key | Fn | Class, a: code.toLowerCase(), b: say.toLowerCase(), n: 'touches' in x ? x.touches.length + ('callers' in x ? x.callers.length : 0) : 999 } }))
/** The first so many keys, functions and classes that fit what was typed, by script name or by words. */
export function find(c: Code, q: string, n = 12, want: (x: Key | Fn | Class) => boolean = () => true): Found[] {
  const s = q.trim().toLowerCase(), w = s.split(/\s+/).filter(Boolean)
  if (!s) return []
  const out: (Found & { n: number })[] = []
  for (const e of indexed(c)) {
    let r = 9
    if (e.a === s || e.b === s) r = 0
    else if (e.a.startsWith(s)) r = 1
    else if (e.b.startsWith(s)) r = 2
    else if (w.every(x => e.a.includes(x) || e.b.includes(x))) r = w.every(x => (` ${e.b}`).includes(` ${x}`)) ? 3 : 4
    if (r < 9 && want(e.x)) out.push({ x: e.x, r, n: e.n })
  }
  return out.sort((a, b) => a.r - b.r || b.n - a.n || a.x.name.length - b.x.name.length).slice(0, n)
}

// ---- the build
const DO = ['set', 'change', 'subtract', 'multiply', 'divide']
/** What a family of generated definitions makes for one key: `<op>_key_value_<key>` gives set_key_value_SF_Wealth and four more. Second number formats exist only for keys that have them. */
export function madeFor(pattern: string, key: Pick<Key, 'name' | 'code' | 'format'>): string[] {
  if (!/<key>|<code>|<Key name>/.test(pattern)) return []
  const more = key.format.split(/\s+/).slice(1).map(f => ({ plus: f.startsWith('+'), n: f.replace(/^[+-]/, '').split(':') })).filter(f => f.n.length > 1), out: string[] = []
  for (const p of /^<code>:/.test(pattern) || pattern.includes(' : ') ? [pattern] : pattern.split(/,\s*/)) {
    const digits = p.includes('<digits>'), second = digits && p.includes('<decimals>'), sizes = !second ? [null] : more.filter(f => f.plus === p.startsWith('GVP') && (f.n.length > 2) === p.includes('<width>'))
    for (const f of sizes) for (const op of p.includes('<op>') ? DO : ['']) {
      const t = p.replace('<op>', op).replace('<digits>', f?.n[0] ?? '<digits>').replace('<decimals>', f?.n[1] ?? '<decimals>').replace('<width>', f?.n[2] ?? '<width>').replace('<key>', key.name).replace('<code>', key.code).replace('<Key name>', key.name.replace(/_/g, ' '))
      if (!t.includes('<')) out.push(t)
    }
  }
  return out
}
/** The example of a family with another key in the place of its own one. */
export const exampleFor = (example: string, key: Pick<Key, 'name' | 'code'>) => example.replace(/(?<![A-Za-z])SF_(Total|Wealth)\b/g, key.name).replace(/\baa[qj]\b/g, key.code)
export interface ScriptGraph { boxes: { id: string; kind: 'file' | 'script'; label: string; col: number }[]; edges: { from: string; to: string }[] }
/** A script with its files, and the scripts right before and after it. Files that stand for whole folders link nobody. */
export function scriptGraph(b: BuildMap, id: string): ScriptGraph {
  const s = b.scripts.find(x => x.id === id), boxes: ScriptGraph['boxes'] = [], edges: ScriptGraph['edges'] = [], have = new Set<string>(), wide = (f: string) => f.includes('*') || f.endsWith('/') || f.startsWith('all ')
  if (!s) return { boxes, edges }
  const box = (k: 'file' | 'script', name: string, label: string, col: number) => { const id = `${k}:${name}${k === 'file' ? `:${Math.sign(col)}` : ''}`; if (!have.has(id)) { have.add(id); boxes.push({ id, kind: k, label, col }) } return id }, me = box('script', s.id, s.file, 0)
  for (const f of s.reads) { const x = box('file', f, f, -1); edges.push({ from: x, to: me }); if (!wide(f)) for (const o of b.scripts) if (o !== s && o.state !== 'stale' && o.group !== 'old' && o.writes.includes(f)) edges.push({ from: box('script', o.id, o.file, -2), to: x }) }
  for (const f of s.writes) { const x = box('file', f, f, 1); edges.push({ from: me, to: x }); if (!wide(f)) for (const o of b.scripts) if (o !== s && o.group !== 'old' && o.reads.includes(f) && !have.has(`script:${o.id}`)) edges.push({ from: x, to: box('script', o.id, o.file, 2) }) }
  return { boxes, edges }
}
