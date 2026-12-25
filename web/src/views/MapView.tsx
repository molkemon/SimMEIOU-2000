import { Download, Filter, Layers, PanelLeftClose, PanelLeftOpen, Star } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { GeoScope, Province } from '../api/types'
import { fmt, scaled, signedPct } from '../lib/format'
import { type Agg, AGGS, PRESETS, TEXT_FIELDS } from '../lib/keys'
import { WORLD_LINES } from '../lib/world'
import { change } from '../lib/movers'
import type { ScaleKind } from '../lib/scales'
import { dayOf } from '../lib/politics'
import { flag, number, numbers, oneOf } from '../lib/url'
import { type Camera, FLAG, type MapEngine } from '../map/engine'
import { useGeo } from '../map/geo'
import { drawLabels, forgetWidths, type LabelStyle, type MapLabel } from '../map/labels'
import { bordersFor, Stage } from '../map/Stage'
import { categoryColors, FAINT, fillOf, isCategory, type Mode, usePaint, useView } from '../map/values'
import { type Ctx, SCOPES, useAllKeys, usePairs, useSide, outcome } from '../state/data'
import { usePolitics, useRunWorld } from '../state/saves'
import { useFilter } from '../state/filter'
import { getLoc, go, setParams, useParam, useText } from '../state/router'
import { useSignals } from '../state/ensemble'
import { useSeries } from '../state/series'
import { isDark, toast, ui } from '../state/store'
import { tryParse } from '../lib/expr'
import { NOISE } from '../lib/signal'
import { Btn, Busy, covered, cx, Empty, Pop, Seg, Sel, Tick } from '../ui/base'
import { NoRun } from '../ui/Blank'
import { MapWait } from '../ui/MapWait'
import { HelpLink } from '../ui/HelpLink'
import { NoMatch } from '../ui/NoMatch'
import { KeepCourse } from '../ui/Keep'
import { KeyInput } from '../ui/KeyInput'
import { Mark, NoiseBar, useNoiseMode } from '../ui/Noise'
import { useSides } from '../ui/Slots'
import { Inspector, type Pick, resolvePick } from './map/Inspector'
import { Legend } from './map/Legend'
import { Timeline } from './map/Timeline'
import { YearLine } from './map/YearLine'
import { exportPng } from './map/exportPng'

const START = 'Class_Total * 1000 / km2'
const modeC = oneOf<Mode>('a', 'b', 'diff', 'ratio', 'swipe'), scaleC = oneOf<ScaleKind | 'auto'>('auto', 'linear', 'log', 'quantile', 'diverging'), scopeC = oneOf<GeoScope>('province', 'area', 'region', 'superregion', 'continent', 'trade_node', 'country')
const aggC = oneOf<Agg | 'auto'>('auto', 'sum', 'mean', 'weighted', 'median', 'max')
const range = { read: (s: string) => { const [a, b] = s.split('..').map(x => (x === '' ? NaN : +x)); return s.includes('..') ? ([Number.isNaN(a) ? -Infinity : a, Number.isNaN(b) ? Infinity : b] as [number, number]) : undefined }, write: (r: [number, number] | null) => (r ? r.map(x => (Number.isFinite(x) ? Number(x.toPrecision(5)) : '')).join('..') : '') }
const STYLE: Record<'dark' | 'light', LabelStyle> = { dark: { ink: '#f4f1e4', halo: 'rgba(8,14,17,.78)', sea: '#7fa3b1' }, light: { ink: '#1b2a30', halo: 'rgba(255,255,255,.82)', sea: '#4c7482' } }
export const titleOf = (v: string, own: { label: string; expr: string }[] = []) => ([...PRESETS, ...own].find(p => p.expr === v) ?? WORLD_LINES.find(p => p.expr === v))?.label ?? (isCategory(v) ? v.replace('_', ' ').replace(/^./, c => c.toUpperCase()) : v)
export const unitOf = (v: string) => (PRESETS.find(p => p.expr === v) ?? WORLD_LINES.find(p => p.expr === v))?.unit ?? ''

export default function MapView() {
  const dark = isDark(), opt = ui.use(), ids = useSides(), A = useSide(ids.a), B = useSide(ids.b), main = A ?? B, ref = main?.run.ref ?? ''
  const past = !!main?.run.save, [year, setYear] = useParam<number | null>('y', number as never, null), politics = usePolitics(main?.run), then = past && year != null && politics && dayOf(year) < politics.day && year < Math.floor(politics.day / 10000) ? year : null, day = then == null ? null : dayOf(then), { data: world, error: werr } = useRunWorld(main?.run, day), { data: geo, error: gerr } = useGeo(ref), list = useAllKeys(ref), keys = useMemo(() => new Map(list.map(k => [k.key, k])), [list])
  const [expr, setExpr] = useText('v', START), [scope] = useParam('g', scopeC, 'province'), [aggP, setAgg] = useParam('agg', aggC, 'auto'), [modeP, setMode] = useParam('m', modeC, 'a'), mode: Mode = B || modeP === 'a' ? modeP : 'a'
  const [iter, setIter] = useParam<number | null>('it', number as never, null), [kind, setKind] = useParam('sc', scaleC, 'auto'), [pal, setPal] = useText('pal'), [rev, setRev] = useParam('rev', flag, false)
  const [dom, setDom] = useParam<number[]>('dom', numbers, []), [brush, setBrush] = useParam<[number, number] | null>('br', range as never, null), [filter, setFilter] = useText('f'), [sel, setSel] = useText('sel'), fly = getLoc().params.fly
  const agg = aggP === 'auto' ? null : aggP, sides = useMemo(() => ({ a: A, b: B }), [A, B]), base = useMemo(() => (world ? { world, agg, sides, iter, keys } : null), [world, agg, sides, iter, keys]), rows = world?.rows(scope)
  const ctx = useMemo<Ctx | null>(() => (base && rows && keys.size > 30 ? { ...base, rows } : null), [base, rows, keys])
  const view = useView(world, expr, scope, agg, sides, iter, mode, keys), preset = PRESETS.find(p => p.expr === expr)
  const paint = usePaint(view, mode, { kind, pal, rev, lo: dom[0] ?? null, hi: dom[1] ?? null, dark, guess: preset?.scale }), mask = useFilter(filter, rows, ctx)
  const cat = isCategory(expr), cmp = !!B && !cat && (mode === 'diff' || mode === 'ratio'), judged = useSignals(cmp && tryParse(expr).node ? [expr] : [], cmp ? ctx : null), sig = judged.of[0] ?? null, [noise] = useNoiseMode(), title = titleOf(expr, opt.presets), unit = mode === 'ratio' ? '%' : unitOf(expr), world1 = cat || !tryParse(expr).node ? '' : expr
  const [wa, wb] = useSeries([{ side: A, scope: 'world', ids: [], expr: world1 }, { side: B, scope: 'world', ids: [], expr: world1 }], keys, world)

  // a value without a course still has one for the world at the end
  const wctx = useMemo<Ctx | null>(() => (ctx && world && world1 && wa.error ? { ...ctx, rows: world.whole, iter: null } : null), [ctx, world, world1, wa.error]), wend = usePairs([world1 || '0'], wctx)[0], ends: [number | undefined, number | undefined] = wctx ? [wend.a.values?.[0], wend.b?.values?.[0]] : [undefined, undefined]

  const [eng, setEng] = useState<{ e: MapEngine } | null>(null), [hover, setHover] = useState<{ id: number; x: number; y: number } | null>(null), [swipe, setSwipe] = useState(0.5), [more, setMore] = useState(false), [save, setSave] = useState(false)
  const moreRef = useRef<HTMLButtonElement>(null), saveRef = useRef<HTMLButtonElement>(null)
  const e = eng?.e.geo ? eng.e : null
  const picks = useMemo(() => (world && sel ? sel.split(',').map(t => resolvePick(world, t)).filter((p): p is Pick => !!p) : []), [world, sel])
  // the past of a save has countries, cultures and religions, but no numbers
  useEffect(() => { if (year != null && main && (!past || (politics && (then == null || !cat)))) setYear(null) }, [year, main, past, politics, then, cat]) // eslint-disable-line react-hooks/exhaustive-deps
  const one = picks.length === 1 ? picks[0] : null, lead = (one && (one.kind === 'country' ? String(one.id) : world?.byId.get(one.members[0])?.owner)) || (politics?.player ?? '')
  const rowOf = useMemo(() => { const m = new Int32Array((world?.max ?? 0) + 2).fill(-1); rows?.members.forEach((l, r) => { for (const p of l) m[p] = r }); return m }, [rows, world])
  const pads = useMemo<[number, number, number, number]>(() => (innerWidth > 1000 ? [340, 10, picks.length ? 350 : 10, 70] : [10, 10, 10, 70]), [picks.length])

  // --- what the renderer needs. eng is a new object whenever the map itself was loaded anew (a run of another version): colours, groups and marks have to go there again
  useEffect(() => {
    if (!e || !world) return
    const n = e.slots, num = (f: (p: Province) => string | null) => { const ix = new Map<string, number>(), o = new Uint16Array(n); for (const p of world.provinces) { const k = f(p); if (!k) continue; let v = ix.get(k); if (!v) ix.set(k, (v = ix.size + 1)); if (p.id < n) o[p.id] = v } return o }
    e.setGroups(num(p => p.owner), num(p => p.area), num(p => (scope === 'province' || scope === 'country' || scope === 'area' ? p.region : p[scope])))
  }, [eng, e, world, scope])
  useEffect(() => { if (e) { e.borders = bordersFor(scope, opt.borders); e.draw() } }, [e, scope, opt.borders])
  useEffect(() => {
    if (!e || !world || !view) return
    const f = (d?: Float64Array) => fillOf(view, d, paint, e.slots, world, expr, dark, cmp && sig && noise !== 'show' ? r => (sig[r] === NOISE ? (noise === 'hide' ? 0 : FAINT) : 1) : undefined)
    e.swipe = mode === 'swipe' && view.b ? swipe : null
    e.setFill(mode === 'swipe' && view.b ? { a: f(view.a), b: f(view.b) } : { a: f(view.shown) })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [eng, e, world, view, paint, dark, mode, expr, sig, noise])
  useEffect(() => { if (e) { e.swipe = mode === 'swipe' && view?.b ? swipe : null; e.draw() } }, [e, swipe, mode, view])
  useEffect(() => {
    if (!e || !world) return
    const f = new Uint8Array(e.slots), v = view?.shown
    for (const p of world.provinces) if (p.sea || p.lake) f[p.id] |= FLAG.water
    if ((mask.keep || brush) && rows) rows.members.forEach((m, r) => { const off = (mask.keep && !mask.keep[r]) || (brush && v && !(v[r] >= brush[0] && v[r] <= brush[1])); if (off) for (const p of m) f[p] |= FLAG.dim })
    for (const p of picks) for (const i of p.members) f[i] |= FLAG.selected
    if (hover && rows) for (const i of rows.members[rowOf[hover.id]] ?? [hover.id]) if (!world.byId.get(i)?.sea) f[i] |= FLAG.hover
    e.setFlags(f)
  }, [eng, e, world, rows, rowOf, mask.keep, brush, view, picks, hover?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  // --- labels
  const labels = useMemo<MapLabel[]>(() => {
    if (!world) return []
    const l: MapLabel[] = []
    if (scope === 'province' || scope === 'country') for (const c of world.countries) { if (c.label && (c.provinces ?? 1) > 0 && c.tag !== 'AAA') l.push({ ...c.label, text: c.name, kind: 'group', caps: true, weight: c.km2 ?? 0 }) }
    else for (const g of Object.values(world.groups[scope] ?? {})) if (g.label && !g.sea) l.push({ ...g.label, text: g.name, kind: 'group', caps: scope !== 'area', weight: g.km2 ?? 0 })
    l.sort((a, b) => b.weight - a.weight)
    const s: MapLabel[] = Object.values(world.groups.area ?? {}).filter(g => g.sea && g.label).map(g => ({ ...g.label!, text: g.name, kind: 'sea', weight: g.label!.w * g.label!.h }))
    return [...l, ...s.sort((a, b) => b.weight - a.weight)]
  }, [world, scope])
  const near = useMemo<MapLabel[]>(() => {
    if (!world || !rows) return []
    const v = mode === 'swipe' ? undefined : view?.shown
    return world.land.map(id => { const p = world.byId.get(id)!, b = p.bbox, r = rowOf[id], x = v?.[r]; return { text: p.name, x: p.x!, y: p.y!, w: b ? b[2] - b[0] : 10, h: b ? b[3] - b[1] : 10, angle: 0, kind: 'province' as const, weight: p.px ?? 1, sub: scope === 'province' && x != null && !Number.isNaN(x) ? (mode === 'ratio' ? signedPct(x / 100) : fmt(x)) : undefined } }).sort((a, b) => b.weight - a.weight)
  }, [world, rows, rowOf, view, mode, scope])
  useEffect(() => {
    if (!e) return
    e.overlay = (c, m) => {
      if (!opt.labels) return
      const mm = m.minimap, keep: [number, number, number, number][] = mm ? [[mm.x, mm.y, mm.x + mm.w, mm.y + mm.h]] : []
      drawLabels(c, m, m.cam.z > 5.2 ? near : labels, STYLE[dark ? 'dark' : 'light'], keep)
    }
    e.draw()
    let live = true
    void Promise.all(['600', 'italic 500'].map(f => document.fonts.load(`${f} 20px "Alegreya Variable"`))).then(() => { if (live) { forgetWidths(); e.draw() } })
    return () => { live = false }
  }, [e, labels, near, opt.labels, dark])

  // --- camera and address
  const timer = useRef(0), wrote = useRef(''), camText = getLoc().params.cam ?? ''
  const camera = useMemo<Camera | null>(() => { const c = numbers.read(camText); return c?.length === 3 ? { x: c[0], y: c[1], z: c[2] } : null }, [camText])
  const onCamera = useCallback((c: Camera) => { clearTimeout(timer.current); timer.current = window.setTimeout(() => { const s = `${c.x.toFixed(1)},${c.y.toFixed(1)},${c.z.toFixed(3)}`; if (getLoc().view !== 'map' && getLoc().view !== '') return; wrote.current = s; setParams({ cam: s }) }, 350) }, [])
  useEffect(() => () => clearTimeout(timer.current), [])
  useEffect(() => { if (e && camera && camText !== wrote.current) { wrote.current = camText; e.setCamera(camera) } }, [e, camera, camText])
  const fitTo = useCallback((members: number[], pad = pads) => {
    if (!e || !world) return
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9
    for (const i of members) { const b = world.byId.get(i)?.bbox; if (b) { x0 = Math.min(x0, b[0]); y0 = Math.min(y0, b[1]); x1 = Math.max(x1, b[2]); y1 = Math.max(y1, b[3]) } }
    if (x1 >= x0) e.fit(x0, y0, x1, y1, pad, members.length === 1 ? 6.5 : 9)
  }, [e, world, pads])
  useEffect(() => {
    if (!fly || !e || !world) return
    const p = resolvePick(world, fly.startsWith('province:') ? fly.slice(9) : fly)
    setParams({ fly: null, sel: fly.startsWith('province:') ? fly.slice(9) : fly })
    if (p) fitTo(p.members, innerWidth > 1000 ? [340, 10, 350, 70] : pads)
  }, [fly, e, world]) // eslint-disable-line react-hooks/exhaustive-deps

  // --- selection
  const token = (id: number) => { const r = rowOf[id]; return !rows || r < 0 ? null : scope === 'province' ? String(id) : `${scope}:${rows.ids[r]}` }
  const onPick = (id: number, add: boolean) => {
    const t = token(id), cur = sel ? sel.split(',') : []
    if (!t) { if (!add && sel) setSel(null) } else if (!add) setSel(cur.length === 1 && cur[0] === t ? null : t); else setSel(cur.includes(t) ? cur.filter(x => x !== t).join(',') : [...cur, t].join(','))
  }
  const onBox = (x0: number, y0: number, x1: number, y1: number, add: boolean) => {
    if (!e || !world) return
    const s = new Set(add && sel ? sel.split(',') : [])
    for (const id of world.land) { const p = world.byId.get(id)!, [x, y] = e.toScreen(p.x!, p.y!); if (x >= x0 && x <= x1 && y >= y0 && y <= y1) { const t = token(id); if (t) s.add(t) } }
    if (s.size > 400) toast('Only the first 400 are selected'); setSel([...s].slice(0, 400).join(','))
  }
  useEffect(() => {
    const f = (k: KeyboardEvent) => {
      if (k.ctrlKey || k.metaKey || k.altKey || covered() || /^(INPUT|TEXTAREA|SELECT)$/.test((k.target as HTMLElement).tagName)) return
      const modes: Mode[] = ['a', 'b', 'diff', 'ratio', 'swipe'], act: Record<string, () => void> = {
        Escape: () => sel && setSel(null), '+': () => e?.zoomBy(1.6), '=': () => e?.zoomBy(1.6), '-': () => e?.zoomBy(1 / 1.6), 0: () => e?.flyTo({ x: 2950, y: 1020, z: 0.01 }), f: () => fitTo(picks.flatMap(p => p.members)), p: () => ui.set(u => ({ side: !u.side })), m: () => B && setMode(modes[(modes.indexOf(mode) + 1) % 5]),
      }
      act[k.key]?.()
    }
    addEventListener('keydown', f)
    return () => removeEventListener('keydown', f)
  })
  /** Fetches the next iterations before the playback gets there. */
  const onNear = (its: number[]) => { const n = tryParse(expr).node; if (n && ctx) for (const S of ['A', 'B'] as const) for (const i of its) if ((S === 'A' ? A : B)?.iters.includes(i)) outcome(n, S, { ...ctx, iter: i }) }

  const hr = hover ? rowOf[hover.id] : -1, hv = hr >= 0 ? view : null, hu = scaled([hv?.a?.[hr], hv?.b?.[hr]], unitOf(expr)), hp = hover && world ? world.byId.get(hover.id) : null, rank = useMemo(() => { const v = view?.shown; return v ? Float64Array.from(v).sort().reverse() : null }, [view?.shown])
  const seaName = hp && (hp.sea || hp.lake), presets = PRESETS.filter(p => p.needs.every(k => keys.has(k)))
  const savePng = (whole: boolean) => { setSave(false); if (e) exportPng(e, whole, { title: title + (mode === 'diff' ? ', B − A' : mode === 'ratio' ? ', change from A to B' : ''), unit, sub: `${mode === 'b' ? B?.run.name : A?.run.name}${mode === 'diff' || mode === 'ratio' ? ` → ${B?.run.name}` : ''}${main?.run.save ? (then ? `, ${then}` : '') : `, iteration ${iter ?? main?.run.iter}`}`, paint: cat ? null : paint, labels: whole ? labels : e.cam.z > 5.2 ? near : labels, style: STYLE[dark ? 'dark' : 'light'], dark, file: `simmeiou-${title.toLowerCase().replace(/\W+/g, '-')}.png` }) }
  const own = opt.presets.some(p => p.expr === expr)
  if (!ids.a && !ids.b) return <NoRun>The map shows what a run did to every province.</NoRun>
  // the values of the end exist only when a run is over: before that this is no mistake, only early
  const wait = view?.error && main && main.run.state === 'running' && / is only kept for the end /.test(view.error) ? main.run : null
  return (
    <main className="map">
      <h1 className="unseen">Map: {title}. Provinces, regions and countries are found with Ctrl K.</h1>
      <Stage geo={geo} refId={ref} dark={dark} relief={opt.relief} mini={opt.minimap} insets={{ right: picks.length ? 340 : 0, bottom: 66 }} onReady={x => setEng(x ? { e: x } : null)} camera={camera} onCamera={onCamera} onPick={onPick} onBox={onBox}
        onHover={(id, x, y) => setHover(h => (id ? { id, x, y } : h ? null : h))} />
      {(!geo || !world) && <div className="center over">{werr || gerr ? <Empty title="The map could not be loaded">{(werr ?? gerr)!.message}</Empty> : <MapWait source={ref}>Reticulating splines</MapWait>}</div>}
      {!opt.side && <Btn className="sideopen" icon={<PanelLeftOpen size={16} />} title="Show the panel (P)" onClick={() => ui.set({ side: true })}>{title}</Btn>}
      {opt.side && <aside className="panel value" aria-label="Map value">
        <section>
          <KeyInput label="Map value" value={expr} keys={list} onCommit={v => setParams({ v: v === START ? null : v || null, dom: null, br: null }, true)} error={view?.error && !wait && !/^Choose a run/.test(view.error) ? view.error : undefined} />
          {wait && <p className="note"><Busy>{title} comes with the last iteration ({wait.iter} of {wait.iters} now). <button type="button" className="lnk" onClick={() => setParams({ v: 'TN_ProvPrc1' }, true)}>Prices are here already</button></Busy></p>}
          {view?.error && !wait && <KeepCourse expr={expr} side={main} />}
          <div className="chips">{[...presets, ...opt.presets.map(p => ({ ...p, id: p.expr }))].map(p => <button type="button" key={p.id} className={cx(p.expr === expr && 'on')} title={p.expr} onClick={() => setParams({ v: p.expr === START ? null : p.expr, dom: null, br: null }, true)}>{p.label}</button>)}
            <Sel label="Show a field" className="chipsel" value={cat ? expr : ''} onChange={v => v && setParams({ v, dom: null, br: null }, true)} options={[{ id: '', label: 'Political …' }, ...TEXT_FIELDS.filter(f => f !== 'name').map(f => ({ id: f, label: titleOf(f) }))]} />
            {!preset && !cat && !view?.error && <Btn small kind="ghost" on={own} icon={<Star size={13} />} title={own ? 'Remove from your measures' : 'Keep as one of your measures'} aria-label="Keep this formula" onClick={() => { if (own) ui.set(s => ({ presets: s.presets.filter(p => p.expr !== expr) })); else { const label = prompt('Name of this measure', expr); if (label) ui.set(s => ({ presets: [...s.presets, { label, expr }] })) } }} />}</div>
        </section>
        <section className="two">
          <label>By<Sel label="Group by" value={scope} onChange={v => setParams({ g: v === 'province' ? null : v, sel: null, br: null }, true)} options={SCOPES.map(s => ({ id: s.id, label: s.one }))} /></label>
          {scope !== 'province' && !cat ? <label title={AGGS.find(a => a.id === aggP)?.hint ?? 'As the measure wants it: amounts are added up, a price is averaged by people, a fulfilment by the people it is about'}>As<Sel label="Combine provinces" value={aggP} onChange={setAgg} options={[{ id: 'auto', label: 'Automatic' }, ...AGGS.map(a => ({ id: a.id, label: a.label }))]} /></label>
            : !cat && <label>Scale<Sel label="Scale" value={kind} onChange={v => setParams({ sc: v === 'auto' ? null : v, dom: null }, false)} options={[{ id: 'auto', label: `Auto (${paint?.kind ?? '…'})` }, { id: 'linear', label: 'Linear' }, { id: 'log', label: 'Log' }, { id: 'quantile', label: 'Quantile' }, { id: 'diverging', label: 'Diverging' }]} /></label>}
          {scope !== 'province' && !cat && <label>Scale<Sel label="Scale" value={kind} onChange={v => { setKind(v); setDom(null) }} options={[{ id: 'auto', label: `Auto (${paint?.kind ?? '…'})` }, { id: 'linear', label: 'Linear' }, { id: 'log', label: 'Log' }, { id: 'quantile', label: 'Quantile' }, { id: 'diverging', label: 'Diverging' }]} /></label>}
        </section>
        {B && !cat && <section><Seg label="Comparison" value={mode} onChange={v => { setMode(v, true); setDom(null); setBrush(null) }} options={[{ id: 'a', label: 'A', title: A?.run.name }, { id: 'b', label: 'B', title: B.run.name }, { id: 'diff', label: 'B − A', title: 'Difference' }, { id: 'ratio', label: 'Change %', title: 'Change from A to B in percent' }, { id: 'swipe', label: 'Swipe', title: 'A on the left, B on the right' }]} /></section>}
        {!cat && view && paint && view.shown && <section className={cx(view.loading && 'dim')}><Legend view={view} paint={paint} unit={unit} brush={brush} onBrush={b => setBrush(b)} custom={dom.length > 0} onDomain={(lo, hi) => setDom(lo == null || hi == null ? null : [lo, hi])} onPal={p => setPal(p)} rev={rev} onRev={setRev} hover={hv?.shown?.[hr] ?? null} faded={cmp && noise === 'fade' && !!sig?.some(s => s === NOISE)} /></section>}
        {cmp && view?.shown && <section><NoiseBar judged={judged} sig={sig} /></section>}
        {cat && world && view?.category && <CatLegend names={view.category} color={categoryColors(world, expr, dark)} label={n => (expr === 'owner' ? world.label('owner', n) : n)} />}
        {!view?.error && !cat && !view?.shown && <section><Busy>Loading values</Busy></section>}
        <section className="filter">
          <div className="lead2"><Filter size={14} aria-hidden /><KeyInput filter label="Filter" placeholder="Filter: superregion = &quot;France&quot; and Land_Soil > 80" keys={list} value={filter} onCommit={v => setFilter(v || null)} error={mask.error} /></div>
          {mask.keep && <p className="hintline">{mask.count} of {rows?.n} match <button type="button" className="lnk" onClick={() => setFilter(null)}>Clear</button></p>}
          <NoMatch hint={mask.hint} onUse={v => setFilter(v)} />
        </section>
        <footer>
          <Btn ref={moreRef} small icon={<Layers size={14} />} onClick={() => setMore(o => !o)}>Layers</Btn><Btn ref={saveRef} small icon={<Download size={14} />} onClick={() => setSave(o => !o)}>Image</Btn>
          {more && <Pop anchor={moreRef} onClose={() => setMore(false)} width={200} className="menu">{(['labels', 'borders', 'relief', 'minimap'] as const).map(k => <Tick key={k} checked={opt[k]} onChange={v => { ui.set({ [k]: v }); if (k === 'relief') toast('Relief changes when the map is opened again') }}>{{ labels: 'Names', borders: 'Borders', relief: 'Relief', minimap: 'Overview map' }[k]}</Tick>)}</Pop>}
          {save && <Pop anchor={saveRef} onClose={() => setSave(false)} width={230} className="menu"><button type="button" onClick={() => savePng(false)}>This view, double size</button><button type="button" onClick={() => savePng(true)}>Whole world, 5632 × 2304</button></Pop>}
          <HelpLink page="Reading-the-map" what="reading the map" />
          <Btn small kind="ghost" className="last" aria-label="Hide the panel" title="Hide the panel (P)" icon={<PanelLeftClose size={15} />} onClick={() => ui.set({ side: false })} />
        </footer>
      </aside>}
      {picks.length > 0 && world && base && <Inspector world={world} picks={picks} view={view} expr={expr} title={title} unit={unitOf(expr)} sides={sides} iter={iter} ctx={base} keys={keys} onClear={() => setSel(null)} onDrop={p => setSel(sel.split(',').filter(t => t !== (p.kind === 'province' ? String(p.id) : `${p.kind}:${p.id}`)).join(',') || null)}
        onFly={() => fitTo(picks.flatMap(p => p.members))} onValue={v => setExpr(v)} onIter={i => setIter(A?.iters.reduce((a, b) => (Math.abs(b - i) < Math.abs(a - i) ? b : a)) ?? i)} onChart={() => go('charts', 'own', { cx: cat ? null : expr, cs: picks[0].kind, ci: picks.slice(0, 8).map(p => p.id).join(',') })} onTable={(ts, f) => go('tables', '', { ts, f, sort: null })} />}
      {mode === 'swipe' && view?.b && <Swipe at={swipe} onMove={setSwipe} />}
      {hover && hp && seaName && <div className="maptip" style={{ left: Math.min(hover.x + 16, innerWidth - 270), top: hover.y + 18 }}><b>{hp.name}</b><small>{hp.lake ? 'Lake' : 'Sea'}</small></div>}
      {hover && hp && !seaName && <div className="maptip" style={{ left: Math.min(hover.x + 16, innerWidth - 270), top: hover.y + 18 }}>
        <b>{hr >= 0 ? rows!.names[hr] : hp.name}</b><small>{scope === 'province' ? [world!.label('owner', hp.owner), world!.label('region', hp.region)].filter(Boolean).join(', ') || 'Nobody' : `${hp.name}, ${world!.label('owner', hp.owner)}`}</small>
        {hr >= 0 && hv?.category ? <p>{expr === 'owner' ? '' : hv.category[hr]}</p> : hr >= 0 && hv?.a ? <p><span>{title}</span><strong>{mode !== 'b' && <>{B && <i className="ka" />}{hu.f(hv.a[hr])}</>}{hv.b && mode !== 'a' && <><i className="kb" />{hu.f(hv.b[hr])}</>}{hu.unit && <em> {hu.unit}</em>}</strong>{hv.b && mode !== 'a' && mode !== 'b' && <em>{signedPct(change(hv.a[hr], hv.b[hr]))}{cmp && <> <Mark s={sig?.[hr]} /></>}</em>}{rank && hv.shown && !Number.isNaN(hv.shown[hr]) && <small>Rank {rank.indexOf(hv.shown[hr]) + 1 - countNaN(rank)} of {rows!.n}</small>}</p> : hr < 0 && <p>{hp.wasteland ? 'Wasteland' : 'Not simulated'}</p>}
      </div>}
      {past ? <YearLine p={politics} year={then} tag={lead} name={politics && lead === politics.player ? politics.country || lead : world?.label('owner', lead) ?? lead} onYear={y => setParams({ y: y == null ? null : String(y), ...(y != null && !cat && { v: 'owner', dom: null, br: null }) })} />
        : <Timeline side={main} iter={iter} onIter={i => setIter(i)} a={wa} b={wb} ends={ends} title={title} onNear={onNear} />}
    </main>
  )
}
const countNaN = (a: Float64Array) => { let n = 0; while (n < a.length && Number.isNaN(a[n])) n++; return n }

function CatLegend({ names, color, label }: { names: string[]; color: (n: string) => number[]; label: (n: string) => string }) {
  const l = useMemo(() => { const m = new Map<string, number>(); for (const n of names) if (n) m.set(n, (m.get(n) ?? 0) + 1); return [...m].sort((a, b) => b[1] - a[1]) }, [names])
  return <section className="cats"><ul>{l.slice(0, 60).map(([n, c]) => <li key={n}><button type="button" title="Highlight" onClick={() => setParams({ f: `${getLoc().params.v} = "${n}"` })}><i style={{ background: `rgb(${color(n).join(',')})` }} />{label(n)}<small>{c}</small></button></li>)}</ul>{l.length > 60 && <small>and {l.length - 60} more</small>}</section>
}
function Swipe({ at, onMove }: { at: number; onMove: (v: number) => void }) {
  return <div className="swipe" style={{ left: `${at * 100}%` }} role="slider" aria-label="Divide between A and B" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(at * 100)} tabIndex={0}
    onPointerDown={e => e.currentTarget.setPointerCapture(e.pointerId)} onPointerMove={e => { if (e.buttons) { const r = e.currentTarget.parentElement!.getBoundingClientRect(); onMove(Math.min(0.99, Math.max(0.01, (e.clientX - r.left) / r.width))) } }}
    onKeyDown={e => { const d = e.key === 'ArrowLeft' ? -0.02 : e.key === 'ArrowRight' ? 0.02 : 0; if (d) { e.preventDefault(); e.stopPropagation(); onMove(Math.min(0.99, Math.max(0.01, at + d))) } }}><span className="a">A</span><i /><span className="b">B</span></div>
}
