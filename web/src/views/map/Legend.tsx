import { ArrowUpDown, ListFilterPlus, RotateCcw } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import { fmt } from '../../lib/format'
import { cssAt, cssGradient, DIVERGING, PALETTES, SEQUENTIAL } from '../../lib/palettes'
import { histogram } from '../../lib/scales'
import type { Paint, View } from '../../map/values'
import { isDark } from '../../state/store'
import { Btn, cx, Num, Pop } from '../../ui/base'

const r4 = (v: number) => Number(v.toPrecision(4))
const W = 292, BINS = 48, H = 56
interface Props {
  view: View; paint: Paint; unit: string; brush: [number, number] | null; onBrush: (b: [number, number] | null) => void
  onDomain: (lo: number | null, hi: number | null) => void; custom: boolean; onPal: (p: string) => void; rev: boolean; onRev: (r: boolean) => void; hover: number | null; /** Provinces that are only noise are drawn faded. */ faded?: boolean
}
/** The colour scale with the distribution above it. Drag across it to highlight a range on the map. */
export function Legend({ view, paint, unit, brush, onBrush, onDomain, custom, onPal, rev, onRev, hover, faded }: Props) {
  const { scale, pal } = paint, dark = isDark(), svg = useRef<SVGSVGElement>(null), btn = useRef<HTMLButtonElement>(null)
  const [drag, setDrag] = useState<[number, number] | null>(null), [open, setOpen] = useState(false)
  const h = useMemo(() => histogram(view.shown ?? [], scale, BINS), [view.shown, scale]), top = Math.max(1, ...h)
  const T = (e: React.PointerEvent) => { const r = svg.current!.getBoundingClientRect(); return Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) }
  const sel = drag ? [Math.min(...drag), Math.max(...drag)] : brush ? [scale.t(brush[0]), scale.t(brush[1])].map((t, i) => (Number.isNaN(t) ? i : t)) : null, q = paint.kind === 'quantile'
  const n = useMemo(() => {
    let c = 0, none = 0
    for (const v of view.shown ?? []) { if (Number.isNaN(scale.t(v))) none++; else if (!brush || (v >= brush[0] && v <= brush[1])) c++ }
    return { c, none }
  }, [view.shown, brush, scale])
  const ticks = scale.ticks(5).map(v => ({ v, t: scale.t(v) })).filter((t, i, a) => i === 0 || t.t - a[i - 1].t > 0.12)
  const up = () => {
    if (!drag) return
    const a = Math.min(...drag), b = Math.max(...drag)
    onBrush(b - a < 0.012 ? null : [a <= 0 ? -Infinity : scale.inv(a), b >= 1 ? Infinity : scale.inv(b)]); setDrag(null)
  }
  return (
    <div className="lgd">
      <svg ref={svg} viewBox={`0 0 ${W} ${H + 30}`} role="img" aria-label="Colour scale and distribution" onPointerDown={e => { svg.current!.setPointerCapture(e.pointerId); const t = T(e); setDrag([t, t]) }}
        onPointerMove={e => { if (drag) setDrag([drag[0], T(e)]) }} onPointerUp={up}>
        {!q && Array.from(h, (c, i) => {
          const y = Math.max(1.5, Math.sqrt(c / top) * (H - 4))
          return c > 0 && <rect key={i} x={(i * W) / BINS + 0.5} width={W / BINS - 1} y={H - y} height={y} fill={cssAt(pal, (i + 0.5) / BINS)} opacity={sel && ((i + 1) / BINS < sel[0] || i / BINS > sel[1]) ? 0.18 : 1} />
        })}
        <foreignObject x={0} y={H + 2} width={W} height={9}><div style={{ height: 9, background: cssGradient(pal), borderRadius: 2 }} /></foreignObject>
        {q && <text x={W / 2} y={H - 8} textAnchor="middle" className="tick">Every colour has the same number of rows</text>}
        {ticks.map(({ v, t }) => <text key={v} className="tick" x={Math.min(W - 1, Math.max(1, t * W))} y={H + 24} textAnchor={t < 0.06 ? 'start' : t > 0.94 ? 'end' : 'middle'}>{fmt(v)}</text>)}
        {sel && <rect className="brush" x={Math.max(0, sel[0]) * W} width={Math.max(1, (Math.min(1, sel[1]) - Math.max(0, sel[0])) * W)} y={0} height={H + 11} />}
        {hover != null && !Number.isNaN(scale.t(hover)) && <path className="needle" d={`M${scale.t(hover) * W} ${H + 12}l-4.5 -8h9z`} />}
      </svg>
      <div className="lrow">
        <Num label="Lower end of the scale" value={r4(paint.domain[0])} onChange={v => onDomain(v, paint.domain[1])} width={74} /><span className="u">{unit}</span>
        {(custom || brush) && <Btn small kind="ghost" icon={<RotateCcw size={13} />} title="Automatic scale, no highlight" aria-label="Reset the scale" onClick={() => { onDomain(null, null); onBrush(null) }} />}
        <button ref={btn} type="button" className="palbtn" aria-label="Colours" title="Colours" onClick={() => setOpen(o => !o)}><i style={{ background: cssGradient(pal) }} /></button>
        <Num label="Upper end of the scale" value={r4(paint.domain[1])} onChange={v => onDomain(paint.domain[0], v)} width={74} />
      </div>
      <p className="hintline">{brush ? <><ListFilterPlus size={13} aria-hidden />{n.c} of {view.rows.n} highlighted</> : <>{n.c} with a value{n.none > 0 && `, ${n.none} without`}. Drag to highlight.</>}</p>
      <p className="nokey"><span><i className="land" />no value</span>{faded && <span><i style={{ background: cssAt(pal, 0.9), opacity: 0.4 }} />faded: only noise</span>}</p>
      {open && (
        <Pop anchor={btn} onClose={() => setOpen(false)} width={230} className="pals">
          {(paint.kind === 'diverging' ? [...DIVERGING, ...SEQUENTIAL] : [...SEQUENTIAL, ...DIVERGING]).map(p => (
            <button type="button" key={p} className={cx(p === paint.palName && 'on')} onClick={() => onPal(p)}><i style={{ background: `linear-gradient(to right, ${(dark ? PALETTES[p].dark : PALETTES[p].light ?? PALETTES[p].dark).join(',')})` }} />{PALETTES[p].label}</button>
          ))}
          <Btn small icon={<ArrowUpDown size={13} />} on={rev} onClick={() => onRev(!rev)}>Reverse</Btn>
        </Pop>
      )}
    </div>
  )
}
