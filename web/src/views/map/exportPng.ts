import { fmt } from '../../lib/format'
import { cssAt } from '../../lib/palettes'
import type { MapEngine } from '../../map/engine'
import { drawLabels, type LabelStyle, type MapLabel } from '../../map/labels'
import type { Paint } from '../../map/values'
import { download } from '../../ui/base'

interface Info { title: string; sub: string; unit: string; paint: Paint | null; labels: MapLabel[]; style: LabelStyle; dark: boolean; file: string }
/** The picture of the map with title, scale and labels: the current view at double size, or the whole world. */
export function exportPng(e: MapEngine, whole: boolean, o: Info) {
  const g = e.geo!, w = whole ? g.width : Math.round(e.width * 2), h = whole ? g.height : Math.round(e.height * 2), cam = whole ? { x: g.width / 2, y: g.height / 2, z: 1 } : { ...e.cam, z: e.cam.z * 2 }
  const c = e.snapshot(cam, w, h), x = c.getContext('2d')!, k = whole ? 2.2 : 2
  // the label code only needs a camera and a size
  const view = Object.create(e, { cam: { value: whole ? cam : e.cam }, width: { value: whole ? w : e.width }, height: { value: whole ? h : e.height } }) as MapEngine
  x.save(); if (!whole) x.scale(2, 2); drawLabels(x, view, o.labels, o.style); x.restore()
  const W = 330 * k, H = (o.paint ? 104 : 62) * k, m = 18 * k, y = h - H - m
  x.fillStyle = o.dark ? 'rgba(16,26,30,.92)' : 'rgba(255,255,255,.94)'; x.beginPath(); x.roundRect(m, y, W, H, 5 * k); x.fill()
  x.textBaseline = 'alphabetic'; x.fillStyle = o.dark ? '#e8eeee' : '#16252b'; x.font = `600 ${17 * k}px "IBM Plex Sans Condensed"`; x.fillText(o.title + (o.unit ? ` (${o.unit})` : ''), m + 14 * k, y + 26 * k, W - 28 * k)
  x.fillStyle = o.dark ? '#a4b5ba' : '#4a5f66'; x.font = `400 ${12.5 * k}px "IBM Plex Sans Condensed"`; x.fillText(o.sub, m + 14 * k, y + 45 * k, W - 28 * k)
  if (o.paint) {
    const L = m + 14 * k, B = W - 28 * k, s = o.paint.scale
    for (let i = 0; i < B; i++) { x.fillStyle = cssAt(o.paint.pal, i / B); x.fillRect(L + i, y + 58 * k, 1.5, 11 * k) }
    x.fillStyle = o.dark ? '#c9d5d8' : '#2c4048'; x.font = `400 ${12 * k}px "IBM Plex Sans Condensed"`
    let last = -1e9
    for (const v of s.ticks(5)) { const t = s.t(v), p = L + t * B; if (Number.isNaN(t) || p - last < 44 * k) continue; x.textAlign = t < 0.05 ? 'left' : t > 0.95 ? 'right' : 'center'; x.fillText(fmt(v), p, y + 86 * k); last = p }
  }
  c.toBlob(b => { if (b) download(o.file, b) }, 'image/png')
}
