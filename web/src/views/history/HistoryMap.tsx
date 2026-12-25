import { useEffect, useMemo, useRef, useState } from 'react'
import type { HistoryPlace, HistoryRow } from '../../api/types'
import { scaled } from '../../lib/format'
import { FLAG, type MapEngine } from '../../map/engine'
import { useGeo } from '../../map/geo'
import { bordersFor, Stage } from '../../map/Stage'
import type { World } from '../../state/data'
import { placeOf, VERDICT, VERDICT_RGB } from '../../state/history'
import { isDark, ui } from '../../state/store'
import { MapWait } from '../../ui/MapWait'
import { Range, VerdictMark } from '../../ui/Cite'

interface Spot { r: HistoryRow; m: number[]; x: number; y: number; size: number }
/** The verdict of every place with a source. Large places are painted first, so that provinces stay visible on them; what is too small to see at this zoom, a city above all, gets a dot. */
export function HistoryMap({ world, refId, rows, places, sel, onSel }: { world: World; refId: string; rows: HistoryRow[]; places: Map<string, HistoryPlace>; sel: HistoryRow | null; onSel: (r: HistoryRow | null) => void }) {
  const dark = isDark(), relief = ui.use(s => s.relief), { data: geo } = useGeo(refId), [eng, setEng] = useState<{ e: MapEngine } | null>(null), [hover, setHover] = useState<{ id: number; x: number; y: number; r?: HistoryRow } | null>(null), e = eng?.e.geo ? eng.e : null
  const dots = useRef<{ s: Spot; x: number; y: number }[]>([]), last = useRef<HistoryRow | undefined>(undefined)
  // the best source of a place speaks for it: comparable first, then confidence
  const { fill, at, spots } = useMemo(() => {
    const at = new Map<number, HistoryRow>(), rank = (r: HistoryRow) => (r.verdict === 'not_comparable' ? 10 : 0) + 'ABCD'.indexOf(r.confidence), l = rows.map(r => ({ r, m: placeOf(world, r, places) })).filter(x => x.m.length).sort((a, b) => b.m.length - a.m.length || rank(b.r) - rank(a.r)), spots = new Map<string, Spot>()
    for (const { r, m } of l) {
      for (const id of m) if (!world.byId.get(id)?.wasteland) at.set(id, r)
      let x = 0, y = 0, n = 0, x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9
      for (const id of m) { const p = world.byId.get(id); if (p?.x == null || !p.bbox) continue; x += p.x; y += p.y!; n++; x0 = Math.min(x0, p.bbox[0]); y0 = Math.min(y0, p.bbox[1]); x1 = Math.max(x1, p.bbox[2]); y1 = Math.max(y1, p.bbox[3]) }
      if (n) spots.set(`${r.place_type}${r.place}`, { r, m, x: x / n, y: y / n, size: Math.max(x1 - x0, y1 - y0) })
    }
    const fill = (n: number) => { const f = new Uint8Array(n * 4); for (const [id, r] of at) f.set([...VERDICT_RGB[r.verdict][dark ? 0 : 1], r.verdict === 'not_comparable' ? 120 : 255], id * 4); return f }
    return { fill, at, spots: [...spots.values()] }
  }, [rows, world, dark, places])
  useEffect(() => { if (!e) return; e.setGroups(num(world, e.slots, 'owner'), num(world, e.slots, 'area'), num(world, e.slots, 'region')); e.borders = bordersFor('province', true); e.draw() }, [eng, e, world])
  useEffect(() => { if (e) e.setFill({ a: fill(e.slots) }) }, [eng, e, fill])
  useEffect(() => {
    if (!e) return
    e.overlay = (c, m) => {
      dots.current = []
      for (const s of spots) {
        if (s.size * m.cam.z > (s.m.length === 1 ? 60 : 16) && s.r.id !== sel?.id) continue
        const [x, y] = m.toScreen(s.x, s.y), no = s.r.verdict === 'not_comparable'
        if (x < -10 || y < -10 || x > m.width + 10 || y > m.height + 10) continue
        c.beginPath(); c.arc(x, y, s.r.id === sel?.id ? 7 : no ? 3 : 5, 0, 7); c.fillStyle = `rgb(${VERDICT_RGB[s.r.verdict][dark ? 0 : 1].join(',')})`; c.globalAlpha = no ? 0.75 : 1; c.fill(); c.globalAlpha = 1
        c.lineWidth = s.r.id === sel?.id ? 3 : 1.5; c.strokeStyle = s.r.id === sel?.id ? (dark ? '#ffd98a' : '#7a4a00') : dark ? '#0b1316' : '#ffffff'; c.stroke()
        dots.current.push({ s, x, y })
      }
    }
    e.draw()
    return () => { e.overlay = null }
  }, [e, spots, sel, dark])
  const near = (x: number, y: number) => { let best: HistoryRow | undefined, d = 11; for (const p of dots.current) { const q = Math.hypot(p.x - x, p.y - y) + (p.s.r.verdict === 'not_comparable' ? 3 : 0); if (q < d) { d = q; best = p.s.r } } return best }
  const h = hover?.r ?? (hover ? at.get(hover.id) : undefined)
  useEffect(() => { if (!e) return; const f = new Uint8Array(e.slots); for (const p of world.provinces) if (p.sea || p.lake) f[p.id] = FLAG.water; if (sel) for (const i of placeOf(world, sel, places)) f[i] |= FLAG.selected; if (h) for (const i of placeOf(world, h, places)) f[i] |= FLAG.hover; e.setFlags(f) }, [eng, e, world, sel, h, places])
  // to what is chosen, and to what a search has found
  const fly = useRef('')
  useEffect(() => {
    if (!e) return
    const found = sel ? [] : spots.filter(s => s.m.length < 900), who = sel ? sel.id : found.map(s => s.r.place).join()
    if (who === fly.current) return
    const first = fly.current === ''
    fly.current = who
    const ids = sel ? placeOf(world, sel, places) : spots.length <= 120 ? found.flatMap(s => s.m) : []
    if (!ids.length) { if (!sel && !first) e.flyTo({ x: 2950, y: 1020, z: 0.01 }); return }
    let b = [1e9, 1e9, -1e9, -1e9]; for (const i of ids) { const x = world.byId.get(i)?.bbox; if (x) b = [Math.min(b[0], x[0]), Math.min(b[1], x[1]), Math.max(b[2], x[2]), Math.max(b[3], x[3])] }
    const [x, y] = e.toScreen((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    if (b[2] > 0 && (!sel || x < 60 || y < 60 || x > e.width - 60 || y > e.height - 60 || e.cam.z < 0.8)) e.fit(b[0] - 60, b[1] - 60, b[2] + 60, b[3] + 60, [0, 0, 0, 0], 3)
  }, [e, sel, world, spots, places])
  const u = h && scaled([h.best, h.high, h.sim], h.unit)
  return (
    <div className="hmap">
      <Stage geo={geo} refId={refId} dark={dark} relief={relief} mini={false} insets={{ right: 0, bottom: 0 }} camera={null} onCamera={() => {}} onReady={x => setEng(x ? { e: x } : null)} onBox={() => {}} onPick={id => onSel(last.current ?? at.get(id) ?? null)} onHover={(id, x, y) => { const r = near(x, y); last.current = r; setHover(o => (id || r ? { id, x, y, r } : o ? null : o)) }} />
      {!geo && <div className="center over"><MapWait source={refId}>Loading the map</MapWait></div>}
      <div className="panel hkey"><p className="swatches">{(['inside', 'near', 'low', 'high', 'not_comparable'] as const).map(v => <span key={v} title={VERDICT[v].hint}><i style={{ background: VERDICT[v].color }} />{VERDICT[v].word}</span>)}<span title="Nobody knows, or it was not found yet"><i className="land" />no source</span></p><small>One colour per place, by its best source. A dot is a city, or a place too small to see at this zoom.</small></div>
      {h && hover && u && <div className="maptip" style={{ left: Math.min(hover.x + 14, (e?.width ?? 900) - 240), top: hover.y + 16 }}><b>{h.place_label}</b><p>Source: <Range o={h} /></p>{h.sim != null && <p>Sim: <b>{u.f(h.sim)}</b> {u.unit}</p>}<VerdictMark r={h} /></div>}
    </div>
  )
}
function num(w: World, n: number, f: 'owner' | 'area' | 'region') { const ix = new Map<string, number>(), o = new Uint16Array(n); for (const p of w.provinces) { const k = p[f]; if (!k) continue; if (!ix.has(k)) ix.set(k, ix.size + 1); if (p.id < n) o[p.id] = ix.get(k)! } return o }
