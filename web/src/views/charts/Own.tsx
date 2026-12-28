import { Plus, X } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import type { GeoScope, KeyInfo, Run, Scope } from '../../api/types'
import { fmt } from '../../lib/format'
import { linearTicks, sortedFinite } from '../../lib/scales'
import { flag, list as listC, oneOf } from '../../lib/url'
import { type Ctx, SCOPES, type Sides, usePairs, useRuns, useSideList, type World } from '../../state/data'
import { useFilter } from '../../state/filter'
import { useParam, useText } from '../../state/router'
import { useHistoryMetrics, useLevels, useRunHistory } from '../../state/history'
import { useSeries } from '../../state/series'
import { useLines } from '../../state/colours'
import { Btn, Busy, cx, Pop, SearchBox, Seg, Sel, Tick } from '../../ui/base'
import { type Line, LineChart } from '../../ui/Chart'
import { KeepCourse } from '../../ui/Keep'
import { FilterInput } from '../../ui/FilterInput'
import { KeyInput } from '../../ui/KeyInput'
import { NoMatch } from '../../ui/NoMatch'
import { flyTo } from '../../ui/Palette'
import { RunMenu } from '../../ui/Slots'
import { type Dots, XYPlot } from '../../ui/XYPlot'
import { titleOf } from '../MapView'

type Type = 'course' | 'scatter' | 'dist' | 'rank'
const typeC = oneOf<Type>('course', 'scatter', 'dist', 'rank'), scopeC = oneOf<Scope>('world', 'province', 'area', 'region', 'superregion', 'continent', 'trade_node', 'country')
const exprsC = { read: (s: string) => s.split(' ; ').filter(Boolean), write: (v: string[]) => v.join(' ; ') }

function Places({ world, scope, ids, onChange }: { world: World; scope: GeoScope; ids: string[]; onChange: (v: string[]) => void }) {
  const [open, setOpen] = useState(false), [q, setQ] = useState(''), ref = useRef<HTMLButtonElement>(null), rows = world.rows(scope), nm = (id: string) => rows.names[rows.index.get(scope === 'province' ? +id : id) ?? -1] ?? id
  const hit = useMemo(() => { const w = q.toLowerCase(); const l = rows.ids.map((id, i) => ({ id: String(id), n: rows.names[i], k: rows.num.km2[i] })).filter(x => !w || x.n.toLowerCase().includes(w) || x.id.toLowerCase() === w); return l.sort((a, b) => (w ? a.n.length - b.n.length : b.k - a.k)).slice(0, 40) }, [q, rows])
  return (
    <div className="placesrow">{ids.map(i => <span className="tok" key={i}>{nm(i)}<button type="button" aria-label={`Remove ${nm(i)}`} onClick={() => onChange(ids.filter(x => x !== i))}><X size={12} /></button></span>)}
      <button type="button" ref={ref} className="btn small" onClick={() => setOpen(o => !o)}><Plus size={13} />Add {SCOPES.find(s => s.id === scope)!.one.toLowerCase()}</button>
      {open && <Pop anchor={ref} onClose={() => setOpen(false)} width={290} className="menu"><SearchBox autoFocus value={q} onChange={setQ} placeholder="Name or id" onKeyDown={e => { if (e.key === 'Enter' && hit[0]) { onChange([...new Set([...ids, hit[0].id])]); setQ('') } }} />{hit.map(h => <button type="button" key={h.id} disabled={ids.includes(h.id)} onClick={() => onChange([...ids, h.id])}>{h.n}<small> {h.id}</small></button>)}</Pop>}</div>
  )
}

interface Props { world: World | undefined; keys: Map<string, KeyInfo>; list: KeyInfo[]; sides: Sides; iter: number | null; range: [number, number] | null; onRange: (r: [number, number] | null) => void }
/** Free charts: courses of any formula and place in any number of runs, scatter, distribution and rank-size. */
export function Own({ world, keys, list, sides, iter, range, onRange }: Props) {
  const look = useLines(), all = useRuns().data ?? [], [type, setType] = useParam('ct', typeC, 'course'), [exprs, setExprs] = useParam('cx', exprsC, ['TN_ProvPrc1']), [y, setY] = useText('cy', 'Class_Wealth / Class_Total'), [scope, setScope] = useParam('cs', scopeC, 'world'), [ids, setIds] = useParam('ci', listC, []), [more, setMore] = useParam('cr', listC, []), [lx, setLx] = useParam('clx', flag, false), [ly, setLy] = useParam('cly', flag, false), [f, setF] = useText('f')
  const [add, setAdd] = useState(false), addRef = useRef<HTMLButtonElement>(null), runs = [sides.a?.run, sides.b?.run, ...more.map(i => all.find(r => r.id === i))].filter((r): r is Run => !!r), geo: GeoScope = scope === 'world' ? 'province' : scope, use = type === 'course' ? exprs : exprs.slice(0, 1)
  // courses
  const sideL = useSideList(runs)
  const specs = type === 'course' ? runs.flatMap((_, k) => exprs.map(expr => ({ side: sideL[k], scope, ids: scope === 'world' ? [] : scope === 'province' ? ids.map(Number) : ids, expr }))) : [], out = useSeries(specs, keys, world), rows = world?.rows(geo)
  const places = scope === 'world' ? ['world'] : ids, per = exprs.length * places.length
  const lines: Line[] = []
  if (type === 'course') runs.forEach((r, ri) => exprs.forEach((e, ei) => places.forEach((p, pi) => {
    const o = out[ri * exprs.length + ei], v = o?.byId.get(scope === 'province' ? +p : p), n = [scope !== 'world' && places.length > 1 ? rows?.names[rows.index.get(scope === 'province' ? +p : p) ?? -1] ?? p : '', exprs.length > 1 ? titleOf(e) : '', runs.length > 1 ? r.name : ''].filter(Boolean).join(', ') || titleOf(e)
    if (v) lines.push({ id: `${r.id}${e}${p}`, name: n, ...(per === 1 ? { color: ri === 0 ? 'var(--a)' : ri === 1 ? 'var(--b)' : look.color(ri) } : look.style(ei * places.length + pi, ri > 0)), values: [...v], x: o.x, band: o.bands?.get(scope === 'province' ? +p : p), thin: ri > 1 || (per > 1 && ri > 0) })
  })))
  // sources about the drawn place, when one place and one measure are shown
  const metrics = useHistoryMetrics(), hist = useRunHistory(metrics?.length && type === 'course' && per === 1 && scope !== 'world' ? runs[0] : undefined).data, levels = useLevels(useMemo(() => hist?.rows.filter(r => r.place_type === scope && String(r.place) === ids[0]) ?? [], [hist, scope, ids]), metrics, exprs[0] ?? '')
  // clouds
  const ctx = useMemo<Ctx | null>(() => (world && rows && keys.size > 30 && type !== 'course' ? { world, rows, agg: null, sides, iter, keys } : null), [world, rows, keys, sides, iter, type]), pairs = usePairs(type === 'course' ? [] : type === 'scatter' ? [exprs[0] ?? '', y] : [exprs[0] ?? ''], ctx), mask = useFilter(type === 'course' ? '' : f, rows, ctx)
  const cloud = useMemo(() => {
    const s: Dots[] = [], names = (i: number) => rows?.names[i] ?? '', note: string[] = [], lines2: { x0: number; y0: number; x1: number; y1: number; color: string }[] = []
    if (type === 'course' || !pairs.length || !rows) return { s, note, order: [] as number[][], lines2 }
    const order: number[][] = []
    ;(['a', 'b'] as const).forEach(k => {
      const x = pairs[0][k]?.values, col = `var(--${k})`, name = `${k.toUpperCase()}: ${sides[k]?.run.name}`
      if (!x) return
      if (type === 'scatter') {
        const v = pairs[1]?.[k]?.values
        if (!v) return
        s.push({ id: k, name, color: col, x, y: v, names, keep: mask.keep })
        const T = (z: number, l: boolean) => (l ? Math.log(z) : z), ok: number[] = []; for (let i = 0; i < x.length; i++) if (Number.isFinite(T(x[i], lx)) && Number.isFinite(T(v[i], ly)) && (!mask.keep || mask.keep[i])) ok.push(i)
        const n = ok.length, mx = ok.reduce((q, i) => q + T(x[i], lx), 0) / n, my = ok.reduce((q, i) => q + T(v[i], ly), 0) / n; let xy = 0, xx = 0, yy = 0; for (const i of ok) { const p = T(x[i], lx) - mx, r = T(v[i], ly) - my; xy += p * r; xx += p * p; yy += r * r }
        note.push(`${k.toUpperCase()}: r = ${(xy / Math.sqrt(xx * yy)).toFixed(2)} over ${n} ${SCOPES.find(q => q.id === geo)!.many.toLowerCase()}`)
      } else if (type === 'rank') {
        const o = Array.from(x.keys()).filter(i => x[i] > 0 && (!mask.keep || mask.keep[i])).sort((p, q) => x[q] - x[p]); order.push(o)
        s.push({ id: k, name, color: col, x: o.map((_, i) => i + 1), y: o.map(i => x[i]), names: i => names(o[i]) })
        const t = o.slice(0, Math.max(10, Math.floor(o.length / 4))), lr = t.map((_, i) => Math.log(i + 1)), lv = t.map(i => Math.log(x[i])), a = lr.reduce((p, q) => p + q, 0) / t.length, b = lv.reduce((p, q) => p + q, 0) / t.length, m = lr.reduce((p, q, i) => p + (q - a) * (lv[i] - b), 0) / lr.reduce((p, q) => p + (q - a) ** 2, 0)
        note.push(`${k.toUpperCase()}: slope of the upper quarter ${m.toFixed(2)}`)
      }
    })
    if (type === 'dist') {
      const vs = (['a', 'b'] as const).map(k => pairs[0][k]?.values).map(v => v && Array.from(v).filter((z, i) => Number.isFinite(z) && (!lx || z > 0) && (!mask.keep || mask.keep[i]))), srt = sortedFinite(vs.flatMap(v => v ?? []))
      if (srt.length > 1) {
        const T = (z: number) => (lx ? Math.log(z) : z), lo = T(srt[Math.floor(srt.length * 0.002)]), hi = T(srt[Math.ceil((srt.length - 1) * 0.998)]), n = 60, st = linearTicks(lo, hi, n), w = st.length > 1 ? st[1] - st[0] : 1, b0 = st[0] - w, bins = st.length + 1, edge = Array.from({ length: bins + 1 }, (_, i) => (lx ? Math.exp(b0 + i * w) : b0 + i * w))
        vs.forEach((v, i) => { if (!v) return; const h = new Array(bins + 1).fill(0); for (const z of v) { const k = Math.floor((T(z) - b0) / w); if (k >= 0 && k < bins) h[k]++ } const k = i ? 'b' : 'a'; s.push({ id: k, name: `${k.toUpperCase()}: ${sides[k]?.run.name}`, color: `var(--${k})`, x: edge, y: h, kind: 'area' }); const q = sortedFinite(v); note.push(`${k.toUpperCase()}: median ${fmt(q[q.length >> 1])}, middle half ${fmt(q[q.length >> 2])} to ${fmt(q[Math.floor(q.length * 0.75)])}`) })
      }
    }
    return { s, note, order, lines2 }
  }, [type, pairs, rows, sides, mask.keep, lx, ly, geo])
  const err = pairs.map(p => p.a.error ?? p.b?.error).find(Boolean), loading = pairs.some(p => p.a.loading || p.b?.loading)
  return (
    <div className="own">
      <div className="ctl">
        <Seg label="Kind of chart" value={type} onChange={v => { setType(v, true); if (v === 'rank') { setLx(true); setLy(true) } }} options={[{ id: 'course', label: 'Over time' }, { id: 'scatter', label: 'Scatter' }, { id: 'dist', label: 'Distribution' }, { id: 'rank', label: 'Rank and size', title: 'Largest to smallest on logarithmic axes: a straight line is Zipf\'s law' }]} />
        {use.map((e, i) => <div className="exp" key={i}><span>{type === 'scatter' ? 'Across' : exprs.length > 1 && type === 'course' ? i + 1 : 'Measure'}</span><KeyInput label={`Measure ${i + 1}`} keys={list} value={e} onCommit={v => setExprs(v ? exprs.map((x, k) => (k === i ? v : x)) : exprs.length > 1 ? exprs.filter((_, k) => k !== i) : exprs, true)} error={type === 'course' ? out[i]?.error : pairs[0]?.a.error} />{type === 'course' && exprs.length > 1 && <Btn small kind="ghost" aria-label="Remove" icon={<X size={14} />} onClick={() => setExprs(exprs.filter((_, k) => k !== i))} />}</div>)}
        {type === 'course' && exprs.length < 8 && <Btn small icon={<Plus size={13} />} onClick={() => setExprs([...exprs, 'TN_ProvPrc21'])}>Add a measure</Btn>}
        {type === 'scatter' && <div className="exp"><span>Up</span><KeyInput label="Vertical measure" keys={list} value={y} onCommit={v => setY(v || null)} error={pairs[1]?.a.error} /></div>}
        <label className="exp"><span>{type === 'course' ? 'For' : 'Dots'}</span><Sel label="For" value={type === 'course' ? scope : geo} onChange={v => { setScope(v, true); setIds([]) }} options={[...(type === 'course' ? [{ id: 'world' as Scope, label: 'The world' }] : []), ...SCOPES.map(s => ({ id: s.id as Scope, label: s.many }))]} /></label>
        {type === 'course' && scope !== 'world' && world && <Places world={world} scope={geo} ids={ids} onChange={v => setIds(v)} />}
        {type === 'course' && <div className="exp"><span>Runs</span><div className="placesrow">{runs.map((r, i) => <span className="tok" key={r.id}><i style={{ background: per === 1 ? (i === 0 ? 'var(--a)' : i === 1 ? 'var(--b)' : look.color(i)) : 'var(--line2)' }} />{r.name}{more.includes(r.id) && <button type="button" aria-label={`Remove ${r.name}`} onClick={() => setMore(more.filter(x => x !== r.id))}><X size={12} /></button>}</span>)}<Btn small ref={addRef} icon={<Plus size={13} />} disabled={runs.length >= 8} onClick={() => setAdd(o => !o)}>Add a run</Btn>{add && <Pop anchor={addRef} onClose={() => setAdd(false)} width={380}><RunMenu sims={false} value="" onPick={v => { setAdd(false); if (v && !runs.some(r => r.id === v)) setMore([...more, v]) }} /></Pop>}</div></div>}
        {type !== 'course' && <div className="exp"><span>Only</span><FilterInput world={world} placeholder='continent = "Europe"' keys={list} value={f} onCommit={v => setF(v || null)} error={mask.error} /></div>}{type !== 'course' && <NoMatch hint={mask.hint} onUse={v => setF(v)} />}
        <div className="row">{type !== 'course' && type !== 'rank' && <Tick checked={lx} onChange={v => setLx(v)}>{type === 'dist' ? 'Logarithmic' : 'Logarithmic across'}</Tick>}{type !== 'dist' && type !== 'rank' && <Tick checked={ly} onChange={v => setLy(v)}>{type === 'course' ? 'Logarithmic' : 'Logarithmic up'}</Tick>}</div>
        {type === 'scatter' && <p className="hintline">Click a dot to find it on the map.</p>}
      </div>
      <div className={cx('canvas', loading && 'dim')}>
        {type === 'course' ? (lines.length ? <LineChart x={lines[0].x ?? []} lines={lines} height={Math.max(320, Math.min(640, innerHeight - 290))} log={ly} range={range} onRange={onRange} levels={levels} label="Own chart" ends={lines.every(l => l.name.length <= 15)} title={exprs.map(e => titleOf(e)).join(', ')} sub={scope === 'world' ? 'World' : undefined} /> : <div className="center">{out.some(o => o.loading) ? <Busy>Loading</Busy> : <p className="nomatch">{scope !== 'world' && !ids.length ? `Add ${SCOPES.find(s => s.id === scope)!.many.toLowerCase()} to draw their course.` : out.find(o => o.error)?.error ?? 'Nothing to draw'}</p>}{out.some(o => o.error) && exprs.map(e => <KeepCourse key={e} expr={e} side={sides.a} />)}</div>)
          : cloud.s.length ? <><XYPlot series={cloud.s} height={Math.max(340, Math.min(720, innerHeight - 220))} xLog={type === 'rank' || lx} yLog={type === 'rank' || (type === 'scatter' && ly)} xLabel={type === 'rank' ? 'Rank' : titleOf(exprs[0])} yLabel={type === 'scatter' ? titleOf(y) : type === 'rank' ? titleOf(exprs[0]) : SCOPES.find(s => s.id === geo)!.many} label="Own chart"
            onPick={(k, i) => { const r = type === 'rank' ? cloud.order[k === 'a' ? 0 : cloud.order.length - 1][i] : i; if (rows) flyTo(geo, rows.ids[r]) }} />
            <div className="legend">{cloud.s.map(s => <span key={s.id} className="lk"><i style={{ color: s.color }} />{s.name}</span>)}</div><p className="hintline">{cloud.note.join('. ')}</p></>
            : <div className="center">{err ? <p className="nomatch">{err}</p> : <Busy>Loading values</Busy>}</div>}
      </div>
    </div>
  )
}
