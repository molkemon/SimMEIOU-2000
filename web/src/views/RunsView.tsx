import { FlaskConical, Lock, Pin } from 'lucide-react'
import { useMemo } from 'react'
import type { Run } from '../api/types'
import { ago, fmt, signedPct } from '../lib/format'
import { LOG, LOG_NOTE } from '../lib/keys'
import { change } from '../lib/movers'
import { numberName } from '../lib/number'
import { oneOf } from '../lib/url'
import { busy, isEnsemble, seedCount, useClimateName, useKnobs, useMe, useRunState, useRuns } from '../state/data'
import { go, setParams, useLoc, useParam, useText } from '../state/router'
import { Badge, Bar, Btn, Busy, cx, Empty, SearchBox, Seg } from '../ui/base'
import { type Col, Grid, order, type Sort, sortCodec } from '../ui/Grid'
import { HelpLink } from '../ui/HelpLink'
import { refName } from '../ui/SourcePicker'
import { useSides } from '../ui/Slots'
import { Detail, STATE } from './runs/Detail'
import { SweepView } from './runs/Sweep'

const showC = oneOf('all', 'mine', 'pinned'), lookC = oneOf('list', 'table')
const hit = (r: Run, q: string) => { const t = `${r.name} ${r.id} ${r.author} ${r.ref} ${refName(r)} ${r.tags.join(' ')} ${r.notes ?? ''}`.toLowerCase(); return q.toLowerCase().split(/\s+/).every(x => t.includes(x)) }
/** All runs as one sortable table: what was changed, how it came out, and how far that is from run A. */
function RunTable({ runs, base }: { runs: Run[]; base: string }) {
  const [sort, setSort] = useParam<Sort>('rsort', sortCodec, []), a = runs.find(r => r.id === base), knobs = useKnobs(a?.ref ?? runs[0]?.ref ?? '').data?.knobs
  const cols = useMemo<Col[]>(() => {
    const keys = [...new Set(runs.flatMap(r => Object.keys(r.summary)))].filter(k => LOG[k] && k !== 'Expected Wealth Change').sort((x, y) => Number(y === 'Global Food Price') - Number(x === 'Global Food Price')).slice(0, 4), n = (f: (r: Run) => number | undefined) => Float64Array.from(runs, r => f(r) ?? NaN), t = (f: (r: Run) => string) => runs.map(f)
    const what = (r: Run) => r.overrides.map(o => `${knobs?.find(k => k.id === o.target)?.label ?? (o.target.includes('#') ? numberName(o.target).name : o.target)} ${o.op === 'scale' ? '×' : ''}${o.value}`).join(', ') || (r.climate ? '' : 'none')
    return [
      { id: 'name', label: 'Run', text: t(r => r.name), width: 230 }, { id: 'state', label: 'State', text: t(r => (r.state === 'done' ? (r.pinned ? 'Pinned' : 'Done') : STATE[r.state])), width: 84 }, { id: 'src', label: 'Source', text: t(refName), width: 150 }, { id: 'what', label: 'Changes', text: t(what), width: 210 },
      { id: 'it', label: 'Iterations', num: n(r => r.iters), width: 86, format: String }, { id: 'seeds', label: 'Seeds', num: n(seedCount), width: 64, format: String },
      ...keys.flatMap((k): Col[] => [{ id: k, label: LOG[k].split(',')[0], title: `${LOG[k]} (${k} of MEIOU’s log)`, num: n(r => r.summary[k]), width: 118 }, ...(a ? [{ id: `${k}#p`, label: 'against A', title: `${LOG[k]}: change against “${a.name}”`, num: n(r => (r.id === a.id || r.summary[k] == null ? NaN : change(a.summary[k], r.summary[k]))), width: 92, delta: true, format: signedPct }] : [])]),
      { id: 'by', label: 'By', text: t(r => r.author), width: 90 }, { id: 'when', label: 'Queued', text: t(r => r.created.slice(0, 16).replace('T', ' ')), width: 126 },
    ]
  }, [runs, a, knobs])
  if (!runs.length) return <Empty title="No run matches" />
  return <><Grid label="Runs" cols={cols} rows={order(runs.length, cols, sort.length ? sort : [{ id: 'when', desc: true }], null)} sort={sort} onSort={s => setSort(s)} selected={i => runs[i].id === base} rowTitle="Click to open this run" onOpen={i => go('runs', runs[i].id, { rl: null })} /><p className="hintline foot">{LOG_NOTE} Compare only runs of the same length.</p></>
}
export default function RunsView() {
  const { data, error } = useRuns(), climate = useClimateName(), me = useMe().data, { arg } = useLoc(), [q, setQ] = useText('rq'), [show, setShow] = useParam('rs', showC, 'all'), [look, setLook] = useParam('rl', lookC, 'list'), sides = useSides()
  const rows = useMemo(() => {
    const out: { r: Run; n: number; done: number }[] = [], seen = new Map<string, { r: Run; n: number; done: number }>()
    for (const r of data ?? []) {
      if ((show === 'mine' && r.author !== me?.name) || (show === 'pinned' && !r.pinned) || !hit(r, q)) continue
      const s = r.sweep_id ? seen.get(r.sweep_id) : undefined
      if (s) { s.n++; if (r.state === 'done') s.done++; continue }
      const e = { r, n: 1, done: r.state === 'done' ? 1 : 0 }; out.push(e); if (r.sweep_id) seen.set(r.sweep_id, e)
    }
    return out.sort((a, b) => Number(busy(b.r)) - Number(busy(a.r)) || Number(b.r.pinned) - Number(a.r.pinned) || b.r.created.localeCompare(a.r.created))
  }, [data, q, show, me])
  const cols = useMemo(() => { const c = new Map<string, number>(); for (const r of data ?? []) for (const k in r.summary) c.set(k, (c.get(k) ?? 0) + 1); return ['Global Food Price', 'Total Wealth', ...c.keys()].filter((k, i, l) => c.has(k) && l.indexOf(k) === i).slice(0, 2) }, [data])
  const sweep = arg.startsWith('sweep:') ? arg.slice(6) : '', one = useRunState(sweep ? '' : arg), sel = sweep ? undefined : one.run ?? (arg ? undefined : rows[0]?.r)
  const bar = <div className="bar2"><SearchBox value={q} onChange={v => setQ(v)} placeholder="Search runs" /><span className="row"><Seg small label="Which runs" value={show} onChange={v => setShow(v)} options={[{ id: 'all', label: 'All' }, { id: 'mine', label: 'Mine' }, { id: 'pinned', label: 'Pinned' }]} /><Seg small label="Show as" value={look} onChange={v => setLook(v, true)} options={[{ id: 'list', label: 'List' }, { id: 'table', label: 'Table', title: 'One line per run, to sort and to compare many' }]} /><Btn small kind="primary" icon={<FlaskConical size={14} />} onClick={() => go('build')}>New</Btn><HelpLink page="Runs-and-the-queue" what="runs and the queue" /></span></div>
  if (look === 'table' && data) return <main className="runs wide">{bar}<RunTable runs={data.filter(r => (show !== 'mine' || r.author === me?.name) && (show !== 'pinned' || r.pinned) && hit(r, q))} base={sides.a} /></main>
  return (
    <main className="runs">
      <div className="rlist">
        {bar}
        <div className="scroll">
          {error && <Empty title="The runs could not be loaded">{error.message}</Empty>}{!data && !error && <Busy>Loading runs</Busy>}
          {data && !rows.length && <Empty title={data.length ? 'No run matches' : 'No runs yet'}>{!data.length && 'Build one: choose a source, move a few knobs, queue it.'}</Empty>}
          <ul>{rows.map(({ r, n, done }) => {
            const multi = n > 1 || !!r.sweep_id, on = multi ? sweep === r.sweep_id : sel?.id === r.id
            return (
              <li key={r.id} className={cx('run', on && 'on')}>
                <button type="button" onClick={() => go('runs', multi ? `sweep:${r.sweep_id}` : r.id)}>
                  <span className="h">{r.pinned && <Pin size={12} aria-label="Pinned" />}<b>{multi ? r.name.replace(/ (·|=) [^·=]*$/, '') : r.name}</b>{r.visibility === 'local' && <Lock size={12} aria-label="Only on this machine" />}{r.visibility === 'private' && <span title="Only for me"><Lock size={12} aria-label="Only for me" /></span>}{multi ? <Badge>Sweep, {done}/{n}</Badge> : r.state !== 'done' && <Badge kind={r.state}>{STATE[r.state]}</Badge>}</span>
                  <small>{[refName(r), isEnsemble(r) && `${seedCount(r)} seeds`, r.overrides.length > 0 && `${r.overrides.length} change${r.overrides.length > 1 ? 's' : ''}`, r.climate && `climate: ${climate(r.climate)}`, !r.overrides.length && !r.climate && 'unchanged', r.author, ago(r.created)].filter(Boolean).join(' · ')}</small>
                  {r.tags.length > 0 && <span className="tg">{r.tags.map(t => <Badge key={t}>{t}</Badge>)}</span>}
                  {!multi && r.state === 'running' && <Bar value={r.iter / r.iters} busy />}
                  {!multi && r.state === 'done' && <span className="sum">{cols.map(k => r.summary[k] != null && <span key={k} title={`${k}. ${LOG_NOTE}`}><small>{(LOG[k] ?? k).split(',')[0]}</small> {fmt(r.summary[k])}</span>)}</span>}
                </button>
                {!multi && r.iter > 0 && <span className="ab"><button type="button" className={cx(sides.a === r.id && 'a')} title="Use as run A" aria-label={`Use “${r.name}” as run A`} aria-pressed={sides.a === r.id} onClick={() => setParams({ a: r.id }, true)}>A</button><button type="button" className={cx(sides.b === r.id && 'b')} title={sides.b === r.id ? 'Remove as run B' : 'Use as run B'} aria-label={sides.b === r.id ? `Remove “${r.name}” as run B` : `Use “${r.name}” as run B`} aria-pressed={sides.b === r.id} onClick={() => setParams({ b: sides.b === r.id ? null : r.id }, true)}>B</button></span>}
              </li>
            )
          })}</ul>
        </div>
      </div>
      <div className="scroll">{sweep ? <SweepView id={sweep} key={sweep} /> : sel ? <Detail r={sel} /> : arg && one.lost ? <Empty title="This run cannot be shown">It does not exist (any more), or its author has not shared it. Choose another one from the list.</Empty> : null}</div>
    </main>
  )
}
