import { useEffect, useRef } from 'react'
import { api } from '../api'
import type { Geo } from '../lib/geo'
import type { World } from '../state/data'
import { ui } from '../state/store'
import { FLAG, MapEngine } from './engine'
import { THEMES } from './Stage'

/** One hidden renderer paints all small maps one after the other, so they cost one WebGL context together. */
let shared: { e: MapEngine; geo: Geo | null; key: string } | null = null, chain: Promise<void> = Promise.resolve()
async function prepare(geo: Geo, world: World, ref: string, dark: boolean): Promise<MapEngine> {
  if (!shared || shared.e.gl.isContextLost()) shared = { e: new MapEngine(document.createElement('canvas'), document.createElement('canvas')), geo: null, key: '' }
  const s = shared, key = `${ref}/${dark}`
  if (s.geo !== geo) {
    if (s.geo) { s.e.destroy(); shared = null; return prepare(geo, world, ref, dark) }
    s.e.setGeo(geo); s.geo = geo
    const f = new Uint8Array(s.e.slots), c = new Uint16Array(s.e.slots), ix = new Map<string, number>()
    for (const p of world.provinces) { if (p.sea || p.lake) f[p.id] = FLAG.water; if (p.region) { if (!ix.has(p.region)) ix.set(p.region, ix.size + 1); c[p.id] = ix.get(p.region)! } }
    s.e.setGroups(c, c, c); s.e.setFlags(f)
    s.e.borders = () => ({ width: [0, 0, 0, 0.3], alpha: [0, 0, 0, 0.22] })
  }
  if (s.key !== key) { s.key = key; s.e.setTheme(THEMES[dark ? 'dark' : 'light']); await s.e.setImage('bg', api.mapUrl(ref, dark ? 'bg_dark.webp' : 'bg_light.webp')).catch(() => {}) }
  return s.e
}
/** A still map as a picture of its own. mid: what stands in the middle, in map columns and rows. */
export function still(geo: Geo, world: World, ref: string, dark: boolean, fill: (slots: number) => Uint8Array | null, w: number, h: number, mid = { x: 2950, y: 980 }): Promise<HTMLCanvasElement> {
  const job = chain.then(async () => {
    const e = await prepare(geo, world, ref, dark), f = fill(e.slots), c = document.createElement('canvas')
    e.resize(w, h, 1); if (f) e.setFill({ a: f }); e.cam = { ...mid, z: Math.max(w / geo.width, h / 1750) }
    c.width = w; c.height = h; e.paint(); c.getContext('2d')!.drawImage(e.canvas, 0, 0)
    return c
  })
  chain = job.then(() => {}, () => {})
  return job
}
interface Props { geo: Geo | undefined; world: World | undefined; refId: string; fill: (slots: number) => Uint8Array | null; stamp: unknown; label: string; onClick?: () => void; height?: number }
/** A small still map of the whole world. */
export function MiniMap({ geo, world, refId, fill, stamp, label, onClick, height = 150 }: Props) {
  const ref = useRef<HTMLCanvasElement>(null), dark = ui.use(s => s.theme) === 'dark', fn = useRef(fill)
  fn.current = fill
  useEffect(() => {
    if (!geo || !world) return
    let live = true
    chain = chain.then(async () => {
      const c = ref.current
      if (!live || !c || !c.clientWidth) return
      const e = await prepare(geo, world, refId, dark), f = fn.current(e.slots)
      if (!live || !f) return
      const k = Math.min(2, devicePixelRatio || 1), w = Math.round(c.clientWidth * k), h = Math.round(height * k), z = Math.max(w / geo.width, h / 1750)
      e.resize(w, h, 1); e.setFill({ a: f }); e.cam = { x: 2950, y: 980, z }
      c.width = w; c.height = h; e.paint(); c.getContext('2d')!.drawImage(e.canvas, 0, 0)
    }).catch(() => {})
    return () => { live = false }
  }, [geo, world, refId, dark, stamp, height])
  const canvas = <canvas ref={ref} style={{ height }} role="img" aria-label={label} />
  return onClick ? <button type="button" className="minimap" style={{ height: height + 2 }} title={label} onClick={onClick}>{canvas}</button> : <div className="minimap" style={{ height: height + 2 }}>{canvas}</div>
}
