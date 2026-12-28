import { ArrowLeftRight } from 'lucide-react'
import { useCallback, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { type Class, type Code, type Fn, isWrite, type Key, readSel, selOf, type System } from '../../lib/code'
import { type Flow, systemFlows } from '../../lib/codegraph'
import { landOf, strongest } from '../../lib/codeland'
import { LINES } from '../../lib/palettes'
import { number, oneOf } from '../../lib/url'
import { colours as chosen } from '../../state/colours'
import { setParams, useParam, useText } from '../../state/router'
import { isDark } from '../../state/store'
import { Btn, Seg, Sel, Slider } from '../../ui/base'
import type { TabProps } from './chips'
import type { Scene } from './maps/drawing'
import { Land, type LandRef, type Place, placeAt, Shape } from './maps/Land'
import { type FlowBy, flowId, FlowList, MarkList, PartList } from './maps/Lists'
import { Neighbours } from './maps/Neighbours'
import { type ColorBy, costOf, hasCost, type Paint, painter, type SizeBy } from './maps/paint'
import { many, num, Pick, say } from './maps/parts'
import { Ways } from './maps/Ways'
import { about, Bar, Gap, Menu, MenuRow, ms } from './ui'
import './maps.css'

/** The address of the connections: nothing or mv=all = the map, mc = its camera, n around what is open at the side, p path from `mfrom` to `mto`. mv=s:<id>, d:<path>, c:<id> without a camera = the map at this part, file or class. */
type Go = Parameters<typeof setParams>[0]
const byC = oneOf<FlowBy>('keys', 'calls'), sizeC = oneOf<SizeBy>('defs', 'keys', 'calls', 'cost'), colourC = oneOf<ColorBy>('plain', 'cost', 'kind', 'calls')
const FLOWS = 10
const thing = (c: Code, s: string): Key | Fn | Class | null => { const r = readSel(c, s); return r?.t === 'key' ? r.key : r?.t === 'fn' ? r.fn : r?.t === 'class' ? r.cls : null }
const step = (x: Key | Fn | Class) => !('fields' in x)
/** On a phone there is no room for the picture: the list says the same. */
const slim = matchMedia('(max-width: 700px)'), useSlim = () => useSyncExternalStore(f => { slim.addEventListener('change', f); return () => slim.removeEventListener('change', f) }, () => slim.matches)

/** What the colours and shapes say. Nothing, when they say nothing. */
function Colours({ p }: { p: Paint }) {
  return <>{p.ramp && <span title="A logarithmic scale. Without what a function calls. What only has a time per run is not on it"><small>{ms(p.ramp.lo)} or less</small><i className="ramp" style={{ background: p.ramp.css }} /><small>{about(p.ramp.hi.cost)}{ms(costOf(p.ramp.hi))} a year ({p.ramp.hi.name})</small></span>}{p.legend.map(l => <span key={l.label}>{l.shape != null ? <Shape n={l.shape} color={l.color} /> : <i className="sq" style={{ background: l.color }} />}{l.label}</span>)}</>
}

export default function MapTab({ code, sel }: TabProps) {
  const [mv] = useText('mv'), [pinId] = useText('mp'), [flow] = useText('mf'), [by, setBy] = useParam('mb2', byC, 'keys'), [show, setShow] = useParam('mn', number, FLOWS), costs = useMemo(() => hasCost(code), [code]), s = useMemo(() => readSel(code, sel), [code, sel]), x = thing(code, sel)
  const [size0, setSize] = useParam<SizeBy>('mcs', sizeC, 'keys'), size = size0 === 'cost' && !costs ? 'keys' : size0, [colour, setColour] = useParam<ColorBy>('mco', colourC, 'kind'), by1 = colour === 'cost' && !costs ? 'kind' : colour, [steps, setSteps] = useParam('mst', number, 1), [a] = useText('mfrom'), [b] = useText('mto')
  const lines = chosen.use(c => c.lines), dark = isDark(), from = thing(code, a), end = thing(code, b), level = mv === 'n' ? 'near' : mv === 'p' ? 'way' : 'map', pin = code.system.get(pinId) ?? null, small = useSlim()
  const land = useMemo(() => landOf(code), [code]), paint = useMemo(() => painter(land.marks, by1, dark, LINES[lines].set), [land, by1, dark, lines]), map = useRef<LandRef>(null), want = /^[sdc]:/.test(mv) ? mv : ''
  const go = useCallback((p: Go) => setParams(p, true), []), near = (y: Key | Fn | Class) => go({ mv: 'n', see: selOf(y) })

  // what one is in: with a picture it follows from the camera, without one from the address
  const [seen, setSeen] = useState<Place>({ isle: null, plot: null }), asked = useMemo(() => (small && want ? placeAt(code, land, want) : null), [small, want, code, land]), here: Place = small ? (asked ? ('plots' in asked ? { isle: asked, plot: null } : { isle: asked.isle, plot: asked }) : { isle: null, plot: null }) : seen
  const enter = useCallback((p: NonNullable<Place['isle'] | Place['plot']> | null, also?: Go) => { if (map.current) map.current.go(p, also); else go({ mv: p ? ('plots' in p ? selOf(p.system) : selOf(p.of)) : null, ...also }) }, [go])
  const inside = useCallback((y: System) => { const i = land.isles.find(q => q.system === y); if (i) enter(i, { mp: null, mf: null }) }, [land, enter]), setPin = useCallback((y: System | null) => go({ mp: y?.id ?? null, mf: null }), [go]), setFlow = useCallback((id: string) => go({ mf: id || null }), [go])

  // the flows between the parts
  const all = useMemo(() => { const n = (f: Flow) => (by === 'keys' ? f.keys.length : f.calls.length); return systemFlows(code).filter(n).sort((p, q) => n(q) - n(p)).map(f => ({ f, id: flowId(f), n: n(f) })) }, [code, by])
  const cur = all.find(f => f.id === flow), scene = useMemo((): Scene => {
    const on = new Set(strongest(all.map(q => q.f), show, f => (by === 'keys' ? f.keys.length : f.calls.length))), seen = new Set(all.filter(q => on.has(q.f) || q === cur).map(q => q.id)), within = cur && new Set<number>()
    if (cur && within) { if (by === 'keys') { const keys = new Set(cur.f.keys); for (const k of keys) { within.add(land.keyAt[k.i]); for (const t of k.touches) if (t.fn.system === (isWrite(t.op) ? cur.f.from : cur.f.to)) within.add(land.fnAt[t.fn.i]) } } else for (const c of cur.f.calls) { within.add(land.fnAt[c.from.i]); within.add(land.fnAt[c.to.i]) } }
    return { flows: all, drawn: seen, top: all[0]?.n ?? 1, pin, flow: cur?.id ?? '', chosen: !s ? null : s.t === 'key' ? s.key : s.t === 'fn' ? s.fn : s.t === 'class' ? s.cls : s.t === 'file' ? s.file : s.system, within: within ?? null }
  }, [all, by, show, pin, cur, s, land]), drawn = scene.drawn.size
  const flowSay = (id: string) => { const f = all.find(q => q.id === id); return f && <><b>{f.f.from.name}</b> to <b>{f.f.to.name}</b>: {by === 'keys' ? `${many(f.n, 'key')} written there and read here` : many(f.n, 'call')}. Click to see them.</> }
  const link = (t: string, f: () => void) => <a href="#" onClick={e => { e.preventDefault(); f() }}>{t}</a>, back = () => go({ mv: null })
  const colours: { id: ColorBy; label: string; title?: string }[] = [{ id: 'kind', label: 'Kind' }, ...(costs ? [{ id: 'cost' as const, label: 'Time' }] : []), { id: 'calls', label: 'Not used', title: 'Effects and triggers that nothing in the script calls, and keys that nothing reads. Interface files are not searched.' }, { id: 'plain', label: 'None' }]
  const sizes: { id: SizeBy; label: string }[] = [{ id: 'keys', label: 'Accesses to keys' }, { id: 'calls', label: 'Callers' }, ...(costs ? [{ id: 'cost' as const, label: 'Time in a year' }] : []), { id: 'defs', label: 'All the same' }]
  const { isle, plot } = here, flowsHere = !!pin || !!cur || !isle, light = useCallback((h: Parameters<LandRef['light']>[0]) => map.current?.light(h), [])
  return (
    <div className="cm cm-map">
      <Bar label="Connections">
        <nav className="cm-crumbs" aria-label="Where you are">
          {level !== 'map' ? link('Back to the map', back) : isle ? link('All parts', () => enter(null)) : <b>All parts</b>}
          {level === 'map' && isle && <><i>/</i>{plot ? link(isle.system.name, () => enter(isle)) : <b>{isle.system.name}</b>}</>}
          {level === 'map' && plot && <><i>/</i><b>{'path' in plot.of ? plot.of.path.split('/').pop() : plot.of.name}</b></>}
        </nav>
        {level === 'map' && flowsHere && <Seg small label="What connects the parts" value={by} onChange={v => setBy(v, true)} options={[{ id: 'keys', label: 'Keys', title: 'What one part writes and another one reads' }, { id: 'calls', label: 'Calls', title: 'Functions of one part that call those of another' }]} />}
        {level === 'near' && <><Pick code={code} value={x} onPick={near} placeholder="Key, function or class" autoFocus={!x} /><Seg small label="How far" value={String(steps)} onChange={v => setSteps(+v, true)} options={[{ id: '1', label: '1 step' }, { id: '2', label: '2 steps', title: 'Also what feeds those that feed it, and what follows from those that follow' }]} /></>}
        {level === 'way' && <><Pick code={code} value={from} onPick={y => go({ mfrom: selOf(y) })} placeholder="From: key or function" want={step} autoFocus={!from} /><Btn small kind="ghost" title="Turn around" aria-label="Turn around" icon={<ArrowLeftRight size={14} />} onClick={() => go({ mfrom: b, mto: a })} /><Pick code={code} value={end} onPick={y => go({ mto: selOf(y) })} placeholder="To: key or function" want={step} /></>}
        <Gap />
        {level !== 'near' && <Btn small title={x ? `What ${say(x)} reads, writes and calls, and what does so with it` : 'What a key, a function or a class hangs together with'} onClick={() => (x ? near(x) : go({ mv: 'n' }))}>Around one thing</Btn>}
        {level !== 'way' && <Btn small title="The shortest way from one key or function to another" onClick={() => go({ mv: 'p', ...(x && step(x) ? { mfrom: selOf(x) } : {}) })}>Path between two</Btn>}
        {level === 'map' && !small && <Menu label="View" width={360} on={by1 !== 'kind' || size !== 'keys' || show !== FLOWS}>
          <MenuRow below label="Colour"><Seg small label="Colour" value={by1} onChange={v => setColour(v, true)} options={colours} /></MenuRow>
          <MenuRow label="Size of a function or key"><Sel label="Size of a function or key" value={size} onChange={v => setSize(v, true)} options={sizes} /></MenuRow>
          <MenuRow below label={pin ? `All flows of ${pin.name} are drawn` : `The strongest ${num(Math.min(show, all.length))} of ${num(all.length)} flows, and the strongest one of every part`}><Slider label="How many flows are drawn" disabled={!!pin} value={Math.min(show, all.length)} def={Math.min(FLOWS, all.length)} pos={v => Math.sqrt(v / all.length)} inv={t => Math.max(1, Math.round(t * t * all.length))} step={1} onChange={v => setShow(Math.max(1, Math.min(all.length, Math.round(v))))} /></MenuRow>
        </Menu>}
      </Bar>
      <div className={`cm-split ${level}`}>
        {level === 'map' && <aside className="cm-side">{flowsHere ? <FlowList code={code} by={by} pin={pin} flow={flow} drawn={small ? 0 : drawn} onPin={setPin} onFlow={setFlow} onEnter={inside} /> : plot ? <MarkList land={land} plot={plot} sel={x} light={light} /> : <PartList key={isle!.i} isle={isle!} onGo={enter} light={light} onLinks={() => enter(null, { mp: isle!.system.id, mf: null })} />}</aside>}
        {(level !== 'map' || !small) && <div className="cm-main">
          {level === 'map' && <Land ref={map} code={code} scene={scene} paint={paint} size={size} theme={`${dark}${lines}`} want={want} legend={<><Colours p={paint} />{!isle && !s && !pin && !cur && <span>{drawn < all.length ? `${num(drawn)} of ${num(all.length)}` : `All ${num(all.length)}`} flows are drawn</span>}</>} onPin={setPin} onFlow={setFlow} onPlace={setSeen} flowSay={flowSay} onClear={() => { if (!pin && !flow) return false; go({ mp: null, mf: null }); return true }} />}
          {level === 'near' && (x ? <Neighbours x={x} steps={steps} /> : <Start code={code} onPick={near} />)}
          {level === 'way' && (from && end && step(from) && step(end) ? <Ways code={code} a={from as Key | Fn} b={end as Key | Fn} onSwap={() => go({ mfrom: b, mto: a })} /> : <div className="center"><p className="cm-hello">Choose where the path begins and where it ends. It shows by which calls, written keys and reading functions the first one gets to the second one.</p></div>)}
        </div>}
      </div>
    </div>
  )
}

/** Nothing chosen yet: the keys and functions that most others hang on. */
function Start({ code, onPick }: { code: Code; onPick: (x: Key | Fn) => void }) {
  const [keys, fns] = useMemo(() => [
    code.keys.filter(k => k.cls && k.cls.scope !== 'scratch' && k.field?.role !== 'scratch' && k.label).map(x => ({ x, n: new Set(x.touches.map(t => t.fn)).size })).sort((p, q) => q.n - p.n).slice(0, 12),
    code.fns.filter(f => f.kind === 'effect' || f.kind === 'event').map(x => ({ x, n: new Set(x.touches.map(t => t.key)).size + x.calls.length + x.callers.length })).sort((p, q) => q.n - p.n).slice(0, 12),
  ], [code])
  const list = (t: string, l: { x: Key | Fn; n: number }[], of: string) => <section><h3>{t}<small>{of}</small></h3><ul>{l.map(({ x, n }) => <li key={x.i}><button type="button" className="cm-frow" onClick={() => onPick(x)}><span>{say(x)}</span><b>{num(n)}</b></button></li>)}</ul></section>
  return <div className="cm-start"><p className="cm-hello">Search a key, a function or a class above. It stands in the middle, with everything that writes it, reads it, calls it or follows from it around it.</p><div>{list('Keys that most functions use', keys, 'functions')}{list('Functions with the most links', fns, 'links')}</div></div>
}
