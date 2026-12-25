import { ArrowDown, ArrowUp, BellRing, CloudOff, Hourglass, Lock, Pause, Play, X } from 'lucide-react'
import { api } from '../api'
import type { Job, Queue, Run, RunSpec } from '../api/types'
import { duration, fmt, lit } from '../lib/format'
import { client, useMe, useQueue, useRuns } from '../state/data'
import { openers } from '../state/finished'
import { go } from '../state/router'
import { fail, net, toast, ui } from '../state/store'
import { Badge, Bar, Btn, cx, Empty, Modal, Tick } from './base'
import { HelpLink } from './HelpLink'

/** Times are always those of whole runs, with all their seeds. */
const about = (s: number) => `about ${s < 10 ? `${Math.round(s)} s` : duration(Math.round(s))}`
export const doneIn = (s: number | null | undefined) => (s == null ? 'end not known yet' : s < 3 ? 'almost done' : `done in ${about(s)}`)
export const startsIn = (s: number | null | undefined) => (s == null ? 'start not known yet' : s < 3 ? 'starts at once' : `starts in ${about(s)}`)
export const refreshQueue = () => { void client.invalidateQueries({ queryKey: ['queue'] }); void client.invalidateQueries({ queryKey: ['runs'] }) }

/** Queues a run and says what became of it. The same version, numbers and dice were often computed before: then the result is there at once. */
export async function queueRun(spec: RunSpec): Promise<Run> {
  const r = await api.createRun(spec)
  refreshQueue()
  if (r.state === 'done') toast(`“${r.name}” was computed before: the result is there`, 'ok', openers(r, client.getQueryData<Run[]>(['runs']) ?? []))
  else toast(`“${r.name}” is queued`, 'ok', { label: 'Watch', run: () => go('runs', r.id) })
  return r
}

/** One's own runs in the queue, all seeds of a run and all runs of a sweep together, the next one to be done first. */
export function ownRuns(q: Queue): { end: number | null; start: number | null; part: number }[] {
  const m = new Map<string, Job[]>()
  for (const j of [...q.running, ...q.waiting]) if (j.mine && j.run_id) { const k = j.sweep_id ?? j.ensemble_id ?? j.run_id; (m.get(k) ?? m.set(k, []).get(k)!).push(j) }
  const all = (l: Job[], f: (j: Job) => number | null | undefined) => { const v = l.map(f); return v.some(x => x == null) ? null : (v as number[]) }
  return [...m.values()].map(l => { const e = all(l, j => j.eta_done_s), s = all(l, j => (j.state === 'running' ? 0 : j.eta_start_s)); return { end: e && Math.max(...e), start: s && Math.min(...s), part: l.reduce((a, j) => a + (j.iter ?? 0) / (j.iters || 1), 0) / l.length } }).sort((a, b) => (a.end ?? Infinity) - (b.end ?? Infinity))
}
export function QueueChip() {
  const q = useQueue(), down = net.use(s => s.down), failed = ui.use(s => s.failed).length
  if (down) return <button type="button" className="qchip down" title="The server does not answer. The page goes on by itself as soon as it does." onClick={() => ui.set({ panel: 'queue' })}><CloudOff size={14} aria-hidden /><span>No connection, trying again</span></button>
  if (!q) return null
  const { running, waiting } = q.totals, idle = !running && !waiting, mine = ownRuns(q), first = mine[0], last = mine.at(-1)
  const text = q.paused ? 'Queue paused' : idle ? 'Queue empty' : `${running} running${waiting ? `, ${waiting} waiting` : ''}`
  const own = !first ? '' : first.end == null && !(first.part === 0 && first.start) ? `${mine.length > 1 ? `${mine.length} of them` : 'one of them'} yours, time not known yet` : first.part === 0 && first.start !== 0 ? `yours ${startsIn(first.start)}` : mine.length > 1 ? `your next ${doneIn(first.end)}, all ${mine.length}${last!.end == null ? ' later' : ` in ${about(last!.end)}`}` : `yours ${doneIn(first.end)}`
  return (
    <button type="button" className={cx('qchip', !idle && 'busy', first && 'mine')} onClick={() => ui.set({ panel: 'queue' })} title={own ? `Open the queue (Q). ${own[0].toUpperCase()}${own.slice(1)}` : 'Open the queue (Q)'}>
      <Hourglass size={14} aria-hidden /><span>{text}{own && <em>, {own}</em>}</span>{failed > 0 && <b className="bad">{failed} failed</b>}
      {first && <i style={{ transform: `scaleX(${first.part})` }} />}
    </button>
  )
}

/** What a visitor has left of today's computing time. The person at the machine has no limit. */
export function Allowance() {
  const x = useQueue()?.you.allowance
  if (!x) return null
  const h = (v: number) => (v < 0.095 ? `${Math.round(Math.max(0, v) * 60)} min` : `${lit(Math.round(v * 10) / 10)} h`)
  return (
    <p className={cx('allow', x.state !== 'free' && 'low')} title="Computing time of all your runs in the last 24 hours. It comes back hour by hour.">
      <Bar value={x.core_hours ? x.left / x.core_hours : 0} /><span>{x.state === 'free' ? <><b>{h(x.left)}</b> of {h(x.core_hours)} computing time left today</> : x.state === 'others first' ? <><b>Today’s {h(x.core_hours)} are used.</b> Your runs still go, but others go first</> : <><b>Today’s computing time is used up.</b> Your runs wait until some of it comes back</>}</span>
    </p>
  )
}

function Row({ j, own, admin }: { j: Job; own: string[]; admin: boolean }) {
  const secret = j.private || (!j.run_id && !j.name), run = j.state === 'running', i = j.run_id ? own.indexOf(j.run_id) : -1
  const move = (d: number) => api.moveJob(j.run_id!, i + d).then(refreshQueue, fail)
  return (
    <li className={cx('job', j.mine && 'mine', secret && 'secret')}>
      <span className="pos">{run ? <Play size={13} aria-label="Running" /> : j.pos ?? '–'}</span>
      <div>
        <p>{secret ? <span className="priv"><Lock size={13} aria-hidden />private sim</span> : j.run_id ? <button type="button" className="lnk" onClick={() => { ui.set({ panel: 'none' }); go('runs', j.ensemble_id ?? j.run_id!) }}>{j.name}</button> : <b>{j.name}</b>}
          {j.sweep_id && <Badge>Sweep</Badge>}{j.ensemble_id && <Badge>Seed {j.seed}</Badge>}</p>
        {!secret && <small>{[j.mine ? 'You' : j.author, j.source_label, `${j.iters} iterations`].filter(Boolean).join(' · ')}</small>}
        {run && !secret && <Bar value={(j.iter ?? 0) / (j.iters || 1)} busy />}
      </div>
      <span className="eta">{run ? <>{!secret && <b>{Math.floor((100 * (j.iter ?? 0)) / (j.iters || 1))}%</b>}<small>{doneIn(j.eta_done_s)}</small></> : <><small>{startsIn(j.eta_start_s)}</small><small>{doneIn(j.eta_done_s)}</small></>}</span>
      <span className="act">
        {j.mine && !run && own.length > 1 && <><Btn small kind="ghost" aria-label="Earlier among your runs" title="Earlier among your runs" icon={<ArrowUp size={14} />} disabled={i <= 0} onClick={() => void move(-1)} /><Btn small kind="ghost" aria-label="Later among your runs" title="Later among your runs" icon={<ArrowDown size={14} />} disabled={i < 0 || i === own.length - 1} onClick={() => void move(1)} /></>}
        {(j.mine || admin) && j.run_id && <Btn small kind="ghost" aria-label={`Cancel ${j.name}`} title="Cancel" icon={<X size={14} />} onClick={() => api.cancelRun(j.run_id!).then(refreshQueue, fail)} />}
      </span>
    </li>
  )
}
export function QueueDrawer() {
  const q = useQueue(), me = useMe().data, notify = ui.use(s => s.notify), failed = ui.use(s => s.failed), done = useRuns().data?.filter(r => /^(done|failed|cancelled)$/.test(r.state)).sort((a, b) => (b.finished ?? '').localeCompare(a.finished ?? '')).slice(0, 6) ?? []
  const own = q?.waiting.filter(j => j.mine && j.run_id).map(j => j.run_id!) ?? []
  const ask = async (on: boolean) => { if (on && typeof Notification !== 'undefined' && Notification.permission !== 'granted' && (await Notification.requestPermission()) !== 'granted') return fail(new Error('The browser does not allow notifications for this page')); ui.set({ notify: on }) }
  return (
    <Modal label="Queue" className="drawer" onClose={() => ui.set({ panel: 'none' })}>
      <header><h2>Queue <HelpLink page="Runs-and-the-queue" what="runs and the queue" /></h2>{me?.admin && q && <Btn small icon={q.paused ? <Play size={14} /> : <Pause size={14} />} onClick={() => api.pauseQueue(!q.paused).then(refreshQueue, fail)}>{q.paused ? 'Resume' : 'Pause'}</Btn>}<Btn kind="ghost" data-first aria-label="Close" icon={<X size={16} />} onClick={() => ui.set({ panel: 'none' })} /></header>
      {q && <p className="lead">{q.slots} {q.slots === 1 ? 'sim runs' : 'sims run'} at the same time. People take turns, so a long sweep does not hold up anybody else.{(q.totals.running > 0 || q.totals.waiting > 0) && q.totals.eta_all_done_s != null && <> Everything is <b>{doneIn(q.totals.eta_all_done_s)}</b>.</>}</p>}
      <Allowance />
      {q && q.running.length > 0 && <><h3>Running</h3><ul>{q.running.map((j, i) => <Row key={j.run_id ?? `r${i}`} j={j} own={own} admin={!!me?.admin} />)}</ul></>}
      {q && q.waiting.length > 0 && <><h3>Waiting</h3><ul>{q.waiting.map((j, i) => <Row key={j.run_id ?? `w${i}`} j={j} own={own} admin={!!me?.admin} />)}</ul></>}
      {q && !q.running.length && !q.waiting.length && <Empty title="Nothing to do">Build a run and queue it.</Empty>}
      {done.length > 0 && <><h3>Finished lately</h3><ul className="lately">{done.map(r => <li key={r.id}><button type="button" className="lnk" onClick={() => { ui.set({ panel: 'none' }); if (r.state === 'done') go('map', '', { a: r.id, it: null }); else go('runs', r.id) }}>{r.name}</button>{r.state !== 'done' && <Badge kind={r.state}>{r.state === 'failed' ? (failed.includes(r.id) ? 'Failed, new' : 'Failed') : 'Cancelled'}</Badge>}<small>{r.author}, {r.state === 'done' ? `${fmt(r.iter)} iterations in ${duration(r.seconds)}` : `stopped at iteration ${fmt(r.iter)}`}</small></li>)}</ul></>}
      <footer><Tick checked={notify} onChange={v => void ask(v)}><BellRing size={14} aria-hidden /> Tell me when my run is done</Tick></footer>
    </Modal>
  )
}
