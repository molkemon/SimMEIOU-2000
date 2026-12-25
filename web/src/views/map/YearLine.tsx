import { ChevronFirst, ChevronLast, Pause, Play } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Politics } from '../../api/types'
import { dateWords, FIRST, landOf } from '../../lib/politics'
import { Btn, covered, Sel, useSize } from '../../ui/base'

const SPEED = [{ id: '450', label: 'Slow' }, { id: '180', label: 'Normal' }, { id: '70', label: 'Fast' }], H = 46
/** The years of a saved game. Of the past the save knows who owned what, and its culture and religion. The curve is the number of provinces of one country. */
export function YearLine({ p, year, onYear, tag, name }: { p: Politics | undefined; year: number | null; onYear: (y: number | null) => void; tag: string; name: string }) {
  const [ref, { w }] = useSize<HTMLDivElement>(), [play, setPlay] = useState(false), [speed, setSpeed] = useState('180')
  const last = p ? Math.floor(p.day / 10000) : FIRST, land = useMemo(() => (p ? landOf(p, tag) : []), [p, tag]), at = year ?? last, span = Math.max(1, last - FIRST), x = (y: number) => ((y - FIRST) / span) * w
  const set = (y: number) => { const n = Math.min(last, Math.max(FIRST, y)); onYear(n >= last ? null : n) }
  const step = useRef(set); step.current = set
  const toggle = () => { if (!play && at >= last) onYear(last > FIRST ? FIRST : null); setPlay(q => !q) }
  useEffect(() => {
    if (!play) return
    const t = setTimeout(() => (at >= last ? setPlay(false) : step.current(at + 1)), +speed)
    return () => clearTimeout(t)
  }, [play, at, last, speed])
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || covered() || /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test((e.target as HTMLElement).tagName)) return
      const act: Record<string, () => void> = { ' ': () => { e.preventDefault(); toggle() }, ArrowLeft: () => set(at - 1), ArrowRight: () => set(at + 1), Home: () => set(FIRST), End: () => onYear(null) }
      act[e.key]?.()
    }
    addEventListener('keydown', f)
    return () => removeEventListener('keydown', f)
  })
  const top = Math.max(1, ...land.map(l => l[1])), line = land.map(([y, n]) => `${x(y).toFixed(1)},${(H - 9 - (n / top) * (H - 15)).toFixed(1)}`).join(' ')
  const pick = (e: React.PointerEvent<HTMLDivElement>) => { const r = e.currentTarget.getBoundingClientRect(); set(Math.round(FIRST + ((e.clientX - r.left) / r.width) * span)) }
  const now = land.find(l => l[0] === at)?.[1] ?? 0, none = last <= FIRST
  return (
    <div className="time years">
      <Btn aria-label={play ? 'Pause' : 'Play the years'} title={none ? 'This campaign has only just begun' : 'Play the history of this campaign (Space)'} icon={play ? <Pause size={16} /> : <Play size={16} />} onClick={toggle} disabled={none} />
      <Btn small kind="ghost" aria-label="First year" title="First year (Home)" icon={<ChevronFirst size={16} />} disabled={none} onClick={() => set(FIRST)} />
      <Btn small kind="ghost" aria-label="The date of the save" title="The date of the save (End)" icon={<ChevronLast size={16} />} disabled={none} onClick={() => onYear(null)} />
      <div className="it"><b>{at}</b><small>{year == null ? 'date of the save' : `to ${last}`}</small></div>
      <div className="track" ref={ref} role="slider" tabIndex={0} aria-label="Year" aria-valuemin={FIRST} aria-valuemax={last} aria-valuenow={at}
        onPointerDown={e => { if (none) return; e.currentTarget.setPointerCapture(e.pointerId); setPlay(false); pick(e) }} onPointerMove={e => { if (e.buttons && !none) pick(e) }}>
        <svg width={w} height={H} aria-hidden>
          {land.filter(l => l[0] % 10 === 0).map(([y]) => <line key={y} className="grid" x1={x(y)} x2={x(y)} y1={H - 7} y2={H - 1} />)}
          {land.length > 1 && <polyline points={line} fill="none" stroke="var(--a)" strokeWidth={2.25} />}
          <line className="now" x1={x(at)} x2={x(at)} y1={0} y2={H} /><circle className="knob" cx={x(at)} cy={H - 6} r={5} />
        </svg>
      </div>
      <div className="world" title={p && `The save is from ${dateWords(p.date)}`}><small>Provinces of {name}</small><span><b>{now}</b></span></div>
      <Sel label="Speed" value={speed} onChange={setSpeed} options={SPEED} />
    </div>
  )
}
