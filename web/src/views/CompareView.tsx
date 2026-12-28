import { Dices, FileDiff, FlaskConical, Map as MapIcon } from 'lucide-react'
import { Fragment, useMemo, useState } from 'react'
import { api } from '../api'
import type { GeoScope, Literal, Run } from '../api/types'
import { fmt, lit, short, signed } from '../lib/format'
import { LOG_NOTE } from '../lib/keys'
import { numberName, targetName } from '../lib/number'
import { cssAt } from '../lib/palettes'
import { NOISE, SIGNAL_WORD } from '../lib/signal'
import { number, oneOf } from '../lib/url'
import { useGeo } from '../map/geo'
import { MiniMap } from '../map/MiniMap'
import { FAINT, fillOf, usePaint, useView } from '../map/values'
import { busy, type Ctx, type Sides, SCOPES, seedCount, useAllKeys, useClimateName, useKnobs, useNumbers, usePatches, useRun, useSide } from '../state/data'
import { useRunWorld } from '../state/saves'
import { dateWords } from '../lib/politics'
import { cloneRun, draft, specOfRun } from '../state/draft'
import { type Judged, useCourses, useSignals } from '../state/ensemble'
import { go, setParams, useParam, useText } from '../state/router'
import { fail, isDark, toast, ui } from '../state/store'
import { Badge, Bar, Btn, Busy, cx, Empty, SearchBox, Seg, Sel, Tick, useSize } from '../ui/base'
import { NoRun } from '../ui/Blank'
import { Verdict } from '../ui/Checks'
import { type Line, LineChart } from '../ui/Chart'
import { HelpLink } from '../ui/HelpLink'
import { Nothing } from '../ui/Nothing'
import { KeepCourse, missing } from '../ui/Keep'
import { LengthNote, lengths } from '../ui/Lengths'
import { KeyInput } from '../ui/KeyInput'
import { NoiseBar, useNoiseMode } from '../ui/Noise'
import { flyTo } from '../ui/Palette'
import { refreshQueue } from '../ui/Queue'
import { ownChanges, SaveButton } from '../ui/Save'
import { RunMenu, useSides } from '../ui/Slots'
import { Snippet } from '../ui/Source'
import { SourceName } from '../ui/SourcePicker'
import { Movers } from './compare/Movers'
import { Infographic } from './compare/Share'
import { useWorldValues, WorldTable } from './compare/World'
import { filesOf, sameFiles, useVersionDiff } from '../state/versions'
import { titleOf, unitOf } from './MapView'
import './pages.css'

/** Something that answers to most knobs, and that everybody knows. */
const START = 'TN_ProvPrc1', byC = oneOf<'diff' | 'ratio'>('diff', 'ratio'), scopeC = oneOf<GeoScope>('province', 'area', 'region', 'superregion', 'continent', 'trade_node', 'country')

/** What was set differently: source, patches, numbers, length. */
function Settings({ a, b }: { a: Run; b: Run }) {
  const climate = useClimateName(), knobs = useKnobs(b.ref).data?.knobs, patches = usePatches(b.ref).data, numbers = useNumbers(b.ref, [...a.overrides, ...b.overrides].map(o => o.target))
  const oa = new Map(a.overrides.map(o => [o.target, o])), ob = new Map(b.overrides.map(o => [o.target, o])), seeds = (r: Run) => (Array.isArray(r.seeds) ? r.seeds : [r.seeds ?? r.seed]), show = (t: string, o?: { op: string; value: number }) => { if (o) return `${o.op === 'scale' ? '×' : ''}${lit(o.value)}`; const was = targetName(t, knobs, numbers).was; return was == null ? 'default' : `${lit(was)} (default)` }
  const rows: [string, React.ReactNode, React.ReactNode, string?, string?][] = []
  if (a.ref !== b.ref || a.sha !== b.sha) { const same = a.ref === b.ref, name = (r: Run, k: string) => <Fragment key={k}><SourceName id={r.ref} />{same && <code> {short(r.sha)}</code>}</Fragment>; rows.push(['Source', name(a, 'a'), name(b, 'b')]) }
  const std = patches?.filter(p => p.default).map(p => p.id) ?? [], pa = a.patches ?? std, pb = b.patches ?? std
  for (const p of new Set([...pa, ...pb])) if (pa.includes(p) !== pb.includes(p)) rows.push([`Fix: ${patches?.find(x => x.id === p)?.title ?? p}`, pa.includes(p) ? 'on' : 'off', pb.includes(p) ? 'on' : 'off'])
  for (const t of new Set([...oa.keys(), ...ob.keys()])) if (show(t, oa.get(t)) !== show(t, ob.get(t))) { const n = targetName(t, knobs, numbers); rows.push([n.label, show(t, oa.get(t)), show(t, ob.get(t)), n.place]) }
  if (a.save || b.save) rows.push(['Date', ...[a, b].map(r => (r.save ? dateWords(r.save.date) : 'start of the campaign')) as [string, string]])
  if (a.ingame !== b.ingame && !a.save && !b.save) rows.push(['Simulated by', a.ingame ? 'the game' : 'SimMEIOU', b.ingame ? 'the game' : 'SimMEIOU'])
  else if (a.engine && b.engine && a.engine.split('+').at(-1) !== b.engine.split('+').at(-1)) rows.push(['SimMEIOU', ...[a, b].map(r => r.engine!.replace(/^\S+ /, '')) as [string, string], 'another version', 'Made with different versions of the program: run the older one again for a fair comparison'])
  // the numbers of the dice mean nothing to anybody: how many throws, and the numbers as a tooltip
  const long = a.iters !== b.iters && !a.save && !b.save, dice = seeds(a).join() !== seeds(b).join() && !a.ingame && !b.ingame, count = (r: Run) => (seeds(r).length > 1 ? `${seeds(r).length} seeds` : `seed ${seeds(r)[0]}`)
  if (long || dice) rows.push([long && dice ? 'Length and dice' : long ? 'Length' : 'Dice', ...[a, b].map(r => <span title={`Seeds: ${seeds(r).join(', ')}`}>{[long && `${r.iters} iterations`, dice && (r === b && count(a) === count(b) ? `${seeds(b).length} other seeds` : count(r))].filter(Boolean).join(', ')}</span>) as [React.ReactNode, React.ReactNode]])
  if ((a.rulers ?? 0) !== (b.rulers ?? 0) && !a.ingame && !b.ingame) rows.push(['First rulers', a.rulers || 'fixed set', b.rulers || 'fixed set'])
  if ((a.climate ?? '') !== (b.climate ?? '')) rows.push(['Climate', climate(a.climate), climate(b.climate)])
  if (a.finalise !== b.finalise) rows.push(['Finalised', a.finalise ? 'yes' : 'no', b.finalise ? 'yes' : 'no'])
  if (!rows.length) return <p className="hintline">Both runs have the same source and settings.</p>
  return <table className="vals setdiff"><thead><tr><th /><th><i className="ka" />A</th><th><i className="kb" />B</th></tr></thead><tbody>{rows.map(([n, x, y, at, hint], i) => <tr key={i} title={hint}><th>{n}{at && <small> {at}</small>}</th><td>{x}</td><td>{y}</td></tr>)}</tbody></table>
}

type Diff = Awaited<ReturnType<typeof api.sourceDiff>>['literals'][number]
/** What the two versions themselves have different: numbers, lines, files. From here a number of A can be tried in B. */
function SourceDiffPanel({ a, b }: { a: Run; b: Run }) {
  const { data, error, isLoading } = useVersionDiff(sameFiles(a, b) ? '' : filesOf(b), filesOf(a)), [sel, setSel] = useState<string | null>(null), [on, setOn] = useState<ReadonlySet<string>>(new Set()), [q, setQ] = useState('')
  const l = data?.literals ?? [], changed = l.filter(x => x.from != null && x.to != null), added = l.filter(x => x.from == null), gone = l.filter(x => x.to == null), cur = l.find(x => x.id === sel) ?? l[0], ref = filesOf(cur?.to == null ? a : b), place = useNumbers(ref, cur ? [cur.id] : []).get(cur?.id ?? '')
  if (sameFiles(a, b)) return <p className="hintline">Both runs use the same source.</p>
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
      {l.length > 0 && <div className="scroll"><table className="khist"><thead><tr><th>{all.length > 0 && <Tick checked={all.every(x => on.has(x.id))} title="All that are shown" onChange={v => setOn(new Set(v ? all.map(x => x.id) : []))} />}</th><th><i className="ka" />A</th><th><i className="kb" />B</th><th>Number</th></tr></thead><tbody>{group('Changed', changed)}{group('New in B', added)}{group('Only in A', gone)}</tbody></table></div>}{q && !l.some(fits) && <Nothing what="number" q={q} onClear={() => setQ('')} />}
      {changed.length > 0 && <p className="row"><Btn small disabled={!on.size} icon={<FlaskConical size={14} />} onClick={take}>{on.size ? `Build B with ${on.size} value${on.size > 1 ? 's' : ''} of A` : 'Build B with values of A'}</Btn><small>Tick what you suspect, run it, and see whether the difference goes away.</small></p>}
      {cur && place && <Snippet source={ref} file={place.file} line={place.line} mark={place.def} around={8} col={place.col} text={place.text} />}
      <details><summary>Files</summary><ul>{data.files.slice(0, 300).map(f => { const n = typeof f === 'string' ? f : f.file; return <li key={n}><FileDiff size={13} /> {n}</li> })}</ul></details>
    </div>
  )
}

/** With one throw of the dice on a side a difference can hardly be judged: the way out is one click away. */
function MoreSeeds({ a, b, judged }: { a: Run; b: Run; judged: Judged }) {
  const [wait, setWait] = useState(false), have = Math.min(seedCount(a), seedCount(b)), n = have < 4 ? 4 : 8
  if (have >= 8 || a.ingame || b.ingame || a.state !== 'done' || b.state !== 'done' || judged.loading || a.iters !== b.iters) return null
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
  const ids = useSides(), A = useSide(ids.a), B = useSide(ids.b), ref = A?.run.ref ?? '', dark = isDark(), list = useAllKeys(ref), keys = useMemo(() => new Map(list.map(k => [k.key, k])), [list]), world = useRunWorld(A?.run).data, geo = useGeo(ref).data, sides = useMemo<Sides>(() => ({ a: A, b: B }), [A, B])
  const [expr, setExpr] = useText('v', START), [scope, setScope] = useParam('g', scopeC, 'province'), [byP, setBy] = useParam('mb', byC, 'diff'), percent = unitOf(expr) === '%', by = percent ? 'diff' : byP, [iter, setIter] = useParam<number | null>('it', number as never, null), [noise] = useNoiseMode()
  const base = useMemo(() => (world && A && keys.size > 30 ? { world, agg: null, sides, iter, keys } : null), [world, A, sides, iter, keys]), wctx = useMemo<Ctx | null>(() => (base ? { ...base, rows: base.world.whole } : null), [base]), ctx = useMemo<Ctx | null>(() => (base ? { ...base, rows: base.world.rows(scope) } : null), [base, scope])
  const values = useWorldValues(A, B, iter, wctx, keys, own), view = useView(world, expr, scope, null, sides, iter, by, keys), judged = useSignals(B && !view?.error ? [expr] : [], B ? ctx : null), sig = judged.of[0] ?? null
  const paint = usePaint(view, by, { kind: 'auto', pal: '', rev: false, lo: null, hi: null, dark }), [ca] = useCourses(A, [expr], keys, world), [cb] = useCourses(B, [expr], keys, world)
  if (!ids.a) return <NoRun>A comparison needs two runs: MEIOU as it is, and one with a change.</NoRun>
  const same = !!ids.b && ids.a === ids.b
  if (!ids.b || same) return <main className="center pickb"><div className="chooseb"><div className="row"><h2>{same ? 'This is the same run' : `Compare “${A?.run.name ?? ''}” with …`}</h2><HelpLink page="Comparing-runs" what="comparing runs" /></div>{same && <p className="lead">A and B are both “{A?.run.name}”, so there is nothing to compare. Choose another run for B.</p>}{ids.lostB && <p className="note bad">The run B of this address does not exist (any more), or its author has not shared it.</p>}<RunMenu value="" not={ids.a} onPick={v => v && setParams({ b: v }, true)} /></div></main>
  if (!A || !B) return <Waiting ids={[ids.a, ids.b]} />
  const lines: Line[] = [{ id: 'a', name: 'A', color: 'var(--a)', values: ca.values, x: ca.x, band: ca.band }, { id: 'b', name: 'B', color: 'var(--b)', values: cb.values, x: cb.x, band: cb.band }].filter(l => l.values.length)
  // a graph of one run alone says nothing about the difference
  const drawn = lines.length === 2 && lines.every(l => Array.from(l.values).filter(Number.isFinite).length > 2)
  // what exists only at the end of a run is no mistake while it runs, only early
  const going = [A.run, B.run].filter(busy), common = Math.min(A.run.iter, B.run.iter), uneven = !!lengths(A.run, B.run, iter)?.uneven && !going.length, short = !going.length && Math.max(A.run.iter, B.run.iter) < 150
  const early = going.length > 0 && !!view?.error && / is only kept for the end /.test(view.error), empty = going.length > 0 && !values.loading && ![...values.of.values()].some(x => !x.error && Number.isFinite(x.a))
  // what cannot be judged says so once above the table, and not in every line
  const known = [...values.of.values(), ...values.others.map(o => ({ s: SIGNAL_WORD.indexOf(o.signal) }))].some(x => x.s), dice = <p className="row"><small>{values.judged.text}</small><MoreSeeds a={A.run} b={B.run} judged={values.judged} /></p>
  return (
    <main className="compare scroll">
      <section>
        <div className="row"><h2>Set differently</h2>{(ownChanges(A.run) || ownChanges(B.run)) && <span className="tools2">{ownChanges(A.run) && <SaveButton small kind="ghost" of={{ run: A.run }} label={here => (here ? 'Take A’s numbers' : 'Download A’s numbers')} what={() => ({ run: A.run })} />}{ownChanges(B.run) && <SaveButton small of={{ run: B.run }} label={here => (here ? 'Take B’s numbers' : 'Download B’s numbers')} what={() => ({ run: B.run })} />}</span>}</div>
        {going.length > 0 && <p className="note"><Busy>{going.map(r => `“${r.name}” is at iteration ${r.iter} of ${r.iters}`).join(', ')}. The values follow.</Busy></p>}
        <LengthNote a={A.run} b={B.run} iter={iter} onIter={i => setIter(i, true)} />
        <Settings a={A.run} b={B.run} />
      </section>
      <section>
        <div className="row"><h2>{iter == null ? 'The world at the end' : `The world at iteration ${iter}`}</h2>{iter != null && <button type="button" className="lnk" onClick={() => setIter(null, true)}>Show the end</button>}<span className="tools2"><Infographic a={A.run} b={B.run} v={values} iter={iter} world={world} geo={geo} ctx={base ? { ...base, rows: base.world.whole } : null} refId={ref} /></span></div>
        {short && !uneven && iter == null && <p className="note">After {common} iterations prices still move. Good for the direction, not for the size.</p>}
        {!A.run.ingame && !B.run.ingame && iter == null && <Verdict id={B.run.id} against={A.run.id} />}
        {empty ? <p className="hintline">The values of the whole world come with the last iteration.</p> : <>
        {!known && !values.loading && !uneven && dice}
        <WorldTable v={values} expr={expr} onPick={setExpr} known={known || values.judged.loading} at={uneven ? [Math.min(iter ?? A.run.iter, A.run.iter), Math.min(iter ?? B.run.iter, B.run.iter)] : undefined} />
        {values.lost > 0 && <p className="hintline">{values.lost} measures have no value there: they are only kept for the end of a run.</p>}
        {known && <><p className="sighelp"><b>clear</b>: more than the dice can do, however small. <b>weak</b>: perhaps. <b>noise</b>: the dice do as much by themselves.</p>
        {dice}</>}
        </>}
        <p className="hintline">{LOG_NOTE}</p>
      </section>
      <section className="look" ref={look}>
        <div className="row"><h2>{titleOf(expr)} <small>{unitOf(expr)}</small></h2><div className="ex"><KeyInput label="Measure" keys={list} value={expr} onCommit={v => setExpr(v || null)} error={early ? undefined : view?.error} /></div><HelpLink page="Comparing-runs" what="comparing runs" /></div>
        {early ? <p className="note"><Busy>{titleOf(expr)} comes with the last iteration.</Busy></p> : <>
        <div className="row"><Sel label="By" value={scope} onChange={v => setScope(v)} options={SCOPES.map(s => ({ id: s.id, label: s.many }))} />{percent ? <small title="This measure is a percentage already, so its change is given in points">B − A in points</small> : <Seg small label="Sort by" value={by} onChange={v => setBy(v)} options={[{ id: 'diff', label: 'B − A' }, { id: 'ratio', label: 'Change %' }]} />}<NoiseBar compact judged={judged} sig={sig} /><Btn small className="openmap" title="Open on the map" icon={<MapIcon size={14} />} onClick={() => go('map', '', { m: by, v: expr })}><span>Open on the map</span></Btn></div>
        <MiniMap geo={geo} world={world} refId={ref} height={Math.round(Math.min(620, Math.max(290, w * 0.33)))} stamp={`${paint?.stamp}${paint?.domain}${view?.loading}${expr}${scope}${by}${ids.a}${ids.b}${noise}${sig?.reduce((x, y) => x + y, 0)}`} label="Change on the map, open it large" onClick={() => go('map', '', { m: by, v: expr })}
          fill={n => (view?.shown && paint && world ? fillOf(view, view.shown, paint, n, world, expr, dark, sig && noise !== 'show' ? r => (sig[r] === NOISE ? (noise === 'hide' ? 0 : FAINT) : 1) : undefined) : null)} />
        {paint && <p className="hintline mapkey"><i style={{ background: cssAt(paint.pal, 0) }} />lower in B <i style={{ background: cssAt(paint.pal, 0.5) }} />the same <i style={{ background: cssAt(paint.pal, 1) }} />higher. The scale ends at {by === 'diff' ? signed(paint.domain[1]) : `+${fmt(paint.domain[1])}%`}.</p>}
        {view?.a && view.b ? <Movers unit={unitOf(expr)} rows={view.rows} a={view.a} b={view.b} by={by} sig={sig} noise={noise} onOpen={i => { setParams({ m: by, v: expr, g: scope === 'province' ? null : scope }); flyTo(scope, view.rows.ids[i]) }} /> : !view?.error && <Busy>Loading values</Busy>}
        {drawn ? <LineChart x={lines[0].x!} height={200} label={`${titleOf(expr)}, both runs`} title="Over time, world" sub={ca.band || cb.band ? 'Median of the seeds with their spread' : undefined} lines={lines} mark={iter} />
          : (ca.error || cb.error) && !view?.error && (missing(expr, A).length ? <KeepCourse expr={expr} side={A} /> : <p className="hintline">No graph over time: {ca.error && cb.error ? 'both runs keep' : `run ${ca.error ? 'A' : 'B'} keeps`} this value only for the end.</p>)}
        </>}
      </section>
      <section><h2>Changes in the script</h2><SourceDiffPanel a={A.run} b={B.run} /></section>
    </main>
  )
}
