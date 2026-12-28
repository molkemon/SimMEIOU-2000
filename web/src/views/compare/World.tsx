import { useQuery } from '@tanstack/react-query'
import { ChevronDown, ChevronsUpDown } from 'lucide-react'
import { useMemo } from 'react'
import { api } from '../../api'
import type { KeyInfo } from '../../api/types'
import { scaled, signed } from '../../lib/format'
import { needs } from '../../lib/keys'
import { change, changeText as changeOf } from '../../lib/movers'
import { NOISE, SIGNAL_WORD } from '../../lib/signal'
import { flat, type Line, logName, type Other, others, type Section, SECTIONS } from '../../lib/world'
import { type Ctx, type Side, usePairs } from '../../state/data'
import { type Judged, useSignals } from '../../state/ensemble'
import { go } from '../../state/router'
import { store } from '../../state/store'
import { Btn, Busy, cx } from '../../ui/base'
import { Mark, useNoiseMode } from '../../ui/Noise'

export interface Value { a: number; b: number; /** Relative change. */ p: number; s?: number; error?: string }
export interface WorldValues { sections: Section[]; of: Map<string, Value>; others: Other[]; judged: Judged; /** Lines without a value at this iteration. */ lost: number; loading: boolean }
/** Which lines are open, kept over visits. */
const open = store<{ on: string[] }>({ on: [] }, { key: 'simmeiou-compare-open', pick: s => s })
export const logExpr = (k: string) => `{${k}}`

/** All values of the comparison of two worlds, from the provinces and from MEIOU's own log. */
export function useWorldValues(A: Side | undefined, B: Side | undefined, iter: number | null, ctx: Ctx | null, keys: Map<string, KeyInfo>, own: { label: string; expr: string; unit?: string }[]): WorldValues {
  const sections = useMemo<Section[]>(() => {
    const has = (l: Line) => !l.expr || needs(l.expr).every(k => keys.has(k))
    return [...SECTIONS, ...(own.length ? [{ id: 'own', title: 'Your measures', hint: 'Marked with the star on the map', lines: own.map((m): Line => ({ id: `own:${m.expr}`, ...m })) }] : [])].map(s => ({ ...s, lines: s.lines.filter(has).map(l => ({ ...l, kids: l.kids?.filter(has) })) })).filter(s => s.lines.length)
  }, [keys, own])
  const lines = useMemo(() => sections.flatMap(s => flat(s.lines)), [sections]), byExpr = useMemo(() => lines.filter(l => l.expr), [lines]), exprs = useMemo(() => byExpr.map(l => l.expr!), [byExpr])
  const pairs = usePairs(exprs, ctx), judged = useSignals(B ? exprs : [], B ? ctx : null), done = A?.run.state === 'done' && B?.run.state === 'done'
  const log = useQuery({ queryKey: ['compare-world', A?.run.id, B?.run.id, iter], queryFn: () => api.compareWorld(A!.run.id, B!.run.id, iter), enabled: done, staleTime: Infinity, retry: false }).data
  return useMemo(() => {
    const of = new Map<string, Value>(), at = new Map(log?.map(x => [x.key, x])), even = A?.run.iters === B?.run.iters || iter != null
    byExpr.forEach((l, i) => { const a = pairs[i]?.a.values?.[0] ?? NaN, b = pairs[i]?.b?.values?.[0] ?? NaN; of.set(l.id, { a, b, p: change(a, b), s: judged.of[i]?.[0], error: pairs[i]?.a.error ?? pairs[i]?.b?.error }) })
    for (const l of lines) if (l.log) { const x = at.get(l.log), m = l.mul ?? 1; if (x && x.a != null && x.b != null) of.set(l.id, { a: x.a * m, b: x.b * m, p: change(x.a, x.b), s: even ? SIGNAL_WORD.indexOf(x.signal) : 0 }) }
    const seen = sections.map(s => ({ ...s, lines: s.lines.map(l => ({ ...l, kids: l.kids?.filter(k => k.expr || of.has(k.id)) })) }))
    return { sections: seen, of, others: log && even ? others(log) : [], judged, lost: byExpr.filter(l => of.get(l.id)?.error).length, loading: judged.loading || pairs.some(p => p.a.loading || p.b?.loading) || (done && !log) }
  }, [sections, lines, byExpr, pairs, judged, log, iter, A, B, done])
}

/** The change in the words that suit the unit. */
export const changeText = (v: Value, unit?: string) => changeOf(v.a, v.b, unit)

/** Opens every line of the table, or closes them. */
function FoldAll({ v }: { v: WorldValues }) {
  const on = open.use(s => s.on), folds = v.sections.flatMap(s => s.lines.filter(l => l.kids?.length).map(l => l.id)), all = folds.length > 0 && folds.every(f => on.includes(f))
  return <Btn small kind="ghost" icon={<ChevronsUpDown size={14} />} onClick={() => open.set({ on: all ? [] : folds })}>{all ? 'Close all' : 'Open all'}</Btn>
}

export function WorldTable({ v, expr, onPick, known, at }: { v: WorldValues; expr: string; onPick: (expr: string) => void; /** Something can be told from the dice: else there is no column for it. */ known: boolean; /** The iterations of A and B, when they differ. */ at?: [number, number] }) {
  const on = new Set(open.use(s => s.on)), [noise] = useNoiseMode(), flip = (id: string) => open.set(s => ({ on: s.on.includes(id) ? s.on.filter(x => x !== id) : [...s.on, id] }))
  // the bars share one scale, set by the lines that are always there: a small price that triples somewhere must not flatten them
  const top = Math.max(0.02, ...v.sections.flatMap(s => s.lines).map(l => v.of.get(l.id)).filter(x => x && x.s !== NOISE && Number.isFinite(x.p)).map(x => Math.abs(x!.p)))
  const wait = <small title="Loading">…</small>
  const cells = (x: Value, unit?: string) => { const u = scaled([x.a, x.b], unit); return { unit: u.unit, tds: <><td>{Number.isNaN(x.a) && v.loading ? wait : u.f(x.a)}</td><td>{Number.isNaN(x.b) && v.loading ? wait : u.f(x.b)}</td><td className="chg" title={`B − A: ${signed(x.b - x.a)}`}>{Number.isFinite(x.p) && x.s !== NOISE && Math.abs(x.p) / top > 0.05 && <u className={x.p < 0 ? 'neg' : 'pos'} style={{ width: `${Math.min(1, Math.abs(x.p) / top) * 46}%` }} />}<span>{(Number.isNaN(x.a) || Number.isNaN(x.b)) && v.loading ? wait : changeText(x, unit)}</span></td>{known && <td>{x.s == null && v.judged.loading ? <small>…</small> : <Mark s={x.s} />}</td>}</> } }
  const course = (k: string) => go('charts', 'own', { cx: logExpr(k), cs: null, ci: null, ct: null })
  const row = (l: Line, kid = false) => {
    const x = v.of.get(l.id)
    if (!x || x.error) return null
    const c = cells(x, l.unit), many = !!l.kids?.length, is = on.has(l.id)
    return <tr key={l.id} className={cx(kid && 'kid', l.expr === expr && 'on', x.s === NOISE && noise !== 'show' && 'faint')}>
      <th>{!kid && (many ? <button type="button" className="fold" aria-expanded={is} aria-label={`${l.label}: ${is ? 'close' : 'open'}`} onClick={() => flip(l.id)}><ChevronDown size={14} aria-hidden /></button> : null)}<button type="button" className="lnk" title={l.hint ?? (l.log ? `“${l.log}” of MEIOU’s own log: see it over time` : undefined)} onClick={() => (l.expr ? onPick(l.expr) : course(l.log!))}>{l.label}</button> <small title={c.unit === '¤' ? '¤ is the ducat of the simulation' : undefined}>{c.unit}</small></th>{c.tds}</tr>
  }
  if (v.loading && ![...v.of.values()].some(x => Number.isFinite(x.a))) return <Busy>Loading the values of both worlds</Busy>
  return (
    <table className={cx('vals big wvals', !known && 'unjudged')}><thead><tr><th>Measure<FoldAll v={v} /></th><th><i className="ka" />A{at && <> at {at[0]}</>}</th><th><i className="kb" />B{at && <> at {at[1]}</>}</th><th>Change</th>{known && <th title="Could the dice alone have done this?">More than dice?</th>}</tr></thead>
      {v.sections.map(s => <tbody key={s.id}><tr className="gh"><th colSpan={5}>{s.title}{s.hint && <small> {s.hint}</small>}</th></tr>{s.lines.map(l => [row(l), ...(on.has(l.id) ? l.kids?.map(k => row(k, true)) ?? [] : [])])}</tbody>)}
      {v.others.length > 0 && <tbody><tr className="gh"><th colSpan={5} title="Clear changes that no line above shows, one per kind. Values near zero are left out">What else changed the most<small> from MEIOU’s own log, with its names</small></th></tr>
        {v.others.map(o => <tr key={o.key}><th><button type="button" className="lnk" title="See it over time" onClick={() => course(o.key)}>{logName(o.key)}</button>{o.more > 0 && <small title="The same value of other places or classes changed clearly in the same direction"> and {o.more} like it</small>}</th>{cells({ a: o.a!, b: o.b!, p: o.rel, s: SIGNAL_WORD.indexOf(o.signal) }).tds}</tr>)}</tbody>}
    </table>
  )
}
