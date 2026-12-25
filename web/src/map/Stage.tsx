import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import type { Geo } from '../lib/geo'
import type { Borders, Camera } from './engine'
import { MapEngine } from './engine'
import { mapReady } from './ready'

export const THEMES = {
  dark: { ink: '#070d10', sea: '#0d171c', land: '#1c272b', mark: '#ffd98a', hover: '#ffffff' },
  light: { ink: '#2a3a40', sea: '#c4d6db', land: '#e3e6e2', mark: '#7a4a00', hover: '#000000' },
}
export const bordersFor = (scope: string, on: boolean) => (z: number): Borders => {
  if (!on) return { width: [0, 0, 0, 0], alpha: [0, 0, 0, 0] }
  const near = Math.min(1, Math.max(0, (z - 0.7) / 2.2)), g = scope !== 'province' && scope !== 'country' && scope !== 'area'
  return {
    width: [0.35 + near * 0.35, 0.5 + near * 0.4, 0.7 + near * 0.9, 0.55 + near * 0.85],
    alpha: [scope === 'province' ? near * 0.5 : near * 0.12, scope === 'area' ? 0.9 : near * 0.32, g ? 0.9 : near * 0.42, g || scope === 'area' ? 0.2 + near * 0.25 : 0.36 + near * 0.5],
  }
}

interface Props {
  geo: Geo | undefined; refId: string; dark: boolean; relief: boolean; mini: boolean; insets: { right: number; bottom: number }
  onReady: (e: MapEngine | null) => void; onHover: (id: number, x: number, y: number) => void; onPick: (id: number, add: boolean) => void; onBox: (x0: number, y0: number, x1: number, y1: number, add: boolean) => void
  camera: Camera | null; onCamera: (c: Camera) => void
}
/** Canvas pair, gestures and the engine's life. */
export function Stage({ geo, refId, dark, relief, mini, insets, onReady, onHover, onPick, onBox, camera, onCamera }: Props) {
  const host = useRef<HTMLDivElement>(null), gl = useRef<HTMLCanvasElement>(null), over = useRef<HTMLCanvasElement>(null), eng = useRef<MapEngine | null>(null)
  const [err, setErr] = useState(''), [life, setLife] = useState(0), [box, setBox] = useState<[number, number, number, number] | null>(null)
  const cb = useRef({ onHover, onPick, onBox, onCamera }); cb.current = { onHover, onPick, onBox, onCamera }
  useEffect(() => {
    let e: MapEngine
    try { e = new MapEngine(gl.current!, over.current!) } catch (x) { setErr((x as Error).message); return }
    eng.current = e
    if (camera) e.cam = { ...camera }; else e.cam = { x: 2950, y: 1020, z: 0.01 }
    const el = host.current!, o = new ResizeObserver(() => e.resize(el.clientWidth, el.clientHeight, Math.min(2, devicePixelRatio || 1)))
    o.observe(el)
    e.onCamera = c => cb.current.onCamera(c)
    const lost = (x: Event) => { x.preventDefault(); setErr('The graphics driver was reset. The map comes back in a moment.') }, back = () => { setErr(''); setLife(n => n + 1) }
    const c = gl.current!
    c.addEventListener('webglcontextlost', lost); c.addEventListener('webglcontextrestored', back)
    onReady(e)
    return () => { o.disconnect(); c.removeEventListener('webglcontextlost', lost); c.removeEventListener('webglcontextrestored', back); e.destroy(); eng.current = null; onReady(null) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [life])
  useEffect(() => { if (geo && eng.current) { eng.current.setGeo(geo); onReady(eng.current) } }, [geo, life]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { const e = eng.current; if (!e || !refId) return; e.setTheme(THEMES[dark ? 'dark' : 'light']); void mapReady(refId).then(() => { if (eng.current === e) return e.setImage('bg', api.mapUrl(refId, dark ? 'bg_dark.webp' : 'bg_light.webp')) }).catch(() => {}) }, [dark, refId, life])
  useEffect(() => { const e = eng.current; if (e && refId && relief) void mapReady(refId).then(() => { if (eng.current === e) return e.setImage('relief', api.mapUrl(refId, 'relief.webp')) }).catch(() => {}) }, [refId, relief, life])
  useEffect(() => {
    const e = eng.current
    if (!e) return
    const put = () => { const w = Math.min(230, Math.round(e.width * 0.16)), h = Math.round((w * 2304) / 5632); e.minimap = mini && e.width > 900 ? { x: e.width - insets.right - w - 14, y: e.height - insets.bottom - h - 14, w, h } : null; e.draw() }
    put()
    const o = new ResizeObserver(put); o.observe(host.current!)
    return () => o.disconnect()
  }, [mini, insets.right, insets.bottom, life])

  useEffect(() => {
    const el = over.current!, ptr = new Map<number, { x: number; y: number }>()
    let moved = 0, v = { x: 0, y: 0, t: 0 }, pinch = 0, drag: 'pan' | 'box' | 'mini' | null = null, start = { x: 0, y: 0 }, last = 0
    const at = (ev: PointerEvent | WheelEvent | MouseEvent) => { const r = el.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top } }
    const mid = () => { const [a, b] = [...ptr.values()]; return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) } }
    const inMini = (p: { x: number; y: number }) => { const m = eng.current?.minimap; return m && p.x >= m.x && p.x <= m.x + m.w && p.y >= m.y && p.y <= m.y + m.h ? m : null }
    const jump = (p: { x: number; y: number }) => { const e = eng.current, m = e?.minimap; if (e && m && e.geo) e.setCamera({ x: ((p.x - m.x) / m.w) * e.geo.width, y: ((p.y - m.y) / m.h) * e.geo.height, z: e.cam.z }) }
    const down = (ev: PointerEvent) => {
      const e = eng.current
      if (!e || ev.button > 1) return
      try { el.setPointerCapture(ev.pointerId) } catch { /* the pointer is already gone */ }
      const p = at(ev); ptr.set(ev.pointerId, p); e.stop(); moved = 0; start = p; v = { x: 0, y: 0, t: ev.timeStamp }
      if (ptr.size === 2) { pinch = mid().d; drag = 'pan' } else { drag = inMini(p) ? 'mini' : ev.shiftKey ? 'box' : 'pan'; if (drag === 'mini') jump(p) }
      ;(document.activeElement as HTMLElement | null)?.blur?.()
    }
    const move = (ev: PointerEvent) => {
      const e = eng.current, p = at(ev), o = ptr.get(ev.pointerId)
      if (!e) return
      if (!o) { cb.current.onHover(inMini(p) ? 0 : e.hit(p.x, p.y), p.x, p.y); return }
      if (ptr.size === 2) {
        const a = mid(); ptr.set(ev.pointerId, p); const b = mid()
        e.panBy(b.x - a.x, b.y - a.y); if (pinch > 0 && b.d > 0) e.zoomBy(b.d / pinch, b.x, b.y, false)
        pinch = b.d; moved = 99; return
      }
      ptr.set(ev.pointerId, p)
      const dx = p.x - o.x, dy = p.y - o.y; moved += Math.abs(dx) + Math.abs(dy)
      if (drag === 'mini') return jump(p)
      if (drag === 'box') { setBox([start.x, start.y, p.x, p.y]); return }
      if (moved < 4) return
      cb.current.onHover(0, p.x, p.y); e.panBy(dx, dy)
      const dt = Math.max(1, ev.timeStamp - v.t); v = { x: v.x * 0.6 + (dx / dt) * 0.4, y: v.y * 0.6 + (dy / dt) * 0.4, t: ev.timeStamp }
    }
    const up = (ev: PointerEvent) => {
      const e = eng.current, p = at(ev), had = ptr.delete(ev.pointerId)
      if (!e || !had) return
      if (ptr.size) { pinch = 0; return }
      const add = ev.ctrlKey || ev.metaKey || ev.shiftKey
      if (drag === 'box') { setBox(null); if (moved > 6) cb.current.onBox(Math.min(start.x, p.x), Math.min(start.y, p.y), Math.max(start.x, p.x), Math.max(start.y, p.y), ev.ctrlKey || ev.metaKey); else cb.current.onPick(e.hit(p.x, p.y), true) }
      else if (drag === 'pan' && moved < 4 && ev.type === 'pointerup') { if (ev.timeStamp - last < 320) e.zoomBy(2.2, p.x, p.y); else cb.current.onPick(e.hit(p.x, p.y), add); last = ev.timeStamp }
      else if (drag === 'pan' && moved > 8 && ev.timeStamp - v.t < 60) e.fling(v.x, v.y)
      drag = null
    }
    const wheel = (ev: WheelEvent) => { ev.preventDefault(); const e = eng.current, p = at(ev); if (!e) return; const d = ev.deltaMode === 1 ? ev.deltaY * 33 : ev.deltaY; e.zoomBy(Math.exp(-Math.max(-240, Math.min(240, d)) * (ev.ctrlKey ? 0.01 : 0.0021)), p.x, p.y, Math.abs(d) > 30) }
    const leave = () => { if (!ptr.size) cb.current.onHover(0, 0, 0) }
    el.addEventListener('pointerdown', down); el.addEventListener('pointermove', move); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up); el.addEventListener('wheel', wheel, { passive: false }); el.addEventListener('pointerleave', leave)
    return () => { el.removeEventListener('pointerdown', down); el.removeEventListener('pointermove', move); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up); el.removeEventListener('wheel', wheel); el.removeEventListener('pointerleave', leave) }
  }, [])
  return (
    <div className="stage" ref={host}>
      <canvas ref={gl} /><canvas ref={over} className="over" tabIndex={-1} aria-label="Map" />
      {box && <div className="rubber" style={{ left: Math.min(box[0], box[2]), top: Math.min(box[1], box[3]), width: Math.abs(box[2] - box[0]), height: Math.abs(box[3] - box[1]) }} />}
      {err && <div className="center over"><p className="note bad">{err}</p></div>}
    </div>
  )
}
