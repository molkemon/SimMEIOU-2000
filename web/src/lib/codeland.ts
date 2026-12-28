/** The map of the code: a fixed place for every part of the mod, in it for every file and class, in them for every function and key. One unit is the distance between two neighbours. Pure functions, no drawing. */
import { type Class, type Code, type File, type Fn, isWrite, type Key, type System } from './code'
import type { Tone } from './codegraph'

export type Mark = Fn | Key
/** A file or a class: a round field with its functions or keys in rows, in the order of the script. */
export interface Plot { i: number; of: File | Class; isle: Isle; x: number; y: number; r: number; /** Number of its first mark; the others follow. */ from: number; n: number }
export interface Isle { i: number; system: System; x: number; y: number; r: number; /** The coast above its middle: there its name stands. */ top: number; plots: Plot[]; n: number }
export interface Land { isles: Isle[]; plots: Plot[]; marks: Mark[]; x: Float32Array; y: Float32Array; plotOf: Uint16Array; /** Mark by the number of the key or function. -1: not on the map. */ keyAt: Int32Array; fnAt: Int32Array; /** The world reaches from -w/2 to w/2. */ w: number; h: number }

/** What a mark is, in the order in which they lie in a field. */
export const MARKS = ['Keys', 'Effects', 'Triggers', 'Events', 'Decisions', 'Interface', 'Texts', 'Buildings, reforms and others'] as const
const KIND: Record<string, number> = { effect: 1, trigger: 2, event: 3, on_action: 3, disaster: 3, decision: 4, interface: 5, text: 6 }
export const isKey = (x: Mark): x is Key => !('kind' in x)
export const kindAt = (x: Mark) => (isKey(x) ? 0 : KIND[x.kind] ?? 7)

// ---- a field: places in rows, every second one moved by half a step
const H = Math.sqrt(3) / 2, RIM = 0.82, at2 = (row: number, col: number) => row * 4096 + col
interface Cells { x: number[]; y: number[]; row: number[]; r: number; cx: number; cy: number; at: Map<number, number> }
const cellsOf = new Map<number, Cells>()
/** The n places closest to a middle, from left to right and from top to bottom. One more function changes one place. */
export function cells(n: number): Cells {
  let best = cellsOf.get(n)
  if (best) return best
  const m = Math.ceil(Math.sqrt(n) * 0.62) + 2
  for (const [cx, cy] of [[0, 0], [0.5, 0], [0.5, H / 3]]) {
    const l: { row: number; col: number; x: number; y: number; d: number }[] = []
    for (let row = -m; row <= m; row++) for (let col = -m; col <= m; col++) { const x = col + (row & 1 ? 0.5 : 0) - cx, y = row * H - cy; l.push({ row, col, x, y, d: Math.round((x * x + y * y) * 1e4) }) }
    const on = l.sort((a, b) => a.d - b.d || a.row - b.row || a.col - b.col).slice(0, n).sort((a, b) => a.row - b.row || a.col - b.col), r = Math.sqrt(Math.max(...on.map(p => p.d)) / 1e4)
    if (!best || r < best.r - 0.01) best = { x: on.map(p => p.x), y: on.map(p => p.y), row: on.map(p => p.row), r, cx, cy, at: new Map(on.map((p, i) => [at2(p.row, p.col), i])) }
  }
  cellsOf.set(n, best!)
  return best!
}
/** The radius of a field. In steps, so that a function more or less mostly leaves everything around it where it is. */
export const plotR = (n: number) => Math.ceil((cells(n).r + RIM) / 0.3) * 0.3

// ---- places
/** The coast runs this far around the fields. */
export const COAST = 1.7
/** Always the same number from 0 to 1 for the same name. */
export function dice(s: string): number { let h = 2166136261; for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619); h = Math.imul(h ^ (h >>> 15), 2246822507); h = Math.imul(h ^ (h >>> 13), 3266489909); return ((h ^ (h >>> 16)) >>> 0) / 4294967296 }
/** The fields of a part: classes in the middle, files around them. Every one has a wish that follows from its name and gets the free place closest to it: first the classes, then the files, the big ones before the small ones. So a change in one of them moves only some smaller ones beside it. */
function pack(l: { id: string; core: boolean; x: number; y: number; r: number }[]): void {
  const GAP = 0.4, sum = (f: (p: (typeof l)[number]) => boolean) => l.reduce((a, p) => a + (f(p) ? (p.r + GAP / 2) ** 2 : 0), 0) * 1.22, core = sum(p => p.core), R = Math.sqrt(sum(() => true)), put: typeof l = []
  const free = (x: number, y: number, r: number) => { for (const p of put) { const dx = p.x - x, dy = p.y - y, d = p.r + r + GAP; if (dx * dx + dy * dy < d * d) return false } return true }
  const size = (r: number) => Math.floor(Math.log(r) * 3.2)
  for (const p of [...l].sort((a, b) => Number(b.core) - Number(a.core) || size(b.r) - size(a.r) || dice(a.id) - dice(b.id))) {
    const a = dice(p.id) * Math.PI * 2, u = dice(`${p.id}~`), d = Math.min(R - p.r, Math.sqrt(p.core ? u * core * 0.6 : core + u * (R * R - core))), hx = Math.cos(a) * d, hy = Math.sin(a) * d
    // rings around the wish; on the first ring with room the place closest to the middle of the part
    let best = Infinity
    for (let q = 0; best === Infinity; q += 0.4) {
      const n = Math.max(1, Math.ceil(q * 9))
      for (let i = 0; i < n; i++) { const t = a + (i / n) * Math.PI * 2, x = hx + Math.cos(t) * q, y = hy + Math.sin(t) * q, m = Math.hypot(x, y) + (Math.hypot(x, y) + p.r > R ? 1e3 : 0); if (m < best && free(x, y, p.r)) { best = m; p.x = x; p.y = y } }
      if (best > 1e3 && q < R / 2) best = Infinity
    }
    // and from there it falls to the middle until it touches another one
    for (let step = 1.6; step > 0.05; step /= 2) for (let n = 0; n < 60; n++) { const d = Math.hypot(p.x, p.y), f = d > step ? 1 - step / d : 0; if (!free(p.x * f, p.y * f, p.r)) break; p.x *= f; p.y *= f; if (!f) break }
    put.push(p)
  }
  // the middle of the smallest circle around all, near enough
  let x = 0, y = 0
  for (let s = 0; s < 400; s++) { let far = l[0], top = -1; for (const p of l) { const d = Math.hypot(p.x - x, p.y - y) + p.r; if (d > top) { top = d; far = p } } const k = 0.5 / (s + 2); x += (far.x - x) * k; y += (far.y - y) * k }
  for (const p of l) { p.x -= x; p.y -= y }
}
/** Where the parts lie. Chosen once, so that those that give each other the most lie side by side; people learn it like a real map. A part that is not in it goes to the edge. */
export const HOME: Record<string, [number, number]> = {
  people: [34, -41], land: [174, -98], plague: [-183, -26], production: [183, 49], property: [107, 98], trade: [198, -43], ce: [130, -113], taxes: [79, -97], estates: [-48, -55], unrest: [-213, 2], religion: [-194, -88],
  culture: [-123, -96], military: [137, -65], court: [-90, 102], diplomacy: [-131, -18], ai: [-91, 38], api: [18, -101], display: [5, 62], tick: [147, -15], helpers: [94, -4], story: [-170, 73],
}
/** Between two parts, and above a part for its name. */
const SEA = 8, NAME = 7

const lands = new WeakMap<Code, Land>()
export function landOf(c: Code): Land {
  let land = lands.get(c)
  if (land) return land
  const plots: Plot[] = [], isles: Isle[] = []
  for (const system of c.systems) {
    const files = new Map<File, Fn[]>(), keys = system.classes.filter(k => k.keys.length)
    for (const f of system.fns) { const l = files.get(f.file); if (l) l.push(f); else files.set(f.file, [f]) }
    if (!files.size && !keys.length) continue
    const isle: Isle = { i: isles.length, system, x: 0, y: 0, r: 0, top: 0, plots: [], n: 0 }
    const all = [...keys.map(of => ({ of: of as File | Class, id: `c:${of.id}`, core: true, n: of.keys.length })), ...[...files].map(([of, l]) => ({ of: of as File | Class, id: of.path, core: false, n: l.length }))].sort((a, b) => (a.id < b.id ? -1 : 1)).map(p => ({ ...p, x: 0, y: 0, r: plotR(p.n) }))
    pack(all)
    for (const p of all) { const plot: Plot = { i: plots.length, of: p.of, isle, x: p.x, y: p.y, r: p.r, from: 0, n: p.n }; plots.push(plot); isle.plots.push(plot); isle.n += p.n; isle.r = Math.max(isle.r, Math.hypot(p.x, p.y) + p.r); if (Math.abs(p.x) < p.r + 9) isle.top = Math.min(isle.top, p.y - p.r - COAST) }
    isles.push(isle)
  }
  // the parts at their homes; who has grown pushes the others a little
  const known = isles.filter(s => HOME[s.system.id]), edge = Math.max(0, ...known.map(s => Math.hypot(...HOME[s.system.id])))
  let far = 0
  isles.forEach((s, i) => { const h = HOME[s.system.id], a = i * 2.399963, d = known.length ? edge : Math.sqrt(i) * 1.2 * Math.max(...isles.map(q => q.r)); [s.x, s.y] = h ?? [Math.cos(a) * d * 1.3, Math.sin(a) * d * 0.8] })
  for (let k = 0; k < 600; k++) {
    let hit = false
    for (const a of isles) for (const b of isles) {
      if (a.i >= b.i) continue
      const dx = b.x - a.x || 0.01, dy = b.y - a.y || 0.01, d = Math.hypot(dx, dy), need = a.r + b.r + SEA + NAME * (Math.abs(dy) / d)
      if (d >= need - 0.01) continue
      const f = (need - d) / d, m = b.r / (a.r + b.r); hit = true
      a.x -= dx * f * m; a.y -= dy * f * m; b.x += dx * f * (1 - m); b.y += dy * f * (1 - m)
    }
    if (!hit) break
  }
  const x0 = Math.min(...isles.map(s => s.x - s.r)), x1 = Math.max(...isles.map(s => s.x + s.r)), y0 = Math.min(...isles.map(s => s.y + s.top)) - NAME, y1 = Math.max(...isles.map(s => s.y + s.r)), total = isles.reduce((a, s) => a + s.n, 0)
  for (const s of isles) { s.x -= (x0 + x1) / 2; s.y -= (y0 + y1) / 2; s.top += s.y }
  land = { isles, plots, marks: new Array(total), x: new Float32Array(total), y: new Float32Array(total), plotOf: new Uint16Array(total), keyAt: new Int32Array(c.keys.length).fill(-1), fnAt: new Int32Array(c.fns.length).fill(-1), w: isles.length ? x1 - x0 + SEA : 1, h: isles.length ? y1 - y0 + SEA : 1 }
  for (const p of plots) {
    p.x += p.isle.x; p.y += p.isle.y; p.from = far
    const g = cells(p.n), l: Mark[] = 'keys' in p.of ? p.of.keys : p.isle.system.fns.filter(f => f.file === p.of).sort((a, b) => kindAt(a) - kindAt(b) || a.line - b.line || a.i - b.i)
    l.forEach((m, i) => { land!.marks[far] = m; land!.x[far] = p.x + g.x[i]; land!.y[far] = p.y + g.y[i]; land!.plotOf[far] = p.i; (isKey(m) ? land!.keyAt : land!.fnAt)[m.i] = far++ })
  }
  lands.set(c, land)
  return land
}

/** The mark whose place a point of the world lies on. -1: none. */
export function markAt(land: Land, x: number, y: number): number {
  const p = plotAt(land, x, y)
  if (!p) return -1
  const g = cells(p.n), dx = x - p.x, dy = y - p.y, row0 = Math.round((dy + g.cy) / H)
  let best = -1, low = 0.34
  for (let row = row0 - 1; row <= row0 + 1; row++) { const i = g.at.get(at2(row, Math.round(dx + g.cx - (row & 1 ? 0.5 : 0)))); if (i == null) continue; const d = (g.x[i] - dx) ** 2 + (g.y[i] - dy) ** 2; if (d < low) { low = d; best = p.from + i } }
  return best
}
export const isleAt = (land: Land, x: number, y: number): Isle | null => land.isles.find(s => Math.hypot(s.x - x, s.y - y) < s.r + COAST) ?? null
export function plotAt(land: Land, x: number, y: number): Plot | null { const s = isleAt(land, x, y); return s?.plots.find(p => Math.hypot(p.x - x, p.y - y) < p.r) ?? null }
/** Where a key, a function, a file or a class lies. */
export function placeOf(land: Land, x: Mark | File | Class): { x: number; y: number; r: number; mark: number; plot: Plot } | null {
  if ('touches' in x) { const m = (isKey(x) ? land.keyAt : land.fnAt)[x.i] ?? -1; return m < 0 || land.marks[m] !== x ? null : { x: land.x[m], y: land.y[m], r: 0.5, mark: m, plot: land.plots[land.plotOf[m]] } }
  const l = land.plots.filter(p => p.of === x).sort((a, b) => b.n - a.n), p = l[0]
  return p ? { x: p.x, y: p.y, r: p.r, mark: -1, plot: p } : null
}

// ---- what hangs together
/** A line from the thing that is looked at to a mark. out: something goes from the thing to the mark (it calls it, it writes it, it is read by it). */
export interface Tie { at: number; tone: Tone; out: boolean; /** Places in the script, or keys, or functions. */ n: number }
export function tiesOf(land: Land, x: Mark | File | Class): Tie[] {
  const m = new Map<string, Tie>(), own = new Set<number>(), add = (at: number, tone: Tone, out: boolean, n: number) => { if (at < 0 || own.has(at)) return; const id = `${at}${tone}${out}`, t = m.get(id); if (t) t.n += n; else m.set(id, { at, tone, out, n }) }
  const fn = (f: Fn) => { for (const c of f.calls) add(land.fnAt[c.to.i], 'call', true, c.places); for (const c of f.callers) add(land.fnAt[c.from.i], 'call', false, c.places); for (const t of f.touches) add(land.keyAt[t.key.i], isWrite(t.op) ? 'write' : 'read', isWrite(t.op), t.places) }
  const key = (k: Key) => { for (const t of k.touches) add(land.fnAt[t.fn.i], isWrite(t.op) ? 'write' : 'read', !isWrite(t.op), t.places) }
  if ('touches' in x) { own.add((isKey(x) ? land.keyAt : land.fnAt)[x.i]); if (isKey(x)) key(x); else fn(x) } else if ('keys' in x) x.keys.forEach(key)
  else { for (const f of x.fns) own.add(land.fnAt[f.i]); x.fns.forEach(fn) }
  return [...m.values()]
}
export interface Bundle<T> { to: T; tone: Tone; out: boolean; /** Marks at the other end. */ n: number }
/** Lines to the same part or field, in the same direction, become one. Its colour is that of most of them. The strongest come first. */
export function bundles<T extends Isle | Plot>(ties: Tie[], end: (mark: number) => T): Bundle<T>[] {
  const m = new Map<T, Map<string, { tone: Tone; out: boolean; on: Set<number> }>>()
  for (const t of ties) { const to = end(t.at); let e = m.get(to); if (!e) m.set(to, (e = new Map())); const id = `${t.tone}${t.out}`, b = e.get(id); if (b) b.on.add(t.at); else e.set(id, { tone: t.tone, out: t.out, on: new Set([t.at]) }) }
  const out: Bundle<T>[] = []
  for (const [to, e] of m) for (const way of [true, false]) { const l = [...e.values()].filter(b => b.out === way).sort((a, b) => b.on.size - a.on.size); if (l.length) out.push({ to, tone: l[0].tone, out: way, n: new Set(l.flatMap(b => [...b.on])).size }) }
  return out.sort((a, b) => b.n - a.n)
}

// ---- ways over the sea
const ashore = (s: Isle, x: number, y: number, more: number) => s.plots.some(p => Math.hypot(p.x - x, p.y - y) < p.r + COAST + more)
/** A way from a point (or a part) to a part, around all parts it does not belong to. It ends at the coast. */
export function seaWay(land: Land, from: Isle | { x: number; y: number; isle: Isle }, to: Isle): number[] {
  const a = 'plots' in from ? from : from.isle, l = Math.hypot(to.x - from.x, to.y - from.y) || 1, N = Math.max(12, Math.min(44, Math.round(l / 7))), x: number[] = [], y: number[] = [], side = a.i < to.i ? 1 : -1
  // names are in the way too
  const rocks = [...land.isles.flatMap(s => { const w = Math.min(15, s.system.name.length * 0.9); return [-w, 0, w].map(d => ({ x: s.x + d, y: s.top - 4, r: 5 })) }), ...land.isles.filter(s => s !== a && s !== to).map(s => ({ x: s.x, y: s.y, r: s.r + COAST + 1.6 }))].filter(c => c.x + c.r > Math.min(from.x, to.x) - 70 && c.x - c.r < Math.max(from.x, to.x) + 70 && c.y + c.r > Math.min(from.y, to.y) - 70 && c.y - c.r < Math.max(from.y, to.y) + 70)
  for (let i = 0; i <= N; i++) { const t = i / N, b = Math.sin(t * Math.PI) * Math.min(6, l * 0.05) * side; x.push(from.x + (to.x - from.x) * t - ((to.y - from.y) / l) * b); y.push(from.y + (to.y - from.y) * t + ((to.x - from.x) / l) * b) }
  for (let s = 0; s < 64; s++) {
    for (let i = 1; i < N; i++) { x[i] += ((x[i - 1] + x[i + 1]) / 2 - x[i]) * 0.7; y[i] += ((y[i - 1] + y[i + 1]) / 2 - y[i]) * 0.7 }
    const less = s > 55 ? 1.2 : 0
    for (const c of rocks) { const r = c.r - less; for (let i = 1; i < N; i++) { const dx = x[i] - c.x, dy = y[i] - c.y; if (Math.abs(dx) >= r || Math.abs(dy) >= r) continue; const d = Math.hypot(dx, dy) || 0.01; if (d < r) { x[i] += dx * (r / d - 1); y[i] += dy * (r / d - 1) } } }
  }
  // finer points, then only what lies between the coasts
  const px: number[] = [], py: number[] = []
  for (let i = 0; i < N; i++) for (let q = 0; q < 4; q++) { const t = q / 4; px.push(x[i] + (x[i + 1] - x[i]) * t); py.push(y[i] + (y[i + 1] - y[i]) * t) }
  let i0 = 0, i1 = px.length - 1
  if ('plots' in from) while (i0 < i1 && ashore(a, px[i0], py[i0], 0.8)) i0++
  while (i1 > i0 && ashore(to, px[i1], py[i1], 1.1)) i1--
  const out: number[] = []
  for (let i = i0; i <= i1; i++) out.push(px[i], py[i])
  return out
}

// ---- names
/** Radius of a mark in pixels, when neighbours are k pixels apart. */
export const markR = (k: number) => Math.min((0.46 - 0.09 * Math.min(1, Math.max(0, (k - 5) / 9))) * k, 5 + 0.1 * k)
export const ROW = 15
export interface Name { lines: string[]; w: number; /** It is shown from this distance of neighbours on. */ from: number }
const WRAP = 98, K0 = 40, K1 = 400
/** A name in short lines. Script names break after _ and ., and inside a word only where it is too long and a capital follows. */
export function breakName(s: string, width: (s: string) => number, room = WRAP): string[] {
  const once = (room: number) => { const out: string[] = []; let line = ''; for (const p of parts) { if (line && width((line + p).trimEnd()) > room) { out.push(line.trimEnd()); line = p } else line += p } return [...out, line.trimEnd()] }, parts = s.split(/(?<=[\s_.\-/:])/).flatMap(p => (width(p) > room ? p.split(/(?<=[a-z\d])(?=[A-Z])/) : [p]))
  let best = once(room)
  // lines of nearly the same length: as narrow as the number of lines allows
  if (best.length > 1) for (let q = 0.88; q > 0.4; q -= 0.12) { const l = once(room * q); if (l.length > best.length) break; best = l }
  return best
}
const weight = (x: Mark) => x.touches.length + (isKey(x) ? 0 : x.callers.length * 2 + x.calls.length)
/** From where on the name of every mark of a field is shown: names stand between two rows, never on a mark, on another name or outside of the field. The most used ones come first, and none goes away again when one comes closer. */
export function namesOf(land: Land, p: Plot, width: (s: string) => number): Name[] {
  const g = cells(p.n), out: Name[] = [], order = Array.from({ length: p.n }, (_, i) => i).sort((a, b) => weight(land.marks[p.from + b]) - weight(land.marks[p.from + a]) || a - b), rows = new Map<number, number[]>()
  for (const i of order) {
    const m = land.marks[p.from + i], lines = breakName((isKey(m) && m.label) || m.name, width), w = Math.max(...lines.map(width)), h = lines.length * ROW, row = rows.get(g.row[i]) ?? []
    // room between this row and the next one
    let k = K0
    while (k < K1 && H * k - 2 * markR(k) - 5 < h) k++
    for (const j of row) { const c = ((w + out[j].w) / 2 + 9) / Math.abs(g.x[i] - g.x[j]); if (c > out[j].from) k = Math.max(k, c) }
    while (k < K1 && Math.hypot(Math.abs(g.x[i]) * k + w / 2, Math.max(Math.abs(g.y[i] * k + markR(k)), Math.abs(g.y[i] * k + markR(k) + 4 + h))) > p.r * k - 2) k += 1 + k * 0.02
    out[i] = { lines, w, from: k }; row.push(i); rows.set(g.row[i], row)
  }
  return out
}

// ---- the camera
/** x, y: what lies in the middle. k: pixels between two neighbours. */
export interface Eye { x: number; y: number; k: number }
export const KMAX = 175
/** The whole world, with some room above for names of two lines. */
export const home = (land: Land, w: number, h: number): Eye => ({ x: 0, y: 0, k: Math.min(w / land.w, Math.max(h * 0.8, h - 36) / land.h) })
/** Keeps the world in sight: far out it stands in the middle, and nobody gets past its edge. */
export function hold(e: Eye, land: Land, w: number, h: number): Eye { const k0 = home(land, w, h).k, k = Math.min(KMAX, Math.max(k0, e.k)), s = 1 - k0 / k, t = Math.min(1, s * 1.8), mx = (land.w / 2) * t, my = (land.h / 2) * t; return { k, x: Math.min(mx, Math.max(-mx, e.x)), y: Math.min(my, Math.max(-my, e.y)) } }
/** The camera that shows a round place. */
export const eyeOn = (x: number, y: number, r: number, w: number, h: number, most = 130): Eye => ({ x, y, k: Math.min(most, Math.min(w, h) / (2 * r)) })
export const zoomAt = (e: Eye, k: number, px: number, py: number, w: number, h: number): Eye => ({ k, x: e.x + (px - w / 2) * (1 / e.k - 1 / k), y: e.y + (py - h / 2) * (1 / e.k - 1 / k) })
/** Short text for the address: the nearest part, the way from its middle, and how much is to be seen. It means the same place on every screen, and nearly the same one in another version. */
export function writeEye(land: Land, e: Eye, w: number, h: number): string {
  let s = land.isles[0], low = Infinity
  for (const q of land.isles) { const d = Math.hypot(q.x - e.x, q.y - e.y) - q.r; if (d < low) { low = d; s = q } }
  const span = Math.min(w, h) / e.k, f = (v: number, d: number) => String(+v.toFixed(d))
  return s ? [s.system.id, f(e.x - s.x, span < 60 ? 1 : 0), f(e.y - s.y, span < 60 ? 1 : 0), f(span, span < 20 ? 1 : 0)].join(',') : ''
}
export function readEye(land: Land, t: string, w: number, h: number): Eye | null {
  const [id, ...n] = t.split(','), s = land.isles.find(q => q.system.id === id), [x, y, span] = n.map(Number)
  return s && n.length === 3 && n.every(v => v !== '' && Number.isFinite(+v)) && span > 0 ? hold({ x: s.x + x, y: s.y + y, k: Math.min(w, h) / span }, land, w, h) : null
}
/** A flight that rises for a long way and comes down again (van Wijk and Nuij), so nothing rushes by. t from 0 to 1. */
export function flight(a: Eye, b: Eye, w: number): { ms: number; at: (t: number) => Eye } {
  const R = 1.35, w0 = w / a.k, w1 = w / b.k, dx = b.x - a.x, dy = b.y - a.y, d2 = dx * dx + dy * dy
  let S: number, at: (s: number) => [number, number]
  if (d2 < 1e-9 * w0 * w0) { S = Math.log(w1 / w0) / R; at = s => [0, w0 * Math.exp(R * s)] } else {
    const d1 = Math.sqrt(d2), b0 = (w1 * w1 - w0 * w0 + R ** 4 * d2) / (2 * w0 * R * R * d1), b1 = (w1 * w1 - w0 * w0 - R ** 4 * d2) / (2 * w1 * R * R * d1), r0 = Math.log(Math.sqrt(b0 * b0 + 1) - b0), r1 = Math.log(Math.sqrt(b1 * b1 + 1) - b1)
    S = (r1 - r0) / R
    at = s => { const c = Math.cosh(r0); return [(w0 / (R * R * d1)) * (c * Math.tanh(R * s + r0) - Math.sinh(r0)), (w0 * c) / Math.cosh(R * s + r0)] }
  }
  return { ms: Math.min(950, Math.max(240, Math.abs(S) * 330)), at: t => { if (t >= 1) return b; const [u, v] = at(t * S); return { x: a.x + dx * u, y: a.y + dy * u, k: w / v } } }
}

/** The flows that are drawn: the strongest n, and the strongest one of every part, so that no part looks as if nothing reached it. The strongest come first. */
export function strongest<T extends { from: System; to: System }>(all: T[], n: number, size: (f: T) => number): T[] {
  const l = [...all].sort((a, b) => size(b) - size(a)), have = new Set<System>(), on = new Set(l.slice(0, n))
  for (const f of l) { if (!have.has(f.from) || !have.has(f.to)) on.add(f); have.add(f.from); have.add(f.to) }
  return l.filter(f => on.has(f))
}
