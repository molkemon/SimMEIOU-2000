import { ArrowRight, ChevronDown, ChevronRight } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Class, Code, Fn, Key, System } from '../../../lib/code'
import { isWrite } from '../../../lib/code'
import { type Flow, systemFlows } from '../../../lib/codegraph'
import { type Isle, isKey, type Land, type Plot } from '../../../lib/codeland'
import { cx, Seg } from '../../../ui/base'
import { FnChip, KeyChip, open, SystemChip, to } from '../chips'
import { type Hit, say } from './drawing'
import { many, num } from './parts'

export type FlowBy = 'keys' | 'calls'
export const flowId = (f: Flow) => `${f.from.id}>${f.to.id}`

// ---- the list beside the picture
const FEW = 12
export function FlowList({ code, by, pin, flow, drawn, onPin, onFlow, onEnter }: { code: Code; by: FlowBy; pin: System | null; flow: string; /** How many flows stand in the picture. 0: there is no picture. */ drawn: number; onPin: (s: System | null) => void; onFlow: (id: string) => void; onEnter: (s: System) => void }) {
  const n = (f: Flow) => (by === 'keys' ? f.keys.length : f.calls.length), all = useMemo(() => systemFlows(code).filter(f => n(f)).sort((a, b) => n(b) - n(a)), [code, by]) // eslint-disable-line react-hooks/exhaustive-deps
  const cur = all.find(f => flowId(f) === flow), [whole, setWhole] = useState(false), unit = by === 'keys' ? 'keys' : 'calls'
  useEffect(() => setWhole(false), [pin, by])
  const parts = useMemo(() => code.systems.map(s => ({ s, n: s.fns.length + s.classes.reduce((a, c) => a + c.keys.length, 0) })).filter(p => p.n).sort((a, b) => b.n - a.n), [code])
  const row = (f: Flow, name: React.ReactNode, dir = '') => <li key={flowId(f)}><button type="button" className={cx('cm-frow', dir)} onClick={() => onFlow(flowId(f))}><span>{name}</span><b>{num(n(f))}</b></button></li>, rest = (l: Flow[]) => !whole && l.length > FEW && <button type="button" className="cm-turn" onClick={() => setWhole(true)}>Show all {num(l.length)}</button>, few = (l: Flow[]) => (whole ? l : l.slice(0, FEW))
  if (cur) return <FlowSide key={flow + by} f={cur} by={by} onBack={() => onFlow('')} back={pin?.name ?? 'All parts'} />
  if (pin) {
    const out = all.filter(f => f.from === pin), into = all.filter(f => f.to === pin)
    return (
      <div className="cm-list">
        <button type="button" className="cm-turn back" onClick={() => onPin(null)}>All parts</button>
        <h2>{pin.name}</h2><p className="dimm">{pin.text}</p><p className="dimm">{num(pin.fns.length)} functions and texts in {many(pin.files.length, 'file')}, {many(pin.classes.length, 'class', 'classes')}.</p>
        <p className="two"><button type="button" className="lnk" onClick={() => onEnter(pin)}>Look inside</button><SystemChip s={pin} note="details" /></p>
        <h3 className="out">{by === 'keys' ? 'Writes keys that these read' : 'Calls functions of'}<small>{unit}</small></h3><ul>{few(out).map(f => row(f, f.to.name, 'out'))}</ul>{!out.length && <p className="dimm">None.</p>}{rest(out)}
        <h3 className="in">{by === 'keys' ? 'Reads keys that these write' : 'Is called by'}<small>{unit}</small></h3><ul>{few(into).map(f => row(f, f.from.name, 'in'))}</ul>{!into.length && <p className="dimm">None.</p>}{rest(into)}
      </div>
    )
  }
  return (
    <div className="cm-list">
      <h2>{by === 'keys' ? 'Who gives numbers to whom' : 'Who calls whom'}</h2><p className="dimm">{!drawn ? `${num(all.length)} flows between the parts, the strongest first.` : drawn < all.length ? `${num(drawn)} of ${num(all.length)} flows are drawn: the strongest, and the strongest one of every part.` : `All ${num(all.length)} flows are drawn.`}</p>
      <h3 title={by === 'keys' ? 'Keys that one part writes and another one reads. Helper keys do not count' : 'Places where a function of one part calls one of another'}>From, to<small>{unit}</small></h3>
      <ul>{few(all).map(f => row(f, <>{f.from.name} <ArrowRight size={12} aria-label="to" /> {f.to.name}</>))}</ul>{rest(all)}
      <h3>{num(parts.length)} parts<small>functions and keys</small></h3>
      <ul>{parts.map(p => <li key={p.s.i}><button type="button" className="cm-frow" title={p.s.text} onClick={() => onPin(p.s)}><span>{p.s.name}</span><b>{num(p.n)}</b></button></li>)}</ul>
    </div>
  )
}
const base = (p: string) => p.split('/').pop()!
/** The folder in a word: files of different folders may have the same name. */
const FOLDER: Record<string, string> = { scripted_effects: 'effects', scripted_triggers: 'triggers', customizable_localization: 'texts', custom_gui: 'interface', scripted_functions: 'functions' }
const folder = (p: string) => { const d = p.split('/').at(-2) ?? ''; return FOLDER[d] ?? d.replace(/_/g, ' ') }
type Light = (h: Hit | null) => void
/** A part from inside: its classes and files. */
export function PartList({ isle, onGo, onLinks, light }: { isle: Isle; onGo: (p: Plot) => void; onLinks: () => void; light: Light }) {
  const s = isle.system, [all, setAll] = useState(false), sorted = useMemo(() => [...isle.plots].sort((a, b) => b.n - a.n || a.i - b.i), [isle]), classes = sorted.filter(p => 'keys' in p.of), files = sorted.filter(p => 'path' in p.of), names = new Map<string, number>()
  for (const p of files) if ('path' in p.of) names.set(base(p.of.path), (names.get(base(p.of.path)) ?? 0) + 1)
  const row = (p: Plot) => <li key={p.i}><button type="button" className={cx('cm-frow', 'path' in p.of && 'file')} title={'path' in p.of ? p.of.path + (p.of.text ? `\n${p.of.text}` : '') : p.of.text} onClick={() => onGo(p)} onPointerEnter={() => light({ t: 'plot', plot: p })} onPointerLeave={() => light(null)}><span>{'path' in p.of ? <>{base(p.of.path)}{names.get(base(p.of.path))! > 1 && <small>{folder(p.of.path)}</small>}</> : p.of.name}</span><b>{num(p.n)}</b></button></li>
  return (
    <div className="cm-list">
      <h2>{s.name}</h2><p className="dimm">{s.text}</p>
      <p className="two"><button type="button" className="lnk" onClick={onLinks}>Its connections</button><SystemChip s={s} note="details" /></p>
      {classes.length > 0 && <><h3>{many(classes.length, 'class', 'classes')}<small>keys</small></h3><ul>{classes.map(row)}</ul></>}
      {files.length > 0 && <><h3>{many(files.length, 'file')}<small>functions and texts</small></h3><ul>{(all || files.length < FEW + 4 ? files : files.slice(0, FEW)).map(row)}</ul>{!all && files.length >= FEW + 4 && <button type="button" className="cm-turn" onClick={() => setAll(true)}>Show all {num(files.length)}</button>}</>}
    </div>
  )
}
/** A file or a class from inside: every function or key, the most used first. */
export function MarkList({ land, plot, sel, light }: { land: Land; plot: Plot; /** What is open at the side. */ sel: unknown; light: Light }) {
  const [n, setN] = useState(60), x = plot.of, l = useMemo(() => Array.from({ length: plot.n }, (_, i) => { const m = land.marks[plot.from + i]; return { m, i: plot.from + i, n: m.touches.length + (isKey(m) ? 0 : m.calls.length + m.callers.length) } }).sort((a, b) => b.n - a.n || a.i - b.i), [land, plot])
  useEffect(() => setN(60), [plot])
  return (
    <div className="cm-list">
      <h2>{'path' in x ? base(x.path) : x.name}</h2>{x.text && <p className="dimm">{x.text}</p>}
      <p className="two"><a className="lnk" {...to(x)}>{'path' in x ? 'About this file' : 'About this class'}</a></p>
      <h3>{'path' in x ? many(plot.n, 'function or text', 'functions and texts') : many(plot.n, 'key')}<small title="How often they call, read and write, or are called, read and written">links</small></h3>
      <ul>{l.slice(0, n).map(e => <li key={e.i}><button type="button" className={cx('cm-frow', !isKey(e.m) && 'file')} aria-pressed={e.m === sel} title={isKey(e.m) && e.m.label ? e.m.name : undefined} onClick={() => open(e.m)} onPointerEnter={() => light({ t: 'mark', mark: e.i })} onPointerLeave={() => light(null)}><span>{say(e.m)}</span><b>{num(e.n)}</b></button></li>)}</ul>
      {n < l.length && <button type="button" className="cm-turn" onClick={() => setN(n + 300)}>{l.length - n > 300 ? `Show 300 more of ${num(l.length)}` : `Show all ${num(l.length)}`}</button>}
    </div>
  )
}
/** What a flow consists of: the keys by class with the functions at both ends, or the calls. */
function FlowSide({ f, by, onBack, back }: { f: Flow; by: FlowBy; onBack: () => void; back: string }) {
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set()), [tab, setTab] = useState<'keys' | 'fns'>('keys'), top = useRef<HTMLDivElement>(null)
  useEffect(() => { top.current?.closest('.cm-side')?.scrollTo(0, 0) }, [])
  const classes = useMemo(() => { const m = new Map<Class | null, Key[]>(); for (const k of f.keys) { const l = m.get(k.cls); if (l) l.push(k); else m.set(k.cls, [k]) } return [...m].sort((a, b) => b[1].length - a[1].length) }, [f])
  const ends = useMemo(() => { const on = new Set(f.keys), of = (l: Fn[], w: boolean) => l.map(x => ({ x, n: new Set(x.touches.filter(t => isWrite(t.op) === w && on.has(t.key)).map(t => t.key)).size })).filter(e => e.n).sort((a, b) => b.n - a.n); return { w: of(f.from.fns, true), r: of(f.to.fns, false) } }, [f])
  const calls = useMemo(() => { const m = new Map<Fn, { from: Fn; n: number }[]>(); for (const c of f.calls) { const l = m.get(c.to); if (l) l.push({ from: c.from, n: c.places }); else m.set(c.to, [{ from: c.from, n: c.places }]) } return [...m].sort((a, b) => b[1].length - a[1].length) }, [f])
  const flip = (id: string) => setOpen(s => { const n = new Set(s); if (!n.delete(id)) n.add(id); return n })
  const fold = (id: string, head: React.ReactNode, n: number, body: () => React.ReactNode) => { const on = open.has(id); return <section key={id} className="cm-fold"><button type="button" aria-expanded={on} onClick={() => flip(id)}>{on ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}<span>{head}</span><b>{num(n)}</b></button>{on && <p className="chipline">{body()}</p>}</section> }
  const most = <T,>(id: string, l: T[], one: (x: T) => React.ReactNode, n = 60) => <>{(open.has(`${id}+`) ? l : l.slice(0, n)).map(one)}{l.length > n && !open.has(`${id}+`) && <button type="button" className="lnk" onClick={() => flip(`${id}+`)}>{num(l.length - n)} more</button>}</>
  return (
    <div className="cm-list" ref={top}>
      <button type="button" className="cm-turn back" onClick={onBack}>{back}</button>
      <h2 className="cm-ft">{f.from.name} <ArrowRight size={16} aria-label="to" /> {f.to.name}</h2>
      {by === 'keys' ? <>
        <p className="dimm">{many(f.keys.length, 'key')} that {f.from.name} writes and {f.to.name} reads.</p>
        <Seg small label="Show" value={tab} onChange={setTab} options={[{ id: 'keys', label: 'Keys' }, { id: 'fns', label: 'Functions' }]} />
        {tab === 'keys' ? classes.map(([c, l]) => fold(c?.id ?? '-', c?.name ?? 'No class', l.length, () => most(c?.id ?? '-', l, k => <KeyChip key={k.i} k={k} raw />)))
          : <><h3 className="out">Write them<small>keys</small></h3><ul className="cm-fns">{most('w', ends.w, e => <li key={e.x.i}><FnChip f={e.x} /><b>{num(e.n)}</b></li>)}</ul><h3 className="in">Read them<small>keys</small></h3><ul className="cm-fns">{most('r', ends.r, e => <li key={e.x.i}><FnChip f={e.x} /><b>{num(e.n)}</b></li>)}</ul></>}
      </> : <><p className="dimm">Functions of {f.to.name} that {f.from.name} calls, and from where.</p>{calls.slice(0, 200).map(([x, l]) => <section key={x.i} className="cm-called"><p><FnChip f={x} /> <small>{many(l.length, 'caller')}</small></p><p className="chipline">{most(`c${x.i}`, l, c => <FnChip key={c.from.i} f={c.from} note={c.n > 1 ? `×${c.n}` : undefined} />, 8)}</p></section>)}</>}
    </div>
  )
}
