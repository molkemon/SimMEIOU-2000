import { useQuery } from '@tanstack/react-query'
import { Dices, FileDiff, FlaskConical, Map as MapIcon, TriangleAlert } from 'lucide-react'
import { Fragment, useMemo, useState } from 'react'
import { api } from '../api'
import type { GeoScope, Literal, Run } from '../api/types'
import { fmt, lit, scaled, signed, signedPct } from '../lib/format'
import { LOG_NOTE, needs, WORLD } from '../lib/keys'
import { numberName, targetName } from '../lib/number'
import { cssAt } from '../lib/palettes'
import { change } from '../lib/movers'
import { NOISE } from '../lib/signal'
import { number, oneOf } from '../lib/url'
import { useGeo } from '../map/geo'
import { MiniMap } from '../map/MiniMap'
import { FAINT, fillOf, usePaint, useView } from '../map/values'
import { busy, type Ctx, type Sides, SCOPES, seedCount, useAllKeys, useClimateName, useKnobs, useNumbers, usePairs, usePatches, useRun, useSide, useWorld } from '../state/data'
import { cloneRun, draft, specOfRun } from '../state/draft'
import { type Judged, useCourses, useSignals } from '../state/ensemble'
import { whenRead } from '../state/ready'
import { go, setParams, useParam, useText } from '../state/router'
import { fail, isDark, toast, ui } from '../state/store'
import { Badge, Bar, Btn, Busy, cx, Empty, SearchBox, Seg, Sel, Tick, useSize } from '../ui/base'
import { NoRun } from '../ui/Blank'
import { Verdict } from '../ui/Checks'
import { type Line, LineChart } from '../ui/Chart'
import { HelpLink } from '../ui/HelpLink'
import { KeepCourse, missing } from '../ui/Keep'
import { KeyInput } from '../ui/KeyInput'
import { Mark, NoiseBar, useNoiseMode } from '../ui/Noise'
import { flyTo } from '../ui/Palette'
import { refreshQueue } from '../ui/Queue'
import { ownChanges, SaveButton } from '../ui/Save'
import { RunMenu, useSides } from '../ui/Slots'
import { Snippet } from '../ui/Source'
import { SourceName } from '../ui/SourcePicker'
import { Movers } from './compare/Movers'
import { titleOf, unitOf } from './MapView'

/** Something that answers to most knobs, and that everybody knows. */
const START = 'TN_ProvPrc1', byC = oneOf<'diff' | 'ratio'>('diff', 'ratio'), scopeC = oneOf<GeoScope>('province', 'area', 'region', 'superregion', 'continent', 'trade_node', 'country')

/** What was set differently: source, patches, numbers, length. */
function Settings({ a, b }: { a: Run; b: Run }) {
  const climate = useClimateName(), knobs = useKnobs(b.ref).data?.knobs, patches = usePatches(b.ref).data, numbers = useNumbers(b.ref, [...a.overrides, ...b.overrides].map(o => o.target))
  const oa = new Map(a.overrides.map(o => [o.target, o])), ob = new Map(b.overrides.map(o => [o.target, o])), seeds = (r: Run) => (Array.isArray(r.seeds) ? r.seeds.join(', ') : String(r.seeds ?? r.seed)), show = (t: string, o?: { op: string; value: number }) => { if (o) return `${o.op === 'scale' ? '×' : ''}${lit(o.value)}`; const was = targetName(t, knobs, numbers).was; return was == null ? 'default' : `${lit(was)} (default)` }
  const rows: [string, React.ReactNode, React.ReactNode, string?][] = []
  if (a.ref !== b.ref || a.sha !== b.sha) rows.push(['Source', <SourceName key="a" id={a.ref} />, <SourceName key="b" id={b.ref} />])
  const std = patches?.filter(p => p.default).map(p => p.id) ?? [], pa = a.patches ?? std, pb = b.patches ?? std
  for (const p of new Set([...pa, ...pb])) if (pa.includes(p) !== pb.includes(p)) rows.push([`Fix: ${patches?.find(x => x.id === p)?.title ?? p}`, pa.includes(p) ? 'on' : 'off', pb.includes(p) ? 'on' : 'off'])
  for (const t of new Set([...oa.keys(), ...ob.keys()])) if (show(t, oa.get(t)) !== show(t, ob.get(t))) { const n = targetName(t, knobs, numbers); rows.push([n.label, show(t, oa.get(t)), show(t, ob.get(t)), n.place]) }
  if (a.iters !== b.iters) rows.push(['Iterations', a.iters, b.iters])
  if (seeds(a) !== seeds(b)) rows.push(['Seeds', seeds(a), seeds(b)])
  if ((a.rulers ?? 0) !== (b.rulers ?? 0)) rows.push(['First rulers', a.rulers || 'fixed set', b.rulers || 'fixed set'])
  if ((a.climate ?? '') !== (b.climate ?? '')) rows.push(['Climate', climate(a.climate), climate(b.climate)])
  if (a.finalise !== b.finalise) rows.push(['Finalised', a.finalise ? 'yes' : 'no', b.finalise ? 'yes' : 'no'])
  if (!rows.length) return <p className="hintline">Both runs have the same source and settings.</p>
  return <table className="vals setdiff"><thead><tr><th>Set differently</th><th><i className="ka" />A</th><th><i className="kb" />B</th></tr></thead><tbody>{rows.map(([n, x, y, at], i) => <tr key={i}><th>{n}{at && <small> {at}</small>}</th><td>{x}</td><td>{y}</td></tr>)}</tbody></table>
}

type Diff = Awaited<ReturnType<typeof api.sourceDiff>>['literals'][number]
/** What the two versions themselves have different: numbers, lines, files. From here a number of A can be tried in B. */
function SourceDiffPanel({ a, b }: { a: Run; b: Run }) {
  const { data, error, isLoading } = useQuery({ queryKey: ['srcdiff', a.ref, a.sha, b.ref, b.sha], queryFn: () => whenRead(b.ref, () => whenRead(a.ref, () => api.sourceDiff(b.ref, a.ref))), enabled: a.ref !== b.ref, staleTime: Infinity }), [sel, setSel] = useState<string | null>(null), [on, setOn] = useState<ReadonlySet<string>>(new Set()), [q, setQ] = useState('')
  const l = data?.literals ?? [], changed = l.filter(x => x.from != null && x.to != null), added = l.filter(x => x.from == null), gone = l.filter(x => x.to == null), cur = l.find(x => x.id === sel) ?? l[0], ref = cur?.to == null ? a.ref : b.ref, place = useNumbers(ref, cur ? [cur.id] : []).get(cur?.id ?? '')
  if (a.ref === b.ref) return <p className="hintline">Both runs use the same source.</p>
  if (error) return <p className="note bad">{error.message}</p>
  if (isLoading || !data) return <Busy>Comparing the sources</Busy>
  if (data.files.length === 0 || data.files.every(f => /00-POP_Init/.test(typeof f === 'string' ? f : f.file))) return <p className="note">Both versions have the same script. {data.files.length ? 'Only the files with the result of a sim differ (00-POP_Init), and the simulation does not read them.' : ''}</p>
  const row = (x: Diff) => { const n = numberName(x.id, { key: x.key, of: x.of, file: x.file ?? '', line: x.line ?? 0 } as Literal); return (
    <tr key={x.id} className={cx(x.id === cur?.id && 'on')} onClick={() => setSel(x.id)}>
      <td className="tk">{x.from != null && x.to != null && <Tick checked={on.has(x.id)} title={`Take ${lit(x.from)} from A`} onChange={v => setOn(s => { const n = new Set(s); if (v) n.add(x.id); else n.delete(x.id); return n })} />}</td>
      <td>{x.from == null ? 'new' : lit(x.from)}</td><td>{x.to == null ? 'gone' : lit(x.to)}</td><td><button type="button" className="lnk">{n.name}</button> <small>{n.place}</small></td></tr>
  ) }
  const w = q.toLowerCase().split(/\s+/).filter(Boolean), fits = (x: Diff) => w.every(y => `${x.id} ${x.key ?? ''} ${x.stmt ?? ''}`.toLowerCase().includes(y)), group = (title: string, all: Diff[]) => { const s = all.filter(fits); return s.length > 0 && <Fragment key={title}><tr className="gh"><th colSpan={4}>{title}<small> {all.length.toLocaleString('en-US')}{s.length > 300 && `, the first 300 are shown`}</small></th></tr>{s.slice(0, 300).map(row)}</Fragment> }
  const all = changed.filter(fits).slice(0, 300), take = () => {
    const n = changed.filter(x => on.has(x.id))
    cloneRun(b); draft.set(d => ({ changes: { ...d.changes, ...Object.fromEntries(n.map(x => [x.id, { op: 'set' as const, value: x.from! }])) } }))
    toast(`B with ${n.length} number${n.length > 1 ? 's' : ''} of A stand${n.length > 1 ? '' : 's'} in Build`, 'ok'); go('build', '', { bt: 'numbers', kq: null })
  }
  return (
    <div className="sdiff">
      <p>{changed.length.toLocaleString('en-US')} number{changed.length === 1 ? '' : 's'} changed{added.length > 0 && `, ${added.length.toLocaleString('en-US')} new`}{gone.length > 0 && `, ${gone.length.toLocaleString('en-US')} gone`}. {data.files.length} file{data.files.length === 1 ? ' differs' : 's differ'}. {data.script_changes ? <Badge kind="warn">The script itself changed too</Badge> : 'The script around the numbers is the same.'}</p>
      {l.length > 12 && <SearchBox value={q} onChange={setQ} placeholder="Key, event, file or value" />}
      {l.length > 0 && <div className="scroll"><table className="khist"><thead><tr><th>{all.length > 0 && <Tick checked={all.every(x => on.has(x.id))} title="All that are shown" onChange={v => setOn(new Set(v ? all.map(x => x.id) : []))} />}</th><th><i className="ka" />A</th><th><i className="kb" />B</th><th>Number</th></tr></thead><tbody>{group('Changed', changed)}{group('New in B', added)}{group('Only in A', gone)}</tbody></table></div>}
      {changed.length > 0 && <p className="row"><Btn small disabled={!on.size} icon={<FlaskConical size={14} />} onClick={take}>{on.size ? `Build B with ${on.size} value${on.size > 1 ? 's' : ''} of A` : 'Build B with values of A'}</Btn><small>Tick what you suspect, run it, and see whether the difference goes away.</small></p>}
      {cur && place && <Snippet source={ref} file={place.file} line={place.line} mark={place.def} around={8} col={place.col} text={place.text} />}
      <details><summary>Files</summary><ul>{data.files.slice(0, 300).map(f => { const n = typeof f === 'string' ? f : f.file; return <li key={n}><FileDiff size={13} /> {n}</li> })}</ul></details>
    </div>
  )
}

/** With one throw of the dice on a side a difference can hardly be judged: the way out is one click away. */
function MoreSeeds({ a, b, judged }: { a: Run; b: Run; judged: Judged }) {
  const [wait, setWait] = useState(false), have = Math.min(seedCount(a), seedCount(b)), n = have < 4 ? 4 : 8
  if (have >= 8 || a.state !== 'done' || b.state !== 'done' || judged.loading || a.iters !== b.iters) return null
  const run = () => {
    setWait(true)
    Promise.all([a, b].map(r => api.createRun({ ...specOfRun(r), seed: a.seed, seeds: n }))).then(([x, y]) => { refreshQueue(); toast(`Both are queued with ${n} seeds each`, 'ok'); go('compare', '', { a: x.id, b: y.id }) }, fail).finally(() => setWait(false))
  }
  return <Btn small icon={<Dices size={14} />} disabled={wait} title="Queues both runs again with the same settings. Seeds that are computed already are not computed twice." onClick={run}>Run both with {n} seeds</Btn>
}

/** Two runs that were just queued: how far they are. */
function Waiting({ ids }: { ids: string[] }) {
  const a = useRun(ids[0]), b = useRun(ids[1]), bad = [a, b].find(r => r?.state === 'failed')
  return (
    <main className="center blank"><Empty title={bad ? 'One of the runs has failed' : 'Waiting for the runs'}>
      {[a, b].map((r, i) => r && <div key={r.id} className="waits"><i className={i ? 'kb' : 'ka'} /><button type="button" className="lnk" onClick={() => go('runs', r.id)}>{r.name}</button><small>{r.state === 'failed' ? r.error : r.state === 'queued' ? 'waiting for its turn' : `iteration ${r.iter} of ${r.iters}`}</small><Bar value={r.iter / r.iters} busy={r.state === 'running'} /></div>)}
      {!bad && <p>The comparison opens by itself. You can go on working: a message tells you when they are done.</p>}
    </Empty></main>
  )
}

export default function CompareView() {
  const [look, { w }] = useSize<HTMLElement>(), own = ui.use(s => s.presets)
  const ids = useSides(), A = useSide(ids.a), B = useSide(ids.b), ref = A?.run.ref ?? '', dark = isDark(), list = useAllKeys(ref), keys = useMemo(() => new Map(list.map(k => [k.key, k])), [list]), world = useWorld(ref).data, geo = useGeo(ref).data, sides = useMemo<Sides>(() => ({ a: A, b: B }), [A, B])
  const [expr, setExpr] = useText('v', START), [scope, setScope] = useParam('g', scopeC, 'province'), [by, setBy] = useParam('mb', byC, 'diff'), [iter, setIter] = useParam<number | null>('it', number as never, null), [noise] = useNoiseMode()
  const groups = useMemo(() => [...WORLD, ...(own.length ? [{ title: 'Your measures', hint: 'Marked with the star on the map', rows: own as { label: string; expr: string; unit?: string }[] }] : [])].map(g => ({ ...g, rows: g.rows.filter(m => needs(m.expr).every(k => keys.has(k))) })).filter(g => g.rows.length), [keys, own]), metrics = useMemo(() => groups.flatMap(g => g.rows), [groups]), exprs = metrics.map(m => m.expr)
  const base = useMemo(() => (world && A && keys.size > 30 ? { world, agg: null, sides, iter, keys } : null), [world, A, sides, iter, keys]), wctx = useMemo<Ctx | null>(() => (base ? { ...base, rows: base.world.whole } : null), [base]), ctx = useMemo<Ctx | null>(() => (base ? { ...base, rows: base.world.rows(scope) } : null), [base, scope])
  const pairs = usePairs(exprs, wctx), wsig = useSignals(B ? exprs : [], B ? wctx : null), view = useView(world, expr, scope, null, sides, iter, by, keys), judged = useSignals(B && !view?.error ? [expr] : [], B ? ctx : null), sig = judged.of[0] ?? null
  const paint = usePaint(view, by, { kind: 'auto', pal: '', rev: false, lo: null, hi: null, dark }), [ca] = useCourses(A, [expr], keys, world), [cb] = useCourses(B, [expr], keys, world)
  if (!ids.a) return <NoRun>A comparison needs two runs: MEIOU as it is, and one with a change.</NoRun>
  if (!ids.b) return <main className="center"><div className="chooseb"><h2>Compare “{A?.run.name}” with …</h2>{ids.lostB && <p className="note bad">The run B of this address does not exist (any more), or its author has not shared it.</p>}<RunMenu value="" onPick={v => v && setParams({ b: v }, true)} /></div></main>
  if (!A || !B) return <Waiting ids={[ids.a, ids.b]} />
  const lines: Line[] = [{ id: 'a', name: 'A', color: 'var(--a)', values: ca.values, x: ca.x, band: ca.band }, { id: 'b', name: 'B', color: 'var(--b)', values: cb.values, x: cb.x, band: cb.band }].filter(l => l.values.length)
  // what exists only at the end of a run is no mistake while it runs, only early
  const going = [A.run, B.run].filter(busy), common = Math.min(A.run.iter, B.run.iter), uneven = !going.length && A.run.iter !== B.run.iter, short = !going.length && Math.max(A.run.iter, B.run.iter) < 150
  const all = metrics.map((m, i) => { const a = pairs[i]?.a.values?.[0] ?? NaN, b = pairs[i]?.b?.values?.[0] ?? NaN; return { m, a, b, p: change(a, b), s: wsig.of[i]?.[0], error: pairs[i]?.a.error ?? pairs[i]?.b?.error } }), top = Math.max(0.02, ...all.filter(x => x.s !== NOISE && Number.isFinite(x.p)).map(x => Math.abs(x.p))), lost = all.filter(x => x.error), early = going.length > 0 && !!view?.error && / is only kept for the end /.test(view.error), empty = going.length > 0 && lost.length === all.length
  return (
    <main className="compare scroll">
      <section>
        {going.length > 0 && <p className="note"><Busy>{going.map(r => `“${r.name}” is at iteration ${r.iter} of ${r.iters}`).join(', ')}. The values follow.</Busy></p>}
        {uneven && iter == null && <div className="note warn uneven"><TriangleAlert size={15} aria-hidden /><div><b>The runs have different lengths: {A.run.iter} and {B.run.iter} iterations.</b> <span>Prices go on moving, so the ends are two different things.</span> <Btn small onClick={() => setIter(common, true)}>Compare both at iteration {common}</Btn></div></div>}
        <Settings a={A.run} b={B.run} />{(ownChanges(A.run) || ownChanges(B.run)) && <div className="row take">{ownChanges(B.run) && <SaveButton small of={{ run: B.run }} label={here => (here ? 'Take B’s numbers' : 'Download B’s numbers')} what={() => ({ run: B.run })} />}{ownChanges(A.run) && <SaveButton small kind="ghost" of={{ run: A.run }} label={here => (here ? 'Take A’s numbers' : 'Download A’s numbers')} what={() => ({ run: A.run })} />}</div>}
      </section>
      <section>
        <h2>{iter == null ? 'The world at the end' : `The world at iteration ${iter}`} <HelpLink page="Comparing-runs" what="comparing runs" /></h2>
        {iter != null && <p className="note"><span>Both runs after iteration {iter}. <button type="button" className="lnk" onClick={() => setIter(null, true)}>Back to the end</button></span></p>}
        {short && !uneven && iter == null && <p className="note">After {common} iterations prices still move. Good for the direction, not for the size.</p>}
        <Verdict id={B.run.id} against={A.run.id} />
        {empty ? <p className="hintline">The values of the whole world come with the last iteration.</p> : <>
        <table className="vals big"><thead><tr><th>Measure</th><th><i className="ka" />A</th><th><i className="kb" />B</th><th>Change</th><th title="Could the dice alone have done this?">More than dice?</th></tr></thead>
          {groups.filter(g => all.some(x => !x.error && g.rows.includes(x.m))).map(g => <tbody key={g.title}>{g.title && <tr className="gh"><th colSpan={5} title={g.hint}>{g.title}{g.hint && <small> {g.hint.toLowerCase()}</small>}</th></tr>}{all.filter(x => g.rows.includes(x.m) && !x.error).map(({ m, a, b, p, s }) => { const u = scaled([a, b], m.unit); return <tr key={m.expr} className={cx(m.expr === expr && 'on', s === NOISE && noise !== 'show' && 'faint')}><th><button type="button" className="lnk" onClick={() => setExpr(m.expr)}>{m.label}</button> <small>{u.unit}</small></th><td>{u.f(a)}</td><td>{u.f(b)}</td><td className="chg" title={`B − A: ${signed(b - a)}`}>{Number.isFinite(p) && s !== NOISE && <u className={p < 0 ? 'neg' : 'pos'} style={{ width: `${Math.min(1, Math.abs(p) / top) * 46}%` }} />}<span>{m.unit === '%' ? `${signed(b - a)} points` : a === 0 ? signed(b - a) : signedPct(p)}</span></td><td><Mark s={s} /></td></tr> })}</tbody>)}</table>
        {lost.length > 0 && <p className="hintline">{lost.length} measures have no value there: they are only kept for the end of a run.</p>}
        <p className="sighelp"><b>clear</b>: more than the dice can do, however small. <b>weak</b>: perhaps. <b>noise</b>: the dice do as much by themselves.</p>
        <p className="row"><small>{wsig.text}</small><MoreSeeds a={A.run} b={B.run} judged={wsig} /></p>
        </>}
        <p className="hintline">{LOG_NOTE}</p>
      </section>
      <section className="look" ref={look}>
        <div className="row"><h2>{titleOf(expr)} <small>{unitOf(expr)}</small></h2><div className="ex"><KeyInput label="Measure" keys={list} value={expr} onCommit={v => setExpr(v || null)} error={early ? undefined : view?.error} /></div></div>
        {early ? <p className="note"><Busy>{titleOf(expr)} comes with the last iteration.</Busy></p> : <>
        {lines.length > 0 && <LineChart x={lines[0].x!} height={180} label={`${titleOf(expr)}, both runs`} title="Course, world" sub={ca.band || cb.band ? 'Median of the seeds with their spread' : undefined} lines={lines} mark={iter} />}{(ca.error ?? cb.error) && (missing(expr, A).length ? <KeepCourse expr={expr} side={A} /> : <p className="hintline">{ca.error ?? cb.error}</p>)}
        <div className="row"><Sel label="By" value={scope} onChange={v => setScope(v)} options={SCOPES.map(s => ({ id: s.id, label: s.many }))} /><Seg small label="Sort by" value={by} onChange={v => setBy(v)} options={[{ id: 'diff', label: 'B − A' }, { id: 'ratio', label: 'Change %' }]} /><Btn small icon={<MapIcon size={14} />} onClick={() => go('map', '', { m: by, v: expr })}>Open on the map</Btn></div>
        <NoiseBar judged={judged} sig={sig} />
        <MiniMap geo={geo} world={world} refId={ref} height={Math.round(Math.min(620, Math.max(290, w * 0.33)))} stamp={`${paint?.domain}${view?.loading}${expr}${scope}${by}${ids.a}${ids.b}${noise}${sig?.reduce((x, y) => x + y, 0)}`} label="Change on the map, open it large" onClick={() => go('map', '', { m: by, v: expr })}
          fill={n => (view?.shown && paint && world ? fillOf(view, view.shown, paint, n, world, expr, dark, sig && noise !== 'show' ? r => (sig[r] === NOISE ? (noise === 'hide' ? 0 : FAINT) : 1) : undefined) : null)} />
        {paint && <p className="hintline mapkey"><i style={{ background: cssAt(paint.pal, 0) }} />lower in B <i style={{ background: cssAt(paint.pal, 0.5) }} />the same <i style={{ background: cssAt(paint.pal, 1) }} />higher. The scale ends at {by === 'diff' ? signed(paint.domain[1]) : `+${fmt(paint.domain[1])}%`}.</p>}
        {view?.a && view.b ? <Movers rows={view.rows} a={view.a} b={view.b} by={by} sig={sig} noise={noise} onOpen={i => { setParams({ m: by, v: expr, g: scope === 'province' ? null : scope }); flyTo(scope, view.rows.ids[i]) }} /> : !view?.error && <Busy>Loading values</Busy>}
        </>}
      </section>
      <section><h2>Changes in the script</h2><SourceDiffPanel a={A.run} b={B.run} /></section>
    </main>
  )
}
