import { useMemo, useState } from 'react'
import type { HistorySource, Observation } from '../../api/types'
import { fmt } from '../../lib/format'
import { seriesColor } from '../../lib/palettes'
import { linearTicks } from '../../lib/scales'
import { years } from '../../state/history'
import { isDark } from '../../state/store'
import { cx, useSize } from '../../ui/base'

const M = { l: 56, r: 18, t: 12, b: 24 }, START = 1356.99
export interface SimPoint { id: string; name: string; color: string; value: number }
/** All sources about one place over the centuries, with their ranges, and the sim at its own date. */
export function TimeLine({ obs, sims, sources, unit, height = 340, sel, onSel }: { obs: Observation[]; sims: SimPoint[]; sources: Map<string, HistorySource>; unit?: string; height?: number; sel?: string; onSel?: (id: string) => void }) {
  const [ref, { w }] = useSize<HTMLDivElement>(), dark = isDark(), [at, setAt] = useState<Observation | null>(null), src = useMemo(() => [...new Set(obs.map(o => o.source))].sort(), [obs]), col = (s: string) => seriesColor(src.indexOf(s) + 2, dark) // the first two colours belong to run A and run B
  const ys = [...obs.flatMap(o => [o.low, o.best, o.high]), ...sims.map(s => s.value)].filter((v): v is number => v != null && Number.isFinite(v)), xs = [...obs.flatMap(o => [o.year, o.year_to ?? o.year]), START]
  if (!ys.length) return <p className="nomatch">No numbers for this place.</p>
  const lo = Math.min(0, ...ys), hi = Math.max(...ys) * 1.06 || 1, x0 = Math.min(...xs) - 15, x1 = Math.max(...xs) + 15, W = Math.max(50, w - M.l - M.r), H = height - M.t - M.b, X = (v: number) => M.l + ((v - x0) / (x1 - x0)) * W, Y = (v: number) => M.t + (1 - (v - lo) / (hi - lo)) * H, mid = (o: Observation) => (o.year + (o.year_to ?? o.year)) / 2
  const tip = at && { x: X(mid(at)), y: Y(at.best ?? at.high ?? at.low ?? 0) }
  return (
    <figure className="chart">
      <div className="plot" ref={ref} style={{ height }}>
        {w > 0 && <svg width={w} height={height} role="img" aria-label="Sources over time">
          {linearTicks(lo, hi, Math.max(3, H / 48)).map(t => <g key={t}><line className="grid" x1={M.l} x2={M.l + W} y1={Y(t)} y2={Y(t)} /><text className="tick" x={M.l - 7} y={Y(t)} textAnchor="end" dominantBaseline="central">{fmt(t)}</text></g>)}
          {linearTicks(x0, x1, Math.max(3, W / 90)).map(t => <text key={t} className="tick" x={X(t)} y={height - 6} textAnchor="middle">{t}</text>)}
          <line className="axis" x1={M.l} x2={M.l + W} y1={M.t + H} y2={M.t + H} />
          <line className="mark" x1={X(START)} x2={X(START)} y1={M.t} y2={M.t + H} strokeDasharray="6 4" />
          {src.map(s => { const l = obs.filter(o => o.source === s && o.best != null).sort((a, b) => mid(a) - mid(b)); return l.length > 1 && <polyline key={s} points={l.map(o => `${X(mid(o))},${Y(o.best!)}`).join(' ')} fill="none" stroke={col(s)} strokeWidth={1.5} opacity={0.45} /> })}
          {obs.map(o => { const x = X(mid(o)), c = col(o.source), on = o.id === sel || o === at; return (
            <g key={o.id} className="ob" onPointerEnter={() => setAt(o)} onPointerLeave={() => setAt(null)} onClick={() => onSel?.(o.id)}>
              <rect x={x - 12} y={M.t} width={24} height={H} fill="transparent" />
              {o.low != null && o.high != null && <><line x1={x} x2={x} y1={Y(o.low)} y2={Y(o.high)} stroke={c} strokeWidth={on ? 3 : 2} /><path d={`M${x - 4} ${Y(o.low)}h8M${x - 4} ${Y(o.high)}h8`} stroke={c} strokeWidth={on ? 3 : 2} /></>}
              {o.year_to != null && <line x1={X(o.year)} x2={X(o.year_to)} y1={Y(o.best ?? o.low ?? 0)} y2={Y(o.best ?? o.low ?? 0)} stroke={c} strokeWidth={1.5} />}
              {o.best != null && <circle cx={x} cy={Y(o.best)} r={on ? 6.5 : 4.5} fill={c} className="ring" />}
            </g>) })}
          {sims.map(s => <path key={s.id} d={`M${X(START)} ${Y(s.value) - 8}l8 8l-8 8l-8 -8z`} fill={s.color} className="ring"><title>{`${s.name}: ${fmt(s.value, 4)}`}</title></path>)}
        </svg>}
        {at && tip && <div className="ctip" style={{ left: tip.x > w / 2 ? undefined : tip.x + 14, right: tip.x > w / 2 ? w - tip.x + 14 : undefined, top: Math.max(0, Math.min(height - 84, tip.y - 30)) }}><small>{years(at)}</small><div><b>{fmt(at.best)}</b><span>{at.low != null && `${fmt(at.low)} to ${fmt(at.high)}`} {at.unit ?? unit}</span></div><small>{sources.get(at.source)?.title ?? at.source}, confidence {at.confidence}</small></div>}
      </div>
      <div className="legend">{src.map(s => <span className="lk" key={s}><i style={{ color: col(s) }} />{sources.get(s)?.title ?? s}</span>)}{sims.map(s => <span className={cx('lk')} key={s.id}><u className="dia" style={{ background: s.color }} />{s.name}, end of 1356</span>)}</div>
    </figure>
  )
}
