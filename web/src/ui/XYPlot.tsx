import { useEffect, useMemo, useRef, useState } from 'react'
import { fmt } from '../lib/format'
import { linearTicks, logTicks } from '../lib/scales'
import { cx, useSize } from './base'

export interface Dots { id: string; name: string; color: string; x: ArrayLike<number>; y: ArrayLike<number>; names?: (i: number) => string; kind?: 'dots' | 'area'; keep?: Uint8Array | null; /** Range of x, drawn as a bar. */ xLow?: ArrayLike<number>; xHigh?: ArrayLike<number> }
const M = { l: 58, r: 16, t: 10, b: 38 }
export function extent(a: ArrayLike<number>[], log: boolean): [number, number] {
  let lo = Infinity, hi = -Infinity
  for (const s of a) for (let i = 0; i < s.length; i++) { const v = s[i]; if (!Number.isFinite(v) || (log && v <= 0)) continue; if (v < lo) lo = v; if (v > hi) hi = v }
  if (lo > hi) return log ? [1, 10] : [0, 1]
  if (log) return [lo / 1.15, hi * 1.15]
  const p = (hi - lo || 1) * 0.04
  return [lo >= 0 && lo < hi * 0.3 ? 0 : lo - p, hi + p]
}
interface Props { series: Dots[]; height: number; xLog?: boolean; yLog?: boolean; xLabel: string; yLabel: string; label: string; onPick?: (series: string, i: number) => void; marked?: (i: number) => boolean; lines?: { x0: number; y0: number; x1: number; y1: number; color: string }[]; /** Both axes have the same range. */ square?: boolean }
/** Thousands of points on a canvas, with the nearest one under the pointer named. */
export function XYPlot({ series, height, xLog = false, yLog = false, xLabel, yLabel, label, onPick, marked, lines, square }: Props) {
  const [ref, { w }] = useSize<HTMLDivElement>(), cv = useRef<HTMLCanvasElement>(null), [at, setAt] = useState<{ s: Dots; i: number } | null>(null), W = Math.max(50, w - M.l - M.r), H = height - M.t - M.b
  const g = useMemo(() => {
    const ex = extent(series.flatMap(s => [s.x, ...(square ? [s.y] : [])]), xLog), [x0, x1] = ex, [y0, y1] = square ? ex : extent(series.map(s => s.y), yLog), f = (v: number, a: number, b: number, l: boolean) => (l ? (Math.log(v) - Math.log(a)) / (Math.log(b) - Math.log(a) || 1) : (v - a) / (b - a || 1))
    return { X: (v: number) => M.l + f(v, x0, x1, xLog) * W, Y: (v: number) => M.t + (1 - f(v, y0, y1, yLog)) * H, tx: xLog ? logTicks(x0, x1, 7) : linearTicks(x0, x1, Math.max(3, W / 90)), ty: yLog ? logTicks(y0, y1, 5) : linearTicks(y0, y1, Math.max(3, H / 48)), y0 }
  }, [series, xLog, yLog, W, H, square])
  useEffect(() => {
    const c = cv.current
    if (!c || !w) return
    const k = devicePixelRatio || 1, x = c.getContext('2d')!, css = getComputedStyle(c), col = (s: string) => (s.startsWith('var(') ? css.getPropertyValue(s.slice(4, -1)) : s)
    c.width = w * k; c.height = height * k; x.scale(k, k)
    for (const s of series) {
      x.fillStyle = x.strokeStyle = col(s.color)
      if (s.kind === 'area') {
        x.beginPath(); const n = s.x.length, base = g.Y(Math.max(0, g.y0)); x.moveTo(g.X(s.x[0]), base)
        for (let i = 0; i < n; i++) { x.lineTo(g.X(s.x[i]), g.Y(s.y[i])); if (i < n - 1) x.lineTo(g.X(s.x[i + 1]), g.Y(s.y[i])) }
        x.lineTo(g.X(s.x[n - 1]), base); x.globalAlpha = 0.12; x.fill(); x.globalAlpha = 1; x.lineWidth = 2; x.stroke(); continue
      }
      const many = s.x.length > 1500, r = many ? 2.3 : s.x.length > 300 ? 3 : 4
      for (const pass of [0, 1]) for (let i = 0; i < s.x.length; i++) {
        const a = s.x[i], b = s.y[i], m = !!marked?.(i)
        if (!Number.isFinite(a) || !Number.isFinite(b) || (xLog && a <= 0) || (yLog && b <= 0) || m !== !!pass) continue
        x.globalAlpha = m ? 1 : s.keep && !s.keep[i] ? 0.07 : many ? 0.5 : 0.75
        if (s.xLow && s.xHigh) { const a0 = Math.max(M.l, g.X(Math.max(s.xLow[i], xLog ? 1e-9 : -Infinity))), a1 = Math.min(M.l + W, g.X(s.xHigh[i])); x.globalAlpha = 0.35; x.lineWidth = 1.2; x.strokeStyle = col(s.color); x.beginPath(); x.moveTo(a0, g.Y(b)); x.lineTo(a1, g.Y(b)); x.stroke(); x.globalAlpha = 0.85 }
        x.beginPath(); x.arc(g.X(a), g.Y(b), m ? r + 2.5 : r, 0, 7); x.fill()
        if (m) { x.lineWidth = 1.5; x.strokeStyle = col('var(--ink)'); x.stroke() }
      }
      x.globalAlpha = 1
    }
  })
  const find = (e: React.PointerEvent) => {
    const r = cv.current!.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top
    let best: { s: Dots; i: number } | null = null, d = 26 ** 2
    for (const s of series) if (s.kind !== 'area') for (let i = 0; i < s.x.length; i++) { const q = (g.X(s.x[i]) - px) ** 2 + (g.Y(s.y[i]) - py) ** 2; if (q < d) { d = q; best = { s, i } } }
      else { const i = Array.from(s.x).findIndex((v, k) => px >= g.X(v) && k + 1 < s.x.length && px < g.X(s.x[k + 1])); if (i >= 0 && !best) best = { s, i } }
    setAt(best)
  }
  const area = at?.s.kind === 'area'
  return (
    <div className={cx('plot', 'xy', at && onPick && 'hit')} ref={ref} style={{ height }}>
      {w > 0 && <><svg width={w} height={height} aria-hidden style={{ position: 'absolute' }}>
        {g.ty.map(t => <g key={t}><line className="grid" x1={M.l} x2={M.l + W} y1={g.Y(t)} y2={g.Y(t)} /><text className="tick" x={M.l - 7} y={g.Y(t)} textAnchor="end" dominantBaseline="central">{fmt(t)}</text></g>)}
        {g.tx.map(t => <text key={t} className="tick" x={g.X(t)} y={M.t + H + 15} textAnchor="middle">{fmt(t)}</text>)}
        <line className="axis" x1={M.l} x2={M.l + W} y1={M.t + H} y2={M.t + H} />
        <text className="tick" x={M.l + W / 2} y={height - 4} textAnchor="middle">{xLabel}</text><text className="tick" transform={`translate(11 ${M.t + H / 2}) rotate(-90)`} textAnchor="middle">{yLabel}</text>
        {lines?.map((l, i) => <line key={i} x1={g.X(l.x0)} y1={g.Y(l.y0)} x2={g.X(l.x1)} y2={g.Y(l.y1)} stroke={l.color} strokeWidth={1.5} strokeDasharray="6 4" />)}
      </svg>
        <canvas ref={cv} style={{ width: w, height, position: 'absolute' }} role="img" aria-label={label} onPointerMove={find} onPointerDown={find} onPointerLeave={() => setAt(null)} onClick={() => { if (at && !area) onPick?.(at.s.id, at.i) }} />
        {at && !area && <i className="halo" style={{ left: g.X(at.s.x[at.i]), top: g.Y(at.s.y[at.i]) }} />}
        {at && <div className="ctip" style={{ left: g.X(at.s.x[at.i]) > w / 2 ? undefined : g.X(at.s.x[at.i]) + 14, right: g.X(at.s.x[at.i]) > w / 2 ? w - g.X(at.s.x[at.i]) + 14 : undefined, top: area ? 8 : Math.max(0, Math.min(height - 80, g.Y(at.s.y[at.i]) - 20)) }}>
          {area ? <><small>{fmt(at.s.x[at.i])} to {fmt(at.s.x[at.i + 1])}</small>{series.map(s => <div key={s.id}><i style={{ color: s.color }} /><b>{fmt(s.y[at.i])}</b><span>{s.name}</span></div>)}</>
            : <><strong>{at.s.names?.(at.i)}</strong>{series.length > 1 && <small>{at.s.name}</small>}<div><b>{fmt(at.s.x[at.i], 4)}</b><span>{xLabel}</span></div><div><b>{fmt(at.s.y[at.i], 4)}</b><span>{yLabel}</span></div></>}
        </div>}</>}
    </div>
  )
}
