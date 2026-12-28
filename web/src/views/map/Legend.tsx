import { ArrowRightLeft, ListFilterPlus, RotateCcw, SwatchBook } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import { fmt } from '../../lib/format'
import { cssAt, cssGradient } from '../../lib/palettes'
import { histogram } from '../../lib/scales'
import type { Paint, View } from '../../map/values'
import { colours } from '../../state/colours'
import { forgetAll, looks, type UsedLook } from '../../state/looks'
import { ui } from '../../state/store'
import { Btn, Num, Pop } from '../../ui/base'
import { PaletteList } from '../../ui/PaletteList'

const r4 = (v: number) => Number(v.toPrecision(4))
const W = 292, BINS = 48, H = 56
interface Props {
  view: View; paint: Paint; /** The full name of the value. */ name: string; /** What it means. */ info?: { text: string; open: () => void }; unit: string; brush: [number, number] | null; onBrush: (b: [number, number] | null) => void
  /** Scale, palette and ends of this value. */ used: UsedLook; hover: number | null; /** Provinces that are only noise are drawn faded. */ faded?: boolean
}
/** The colour scale with the distribution above it. Drag across it to highlight a range on the map. */
export function Legend({ view, paint, name, info, unit, brush, onBrush, used, hover, faded }: Props) {
  const { scale, pal } = paint, { look, set } = used, custom = !!look.dom || !!look.sc, onDomain = (lo: number, hi: number) => set({ dom: [lo, hi] }), svg = useRef<SVGSVGElement>(null), btn = useRef<HTMLButtonElement>(null)
  const [drag, setDrag] = useState<[number, number] | null>(null), [open, setOpen] = useState(false)
  const c = colours.use(), general = paint.kind === 'diverging' ? c.diff : c.seq, many = looks.use(s => s.of.length), [sure, setSure] = useState(false)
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
      <p className="name"><b>{name}</b>{unit && <small>{unit}</small>}{info && <button type="button" className="lnk" title={`${info.text}\nClick to open it in Code`} onClick={info.open}>Meaning</button>}</p>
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
        <Num label="Lower end of the scale" value={r4(paint.domain[0])} onChange={v => onDomain(v, paint.domain[1])} width={74} /><span className="gapfill" />
        {(custom || brush) && <Btn small kind="ghost" icon={<RotateCcw size={13} />} title="Automatic scale, no highlight" aria-label="Reset the scale" onClick={() => { set({ dom: undefined, sc: undefined }); onBrush(null) }} />}
        <button ref={btn} type="button" className="palbtn" aria-label="Colours" title="Colours" onClick={() => setOpen(o => !o)}><i style={{ background: cssGradient(pal) }} /></button>
        <Num label="Upper end of the scale" value={r4(paint.domain[1])} onChange={v => onDomain(paint.domain[0], v)} width={74} />
      </div>
      <p className="nokey"><span title={n.none ? `${n.none} have no value` : undefined}>{brush ? <><ListFilterPlus size={13} aria-hidden /> {n.c} of {view.rows.n} highlighted</> : <>{n.c} values, drag to highlight</>}</span>{!faded && <span><i className="land" />no value</span>}{faded && <span><i style={{ background: cssAt(pal, 0.9), opacity: 0.4 }} />faded: only noise</span>}</p>
      {used.guest && <p className="hintline guest">Shown as in the link. <button type="button" className="lnk" onClick={used.back}>Show it my way</button></p>}
      {open && (
        <Pop anchor={btn} onClose={() => setOpen(false)} width={362} className="palpop">
          <PaletteList first={paint.kind === 'diverging' ? 'd' : 's'} value={paint.palName} onPick={p => set({ pal: p === general ? undefined : p })} />
          <div className="palend"><div className="palfoot"><Btn small icon={<ArrowRightLeft size={13} />} on={!!look.rev} title="Swaps the two ends, for this value only" onClick={() => set({ rev: !look.rev })}>Reverse</Btn>
            {(look.pal || look.rev || look.sc || look.dom) && <Btn small kind="ghost" title="Colours, direction and scale of this value are automatic again" onClick={used.forget}>Reset this value</Btn>}</div>
          <p className="palmore"><button type="button" className="lnk" onClick={() => { setOpen(false); ui.set({ panel: 'colours' }) }}><SwatchBook size={13} aria-hidden />Colours everywhere, own ones, colour blindness</button>
            {many > 0 && <small>Kept for {many} value{many > 1 ? 's' : ''}. <button type="button" className="lnk" onClick={() => (sure ? (forgetAll(), setSure(false)) : setSure(true))} onBlur={() => setSure(false)}>{sure ? 'Really forget all?' : 'Forget all'}</button></small>}</p></div>
        </Pop>
      )}
    </div>
  )
}
