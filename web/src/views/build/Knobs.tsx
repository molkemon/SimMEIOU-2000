import { useQuery } from '@tanstack/react-query'
import { ChevronDown, ChevronsUpDown, FlaskRound, RotateCcw } from 'lucide-react'
import { memo, useMemo, useState } from 'react'
import { api } from '../../api'
import type { Knob, KnobGroup, Override } from '../../api/types'
import { day, lit } from '../../lib/format'
import { ALIAS, points, together, wanted } from '../../lib/search'
import { Nothing } from '../../ui/Nothing'
import { change, draft } from '../../state/draft'
import { go } from '../../state/router'
import { Btn, cx, Num, Slider, Spark } from '../../ui/base'
import type { KnobMove } from '../../state/versions'
import { Snippet } from '../../ui/Source'
import { moved } from '../../ui/Versions'

export const target = (k: Knob) => k.id
/** Position of a value on the knob's slider, logarithmic where the knob says so. */
export function track(k: Knob) {
  const log = !!k.log && k.min > 0, a = log ? Math.log(k.min) : k.min, b = log ? Math.log(k.max) : k.max
  return { pos: (v: number) => ((log ? Math.log(Math.max(v, k.min)) : v) - a) / (b - a || 1), inv: (t: number) => (log ? Math.exp(a + t * (b - a)) : a + t * (b - a)) }
}
const course = (k: Knob) => { const h = [...k.history].sort((a, b) => a.date.localeCompare(b.date)); return h.length ? [h[0].from, ...h.map(x => x.to)] : [] }
/** What a knob is. What happens when it is moved stands beside it on wide screens only, else in the opened row and in the tooltip. */
const parts = (d: string) => { const [a, ...b] = d.split(/\s(?=(?:Higher|Lower|Fewer jobs):)/); return <>{a}{b.length > 0 && <span className="more"> {b.join(' ')}</span>}</> }
export const Impact = ({ n }: { n?: number }) => <span className="impact" title={n ? `Impact ${n} of 5` : 'Impact unknown'} aria-label={`Impact ${n ?? 0} of 5`}>{[1, 2, 3, 4, 5].map(i => <i key={i} className={cx(i <= (n ?? 0) && 'on')} />)}</span>

interface RowProps { k: Knob; c?: { op: Override['op']; value: number }; open: boolean; onOpen: (id: string | null) => void; source: string; onSweep: (k: Knob) => void; /** How another version has it. */ v?: KnobMove; than: string; /** With the values it had over the years. */ past: boolean }
export const KnobRow = memo(function KnobRow({ k, c, open, onOpen, source, onSweep, v, than, past }: RowProps) {
  const factor = k.mode === 'scale', scaled = !factor && c?.op === 'scale', now = !c ? k.value : scaled ? k.value * c.value : c.value, t = useMemo(() => track(k), [k]), off = k.available === false, vals = useMemo(() => course(k), [k])
  const set = (v: number) => (scaled ? change(k.id, k.value ? v / k.value : 1, 'scale') : change(k.id, v, factor ? 'scale' : 'set', k.value))
  return (
    <div className={cx('knobrow', c && 'changed', open && 'open', off && 'off')} id={`knob-${k.id}`}>
      <div className="r">
        <button type="button" className="name" aria-expanded={open} onClick={() => onOpen(open ? null : k.id)}><ChevronDown size={14} aria-hidden /><span><b>{k.label}</b><small title={off ? undefined : k.description}>{off ? 'Does not exist in this source' : parts(k.description)}</small>{v && <small className="vs">Different from {than}: {moved(v)}</small>}</span></button>
        <Impact n={k.impact} />
        {past && <span className="hist" title={k.edits ? `Changed ${k.edits} times by the devs, last on ${day(k.history[0]?.date ?? '')}` : 'Never changed since it was written'}>{vals.length > 1 && <Spark values={vals} w={70} step />}<small>{k.edits || '–'}</small></span>}
        <Slider label={k.label} value={now} def={k.value} pos={t.pos} inv={t.inv} step={k.step} onChange={set} disabled={off} />
        <Num label={`${k.label}, exact`} value={scaled ? c.value : now} step={scaled ? 0.05 : k.step} width={72} onChange={v => (scaled ? change(k.id, v, 'scale') : set(v))} disabled={off} />
        <span className="unit">{factor ? <span title="A factor on all numbers behind this knob">×</span> : <button type="button" disabled={off} title={scaled ? 'Now a factor. Click to set the value itself' : 'Now the value itself. Click to multiply it instead'} onClick={() => (scaled ? change(k.id, now, 'set', k.value) : change(k.id, 1.1, 'scale'))}>{scaled ? `× = ${lit(Number(now.toPrecision(4)))}` : (k.unit ?? 'value').replace(/^x\b/, '×')}<ChevronsUpDown size={11} aria-hidden /></button>}</span>
        <Btn small kind="ghost" aria-label={`Reset ${k.label}`} title={`Back to ${lit(k.value)}`} icon={<RotateCcw size={14} />} style={{ visibility: c ? undefined : 'hidden' }} onClick={() => change(k.id, null)} />
      </div>
      {open && <Details k={k} now={now} source={source} onSweep={onSweep} onUse={v => change(k.id, v, 'set', k.value)} />}
    </div>
  )
})

function Details({ k, now, source, onSweep, onUse }: { k: Knob; now: number; source: string; onSweep: (k: Knob) => void; onUse: (v: number) => void }) {
  const [at, setAt] = useState(0), id = k.targets[at], [file, def] = (id ?? '').split('#'), stmtKey = id?.match(/lhs=([\w$]+)/)?.[1]
  const place = useQuery({ queryKey: ['place', source, id], queryFn: async () => { const { items } = await api.literals(source, { file, def, limit: 400, offset: 0 }); return items.find(l => l.id === id) ?? items.find(l => stmtKey && l.stmt.includes(stmtKey)) ?? items.find(l => l.value === k.value) ?? items[0] ?? null }, enabled: !!id, staleTime: Infinity })
  const effect = place.data ? Number((k.mode === 'scale' ? place.data.value * now : now).toFixed(3)) : NaN
  return (
    <div className="kdetail">
      <div>
        <p>{k.description}</p>
        {k.impact_reason && <p className="why">{k.impact_reason}</p>}{k.note && <p className="why">{k.note}</p>}
        <dl><div><dt>Default</dt><dd>{lit(k.value)} {k.unit}</dd></div><div><dt>Range</dt><dd>{lit(k.min)} to {lit(k.max)}{k.log ? ', logarithmic' : ''}</dd></div></dl>
        {place.data && now !== k.value && <p>{k.targets.length > 1 ? `Number ${at + 1}` : 'The number'}: {lit(place.data.value)} becomes <b>{lit(effect)}</b>{lit(effect) === lit(place.data.value) && <span className="badc"> No effect: script numbers have three decimals.</span>}</p>}
        {k.affects.length > 0 && <p className="affects">Moves {k.affects.map(a => <button type="button" key={a} title={a.includes('*') ? a : `Show ${a} on the map`} disabled={a.includes('*')} onClick={() => go('map', '', { v: a })}><code>{a}</code></button>)}</p>}
        <p className="row"><Btn small icon={<FlaskRound size={14} />} onClick={() => onSweep(k)}>Sweep this knob</Btn></p>
        {k.history.length > 0 && <p className="why">Changed {k.edits > 1 ? `${k.edits} times` : 'once'} by the devs{k.history.length > 12 && ', the last 12 are shown'}. Click an old value to use it.</p>}
        {k.history.length > 0 && <table className="khist"><thead><tr><th>Date</th><th>By</th><th>From</th><th>To</th><th>Commit</th></tr></thead><tbody>{k.history.slice(0, 12).map(h => <tr key={h.sha + h.date + h.from}><td>{day(h.date)}</td><td>{h.author}</td><td>{lit(h.from)}</td><td>{k.mode === 'scale' ? lit(h.to) : <button type="button" className="lnk" title="Use this value" onClick={() => onUse(h.to)}>{lit(h.to)}</button>}</td><td title={h.message}>{h.message ?? h.sha.slice(0, 9)}</td></tr>)}</tbody></table>}
      </div>
      <div>
        {k.targets.length > 1 && <div className="targets">{k.targets.slice(0, 40).map((t, i) => <button type="button" key={t} className={cx(i === at && 'on')} title={t} onClick={() => setAt(i)}>{i + 1}</button>)}{k.targets.length > 40 && <small>of {k.targets.length}</small>}</div>}
        {place.data ? <Snippet source={source} file={place.data.file} line={place.data.line} mark={def} col={place.data.col} text={place.data.text} /> : place.data === null ? <p className="note">The place in the script was not found in this source.</p> : <p className="note">Looking up the place in the script</p>}
      </div>
    </div>
  )
}

export type Sort = 'impact' | 'edits' | 'recent' | 'name'
export function KnobList({ groups, knobs, q, group, sort, onlyChanged, source, versus, onlyMoved, than, onSweep, onNumbers, onClear }: { onClear: () => void; groups: KnobGroup[]; knobs: Knob[]; q: string; group: string; sort: Sort; onlyChanged: boolean; source: string; /** Knobs that another version has set differently. */ versus: Map<string, KnobMove>; onlyMoved: boolean; than: string; onSweep: (k: Knob) => void; onNumbers: () => void }) {
  const changes = draft.use(s => s.changes), [open, setOpen] = useState<string | null>(null), past = sort === 'edits' || sort === 'recent'
  const list = useMemo(() => {
    const want = wanted(q), s = q.trim().toLowerCase(), hit = new Map<string, number>(), last = (k: Knob) => k.history.reduce((m, h) => (h.date > m ? h.date : m), '')
    const by: Record<Sort, (a: Knob, b: Knob) => number> = { impact: (a, b) => (b.impact ?? 0) - (a.impact ?? 0) || b.edits - a.edits, edits: (a, b) => b.edits - a.edits || (b.impact ?? 0) - (a.impact ?? 0), recent: (a, b) => last(b).localeCompare(last(a)), name: (a, b) => a.label.localeCompare(b.label) }
    // everyday words from their beginning, or a piece of a script name such as “ProvPrc”
    const fits = (k: Knob) => { if (!s) return true; const p = points(want, `${k.label} ${ALIAS[k.id] ?? ''}`, `${k.description} ${groups.find(g => g.id === k.group)?.label ?? ''}`) || (/[_\d]|[a-z][A-Z]/.test(q) && `${k.id} ${k.affects.join(' ')}`.toLowerCase().includes(s) ? 5 : 0); hit.set(k.id, p); return p > 0 }
    return knobs.filter(k => (!group || k.group === group) && (!onlyChanged || changes[k.id]) && (!onlyMoved || versus.has(k.id)) && fits(k)).sort((a, b) => +(a.available === false) - +(b.available === false) || (s && sort === 'impact' ? (hit.get(b.id)! - hit.get(a.id)!) : 0) || by[sort](a, b))
    // the filter "only changed" must not drop a row while it is being moved back
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [knobs, q, group, sort, onlyChanged, onlyMoved, versus])
  const row = (k: Knob) => <KnobRow key={k.id} k={k} c={changes[k.id]} open={open === k.id} onOpen={setOpen} source={source} onSweep={onSweep} v={versus.get(k.id)} than={than} past={past} />
  const every = <>Every single number of the script is under <button type="button" className="lnk" onClick={onNumbers}>Every number</button>: search there with the short names of the script, for example SF for peasants.</>
  if (!list.length) return q.trim() ? <Nothing what="knob" q={q} onClear={onClear}>{every}</Nothing> : <Nothing what="knob" />
  const one = together(q, list[0].label, list[0].description), people = { noble: 'nobles', burgher: 'burghers', peasant: 'peasants', nomad: 'nomads', resident: 'residents', clergy: 'the clergy' }[one ?? '']
  const numbers = q.trim() !== '' && <p className="nomatch">{list.length} knob{list.length > 1 ? 's' : ''}. {every}</p>, alone = people && <p className="hintline alone">No knob does this for {people} alone. “{list[0].label}” moves them together with others.</p>
  return <div className={cx('knobs', past && 'past')}><div className="knobhead" aria-hidden><span>Knob</span><span title="How much the world usually answers to it, 1 to 5">Impact</span>{past && <span title="How the devs changed it over the years, and how often">Changed by devs</span>}<span /><span className="n">Value</span><span title="Click a unit to multiply instead of setting the value">Unit</span><span /></div>{!q && !group && sort === 'impact' && !onlyChanged && !onlyMoved ? groups.map(g => { const l = list.filter(k => k.group === g.id); return l.length > 0 && <section key={g.id}><h3>{g.label}<small>{g.description}</small></h3>{l.map(row)}</section> }) : <>{alone}{list.map(row)}</>}{numbers}</div>
}
