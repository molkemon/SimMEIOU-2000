import type { Label } from '../api/types'
import type { MapEngine } from './engine'

export interface MapLabel extends Label { text: string; kind: 'group' | 'sea' | 'province'; caps?: boolean; weight: number; sub?: string }
export interface LabelStyle { ink: string; halo: string; sea: string }
const FACE = '"Alegreya Variable", Georgia, serif', SANS = '"IBM Plex Sans Condensed", sans-serif'
const widths = new Map<string, number>()
function measure(c: CanvasRenderingContext2D, font: string, s: string) {
  const k = font + s
  let w = widths.get(k)
  if (w == null) { c.font = font; w = c.measureText(s).width / 100; widths.set(k, w) }
  return w
}
export const forgetWidths = () => widths.clear()
/** Text along the main axis of its land, spread like on a printed map. Earlier labels win over later ones. */
export function drawLabels(c: CanvasRenderingContext2D, e: MapEngine, labels: MapLabel[], st: LabelStyle, covered: [number, number, number, number][] = []) {
  const z = e.cam.z, taken = [...covered]
  c.textAlign = 'center'; c.textBaseline = 'middle'; c.lineJoin = 'round'
  for (const l of labels) {
    const [x, y] = e.toScreen(l.x, l.y)
    if (x < -200 || y < -60 || x > e.width + 200 || y > e.height + 60) continue
    const prov = l.kind === 'province', sea = l.kind === 'sea'
    const font = (px: number) => (prov ? `500 ${px}px ${SANS}` : sea ? `italic 500 ${px}px ${FACE}` : `600 ${px}px ${FACE}`)
    const text = l.caps ? l.text.toUpperCase() : l.text, em = measure(c, font(100), text)
    let size: number, track = 0, a = 0
    if (prov) {
      size = Math.min(13.5, 9 + z * 0.35)
      if (em * size > l.w * z * 1.25 || size * (l.sub ? 2.3 : 1.1) > l.h * z * 1.5) continue
    } else {
      a = ((((l.angle + 90) % 180) + 180) % 180) - 90
      const flat = Math.abs(a) > 62, w = flat ? Math.max(l.h, l.w * 0.45) : l.w, h = flat ? l.w : l.h
      if (flat) a = 0
      size = Math.min((w * z * 0.86) / (em + (l.caps ? 0.1 * text.length : 0)), h * z * 0.62, sea ? 19 : 54)
      if (size < (sea ? 10.5 : 9)) continue
      if (l.caps && text.length > 2) track = Math.min(size * 0.9, Math.max(size * 0.05, (w * z * 0.74 - em * size) / text.length))
    }
    const rad = (a * Math.PI) / 180, w = (em * size + track * text.length) / 2 + 2, h = (size * (l.sub ? 2.2 : 1)) / 2 + 1, cs = Math.abs(Math.cos(rad)), sn = Math.abs(Math.sin(rad))
    const bx = w * cs + h * sn, by = w * sn + h * cs, box: [number, number, number, number] = [x - bx, y - by, x + bx, y + by]
    if (taken.some(t => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) continue
    taken.push(box)
    c.save(); c.translate(x, y); if (rad) c.rotate(rad)
    c.font = font(size); if ('letterSpacing' in c) c.letterSpacing = `${track.toFixed(2)}px`
    const o = track / 2, y0 = l.sub ? -size * 0.55 : 0
    c.globalAlpha = sea ? 0.7 : prov ? 1 : Math.max(0.45, Math.min(1, 1.5 - size / 48))
    if (!sea) { c.strokeStyle = st.halo; c.lineWidth = prov ? 3 : Math.min(5, 1.5 + size * 0.09); c.strokeText(text, o, y0) }
    c.fillStyle = sea ? st.sea : st.ink; c.fillText(text, o, y0)
    if (l.sub) { c.font = `600 ${size}px ${SANS}`; if ('letterSpacing' in c) c.letterSpacing = '0px'; c.strokeText(l.sub, 0, size * 0.6); c.fillText(l.sub, 0, size * 0.6) }
    c.restore()
  }
}
