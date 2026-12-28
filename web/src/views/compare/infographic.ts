import { fmt, scaled } from '../../lib/format'
import { contrast } from '../../lib/colour'
import { cssAt } from '../../lib/palettes'
import { encodePng } from '../../lib/pngout'
import { NOISE, WEAK } from '../../lib/signal'

/** Everything the picture says, already in words and numbers. */
export interface Fact { label: string; unit?: string; a: number; b: number; p: number; s?: number }
export interface Side { name: string; source: string; sha: string }
export interface Card extends Fact { x?: number[]; ca?: number[]; cb?: number[] }
export interface MapPart { title: string; canvas: HTMLCanvasElement; lo: string; hi: string }
/** The colours the person has chosen, for the dark theme: the picture is always dark. */
export interface Look { a: string; b: string; lower: string; higher: string; pal: Uint8Array }
export interface Info { look: Look; a: Side; b: Side; meta: string; cards: Card[]; wealth: Fact[]; income: Fact[]; prices: Fact[]; needs: Fact[]; people: Fact[]; state: Fact[]; others: Fact[]; maps: MapPart[]; changes?: { title: string; rows: { label: string; from?: string; to: string }[]; more: string } }

export const W = 1200, SCALE = 2
const PAD = 44, GAP = 20, COL = (W - 2 * PAD - GAP) / 2
const C = { bg: '#0c1518', panel: '#142025', line: '#25363d', ink: '#e8eeee', ink2: '#a9b9be', ink3: '#82969d', brass: '#d9b36c', a: '#338ced', b: '#e76624', low: '#a86ade', high: '#2fb068', grey: '#4b5d65' }
const SANS = '"IBM Plex Sans Condensed", sans-serif', FACE = '"Alegreya Variable", Georgia, serif', MONO = '"IBM Plex Mono", monospace'
export const FONTS = [`400 16px ${SANS}`, `500 16px ${SANS}`, `600 16px ${SANS}`, `400 14px ${MONO}`, `600 40px ${FACE}`]

type G = CanvasRenderingContext2D
interface Txt { size?: number; weight?: number; color?: string; align?: CanvasTextAlign; face?: string; max?: number }
/** Draws a line of text, cut with “…” where it does not fit, and says how wide it is. */
function text(g: G, s: string, x: number, y: number, o: Txt = {}): number {
  g.font = `${o.weight ?? 400} ${o.size ?? 15}px ${o.face ?? SANS}`; g.fillStyle = o.color ?? C.ink; g.textAlign = o.align ?? 'left'; g.textBaseline = 'alphabetic'
  let t = s
  if (o.max && g.measureText(t).width > o.max) { while (t.length > 1 && g.measureText(`${t}…`).width > o.max) t = t.slice(0, -1); t = `${t.trimEnd()}…` }
  g.fillText(t, x, y)
  return g.measureText(t).width
}
/** Words in lines of at most `max`, the last one cut if there are more than `most`. */
export function wrap(width: (s: string) => number, s: string, max: number, most: number): string[] {
  const out: string[] = []
  let line = ''
  for (const w of s.split(/\s+/)) { const t = line ? `${line} ${w}` : w; if (line && width(t) > max) { out.push(line); line = w } else line = t }
  out.push(line)
  return out.length <= most ? out : [...out.slice(0, most - 1), out.slice(most - 1).join(' ')]
}
function round(g: G, x: number, y: number, w: number, h: number, r: number, fill: string) { g.beginPath(); g.roundRect(x, y, w, h, r); g.fillStyle = fill; g.fill() }
const panel = (g: G, x: number, y: number, w: number, h: number) => { round(g, x, y, w, h, 7, C.panel); g.strokeStyle = C.line; g.lineWidth = 1; g.stroke() }
const dot = (g: G, x: number, y: number, c: string, r = 5) => { g.beginPath(); g.arc(x, y, r, 0, 7); g.fillStyle = c; g.fill() }

/** The change as text: points for percentages, else percent. A whole number from ten on. */
export function delta(f: Fact): string {
  if (f.unit === '%') { const d = f.b - f.a; return `${d > 0 ? '+' : ''}${fmt(d, Math.abs(d) < 1 ? 1 : 2)} pts` }
  if (!Number.isFinite(f.p)) return 'new'
  const v = f.p * 100, a = Math.abs(v)
  return a < 0.05 ? '±0 %' : `${v > 0 ? '+' : '−'}${a >= 10 ? Math.round(a).toLocaleString('en-US') : a.toFixed(1)} %`
}
const dice = (f: Fact) => f.s === NOISE || delta(f).startsWith('±'), tone = (f: Fact) => (dice(f) || !Number.isFinite(f.p) || f.p === 0 ? C.grey : f.p < 0 ? C.low : C.high)

function course(g: G, c: Card, x: number, y: number, w: number, h: number) {
  const all = [...(c.ca ?? []), ...(c.cb ?? [])].filter(Number.isFinite)
  if (all.length < 4) return
  let lo = Math.min(...all), hi = Math.max(...all)
  const min = Math.max(Math.abs(lo), Math.abs(hi)) * 0.04
  if (hi - lo < min) { const m = (hi + lo) / 2; lo = m - min / 2; hi = m + min / 2 }
  for (const [v, col] of [[c.ca, C.a], [c.cb, C.b]] as const) {
    if (!v?.length) continue
    g.beginPath(); v.forEach((q, i) => { const X = x + (i / (v.length - 1)) * w, Y = y + h - ((q - lo) / (hi - lo)) * h; if (i) g.lineTo(X, Y); else g.moveTo(X, Y) })
    g.strokeStyle = col; g.lineWidth = 2; g.lineJoin = 'round'; g.stroke(); dot(g, x + w, y + h - ((v[v.length - 1] - lo) / (hi - lo)) * h, col, 3.5)
  }
}
const CARD = 158
function card(g: G, c: Card, x: number, y: number, w: number) {
  const u = scaled([c.a, c.b], c.unit, 3)
  panel(g, x, y, w, CARD)
  text(g, c.label, x + 14, y + 26, { size: 15, weight: 500, color: C.ink2, max: w - 28 })
  const n = text(g, u.f(c.b), x + 14, y + 62, { size: 33, weight: 600 }); if (u.unit) text(g, u.unit, x + 20 + n, y + 62, { size: 14, color: C.ink2, max: w - n - 30 })
  const d = delta(c); g.font = `600 14.5px ${SANS}`; const dw = g.measureText(d).width + 18
  round(g, x + 14, y + 75, dw, 23, 5, tone(c)); text(g, d, x + 14 + dw / 2, y + 91.5, { size: 14.5, weight: 600, align: 'center', color: dice(c) ? C.ink : contrast('#07110c', tone(c)) >= 4.5 ? '#07110c' : '#ffffff' })
  text(g, `A: ${u.f(c.a)}`, x + dw + 23, y + 91.5, { size: 14, color: C.ink3, max: w - dw - 34 })
  course(g, c, x + 14, y + 112, w - 32, 32)
}

const ROW = 27, HEAD = 46, TAIL = 12
export const height = (rows: number) => HEAD + rows * ROW + TAIL
/** Rows of A, B and the change, with bars from a common middle. All bars of a panel share one scale. */
function rows(g: G, title: string, hint: string, l: Fact[], x: number, y: number, w: number, h = height(l.length)) {
  panel(g, x, y, w, h)
  const pitch = Math.min(38, Math.max(ROW, (h - HEAD - TAIL) / Math.max(1, l.length))), t = text(g, title, x + 16, y + 29, { size: 18, weight: 600 }); if (hint) text(g, hint, x + 26 + t, y + 29, { size: 13, color: C.ink3, max: w - t - 40 })
  const top = Math.min(1, Math.max(0.05, ...l.filter(f => !dice(f) && Number.isFinite(f.p)).map(f => Math.abs(f.p)))), mid = x + w - 150, half = 66
  g.strokeStyle = C.line; g.lineWidth = 1; g.beginPath(); g.moveTo(mid, y + HEAD - 3); g.lineTo(mid, y + HEAD + l.length * pitch - 3); g.stroke()
  l.forEach((f, i) => {
    const Y = y + HEAD + i * pitch + 15 + (pitch - ROW) / 2, u = scaled([f.a, f.b], f.unit, 3), end = `${f.unit === '%' ? '%' : u.unit && !/^¤/.test(u.unit) ? ` ${u.unit}` : ''}`
    text(g, f.label, x + 16, Y, { size: 15, color: dice(f) ? C.ink3 : C.ink, max: 158 })
    const a = u.f(f.a), b = `${u.f(f.b)}${end}`, bw = text(g, b, mid - half - 14, Y, { size: 15, weight: 600, align: 'right', color: dice(f) ? C.ink3 : C.ink })
    text(g, `${a} →`, mid - half - 20 - bw, Y, { size: 14, color: C.ink3, align: 'right' })
    if (Number.isFinite(f.p) && f.p !== 0) { const q = Math.max(2, (Math.min(top, Math.abs(f.p)) / top) * half); g.globalAlpha = dice(f) ? 0.55 : 1; g.beginPath(); g.roundRect(f.p < 0 ? mid - q : mid, Y - 11, q, 13, f.p < 0 ? [3, 0, 0, 3] : [0, 3, 3, 0]); g.fillStyle = tone(f); g.fill(); g.globalAlpha = 1 }
    text(g, `${delta(f)}${f.s === WEAK ? ' ?' : ''}`, x + w - 14, Y, { size: 14.5, weight: dice(f) ? 400 : 600, align: 'right', color: dice(f) ? C.ink3 : C.ink })
  })
}
function map(g: G, m: MapPart, pal: Uint8Array, x: number, y: number, w: number, h: number) {
  panel(g, x, y, w, h)
  g.save(); g.beginPath(); g.roundRect(x + 1, y + 42, w - 2, h - 43, [0, 0, 6, 6]); g.clip(); g.drawImage(m.canvas, x + 1, y + 42, w - 2, h - 43); g.restore()
  text(g, m.title, x + 16, y + 28, { size: w > 700 ? 18 : 16, weight: 600, max: w - 250 })
  const k = 90, X = x + w - 16 - g.measureText('').width, hw = text(g, m.hi, X, y + 28, { size: 13, color: C.ink2, align: 'right' }), gx = X - hw - 8 - k, grad = g.createLinearGradient(gx, 0, gx + k, 0)
  for (let i = 0; i <= 8; i++) grad.addColorStop(i / 8, cssAt(pal, i / 8))
  g.fillStyle = grad; g.fillRect(gx, y + 18, k, 10); text(g, m.lo, gx - 8, y + 28, { size: 13, color: C.ink2, align: 'right' })
}

/** The whole picture. It is drawn twice as large as it is thought, so that it stays sharp. */
export function paint(info: Info): HTMLCanvasElement {
  Object.assign(C, { a: info.look.a, b: info.look.b, low: info.look.lower, high: info.look.higher })
  const c = document.createElement('canvas'), g = c.getContext('2d')!, full = W - 2 * PAD, right = PAD + COL + GAP
  const plan = (draw: boolean): number => {
    let y = 0
    const width = (s: string) => { g.font = `600 40px ${FACE}`; return g.measureText(s).width }
    // who is compared with whom
    if (draw) { g.fillStyle = C.brass; g.fillRect(0, 0, W, 5); text(g, 'SimMEIOU', PAD, 47, { size: 23, weight: 600, face: FACE, color: C.ink }); g.font = `600 23px ${FACE}`; text(g, '2000', PAD + g.measureText('SimMEIOU ').width, 47, { size: 23, weight: 600, face: FACE, color: C.brass }); text(g, info.meta, W - PAD, 46, { size: 14.5, color: C.ink2, align: 'right' }) }
    y = 98
    const title = wrap(width, info.b.name, full - 34, 2)
    if (draw) dot(g, PAD + 9, y - 13, C.b, 9)
    for (const t of title) { if (draw) text(g, t, PAD + 34, y, { size: 40, weight: 600, face: FACE, max: full - 34 }); y += 44 }
    y -= 14
    if (draw) { const n = text(g, 'B', PAD + 34, y, { size: 15, weight: 600, color: C.ink2 }), m = text(g, info.b.source, PAD + 42 + n, y, { size: 15, color: C.ink2, max: 620 }); text(g, info.b.sha, PAD + 54 + n + m, y, { size: 13.5, face: MONO, color: C.ink3 }) }
    y += 34
    if (draw) { dot(g, PAD + 9, y - 7, C.a, 7); const v = text(g, 'against ', PAD + 34, y, { size: 24, face: FACE, color: C.ink2 }), n = text(g, info.a.name, PAD + 34 + v, y, { size: 24, weight: 600, face: FACE, max: 640 }), m = text(g, `A  ${info.a.source}`, PAD + 48 + v + n, y, { size: 15, color: C.ink2, max: full - v - n - 150 }); text(g, info.a.sha, PAD + 60 + v + n + m, y, { size: 13.5, face: MONO, color: C.ink3 }) }
    y += 24
    // the headline figures
    const cw = (full - (info.cards.length - 1) * 14) / info.cards.length
    if (draw) info.cards.forEach((k, i) => card(g, k, PAD + i * (cw + 14), y, cw))
    y += CARD + GAP
    if (info.maps[0]) { if (draw) map(g, info.maps[0], info.look.pal, PAD, y, full, 385); y += 385 + GAP }
    const pair = (l: [string, string, Fact[]], r: [string, string, Fact[]]) => { const h = Math.max(height(l[2].length), height(r[2].length)); if (!l[2].length && !r[2].length) return; if (draw) { if (l[2].length) rows(g, ...l, PAD, y, COL, h); if (r[2].length) rows(g, ...r, right, y, COL, h) } y += h + GAP }
    pair(['Savings by class', '¤', info.wealth], ['Income by class', '¤', info.income])
    // prices on the left, on the right where food became dearer and how the state is doing
    const hl = height(info.prices.length), hs = height(info.state.length), hm = info.maps[1] ? Math.max(212, hl - hs - GAP) : 0, h2 = Math.max(hl, hm ? hm + GAP + hs : hs)
    if (draw) { rows(g, 'Prices', '¤ per unit, world', info.prices, PAD, y, COL, h2); if (hm) map(g, info.maps[1], info.look.pal, right, y, COL, h2 - hs - GAP); rows(g, 'State and economy', '', info.state, right, y + h2 - hs, COL, hs) }
    y += h2 + GAP
    pair(['Needs met', 'above 82.5 % a class grows', info.needs], ['Population', '', info.people])
    const ch = info.changes, lines = ch ? Math.ceil(ch.rows.length) : 0
    if (info.others.length || lines) {
      const h = Math.max(info.others.length ? height(info.others.length) : 0, ch ? HEAD + lines * ROW + TAIL + (ch.more ? 22 : 0) : 0), both = info.others.length > 0 && !!ch, w = both ? COL : full, x2 = both ? right : PAD
      if (draw) {
        if (info.others.length) rows(g, 'What else moved the most', 'names of MEIOU’s log', info.others, PAD, y, w, h)
        if (ch) {
          panel(g, x2, y, w, h); text(g, ch.title, x2 + 16, y + 29, { size: 18, weight: 600, max: w - 32 })
          ch.rows.forEach((r, i) => { const Y = y + HEAD + i * ROW + 15, n = text(g, r.to, x2 + w - 16, Y, { size: 15, weight: 600, align: 'right', color: C.brass }), m = r.from ? text(g, `${r.from} →`, x2 + w - 24 - n, Y, { size: 14, align: 'right', color: C.ink3 }) + 8 : 0; text(g, r.label, x2 + 16, Y, { size: 15, max: w - n - m - 48 }) })
          if (ch.more) text(g, ch.more, x2 + 16, y + HEAD + lines * ROW + 17, { size: 14, color: C.ink2, max: w - 32 })
        }
      }
      y += h + GAP
    }
    if (draw) {
      let x = PAD
      for (const [col, t] of [[C.high, 'higher in B'], [C.low, 'lower in B'], [C.grey, 'no clear change: the dice do as much']] as const) { round(g, x, y + 3, 14, 12, 3, col); x += 20 + text(g, t, x + 20, y + 14, { size: 13.5, color: C.ink2 }) + 18 }
      text(g, '?  perhaps the dice', x, y + 14, { size: 13.5, color: C.ink2 }); text(g, 'github.com/molkemon/SimMEIOU-2000', W - PAD, y + 14, { size: 13.5, color: C.ink3, align: 'right' })
    }
    return y + 36
  }
  const h = Math.ceil(plan(false))
  c.width = W * SCALE; c.height = h * SCALE; g.scale(SCALE, SCALE); g.fillStyle = C.bg; g.fillRect(0, 0, W, h)
  plan(true)
  return c
}
/** The finished picture as a small file. */
export async function render(info: Info): Promise<Blob> {
  await Promise.all(FONTS.map(f => document.fonts.load(f, 'Aö→−')))
  const c = paint(info), px = c.getContext('2d')!.getImageData(0, 0, c.width, c.height)
  return encodePng(c.width, c.height, px.data)
}
