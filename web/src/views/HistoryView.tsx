import { CircleSlash, Landmark } from 'lucide-react'
import { useMemo } from 'react'
import type { Confidence, HistoryPlace, HistoryRow, HistorySummary, Verdict } from '../api/types'
import { fmt, pct, scaled } from '../lib/format'
import { begins, fold } from '../lib/search'
import { oneOf } from '../lib/url'
import { useSide, type World } from '../state/data'
import { useRunWorld } from '../state/saves'
import { CONFIDENCE, placeMap, placeOf, sameAxis, useHistoryMetrics, useHistoryPlaces, useHistorySources, useRunHistory, VERDICT, wordsOf, years } from '../state/history'
import { go, useParam, useText } from '../state/router'
import { Badge, Btn, Busy, cx, Empty, SearchBox, Seg, Sel } from '../ui/base'
import { NoRun } from '../ui/Blank'
import { Cite, Range, VerdictMark } from '../ui/Cite'
import { type Col, Grid, order, type Sort, sortCodec } from '../ui/Grid'
import { HelpLink } from '../ui/HelpLink'
import { flyTo } from '../ui/Palette'
import { useSides } from '../ui/Slots'
import { type Dots, XYPlot } from '../ui/XYPlot'
import { HistoryMap } from './history/HistoryMap'
import { TimeLine } from './history/TimeLine'

type Tab = 'map' | 'scatter' | 'time' | 'table'
const tabC = oneOf<Tab>('map', 'scatter', 'time', 'table'), confC = oneOf<Confidence>('A', 'B', 'C', 'D')
const COMPARE = { direct: 'The numbers can be compared directly.', relative: 'Only relations can be compared: both sides are given against a common base, not in money.', context: 'For orientation only. Nothing in the sim measures the same, so it is never scored.' }

/** What the comparison can and cannot say. No single score: always with coverage. With a search or a filter the counts are those of what is shown. */
function Summary({ s, rows, part }: { s: HistorySummary | undefined; rows: HistoryRow[]; /** Not everything is shown. */ part: boolean }) {
  const n = (v: Verdict) => rows.filter(r => r.verdict === v).length, parts = (['inside', 'near', 'low', 'high'] as const).map(k => ({ k, v: part || !s ? n(k) : s[k] ?? 0 })), t = parts.reduce((a, p) => a + p.v, 0), ratios = rows.filter(r => r.verdict !== 'not_comparable' && r.ratio).map(r => r.ratio!).sort((a, b) => a - b)
  const mid = part || !s ? (ratios.length ? ratios[ratios.length >> 1] : null) : s.median_ratio
  return (
    <div className="hsum">
      {part || !s ? <p><b>{t}</b> of {rows.length} observations shown can be compared, in <b>{new Set(rows.filter(r => r.verdict !== 'not_comparable').map(r => `${r.place_type}${r.place}`)).size}</b> places.</p>
        : <p><b>{s.compared}</b> of {s.observations} observations can be compared{s.places != null && <>, in <b>{s.places}</b> place{s.places === 1 ? '' : 's'}</>}{s.coverage != null && <>, where <b>{pct(s.coverage)}</b> of all people of the sim live</>}.{s.coverage != null && s.coverage_solid != null && s.coverage_solid < s.coverage - 0.005 && <> Without rough guesses (confidence D) it is <b>{pct(s.coverage_solid)}</b>: the rest hangs on guesses alone.</>}</p>}
      {t > 0 && <><div className="stack" role="img" aria-label={parts.map(p => `${VERDICT[p.k].word} ${p.v}`).join(', ')}>{parts.filter(p => p.v).map(p => <i key={p.k} title={`${VERDICT[p.k].hint}: ${p.v}`} style={{ flexGrow: p.v, background: VERDICT[p.k].color }} />)}</div>
        <p className="hkeys">{parts.map(p => <span key={p.k}><i style={{ background: VERDICT[p.k].color }} />{VERDICT[p.k].word} {p.v}</span>)}{mid != null && <span>Median sim / source: <b>{fmt(mid)}</b></span>}</p></>}
    </div>
  )
}
function Details({ r, rows, world, sources, places }: { r: HistoryRow; rows: HistoryRow[]; world: World; sources: ReturnType<typeof useHistorySources>; places: Map<string, HistoryPlace> }) {
  const others = rows.filter(x => x.id !== r.id && x.place === r.place && x.place_type === r.place_type && x.metric === r.metric).sort((a, b) => a.year - b.year), ids = placeOf(world, r, places), u = scaled([r.best, r.high, r.sim], r.unit), one = ids.length === 1 ? world.byId.get(ids[0]) : undefined
  return (
    <aside className="hdet scroll" aria-label="Observation">
      <h2>{r.place_label}</h2><small>{r.place_type === 'world' ? 'The whole world' : one ? `Province ${one.name}` : ids.length ? `${ids.length} provinces` : 'Not on this map'}, {years(r)}</small>
      <table className="vals"><tbody><tr><th>Source</th><td><Range o={r} /></td></tr><tr><th>Sim, end of 1356</th><td>{r.sim == null ? '–' : <><b>{u.f(r.sim)}</b><small> {u.unit}</small></>}</td></tr></tbody></table>
      <VerdictMark r={r} />{r.reason && <p className="hintline">{r.reason}</p>}
      <Cite o={r} sources={sources} />
      {others.length > 0 && <><h3>Other statements about this place</h3><ul className="oth">{others.map(o => <li key={o.id}><b>{years(o)}</b> <Range o={o} /><Cite o={o} sources={sources} short /></li>)}</ul></>}
      {(one || (r.place_type !== 'world' && r.place_type !== 'group')) && <Btn small onClick={() => (one ? flyTo('province', one.id) : flyTo(r.place_type, r.place))}>Open on the big map</Btn>}
    </aside>
  )
}

export default function HistoryView() {
  const ids = useSides(), A = useSide(ids.a), B = useSide(ids.b), ref = A?.run.ref ?? '', world = useRunWorld(A?.run).data, metrics = useHistoryMetrics(), sources = useHistorySources(), known = useHistoryPlaces(ref), places = useMemo(() => placeMap(known), [known])
  const [mid, setMid] = useText('hm'), [tabP, setTab] = useParam('hv', tabC, 'map'), [conf, setConf] = useParam('hc', confC, 'D'), [q, setQ] = useText('hq'), [selId, setSel] = useText('hs'), [sort, setSort] = useParam<Sort>('hsort', sortCodec, [])
  const every = mid === 'all', tab = every ? 'table' : tabP, m = every ? undefined : metrics?.find(x => x.id === mid) ?? metrics?.[0], { data, error, isPlaceholderData } = useRunHistory(m || every ? A?.run : undefined, m?.id), other = useRunHistory((m || every) && B ? B.run : undefined, m?.id).data
  // a search knows where a place lies: “Italy” finds Venice, and not every book about Italy
  const words = useMemo(() => new Map((world && known.length ? data?.rows ?? [] : []).map(r => [`${r.place_type}${r.place}`, r])), [data, world, known]), texts = useMemo(() => new Map([...words].map(([k, r]) => [k, fold(wordsOf(world!, r, places))])), [words, world, places])
  const rows = useMemo(() => {
    const w = fold(q).split(/\s+/).filter(Boolean), l = (data?.rows ?? []).filter(r => (every || r.metric === m?.id) && r.confidence <= conf)
    if (every) l.sort((a, b) => +(a.verdict === 'not_comparable') - +(b.verdict === 'not_comparable'))      // first what answers how good the sim is
    if (!w.length) return l
    const place = l.filter(r => { const t = texts.get(`${r.place_type}${r.place}`) ?? fold(r.place_label); return w.every(x => begins(t, x)) })
    return place.length ? place : l.filter(r => { const t = fold(`${r.place_label} ${sources.get(r.source)?.title ?? r.source} ${sources.get(r.source)?.authors ?? ''}`); return w.every(x => t.includes(x)) })
  }, [data, m, every, conf, q, sources, texts])
  const sel = rows.find(r => r.id === selId) ?? null, inB = useMemo(() => new Map(other?.rows.map(r => [r.id, r])), [other]), pick = (r: HistoryRow | null) => setSel(r && r.id !== selId ? r.id : null)
  const both = useMemo(() => rows.filter(r => sameAxis(r) && r.verdict !== 'not_comparable'), [rows])
  const dots = useMemo<Dots[]>(() => (['inside', 'near', 'low', 'high'] as const).map(v => ({ v, l: both.filter(r => r.verdict === v) })).filter(x => x.l.length).map(({ v, l }) => ({ id: v, name: VERDICT[v].word, color: VERDICT[v].color, x: l.map(r => r.best!), y: l.map(r => r.sim!), xLow: l.map(r => r.low ?? r.best!), xHigh: l.map(r => r.high ?? r.best!), names: i => `${l[i].place_label}, ${years(l[i])}` })), [both]), log = both.length > 0 && both.every(r => r.best! > 0 && r.sim! > 0) && m?.id !== 'temperature' && (m?.unit ?? '') !== '°C'
  const ext = useMemo(() => { const v = both.flatMap(r => [r.best!, r.sim!]); return [Math.min(...v), Math.max(...v)] }, [both])
  const cols = useMemo<Col[]>(() => {
    const n = (f: (r: HistoryRow) => number | null | undefined) => Float64Array.from(rows, r => f(r) ?? NaN), t = (f: (r: HistoryRow) => string) => rows.map(f)
    // people are counted one by one: “12.5M” and not “12.5K thousand”
    const one = (r: HistoryRow, v: number | null | undefined) => (v != null && r.unit?.startsWith('thousand') ? v * 1000 : v), unit = (u?: string | null) => (u === 'degC' ? '°C' : u?.replace(/^thousand\b ?/, '') || (u ? 'people' : ''))
    return [
      { id: 'place', label: 'Place', text: t(r => r.place_label), width: 160 }, ...(every ? [{ id: 'metric', label: 'Measure', text: t(r => metrics?.find(x => x.id === r.metric)?.label ?? r.metric), width: 150 }, { id: 'unit', label: 'Unit', text: t(r => unit(r.unit)), width: 90 }] : []), { id: 'year', label: 'Year', num: n(r => r.year), width: 64, format: String }, { id: 'low', label: 'Low', num: n(r => one(r, r.low)), width: 80, format: v => fmt(v) }, { id: 'best', label: every || !m?.unit ? 'Best' : `Best, ${unit(m.unit)}`, num: n(r => one(r, r.best)), width: 80, format: v => fmt(v) }, { id: 'high', label: 'High', num: n(r => one(r, r.high)), width: 80, format: v => fmt(v) },
      { id: 'sim', label: 'Sim', side: B ? 'A' : undefined, num: n(r => one(r, r.sim)), width: 80, format: v => fmt(v, 4) }, ...(B ? [{ id: 'simb', label: 'Sim', side: 'B' as const, num: n(r => one(r, inB.get(r.id)?.sim)), width: 80, format: (v: number) => fmt(v, 4) }] : []), { id: 'ratio', label: 'Sim / source', num: n(r => (r.verdict === 'not_comparable' ? null : r.ratio)), width: 92, format: v => fmt(v) },
      { id: 'verdict', label: 'Verdict', text: t(r => VERDICT[r.verdict].word), width: 126, color: i => VERDICT[rows[i].verdict].color }, { id: 'conf', label: 'Confidence', text: t(r => r.confidence), width: 88 }, { id: 'source', label: 'Source', text: t(r => sources.get(r.source)?.title ?? r.source), width: 260 }, { id: 'loc', label: 'Where in it', text: t(r => r.locator ?? ''), width: 120 },
    ]
  }, [rows, B, inB, sources, every, metrics, m])
  if (metrics && !metrics.length) return <main className="center"><Empty title="No historical data yet" icon={<Landmark size={22} />}>This installation has no observations to compare with.</Empty></main>
  if (!ids.a) return <NoRun>This view holds a run against what historians say.</NoRun>
  if (!A) return <main className="center"><Busy>Loading the run</Busy></main>
  const place = sel ? (data?.rows ?? []).filter(r => r.metric === sel.metric && r.place === sel.place && r.place_type === sel.place_type) : []
  return (
    <main className="history">
      <nav aria-label="Measures">
        <div><button type="button" className={cx(every && 'on')} onClick={() => { setMid('all', true); setSel(null) }}><span>Everything about a place<small>all measures in one table</small></span></button></div>
        {[...new Set(metrics?.map(x => x.group ?? ''))].map(g => <div key={g}>{g && <h3>{g}</h3>}{metrics!.filter(x => (x.group ?? '') === g).map(x => <button type="button" key={x.id} className={cx(x.id === m?.id && 'on')} onClick={() => { setMid(x.id, true); setSel(null) }}><span>{x.label}{x.comparability !== 'direct' && <small>{x.comparability === 'relative' ? 'relations only' : 'context only'}</small>}</span>{x.n != null && <i>{x.n}</i>}</button>)}</div>)}
      </nav>
      <div className="hmain">
        <div className="tbar">
          <Seg small label="Show as" value={tab} onChange={v => setTab(v, true)} options={[{ id: 'map', label: 'Map', disabled: every }, { id: 'scatter', label: 'Sim against source', disabled: every }, { id: 'time', label: 'Over time', disabled: every }, { id: 'table', label: 'Table' }]} />
          <SearchBox value={q} onChange={v => setQ(v)} placeholder={every ? 'A place: Italy, Paris, China …' : 'Place, region, country or source'} />
          <Sel label="Confidence" value={conf} onChange={setConf} options={[{ id: 'D', label: 'Every confidence' }, { id: 'C', label: 'C and better' }, { id: 'B', label: 'B and better' }, { id: 'A', label: 'Only A, contemporary counts' }]} />
          {isPlaceholderData && <Busy />}
        </div>
        <div className="hhead">{m && <p>{m.description} <span>{COMPARE[m.comparability]}</span></p>}{every && <p>Every measure in one table. <span>Type a country, region or city to see all that is known about it.</span></p>}<Summary s={data?.summary.find(x => x.metric === m?.id && !x.region)} rows={rows} part={every || !!q.trim() || conf !== 'D'} /></div>
        {error ? <Empty title="The comparison could not be made">{error.message}</Empty> : A.run.state !== 'done' ? <Empty title="This run is not finished">The sim stands for the end of 1356 only after its last iteration.</Empty> : !data || !world ? <div className="center"><Busy>Comparing with the sources</Busy></div> : !rows.length ? <Empty title="No observation matches">{q && 'There may be none about this place, or it has another name here.'}</Empty>
          : tab === 'map' ? <HistoryMap world={world} refId={ref} rows={rows} places={places} sel={sel} onSel={pick} />
            : tab === 'table' ? <Grid label="Observations" cols={cols} rows={order(rows.length, cols, sort, null)} sort={sort} onSort={s => setSort(s)} selected={i => rows[i].id === selId} onOpen={i => pick(rows[i])} />
              : tab === 'scatter' ? (both.length ? <div className="canvas"><XYPlot series={dots} xLog={log} yLog={log} height={Math.max(320, innerHeight - 330)} xLabel={`Source${m?.unit ? `, ${m.unit}` : ''}`} yLabel="Sim" label="Sim against source" square lines={[{ x0: ext[0], y0: ext[0], x1: ext[1], y1: ext[1], color: 'var(--brass)' }]} onPick={(k, i) => pick(both.filter(r => r.verdict === k)[i])} /><p className="legend">{dots.map(d => <span className="lk" key={d.id}><i style={{ color: d.color }} />{d.name}</span>)}<span className="hintline">Dashed: sim and source agree. Bars: the range of the source.</span></p></div> : <Empty title="Not comparable" icon={<CircleSlash size={22} />}>{m ? COMPARE[m.comparability] : ''} The other pages show the statements themselves.</Empty>)
                : <div className="canvas">{sel ? <><h3>{sel.place_label}</h3><TimeLine obs={place} unit={m?.unit} sources={sources} sel={sel.id} onSel={id => setSel(id)} height={Math.max(300, innerHeight - 360)} sims={[...((sel.sim ?? place.find(r => r.sim != null)?.sim) != null ? [{ id: 'a', name: 'Sim A', color: 'var(--a)', value: (sel.sim ?? place.find(r => r.sim != null)?.sim)! }] : []), ...(B && place.map(r => inB.get(r.id)?.sim).find(v => v != null) != null ? [{ id: 'b', name: 'Sim B', color: 'var(--b)', value: place.map(r => inB.get(r.id)?.sim).find(v => v != null)! }] : [])]} /></>
                  : <div className="placepick"><p className="lead">Choose a place to see all statements about it over the centuries.</p><ul>{Object.values(rows.reduce<Record<string, HistoryRow[]>>((a, r) => { (a[`${r.place_type}${r.place}`] ??= []).push(r); return a }, {})).sort((a, b) => b.length - a.length).slice(0, 80).map(l => <li key={l[0].id}><button type="button" className="lnk" onClick={() => setSel(l[0].id)}>{l[0].place_label}</button> <small>{l.length} statement{l.length > 1 ? 's' : ''}</small></li>)}</ul></div>}</div>}
      </div>
      {sel && world && <Details r={sel} rows={rows} world={world} sources={sources} places={places} />}
      {!sel && <aside className="hdet hintside"><h3>Reading it <HelpLink page="Real-history" what="real history" /></h3><p>Every value has a source, a range and a confidence. Click a place to see them.</p><dl>{(Object.keys(CONFIDENCE) as Confidence[]).map(c => <div key={c}><dt><Badge>{c}</Badge></dt><dd>{CONFIDENCE[c].slice(3)}</dd></div>)}</dl><p>The start of the game is the end of 1356, a few years after the Black Death. Only statements about that time are scored, the others are shown over time.</p><Btn small onClick={() => go('compare')}>Compare two runs instead</Btn></aside>}
    </main>
  )
}
