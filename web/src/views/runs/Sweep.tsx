import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { api } from '../../api'
import { axis, fmt, lit, steady } from '../../lib/format'
import { SAVINGS, needs, PRESETS } from '../../lib/keys'
import { targetName } from '../../lib/number'
import { critical } from '../../lib/signal'
import { linearTicks } from '../../lib/scales'
import type { Run } from '../../api/types'
import { useGeo } from '../../map/geo'
import { MiniMap } from '../../map/MiniMap'
import { fillOf, usePaint, type View } from '../../map/values'
import { busy, type Ctx, outcome, outcomes, seedCount, useAllKeys, useClimateName, useColumnVersion, useKnobs, useMe, useNumbers, useRuns, useSideList, useSideOf, useWorld } from '../../state/data'
import { referenceFor } from '../../state/ensemble'
import { change, cloneRun } from '../../state/draft'
import { go, useText } from '../../state/router'
import { useSeries } from '../../state/series'
import { fail, isDark } from '../../state/store'
import { parse, tryParse } from '../../lib/expr'
import { Btn, Busy, cx, Empty, useSize } from '../../ui/base'
import { type Line, LineChart } from '../../ui/Chart'
import { tally } from '../../ui/Checks'
import { SourceName } from '../../ui/SourcePicker'
import { KeyInput } from '../../ui/KeyInput'
import { Ask } from './Ask'

const METRICS: [string, string][] = [['Food price', 'TN_ProvPrc1'], ['Consumer products price', 'TN_ProvPrc21'], ['Savings per 1000 people', `${SAVINGS} / Class_Total`], ['Industry size', 'ProdT_Size'], ['Food supply / demand', 'TN_ProvSply1 / TN_ProvDmnd1']]
/** Steps of one hue from faint to strong: the runs of a sweep are ordered. */
const step = (i: number, n: number) => `color-mix(in oklab, var(--a) ${Math.round(30 + (70 * i) / Math.max(1, n - 1))}%, var(--ink3))`

/** How the world answers to a knob. dice: how far two runs may lie apart by luck alone (90 % limit), drawn as a band around the middle of the answers. */
function Response({ x, y, name, def, onPick, on, dice }: { x: number[]; y: number[]; name: string; def?: number; onPick: () => void; on: boolean; dice?: number }) {
  const [ref, { w }] = useSize<HTMLDivElement>(), H = 130, [at, setAt] = useState<number | null>(null), ok = x.map((v, i) => [v, y[i]] as const).filter(p => Number.isFinite(p[1])), ys = ok.map(p => p[1])
  const least = Math.min(...ys), most = Math.max(...ys), mid = [...ys].sort((a, b) => a - b)[ys.length >> 1] ?? NaN, flat = dice != null && most - least <= dice
  let [lo, hi] = steady(Math.min(least, dice != null ? mid - dice / 2 : least), Math.max(most, dice != null ? mid + dice / 2 : most), 0.02); const pad = (hi - lo || 1) * 0.12; lo -= pad; hi += pad
  const ticks = linearTicks(lo, hi, 3), show = axis(ticks)
  const x0 = Math.min(...x), x1 = Math.max(...x), X = (v: number) => 46 + ((v - x0) / (x1 - x0 || 1)) * (w - 62), Y = (v: number) => 8 + (1 - (v - lo) / (hi - lo || 1)) * (H - 32)
  return (
    <figure className={`chart resp${on ? ' on' : ''}`}><figcaption><div><button type="button" className="lnk" onClick={onPick}>{name}</button>{ys.length > 1 && <small className={cx(flat && 'warnc')}>{dice == null ? 'How much of this is luck is not known' : flat ? 'No answer beyond the dice' : `${fmt(least, 4)} to ${fmt(most, 4)}`}</small>}</div></figcaption>
      <div className="plot" ref={ref} style={{ height: H }}>{w > 0 && ok.length > 0 && <svg width={w} height={H} role="img" aria-label={`${name} by knob value`}>
        {dice != null && Number.isFinite(mid) && <rect className="dice" x={46} width={w - 62} y={Y(mid + dice / 2)} height={Math.max(2, Y(mid - dice / 2) - Y(mid + dice / 2))}><title>As far apart as two runs of the same version lie by luck</title></rect>}
        {ticks.map(t => <g key={t}><line className="grid" x1={46} x2={w - 16} y1={Y(t)} y2={Y(t)} /><text className="tick" x={40} y={Y(t)} textAnchor="end" dominantBaseline="central">{show(t)}</text></g>)}
        {linearTicks(x0, x1, 4).map(t => <text key={t} className="tick" x={X(t)} y={H - 5} textAnchor="middle">{fmt(t)}</text>)}
        {def != null && def >= x0 && def <= x1 && <line className="mark" x1={X(def)} x2={X(def)} y1={8} y2={H - 24} strokeDasharray="5 4" />}
        <polyline points={ok.map(p => `${X(p[0])},${Y(p[1])}`).join(' ')} fill="none" stroke="var(--a)" strokeWidth={2} />
        {ok.map((p, i) => <circle key={p[0]} cx={X(p[0])} cy={Y(p[1])} r={at === i ? 6 : 4.5} fill="var(--a)" className="ring" />)}
        {ok.map((p, i) => <rect key={p[0]} x={X(p[0]) - 14} y={0} width={28} height={H} fill="transparent" onPointerEnter={() => setAt(i)} onPointerLeave={() => setAt(null)} />)}
      </svg>}{at != null && ok[at] && <div className="ctip" style={{ left: Math.min(X(ok[at][0]) + 12, w - 120), top: 0 }}><b>{fmt(ok[at][1], 4)}</b><span> at {lit(ok[at][0])}</span></div>}</div>
    </figure>
  )
}

export function SweepView({ id }: { id: string }) {
  const sweep = useQuery({ queryKey: ['sweep', id], queryFn: () => api.sweep(id), refetchInterval: q => (q.state.data?.runs.some(busy) ? 3000 : false) }), all = useRuns().data, s = sweep.data, dark = isDark()
  const runs = useMemo(() => (s ? s.runs.map((r, i) => ({ r: all?.find(x => x.id === r.id) ?? r, v: s.values[i] })).sort((a, b) => a.v - b.v) : []), [s, all]), ref = runs[0]?.r.ref ?? '', done = runs.filter(x => x.r.state === 'done')
  const list = useAllKeys(ref), keys = useMemo(() => new Map(list.map(k => [k.key, k])), [list]), world = useWorld(ref).data, geo = useGeo(ref).data, knob = useKnobs(ref).data?.knobs.find(k => k.id === s?.knob), [expr, setExpr] = useText('sw', METRICS[0][1])
  const metrics = METRICS.filter(([, e]) => needs(e).every(k => keys.has(k))), exprs = [...new Set([expr, ...metrics.map(m => m[1])])], ver = useColumnVersion()
  const sideL = useSideList(done.map(d => d.r)), out = useSeries(done.map((_, k) => ({ side: sideL[k], scope: 'world' as const, ids: [], expr })), keys, world)
  // the answers come from the final states, where every key is known
  const ends = useMemo(() => new Map(exprs.map(e => [e, sideL.map(a => { const n = tryParse(e).node; return a && world && n && keys.size > 30 ? outcome(n, 'A', { world, rows: world.whole, agg: null, sides: { a }, iter: null, keys }).values?.[0] ?? NaN : NaN })])), [exprs.join('|'), sideL, world, keys, ver]) // eslint-disable-line react-hooks/exhaustive-deps
  const end = (e: string) => ends.get(e) ?? []
  // the dice, from the spread of an unchanged version with several seeds: two runs differ by sqrt 2 of it
  const many = seedCount(runs[0]?.r ?? ({} as Run)), chosen = useQuery({ queryKey: ['baseline'], queryFn: () => api.baseline(), staleTime: 300_000 }).data, refRun = useMemo(() => (runs[0] ? referenceFor(runs[0].r, runs[0].r, all ?? [], chosen) : undefined), [runs, all, chosen]), refSide = useSideOf(refRun)
  const dice = useMemo(() => new Map(exprs.map(e => {
    const n = tryParse(e).node, o = n && refSide && world && keys.size > 30 ? outcomes(n, 'A', { world, rows: world.whole, agg: null, sides: { a: refSide }, iter: null, keys }).seeds : undefined, v = o?.map(s => s[0]).filter(Number.isFinite) ?? []
    if (v.length < 3) return [e, undefined] as const
    const m = v.reduce((p, q) => p + q, 0) / v.length, sd = Math.sqrt(v.reduce((p, q) => p + (q - m) ** 2, 0) / (v.length - 1))
    return [e, sd * Math.sqrt(2 / Math.max(1, many)) * critical(v.length - 1)[0]] as const
  })), [exprs.join('|'), refSide, world, keys, ver, many]) // eslint-disable-line react-hooks/exhaustive-deps
  const checks = useQueries({ queries: done.map(d => ({ queryKey: ['checks', d.r.id, d.r.state], queryFn: () => api.checks(d.r.id), staleTime: Infinity })) }), wrong = (id: string) => { const l = checks[done.findIndex(d => d.r.id === id)]?.data; return l && (tally(l, 'early') ? 'too early' : tally(l, 'bad') ? `${tally(l, 'bad')} wrong` : 'fine') }
  const base = runs[0]?.r, rest = base?.overrides.filter(o => o.target !== s?.knob) ?? [], knobs = useKnobs(ref).data?.knobs, numbers = useNumbers(ref, rest.map(o => o.target)), climate = useClimateName(), me = useMe().data, c = useQueryClient(), [sure, setSure] = useState(false)
  const remove = () => { void Promise.all(runs.map(x => api.deleteRun(x.r.id))).then(() => { go('runs'); void c.invalidateQueries({ queryKey: ['runs'] }) }, fail) }
  const lines: Line[] = done.map((x, i) => ({ id: x.r.id, name: lit(x.v), color: step(i, done.length), values: [...(out[i]?.byId.get('world') ?? [])], x: out[i]?.x ?? [] }))
  // small maps of all runs on one scale
  const maps = useMemo<View[]>(() => {
    const node = tryParse(expr).node
    if (!world || !node || !keys.size) return []
    const rows = world.rows('province')
    return done.map((_, i) => { const a = sideL[i]; if (!a) return { rows, loading: true }; const o = outcome(parse(expr), 'A', { world, rows, agg: null, sides: { a }, iter: null, keys } as Ctx); return { rows, shown: o.values, a: o.values, error: o.error, loading: !!o.loading } })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [world, expr, keys, sideL, ver])
  const joint = useMemo<View | null>(() => (maps.length && maps.every(m => m.shown) ? { rows: maps[0].rows, shown: Float64Array.from(maps.flatMap(m => [...m.shown!])), loading: false } : null), [maps]), paint = usePaint(joint, 'a', { kind: 'auto', pal: '', rev: false, lo: null, hi: null, dark, guess: PRESETS.find(p => p.expr === expr)?.scale })
  if (sweep.error) return <Empty title="This sweep could not be loaded">{sweep.error.message}</Empty>
  if (!s) return <div className="center"><Busy>Loading the sweep</Busy></div>
  return (
    <div className="detail">
      <header><h2>Sweep: {knob?.label ?? s.knob}</h2></header>
      <p className="setupline"><SourceName id={ref} />, {base!.iters} iterations, {many} seed{many > 1 ? 's' : ''} per value{base!.climate && `, climate: ${climate(base!.climate)}`}. {rest.length ? <>The same in every run: <b>{rest.map(o => `${targetName(o.target, knobs, numbers).label} ${o.op === 'scale' ? '×' : ''}${lit(o.value)}`).join(', ')}</b>.</> : 'Nothing else was changed.'}</p>
      <p className="lead">{runs.length} runs from {lit(runs[0]?.v ?? 0)} to {lit(runs.at(-1)?.v ?? 0)} {knob?.unit}, {done.length} done.{runs.some(x => busy(x.r)) && ' The charts fill up as runs finish.'}</p>
      <p className="vals2">{runs.map(x => <button type="button" key={x.r.id} className={x.v === knob?.value ? 'def' : ''} title={x.r.state} onClick={() => go('runs', x.r.id)}>{lit(x.v)}{x.r.state !== 'done' && <small> {x.r.state === 'running' ? `${Math.floor((100 * x.r.iter) / x.r.iters)}%` : x.r.state}</small>}{x.r.state === 'done' && wrong(x.r.id) && <small className={cx(/wrong/.test(wrong(x.r.id)!) && 'badc')}>{wrong(x.r.id)}</small>}</button>)}</p>
      {done.length > 1 ? <>
        <h3>Answer at the end of the run <small>dashed: the default. {[...dice.values()].some(v => v != null) ? `Grey: as far apart as two runs lie by luck alone, measured on “${refRun?.name}”. ` : ''}Click a name to look closer.</small></h3>
        <div className="multiples">{metrics.map(([n, e]) => <Response key={e} name={n} on={e === expr} x={done.map(d => d.v)} y={end(e)} dice={dice.get(e)} def={knob?.value} onPick={() => setExpr(e)} />)}</div>
        <div className="pickrow"><h3>Closer look</h3><KeyInput label="Measure" keys={list} value={expr} onCommit={v => setExpr(v || null)} error={out[0]?.error} /></div>
        <div className="cols2 wide"><LineChart x={lines[0]?.x ?? []} lines={lines} height={250} title="Over time" sub="Every line is one value of the knob, stronger colour means higher" label="Course of all runs" /><Response name="Answer" on={false} x={done.map(d => d.v)} y={end(expr)} dice={dice.get(expr)} def={knob?.value} onPick={() => {}} /></div>
        <h3>On the map <small>all on the same scale</small></h3>
        <div className="minis">{done.map((x, i) => <figure key={x.r.id}><MiniMap geo={geo} world={world} refId={ref} stamp={`${paint?.stamp}${paint?.domain}${expr}${maps[i]?.shown?.length}`} label={`${lit(x.v)}: open on the map`} height={140} fill={n => (paint && maps[i]?.shown && world ? fillOf(maps[i], maps[i].shown, paint, n, world, expr, dark) : null)} onClick={() => go('map', '', { a: x.r.id, v: expr })} /><figcaption>{lit(x.v)}</figcaption></figure>)}</div>
      </> : <Empty title="Nothing to compare yet"><Busy>Waiting for at least two finished runs</Busy></Empty>}
      <p className="row"><Btn small onClick={() => { if (base) { cloneRun(base); change(s.knob, null) } go('build', '', { kq: knob?.label ?? null, bt: null, kg: null }) }}>Build on this</Btn>{me && (me.admin || me.name === base?.author) && !runs.some(x => busy(x.r)) && <Btn small kind="ghost" icon={<Trash2 size={14} />} onClick={() => setSure(true)}>Delete the sweep …</Btn>}</p>
      {sure && <Ask yes={`Delete ${runs.length}`} onYes={remove} onNo={() => setSure(false)}>Delete <b>all {runs.length} runs</b> of this sweep for good? Results, settings and notes are gone.</Ask>}
    </div>
  )
}
