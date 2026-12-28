import { Table2 } from 'lucide-react'
import { type ReactNode, useId, useMemo, useRef, useState } from 'react'
import { axis, fmt, full, signedPct, steady } from '../lib/format'
import { change } from '../lib/movers'
import { linearTicks, logTicks } from '../lib/scales'
import { store } from '../state/store'
import { Btn, cx, useSize } from './base'

export interface Line { id: string; name: string; color: string; values: (number | null)[]; x?: number[]; /** true: dashed, or the lengths of the dashes. */ dash?: boolean | string; thin?: boolean; /** Band around the line: the spread of the single runs. */ band?: { lo: ArrayLike<number>; hi: ArrayLike<number> }
  /** Lines of one group share a legend entry, which carries the name of the first. */
  group?: string }
/** A level from outside the sim, for example a historical source: line and range over the whole width. */
export interface Level { id: string; label: string; title?: string; lo?: number | null; best?: number | null; hi?: number | null }
const dashes = (l: Line) => (l.dash === true ? '5 4' : l.dash || undefined)
/** The line as it is drawn, for legends: colour, pattern and weight. */
export const LineKey = ({ l }: { l: Pick<Line, 'color' | 'dash' | 'thin'> }) => <svg className="lkey" width={26} height={8} aria-hidden><line x1={1} x2={25} y1={4} y2={4} stroke={l.color} strokeWidth={l.thin ? 1.75 : 2.5} strokeDasharray={dashes(l as Line)} strokeLinecap={l.dash ? 'butt' : 'round'} /></svg>
/** The iteration under the pointer, shared by all charts on the page. */
export const cursor = store({ x: null as number | null, from: '' })
const M = { l: 48, r: 14, t: 10, b: 22 }
export const asPercent = (v: number | null | undefined, digits = 3) => (v == null ? '–' : `${fmt(v * 100, digits)}%`)

function nearest(xs: number[], x: number) {
  let a = 0, b = xs.length - 1
  while (b - a > 1) { const m = (a + b) >> 1; if (xs[m] <= x) a = m; else b = m }
  return Math.abs(xs[b] - x) < Math.abs(xs[a] - x) ? b : a
}
interface Props { x: number[]; lines: Line[]; height?: number; log?: boolean; format?: (v: number | null | undefined, digits?: number) => string; range?: [number, number] | null; onRange?: (r: [number, number] | null) => void; mark?: number | null; onPick?: (x: number) => void; legend?: boolean; ends?: boolean; title?: ReactNode; sub?: ReactNode; tools?: ReactNode; label: string; xLabel?: string; dim?: boolean; levels?: Level[] }
/** Lines over iterations. Drag picks a range, double click shows all, the crosshair is shared between charts. */
export function LineChart({ x, lines, height = 200, log, format = fmt, range, onRange, mark, onPick, legend = true, ends, title, sub, tools, label, xLabel = 'Iteration', dim, levels }: Props) {
  const [ref, { w }] = useSize<HTMLDivElement>(), id = useId(), [off, setOff] = useState<ReadonlySet<string>>(new Set()), [table, setTable] = useState(false), [drag, setDrag] = useState<[number, number] | null>(null), [focus, setFocus] = useState<string | null>(null)
  const [py, setPy] = useState<number | null>(null)
  const cur = cursor.use(), svg = useRef<SVGSVGElement>(null), key = (l: Line) => l.group ?? l.id, shown = lines.filter(l => !off.has(key(l))), entries = lines.filter((l, i) => lines.findIndex(o => key(o) === key(l)) === i), named = ends && shown.filter(l => !(l.thin && l.group)).length <= 14, right = named ? 96 : M.r
  const W = Math.max(60, w - M.l - right), H = height - M.t - M.b
  const all = useMemo(() => [...new Set(lines.flatMap(l => l.x ?? x))].sort((p, q) => p - q), [lines, x])
  const x0 = range?.[0] ?? all[0] ?? 0, x1 = range?.[1] ?? all[all.length - 1] ?? 1
  const { lo, hi, ticks } = useMemo(() => {
    let lo = Infinity, hi = -Infinity
    for (const l of shown) { const xs = l.x ?? x; l.values.forEach((v, i) => { if (v == null || !Number.isFinite(v) || xs[i] < x0 || xs[i] > x1 || (log && v <= 0)) return; if (v < lo) lo = v; if (v > hi) hi = v }) }
    for (const l of shown) if (l.band) for (const e of [l.band.lo, l.band.hi]) for (let i = 0; i < e.length; i++) { const v = e[i], z = (l.x ?? x)[i]; if (!Number.isFinite(v) || z < x0 || z > x1 || (log && v <= 0)) continue; if (v < lo) lo = v; if (v > hi) hi = v }
    for (const l of levels ?? []) for (const v of [l.lo, l.best, l.hi]) if (v != null && Number.isFinite(v) && (!log || v > 0)) { if (v < lo) lo = v; if (v > hi) hi = v }
    if (lo > hi) return { lo: 0, hi: 1, ticks: [] as number[] }
    if (log) { lo /= 1.06; hi *= 1.06; return { lo, hi, ticks: logTicks(lo, hi, 5) } }
    if (lo > 0 && lo < hi * 0.4) lo = 0; else if (hi < 0 && hi > lo * 0.4) hi = 0; else [lo, hi] = steady(lo, hi)
    const p = (hi - lo || Math.abs(hi) || 1) * 0.06; if (lo !== 0) lo -= p; if (hi !== 0) hi += p
    const n = Math.max(2, Math.round(H / 42)), t = linearTicks(lo, hi, n)
    return { lo, hi, ticks: t.length > 1 ? t : linearTicks(lo, hi, n * 2) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lines, off, x0, x1, log, x, H, levels])
  const tick = useMemo(() => axis(ticks, format), [ticks, format])
  const X = (v: number) => M.l + ((v - x0) / (x1 - x0 || 1)) * W, Y = (v: number) => M.t + H - (log ? (Math.log(v) - Math.log(lo)) / (Math.log(hi) - Math.log(lo) || 1) : (v - lo) / (hi - lo || 1)) * H
  /** Run A lies wider below run B: where both are the same, both can be seen. */
  const under = (l: Line) => l.color === 'var(--a)' && shown.some(o => o.color === 'var(--b)')
  const path = (l: Line) => { const xs = l.x ?? x; let d = '', pen = false; l.values.forEach((v, i) => { if (v == null || !Number.isFinite(v) || (log && v <= 0)) { pen = false; return } d += `${pen ? 'L' : 'M'}${X(xs[i]).toFixed(1)} ${Y(v).toFixed(1)}`; pen = true }); return d }
  const area = (l: Line) => { const xs = l.x ?? x, b = l.band!, ok = xs.map((_, i) => i).filter(i => Number.isFinite(b.lo[i]) && Number.isFinite(b.hi[i]) && (!log || b.lo[i] > 0)); return ok.length ? `M${ok.map(i => `${X(xs[i]).toFixed(1)} ${Y(b.hi[i]).toFixed(1)}`).join('L')}L${ok.reverse().map(i => `${X(xs[i]).toFixed(1)} ${Y(b.lo[i]).toFixed(1)}`).join('L')}Z` : '' }
  const hx = cur.x != null && cur.x >= x0 && cur.x <= x1 && all.length ? all[nearest(all, cur.x)] : null, own = cur.from === id
  const rows = hx == null ? [] : shown.map(l => ({ l, v: l.values[nearest(l.x ?? x, hx)] })).filter(r => r.v != null).sort((p, q) => q.v! - p.v!)
  // A and B of one thing stand in one line, so that nothing has to be left out
  const pairs = useMemo(() => { const m = new Map<string, { a?: (typeof rows)[number]; b?: (typeof rows)[number] }>(); for (const r of rows) { const k = r.l.group ?? r.l.id, o = m.get(k) ?? m.set(k, {}).get(k)!; if (r.l.thin && r.l.group) o.b = r; else o.a = r } return [...m].map(([k, o]) => ({ k, ...o })) }, [rows]), two = pairs.length > 1 && pairs.some(p => p.a && p.b)
  const closest = own && py != null && rows.length > 1 ? rows.reduce((p, q) => (Math.abs(Y(q.v!) - py) < Math.abs(Y(p.v!) - py) ? q : p)) : null, lead = focus ?? (closest && Math.abs(Y(closest.v!) - py!) < 14 ? key(closest.l) : null)
  const toX = (e: React.PointerEvent) => { const r = svg.current!.getBoundingClientRect(); return Math.min(x1, Math.max(x0, x0 + ((e.clientX - r.left - M.l) / W) * (x1 - x0))) }
  const labels = named && !table ? (() => { const l = shown.filter(s => !(s.thin && s.group)).map(s => { const i = s.values.findLastIndex((v, k) => v != null && (s.x ?? x)[k] <= x1); return { s, y: i < 0 || s.values[i] == null ? NaN : Y(s.values[i]!) } }).filter(o => Number.isFinite(o.y)).sort((a, b) => a.y - b.y); for (let i = 1; i < l.length; i++) l[i].y = Math.max(l[i].y, l[i - 1].y + 13); const over = (l.at(-1)?.y ?? 0) - (M.t + H + 6); if (over > 0) for (let i = l.length - 1; i >= 0; i--) l[i].y = Math.min(l[i].y, i === l.length - 1 ? M.t + H + 6 : l[i + 1].y - 13); return l })() : []
  return (
    <figure className={cx('chart', dim && 'dim')}>
      {(title || tools) && <figcaption><div><b>{title}</b>{sub && <small>{sub}</small>}</div><span className="tools">{tools}<Btn small kind="ghost" on={table} aria-label="Show as table" title="Show as table" icon={<Table2 size={14} />} onClick={() => setTable(t => !t)} /></span></figcaption>}
      <div ref={ref} style={{ height }} className="plot">
        {table ? (
          <div className="ctable"><table><thead><tr><th>{xLabel}</th>{shown.map(l => <th key={l.id}>{l.name}</th>)}</tr></thead><tbody>{all.filter(v => v >= x0 && v <= x1).map(v => <tr key={v}><th>{v}</th>{shown.map(l => { const xs = l.x ?? x, i = xs.indexOf(v); return <td key={l.id}>{i < 0 ? '' : format === fmt ? full(l.values[i]) : format(l.values[i])}</td> })}</tr>)}</tbody></table></div>
        ) : w > 0 && (
          <svg ref={svg} width={w} height={height} role="img" aria-label={label} style={{ touchAction: 'pan-y' }}
            onPointerMove={e => { const v = toX(e); setPy(e.clientY - svg.current!.getBoundingClientRect().top); cursor.set({ x: v, from: id }); if (drag) setDrag([drag[0], v]) }} onPointerLeave={() => { if (!drag) cursor.set({ x: null, from: '' }) }}
            onPointerDown={e => { if (e.button) return; if (onRange && e.pointerType !== 'touch') { svg.current!.setPointerCapture(e.pointerId); const v = toX(e); setDrag([v, v]) } }}
            onPointerUp={e => { const v = toX(e); if (drag && Math.abs(X(v) - X(drag[0])) > 6) onRange?.([Math.round(Math.min(...drag)), Math.round(Math.max(...drag))]); else onPick?.(all[nearest(all, v)]); setDrag(null) }} onDoubleClick={() => onRange?.(null)}>
            {ticks.map(t => <g key={t}><line className="grid" x1={M.l} x2={M.l + W} y1={Y(t)} y2={Y(t)} /><text className="tick" x={M.l - 7} y={Y(t)} textAnchor="end" dominantBaseline="central">{tick(t)}</text></g>)}
            {linearTicks(x0, x1, Math.max(2, Math.round(W / 80))).map(t => <text key={t} className="tick" x={X(t)} y={height - 6} textAnchor="middle">{t}</text>)}
            <line className="axis" x1={M.l} x2={M.l + W} y1={M.t + H} y2={M.t + H} />
            {lo < 0 && hi > 0 && !log && <line className="axis" x1={M.l} x2={M.l + W} y1={Y(0)} y2={Y(0)} />}
            <clipPath id={`c${id}`}><rect x={M.l} y={0} width={W} height={height} /></clipPath>
            <g clipPath={`url(#c${id})`}>
              {levels?.map((l, i) => { const v = l.best ?? l.lo ?? l.hi; return v != null && <g key={l.id} className="level"><title>{l.title ?? l.label}</title>{l.lo != null && l.hi != null && <rect x={M.l} width={W} y={Y(l.hi)} height={Math.max(1, Y(l.lo) - Y(l.hi))} />}<line x1={M.l} x2={M.l + W} y1={Y(v)} y2={Y(v)} /><text x={M.l + W - 4} y={Y(v) - 4 - (i % 2) * 12} textAnchor="end">{l.label}</text></g> })}
              {mark != null && mark >= x0 && mark <= x1 && <line className="mark" x1={X(mark)} x2={X(mark)} y1={M.t} y2={M.t + H} />}
              {shown.map(l => l.band && <path key={`${l.id}~`} d={area(l)} fill={l.color} opacity={lead && lead !== key(l) ? 0.04 : 0.16} />)}
              {shown.map(l => <path key={l.id} d={path(l)} fill="none" stroke={l.color} strokeWidth={(lead === key(l) ? 1 : 0) + (l.thin ? 1.5 : under(l) ? 5 : 2)} strokeDasharray={dashes(l)} strokeLinejoin="round" strokeLinecap={l.dash ? 'butt' : 'round'} opacity={lead && lead !== key(l) ? 0.22 : 1} />)}
              {hx != null && <><line className="cross" x1={X(hx)} x2={X(hx)} y1={M.t} y2={M.t + H} />{rows.map(r => <circle key={r.l.id} cx={X(hx)} cy={Y(r.v!)} r={4} fill={r.l.color} className="ring" />)}</>}
            </g>
            {drag && Math.abs(X(drag[1]) - X(drag[0])) > 3 && <rect className="brush" x={X(Math.min(...drag))} y={M.t} width={Math.abs(X(drag[1]) - X(drag[0]))} height={H} />}
            {labels.map(o => <text key={o.s.id} className="end" x={M.l + W + 7} y={o.y} dominantBaseline="central">{o.s.name.length > 15 ? `${o.s.name.slice(0, 14)}…` : o.s.name}</text>)}
          </svg>
        )}
        {own && !table && hx != null && rows.length > 0 && !drag && (
          <div className={cx('ctip', rows.length > 6 && 'many')} style={{ left: X(hx) > w / 2 ? undefined : X(hx) + 12, right: X(hx) > w / 2 ? w - X(hx) + 12 : undefined, top: 4 }}>
            <small>{xLabel} {hx}</small>{two ? <table><thead><tr><th /><th>A</th><th>B</th><th>Change</th></tr></thead><tbody>{pairs.map(p => <tr key={p.k} className={cx(lead === p.k && 'on')}><th><LineKey l={(p.a ?? p.b)!.l} />{p.k}</th><td>{format(p.a?.v)}</td><td>{format(p.b?.v)}</td><td>{p.a?.v != null && p.b?.v != null ? signedPct(change(p.a.v, p.b.v)) : ''}</td></tr>)}</tbody></table> : rows.slice(0, 26).map(r => <div key={r.l.id}><LineKey l={r.l} /><b>{format(r.v)}</b><span>{r.l.name}{r.l.band && (() => { const i = nearest(r.l.x ?? x, hx); return ` (${format(r.l.band.lo[i])} to ${format(r.l.band.hi[i])})` })()}</span></div>)}{!two && rows.length > 26 && <small>and {rows.length - 26} more</small>}
          </div>
        )}
      </div>
      {legend && entries.length > 1 && <div className="legend">{entries.map(l => <button type="button" key={l.id} aria-pressed={!off.has(key(l))} title="Click hides or shows, double click shows only this one" onPointerEnter={() => setFocus(key(l))} onPointerLeave={() => setFocus(null)}
        onClick={() => setOff(o => { const n = new Set(o); if (!n.delete(key(l))) n.add(key(l)); return n })} onDoubleClick={() => setOff(new Set(lines.filter(o => key(o) !== key(l)).map(key)))}><LineKey l={l} />{l.name}</button>)}</div>}
    </figure>
  )
}
