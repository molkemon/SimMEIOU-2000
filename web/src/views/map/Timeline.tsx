import { ChevronFirst, ChevronLast, Pause, Play } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { fmt, steady } from '../../lib/format'
import type { Lengths } from '../../lib/lengths'
import type { Side } from '../../state/data'
import type { SeriesOut } from '../../state/series'
import { Btn, covered, Sel, useSize } from '../../ui/base'

const SPEED = [{ id: '1000', label: 'Slow' }, { id: '450', label: 'Normal' }, { id: '160', label: 'Fast' }], H = 46
interface Props { side: Side | undefined; iter: number | null; onIter: (i: number | null) => void; a?: SeriesOut; b?: SeriesOut; /** World values without a course: those of the end. */ ends?: [number | undefined, number | undefined]; title: string; /** Where the two runs stand. */ at?: Lengths | null; onNear?: (iters: number[]) => void }
/** Iteration slider above the world course of the measure, for both runs. */
export function Timeline({ side, iter, onIter, a, b, ends, title, onNear, at: both }: Props) {
  const [ref, { w }] = useSize<HTMLDivElement>(), [play, setPlay] = useState(false), [speed, setSpeed] = useState('450'), fn = useRef(onIter)
  fn.current = onIter
  const its = side?.iters ?? [], last = its[its.length - 1] ?? 0, at = iter ?? last, idx = its.reduce((k, v, i) => (Math.abs(v - at) < Math.abs(its[k] - at) ? i : k), 0)
  const step = (d: number) => { const n = its[Math.min(its.length - 1, Math.max(0, idx + d))]; if (n != null) fn.current(n === last ? null : n) }
  const toggle = () => { if (!play && idx >= its.length - 1) fn.current(its[0] ?? null); setPlay(p => !p) }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (play || idx < its.length - 1) onNear?.(its.slice(idx + 1, idx + 5)) }, [idx, play])
  useEffect(() => {
    if (!play) return
    const end = idx >= its.length - 1, t = setTimeout(() => (end ? setPlay(false) : step(1)), end ? 300 : +speed)
    return () => clearTimeout(t)
  })
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || covered() || /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test((e.target as HTMLElement).tagName)) return
      const act: Record<string, () => void> = { ' ': () => { e.preventDefault(); toggle() }, ArrowLeft: () => step(-1), ArrowRight: () => step(1), Home: () => step(-1e6), End: () => fn.current(null) }
      act[e.key]?.()
    }
    addEventListener('keydown', f)
    return () => removeEventListener('keydown', f)
  })
  const lines = useMemo(() => {
    const s = [a, b].map(o => { const v = o?.byId.get('world'); return v ? { x: o!.x, v } : null })
    let lo = Infinity, hi = -Infinity
    for (const l of s) l?.v.forEach(v => { if (Number.isFinite(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v) } })
    // two runs that are nearly the same must look so: the height stands for at least 2 % of the value
    ;[lo, hi] = steady(lo, hi, 0.02)
    return s.map(l => l && Array.from(l.v, (v, i) => (Number.isFinite(v) ? `${((l.x[i] / (last || 1)) * w).toFixed(1)},${(H - 9 - ((v - lo) / (hi - lo || 1)) * (H - 15)).toFixed(1)}` : '')).filter(Boolean).join(' '))
  }, [a, b, w, last])
  const val = (o?: SeriesOut) => { const v = o?.byId.get('world'); if (!v || !o) return null; return v[o.x.reduce((k, x, j) => (Math.abs(x - at) < Math.abs(o.x[k] - at) ? j : k), 0)] }
  const pick = (e: React.PointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect(), v = ((e.clientX - r.left) / r.width) * last, n = its.reduce((k, x) => (Math.abs(x - v) < Math.abs(k - v) ? x : k), its[0] ?? 0)
    if (n !== at) onIter(n === last ? null : n)
  }
  if (!side) return null
  const x = (at / (last || 1)) * w, end = iter == null || at === last, va = val(a) ?? (end ? ends?.[0] : null), vb = val(b) ?? (end ? ends?.[1] : null)
  return (
    <div className="time">
      <Btn aria-label={play ? 'Pause' : 'Play the iterations'} title="Play (Space)" icon={play ? <Pause size={16} /> : <Play size={16} />} onClick={toggle} disabled={its.length < 2} />
      <Btn small kind="ghost" aria-label="First iteration" title="First iteration (Home)" icon={<ChevronFirst size={16} />} onClick={() => onIter(its[0])} />
      <Btn small kind="ghost" aria-label="Last iteration" title="Last iteration (End)" icon={<ChevronLast size={16} />} onClick={() => onIter(null)} />
      <div className="it"><b>{at}</b><small>of {side.run.iters}</small></div>
      <div className="track" ref={ref} role="slider" tabIndex={0} aria-label="Iteration" aria-valuemin={its[0] ?? 0} aria-valuemax={last} aria-valuenow={at}
        onPointerDown={e => { e.currentTarget.setPointerCapture(e.pointerId); setPlay(false); pick(e) }} onPointerMove={e => { if (e.buttons) pick(e) }}>
        <svg width={w} height={H} aria-hidden>
          {its.length < 90 && its.map(i => <line key={i} className="grid" x1={(i / (last || 1)) * w} x2={(i / (last || 1)) * w} y1={H - 7} y2={H - 1} />)}
          {lines[0] && <polyline points={lines[0]} fill="none" stroke="var(--a)" strokeWidth={2.25} />}
          {lines[1] && <polyline points={lines[1]} fill="none" stroke="var(--b)" strokeWidth={1.5} strokeDasharray="5 3" />}
          <line className="now" x1={x} x2={x} y1={0} y2={H} /><circle className="knob" cx={x} cy={H - 6} r={5} />
        </svg>
      </div>
      <div className="world"><small title={`World: ${title}\nAll land, averages weighted by people`}>World: {title}</small><span>{va == null && vb == null && <b>–</b>}{va != null && <b><i className="ka" />{fmt(va)}{both?.uneven && <small> at {both.a}</small>}</b>}{vb != null && <b><i className="kb" />{fmt(vb)}{both?.uneven && <small> at {both.b}</small>}</b>}</span></div>
      <Sel label="Speed" value={speed} onChange={setSpeed} options={SPEED} />
    </div>
  )
}
