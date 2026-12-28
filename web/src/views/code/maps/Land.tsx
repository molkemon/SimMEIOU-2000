import { Maximize, Minus, Plus } from 'lucide-react'
import { type Ref, useCallback, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { type Code, type Key, readSel, type System } from '../../../lib/code'
import { beside, type Rect } from '../../../lib/codegraph'
import { type Eye, home, type Isle, isKey, type Land as World, landOf, type Mark, placeOf, type Plot, readEye, writeEye } from '../../../lib/codeland'
import { setParams, useText } from '../../../state/router'
import { Btn, useSize } from '../../../ui/base'
import { open, to } from '../chips'
import { Drawing, type Hit, say, type Scene, title } from './drawing'
import { type Paint, type SizeBy, sizeOf } from './paint'
import { kindOf, num, useFonts } from './parts'
import { Foot } from './Stage'

type Params = Parameters<typeof setParams>[0]
/** Where one is: a part, or a file or class in it. */
export interface Place { isle: Isle | null; plot: Plot | null }
export interface LandRef { /** Flies there: one step in the history. null: the whole mod. */ go: (p: Isle | Plot | null, also?: Params) => void; /** Points at something, for a list beside the picture. */ light: (h: Hit | null) => void }
const same = (a: Hit | null, b: Hit | null) => a === b || (!!a && !!b && a.t === b.t && (a.t === 'mark' ? a.mark === (b as typeof a).mark : a.t === 'plot' ? a.plot === (b as typeof a).plot : a.t === 'isle' ? a.isle === (b as typeof a).isle : a.t === 'flow' ? a.id === (b as typeof a).id : a.t === 'label' ? a.say === (b as typeof a).say : true))
const SHAPES = [<circle cx="6" cy="6" r="4.6" />, <rect x="1.6" y="1.6" width="8.8" height="8.8" rx="1.4" />, <path d="M6 .4 11.6 6 6 11.6.4 6z" />, <path d="M6 .8 11.6 10.6H.4z" />, <path d="M3.2 1.2h5.6L11.6 6 8.8 10.8H3.2L.4 6z" />, <path fillRule="evenodd" d="M1 2h10v8H1zM2.8 5v3.4h6.4V5z" />, <rect x="1" y="4" width="10" height="4" rx=".6" />, <path fillRule="evenodd" d="M6 1.2a4.8 4.8 0 1 0 0 9.6 4.8 4.8 0 0 0 0-9.6zm0 2.4a2.4 2.4 0 1 1 0 4.8 2.4 2.4 0 0 1 0-4.8z" />]
/** The shape and colour of a kind, as on the map. */
export const Shape = ({ n, color }: { n: number; color: string }) => <svg width="12" height="12" viewBox="0 0 12 12" fill={color} aria-hidden>{SHAPES[n]}</svg>
/** The place of `s:trade`, `d:<path>` or `c:<class>`. */
export function placeAt(code: Code, land: World, id: string): Isle | Plot | null { const s = readSel(code, id); return !s ? null : s.t === 'system' ? land.isles.find(q => q.system === s.system) ?? null : s.t === 'file' ? placeOf(land, s.file)?.plot ?? null : s.t === 'class' ? placeOf(land, s.cls)?.plot ?? null : null }
const words = (m: Mark) => { const n = (l: { op: string }[], w: boolean) => l.filter(t => (t.op !== 'r') === w).length; return isKey(m) ? `Key${(m as Key).label ? `, ${m.name}` : ''}, ${num(n(m.touches, true))} write it, ${num(n(m.touches, false))} read it` : `${kindOf(m)}, reads ${num(n(m.touches, false))}, writes ${num(n(m.touches, true))}, calls ${num(m.calls.length)}, called by ${num(m.callers.length)}` }

/** The mod as a map: move it, zoom it, point at things and open them. */
export function Land({ code, scene, paint, size, theme, want, legend, onPin, onFlow, onPlace, onClear, flowSay, ref }: {
  code: Code; scene: Scene; paint: Paint; size: SizeBy; /** Another text: other colours in the stylesheet. */ theme: string; /** A place that an address without a camera asks for. */ want: string; legend: React.ReactNode
  onPin: (s: System | null) => void; onFlow: (id: string) => void; onPlace: (p: Place) => void; /** A click beside everything, or Escape. True: there was something to forget. */ onClear: () => boolean; flowSay: (id: string) => React.ReactNode; ref?: Ref<LandRef>
}) {
  const land = useMemo(() => landOf(code), [code]), fonts = useFonts(), [box, { w, h }] = useSize<HTMLDivElement>(), host = useRef<HTMLDivElement | null>(null), layers = useRef<(HTMLCanvasElement | null)[]>([]), link = useRef<HTMLAnchorElement>(null), d = useRef<Drawing | null>(null)
  const [mc] = useText('mc'), written = useRef<string | null>(null), [hot, setHot] = useState<{ h: Hit; key: boolean } | null>(null), hotR = useRef<Hit | null>(null), at = useRef<[number, number] | null>(null), timers = useRef({ rest: 0, write: 0, click: 0 }), call = useRef({ onPin, onFlow, onPlace, onClear, scene, want })
  call.current = { onPin, onFlow, onPlace, onClear, scene, want }
  const ready = fonts && w > 0 && h > 0

  // ---- the address: what lies in the middle and how much one sees. Moving replaces it, a jump is a step one can go back
  const write = useCallback((e: Eye, push: boolean, also?: Params) => {
    const q = d.current!, t = e.k / home(land, q.w, q.h).k < 1.02 ? '' : writeEye(land, e, q.w, q.h)
    clearTimeout(timers.current.write)
    if (t === (written.current ?? '') && !call.current.want && !also) return
    written.current = t; setParams({ mc: t || null, mv: null, ...also }, push)
  }, [land])
  const jump = useCallback((e: Eye, also?: Params) => { const q = d.current!; q.to(e); write(q.aimed, true, also) }, [write])
  const mark = useCallback((x: Hit | null, key = false) => {
    if (same(x, hotR.current) && (!x || !key)) return
    hotR.current = x; clearTimeout(timers.current.rest); d.current?.point(x, key ? 'key' : 'pointer'); setHot(x && { h: x, key })
    if (x && !key) timers.current.rest = window.setTimeout(() => d.current?.rest(), 160)
  }, [])
  // an invisible link lies on what is pointed at: it brings the card and the address of every other name on the page
  const place = useCallback(() => { const a = link.current, x = hotR.current, b = x && d.current?.boxOf(x); if (!a) return; a.style.display = b ? 'block' : 'none'; if (b) { a.style.left = `${b.x}px`; a.style.top = `${b.y}px`; a.style.width = `${b.w}px`; a.style.height = `${b.h}px` } }, [])

  useLayoutEffect(() => {
    if (!ready) return
    const [a, b, c] = layers.current, q = new Drawing(land, a!, b!, c!), mid = b!, lost = (e: Event) => e.preventDefault(), back = () => q.again(), t = timers.current
    d.current = q; q.resize(w, h)
    const p = placeAt(code, land, call.current.want), e = mc ? readEye(land, mc, w, h) : p && q.eyeOf(p)
    written.current = mc; if (e) q.jump(e)
    q.onMove = () => { if (at.current && !hotR.current) mark(q.hit(...at.current)); else if (at.current) mark(q.hit(...at.current)); place() }
    q.onRest = () => { place(); clearTimeout(t.write); t.write = window.setTimeout(() => { if (!q.moving) { write(q.eye, false); call.current.onPlace(q.place()) } }, 220) }
    call.current.onPlace(q.place())
    mid.addEventListener('webglcontextlost', lost); mid.addEventListener('webglcontextrestored', back)
    return () => { mid.removeEventListener('webglcontextlost', lost); mid.removeEventListener('webglcontextrestored', back); clearTimeout(t.rest); clearTimeout(t.write); clearTimeout(t.click); q.end(); d.current = null }
  }, [ready, land]) // eslint-disable-line react-hooks/exhaustive-deps
  const stay = useMemo(() => { const x = scene.chosen; return x && !('files' in x) ? placeOf(land, x) : null }, [scene.chosen, land]), stayR = useRef(stay)
  stayR.current = stay
  useLayoutEffect(() => { const q = ready ? d.current : null; if (q && q.w && (q.w !== w || q.h !== h)) { q.resize(w, h, stayR.current ?? undefined); if (!q.moving) q.onRest() } }, [ready, w, h])
  useLayoutEffect(() => { if (ready) d.current?.paint(getComputedStyle(host.current!), paint.of) }, [ready, land, paint, theme])
  useLayoutEffect(() => { if (ready) d.current?.sizes(m => sizeOf(m, size)) }, [ready, land, size])
  useLayoutEffect(() => { if (ready) d.current?.show(scene) }, [ready, land, scene])
  // somebody chose something elsewhere on the page: the map goes there if it is out of sight
  useEffect(() => { if (ready && stay) d.current?.reveal(stay) }, [ready, stay])
  // back and forward, or another link
  useEffect(() => { const q = d.current; if (!q || !ready || written.current === mc) return; written.current = mc; q.to((mc && readEye(land, mc, q.w, q.h)) || q.home) }, [mc, ready, land])
  useEffect(() => { const q = d.current, p = q && !mc && want ? placeAt(code, land, want) : null; if (p) { q!.to(q!.eyeOf(p)); write(q!.aimed, false) } }, [want]) // eslint-disable-line react-hooks/exhaustive-deps

  const goTo = useCallback((p: Isle | Plot | null, also?: Params) => { const q = d.current; if (q) jump(p ? q.eyeOf(p) : q.home, also) }, [jump])
  useImperativeHandle(ref, () => ({ go: goTo, light: x => { at.current = null; mark(x) } }), [goTo, mark])
  const act = (x: Hit | null) => {
    if (!x) { call.current.onClear(); return }
    if (x.t === 'mark') open(land.marks[x.mark]); else if (x.t === 'plot') open(x.plot.of); else if (x.t === 'isle') call.current.onPin(x.isle.system === call.current.scene.pin ? null : x.isle.system); else if (x.t === 'flow') call.current.onFlow(x.id)
    else { if (x.t === 'label') x.go(); else d.current!.to({ ...d.current!.eye, x: x.x, y: x.y }); write(d.current!.aimed, true) }
  }

  // ---- pointer, wheel and fingers
  const actR = useRef(act), jumpIn = useCallback((px: number, py: number, back: { pin: System | null } | null) => { d.current!.into(px, py); if (back) write(d.current!.aimed, false, { mp: back.pin?.id ?? null }); else write(d.current!.aimed, true) }, [write])
  actR.current = act
  useEffect(() => {
    const el = host.current
    if (!el || !ready) return
    const down = new Map<number, [number, number]>(), t = timers.current
    let drag = false, from: [number, number] = [0, 0], trail: [number, number, number][] = [], tap: { t: number; x: number; y: number; /** What the first click of two has changed. */ back: { pin: System | null } | null } | null = null
    const pos = (e: MouseEvent): [number, number] => { const b = el.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top] }, still = (e: Event) => !!(e.target as Element).closest?.('[data-still]')
    const wheel = (e: WheelEvent) => { e.preventDefault(); const y = e.deltaY * (e.deltaMode === 1 ? 32 : e.deltaMode ? 400 : 1); at.current = pos(e); d.current!.zoom(Math.exp(-Math.max(-260, Math.min(260, y)) * (e.ctrlKey ? 0.011 : 0.0021)), ...at.current) }
    const start = (e: PointerEvent) => { if (e.button > 1 || still(e)) return; if (e.button === 1) e.preventDefault(); if (!e.isPrimary && !down.size) return; down.set(e.pointerId, pos(e)); if (down.size === 1) { drag = false; from = pos(e); trail = [] } else drag = true; if (d.current!.moving) d.current!.stop() }
    const move = (e: PointerEvent) => {
      const p = pos(e), was = down.get(e.pointerId), q = d.current!
      if (!was) { if (e.pointerType === 'touch' || e.buttons) return; at.current = still(e) ? null : p; mark(at.current && q.hit(...p)); place(); return }
      if (down.size === 2) {
        const o = [...down].find(([id]) => id !== e.pointerId)![1], d0 = Math.hypot(was[0] - o[0], was[1] - o[1]), d1 = Math.hypot(p[0] - o[0], p[1] - o[1]), mx = (p[0] + o[0]) / 2, my = (p[1] + o[1]) / 2
        q.pan((p[0] - was[0]) / 2, (p[1] - was[1]) / 2); if (d0 > 8) q.zoom(d1 / d0, mx, my, true); down.set(e.pointerId, p); trail = []; return
      }
      if (!drag) { if (Math.hypot(p[0] - from[0], p[1] - from[1]) < (e.pointerType === 'touch' ? 9 : 5)) return; drag = true; clearTimeout(t.click); at.current = null; mark(null); for (const id of down.keys()) el.setPointerCapture(id); el.classList.add('drag') }
      q.pan(p[0] - was[0], p[1] - was[1]); down.set(e.pointerId, p); trail.push([e.timeStamp, ...p]); if (trail.length > 6) trail.shift()
    }
    const up = (e: PointerEvent) => {
      const p = down.get(e.pointerId), q = d.current!
      if (!p) return
      down.delete(e.pointerId)
      if (down.size) return
      el.classList.remove('drag')
      if (drag) { const a = trail[0], b = trail[trail.length - 1], ms = b ? b[0] - a[0] : 0; drag = false; if (e.type === 'pointerup' && ms > 8 && e.timeStamp - b[0] < 60) q.throw((b[1] - a[1]) / ms, (b[2] - a[2]) / ms); else q.onRest(); tap = null; return }
      if (e.type !== 'pointerup' || e.button) return
      const twice = tap && e.timeStamp - tap.t < 320 && Math.hypot(p[0] - tap.x, p[1] - tap.y) < 24
      clearTimeout(t.click)
      if (twice) { const { back } = tap!; tap = null; return jumpIn(...p, back) }
      const x = q.hit(...p)
      if (e.ctrlKey || e.metaKey || e.shiftKey) return
      tap = x?.t === 'label' || x?.t === 'world' ? null : { t: e.timeStamp, x: p[0], y: p[1], back: x?.t === 'isle' ? { pin: call.current.scene.pin } : null }
      if (e.pointerType === 'touch') mark(x)
      // where a second click would fly in, the first one waits a moment for it
      if (x?.t === 'plot' || (x?.t === 'mark' && q.eye.k < 60) || !x) t.click = window.setTimeout(() => actR.current(x), 240); else actR.current(x)
    }
    const leave = () => { if (down.size) return; at.current = null; mark(null); place() }, no = (e: Event) => e.preventDefault()
    el.addEventListener('wheel', wheel, { passive: false }); el.addEventListener('pointerdown', start); el.addEventListener('pointermove', move); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up); el.addEventListener('pointerleave', leave); el.addEventListener('dragstart', no)
    return () => { el.removeEventListener('wheel', wheel); el.removeEventListener('pointerdown', start); el.removeEventListener('pointermove', move); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up); el.removeEventListener('pointerleave', leave); el.removeEventListener('dragstart', no) }
  }, [ready, land, mark, place, jumpIn])

  const key = (e: React.KeyboardEvent) => {
    const q = d.current
    if (!q || e.ctrlKey || e.metaKey || e.altKey) return
    const x = hotR.current, step = e.shiftKey ? { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key] : null
    if (e.key === '+' || e.key === '=') q.zoom(1.6); else if (e.key === '-') q.zoom(1 / 1.6); else if (e.key === '0' || e.key === 'Home') goTo(null)
    else if (e.key === 'Escape') {
      // first the panel at the side closes, then what is chosen here is forgotten, then one level out
      if (call.current.scene.chosen) return
      const p = q.place(); if (!call.current.onClear()) { if (q.z < 1.02) return; goTo(p.plot && q.eye.k > q.eyeOf(p.plot).k * 0.9 ? p.isle : null) }
    } else if (step) q.slide(step[0] * w * 0.3, step[1] * h * 0.3)
    else if (e.key.startsWith('Arrow')) {
      const unit = q.unit, { x: ex, y: ey, k } = q.aimed, near = 60 + w / k
      const l: (Rect & { hit: Hit })[] = unit === 'isle' ? land.isles.map(s => ({ x: s.x - s.r, y: s.y - s.r, w: s.r * 2, h: s.r * 2, hit: { t: 'isle', isle: s } })) : unit === 'plot' ? land.plots.map(p => ({ x: p.x - p.r, y: p.y - p.r, w: p.r * 2, h: p.r * 2, hit: { t: 'plot', plot: p } })) : land.marks.flatMap((_, i) => (Math.abs(land.x[i] - ex) < near && Math.abs(land.y[i] - ey) < near ? [{ x: land.x[i] - 0.5, y: land.y[i] - 0.4, w: 1, h: 0.8, hit: { t: 'mark' as const, mark: i } }] : []))
      const cur = l.find(r => same(r.hit, x)), next = cur ? beside(l, cur, e.key) : l.reduce<(typeof l)[number] | null>((a, b) => (!a || Math.hypot(b.x + b.w / 2 - ex, b.y + b.h / 2 - ey) < Math.hypot(a.x + a.w / 2 - ex, a.y + a.h / 2 - ey) ? b : a), null)
      if (next) { at.current = null; mark(next.hit, true); q.reveal({ x: next.x + next.w / 2, y: next.y + next.h / 2 }, 90) }
    } else if (e.key === 'Enter' && x) { if (x.t === 'isle') goTo(x.isle); else if (x.t === 'plot') goTo(x.plot); else act(x) }
    else return
    e.preventDefault(); e.stopPropagation()
  }
  const h1 = hot?.h, thing = h1?.t === 'mark' ? land.marks[h1.mark] : h1?.t === 'plot' ? h1.plot.of : null, note = h1?.t === 'flow' ? flowSay(h1.id) : h1?.t === 'label' ? h1.say : null, button = (t: string, icon: React.ReactNode, f: () => void) => <Btn small kind="ghost" title={t} aria-label={t} icon={icon} onClick={f} />
  useLayoutEffect(place, [hot, place])
  return (
    <div className="cm-frame">
      <div className={`cm-land${h1 && h1.t !== 'world' ? ' point' : ''}`} ref={useCallback((el: HTMLDivElement | null) => { host.current = el; box(el) }, [box])} role="group" tabIndex={0} onKeyDown={key} onBlur={() => { if (hot?.key) mark(null) }}
        aria-label="Map of the mod. Arrow keys go from one thing to the next, Enter goes in or opens it, plus and minus zoom, Shift with an arrow key moves the map, 0 shows all. The list beside it says the same in words.">
        {['flows', 'marks', 'names'].map((n, i) => <canvas key={n} ref={el => { layers.current[i] = el }} aria-hidden />)}
        {thing && <a ref={link} className="cm-spot" {...to(thing)} onClick={e => { if (!e.ctrlKey && !e.metaKey && !e.shiftKey) e.preventDefault() }} tabIndex={-1} aria-label={title(thing)} />}
        {note && <p className="cm-say">{note}</p>}
        <span className="unseen" role="status">{h1?.t === 'isle' ? `${h1.isle.system.name}, ${num(h1.isle.n)} functions and keys` : h1?.t === 'mark' ? `${say(land.marks[h1.mark])}. ${words(land.marks[h1.mark])}` : h1?.t === 'plot' ? `${title(h1.plot.of)}, ${num(h1.plot.n)} ${'keys' in h1.plot.of ? 'keys' : 'functions'}` : ''}</span>
      </div>
      <Foot end={<>{button('Closer (+)', <Plus size={14} />, () => d.current?.zoom(1.8))}{button('Farther (-)', <Minus size={14} />, () => d.current?.zoom(1 / 1.8))}{button('Show all (0)', <Maximize size={14} />, () => goTo(null))}</>}>{legend}</Foot>
    </div>
  )
}
