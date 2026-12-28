import { useQueryClient } from '@tanstack/react-query'
import { FlaskConical, ListChecks, Lock, Pin, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import type { Run } from '../api/types'
import { ago, fmt, signedPct } from '../lib/format'
import { LOG, LOG_NOTE, logOf } from '../lib/keys'
import { alike } from '../lib/lengths'
import { change } from '../lib/movers'
import { numberName } from '../lib/number'
import { oneOf } from '../lib/url'
import { busy, isEnsemble, seedCount, useClimateName, useKnobs, useMe, useRunState, useRuns } from '../state/data'
import { getLoc, go, setParams, useLoc, useParam, useText } from '../state/router'
import { fail, toast } from '../state/store'
import { Badge, Bar, Btn, Busy, covered, cx, Empty, SearchBox, Seg, Tick } from '../ui/base'
import { type Col, Grid, order, type Sort, sortCodec } from '../ui/Grid'
import { HelpLink } from '../ui/HelpLink'
import { Nothing } from '../ui/Nothing'
import { refName } from '../ui/SourcePicker'
import { useSides } from '../ui/Slots'
import { Tabs } from './code/ui'
import { Ask } from './runs/Ask'
import { Detail, STATE } from './runs/Detail'
import './runs/runs.css'
import { SweepView } from './runs/Sweep'

interface Row { r: Run; n: number; done: number; all: Run[] }
const showC = oneOf('all', 'mine', 'pinned'), lookC = oneOf('list', 'table')
const hit = (r: Run, q: string) => { const t = `${r.name} ${r.id} ${r.author} ${r.ref} ${refName(r)} ${r.tags.join(' ')} ${r.notes ?? ''}`.toLowerCase(); return q.toLowerCase().split(/\s+/).every(x => t.includes(x)) }
/** All runs as one sortable table: what was changed, how it came out, and how far that is from run A. */
function RunTable({ runs, base, marks, none }: { runs: Run[]; base: string; marks: Marks; /** Shown when there is no run. */ none: React.ReactNode }) {
  const [sort, setSort] = useParam<Sort>('rsort', sortCodec, []), a = runs.find(r => r.id === base), knobs = useKnobs(a?.ref ?? runs[0]?.ref ?? '').data?.knobs
  const cols = useMemo<Col[]>(() => {
    const keys = [...new Set(runs.flatMap(r => Object.keys(r.summary)))].filter(k => LOG[k] && k !== 'Expected Wealth Change').sort((x, y) => Number(y === 'Global Food Price') - Number(x === 'Global Food Price')).slice(0, 4), n = (f: (r: Run) => number | undefined) => Float64Array.from(runs, r => f(r) ?? NaN), t = (f: (r: Run) => string) => runs.map(f)
    // a long name gives way, the value never
    const what = (r: Run, most = 99) => r.overrides.map(o => { const l = knobs?.find(k => k.id === o.target)?.label ?? (o.target.includes('#') ? numberName(o.target).name : o.target); return `${l.length > most ? `${l.slice(0, most - 1).trimEnd()}…` : l} ${o.op === 'scale' ? '×' : ''}${o.value}` }).join(', ') || (r.climate ? '' : 'none')
    const far = (r: Run) => !!a && r.id !== a.id && !alike(a, r)
    return [
      ...(marks.on ? [{ id: 'mark', label: '✓', title: 'Marked for deletion', text: t(r => (marks.has([r.id]) ? '✓' : marks.may(r) ? '·' : '')), width: 34 }] : []),
      { id: 'name', label: 'Run', text: t(r => r.name), width: 200 }, { id: 'state', label: 'State', text: t(r => (r.state === 'done' ? (r.pinned ? 'Pinned' : 'Done') : STATE[r.state])), width: 78 }, { id: 'src', label: 'Source', text: t(refName), width: 150 }, { id: 'what', label: 'Changes', text: t(r => what(r, r.overrides.length > 1 ? 18 : 30)), why: (i: number) => (runs[i].overrides.length ? what(runs[i]) : undefined), width: 240, long: true },
      { id: 'it', label: 'Iterations', num: n(r => r.iters), width: 80, format: String }, { id: 'seeds', label: 'Seeds', num: n(seedCount), width: 64, format: String },
      ...keys.flatMap((k): Col[] => [{ id: k, label: logOf(k).label, unit: logOf(k).unit, title: `${logOf(k).label} (${k} of MEIOU’s log)`, num: n(r => r.summary[k] * logOf(k).mul), width: 112, ...(logOf(k).mul > 1 && { format: (v: number) => fmt(v, 4) }) }, ...(a ? [{ id: `${k}#p`, label: 'against A', title: `${logOf(k).label}: change against “${a.name}”. Empty for runs of another length: prices go on moving, so they do not compare`, why: (i: number) => (far(runs[i]) ? `${runs[i].iter} iterations against ${a.iter} of run A: that does not compare` : undefined), num: n(r => (r.id === a.id || far(r) || r.summary[k] == null ? NaN : change(a.summary[k], r.summary[k]))), width: 84, delta: sort.some(s => s.id === `${k}#p`), format: signedPct }] : [])]),
      { id: 'by', label: 'By', text: t(r => r.author), width: 136 }, { id: 'when', label: 'Queued', text: t(r => r.created.slice(0, 16).replace('T', ' ')), width: 134 },
    ]
  }, [runs, a, knobs, marks, sort])
  const rows = useMemo(() => order(runs.length, cols, sort.length ? sort : [{ id: 'when', desc: true }], null), [runs, cols, sort])
  if (!runs.length) return none
  return <><Grid label="Runs" cols={cols} rows={rows} sort={sort} onSort={s => setSort(s)} selected={i => (marks.on ? marks.has([runs[i].id]) : runs[i].id === base)} rowTitle={marks.on ? 'Click to mark this run' : 'Click to open this run'} onOpen={(i, shift) => (marks.on ? marks.mark(rows.map(k => [runs[k]]), rows.indexOf(i), !!shift) : go('runs', runs[i].id, { rl: null }))} /><p className="hintline foot">{LOG_NOTE}</p></>
}
interface Marks { on: boolean; has: (ids: string[]) => boolean; /** Marks line i of the list, or everything from the last one to it. */ mark: (lines: Run[][], i: number, range: boolean) => void; may: (r: Run) => boolean }
/** Several runs at once: mark them, then delete them together. Only one's own ones, and none that is still being calculated. */
function useMarks(shown: Run[]) {
  const me = useMe().data, c = useQueryClient(), [set, setSet] = useState<Set<string> | null>(null), [sure, setSure] = useState(false), [left, setLeft] = useState(0)
  const may = (r: Run) => !!me && (me.admin || me.name === r.author) && !busy(r), open = shown.filter(may), ids = open.filter(r => set?.has(r.id)).map(r => r.id)          // never one that the search hides
  const put = (l: string[]) => { setSure(false); setSet(new Set(l)) }, loose = open.filter(r => !r.pinned && r.author === me?.name), lost = loose.filter(r => r.state !== 'done')        // the runs of others only one by one
  const last = useRef(-1), flip = (l: string[], only = false) => { setSure(false); setSet(s => { const n = new Set(s), all = !only && l.every(i => n.has(i)); for (const i of l) if (all) n.delete(i); else n.add(i); return n }) }
  const marks = useMemo<Marks>(() => ({ on: !!set, may, has: l => l.length > 0 && l.every(i => set?.has(i)), mark: (lines, i, range) => {
    const mine = lines[i].filter(may).map(r => r.id), [a, b] = [last.current < 0 || !range ? i : last.current, i].sort((x, y) => x - y)
    // a range leaves out what is pinned and what belongs to others, as “All mine” does
    if (a !== b) flip([...new Set([...lines.slice(a, b + 1).flat().filter(r => may(r) && !r.pinned && r.author === me?.name).map(r => r.id), ...mine])], true); else if (mine.length) flip(mine)
    last.current = i
  } }), [set, me]) // eslint-disable-line react-hooks/exhaustive-deps
  const on = !!set
  useEffect(() => { if (!on) return; const f = (e: KeyboardEvent) => { if (e.key === 'Escape' && !covered() && !(e.target as HTMLElement).matches('textarea, input:not([type=checkbox])')) setSet(null) }; addEventListener('keydown', f); return () => removeEventListener('keydown', f) }, [on])
  const remove = async () => {
    const todo = [...ids], gone: string[] = []
    let bad: unknown
    setLeft(todo.length)
    await Promise.all(Array.from({ length: 6 }, async () => { for (let i = todo.pop(); i; i = todo.pop()) { try { await api.deleteRun(i); gone.push(i) } catch (e) { bad = e } setLeft(n => n - 1) } }))
    const { params: p, arg } = getLoc()
    setParams({ ...(gone.includes(p.a) && { a: null }), ...(gone.includes(p.b) && { b: null }) })
    if (gone.includes(arg) || arg.startsWith('sweep:')) go('runs')
    setLeft(0); setSure(false); setSet(bad ? new Set(ids.filter(i => !gone.includes(i))) : null)
    void c.invalidateQueries({ queryKey: ['runs'] })
    if (bad) fail(bad); else toast(`${gone.length} run${gone.length === 1 ? '' : 's'} deleted`, 'ok')
  }
  const chosen = open.filter(r => set?.has(r.id)), pins = chosen.filter(r => r.pinned).length, others = chosen.filter(r => r.author !== me?.name).length, swept = [...new Set(chosen.map(r => r.sweep_id).filter(Boolean))].map(s => [chosen.filter(r => r.sweep_id === s).length, shown.filter(r => r.sweep_id === s).length]).filter(([n, of]) => n < of), some = `${ids.length} run${ids.length === 1 ? '' : 's'}`
  const extra = [pins > 0 && `${pins} pinned`, others > 0 && `${others} of other people`, ...swept.map(([n, of]) => `${n} of the ${of} runs of a sweep`)].filter(Boolean).join(', ')
  /** Instead of the switches above the list: which runs to mark. */
  const pick = set && <div className="row marks" role="toolbar" aria-label="Mark several runs">
    <Btn small kind="ghost" disabled={!loose.length} title="All your runs that the list shows now, without pinned ones" onClick={() => put(loose.map(r => r.id))}>All mine ({loose.length})</Btn>{lost.length > 0 && <Btn small kind="ghost" onClick={() => put(lost.map(r => r.id))}>Failed and cancelled ({lost.length})</Btn>}{ids.length > 0 && <Btn small kind="ghost" onClick={() => put([])}>None</Btn>}
    <Btn small className="last" onClick={() => { setSure(false); setSet(null) }} title="Back to the list (Esc)">Cancel</Btn>
  </div>
  /** Below the list: how many, and what to do with them. */
  const bar = set && <div className="markbar">{sure && ids.length > 0 ? <Ask yes={`Delete ${ids.length}`} wait={left ? `${left} left` : undefined} onYes={() => void remove()} onNo={() => setSure(false)}>Delete <b>{some}</b>{extra && <> ({extra})</>} for good? Results, settings and notes are gone.</Ask>
    : <><p>{ids.length ? <><b>{some}</b> marked{extra && <small>, {extra}</small>}</> : <small>Click runs to mark them, with Shift all in between.</small>}</p><Btn small kind="danger" icon={<Trash2 size={14} />} disabled={!ids.length} onClick={() => setSure(true)}>Delete …</Btn></>}</div>
  const toggle = <Btn small kind="ghost" icon={<ListChecks size={14} />} title="Mark several runs and delete them together" onClick={() => { setSure(false); setSet(new Set()); last.current = -1 }} aria-label="Select"><span>Select</span></Btn>
  return { marks, pick, bar, toggle }
}
export default function RunsView() {
  const { data, error } = useRuns(), climate = useClimateName(), me = useMe().data, { arg } = useLoc(), [q, setQ] = useText('rq'), [show, setShow] = useParam('rs', showC, 'all'), [look, setLook] = useParam('rl', lookC, 'list'), sides = useSides()
  const fits = (r: Run) => (show !== 'mine' || r.author === me?.name) && (show !== 'pinned' || r.pinned) && hit(r, q), shown = useMemo(() => (data ?? []).filter(fits), [data, q, show, me]), { marks, pick, bar: many, toggle } = useMarks(shown), shift = useRef(false), lines = () => rows.map(x => x.all) // eslint-disable-line react-hooks/exhaustive-deps
  const rows = useMemo(() => {
    const out: Row[] = [], seen = new Map<string, Row>()
    for (const r of data ?? []) {
      if (!fits(r)) continue
      const s = r.sweep_id ? seen.get(r.sweep_id) : undefined
      if (s) { s.n++; s.all.push(r); if (r.state === 'done') s.done++; continue }
      const e = { r, n: 1, done: r.state === 'done' ? 1 : 0, all: [r] }; out.push(e); if (r.sweep_id) seen.set(r.sweep_id, e)
    }
    return out.sort((a, b) => Number(busy(b.r)) - Number(busy(a.r)) || Number(b.r.pinned) - Number(a.r.pinned) || b.r.created.localeCompare(a.r.created))
  }, [data, q, show, me]) // eslint-disable-line react-hooks/exhaustive-deps
  const cols = useMemo(() => { const c = new Map<string, number>(); for (const r of data ?? []) for (const k in r.summary) c.set(k, (c.get(k) ?? 0) + 1); return ['Global Food Price', 'Total Wealth', ...c.keys()].filter((k, i, l) => c.has(k) && l.indexOf(k) === i).slice(0, 2) }, [data])
  const sweep = arg.startsWith('sweep:') ? arg.slice(6) : '', one = useRunState(sweep ? '' : arg), sel = sweep ? undefined : one.run ?? (arg ? undefined : rows.find(x => x.all.some(r => r.id === sides.a) && x.n === 1)?.r ?? rows[0]?.r)
  const table = look === 'table'
  const bar = <div className="bar2">
    {pick ?? <span className="row"><Tabs label="Show the runs as" value={look} onChange={v => setLook(v, true)} options={[{ id: 'list', label: 'List' }, { id: 'table', label: 'Table', title: 'One line per run, to sort and to compare many' }]} /><Seg small label="Which runs" value={show} onChange={v => setShow(v)} options={[{ id: 'all', label: 'All' }, { id: 'mine', label: 'Mine' }, { id: 'pinned', label: 'Pinned' }]} /><span className="gapfill" /><HelpLink page="Runs-and-the-queue" what="runs and the queue" /></span>}
    <span className="row"><SearchBox value={q} onChange={v => setQ(v)} placeholder="Search runs" />{!pick && toggle}<Btn small icon={<FlaskConical size={14} />} title="Build a new run" aria-label="New run" onClick={() => go('build')}><span>New</span></Btn></span>
  </div>
  const none = data?.length ? <Nothing what="run" q={q} clear={q ? undefined : 'Show all runs'} onClear={() => { setQ(null); setShow('all') }} /> : <Empty title="No runs yet">Build one: choose a source, move a few knobs, queue it.</Empty>
  if (table && data) return <main className={cx('runs wide', marks.on && 'marking')}>{bar}<RunTable runs={shown} base={sides.a} marks={marks} none={none} />{many}</main>
  return (
    <main className={cx('runs', marks.on && 'marking')}>
      <div className="rlist">
        {bar}
        <div className="scroll">
          {error && <Empty title="The runs could not be loaded">{error.message}</Empty>}{!data && !error && <Busy>Loading runs</Busy>}
          {data && !rows.length && none}
          <ul>{rows.map(({ r, n, done, all }, i) => {
            const multi = n > 1 || !!r.sweep_id, on = multi ? sweep === r.sweep_id : sel?.id === r.id, own = marks.on ? all.filter(marks.may).map(x => x.id) : [], ticked = marks.has(own), some = own.filter(x => marks.has([x])).length, part = some > 0 && some < all.length
            return (
              <li key={r.id} className={cx('run', marks.on ? some > 0 && 'marked' : on && 'on')}>
                {marks.on && <span className="mk" onPointerDown={e => { shift.current = e.shiftKey }}>{own.length > 0 && <Tick checked={ticked} part={part} title={`Mark “${r.name}”`} onChange={() => { marks.mark(lines(), i, shift.current); shift.current = false }} />}</span>}
                <button type="button" onClick={e => marks.on ? marks.mark(lines(), i, e.shiftKey) : go('runs', multi ? `sweep:${r.sweep_id}` : r.id)}>
                  <span className="h">{r.pinned && <Pin size={12} aria-label="Pinned" />}<b>{multi ? r.name.replace(/ (·|=) [^·=]*$/, '') : r.name}</b>{r.visibility === 'local' && <Lock size={12} aria-label="Only on this machine" />}{r.visibility === 'private' && <span title="Only for me"><Lock size={12} aria-label="Only for me" /></span>}{multi ? part ? <Badge kind="brass">{some} of {n} marked</Badge> : <Badge>Sweep, {done}/{n}</Badge> : r.state !== 'done' && <Badge kind={r.state}>{STATE[r.state]}</Badge>}</span>
                  <small className="origin"><span>{refName(r)}</span><span>{['', isEnsemble(r) && `${seedCount(r)} seeds`, r.overrides.length > 0 && `${r.overrides.length} change${r.overrides.length > 1 ? 's' : ''}`, r.climate && `climate: ${climate(r.climate)}`, !r.overrides.length && !r.climate && 'as it is', r.author, ago(r.created)].filter((x, i) => !i || x).join(' · ')}</span></small>
                  {r.tags.length > 0 && <span className="tg">{r.tags.map(t => <Badge key={t}>{t}</Badge>)}</span>}
                  {!multi && r.state === 'running' && <Bar value={r.iter / r.iters} busy />}
                  {!multi && r.state === 'done' && <span className="sum">{cols.map(k => r.summary[k] != null && <span key={k} title={`${k}. ${LOG_NOTE}`}><small>{logOf(k).label}</small> {fmt(r.summary[k] * logOf(k).mul)}{logOf(k).unit && <small> {logOf(k).unit}</small>}</span>)}</span>}
                </button>
                {!marks.on && !multi && r.iter > 0 && <span className="ab"><button type="button" className={cx(sides.a === r.id && 'a')} title="Use as run A" aria-label={`Use “${r.name}” as run A`} aria-pressed={sides.a === r.id} onClick={() => setParams({ a: r.id }, true)}>A</button><button type="button" className={cx(sides.b === r.id && 'b')} title={sides.b === r.id ? 'Remove as run B' : 'Use as run B'} aria-label={sides.b === r.id ? `Remove “${r.name}” as run B` : `Use “${r.name}” as run B`} aria-pressed={sides.b === r.id} onClick={() => setParams({ b: sides.b === r.id ? null : r.id }, true)}>B</button></span>}
              </li>
            )
          })}</ul>
        </div>
        {many}
      </div>
      <div className="scroll">{sweep ? <SweepView id={sweep} key={sweep} /> : sel ? <Detail r={sel} /> : arg && one.lost ? <Empty title="This run cannot be shown">It does not exist (any more), or its author has not shared it. Choose another one from the list.</Empty> : null}</div>
    </main>
  )
}
