import type { Class, File, System } from '../../../lib/code'
import type { Flow, Tone } from '../../../lib/codegraph'
import { breakName, type Bundle, bundles, eyeOn, type Eye, flight, hold, home, type Isle, isKey, isleAt, type Land, type Mark, markAt, markR, type Name, namesOf, placeOf, type Plot, plotAt, ROW, seaWay, type Tie, tiesOf, zoomAt } from '../../../lib/codeland'
import { type Look, Marks, plain } from './gl'
import { rgb } from './paint'
import { FONT, num } from './parts'

export type Thing = Mark | File | Class
/** What lies under the pointer: far out a part, closer a file or a class, then a single function or key. */
export type Hit = { t: 'isle'; isle: Isle } | { t: 'plot'; plot: Plot } | { t: 'mark'; mark: number } | { t: 'flow'; id: string } | { t: 'label'; go: () => void; say: string } | { t: 'world'; x: number; y: number }
export interface Stream { f: Flow; id: string; n: number }
/** What is to be drawn. chosen: open at the side. flows: all, the strongest first; drawn: those one sees while no part is chosen. */
export interface Scene { flows: Stream[]; drawn: ReadonlySet<string>; top: number; pin: System | null; flow: string; chosen: Thing | System | null; /** Marks that belong to the chosen flow. */ within: ReadonlySet<number> | null }
interface Ink { bg: string; land: string; plot: string; core: string; ink: string; ink2: string; ink3: string; line2: string; brass: string; panel: string; w: string; r: string }
interface Box { x: number; y: number; w: number; h: number }
interface Focus { x: number; y: number; r: number; own: Isle; mark: number; ties: Tie[]; isles: Bundle<Isle>[]; plots: Bundle<Plot>[]; id: Thing }

const BIG = "600 18px 'IBM Plex Sans Condensed'", HEAD = FONT.h, MID = FONT.b, SMALL = FONT.s
/** Up to here a part is one thing, as a multiple of the whole picture; and from here on a mark is one, in pixels between neighbours. */
export const FAR = 1.7, NEAR = 11
const clash = (a: Box, l: Box[], gap = 2) => l.some(b => a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap)
const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches
const v4 = (c: string, a = 1): [number, number, number, number] => { const [r, g, b] = rgb(c); return [r / 255, g / 255, b / 255, a] }
const fade = (x: number, from: number, to: number) => Math.min(1, Math.max(0, (x - from) / (to - from)))

/** Widths of single letters, so that 30,000 names are measured in a moment. */
function meter(font: string) {
  const g = document.createElement('canvas').getContext('2d')!, m = new Map<string, number>()
  g.font = font
  return (s: string) => { let w = 0; for (const c of s) { let x = m.get(c); if (x == null) m.set(c, (x = g.measureText(c).width)); w += x } return w }
}

/** The map of the code on three layers: flows, land with its marks (WebGL), names and lines. Holds the camera; knows nothing about React or the address. */
export class Drawing {
  eye: Eye = { x: 0, y: 0, k: 1 }; w = 0; h = 0
  onRest: () => void = () => {}; onMove: () => void = () => {}
  private land: Land; private marks: Marks | null = null; private under: CanvasRenderingContext2D; private over: CanvasRenderingContext2D; private mid: HTMLCanvasElement
  private ink!: Ink; private tint: Uint8Array<ArrayBuffer>; private seen: (i: number) => number = () => 255
  private scene: Scene = { flows: [], drawn: new Set(), top: 1, pin: null, flow: '', chosen: null, within: null }
  private hot: Hit | null = null; private keyed = false; private rested = false
  private goal: Eye | null = null; private fly: { at: (t: number) => Eye; t0: number; ms: number } | null = null; private vel: { x: number; y: number } | null = null
  private raf = 0; private last = 0; private busy = false; private t = 1; private lineT = 1
  private focus: Focus | null = null; private paths: { id: string; path: Path2D }[] = []; private labels: (Box & { go: () => void; say: string })[] = []; private inset: (Box & { k: number }) | null = null
  /** Numbers on lines, drawn when the names are in their places. */ private numbers: { pts: [number, number][]; n: number; colour: string }[] = []; private signs: (Box & { t: string; edge?: string })[] = []
  private names = new Map<Plot, Name[]>(); private ways = new Map<string, number[]>(); private small = meter(SMALL); private bold = meter(MID); private head = meter(HEAD); private big = meter(BIG); private dead = false; private fresh = true

  constructor(land: Land, under: HTMLCanvasElement, mid: HTMLCanvasElement, over: HTMLCanvasElement) {
    this.land = land; this.mid = mid; this.under = under.getContext('2d')!; this.over = over.getContext('2d')!; this.tint = new Uint8Array(land.marks.length * 4)
    this.marks = Marks.on(mid, land)
    // names are measured while nothing else is to do, so that nobody waits for them
    let i = 0, j = 0
    const idle = window.requestIdleCallback ?? ((f: (d: { timeRemaining: () => number }) => void) => window.setTimeout(() => f({ timeRemaining: () => 4 }), 30)), some = (d: { timeRemaining: () => number }) => { while (!this.dead && i < land.plots.length && d.timeRemaining() > 3) this.nameOf(land.plots[i++]); const l = this.scene.flows; while (!this.dead && i >= land.plots.length && j < l.length && d.timeRemaining() > 3) this.stream(l[j++]); if (!this.dead && (i < land.plots.length || j < l.length || !l.length)) idle(some) }
    idle(some)
  }
  end() { this.dead = true; cancelAnimationFrame(this.raf); this.marks?.end() }
  /** After the browser took the graphics card away and gave it back. */
  again() { this.marks = Marks.on(this.mid, this.land); this.marks?.tint(this.tint); this.marks?.sizes(this.size); this.marks?.mask(this.seen); this.draw() }
  private nameOf(p: Plot) { let n = this.names.get(p); if (!n) this.names.set(p, (n = namesOf(this.land, p, this.small))); return n }

  // ---- what is shown
  paint(css: CSSStyleDeclaration, of: (m: Mark) => string) {
    const v = (n: string) => css.getPropertyValue(n).trim()
    this.ink = { bg: v('--sea'), land: v('--land'), plot: v('--plot'), core: v('--core'), ink: v('--ink'), ink2: v('--ink2'), ink3: v('--ink3'), line2: v('--line2'), brass: v('--brass'), panel: v('--panel'), w: v('--w'), r: v('--r') }
    this.land.marks.forEach((m, i) => { const [r, g, b] = rgb(of(m)); this.tint[i * 4] = r; this.tint[i * 4 + 1] = g; this.tint[i * 4 + 2] = b; this.tint[i * 4 + 3] = 255 })
    this.marks?.tint(this.tint); this.draw()
  }
  private size: (i: number) => number = () => 1
  sizes(of: (m: Mark) => number) { this.size = i => of(this.land.marks[i]); this.marks?.sizes(this.size); this.draw() }
  show(s: Scene) {
    const same = s.chosen === this.scene.chosen && s.within === this.scene.within
    this.scene = s
    if (!same || this.fresh) {
      const x = s.chosen, f = x && !('files' in x) ? this.around(x) : null
      let see: (i: number) => number = () => 255
      if (f) { const on = new Set(f.ties.map(t => t.at)), own = f.mark < 0 ? new Set(this.land.plots.filter(p => p.of === x)) : null; see = i => (on.has(i) || i === f.mark || own?.has(this.land.plots[this.land.plotOf[i]]) ? 255 : 46) } else if (s.within) { const on = s.within; see = i => (on.has(i) ? 255 : 46) }
      this.seen = see; this.marks?.mask(see); this.t = this.fresh ? 1 : 0; this.lineT = this.fresh ? 1 : 0; this.fresh = false
    }
    this.aim(); this.wake()
  }
  private around(x: Thing): Focus | null {
    const p = placeOf(this.land, x)
    if (!p) return null
    const ties = tiesOf(this.land, x), at = (m: number) => this.land.plots[this.land.plotOf[m]]
    return { x: p.x, y: p.y, r: p.r, own: p.plot.isle, mark: p.mark, ties, isles: bundles(ties, m => at(m).isle), plots: bundles(ties, at), id: x }
  }
  /** Whose lines are drawn: what is pointed at, else what is chosen. */
  private aim() {
    const h = this.rested ? this.hot : null, c = this.scene.chosen, x: Thing | null = h?.t === 'mark' ? this.land.marks[h.mark] : h?.t === 'plot' ? h.plot.of : c && !('files' in c) ? c : null
    if (x === (this.focus?.id ?? null)) return
    this.focus = x && this.around(x); this.lineT = 0
  }
  /** by: 'key' = chosen with the keyboard, then its name is shown at once. */
  point(h: Hit | null, by: 'key' | 'pointer' = 'pointer') { this.hot = h; this.keyed = by === 'key'; if (!h || by === 'key') this.rested = !!h; else this.rested = false; this.aim(); this.wake() }
  /** The pointer has stayed there for a moment: now its lines are shown. */
  rest() { if (this.rested || !this.hot) return; this.rested = true; this.aim(); this.wake() }

  // ---- the camera
  get home() { return home(this.land, this.w, this.h) }
  /** How much closer than the whole picture. */
  get z() { return this.eye.k / this.home.k }
  get moving() { return !!(this.goal || this.fly || this.vel) }
  /** Where the camera is going, or is. */
  get aimed(): Eye { return this.fly ? this.fly.at(1) : this.goal ?? this.eye }
  resize(w: number, h: number, stay?: { x: number; y: number }) {
    if (!w || !h || (w === this.w && h === this.h)) return
    const first = !this.w, aim = this.fly || this.goal ? this.aimed : null, was = first || Math.abs((aim ?? this.eye).k / this.home.k - 1) < 0.01, x0 = this.w / 2, y0 = this.h / 2
    this.stop()
    // what stood at a place of the screen still stands there; only the whole picture is fitted again
    const e = first ? this.home : { k: this.eye.k, x: this.eye.x + (w / 2 - x0) / this.eye.k, y: this.eye.y + (h / 2 - y0) / this.eye.k }
    this.w = w; this.h = h
    if (first) this.eye = this.home
    else if (was) { this.eye = { ...e }; this.to(this.home, 260) } else { this.eye = hold(e, this.land, w, h); if (aim) this.to(aim); if (stay) this.reveal(stay) }
    this.draw()
  }
  jump(e: Eye) { this.stop(); this.eye = hold(e, this.land, this.w, this.h); this.wake(); this.onRest() }
  stop() { this.goal = this.fly = this.vel = null }
  to(e: Eye, ms?: number) {
    const b = hold(e, this.land, this.w, this.h)
    this.stop()
    if (calm()) return this.jump(b)
    const f = flight(this.eye, b, this.w); this.fly = { at: f.at, ms: ms ?? f.ms, t0: performance.now() }; this.wake()
  }
  pan(dx: number, dy: number) { this.stop(); this.eye = hold({ ...this.eye, x: this.eye.x - dx / this.eye.k, y: this.eye.y - dy / this.eye.k }, this.land, this.w, this.h); this.wake() }
  slide(dx: number, dy: number) { const g = this.aimed; this.fly = this.vel = null; this.glide({ ...g, x: g.x + dx / g.k, y: g.y + dy / g.k }) }
  private glide(e: Eye) { const g = hold(e, this.land, this.w, this.h); if (calm()) return this.jump(g); this.fly = this.vel = null; this.goal = g; this.wake() }
  /** Lets the plane glide on after a throw. Pixels per ms. */
  throw(x: number, y: number) { if (calm() || Math.hypot(x, y) < 0.15) return this.onRest(); this.vel = { x, y }; this.wake() }
  /** Closer by a factor, at a place of the screen. now: without a glide, for two fingers. */
  zoom(f: number, px = this.w / 2, py = this.h / 2, now = false) {
    const g = now ? this.eye : this.goal ?? this.eye, k = Math.min(175, Math.max(this.home.k, g.k * f)), e = zoomAt(g, k, px, py, this.w, this.h)
    if (now) { this.stop(); this.eye = hold(e, this.land, this.w, this.h); this.wake() } else this.glide(e)
  }
  /** Moves only if this place is not in sight. */
  reveal(p: { x: number; y: number }, rim = 60) {
    const e = this.aimed, x = (p.x - e.x) * e.k, y = (p.y - e.y) * e.k, mx = this.w / 2 - rim, my = this.h / 2 - rim
    if (Math.abs(x) <= mx && Math.abs(y) <= my) return
    if (Math.abs(x) > this.w * 1.5 || Math.abs(y) > this.h * 1.5) return this.to({ ...e, x: p.x, y: p.y })
    this.to({ k: e.k, x: e.x + (Math.abs(x) > mx ? (x - Math.sign(x) * mx) / e.k : 0), y: e.y + (Math.abs(y) > my ? (y - Math.sign(y) * my) / e.k : 0) }, 260)
  }
  eyeOf(p: Isle | Plot): Eye { if ('plots' in p) { const k = Math.min(this.w, this.h - 64) / (2 * p.r + 3); return { x: p.x, y: p.y - 14 / k, k: Math.min(130, k) } } return eyeOn(p.x, p.y, p.r + 0.4, this.w, this.h, 125) }
  /** One level closer, at a place of the screen. */
  into(px: number, py: number) {
    const h = this.hit(px, py), t = h?.t === 'isle' ? this.eyeOf(h.isle) : h?.t === 'plot' ? this.eyeOf(h.plot) : h?.t === 'mark' ? this.eyeOf(this.land.plots[this.land.plotOf[h.mark]]) : null
    if (t && t.k > this.eye.k * 1.25) return this.to(t)
    const k = Math.min(175, Math.max(this.eye.k * 2.6, h?.t === 'mark' ? 118 : 0)), p = h?.t === 'mark' ? { x: this.land.x[h.mark], y: this.land.y[h.mark] } : null
    this.to(p ? { x: this.eye.x + (p.x - this.eye.x) * (1 - this.eye.k / k), y: this.eye.y + (p.y - this.eye.y) * (1 - this.eye.k / k), k } : zoomAt(this.eye, k, px, py, this.w, this.h))
  }
  /** The part and the field one is in: what fills most of the picture. */
  place(): { isle: Isle | null; plot: Plot | null } {
    const { x, y, k } = this.eye, half = Math.min(this.w, this.h) / 2, isle = isleAt(this.land, x, y) ?? (this.z > 3 ? this.land.isles.reduce((a, b) => (Math.hypot(a.x - x, a.y - y) - a.r < Math.hypot(b.x - x, b.y - y) - b.r ? a : b)) : null), on = isle && (isle.r * k > half * 0.72 || this.z > 3) ? isle : null
    const plot = on && on.plots.reduce((a, b) => (Math.hypot(a.x - x, a.y - y) - a.r < Math.hypot(b.x - x, b.y - y) - b.r ? a : b))
    return { isle: on, plot: plot && Math.hypot(plot.x - x, plot.y - y) < plot.r + 1 && (plot.r * k > half * 0.72 || k > 60) ? plot : null }
  }

  // ---- finding
  toWorld(px: number, py: number): [number, number] { return [this.eye.x + (px - this.w / 2) / this.eye.k, this.eye.y + (py - this.h / 2) / this.eye.k] }
  toScreen(x: number, y: number): [number, number] { return [(x - this.eye.x) * this.eye.k + this.w / 2, (y - this.eye.y) * this.eye.k + this.h / 2] }
  get unit(): 'isle' | 'plot' | 'mark' { return this.z < FAR ? 'isle' : this.eye.k < NEAR ? 'plot' : 'mark' }
  hit(px: number, py: number): Hit | null {
    const l = this.labels.find(b => px >= b.x && px <= b.x + b.w && py >= b.y && py <= b.y + b.h), q = this.inset
    if (l) return { t: 'label', go: l.go, say: l.say }
    if (q && px >= q.x && px <= q.x + q.w && py >= q.y && py <= q.y + q.h) return { t: 'world', x: (px - q.x - q.w / 2) / q.k, y: (py - q.y - q.h / 2) / q.k }
    const [x, y] = this.toWorld(px, py), isle = isleAt(this.land, x, y)
    if (isle && this.unit === 'isle') return { t: 'isle', isle }
    if (isle && this.unit === 'mark') { const m = markAt(this.land, x, y); if (m >= 0) return { t: 'mark', mark: m } }
    const plot = isle && plotAt(this.land, x, y)
    if (plot) return { t: 'plot', plot }
    const g = this.under
    g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.lineWidth = 8
    const f = [...this.paths].reverse().find(p => g.isPointInPath(p.path, px, py) || g.isPointInStroke(p.path, px, py))
    g.restore()
    return f ? { t: 'flow', id: f.id } : null
  }
  /** Where a thing stands on the screen. */
  boxOf(h: Hit): Box | null {
    if (h.t === 'mark') { const [x, y] = this.toScreen(this.land.x[h.mark], this.land.y[h.mark]), r = Math.max(7, markR(this.eye.k) + 4), p = this.land.plots[this.land.plotOf[h.mark]], n = this.eye.k > 41 ? this.nameOf(p)[h.mark - p.from] : null; return { x: x - r, y: y - r, w: r * 2, h: r * 2 + (n && n.from <= this.eye.k ? n.lines.length * ROW + 2 : 0) } }
    if (h.t === 'plot') { const [x, y] = this.toScreen(h.plot.x, h.plot.y), r = h.plot.r * this.eye.k, x0 = Math.max(0, x - r), y0 = Math.max(0, y - r); return { x: x0, y: y0, w: Math.min(this.w, x + r) - x0, h: Math.min(this.h, y + r) - y0 } }
    return null
  }

  // ---- frames
  wake() { this.busy = true; if (!this.raf) { this.last = performance.now(); this.raf = requestAnimationFrame(this.step) } }
  draw() { this.wake() }
  private step = (now: number) => {
    this.raf = 0
    if (this.dead || !this.w || !this.ink) return
    const dt = Math.min(50, Math.max(1, now - this.last)), was = this.moving
    this.last = now; this.busy = false
    if (this.fly) { const t = Math.min(1, Math.max(0, (now - this.fly.t0) / this.fly.ms)), s = t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2; this.eye = this.fly.at(s); if (t >= 1) this.fly = null }
    else if (this.goal) {
      // the way of the middle follows from the size, so what lies under the pointer stays there
      const g = this.goal, e = this.eye, a = 1 - Math.exp(-dt / 55), k = e.k * (g.k / e.k) ** a, f = Math.abs(g.k / e.k - 1) > 1e-4 ? (1 / e.k - 1 / k) / (1 / e.k - 1 / g.k) : a
      this.eye = { k, x: e.x + (g.x - e.x) * f, y: e.y + (g.y - e.y) * f }
      if (Math.abs(g.k / k - 1) < 0.0015 && Math.hypot(g.x - this.eye.x, g.y - this.eye.y) * k < 0.4) { this.eye = g; this.goal = null }
    } else if (this.vel) { const v = this.vel, f = Math.exp(-dt / 190), was = this.eye; this.eye = hold({ ...was, x: was.x - (v.x * dt) / was.k, y: was.y - (v.y * dt) / was.k }, this.land, this.w, this.h); this.vel = Math.hypot(v.x, v.y) * f < 0.02 ? null : { x: v.x * f, y: v.y * f } }
    this.t = Math.min(1, this.t + dt / 180); this.lineT = Math.min(1, this.lineT + dt / 180)
    this.frame()
    if (was) this.onMove()
    if (this.moving || this.t < 1 || this.lineT < 1 || this.busy) { if (!this.raf) this.raf = requestAnimationFrame(this.step) }
    if (was && !this.moving) this.onRest()
  }
  private frame() {
    const { w, h, eye, ink } = this, dpr = devicePixelRatio || 1, pin = this.pinned(), rings: Look['rings'] = []
    if (this.hot?.t === 'isle' && this.hot.isle !== pin) rings.push({ isle: this.hot.isle.i, colour: v4(ink.ink2), w: 1.5 })
    if (pin && this.z < 6) rings.push({ isle: pin.i, colour: v4(ink.brass), w: 2 })
    const look: Look = { eye, w, h, dpr, t: this.t, land: v4(ink.land), plot: v4(ink.plot), core: v4(ink.core), rings }
    for (const g of [this.under, this.over]) { const c = g.canvas, W = Math.round(w * dpr), H = Math.round(h * dpr); if (c.width !== W || c.height !== H) { c.width = W; c.height = H } g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h); g.lineJoin = g.lineCap = 'round'; g.textBaseline = 'alphabetic' }
    this.streams()
    if (this.marks) this.marks.draw(look); else plain(this.mid.getContext('2d')!, this.land, look, this.tint, this.seen)
    this.top()
  }
  private pinned(): Isle | null { const c = this.scene.chosen, s = this.scene.pin ?? (c && 'files' in c ? c : null); return s ? this.land.isles.find(q => q.system === s) ?? null : null }
  private way(a: Isle | { x: number; y: number; isle: Isle }, b: Isle, id: string) { let w = this.ways.get(id); if (!w) { if (this.ways.size > 900) this.ways.clear(); this.ways.set(id, (w = seaWay(this.land, a, b))) } return w }
  private on(l: number[], back = false): [number, number][] { const out: [number, number][] = []; for (let i = 0; i < l.length; i += 2) out.push(this.toScreen(l[i], l[i + 1])); return back ? out.reverse() : out }

  private isle(s: System) { return this.land.isles.find(q => q.system === s) }
  private stream(s: Stream) { const a = this.isle(s.f.from), b = this.isle(s.f.to); return a && b ? this.way(a, b, s.id) : null }
  /** The flows between parts, below the land. */
  private streams() {
    const g = this.under, { flows, top, flow } = this.scene, hotIsle = this.rested && this.hot?.t === 'isle' ? this.hot.isle : null, cur = hotIsle ?? this.pinned(), over = this.hot?.t === 'flow' ? this.hot.id : flow, quiet = !cur && !flow, a = quiet ? 1 - fade(this.z, 2, 4.2) : 1
    this.paths = []
    if (a <= 0 || (this.focus && !cur && !flow)) return
    for (const s of [...flows].reverse()) {
      const from = this.isle(s.f.from), to = this.isle(s.f.to)
      if (!from || !to || (cur ? from !== cur && to !== cur : flow ? s.id !== flow : !this.scene.drawn.has(s.id))) continue
      const p = ribbon(this.on(this.way(from, to, s.id)), 1.4 + 13 * Math.sqrt(s.n / top), true), hot = s.id === over
      if (!p) continue
      g.globalAlpha = a * (hot ? 1 : cur ? 0.85 : 0.4 + 0.35 * Math.sqrt(s.n / top)); g.fillStyle = cur ? (from === cur ? this.ink.w : this.ink.r) : hot ? this.ink.ink2 : this.ink.ink3; g.fill(p); this.paths.push({ id: s.id, path: p })
    }
    g.globalAlpha = 1
  }
  /** Names, lines of one thing, and what is chosen. */
  private top() {
    const g = this.over, { ink, eye: { k }, w, h, land } = this, full: Box[] = [], chosen = this.scene.chosen, sel = chosen && !('files' in chosen) ? chosen : null, dim = !!sel || !!this.scene.within
    this.labels = []; this.signs = []; this.numbers = []
    this.inset = null
    if (this.z > 2.2 && w >= 520 && h >= 320) { const iw = 168, ik = (iw - 12) / land.w, ih = Math.round(land.h * ik + 12); this.inset = { x: w - iw - 12, y: h - ih - 12, w: iw, h: ih, k: ik }; full.push(this.inset) }
    const f = this.focus
    // the place of what is chosen and of its name is taken before anything else
    const at = sel && placeOf(land, sel), at2 = at && this.toScreen(at.x, at.y), ar = at ? (at.mark < 0 ? at.r * k : markR(k) + 4) : 0, inSight = !!at2 && at2[0] > -ar && at2[0] < w + ar && at2[1] > -ar && at2[1] < h + ar
    let mine: (Box & { t: string[] }) | null = null
    if (at2 && inSight) {
      const t = at!.mark < 0 ? [title(sel as File | Class)] : breakName(say(sel as Mark), this.bold, 190), tw = Math.max(...t.map(this.bold)) + 12, th = t.length * ROW + 7, low = at2[1] + ar + 6
      mine = { t, x: Math.min(w - tw - 4, Math.max(4, at2[0] - tw / 2)), y: low + th > h ? Math.max(4, at2[1] - ar - 6 - th) : low, w: tw, h: th }
      full.push(mine); if (at!.mark >= 0) full.push({ x: at2[0] - ar, y: at2[1] - ar, w: ar * 2, h: ar * 2 })
    }
    if (f) this.links(f, full, f.id === sel)
    this.overview()
    for (const b of this.signs) this.sign(b)
    // the ring around what is pointed at and around what is chosen
    const ring = (x: number, y: number, r: number, c: string, lw: number) => { const [px, py] = this.toScreen(x, y); g.strokeStyle = c; g.lineWidth = lw; g.beginPath(); g.arc(px, py, r, 0, 7); g.stroke() }, hot = this.hot
    if (hot?.t === 'mark') ring(land.x[hot.mark], land.y[hot.mark], markR(k) + 3, ink.ink, 1.5)
    if (hot?.t === 'plot') ring(hot.plot.x, hot.plot.y, hot.plot.r * k, ink.ink2, 1.5)
    const plates: Box[] = [...full], plate = (t: string[], font: string, x: number, y: number, c: string) => { const m = font === MID ? this.bold : this.small, tw = Math.max(...t.map(m)) + 12, b = { x: Math.min(w - tw - 4, Math.max(4, x - tw / 2)), y, w: tw, h: t.length * ROW + 7 }; if (clash(b, plates)) return null; plates.push(b); g.fillStyle = ink.panel; g.beginPath(); g.roundRect(b.x, b.y, b.w, b.h, 4); g.fill(); g.fillStyle = c; g.font = font; g.textAlign = 'center'; t.forEach((s, i) => g.fillText(s, b.x + tw / 2, b.y + 14.5 + i * ROW)); return b }
    if (sel) for (const p of land.plots) if (p.of === sel) ring(p.x, p.y, p.r * k, ink.brass, 2)
    if (at && at2) {
      if (at.mark >= 0) ring(at.x, at.y, ar, ink.brass, 2.5)
      if (mine) { g.fillStyle = ink.panel; g.strokeStyle = ink.brass; g.lineWidth = 1; g.beginPath(); g.roundRect(mine.x, mine.y, mine.w, mine.h, 4); g.fill(); g.stroke(); g.fillStyle = ink.ink; g.font = MID; g.textAlign = 'center'; mine.t.forEach((t, i) => g.fillText(t, mine.x + mine.w / 2, mine.y + 14.5 + i * ROW)) }
      else if (this.corner(at2[0], at2[1], title(sel!), full, plates, () => this.to({ ...this.eye, x: at.x, y: at.y }), ink.brass, 'Back to what is chosen')) this.sign(this.signs[this.signs.length - 1])
    }
    if (this.keyed && hot) { if (hot.t === 'mark') { const [x, y] = this.toScreen(land.x[hot.mark], land.y[hot.mark]); plate(breakName(say(land.marks[hot.mark]), this.bold, 190), MID, x, y + markR(k) + 7, ink.ink) } else if (hot.t === 'plot') { const [x, y] = this.toScreen(hot.plot.x, hot.plot.y); plate([title(hot.plot.of)], MID, x, Math.min(h - 30, y + hot.plot.r * k + 5), ink.ink) } }
    // the ends of the lines say their names, the strongest first
    if (f && f.id === sel) {
      if (this.unit === 'mark') { let n = 0; for (const t of [...f.ties].sort((a, b) => b.n - a.n)) { const [x, y] = this.toScreen(land.x[t.at], land.y[t.at]); if (x < 0 || y < 0 || x > w || y > h) continue; if (n++ > 60) break; const p = land.plots[land.plotOf[t.at]]; plate(this.nameOf(p)[t.at - p.from].lines, SMALL, x, y + markR(k) + 2, ink.ink) } }
      else if (this.unit === 'plot') for (const b of f.plots.slice(0, 30)) { const [x, y] = this.toScreen(b.to.x, b.to.y); if (x > 0 && y > 0 && x < w && y < h) plate([title(b.to.of)], SMALL, x, y - 11, ink.ink) }
    }
    this.namesOn(plates, dim, f && f.id === sel ? f : null)
  }
  private sign(b: Box & { t: string; edge?: string }) { const g = this.over, { ink } = this; g.globalAlpha = 1; g.fillStyle = ink.panel; g.strokeStyle = b.edge ?? ink.line2; g.lineWidth = 1; g.beginPath(); g.roundRect(b.x, b.y, b.w, b.h, 4); g.fill(); g.stroke(); g.fillStyle = ink.ink; g.font = SMALL; g.textAlign = 'center'; g.fillText(b.t, b.x + b.w / 2, b.y + 15.5) }
  private namesOn(plates: Box[], dim: boolean, f: Focus | null) {
    const g = this.over, { ink, eye: { k }, w, h, land, z } = this, near = f ? new Set(f.plots.map(b => b.to)) : null, still = !this.moving, px = (v: number) => (still ? Math.round(v) : v)
    g.textAlign = 'center'; g.lineJoin = 'round'
    const { flow } = this.scene, pin = this.pinned(), quiet = dim ? 0.45 : 1, linked = this.scene.flows.length && z < FAR && !f ? new Set(this.scene.flows.filter(s => (pin ? s.f.from === pin.system || s.f.to === pin.system : flow ? s.id === flow : this.scene.drawn.has(s.id))).flatMap(s => [s.f.from, s.f.to])) : null
    for (const p of land.plots) {
      const [x, y] = this.toScreen(p.x, p.y), r = p.r * k, sx = Math.min(w - 90, Math.max(90, x)), sy = Math.min(h - 24, Math.max(24, y)), off = Math.hypot(sx - x, sy - y)
      if (r < 13 || x + r < 0 || x - r > w || y + r < 0 || y - r > h) continue
      const inside = fade(k, 23, 28), low = fade(z, 1.45, 1.9), name = title(p.of), mine = near?.has(p) || p.of === this.scene.chosen
      if (low > 0 && p.of !== this.scene.chosen) {
        g.font = MID
        const tw = this.bold(name), x0 = x, y0 = y, r0 = r
        if (inside < 1) { // the name of a big field stays in sight as long as there is room for it
          const [x, y, r] = off && r0 - off > tw / 2 + 8 ? [sx, sy, r0 - off] : [x0, y0, r0], l = tw < r * 1.8 ? [name] : breakName(name, this.bold, r * 1.7), lw = Math.max(...l.map(this.bold)), b = { x: x - lw / 2 - 4, y: y - l.length * 8 - 1, w: lw + 8, h: l.length * 16 + 2 }; if (l.length < 3 && lw < r * 1.8 && b.h < r * 0.8 && !clash(b, plates)) { g.globalAlpha = low * (1 - inside) * (mine ? 1 : quiet); g.fillStyle = 'keys' in p.of ? ink.core : ink.plot; g.beginPath(); g.roundRect(b.x, b.y, b.w, b.h, 4); g.fill(); g.fillStyle = ink.ink; l.forEach((t, i) => g.fillText(t, px(x), px(b.y + 13.5 + i * 16))); if (inside < 0.5) plates.push(b) } }
        // closer, the name stands in the free cap above the first row
        if (inside > 0) { const lines = tw < chord(r, 22) ? [name] : breakName(name, this.bold, chord(r, 30)); const lw = Math.max(...lines.map(this.bold)); if (lines.length < 3 && lines.every((t, i) => this.bold(t) < chord(r, 22 + i * 16)) && !clash({ x: x - lw / 2, y: y - r + 8, w: lw, h: lines.length * 16 }, plates)) { g.globalAlpha = inside * (mine ? 1 : quiet); g.fillStyle = ink.ink2; lines.forEach((t, i) => g.fillText(t, px(x), px(y - r + 21 + i * 16))) } }
      }
      if (k < 41) continue
      const l = this.nameOf(p), top = markR(k)
      g.font = SMALL; g.fillStyle = ink.ink
      for (let i = 0; i < p.n; i++) {
        const n = l[i], from = n.from
        if (from > k) continue
        const [mx, my] = this.toScreen(land.x[p.from + i], land.y[p.from + i])
        if (mx + n.w / 2 < 0 || mx - n.w / 2 > w || my + 70 < 0 || my - 20 > h) continue
        if (plates.length && clash({ x: mx - n.w / 2, y: my + top + 3, w: n.w, h: n.lines.length * ROW }, plates, 0)) continue
        g.globalAlpha = (still ? 1 : Math.min(1, 0.6 + (k - from) / 6)) * (dim && this.seen(p.from + i) < 255 ? 0.4 : 1)
        n.lines.forEach((t, j) => g.fillText(t, px(mx), px(my + top + 14 + j * ROW)))
      }
    }
    for (const s of land.isles) {
      const x = this.toScreen(s.x, s.y)[0], r = s.r * k, font = z > 2.6 ? BIG : r > 46 ? HEAD : MID, m = font === BIG ? this.big : font === HEAD ? this.head : this.bold, high = font === BIG ? 21 : 17
      const coast = this.toScreen(0, s.top)[1]
      if (x + r < -80 || x - r > w + 80 || coast - 50 > h || coast < -4) continue
      // where two names would touch, one gets narrower or steps aside
      let put: { lines: string[]; tw: number; cx: number; y0: number } | null = null
      for (const [room, step] of [[Math.max(96, r * 1.9), 0], [84, 0], [84, 12], [84, -12], [96, 24], [96, -24]]) { const lines = breakName(s.system.name, m, room), tw = Math.max(...lines.map(m)), mid = r * 2 > tw ? x : Math.min(w - tw / 2 - 4, Math.max(tw / 2 + 4, x)), cx = mid + step, y0 = coast - 5 - lines.length * high; if (lines.length < 3 && y0 > -2 && !clash({ x: cx - tw / 2, y: y0, w: tw, h: lines.length * high }, plates, 0)) { put = { lines, tw, cx, y0 }; break } }
      if (!put) continue
      const { lines, tw, cx, y0 } = put
      plates.push({ x: cx - tw / 2, y: y0, w: tw, h: lines.length * high + 2 })
      const near = f ? s === f.own || f.isles.some(b => b.to === s) : true
      g.font = font; g.globalAlpha = near ? 1 : 0.55; g.lineWidth = 5; g.strokeStyle = ink.bg; g.fillStyle = s === pin ? ink.brass : !near || (linked && !linked.has(s.system)) ? ink.ink2 : ink.ink
      lines.forEach((t, i) => { g.strokeText(t, px(cx), px(y0 + high - 3 + i * high)) }); lines.forEach((t, i) => { g.fillText(t, px(cx), px(y0 + high - 3 + i * high)) })
    }
    g.globalAlpha = 1
    if (pin && z < 6) for (const q of this.scene.flows) { const l = (q.f.from === pin.system || q.f.to === pin.system) && this.ways.get(q.id); if (l) this.numbers.push({ pts: this.on(l), n: q.n, colour: q.f.from === pin.system ? ink.w : ink.r }) }
    this.counts(plates)
  }
  /** How many keys, calls or functions a line stands for. */
  private counts(plates: Box[]) {
    const g = this.over
    g.font = MID; g.textAlign = 'center'
    for (const { pts, n, colour } of this.numbers.sort((a, b) => b.n - a.n)) {
      const t = num(n), tw = this.bold(t) + 8
      for (const q of [0.5, 0.38, 0.62, 0.26, 0.74, 0.86]) { const [x, y] = pts[Math.floor((pts.length - 1) * q)], b = { x: x - tw / 2, y: y - 9, w: tw, h: 18 }; if (clash(b, plates, 1) || x < tw || y < 9 || x > this.w - tw || y > this.h - 9) continue; plates.push(b); g.fillStyle = this.ink.bg; g.beginPath(); g.roundRect(b.x, b.y, b.w, b.h, 3); g.fill(); g.fillStyle = colour; g.fillText(t, x, y + 5); break }
    }
  }
  private colour(t: Tone) { return t === 'write' ? this.ink.w : t === 'read' ? this.ink.r : this.ink.ink2 }
  /** The lines of one thing: to whole parts far out, to files and classes closer, then to every single mark. What lies outside of the picture is named at its edge. */
  private links(f: Focus, full: Box[], chosen: boolean) {
    const g = this.over, { w, h, land, unit } = this, [x, y] = this.toScreen(f.x, f.y), r = f.mark < 0 ? f.r * this.eye.k : markR(this.eye.k) + 4, a = this.lineT
    const inside = (px: number, py: number) => px > -8 && py > -8 && px < w + 8 && py < h + 8
    if (unit === 'isle') {
      const top = Math.max(1, ...f.isles.map(b => b.n))
      for (const b of f.plots) if (b.to.isle === f.own) { const [bx, by] = this.toScreen(b.to.x, b.to.y); this.thread([[x, y, r, bx, by, b.to.r * this.eye.k]], b.tone, b.out, 1.2, a * 0.8) }
      for (const b of [...f.isles].reverse()) if (b.to !== f.own) { const pts = trim(this.on(this.way({ x: f.x, y: f.y, isle: f.own }, b.to, `${f.x},${f.y}>${b.to.i}`), !b.out), b.out ? r : 0, b.out ? 0 : r + 3), p = ribbon(pts, 1.3 + 7 * Math.sqrt(b.n / top), true); if (p) { if (chosen) this.numbers.push({ pts, n: b.n, colour: this.colour(b.tone) }); g.globalAlpha = a * 0.9; g.fillStyle = this.colour(b.tone); g.fill(p) } }
      g.globalAlpha = 1
      return
    }
    const away = new Map<Isle, { n: number; x: number; y: number; far: number; at: [number, number][]; tones: Set<string>; tone: Tone; out: boolean }>(), lines = new Map<string, { tone: Tone; out: boolean; l: number[][] }>(), seen = inside(x, y)
    const put = (tone: Tone, out: boolean, l: number[]) => { const id = `${tone}${out}`, e = lines.get(id); if (e) e.l.push(l); else lines.set(id, { tone, out, l: [l] }) }, leave = (s: Isle, wx: number, wy: number, tone: Tone, out: boolean, n: number) => { let e = away.get(s); if (!e) away.set(s, (e = { n: 0, x: 0, y: 0, far: 0, at: [], tones: new Set(), tone, out })); e.n += n; e.at.push([wx, wy]); e.tones.add(`${tone}${out}`) }
    if (unit === 'plot') for (const b of f.plots) { const [bx, by] = this.toScreen(b.to.x, b.to.y); if (inside(bx, by)) put(b.tone, b.out, [x, y, r, bx, by, b.to.r * this.eye.k]); else leave(b.to.isle, b.to.x, b.to.y, b.tone, b.out, b.n) }
    else for (const t of f.ties) { const tx = land.x[t.at], ty = land.y[t.at], [bx, by] = this.toScreen(tx, ty); if (inside(bx, by)) put(t.tone, t.out, [x, y, r, bx, by, markR(this.eye.k) + 2]); else leave(land.plots[land.plotOf[t.at]].isle, tx, ty, t.tone, t.out, 1) }
    for (const e of lines.values()) this.thread(e.l, e.tone, e.out, unit === 'plot' ? 1.5 : 1.3, a * (0.9 - 0.45 * fade(e.l.length, 25, 120)))
    if (!seen || !chosen) return
    for (const [s, e] of [...away].sort((p, q) => q[1].n - p[1].n).slice(0, 12)) {
      const mx = e.at.reduce((v, p) => v + p[0], 0) / e.at.length, my = e.at.reduce((v, p) => v + p[1], 0) / e.at.length, far = Math.max(...e.at.map(p => Math.hypot(p[0] - mx, p[1] - my))), [ax, ay] = this.toScreen(mx, my), one = e.tones.size === 1
      const b = this.corner(ax, ay, `${s.system.name} ${num(e.n)}`, full, full, () => this.to(eyeOn(mx, my, Math.max(3, far + 2), this.w, this.h, 60)), undefined, `${num(e.n)} of what it is connected with lies in ${s.system.name}. Click to go there`, [x, y])
      if (b) this.thread([[x, y, r, b.x + b.w / 2, b.y + b.h / 2, Math.min(b.w, b.h) / 2 + 6]], one ? e.tone : 'call', one ? e.out : true, 1.5, a * 0.9, !one)
    }
  }
  /** A small sign at the edge of the picture that points to something outside. */
  private corner(ax: number, ay: number, t: string, full: Box[], plates: Box[], go: () => void, edge: string | undefined, sayIt: string, from: [number, number] = [this.w / 2, this.h / 2]): Box | null {
    const { w, h } = this, tw = this.small(t) + 14, th = 22, [x, y] = from, dx = ax - x, dy = ay - y, mx = tw / 2 + 6, my = th / 2 + 6
    const s = Math.min(1, dx > 0 ? (w - mx - x) / dx : dx < 0 ? (mx - x) / dx : 9, dy > 0 ? (h - my - y) / dy : dy < 0 ? (my - y) / dy : 9), cx = Math.min(w - mx, Math.max(mx, x + dx * s)), cy = Math.min(h - my, Math.max(my, y + dy * s)), side = cx <= mx + 1 || cx >= w - mx - 1
    for (let i = 0; i < 13; i++) {
      const o = Math.ceil(i / 2) * (i % 2 ? 1 : -1), b = { x: cx - tw / 2 + (side ? 0 : o * 40), y: cy - th / 2 + (side ? o * (th + 4) : 0), w: tw, h: th }
      if (b.x < 2 || b.y < 2 || b.x + tw > w - 2 || b.y + th > h - 2 || clash(b, plates, 3)) continue
      if (plates !== full) plates.push(b)
      full.push(b); this.labels.push({ ...b, go, say: sayIt }); this.signs.push({ ...b, t, edge })
      return b
    }
    return null
  }
  /** Thin lines with an arrow in their middle: [from x, y, radius, to x, y, radius], seen from the thing. out: the arrow points away from it. */
  private thread(l: number[][], tone: Tone, out: boolean, width: number, alpha: number, bare = false) {
    const g = this.over, line = new Path2D(), tip = new Path2D(), nth = Math.ceil(l.length / 30)
    let i = 0
    for (const [x0, y0, r0, x1, y1, r1] of l) {
      const dx = x1 - x0, dy = y1 - y0, d = Math.hypot(dx, dy)
      if (d < r0 + r1 + 4) continue
      const b = Math.min(46, d * 0.13), cx = (x0 + x1) / 2 - (dy / d) * b, cy = (y0 + y1) / 2 + (dx / d) * b, u = Math.hypot(cx - x0, cy - y0), v = Math.hypot(cx - x1, cy - y1), ax = x0 + ((cx - x0) / u) * r0, ay = y0 + ((cy - y0) / u) * r0, bx = x1 + ((cx - x1) / v) * r1, by = y1 + ((cy - y1) / v) * r1
      line.moveTo(ax, ay); line.quadraticCurveTo(cx, cy, bx, by)
      // of many lines side by side only some carry an arrow
      if (bare || d - r0 - r1 < 16 || i++ % nth) continue
      const t = 0.58, px = ax * (1 - t) ** 2 + cx * 2 * t * (1 - t) + bx * t * t, py = ay * (1 - t) ** 2 + cy * 2 * t * (1 - t) + by * t * t, tx = 2 * (1 - t) * (cx - ax) + 2 * t * (bx - cx), ty = 2 * (1 - t) * (cy - ay) + 2 * t * (by - cy), q = Math.hypot(tx, ty) || 1, s = (out ? 1 : -1) / q, ux = tx * s, uy = ty * s, z = 3.4 + width
      tip.moveTo(px + ux * z, py + uy * z); tip.lineTo(px - ux * z * 0.7 - uy * z * 0.75, py - uy * z * 0.7 + ux * z * 0.75); tip.lineTo(px - ux * z * 0.7 + uy * z * 0.75, py - uy * z * 0.7 - ux * z * 0.75); tip.closePath()
    }
    g.globalAlpha = alpha; g.strokeStyle = g.fillStyle = this.colour(tone); g.lineWidth = width; g.stroke(line); g.fill(tip); g.globalAlpha = 1
  }
  /** The whole mod in the corner, with a frame around what is to be seen. Only when one is so close that one could lose the way. */
  private overview() {
    if (!this.inset) return
    const a = fade(this.z, 2.2, 3)
    const g = this.over, { land, ink, eye } = this, { x, y, w, h, k } = this.inset, cx = x + w / 2, cy = y + h / 2
    g.globalAlpha = a; g.fillStyle = ink.panel; g.strokeStyle = ink.line2; g.lineWidth = 1; g.beginPath(); g.roundRect(x, y, w, h, 4); g.fill(); g.stroke(); g.fillStyle = ink.line2; g.beginPath()
    for (const s of land.isles) { g.moveTo(cx + s.x * k + s.r * k, cy + s.y * k); g.arc(cx + s.x * k, cy + s.y * k, s.r * k, 0, 7) }
    g.fill(); g.strokeStyle = ink.ink; g.lineWidth = 1.5
    const fw = Math.max(5, Math.min(w - 4, (this.w / eye.k) * k)), fh = Math.max(5, Math.min(h - 4, (this.h / eye.k) * k)); g.strokeRect(Math.max(x + 2, Math.min(x + w - 2 - fw, cx + eye.x * k - fw / 2)), Math.max(y + 2, Math.min(y + h - 2 - fh, cy + eye.y * k - fh / 2)), fw, fh); g.globalAlpha = 1
  }
}

export const say = (m: Mark) => (isKey(m) && m.label) || m.name
export const title = (x: Thing) => ('touches' in x ? say(x) : 'path' in x ? x.path.split('/').pop()!.replace(/\.txt$/, '') : x.name)
/** How wide a disc is so far below its top. */
const chord = (r: number, down: number) => (down < r ? 2 * Math.sqrt(2 * r * down - down * down) : 2 * r) - 14
/** A way without its first and last pixels. */
function trim(p: [number, number][], from: number, to: number): [number, number][] {
  const cut = (l: [number, number][], n: number) => { let i = 0; while (n && i < l.length - 2 && Math.hypot(l[i][0] - l[0][0], l[i][1] - l[0][1]) < n) i++; return l.slice(i) }
  return cut(cut(p, from).reverse(), to).reverse()
}
/** A band along points that gets thinner towards its arrow. side: it keeps to the right, so there and back do not cover each other. */
function ribbon(p: [number, number][], w: number, side: boolean): Path2D | null {
  const n = p.length, len = [0]
  for (let i = 1; i < n; i++) len.push(len[i - 1] + Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]))
  const all = len[n - 1], head = Math.min(all * 0.6, 5 + w * 0.8), end = all - head
  if (n < 3 || all < 5) return null
  const L: [number, number][] = [], R: [number, number][] = [], off = side ? w / 2 + 1 : 0, at = (i: number): [number, number] => { const a = p[Math.max(0, i - 2)], b = p[Math.min(n - 1, i + 2)], d = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; return [(b[0] - a[0]) / d, (b[1] - a[1]) / d] }
  let i = 0
  for (; i < n && (len[i] <= end || L.length < 2); i++) { const [ux, uy] = at(i), v = (w / 2) * (1 - 0.5 * (len[i] / all)), x = p[i][0] - uy * off, y = p[i][1] + ux * off; L.push([x + uy * v, y - ux * v]); R.push([x - uy * v, y + ux * v]) }
  const [ux, uy] = at(n - 1), tx = p[n - 1][0] - uy * off, ty = p[n - 1][1] + ux * off, bx = tx - ux * head, by = ty - uy * head, q = w / 4 + 2 + w * 0.3, o = new Path2D()
  const run = (l: [number, number][]) => { for (let j = 1; j < l.length - 1; j++) o.quadraticCurveTo(l[j][0], l[j][1], (l[j][0] + l[j + 1][0]) / 2, (l[j][1] + l[j + 1][1]) / 2); o.lineTo(...l[l.length - 1]) }
  o.moveTo(...L[0]); run(L); o.lineTo(bx + uy * q, by - ux * q); o.lineTo(tx, ty); o.lineTo(bx - uy * q, by + ux * q); const back = R.reverse(); o.lineTo(...back[0]); run(back); o.closePath()
  return o
}
