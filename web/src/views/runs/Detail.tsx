import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeftRight, ChartLine, Copy, Dices, Globe, Lock, Map as MapIcon, Pin, PinOff, RotateCw, Square, Trash2, TriangleAlert } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api } from '../../api'
import type { Run, RunPatch, RunProgress } from '../../api/types'
import { ago, duration, fmt, lit, short } from '../../lib/format'
import { logOf } from '../../lib/keys'
import { targetName } from '../../lib/number'
import { busy, isEnsemble, seedCount, useClimateName, useKnobs, useMe, useNumbers, usePatches, useRun, useSide } from '../../state/data'
import { cloneRun, specOfRun } from '../../state/draft'
import { getLoc, go, setParams } from '../../state/router'
import { useLines } from '../../state/colours'
import { fail, toast, ui } from '../../state/store'
import { Badge, Bar, Btn, cx, Modal, Tick } from '../../ui/base'
import { type Line, LineChart } from '../../ui/Chart'
import { Early, tally, useChecks, Verdict } from '../../ui/Checks'
import { doneIn, queueRun, refreshQueue } from '../../ui/Queue'
import { useSides } from '../../ui/Slots'
import { SourceName, useSourceOf } from '../../ui/SourcePicker'
import { useAgainst, VersionHead, VersionList } from '../../ui/Versions'
import { filesOf } from '../../state/versions'
import { Menu, MenuItem } from '../code/ui'
import { Ask } from './Ask'

const cut = (s: string) => (s.length > 24 ? `${s.slice(0, 23)}…` : s)

export const STATE: Record<Run['state'], string> = { queued: 'Waiting', running: 'Running', done: 'Done', failed: 'Failed', cancelled: 'Cancelled' }
export const PrivateBadge = ({ mine = true }: { mine?: boolean }) => <Badge kind="local" icon={<Lock size={11} />} title="Others do not find this run. In the queue they see “private sim”.">{mine ? 'Only for me' : 'Private'}</Badge>
export const LocalBadge = () => <Badge kind="local" icon={<Lock size={11} />} title="Made from a folder or local branch of this machine. Only visible here.">Only on this machine</Badge>

/** Progress events of a run, with every sample kept for the live charts. */
export function useLive(r: Run | undefined) {
  const c = useQueryClient(), [p, setP] = useState<RunProgress | null>(null), [samples, setS] = useState<{ x: number[]; v: Record<string, number[]> }>({ x: [], v: {} }), [log, setLog] = useState<string[]>([]), id = r && busy(r) ? r.id : ''
  useEffect(() => {
    setP(null); setS({ x: [], v: {} }); setLog([])
    if (!id) return
    return api.runEvents(id, {
      progress: e => { setP(e); if (e.sample) setS(s => { if (s.x.at(-1) === e.iter) return s; const v = { ...s.v }; for (const k in e.sample) v[k] = [...(v[k] ?? []), e.sample[k]]; return { x: [...s.x, e.iter], v } }) },
      state: () => { void c.invalidateQueries({ queryKey: ['runs'] }) }, log: l => setLog(o => [...o.slice(-200), l]),
    })
  }, [id, c])
  return { p, samples, log }
}

/** What the engine calls its steps. Counting years needs no word. */
const PHASES: Record<string, string> = { iterate: '', finalise: 'closing step', finalize: 'closing step', prepare: 'getting ready', load: 'reading the script', compile: 'reading the script', write: 'saving the result', setup: 'getting ready' }
const step = (p?: string | null) => { const t = p ? PHASES[p.toLowerCase()] ?? p.toLowerCase() : ''; return t ? `, ${t}` : '' }
/** One of MEIOU's own graphs, for the page of a run. */
function LogGraph({ r, id }: { r: Run; id: string }) {
  const look = useLines(), { data: g } = useQuery({ queryKey: ['graph', r.id, id, busy(r) ? Math.floor(r.iter / 10) : r.state, false], queryFn: () => api.graph(r.id, id), staleTime: Infinity, retry: false, placeholderData: p => p }), lines = useMemo<Line[]>(() => { const l = look.graph(g?.series ?? []); return g?.series.map((s, i) => ({ id: s.name, name: s.name, values: s.values, x: g.x, ...l[i] })) ?? [] }, [g, look])
  return g && lines.length > 0 ? <LineChart title={<button type="button" className="lnk" onClick={() => go('charts', '', { a: r.id, gid: id })}>{g.title}</button>} sub={g.unit} x={g.x} lines={lines} height={220} label={g.title} format={g.format === 'percent' ? v => (v == null ? '–' : `${fmt(v * 100)}%`) : undefined} /> : null
}
/** How long it took. The computing time of several seeds is the sum of theirs, and they run side by side. */
export function took(r: Run): string {
  const n = seedCount(r), speed = `${fmt((r.iter * n) / r.seconds!)} iterations per second`, wall = r.started && r.finished ? (Date.parse(r.finished) - Date.parse(r.started)) / 1000 : NaN
  return n > 1 ? `${duration(r.seconds)} of computing for ${n} runs${wall > 1 ? `, ${duration(wall)} by the clock` : ''}, ${speed} each` : `${duration(r.seconds)}, ${speed}`
}

function Publish({ r, onClose, onDone }: { r: Run; onClose: () => void; onDone: () => void }) {
  return (
    <Modal label="Publish this run" className="sweepform" onClose={onClose}>
      <header><h2>Publish “{r.name}”</h2></header>
      <p>Everybody who can log in to this SimMEIOU will then see:</p>
      <ul className="bul"><li>all results of this run: map, tables, charts, checks and exports,</li><li>its name, notes and tags, and the numbers you changed,</li><li>the lines of script around those numbers and the comparison with other sources, including edits you have not committed.</li></ul>
      <p className="lead">They will not see the folder's path, its other files, or your other runs. You can take it back later, but not what somebody already copied.</p>
      <footer><Btn kind="primary" icon={<Globe size={15} />} onClick={() => { api.patchRun(r.id, { visibility: 'shared' }).then(() => { toast('The run is published', 'ok'); onDone(); onClose() }, fail) }}>Publish</Btn><Btn kind="ghost" onClick={onClose}>Keep it here</Btn></footer>
    </Modal>
  )
}

export function Detail({ r }: { r: Run }) {
  const c = useQueryClient(), me = useMe().data, mine = !!me && (me.admin || me.name === r.author), { p, samples, log } = useLive(r), knobs = useKnobs(r.ref).data?.knobs, patches = usePatches(r.ref).data, src = useSourceOf(r.ref), side = useSide(r.id)
  const [name, setName] = useState(r.name), [notes, setNotes] = useState(r.notes ?? ''), [tag, setTag] = useState(''), [sure, setSure] = useState(false), [pub, setPub] = useState(false)
  useEffect(() => { setName(r.name); setNotes(r.notes ?? ''); setSure(false) }, [r.id]) // eslint-disable-line react-hooks/exhaustive-deps
  const again = () => c.invalidateQueries({ queryKey: ['runs'] }), save = (x: RunPatch) => api.patchRun(r.id, x).then(again, fail)
  const many = isEnsemble(r), iter = p?.iter ?? r.iter, moved = src?.sha && r.sha && src.sha !== r.sha && src.kind.endsWith('branch')
  const numbers = useNumbers(r.ref, r.overrides.map(o => o.target)), from = useRun(r.base_run ?? ''), checks = useChecks(r).data, fixes = (r.patches ?? patches?.filter(p => p.default).map(p => p.id) ?? []).map(x => patches?.find(q => q.id === x)?.title ?? x)
  useEffect(() => { if (ui.get().failed.includes(r.id)) ui.set(s => ({ failed: s.failed.filter(x => x !== r.id) })) }, [r.id])
  const against = useAgainst(r.ref, r), read = r.state === 'done' && !!against.base
  const made = from?.state === 'done' && r.state === 'done', sides = useSides(), runA = useRun(sides.a), A = runA?.id === r.id ? undefined : runA, withA = A ? 'Run A of the header as A, this one as B' : 'It is run A: choose what to compare it with', compare = () => go('compare', '', A ? { b: r.id, it: null } : { a: r.id, b: null, it: null })
  const live = Object.entries(samples.v), climate = useClimateName(), base = useQuery({ queryKey: ['baseline'], queryFn: () => api.baseline(), staleTime: 300_000 }).data
  return (
    <div className="detail">
      <header>
        <input type="text" className="title" aria-label="Name" value={name} disabled={!mine} onChange={e => setName(e.target.value)} onBlur={() => { if (name.trim() && name !== r.name) void save({ name: name.trim() }); else setName(r.name) }} onKeyDown={e => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur() }} />
        {r.state !== 'done' && <Badge kind={r.state}>{STATE[r.state]}</Badge>}{r.pinned && <Badge title="It is run A whenever nothing else is chosen, and it is never cleaned up">Pinned</Badge>}{base?.id === r.id && <Badge title="Differences between single runs are held against the spread of this ensemble">Measure of the noise</Badge>}{r.visibility === 'local' && <LocalBadge />}{r.visibility === 'private' && <PrivateBadge mine={me?.name === r.author} />}
      </header>
      <div className="row">
        {(r.state === 'failed' || r.state === 'cancelled') && <Btn kind="primary" small icon={<RotateCw size={14} />} title="Queue the same run again, with the source as it is now" onClick={() => void queueRun(specOfRun(r)).then(n => go('runs', n.id), fail)}>Run again</Btn>}
        <Btn kind={r.state === 'done' ? 'primary' : 'plain'} small icon={<MapIcon size={14} />} disabled={r.iter === 0 || !side} onClick={() => go('map', '', { a: r.id, it: null, ...(r.state !== 'done' && { v: 'TN_ProvPrc1' }) })}>Open on the map</Btn>
        {made ? <Btn small icon={<ArrowLeftRight size={14} />} title="The run this one was made from as A, this one as B" onClick={() => go('compare', '', { a: from!.id, b: r.id, it: null })}>Compare with “{cut(from!.name)}”</Btn>
          : <Btn small icon={<ArrowLeftRight size={14} />} disabled={r.iter === 0} title={withA} onClick={compare}>{A ? `Compare with “${cut(A.name)}”` : 'Compare …'}</Btn>}
        <Btn small icon={<ChartLine size={14} />} disabled={r.iter === 0} onClick={() => go('charts', '', { a: r.id })}>Charts</Btn>
        <Btn small icon={<Copy size={14} />} title="Take its source and changes into the builder" onClick={() => { cloneRun(r); go('build') }}>Build on this</Btn>
        {mine && busy(r) && <Btn small kind="danger" icon={<Square size={13} />} onClick={() => api.cancelRun(r.id).then(refreshQueue, fail)}>Cancel</Btn>}
        {(mine || made) && <Menu label="More" width={300} align="start">
          {made && <MenuItem icon={<ArrowLeftRight size={14} />} title={withA} onClick={compare}>{A ? `Compare with “${cut(A.name)}”` : 'Compare with another run'}</MenuItem>}
          {mine && <MenuItem title="The newest pinned run is run A whenever nothing else is chosen: pin the version you measure against. Pinned runs are never cleaned up." icon={r.pinned ? <PinOff size={14} /> : <Pin size={14} />} onClick={() => { if (!getLoc().arg) go('runs', r.id); void save({ pinned: !r.pinned }) }}>{r.pinned ? 'Unpin' : 'Pin as base'}</MenuItem>}
          {me?.admin && many && r.state === 'done' && seedCount(r) > 2 && base?.id !== r.id && <MenuItem icon={<Dices size={14} />} title="Hold differences between single runs against the spread of this ensemble. Best for an unchanged version." onClick={() => void api.setBaseline(r.id).then(() => c.invalidateQueries({ queryKey: ['baseline'] }), fail)}>Use as measure of the noise</MenuItem>}
          {me?.features.publish && r.visibility === 'local' && <MenuItem icon={<Globe size={14} />} onClick={() => setPub(true)}>Publish …</MenuItem>}
          {me?.features.publish && r.visibility === 'shared' && /^(folder|local_branch)/.test(r.ref) && <MenuItem icon={<Lock size={14} />} onClick={() => void save({ visibility: 'local' })}>Take back: only on this machine</MenuItem>}
          {me?.name === r.author && (r.visibility === 'private' || (r.visibility === 'shared' && !/^(folder|local|run)/.test(r.source?.id ?? r.ref))) && <Tick checked={r.visibility === 'private'} title="Whether others with access to this server see this run" onChange={v => void save({ visibility: v ? 'private' : 'shared' })}>Only for me</Tick>}
          {mine && !busy(r) && <MenuItem icon={<Trash2 size={14} />} onClick={() => setSure(true)}>Delete …</MenuItem>}
        </Menu>}
      </div>
      {sure && <Ask yes="Delete" onYes={() => { api.deleteRun(r.id).then(() => { const p = getLoc().params; setParams({ ...(p.a === r.id && { a: null }), ...(p.b === r.id && { b: null }) }); go('runs'); void again() }, fail) }} onNo={() => setSure(false)}>Delete <b>“{r.name}”</b> for good? Its results, settings and notes are gone.</Ask>}
      {r.error && <div className="note bad"><TriangleAlert size={15} /><div><b>{r.iter ? `Stopped at iteration ${r.iter} of ${r.iters}` : 'Stopped before the first iteration'}</b><p>{r.error}</p></div></div>}
      {r.state === 'done' && !r.ingame && <Verdict id={r.id} />}{r.state === 'done' && tally(checks, 'early') > 0 && <Early r={r} />}
      {busy(r) && <div className="prog"><Bar value={iter / r.iters} busy={r.state === 'running'} /><p><b>{iter}</b> of {r.iters} iterations{many && ', mean of all seeds'}{step(p?.phase)}{r.state === 'queued' ? ', waiting for its turn' : `, ${doneIn(p?.eta_s)}`}</p></div>}
      {live.length > 0 && <div className="multiples">{live.map(([k, v]) => <LineChart key={k} title={logOf(k).label} sub={logOf(k).unit} x={samples.x} lines={[{ id: k, name: k, color: 'var(--a)', values: v.map(x => x * logOf(k).mul) }]} height={120} range={[0, r.iters]} label={k} />)}</div>}
      {!r.ingame && (r.state === 'done' || (busy(r) && r.iter > 5 && !live.length)) && <div className="multiples two">{['prices', 'wealth_per_lower'].map(g => <LogGraph key={g} r={r} id={g} />)}</div>}
      {many && r.state === 'done' && <p className="hintline">Every line is the median of {seedCount(r)} seeds.</p>}
      <div className="cols2">
        <section><h3>Changed in SimMEIOU{r.overrides.length > 0 && ` (${r.overrides.length})`}</h3>{r.overrides.length ? <ul className="changes">{r.overrides.map(o => { const n = targetName(o.target, knobs, numbers); return <li key={o.target}><span title={o.target}>{n.label}{n.place && <small>{n.place}</small>}</span><b>{o.op === 'set' && n.was != null && <s>{lit(n.was)}</s>} {o.op === 'scale' && '×'}{lit(o.value)}</b></li> })}</ul> : <p className="hintline">{r.climate ? `None by hand. The climate scenario “${climate(r.climate)}” shifts temperatures and rain.` : fixes.length ? `No number changed by hand. ${fixes.length === 1 ? 'One fix' : `${fixes.length} fixes`} that MEIOU does not have yet ${fixes.length === 1 ? 'is' : 'are'} on: ${fixes.join(', ')}.` : 'No number. The run used the version as it is.'}</p>}</section>
        <section><h3>Set-up</h3><dl className="facts">
          <div><dt>Source</dt><dd><SourceName id={r.ref} />{r.sha && <code> {short(r.sha)}</code>}</dd></div>{moved && <div><dt /><dd className="hintline"><TriangleAlert size={13} />The branch has moved since, to {short(src!.sha)}</dd></div>}
          {r.save ? <div><dt>File</dt><dd>{r.save.file}</dd></div> : <div><dt>Iterations</dt><dd>{r.iters}{r.finalise ? ', finalised' : ', not finalised'}</dd></div>}{!r.ingame && <div><dt>{many ? 'Seeds' : 'Seed'}</dt><dd>{Array.isArray(r.seeds) ? r.seeds.join(', ') : many ? `${seedCount(r)}, from ${r.seed}` : r.seed}</dd></div>}{!r.ingame && <div><dt>Fixes</dt><dd title="Repairs of the script that are not in MEIOU yet">{fixes.join(', ') || 'none'}</dd></div>}{r.ingame && <div><dt>Made in</dt><dd>{r.save ? 'your own campaign' : 'the game itself: only the end state is known'}</dd></div>}
          {r.climate && <div><dt>Climate</dt><dd>{climate(r.climate)}</dd></div>}
          <div><dt>By</dt><dd>{r.author}, {ago(r.created)}</dd></div>{r.seconds ? <div><dt>Took</dt><dd>{took(r)}</dd></div> : null}{r.sweep_id && <div><dt>Sweep</dt><dd><button type="button" className="lnk" onClick={() => go('runs', `sweep:${r.sweep_id}`)}>Show all its runs</button></dd></div>}
        </dl></section>
        {read && <section><h3>This version</h3><VersionHead id={filesOf(r)} bases={against.bases} base={against.base!} pick={against.pick} /><VersionList key={r.id + against.base!.id} id={filesOf(r)} against={against.base!} /></section>}
        <section><h3>Notes</h3><textarea rows={4} value={notes} disabled={!mine} aria-label="Notes" placeholder="What came out of this run?" onChange={e => setNotes(e.target.value)} onBlur={() => { if (notes !== (r.notes ?? '')) void save({ notes }) }} />
          <p className="tags">{r.tags.map(t => <Badge key={t}>{t}{mine && <button type="button" aria-label={`Remove tag ${t}`} onClick={() => save({ tags: r.tags.filter(x => x !== t) })}>×</button>}</Badge>)}{mine && <input type="text" aria-label="Add a tag" placeholder="Add a tag" value={tag} onChange={e => setTag(e.target.value)} onKeyDown={e => { const t = tag.trim(); if (e.key === 'Enter' && t) { void save({ tags: [...new Set([...r.tags, t])] }); setTag('') } }} />}</p></section>
      </div>
      {log.length > 0 && <pre className={cx('log')}>{log.join('\n')}</pre>}
      {pub && <Publish r={r} onClose={() => setPub(false)} onDone={again} />}
    </div>
  )
}
