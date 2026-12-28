import { Maximize, Minus, Plus } from 'lucide-react'
import { type ReactNode, type Ref, useCallback, useEffect, useImperativeHandle, useLayoutEffect, useRef } from 'react'
import { Btn } from '../../../ui/base'

export interface Cam { x: number; y: number; k: number }
export interface Area { x: number; y: number; w: number; h: number }
export interface StageRef { fit: (a?: Area, smooth?: boolean) => void; cam: () => Cam; /** Moves only as far as it takes to see this. */ reveal: (a: Area) => void }
export const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches
const ease = (t: number) => 1 - (1 - t) ** 3

/** The row below a picture. */
export const Foot = ({ children, end }: { children?: ReactNode; end?: ReactNode }) => <div className="cm-foot"><div className="cm-legend">{children}</div>{end && <div className="cm-zoom">{end}</div>}</div>

/** A plane to move and zoom: wheel, drag, buttons, + - 0 and the arrow keys. The children lie on it in their own pixels. */
export function Stage({ w, h, fitKey, label, children, over, min = 0.25, max = 3, most = 1.15, least = 0.8, pad = 18, ref, onEscape, home, foot, still = false }: {
  w: number; h: number; /** Another key: another picture, which is fitted again. */ fitKey: string; label: string; children?: ReactNode; /** Stays in place, above the plane. */ over?: ReactNode; min?: number; max?: number
  /** Limits of the size that a picture gets by itself. */ most?: number; least?: number; pad?: number; ref?: Ref<StageRef>; /** True: it did something with the key. */ onEscape?: () => boolean; /** The row below the picture: what its lines mean, or what can be done. */ foot?: ReactNode; /** When the frame becomes smaller the picture stays where it is and moves only as far as `home` needs. The wheel moves it, with Ctrl it zooms. */ still?: boolean; /** What to look at first when the whole does not fit. */ home?: Area
}) {
  const host = useRef<HTMLDivElement>(null), layer = useRef<HTMLDivElement>(null), cam = useRef<Cam>({ x: 0, y: 0, k: 1 }), raf = useRef(0), moved = useRef(false), last = useRef('')
  const put = useCallback((c: Cam) => { cam.current = c; if (layer.current) layer.current.style.transform = `translate(${c.x}px, ${c.y}px) scale(${c.k})` }, [])
  const glide = useCallback((to: Cam, smooth = true) => {
    cancelAnimationFrame(raf.current)
    const end = { x: Math.round(to.x), y: Math.round(to.y), k: to.k }, from = cam.current
    if (!smooth || calm()) return put(end)
    const t0 = performance.now(), step = (now: number) => { const t = Math.min(1, (now - t0) / 260), e = ease(t), k = from.k * (to.k / from.k) ** e, f = to.k === from.k ? e : (k - from.k) / (to.k - from.k); put(t < 1 ? { x: from.x + (to.x - from.x) * f, y: from.y + (to.y - from.y) * f, k } : end); if (t < 1) raf.current = requestAnimationFrame(step) }
    raf.current = requestAnimationFrame(step)
  }, [put])
  const target = useCallback((a: Area, lo: number, hi: number): Cam => {
    const el = host.current!, W = el.clientWidth, H = el.clientHeight, k = Math.min(hi, Math.max(lo, Math.min((W - pad * 2) / a.w, (H - pad * 2) / a.h)))
    return { k, x: a.w * k > W - pad ? pad - a.x * k : (W - a.w * k) / 2 - a.x * k, y: a.h * k > H - pad ? pad - a.y * k : (H - a.h * k) / 2 - a.y * k }
  }, [pad])
  const fit = useCallback((a?: Area, smooth = true, all = false) => {
    if (!host.current?.clientWidth) return
    if (a) return glide(target(a, least, most), smooth)
    const c = target({ x: 0, y: 0, w, h }, all ? min : least, most), W = host.current.clientWidth, H = host.current.clientHeight
    // too big for the frame: look at the part that matters, but show no empty edge
    if (still) { const f = (p: number, l: number, size: number) => (home ? Math.min(pad, Math.max(pad - p * c.k, size - 24 - (p + l) * c.k)) : pad); c.x = f(home?.x ?? 0, home?.w ?? 0, W); c.y = f(home?.y ?? 0, home?.h ?? 0, H) }
    else if (home && (w * c.k > W || h * c.k > H)) { const f = (p: number, l: number, size: number, all: number) => (all * c.k + pad * 2 <= size ? (size - all * c.k) / 2 : Math.min(pad, Math.max(size - pad - all * c.k, size / 2 - (p + l / 2) * c.k))); c.x = f(home.x, home.w, W, w); c.y = f(home.y, home.h, H, h) }
    glide(c, smooth)
  }, [w, h, least, most, min, pad, target, glide, home, still])
  const zoom = useCallback((f: number, px?: number, py?: number, smooth = false) => {
    const el = host.current!, c = cam.current, k = Math.min(max, Math.max(min, c.k * f)), x = px ?? el.clientWidth / 2, y = py ?? el.clientHeight / 2
    moved.current = true; glide({ k, x: x - ((x - c.x) * k) / c.k, y: y - ((y - c.y) * k) / c.k }, smooth)
  }, [min, max, glide])
  useImperativeHandle(ref, () => ({ fit: (a, s) => { moved.current = !!a; fit(a, s) }, cam: () => cam.current, reveal: a => {
    const el = host.current!, { x, y, k } = cam.current, m = 30, dx = a.x * k + x < m ? m - (a.x * k + x) : Math.min(0, el.clientWidth - m - ((a.x + a.w) * k + x)), dy = a.y * k + y < m ? m - (a.y * k + y) : Math.min(0, el.clientHeight - m - ((a.y + a.h) * k + y))
    if (dx || dy) { moved.current = true; glide({ k, x: x + dx, y: y + dy }) }
  } }), [fit, glide])
  const again = useRef(fit)
  again.current = fit
  useLayoutEffect(() => { const first = last.current === ''; last.current = fitKey; moved.current = false; again.current(undefined, !first) }, [fitKey])
  useLayoutEffect(() => { if (!moved.current) again.current(undefined, false) }, [w, h])
  useEffect(() => {
    const el = host.current!
    let W = el.clientWidth, H = el.clientHeight, down: { x: number; y: number; cx: number; cy: number; id: number; on: boolean } | null = null, eat = false
    const size = new ResizeObserver(() => { if (el.clientWidth === W && el.clientHeight === H) return; W = el.clientWidth; H = el.clientHeight; if (moved.current) put({ ...cam.current }); else again.current(undefined, false) })
    const wheel = (e: WheelEvent) => { if ((e.target as Element).closest?.('[data-scroll]')) return; e.preventDefault(); const b = el.getBoundingClientRect(), u = e.deltaMode ? 24 : 1; if (still && !e.ctrlKey && !e.metaKey) { const c = cam.current, f = (v: number, size: number, all: number) => Math.min(pad, Math.max(Math.min(pad, size - pad - all * c.k), v)); moved.current = true; return put({ k: c.k, x: f(c.x - (e.shiftKey ? e.deltaY : e.deltaX) * u, el.clientWidth, w), y: f(c.y - (e.shiftKey ? 0 : e.deltaY) * u, el.clientHeight, h) }) } zoom(Math.exp(-Math.max(-240, Math.min(240, e.deltaY * (e.deltaMode ? 24 : 1))) * 0.0016), e.clientX - b.left, e.clientY - b.top) }
    const start = (e: PointerEvent) => { if (e.button > 1 || (e.target as Element).closest?.('[data-still]')) return; eat = false; down = { x: e.clientX, y: e.clientY, cx: cam.current.x, cy: cam.current.y, id: e.pointerId, on: false } }
    const move = (e: PointerEvent) => {
      if (!down || e.pointerId !== down.id) return
      const dx = e.clientX - down.x, dy = e.clientY - down.y
      if (!down.on) { if (Math.hypot(dx, dy) < 5) return; down.on = true; cancelAnimationFrame(raf.current); el.setPointerCapture(down.id); el.classList.add('drag') }
      moved.current = true; put({ ...cam.current, x: down.cx + dx, y: down.cy + dy })
    }
    const up = () => { if (down?.on) { eat = true; setTimeout(() => { eat = false }, 0); el.classList.remove('drag') } down = null }
    const click = (e: MouseEvent) => { if (eat) { e.preventDefault(); e.stopPropagation(); eat = false } }, hold = (e: DragEvent) => e.preventDefault()
    size.observe(el); el.addEventListener('wheel', wheel, { passive: false }); el.addEventListener('pointerdown', start); el.addEventListener('pointermove', move); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up); el.addEventListener('click', click, true); el.addEventListener('dragstart', hold)
    return () => { size.disconnect(); cancelAnimationFrame(raf.current); el.removeEventListener('wheel', wheel); el.removeEventListener('pointerdown', start); el.removeEventListener('pointermove', move); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up); el.removeEventListener('click', click, true); el.removeEventListener('dragstart', hold) }
  }, [put, zoom, still, pad, w, h])
  const key = (e: React.KeyboardEvent) => {
    if (e.ctrlKey || e.metaKey || e.altKey || (e.target as Element).closest('input, select, textarea')) return
    if (e.key === 'Escape') { if (onEscape?.()) { e.preventDefault(); e.stopPropagation() } return }
    if (e.key === '+' || e.key === '=') zoom(1.3, undefined, undefined, true)
    else if (e.key === '-') zoom(1 / 1.3, undefined, undefined, true)
    else if (e.key === '0') { moved.current = false; fit(undefined, true, true) }
    else if (e.target === e.currentTarget && e.key.startsWith('Arrow') && !e.defaultPrevented) { const c = cam.current, d = 90; moved.current = true; glide({ k: c.k, x: c.x + (e.key === 'ArrowLeft' ? d : e.key === 'ArrowRight' ? -d : 0), y: c.y + (e.key === 'ArrowUp' ? d : e.key === 'ArrowDown' ? -d : 0) }) }
    else return
    e.preventDefault(); e.stopPropagation()
  }
  return (
    <div className="cm-frame">
      <div className="cm-stage" ref={host} role="group" aria-label={label} tabIndex={0} onKeyDown={key}>
        <div className="cm-plane" ref={layer} style={{ width: w, height: h }}>{children}</div>
        {over}
      </div>
      <Foot end={<><Btn small kind="ghost" title="Closer (+)" aria-label="Closer" icon={<Plus size={14} />} onClick={() => zoom(1.35, undefined, undefined, true)} /><Btn small kind="ghost" title="Farther (-)" aria-label="Farther" icon={<Minus size={14} />} onClick={() => zoom(1 / 1.35, undefined, undefined, true)} /><Btn small kind="ghost" title="Show all (0)" aria-label="Show all" icon={<Maximize size={14} />} onClick={() => { moved.current = false; fit(undefined, true, true) }} /></>}>{foot}</Foot>
    </div>
  )
}
