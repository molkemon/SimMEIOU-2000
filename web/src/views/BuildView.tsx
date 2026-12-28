import { useQuery } from '@tanstack/react-query'
import { FlaskConical, Trash2, TriangleAlert, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import type { ClimateScenario, Knob } from '../api/types'
import { lit } from '../lib/format'
import { movedBy, targetName } from '../lib/number'
import { oneOf } from '../lib/url'
import { useKnobs, useMe, useNumbers, usePatches, useQueue, useRun, useRuns, useSources } from '../state/data'
import { change, draft, EMPTY, specOf } from '../state/draft'
import { useHistorySources } from '../state/history'
import { go, useParam, useText } from '../state/router'
import { fail, toast } from '../state/store'
import { Badge, Btn, Busy, covered, cx, Empty, Modal, Num, SearchBox, Seg, Sel, Tick } from '../ui/base'
import { Allowance, doneIn, queueRun, refreshQueue, startsIn } from '../ui/Queue'
import { HelpLink } from '../ui/HelpLink'
import { isLocalRef, SaveButton } from '../ui/Save'
import { defaultRun } from '../ui/Slots'
import { useAgainst, VersionHead, VersionList } from '../ui/Versions'
import { useVersionChanges } from '../state/versions'
import { phaseName, shortRef, SourceField, usePreparing, useSourceOf } from '../ui/SourcePicker'
import { KnobList, type Sort } from './build/Knobs'
import { Literals } from './build/Literals'
import './pages.css'

const SURE = [{ id: '1', label: 'Quick look', title: '1 seed' }, { id: '4', label: 'Solid', title: '4 seeds' }, { id: '8', label: 'Thorough', title: '8 seeds' }]
const tabC = oneOf('knobs', 'numbers'), sortC = oneOf<Sort>('impact', 'edits', 'recent', 'name')

function When({ iters, runs }: { iters: number; runs: number }) {
  const q = useQueue(), { data, error } = useQuery({ queryKey: ['estimate', iters, runs, q?.totals.running, q?.totals.waiting], queryFn: () => api.estimate(iters, runs), staleTime: 0, refetchInterval: 15_000 })
  if (error) return null
  const s = data && startsIn(data.eta_start_s)
  return <p className="when">{!s ? '\u00a0' : `${s[0].toUpperCase()}${s.slice(1)}, ${runs > 1 ? `all ${runs} runs ` : ''}${doneIn(data.eta_done_s)}${data.eta_quality === 'estimated' ? ' (estimate)' : ''}`}</p>
}
/** What a run of this length can say. */
const lengthHint = (n: number) => (n < 150 ? 'A quick look. Prices still move, so compare it only with runs of the same length.' : n < 300 ? 'Most prices have settled. The health checks are made for about 350.' : 'Long enough for prices to settle. MEIOU uses 350.')

/** The changed numbers: what it is, what it was, what it becomes. */
function ChangeList({ knobs }: { knobs: Knob[] }) {
  const ref = draft.use(s => s.ref), changes = draft.use(s => s.changes), ch = Object.entries(changes), numbers = useNumbers(ref, ch.map(c => c[0])), moved = useMemo(() => movedBy(knobs, changes), [knobs, changes])
  return <ul className="changes">{ch.map(([id, c]) => {
    const n = targetName(id, knobs, numbers), gone = n.knob?.available === false, over = moved.get(id)
    return (
      <li key={id} className={cx(gone && 'gone')}><span title={id}>{gone && <TriangleAlert size={13} aria-label="Not in this source" />}{n.label}{n.place && <small>{n.place}</small>}{over && <small className="warnc">Replaces what the knob “{over.knob.label}” sets here ({lit(over.value(n.was ?? 0))})</small>}</span>
        <b>{c.op === 'set' && n.was != null && <s>{lit(n.was)}</s>} {c.op === 'scale' && '×'}{lit(c.value)}</b><Btn small kind="ghost" aria-label={`Undo ${n.label}`} title="Back to the default" icon={<X size={13} />} onClick={() => change(id, null)} /></li>
    )
  })}</ul>
}

/** What the chosen version has set differently than run A, or than what it was made from. */
function Versus({ source, against }: { source: string; against: ReturnType<typeof useAgainst> }) {
  const [, setQ] = useText('kq'), [, setTab] = useParam('bt', tabC, 'knobs'), [, setGroup] = useText('kg')
  if (!against.base) return null
  return <div className="f"><VersionHead id={source} bases={against.bases} base={against.base} pick={against.pick} /><VersionList key={source + against.base.id} id={source} against={against.base} onKnob={l => { setTab(null); setGroup(null); setQ(l) }} /></div>
}

function Tray({ knobs, against }: { knobs: Knob[]; against: ReturnType<typeof useAgainst> }) {
  const d = draft.use(), patches = usePatches(d.ref).data, dice = useQuery({ queryKey: ['seeds'], queryFn: () => api.seeds(), staleTime: Infinity }).data ?? [], src = useSourceOf(d.ref), based = useRun(d.base_run ?? ''), [wait, setWait] = useState(false), [note, setNote] = useState(false), climate = useClimates(d.ref)?.find(c => c.id === d.climate && !c.default), me = useMe().data, on = d.patches ?? patches?.filter(p => p.default).map(p => p.id) ?? [], ch = Object.entries(d.changes), numbers = useNumbers(d.ref, ch.map(c => c[0]))
  // a run that failed is nothing to compare with: the one before it is
  useEffect(() => { if (based && /^(failed|cancelled)$/.test(based.state)) draft.set({ base_run: based.base_run }) }, [based])
  // a name says first what is special about the run: the version stands beside it everywhere
  const label = src?.label ?? shortRef(d.ref), first = ch[0] && targetName(ch[0][0], knobs, numbers), extra = climate?.label ?? (d.climate ? `climate ${d.climate}` : '')
  const auto = (first ? `${first.label} ${first.knob && ch[0][1].op === 'scale' ? '×' : ''}${lit(ch[0][1].value)}${ch.length > 1 ? ` and ${ch.length - 1} more` : ''}${extra ? `, ${extra}` : ''}` : extra ? `${extra} on ${label}` : `${label}${on.length ? ` + ${on.length > 1 ? `${on.length} fixes` : 'fix'}` : ''}`).slice(0, 110)
  const queue = () => {
    if (!d.ref || wait) return
    setWait(true)
    queueRun(specOf(d, on, d.name.trim() || auto)).then(r => { draft.set({ name: '', notes: '', base_run: r.id }); setNote(false) }, fail).finally(() => setWait(false))
  }
  const send = useRef(queue)
  send.current = queue
  // a number that is still being typed counts: leaving the field takes it over
  useEffect(() => { const f = (e: KeyboardEvent) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !covered()) { e.preventDefault(); (document.activeElement as HTMLElement | null)?.blur?.(); setTimeout(() => send.current(), 0) } }; addEventListener('keydown', f); return () => removeEventListener('keydown', f) }, [])
  const special = [d.seed !== 1 && `seed ${d.seed}`, d.rulers && 'other rulers', d.patches && patches && on.length !== patches.filter(p => p.default).length && (on.length ? `${on.length} fixes` : 'no fix'), climate?.label ?? (d.climate && `climate ${d.climate}`), d.every !== 10 && `every ${d.every} iterations kept`, !!d.also?.length && `${d.also.length} more kept over time`, !d.finalise && 'not finalised'].filter(Boolean)
  return (
    <aside className="tray" aria-label="This run">
      <h2>This run</h2>
      <div className="f"><span>Source</span><SourceField value={d.ref} onChange={ref => draft.set({ ref, base_run: undefined })} />
        {based && <small>Continues “{based.name}”: when it is done you can compare the two. <button type="button" className="lnk" onClick={() => draft.set({ base_run: undefined })}>Forget</button></small>}</div>
      {d.ref && <Versus source={d.ref} against={against} />}
      <div className="f"><span>Changes{ch.length > 0 && <i>{ch.length}</i>}{ch.length > 0 && <button type="button" className="lnk" onClick={() => { const old = d.changes; draft.set({ changes: {} }); toast('All changes removed', 'info', { label: 'Undo', run: () => draft.set({ changes: old }) }) }}>Remove all</button>}</span>
        {!ch.length ? <p className="hintline">{climate ? `Only the climate: ${climate.label}. No number changed by hand.` : 'Nothing changed yet. Move a knob, or queue the source as it is.'}</p> : <ChangeList knobs={knobs} />}</div>
      <div className="f"><span>Iterations</span><div className="row"><Num label="Iterations" value={d.iters} min={1} max={1000} step={10} width={70} onChange={v => draft.set({ iters: Math.round(v) })} /><Seg label="Usual lengths" value={String(d.iters)} onChange={v => draft.set({ iters: +v })} options={[50, 150, 350, 600].map(n => ({ id: String(n), label: String(n), title: lengthHint(n) }))} /></div><small>{lengthHint(d.iters)}</small></div>
      <div className="f"><span>How sure do you need to be?<HelpLink page="Dice-and-noise" what="dice and noise" /></span><Seg label="Number of seeds" value={String(d.seeds)} onChange={v => draft.set({ seeds: +v })} options={[...SURE, ...(SURE.some(s => s.id === String(d.seeds)) ? [] : [{ id: String(d.seeds), label: `${d.seeds} seeds` }])]} />
        <small>{d.seeds === 1 ? 'One throw of the dice. Good for a first look, but small differences cannot be told from chance.' : `The same script with ${d.seeds} different seeds. Results are the median, and comparisons show what is only noise.`}</small></div>
      <details className="more2"><summary><span>Dice, rulers, climate</span><small>{special.length ? special.join(', ') : on.length ? `standard, ${on.length} fix${on.length > 1 ? 'es' : ''} on` : 'standard'}</small></summary>
        <div className="f three"><label>Seed<Num label="Seed" value={d.seed} min={0} onChange={v => draft.set({ seed: Math.round(v) })} /></label><label title="Province values are kept every so many iterations. Less often saves space, more often gives a smoother playback.">Keep every<Num label="Keep provinces every n iterations" value={d.every} min={1} max={100} onChange={v => draft.set({ every: Math.round(v) })} /></label><Tick checked={d.finalise} title="Runs the closing step of the sim: growth, cleaning up" onChange={v => draft.set({ finalise: v })}>Finalise</Tick></div>
        {dice.length > 0 && <Sel label="Dice of a committed sim" value={dice.some(x => x.seed === d.seed) ? String(d.seed) : ''} onChange={v => draft.set({ seed: +v || 1 })} options={[{ id: '', label: 'Same dice as a committed sim …' }, ...dice.map(x => ({ id: String(x.seed), label: `Same dice as the sim of ${x.date} (${x.sha})` }))]} />}
        <div className="f"><label title="The game rolls skills and personalities for about a hundred rulers at every start, and what the AI is like. 0 is a fixed set; any other number rolls a new one, the same number always the same.">First rulers<Num label="First rulers" value={d.rulers ?? 0} min={0} max={2 ** 30 - 1} onChange={v => draft.set({ rulers: Math.round(v) || undefined })} /></label><small>{d.rulers ? `Rolled anew with the number ${d.rulers}` : 'The fixed set. Another number rolls new ones.'}</small></div>
        {patches && patches.length > 0 && <div className="f"><span>Fixes that are not in MEIOU yet</span>{patches.map(p => <div key={p.id}><Tick checked={on.includes(p.id)} onChange={v => draft.set({ patches: v ? [...on, p.id] : on.filter(x => x !== p.id) })}>{p.title}</Tick><small>{p.description}</small></div>)}</div>}
        <Climate source={d.ref} />
        {!!d.also?.length && <div className="f"><span>Also kept over time</span><p className="tags">{d.also.map(k => <Badge key={k}>{k}<button type="button" aria-label={`Do not keep ${k}`} onClick={() => draft.set({ also: d.also!.filter(x => x !== k) })}>×</button></Badge>)}</p></div>}
      </details>
      <label className="f">Name<input type="text" value={d.name} placeholder={auto} maxLength={120} onChange={e => draft.set({ name: e.target.value })} /></label>
      {note || d.notes ? <label className="f">Notes<textarea rows={2} value={d.notes} autoFocus={note} placeholder="What do you want to find out?" onChange={e => draft.set({ notes: e.target.value })} /></label> : null}
      <div className="row ends">{isLocalRef(d.ref) ? <p className="hintline">Stays on this machine until you publish it.</p> : <Tick checked={(d.visibility ?? (me?.private_runs ? 'private' : 'shared')) === 'private'} title={`Others do not find this run. In the queue they see “private sim” without name and source.${me?.local ? '' : ' The person who runs this server can see it.'}`} onChange={v => draft.set({ visibility: v ? 'private' : 'shared' })}>Only for me</Tick>}{!note && !d.notes && <button type="button" className="lnk" onClick={() => setNote(true)}>Add a note</button>}</div>
      <footer>{ch.length > 0 && <SaveButton small of={{ ref: d.ref }} what={() => ({ draft: specOf(d, on, d.name.trim() || auto) })} />}<Allowance /><When iters={d.iters} runs={d.seeds} /><div className="row"><Btn kind="primary" disabled={!d.ref || wait} title="Ctrl + Enter, from anywhere in Build" icon={<FlaskConical size={15} />} onClick={queue}>{wait ? 'Queueing' : d.seeds > 1 ? `Queue ${d.seeds} runs` : 'Queue this run'}</Btn><small className="kbdhint">Ctrl Enter</small><Btn kind="ghost" aria-label="Start over" title="Start over" icon={<Trash2 size={15} />} onClick={() => { const old = draft.get(); draft.set({ ...EMPTY, ref: old.ref, patches: null, base_run: undefined, climate: undefined, rulers: undefined, also: old.also }); setNote(false); toast('Started over', 'info', { label: 'Undo', run: () => draft.set(old) }) }} /></div></footer>
    </aside>
  )
}

/** Climate scenarios, the Little Ice Age among them, with what they shift and how sure that is. */
const useClimates = (source: string) => useQuery({ queryKey: ['climates', source], queryFn: () => api.climates(source), enabled: !!source, staleTime: Infinity }).data
function Climate({ source }: { source: string }) {
  const data = useClimates(source), id = draft.use(s => s.climate), sources = useHistorySources()
  if (!data?.length) return null
  const std = data.find(c => c.default) ?? data[0], cur = data.find(c => c.id === id) ?? std, sign = (v?: number) => (v == null ? '–' : `${v > 0 ? '+' : ''}${lit(v)}`.replace('-', '−'))
  return (
    <div className="f"><span>Climate<HelpLink page="Climate-and-the-Little-Ice-Age" what="climate and the Little Ice Age" /></span>
      <Sel label="Climate" value={cur.id} onChange={v => draft.set({ climate: v === std.id ? undefined : v })} options={data.map(c => ({ id: c.id, label: c.period ? `${c.label} (${c.period})` : c.label }))} />
      {cur.description && <small>{cur.description}</small>}
      {!!cur.regions?.length && <details className="clim"><summary>Shifts by region</summary><table className="vals"><thead><tr><th>Region</th><th>°C</th><th>Rain</th><th>Conf.</th></tr></thead><tbody>{joined(cur.regions).map(r => <tr key={r.region} title={r.source ? sources.get(r.source)?.title ?? r.source : undefined}><th>{r.label ?? r.region}</th><td>{sign(r.temp)}{r.temp_low != null && r.temp_high != null && <small> {sign(r.temp_low)} to {sign(r.temp_high)}</small>}</td><td>{r.rain == null || r.rain === 1 ? 'same' : `×${lit(r.rain)}`}</td><td>{r.confidence ?? '–'}</td></tr>)}</tbody></table>{cur.sources?.map(s => <p key={s}><small>{sources.get(s)?.title ?? s}</small></p>)}</details>}
    </div>
  )
}

/** One region of the climate stands for several superregions of the map, all with the same shift: it is listed once. */
function joined(l: NonNullable<ClimateScenario['regions']>) { const seen = new Set<string>(); return l.filter(r => { const k = [r.label ?? r.region, r.temp, r.temp_low, r.temp_high, r.rain, r.confidence, r.source].join('|'); return !seen.has(k) && seen.add(k) }) }

/** The last range of every knob, so that the next sweep starts from it. */
const RANGE = new Map<string, [number, number, number]>()
function SweepForm({ k, knobs, onClose }: { k: Knob; knobs: Knob[]; onClose: () => void }) {
  const d = draft.use(), patches = usePatches(d.ref).data, old = RANGE.get(k.id), [from, setFrom] = useState(old?.[0] ?? Number(Math.max(k.min, k.value * 0.5).toPrecision(3))), [to, setTo] = useState(old?.[1] ?? Number(Math.min(k.max, k.value * 1.5).toPrecision(3))), [n, setN] = useState(old?.[2] ?? 5), [wait, setWait] = useState(false)
  // two sweeps of one knob differ in what else was set: that belongs into the name
  const rest = Object.entries(d.changes).filter(([id]) => id !== k.id), numbers = useNumbers(d.ref, rest.map(r => r[0])), others = rest.map(([id, c]) => `${targetName(id, knobs, numbers).label} ${c.op === 'scale' ? '×' : ''}${lit(c.value)}`), [name, setName] = useState<string | null>(null), auto = `Sweep: ${k.label}${others.length ? `, with ${others.slice(0, 2).join(', ')}${others.length > 2 ? ` and ${others.length - 2} more` : ''}` : ''}`.slice(0, 110)
  const log = !!k.log && from > 0, vals = [...new Set(Array.from({ length: n }, (_, i) => { const t = n > 1 ? i / (n - 1) : 0, v = log ? from * (to / from) ** t : from + (to - from) * t; return Number((Math.round(v / k.step) * k.step).toFixed(6)) }))]
  const start = () => { setWait(true); RANGE.set(k.id, [from, to, n]); api.createSweep(specOf(d, d.patches ?? patches?.filter(p => p.default).map(p => p.id) ?? [], name?.trim() || auto), k.id, vals).then(s => { refreshQueue(); go('runs', `sweep:${s.sweep_id}`); toast(`${s.runs.length} runs are queued`, 'ok') }, fail).finally(() => setWait(false)) }
  return (
    <Modal label="Sweep" className="sweepform" onClose={onClose}>
      <header><h2>Sweep: {k.label}</h2></header>
      <p className="lead">One run per value, everything else as in “This run”. The result shows how each measure answers to this knob.</p>
      <label className="f">Name<input type="text" value={name ?? ''} placeholder={auto} onChange={e => setName(e.target.value)} /></label>
      {others.length > 0 && <p className="note">In every run of the sweep: {others.join(', ')}</p>}
      <div className="row"><label className="f">From<Num label="From" value={from} step={k.step} onChange={setFrom} width={90} /></label><label className="f">To<Num label="To" value={to} step={k.step} onChange={setTo} width={90} /></label><label className="f">Values<Num label="Number of values" value={n} min={2} max={25} onChange={v => setN(Math.round(v))} width={60} /></label></div>
      <p className="vals2">{vals.map(v => <span key={v} className={cx(v === k.value && 'def')}>{k.mode === 'scale' && '×'}{lit(v)}</span>)}</p>
      {d.seeds > 1 && <p className="hintline">{vals.length} values with {d.seeds} seeds each make {vals.length * d.seeds} runs.</p>}
      <When iters={d.iters} runs={vals.length * d.seeds} />
      <footer><Btn kind="primary" disabled={wait || !d.ref} onClick={start}>Queue {vals.length * d.seeds} runs</Btn><Btn kind="ghost" onClick={onClose}>Cancel</Btn></footer>
    </Modal>
  )
}

const NO: Knob[] = []
export default function BuildView() {
  const ref = draft.use(s => s.ref), nCh = draft.use(s => Object.keys(s.changes).length), runs = useRuns().data, sources = useSources().data, { data, error, isFetching } = useKnobs(ref)
  const [tab, setTab] = useParam('bt', tabC, 'knobs'), [q, setQ] = useText('kq'), [group, setGroup] = useText('kg'), [sort, setSort] = useParam('ks', sortC, 'impact'), [only, setOnly] = useState(false), [moved, setMoved] = useState(false), [sweep, setSweep] = useState<Knob | null>(null)
  // a first visit starts from the version everybody works on, whatever other branches and runs there are
  const std = useQuery({ queryKey: ['status'], queryFn: () => api.status(), staleTime: 300_000 }), prep = usePreparing(ref), waiting = !!(prep && !prep.error && prep.phase !== 'map')
  useEffect(() => { if (!ref && sources && !std.isLoading) { const r = sources.items.find(s => s.id === std.data?.base_ref)?.id ?? defaultRun(runs)?.ref ?? sources.items.find(s => s.kind === 'remote_branch')?.id; if (r) draft.set({ ref: r }) } }, [ref, runs, sources, std.data, std.isLoading])
  const against = useAgainst(ref), ver = useVersionChanges(ref, against.base?.id ?? '').data, versus = useMemo(() => new Map(ver?.knobs.map(m => [m.knob.id, m])), [ver])
  const count = useMemo(() => { const m = new Map<string, number>(); for (const k of data?.knobs ?? []) m.set(k.group, (m.get(k.group) ?? 0) + 1); return m }, [data])
  return (
    <main className="build">
      <div className="bmain">
        <div className="bbar">
          <div className="tabs" role="tablist"><button type="button" role="tab" aria-selected={tab === 'knobs'} onClick={() => setTab('knobs')}>Knobs<i>{data?.knobs.length}</i></button><button type="button" role="tab" aria-selected={tab === 'numbers'} onClick={() => setTab('numbers')}>Every number</button></div>
          <SearchBox value={q} onChange={v => setQ(v)} placeholder={tab === 'knobs' ? 'What do you want to move? For example: peasants food' : 'Search the script: key, event, file or value'} />
          {tab === 'knobs' && <><Sel label="Sort by" value={sort} onChange={setSort} options={[{ id: 'impact', label: 'Most impact first' }, { id: 'edits', label: 'Most often changed' }, { id: 'recent', label: 'Changed last' }, { id: 'name', label: 'By name' }]} />{(nCh > 0 || only) && <Tick checked={only} title="Only the knobs you have changed" onChange={setOnly}>Changed ({nCh})</Tick>}{versus.size > 0 && <Tick checked={moved} title={`Only the knobs this version has set differently than ${against.base!.label}`} onChange={setMoved}>Different ({versus.size})</Tick>}</>}<HelpLink page="Changing-numbers" at={tab === 'numbers' ? 'every-number' : undefined} what="changing numbers" />
        </div>
        {tab === 'numbers' ? <Literals source={ref} knobs={data?.knobs ?? NO} q={q} waiting={waiting ? phaseName(prep) || 'Reading the script' : ''} /> : (
          <div className="bknobs">
            <nav aria-label="Groups"><button type="button" className={cx(!group && 'on')} onClick={() => setGroup(null)}>All<i>{data?.knobs.length}</i></button>{data?.groups.map(g => <button type="button" key={g.id} title={g.description} className={cx(group === g.id && 'on')} onClick={() => setGroup(g.id)}>{g.label}<i>{count.get(g.id) ?? 0}</i></button>)}</nav>
            <div className={cx('scroll', isFetching && data && 'dim')}>{prep?.error && !data ? <Empty title="This version could not be read">{prep.error}</Empty> : error ? <Empty title="The knobs could not be loaded">{error.message}</Empty> : !data ? <div className="center"><Busy>{prep && !prep.error ? `${phaseName(prep)}. The knobs come with the script of this version` : ref || !sources ? 'Loading knobs' : 'Choose a source'}</Busy></div> : <KnobList groups={data.groups} knobs={data.knobs} q={q} group={group} sort={sort} onlyChanged={only} versus={versus} onlyMoved={moved && versus.size > 0} than={against.base?.id.startsWith('run:') ? 'A' : against.base?.label ?? ''} source={ref} onSweep={setSweep} onNumbers={() => setTab('numbers')} onClear={() => setQ(null)} />}</div>
          </div>
        )}
      </div>
      <Tray knobs={data?.knobs ?? []} against={against} />
      {sweep && <SweepForm k={sweep} knobs={data?.knobs ?? []} onClose={() => setSweep(null)} />}
    </main>
  )
}
