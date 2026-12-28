import { ChartLine, Crosshair, Factory, Table2, Waves, X } from 'lucide-react'
import { useMemo } from 'react'
import type { KeyInfo, Scope } from '../../api/types'
import { parse, tryParse } from '../../lib/expr'
import { full, scaled } from '../../lib/format'
import { SAVINGS, INCOME, needs } from '../../lib/keys'
import { changeText } from '../../lib/movers'
import { lengths } from '../../lib/lengths'
import type { View } from '../../map/values'
import { type Ctx, outcome, type Sides, useColumnVersion, usePairs, type World } from '../../state/data'
import { useSignals } from '../../state/ensemble'
import { useSeries } from '../../state/series'
import { CLEAR, NOISE, SIGNAL_HINT, SIGNAL_WORD, UNKNOWN } from '../../lib/signal'
import { useLines } from '../../state/colours'
import { useHistoryMetrics, useHistorySources, useLevels, useRunHistory, years } from '../../state/history'
import { go } from '../../state/router'
import { Btn, cx } from '../../ui/base'
import { Cite, Range, VerdictMark } from '../../ui/Cite'
import { type Line, LineChart } from '../../ui/Chart'
import { KeepCourse } from '../../ui/Keep'
import { LengthNote } from '../../ui/Lengths'
import { Mark } from '../../ui/Noise'
import { flyTo } from '../../ui/Palette'

export interface Pick { kind: string; id: string | number; name: string; sub: string; members: number[]; sea?: boolean }
/** Reads a selection token: a province number or kind:key. */
export function resolvePick(w: World, tok: string): Pick | null {
  const i = tok.indexOf(':')
  if (i < 0) {
    const p = w.byId.get(+tok)
    return p ? { kind: 'province', id: p.id, name: p.name, sub: [w.label('area', p.area), w.label('region', p.region)].filter(Boolean).join(', '), members: [p.id], sea: p.sea || !!p.lake } : null
  }
  const kind = tok.slice(0, i), key = tok.slice(i + 1), r = w.rows(kind as never), at = r.index.get(key)
  return at == null ? null : { kind, id: key, name: r.names[at], sub: `${r.members[at].length} provinces`, members: r.members[at] }
}
const FACTS: [string, string, string?][] = [
  ['Population', 'Class_Total', 'thousand'], ['Urbanisation', '100 * Class_Urban / Class_Total', '%'], ['Savings per 1000 people', `${SAVINGS} / Class_Total`], ['Income', INCOME, '¤'], ['Industry size', 'ProdT_Size'],
  ['Communication efficiency', 'pv_ce', '%'], ['Autonomy', 'local_autonomy', '%'], ['Food price', 'TN_ProvPrc1', '¤'], ['Food supply / demand', 'TN_ProvSply1 / TN_ProvDmnd1'], ['Land size', 'Land_Size'], ['Soil', 'Land_Soil'],
]

interface Props {
  world: World; picks: Pick[]; view: View | null; expr: string; title: string; unit: string; sides: Sides; iter: number | null; ctx: Omit<Ctx, 'rows'>; keys: Map<string, KeyInfo>
  onDrop: (p: Pick) => void; onClear: () => void; onFly: () => void; onValue: (v: string) => void; onIter: (i: number) => void; onChart: () => void; onTable: (what: string | null, filter: string | null) => void
}
/** Real or luck, small enough for a line of numbers. The word is always there for those who do not see the colour. */
const Dot = ({ s }: { s?: number }) => <span className={cx('sdot', SIGNAL_WORD[s ?? UNKNOWN])} title={SIGNAL_HINT[s ?? UNKNOWN]}>{SIGNAL_WORD[s ?? UNKNOWN]}</span>
/** The provinces of a place as a filter. */
const filterOf = (p: Pick) => (p.kind === 'province' ? `id = ${p.id}` : p.kind === 'country' ? `owner = ${p.id}` : `${p.kind} = "${p.name}"`)
export function Inspector({ world, picks, view, expr, title, unit, sides, iter, ctx, keys, onDrop, onClear, onFly, onValue, onIter, onChart, onTable }: Props) {
  const one = picks.length === 1 ? picks[0] : null, scope = picks[0].kind as Scope, look = useLines(), sea = !!one?.sea, same = picks.every(p => p.kind === scope), ids = same && !sea ? picks.slice(0, 8).map(p => p.id) : [], course = view?.category ? '' : expr
  const [sa, sb] = useSeries([{ side: sides.a, scope, ids, expr: course }, { side: sides.b, scope, ids, expr: course }], keys, world)
  const facts = useMemo(() => FACTS.filter(([, e]) => needs(e).every(k => keys.has(k))), [keys])
  const rows = world.rows(picks[0].kind as never), fctx = useMemo<Ctx>(() => ({ ...ctx, rows, agg: null }), [ctx, rows])
  const judging = !!one && !sea && !!sides.b, order = judging ? [...new Set([...(tryParse(course).node ? [course] : []), ...facts.map(f => f[1])])] : [], judged = useSignals(order, judging ? fctx : null)
  const vals = usePairs(one && !sea ? facts.map(f => f[1]) : [], one && !sea ? fctx : null), at = rows.index.get(picks[0].id) ?? -1, cmp = !!sides.b, /** The two runs stand at different iterations. */ gap = !!lengths(sides.a?.run, sides.b?.run, iter)?.uneven
  const sigOf = (e: string) => judged.of[order.indexOf(e)]?.[at], now = sigOf(course), told = facts.some(f => { const s = sigOf(f[1]); return s != null && s !== UNKNOWN })
  const lines = useMemo(() => {
    const l: Line[] = []
    ids.forEach((id, i) => {
      const n = picks[i].name, va = sa.byId.get(id), vb = sb.byId.get(id), color = look.color(i)
      if (va) l.push({ id: `a${id}`, name: one ? 'A' : n, color: one ? 'var(--a)' : color, values: [...va], x: sa.x, band: sa.bands?.get(id) })
      if (vb) l.push({ id: `b${id}`, name: one ? 'B' : `${n}, B`, color: one ? 'var(--b)' : color, values: [...vb], x: sb.x, dash: !one, band: one ? sb.bands?.get(id) : undefined })
    })
    return l
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sa, sb, look, picks])
  const metrics = useHistoryMetrics(), sources = useHistorySources(), hist = useRunHistory(metrics?.length ? sides.a?.run : undefined).data
  const past = useMemo(() => (one && hist ? hist.rows.filter(r => r.place_type === one.kind && String(r.place) === String(one.id)).sort((a, b) => Number(a.verdict === 'not_comparable') - Number(b.verdict === 'not_comparable') || a.metric.localeCompare(b.metric) || a.year - b.year) : []), [one, hist])
  const levels = useLevels(past, metrics, expr)
  // the map may be drawn by provinces while a region is selected: every kind of place has its own rows, worked out like a map of that kind
  const ver = useColumnVersion(), kinds = [...new Set(picks.map(p => p.kind))].join(), own = useMemo(() => new Map(kinds.split(',').map(k => {
    const rows = world.rows(k as never), c = { ...ctx, rows, agg: k === view?.rows.scope ? ctx.agg : null }
    if (!tryParse(course).node) return [k, { rows, a: {}, b: null }] as const
    return [k, { rows, a: outcome(parse(course), 'A', c), b: sides.b ? outcome(parse(course), 'B', c) : null }] as const
  })), [kinds, world, ctx, course, sides, view?.rows, ver]) // eslint-disable-line react-hooks/exhaustive-deps
  const valueOf = (p: Pick) => {
    const o = own.get(p.kind), i = o?.rows.index.get(p.id)
    return !o || i == null ? null : { a: o.a.values?.[i], b: o.b?.values?.[i], c: view?.category ? (expr === 'owner' ? world.label('owner', o.rows.text.owner?.[i]) : o.rows.text[expr]?.[i]) : undefined, wait: !!(o.a.loading || o.b?.loading) }
  }
  const prov = one?.kind === 'province' ? world.byId.get(one.id as number) : null
  const goTo = (kind: string, id: string | null, name: string) => (id && name ? <button type="button" className="lnk" onClick={() => flyTo(kind, id)}>{name}</button> : '')
  const land: [string, React.ReactNode][] = prov && !sea ? [
    ['Owner', goTo('country', prov.owner, world.label('owner', prov.owner))], ['Area', goTo('area', prov.area, world.label('area', prov.area))], ['Trade node', goTo('trade_node', prov.trade_node, world.label('trade_node', prov.trade_node))], ['Terrain', world.label('terrain', prov.terrain)], ['Climate', world.label('climate', prov.climate)], ['Culture', world.label('culture', prov.culture)], ['Religion', world.label('religion', prov.religion)],
    ['Size', `${full(prov.km2, 0)} km²`], ['Position', prov.lat == null ? '' : `${Math.abs(prov.lat).toFixed(1)}° ${prov.lat < 0 ? 'S' : 'N'}, ${Math.abs(prov.lon!).toFixed(1)}° ${prov.lon! < 0 ? 'W' : 'E'}`],
  ] : []
  return (
    <aside className={cx('panel insp', cmp && 'two')} aria-label="Selection">
      <header>
        <div><h2>{one ? one.name : `${picks.length} selected`}</h2><small>{one ? `${one.sub}${prov ? ` · ${prov.id}` : ''}` : same ? '' : 'Different kinds'}</small></div>
        <Btn small kind="ghost" aria-label="Fly there" title="Fly there (F)" icon={<Crosshair size={15} />} onClick={onFly} />
        <Btn small kind="ghost" aria-label="Clear the selection" title="Clear (Esc)" icon={<X size={15} />} onClick={onClear} />
      </header>
      {sea ? <section><p className="note"><Waves size={14} aria-hidden />Sea: nothing is simulated here, so there are no values.</p></section> : <section>
        <table className="vals">
          <thead><tr><th>{title}{unit && <small> {unit}</small>}</th><th><i className="ka" />A</th>{cmp && <><th><i className="kb" />B</th><th>Change</th></>}</tr></thead>
          <tbody>{picks.slice(0, 40).map((p, i) => {
            const v = valueOf(p)
            return (
              <tr key={`${p.kind}${p.id}`}>
                <th>{!one && <button type="button" className="drop" aria-label={`Remove ${p.name}`} title="Remove" onClick={() => onDrop(p)}><i className="dot" style={{ background: i < 8 ? look.color(i) : 'var(--line2)' }} /><X size={11} /></button>}{!one ? p.name : gap ? 'Value' : iter == null || !sides.a || sides.a.run.save ? 'Now' : `At ${Math.min(iter, sides.a.run.iter)}`}</th>
                {v?.c != null ? <td colSpan={cmp ? 3 : 1}>{v.c}</td> : <><td>{v?.wait && v.a == null ? '…' : full(v?.a)}</td>{cmp && <><td>{full(v?.b)}</td><td className="d">{v?.a != null && v.b != null ? changeText(v.a, v.b, unit) : '–'}</td></>}</>}
              </tr>
            )
          })}</tbody>
        </table>
        <LengthNote small a={sides.a?.run} b={sides.b?.run} iter={iter} onIter={onIter} />
        {picks.length > 40 && <small>and {picks.length - 40} more</small>}
        {judging && course && now != null && <p className="real"><Mark s={now} /><span>{now === NOISE ? 'The dice do as much by themselves. More seeds can tell more.' : now === UNKNOWN ? judged.text : now === CLEAR ? 'More than the dice can do.' : 'Perhaps real. More seeds can tell.'}</span></p>}
      </section>}
      {lines.length > 0 && <section><LineChart x={sa.x} lines={lines} height={150} legend={!one || cmp} label={`${title} over the iterations`} mark={iter} onPick={onIter} levels={levels} title="Over time" /></section>}
      {sa.error && !sea && !view?.category && (tryParse(course).node ? <KeepCourse expr={course} side={sides.a} /> : <p className="hintline">{sa.error}</p>)}
      {one && !sea && facts.length > 0 && at >= 0 && (
        <section><h3>At a glance</h3>
          <table className="vals"><tbody>{facts.map(([n, e, u], i) => {
            const a = vals[i]?.a.values?.[at], b = vals[i]?.b?.values?.[at], s = sigOf(e), k = scaled([a, b], u)
            return <tr key={e} className={cx(e === expr && 'on', s === NOISE && 'faint')}><th><button type="button" className="lnk" title={`Show on the map: ${e}`} onClick={() => onValue(e)}>{n}</button>{k.unit && <small>&nbsp;{k.unit}</small>}</th><td>{k.f(a)}</td>{cmp && <><td>{k.f(b)}</td><td className="d">{changeText(a, b, u)}</td>{told && <td className="sd"><Dot s={s} /></td>}</>}</tr>
          })}</tbody></table>
        </section>
      )}
      {prov && !sea && <section><dl className="facts">{land.filter(f => f[1]).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></section>}
      {one && past.length > 0 && <section><h3>In history</h3><ul className="oth">{past.slice(0, 8).map(r => <li key={r.id}><button type="button" className="lnk" onClick={() => go('history', '', { hm: r.metric, hs: r.id, hv: 'time' })}>{metrics?.find(m => m.id === r.metric)?.label ?? r.metric}</button> <small>{years(r)}</small><br /><Range o={r} /> <VerdictMark r={r} /><Cite o={r} sources={sources} short /></li>)}</ul>{past.length > 8 && <small>and {past.length - 8} more</small>}</section>}
      {!sea && <footer><Btn small icon={<ChartLine size={14} />} onClick={onChart}>Chart</Btn>{same && <><Btn small icon={<Table2 size={14} />} title="Price, supply, demand and stock of every good here" onClick={() => onTable('good', picks.length === 1 ? filterOf(picks[0]) : picks.slice(0, 20).map(filterOf).join(' or '))}>Goods</Btn><Btn small icon={<Factory size={14} />} title="The industries here: size, income, profit" onClick={() => onTable('industry', picks.length === 1 ? filterOf(picks[0]) : picks.slice(0, 20).map(filterOf).join(' or '))}>Industries</Btn></>}</footer>}
    </aside>
  )
}
