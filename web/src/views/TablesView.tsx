import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Braces, Copy, Download, Ellipsis, X } from 'lucide-react'
import { useMemo, useRef } from 'react'
import { api } from '../api'
import type { GeoScope, KeyInfo } from '../api/types'
import { signedPct } from '../lib/format'
import { SAVINGS, PRESETS, TEXT_FIELDS } from '../lib/keys'
import { isFilter } from '../lib/expr'
import { change } from '../lib/movers'
import { list as listC, number, oneOf } from '../lib/url'
import { type Ctx, isEnsemble, type Pair, SCOPES, seedsOf, type Side, snap, useAllKeys, useColumnVersion, usePairs, useRuns, useSide, useSideOf } from '../state/data'
import { useRunWorld } from '../state/saves'
import { useFilter } from '../state/filter'
import { getLoc, go, setParams, useParam, useText } from '../state/router'
import { toast } from '../state/store'
import { Btn, Busy, copy, download, Empty, Num, Seg, Tick } from '../ui/base'
import { type Col, Grid, order, type Sort, sortCodec, toText } from '../ui/Grid'
import { HelpLink } from '../ui/HelpLink'
import { LengthNote, lengths } from '../ui/Lengths'
import { NoMatch } from '../ui/NoMatch'
import { Nothing } from '../ui/Nothing'
import { FilterInput } from '../ui/FilterInput'
import { KeyInput } from '../ui/KeyInput'
import { openKey, said } from '../ui/KeyNote'
import { flyTo } from '../ui/Palette'
import { useSides } from '../ui/Slots'
import { NoiseBar, useNoiseMode } from '../ui/Noise'
import { type Judged, referenceFor, useSignals } from '../state/ensemble'
import { NOISE, signals, signalsBy } from '../lib/signal'
import { NoRun } from '../ui/Blank'
import { arrows, Menu, MenuHead, MenuItem } from './code/ui'
import { titleOf, unitOf } from './MapView'
import './pages.css'
import { goodsOf, goodsTable, industriesOf, industryTable } from './tables/entities'

type What = GeoScope | 'good' | 'industry'
type Show = 'a' | 'b' | 'ab' | 'all'
const whatC = oneOf<What>('province', 'area', 'region', 'superregion', 'continent', 'trade_node', 'country', 'good', 'industry'), showC = oneOf<Show>('a', 'b', 'ab', 'all'), exprsC = { read: (s: string) => s.split(' ; ').filter(Boolean), write: (v: string[]) => v.join(' ; ') }
const DEFAULT = ['Class_Total', 'Class_Total * 1000 / km2', '100 * Class_Urban / Class_Total', `${SAVINGS} / Class_Total`, 'TN_ProvPrc1', 'ProdT_Size']
/** A rich country is one with much money, not only with much per head. */
const COUNTRY = [DEFAULT[0], SAVINGS, ...DEFAULT.slice(1)]
const WHAT: { id: What; one: string; many: string }[] = [...SCOPES, { id: 'good', one: 'Good', many: 'Goods' }, { id: 'industry', one: 'Industry', many: 'Industries' }]
const TEXTS: Partial<Record<What, string[]>> = { province: ['owner', 'region'], area: ['region'], region: ['continent'], country: ['continent'] }

/** One measure as up to four columns: A, B, the difference and the change. */
export function valueCols(id: string, label: string, title: string, a: ArrayLike<number> | undefined, b: ArrayLike<number> | null | undefined, show: Show, dull?: ArrayLike<number>, more: { unit?: string; points?: boolean; /** The iterations of both sides, when they are not the same. */ at?: { a: number; b: number } } = {}): Col[] {
  const one = { id, label, title, unit: more.unit, width: Math.min(190, Math.max(96, (label.length + (more.unit?.length ?? 0) * 0.9 + 1) * 7.4 + 34)) + (more.at && b ? 62 : 0) }, out: Col[] = [], n = a?.length ?? b?.length ?? 0
  if (a && (show !== 'b' || !b)) out.push({ ...one, side: b ? 'A' : undefined, at: b ? more.at?.a : undefined, num: a })
  if (b && show !== 'a') out.push({ ...one, id: show === 'b' ? id : `${id}#b`, side: 'B', at: more.at?.b, num: b })
  if (a && b && show === 'all') {
    out.push({ id: `${id}#d`, label: 'B − A', title: `${title}: B − A${more.points ? ', in points' : ''}`, unit: more.points ? 'points' : undefined, width: more.points ? 112 : 92, num: Float64Array.from({ length: n }, (_, i) => b[i] - a[i]), sign: true, dull, delta: more.points })
    // a change of a percentage in percent says nothing: from 0.1 % to -0.4 % would be -500 %
    if (more.points) return out
    out.push({ id: `${id}#p`, label: 'Change', title: `${title}: change from A to B`, width: 112, delta: true, dull, num: Float64Array.from({ length: n }, (_, i) => change(a[i], b[i])), format: signedPct })
  }
  return out
}

function ColumnPicker({ exprs, onExprs, texts, onTexts, list }: { exprs: string[]; onExprs: (v: string[]) => void; texts: string[]; onTexts: (v: string[]) => void; list: KeyInfo[] }) {
  const move = (i: number, d: number) => { const n = [...exprs]; [n[i], n[i + d]] = [n[i + d], n[i]]; onExprs(n) }, have = new Set(list.map(k => k.key))
  return (
    <div className="colpick">
      <h3>Columns</h3>
      <ul>{exprs.map((e, i) => (
        <li key={e}><span title={said(list.find(k => k.key === e)) || e}>{titleOf(e)}</span>{list.some(k => k.key === e && k.label) && <Btn small kind="ghost" aria-label={`${e} in Code`} title="What it is: open it in Code" icon={<Braces size={13} />} onClick={() => openKey(e)} />}<Btn small kind="ghost" aria-label="Left" icon={<ArrowLeft size={13} />} disabled={!i} onClick={() => move(i, -1)} /><Btn small kind="ghost" aria-label="Right" icon={<ArrowRight size={13} />} disabled={i === exprs.length - 1} onClick={() => move(i, 1)} />
          <Btn small kind="ghost" aria-label={`Remove ${titleOf(e)}`} icon={<X size={13} />} onClick={() => onExprs(exprs.filter(x => x !== e))} /></li>
      ))}</ul>
      <KeyInput label="Add a column" placeholder="Add a key or formula" keys={list} value="" onCommit={v => { if (v && !exprs.includes(v)) onExprs([...exprs, v]) }} />
      <div className="chips">{PRESETS.filter(p => !exprs.includes(p.expr) && p.needs.every(k => have.has(k))).map(p => <button type="button" key={p.id} title={p.expr} onClick={() => onExprs([...exprs, p.expr])}>{p.label}</button>)}</div>
      <h3>Texts</h3>
      <div className="ticks">{TEXT_FIELDS.filter(f => f !== 'name').map(f => <Tick key={f} checked={texts.includes(f)} onChange={v => onTexts(v ? [...texts, f] : texts.filter(x => x !== f))}>{titleOf(f)}</Tick>)}</div>
    </div>
  )
}

export default function TablesView() {
  const ids = useSides(), A = useSide(ids.a), B = useSide(ids.b), ref = A?.run.ref ?? '', { data: world, error } = useRunWorld(A?.run), list = useAllKeys(ref), keys = useMemo(() => new Map(list.map(k => [k.key, k])), [list])
  const [what] = useParam('ts', whatC, 'province'), entity = what === 'good' || what === 'industry', scope: GeoScope = entity ? 'province' : what
  const [exprs, setExprs] = useParam('cols', exprsC, what === 'country' ? COUNTRY : DEFAULT), [showP, setShow] = useParam('cm', showC, 'all'), [filter, setFilter] = useText('f'), [sort, setSort] = useParam<Sort>('sort', sortCodec, []), [iter, setIter] = useParam<number | null>('it', number as never, null), [texts, setTexts] = useParam('tx', listC, TEXTS[what] ?? [])
  const show: Show = B ? showP : 'a', sides = useMemo(() => ({ a: A, b: B }), [A, B]), rows = world?.rows(scope), ver = useColumnVersion()
  const ctx = useMemo<Ctx | null>(() => (world && rows && A && keys.size > 30 ? { world, rows, agg: null, sides, iter, keys } : null), [world, rows, A, sides, iter, keys]), mask = useFilter(filter, rows, ctx), pairs = usePairs(entity ? [] : exprs, ctx)
  // while an iteration loads the last one stays on screen
  const last = useRef<Pair[]>([]), shown = useMemo(() => {
    const s = pairs.map((p, i) => (p.a.loading && last.current[i]?.a.values?.length === rows?.n ? last.current[i] : p))
    if (pairs.length && !pairs.some(p => p.a.loading)) last.current = pairs
    return s
  }, [pairs, rows])
  const judgedP = useSignals(!entity && show === 'all' ? exprs : [], !entity && show === 'all' ? ctx : null), [noise] = useNoiseMode(), dulls = useMemo(() => judgedP.of.map(s => (s && noise !== 'show' ? s.map(x => (x === NOISE ? (noise === 'hide' ? 2 : 1) : 0)) : undefined)), [judgedP, noise])
  const all = useRuns().data, chosen = useQuery({ queryKey: ['baseline'], queryFn: () => api.baseline(), staleTime: 300_000 }).data, refSide = useSideOf(useMemo(() => (entity && show === 'all' && A && B ? referenceFor(A.run, B.run, all ?? [], chosen) : undefined), [entity, show, A, B, all, chosen]))
  const ent = useMemo(() => (world ? (what === 'industry' ? industriesOf(world) : goodsOf()) : null), [world, what]), prov = useMemo(() => (entity && rows ? rows.members.flatMap((m, i) => (!mask.keep || mask.keep[i] ? m : [])) : []), [entity, rows, mask.keep])
  const tabs = useMemo(() => {
    if (!entity || !ent || keys.size < 31) return null
    const has = (k: string) => !!keys.get(k)?.scopes.includes('province'), f = (s: Side | undefined) => { if (!s) return; const it = snap(s.iters, iter, s.run.iter); return what === 'good' ? goodsTable(s, it, prov, has) : industryTable(ent, s, it, prov, has) }
    return { a: f(A), b: f(B), base: refSide && !(A && B && isEnsemble(A.run) && isEnsemble(B.run)) ? f(refSide) : undefined }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entity, ent, what, A, B, iter, prov, keys, ver, refSide])
  // goods and industries are held against the dice like places
  const marks = useMemo<Judged & { by: Record<string, Uint8Array> }>(() => {
    const a = tabs?.a?.each, b = tabs?.b?.each, floor = tabs?.base?.each, n = ent?.n ?? 0, no = { of: [null], by: {}, basis: 'none' as const, text: 'One throw of the dice per run: how much of this is luck is not known.', loading: !!(tabs?.a?.loading || tabs?.b?.loading) }
    if (!ent || !a || !b || !A || !B) return no
    if (A.run.iters !== B.run.iters && iter == null) return { ...no, basis: 'length', text: 'Runs of different length are not judged.' }
    const both = a.length > 1 && b.length > 1
    if (!both && (floor?.length ?? 0) < 3) return no
    const by = Object.fromEntries(ent.cols.map(c => [c.id, both ? signals(a.map(x => x[c.id]), b.map(x => x[c.id]), a.length === b.length && seedsOf(A.run) === seedsOf(B.run), n) : signalsBy(tabs!.a!.data![c.id], tabs!.b!.data![c.id], floor!.map(x => x[c.id]), n)]))
    return { of: [by[ent.cols[0].id]], by, basis: both ? 'seeds' : 'reference', text: '', loading: false }
  }, [tabs, ent, A, B, iter])
  const judged = entity ? marks : judgedP, dullOf = (id: string) => { const s = marks.by[id]; return s && noise !== 'show' ? s.map(x => (x === NOISE ? (noise === 'hide' ? 2 : 1) : 0)) : undefined }
  const textKey = texts.join(), len = lengths(A?.run, B?.run, iter), ends = useMemo(() => (len?.uneven && !len.going ? { a: len.a, b: len.b } : undefined), [len?.uneven, len?.going, len?.a, len?.b]) // eslint-disable-line react-hooks/exhaustive-deps
  const cols = useMemo<Col[]>(() => {
    const one = WHAT.find(w => w.id === what)!.one
    if (!world || !rows || !ent) return []
    if (entity) return [{ id: 'name', label: one, text: ent.names, width: 170 }, { id: 'id', label: 'Id', num: Float64Array.from(ent.ids, Number), width: 56, format: String }, ...ent.cols.flatMap(c => valueCols(c.id, c.label, c.title, tabs?.a?.data?.[c.id], B ? tabs?.b?.data?.[c.id] : null, show, dullOf(c.id), { ...c, at: ends }))]
    const paint = rows.color
    return [
      { id: 'name', label: one, text: rows.names, width: 160, color: paint ? i => paint[i] : undefined }, scope === 'province' ? { id: 'id', label: 'Id', num: rows.num.id, width: 60, format: String } : { id: 'provinces', label: 'Provinces', num: rows.num.provinces, width: 90, format: String },
      ...textKey.split(',').filter(t => rows.text[t] && t !== scope).map(t => ({ id: t, label: titleOf(t), text: t === 'owner' ? rows.text.owner.map(o => world.label('owner', o)) : rows.text[t], width: 130 })), ...exprs.flatMap((e, i) => valueCols(e, titleOf(e), said(keys.get(e)) || e, shown[i]?.a.values, shown[i]?.b?.values, show, dulls[i], { unit: unitOf(e) || undefined, points: unitOf(e) === '%', at: ends })),
    ]
  }, [world, rows, entity, ent, tabs, textKey, exprs, show, shown, what, scope, B, dulls, marks, noise, ends]) // eslint-disable-line react-hooks/exhaustive-deps
  const n = entity ? ent?.n ?? 0 : rows?.n ?? 0, by = useMemo<Sort>(() => (sort.length || entity ? sort : [{ id: exprs[0], desc: true }]), [sort, entity, exprs]), used = useMemo(() => { if (what !== 'industry' || !tabs) return null; const k = new Uint8Array(n); for (const o of [tabs.a, B ? tabs.b : null]) o?.data?.places.forEach((v, i) => { if (v > 0) k[i] = 1 }); return k.some(x => x) ? k : null }, [what, tabs, n, B]), ix = useMemo(() => order(n, cols, by, entity ? used : mask.keep), [n, cols, by, mask.keep, entity, used])
  const sel = new Set((getLoc().params.sel ?? '').split(',')), tok = (i: number) => (scope === 'province' ? String(rows!.ids[i]) : `${scope}:${rows!.ids[i]}`), faults = pairs.map((p, i) => ({ name: titleOf(exprs[i]), text: p.a.error ?? p.b?.error ?? '' })).filter(x => x.text), late = faults.filter(x => / is only kept for the end /.test(x.text)), errs = [...faults.filter(x => !late.includes(x)).map(x => `${x.name}: ${x.text}`), tabs?.a?.error, tabs?.b?.error].filter(Boolean)
  const loading = entity ? !!(tabs?.a?.loading || tabs?.b?.loading) : pairs.some(p => p.a.loading || p.b?.loading), end = Math.max(A?.run.iter ?? 0, B?.run.iter ?? 0)
  const open = (i: number) => {
    if (what === 'good') return go('map', '', { v: `TN_ProvPrc${ent!.ids[i]}`, g: null })
    if (entity) return
    if (scope !== 'province') setParams({ g: scope })
    flyTo(scope, rows!.ids[i])
  }
  if (!ids.a) return <NoRun>The tables hold its values for provinces, countries, goods and industries.</NoRun>
  if (!A) return <main className="center"><Empty title="A moment"><Busy>The table appears as soon as the run has a few iterations</Busy></Empty></main>
  if (error) return <main className="center"><Empty title="The table could not be loaded">{error.message}</Empty></main>
  return (
    <main className="tables">
      <div className="tabbar">
        <div className="tabs" role="tablist" onKeyDown={arrows}>{WHAT.map(w => <button type="button" role="tab" key={w.id} aria-selected={w.id === what} tabIndex={w.id === what ? 0 : -1} onClick={() => setParams({ ts: w.id === 'province' ? null : w.id, sort: null, tx: null, ...(entity !== (w.id === 'good' || w.id === 'industry') && { f: null }) }, true)}>{w.many}</button>)}</div>
        <FilterInput keys={list} world={world} value={filter} onCommit={v => setFilter(v || null)} error={mask.error} placeholder={entity ? 'Count only: superregion = "France"' : 'Filter: Paris, or owner = FRA'} />
        {B && <Seg small label="Runs" value={show} onChange={v => setShow(v)} options={[{ id: 'a', label: 'A' }, { id: 'b', label: 'B' }, { id: 'ab', label: 'A and B' }, { id: 'all', label: 'With change' }]} />}
        {!A.run.save && <label className="rng2">At iteration<Num label="Iteration" value={iter ?? end} min={0} max={end} step={10} width={56} onChange={v => setIter(v >= end ? null : v)} /></label>}
        <span className="cnt">{loading ? <Busy>Loading</Busy> : entity ? `${prov.length === 1 ? `Only ${world?.byId.get(prov[0])?.name}` : `${prov.length.toLocaleString('en-US')} provinces`}${used && ix.length < n ? `, ${n - ix.length} industries without a place left out` : ''}` : ix.length === n ? n.toLocaleString('en-US') : `${ix.length.toLocaleString('en-US')} of ${n.toLocaleString('en-US')}`}</span>
        {(show === 'all' || !entity) && <Menu label="View" title="Which columns there are, and what to do with differences that are only noise" on={show === 'all' && noise !== 'fade'} width={380} className="noisepop">
          {show === 'all' && <><MenuHead>{entity ? ent?.cols[0].label : titleOf(exprs[0] ?? '')}: real or only the dice?</MenuHead><NoiseBar judged={judged} sig={judged.of[0]} /></>}
          {!entity && <ColumnPicker exprs={exprs} onExprs={v => setExprs(v)} texts={texts} onTexts={v => setTexts(v)} list={list} />}</Menu>}
        <Menu label="Copy or save this table" bare icon={<Ellipsis size={16} />} width={230}>
          <MenuItem icon={<Copy size={14} />} onClick={() => void copy(toText(cols, ix, '\t')).then(() => toast(`${ix.length} rows copied`, 'ok'))}>Copy for a spreadsheet</MenuItem>
          <MenuItem icon={<Download size={14} />} onClick={() => download(`simmeiou-${what}-${iter ?? end}.csv`, toText(cols, ix, ','))}>Save as CSV</MenuItem>
        </Menu>
        <HelpLink page="Tables-and-filters" what="tables and filters" />
      </div>
      {mask.hint && entity && <div className="nm"><NoMatch hint={mask.hint} onUse={v => setFilter(v)} /></div>}
      <LengthNote a={A.run} b={show === 'a' ? undefined : B?.run} iter={iter} onIter={v => setIter(v, true)} />
      {late.length > 0 && <p className="hintline late">{late.map(x => x.name).join(', ')}: only kept for the end of a run, so values are missing here.</p>}
      {errs.length > 0 && <p className="note bad">{errs.join('. ')}</p>}
      {!ix.length && filter.trim() && !loading ? <Nothing what={WHAT.find(w => w.id === what)!.one.toLowerCase()} q={filter} onClear={() => setFilter(null)} clear="Clear the filter">{mask.hint && <>{!mask.hint.fix && !isFilter(filter) ? 'No country, region, culture or religion is called that either.' : mask.hint.text}{mask.hint.fix && <> <button type="button" className="lnk" onClick={() => setFilter(mask.hint!.fix!)}>Use {mask.hint.fix}</button></>}</>}</Nothing> : !cols.length ? <div className="center"><Busy>Loading</Busy></div> : <Grid label={WHAT.find(w => w.id === what)!.many} cols={cols} rows={ix} sort={by} onSort={s => setSort(s)} dim={loading} rowTitle={what === 'industry' ? undefined : 'Click to see it on the map'} selected={i => !entity && sel.has(tok(i))} onOpen={open} />}
    </main>
  )
}
