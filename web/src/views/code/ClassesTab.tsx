import { memo, useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import { type Class, type Code, type Field, type Link, readSel, type Scope, SCOPES, selOf, type System } from '../../lib/code'
import { around, beside, type ClassEdge, classEdges, type Diagram, edgesAmong, lanes, layered, type Pt } from '../../lib/codegraph'
import { flag, number } from '../../lib/url'
import { getLoc, setParams, useParam, useText } from '../../state/router'
import { Btn, cx, SearchBox, Seg, Sel, Tick, useSize } from '../../ui/base'
import { FnChip, open, type TabProps } from './chips'
import { Few } from './extras/parts'
import { fieldName, FONT, type Line, LINE, Lines, LOW, mainFields, many, num, textWidth, useFonts, wrap } from './maps/parts'
import { Stage, type StageRef } from './maps/Stage'
import { patterns, stem } from '../../lib/codesearch'
import { useNames } from './state'
import { Bar, Gap, Menu, MenuRow, NamesSwitch } from './ui'
import './maps.css'

/** Names of the script as they are measured and drawn. */
const MONO = "400 12.5px 'IBM Plex Mono'", RAWH = 16, TITLE = "600 13.5px 'IBM Plex Sans Condensed'"
/** Lines of a script name in a width: it may break behind _ and in front of a capital letter. */
function rawLines(s: string, width: number): string[] {
  const out: string[] = []
  let line = ''
  for (const p of s.split(/(?<=[_.\s>])(?!_?\u2026)|(?=<)|(?<=[a-z])(?=[A-Z])/)) { if (line && textWidth((line + p).trimEnd(), MONO) > width) { out.push(line.trimEnd()); line = p } else line += p }
  return [...out, line.trimEnd()]
}
const LANES: Scope[][] = [['country'], ['both'], ['province'], ['world', 'node', 'scratch']]
const EDGE = { flow: 'cm-flow', part: 'cm-part', ref: 'cm-ref', script: 'cm-script' } as const
const line = (e: ClassEdge, pts: Pt[], o: Partial<Line> = {}): Line => ({ id: e.id, pts, look: EDGE[e.bond], w: e.bond === 'script' ? Math.min(3.4, 0.8 + Math.sqrt(e.fns.length) * 0.28) : 1.6, end: e.bond === 'part' ? 'none' : e.bond === 'ref' ? 'open' : 'arrow', start: e.bond === 'part' ? 'diamond' : e.both ? 'arrow' : 'none', ...o })
const fits = (c: Class, w: string[]) => { const s = `${c.name} ${c.id} ${c.system.name} ${c.text} ${c.fields.map(f => `${f.name} ${patterns(f).join(' ')}`).join(' ')}`.toLowerCase(); return w.every(x => s.includes(x) || c.keys.some(k => k.name.toLowerCase() === x)) }
/** How a neighbour stands to the chosen class. */
const stands = (e: ClassEdge, x: Class) => { const out = e.from === x; return e.bond === 'part' ? (out ? 'this is a part of it' : 'this is the whole') : e.bond === 'ref' ? 'one refers to the other' : e.both ? 'numbers go both ways' : out ? 'gives numbers to this' : 'gets numbers from this' }

export default function ClassesTab({ code, sel }: TabProps) {
  const [sys, setSys] = useText('dsys'), [foc] = useText('dfoc'), [steps, setSteps] = useParam('dst', number, 1), [script, setScript] = useParam('dl', flag, false), [least, setLeast] = useParam('dn', number, 3), [q, setQ] = useText('dq')
  const words = useDeferredValue(q).toLowerCase().split(/\s+/).filter(Boolean).join(' '), hits = useMemo(() => (words ? new Set(code.classes.filter(c => fits(c, words.split(' ')))) : null), [code, words])
  const s = useMemo(() => readSel(code, sel), [code, sel]), picked = s?.t === 'class' ? s.cls : s?.t === 'key' ? s.key.cls : null, middle = code.cls.get(foc) ?? null, system = middle ? null : code.system.get(sys) ?? null, fonts = useFonts(), [names] = useNames(), [room, size] = useRoom(), [others, setOthers] = useOthers(system, (size?.w ?? 0) > 2400)
  const focus = useCallback((c: Class) => { setParams({ dfoc: c.id, see: `c:${c.id}` }, true) }, [])
  const systems = useMemo(() => [{ id: '', label: 'Part: all' }, ...code.systems.filter(x => x.classes.length).map(x => ({ id: x.id, label: `${x.name} (${x.classes.length})` }))], [code])
  return (
    <div className="cm cm-classes">
      <Bar label="Classes">
        <nav className="cm-crumbs" aria-label="Where you are">
          {middle || system ? <a href="#" onClick={e => { e.preventDefault(); setParams({ dsys: null, dfoc: null }, true) }}>All classes</a> : <b>All classes</b>}
          {middle && <><i>/</i><a href="#" onClick={e => { e.preventDefault(); setParams({ dsys: middle.system.id, dfoc: null }, true) }}>{middle.system.name}</a><i>/</i><b>{middle.name}</b></>}
        </nav>
        {!middle && <Sel label="Part of the mod" value={system?.id ?? ''} onChange={v => { setParams({ dfoc: null, do: null }); setSys(v || null, true) }} options={systems} />}
        {middle && <Seg small label="How far" value={String(steps)} onChange={v => setSteps(+v, true)} options={[{ id: '1', label: '1 step' }, { id: '2', label: '2 steps' }]} />}
        {!middle && picked && <Btn small title={`Puts ${picked.name} in the middle, with everything that feeds it and that it feeds. A double click on a class does the same`} onClick={() => focus(picked)}>Links of this class</Btn>}
        <Gap />
        <NamesSwitch />
        <SearchBox value={q} onChange={v => setQ(v)} placeholder="Highlight" />{hits && <small className="cm-n">{many(hits.size, 'class', 'classes')}</small>}
        <Menu label="View" width={340} on={script || (!!system && others !== few(system, (size?.w ?? 0) > 2400))}>
          {system && <div className="cm-opt"><Tick checked={others} onChange={setOthers} title="Draws the classes of other parts that are linked with these">Classes of other parts</Tick></div>}
          <div className="cm-opt"><Tick checked={script} onChange={v => setScript(v, true)} title="A function that reads keys of one class and writes keys of another links the two">Links found in the script</Tick></div>
          {script && <MenuRow label="Made by"><Sel label="At least so many functions" value={String(least)} onChange={v => setLeast(+v)} options={[1, 2, 3, 5, 10, 20].map(n => ({ id: String(n), label: n === 1 ? 'any function' : `${n} functions or more` }))} /></MenuRow>}
        </Menu>
      </Bar>
      <div className="cm-fill" ref={room}>{!fonts || !size ? null : middle ? <Focus key="f" size={size} code={code} middle={middle} steps={steps} least={script ? least : 0} hits={hits} picked={picked} names={names} onFocus={focus} /> : system ? <Inside key="s" size={size} code={code} system={system} least={script ? least : 0} hits={hits} picked={picked} names={names} onFocus={focus} /> : <Overview key="o" code={code} least={script ? least : 0} hits={hits} picked={picked} names={names} onFocus={focus} />}</div>
    </div>
  )
}
interface Part { code: Code; least: number; hits: Set<Class> | null; picked: Class | null; names: boolean; onFocus: (c: Class) => void }

const Legend = ({ script, scopes = true }: { script: boolean; scopes?: boolean }) => (
  <>
    {scopes && (['country', 'both', 'province', 'node', 'world'] as Scope[]).map(s => <span key={s} title={SCOPES[s].text}><i className={`sq sc-${s}`} />{SCOPES[s].name}</span>)}
    {([['flow', 'numbers go this way'], ['part', 'has parts'], ['ref', 'refers to']] as const).map(([b, t]) => <span key={b}><Mini bond={b} />{t}</span>)}
    {script && <span><Mini bond="script" />only in the script, thicker: more functions</span>}
  </>
)
const Mini = ({ bond }: { bond: ClassEdge['bond'] }) => <Lines w={34} h={12} list={[line({ id: bond, bond, both: false, fns: [] } as unknown as ClassEdge, [[1, 6], [33, 6]])]} />

// ---- all classes in lanes by scope
const Tiny = memo(function Tiny({ c, x, y, w, h, look, raw, also, tag, stop, onFocus }: { c: Class; x: number; y: number; w: number; h: number; look: string; /** Lines of script names instead of the name. */ raw?: string[]; /** Another class begins like this one: the name tells them apart. */ also?: boolean; tag?: string; stop: boolean; onFocus: (c: Class) => void }) {
  return <button type="button" className={cx('cm-tiny', `sc-${c.scope}`, look)} style={{ left: x, top: y, width: w, height: h }} tabIndex={stop ? 0 : -1} data-c={c.id} data-sel={look.includes('picked') ? undefined : selOf(c)} onClick={() => open(c)} onDoubleClick={() => onFocus(c)} title={tag ?? (raw && c.name)}><span>{raw ? <>{raw.map((l, i) => <code key={i}>{l}</code>)}{also && <em>{c.name}</em>}</> : c.name}</span><small>{many(c.keys.length, 'key')}</small></button>
})
const FOOT = 36, PADS = 16, ROW = 20
function Overview({ code, least, hits, picked, names, onFocus }: Part) {
  const [ref, size] = useSize<HTMLDivElement>(), stage = useRef<StageRef>(null), [at0, setAt] = useState<Class | null>(null)
  // laid out for the whole window: when something opens at the side, every class stays in its place and only a part is covered
  const wide = Math.max(size.w, size.w && innerWidth), plan = useMemo(() => {
    if (!wide) return null
    const all = code.classes.map(stem), twin = new Set(all.filter((s, i) => all.indexOf(s) !== i))
    const rows = LANES.map(r => r.map(id => ({ id, classes: code.classes.filter(c => c.scope === id) }))), W = wide - PADS * 2, H = size.h - FOOT - PADS * 2
    const make = (k: number, least: number) => { const w = W / k, cols = Math.max(1, Math.floor((w + 10) / (least + 10))), cw = Math.floor((w + 10) / cols - 10), raw = (c: Class) => rawLines(stem(c), cw - 20), more = (c: Class) => (names ? (raw(c).length - 1 + Number(twin.has(stem(c)))) * RAWH : textWidth(c.name, FONT.m) > cw - 18 ? 16 : 0); return { k, cw, more, raw, twin, p: lanes(rows, w, { cw, ch: ROW, more, gap: 10, head: 28, title: 18, pad: 0 }) } }
    // the biggest scale at which everything fits, in wide columns if there is room. A name that is still too long gets two lines
    for (const k of [1.2, 1.1, 1, 0.95]) for (const least of [240, 208, 184, 172]) { const p = make(k, least); if (p.p.h * k <= H) return p }
    return make(1, 208)
  }, [code, wide, size.h, names])
  const spots = useMemo(() => plan?.p.groups.flatMap(g => g.classes.map(c => ({ cls: c.cls, x: c.x, y: c.y, w: plan.cw, h: ROW + plan.more(c.cls) }))) ?? [], [plan]), at = useMemo(() => new Map(spots.map(s => [s.cls, s])), [spots]), cw = plan?.cw ?? 0
  const all = useMemo(() => new Set(code.classes), [code]), edges = useMemo(() => (least ? edgesAmong(code, all, least) : classEdges(code)), [code, all, least])
  const near = useMemo(() => { const m = new Map<Class, ClassEdge>(); if (picked) for (const e of edges) { const y = e.from === picked ? e.to : e.to === picked ? e.from : null; if (y && (!m.has(y) || m.get(y)!.bond === 'script' || m.get(y)!.bond === 'ref')) m.set(y, e) } return m }, [edges, picked])
  const list = useMemo(() => [...near].map(([, e]) => {
    const a = at.get(e.from), b = at.get(e.to)
    if (!a || !b) return null
    // out of the side that looks at the other card; cards in the same column take the way round the right side
    const right = b.x > a.x + cw, left = b.x + cw < a.x, ay = a.y + a.h / 2, by = b.y + b.h / 2, side = Math.max(a.x, b.x) + cw
    const pts: Pt[] = right ? [[a.x + cw, ay], [b.x, by]] : left ? [[a.x, ay], [b.x + cw, by]] : [[a.x + cw, ay], [side + 14, (ay + by) / 2], [b.x + cw, by]]
    return line(e, pts)
  }).filter(l => !!l), [near, at, cw])
  const stop = at0 && at.has(at0) ? at0 : picked ?? spots[0]?.cls
  const key = (e: React.KeyboardEvent) => {
    const from = at.get(code.cls.get((e.target as HTMLElement).dataset.c ?? '')!), next = from && beside(spots, from, e.key)
    if (!next) return
    e.preventDefault(); setAt(next.cls); stage.current?.reveal(next); (e.currentTarget.querySelector(`[data-c="${next.cls.id}"]`) as HTMLElement | null)?.focus({ preventScroll: true })
  }
  return (
    <div className="cm-fill" ref={ref} onKeyDown={key}>{plan && <Stage ref={stage} w={plan.p.w} h={plan.p.h} fitKey="all" label="All classes" most={plan.k} least={plan.k} pad={PADS} still home={picked ? at.get(picked) : undefined} foot={picked ? <Legend script={!!least} scopes={false} /> : <span>Click a class to see its fields and links, double click to put it in the middle.</span>}>
      {plan.p.lanes.map(l => <section key={l.id} className={`cm-lane sc-${l.id}`} style={{ left: l.x, top: l.y, width: l.w, height: l.h }}><h3 title={SCOPES[l.id as Scope].text}>{SCOPES[l.id as Scope].name}<small>{l.n}</small></h3></section>)}
      {plan.p.groups.map(g => <a key={`${g.lane}${g.system.id}${g.x}${g.y}`} href="#" tabIndex={-1} className={cx('cm-gname', picked && 'dimmed')} style={{ left: g.x, top: g.y, maxWidth: g.w }} title={`All links of ${g.system.name}`} onClick={e => { e.preventDefault(); setParams({ dsys: g.system.id }, true) }}>{g.system.name}</a>)}
      {list.length > 0 && <Lines className="mid" w={plan.p.w} h={plan.p.h} list={list} />}
      {spots.map(({ cls: c, x, y, h }) => { const e = near.get(c); return <Tiny key={c.id} c={c} x={x} y={y} w={cw} h={h} look={cx(c === picked ? 'me picked' : e ? 'near' : picked && 'far', hits && (hits.has(c) ? 'hit' : 'miss'))} raw={names ? plan.raw(c) : undefined} also={names && plan.twin.has(stem(c))} tag={e && picked ? `${picked.name}: ${stands(e, picked)}` : undefined} stop={c === stop} onFocus={onFocus} /> })}
    </Stage>}</div>
  )
}
const LinkText = ({ e, x }: { e: ClassEdge; x?: Class }) => <>{e.links.map((l, i) => <li key={i}>{l.of === x ? <><b>{l.link.kind}</b> {l.to.name}</> : <>{l.of.name} <b>{l.link.kind}</b> {l.to === x ? 'it' : l.to.name}</>}{l.link.text && <small>{l.link.text}</small>}</li>)}{e.bond === 'script' && <li>{e.from.name} <b>goes into</b> {e.to.name}<small>{many(e.fns.length, 'function')} in the script</small></li>}</>

// ---- full cards, laid out in layers
const CW = 262, PAD = 10
interface Full { title: string[]; id: string; w: number; h: number; c: Class; names: boolean; count: string[]; rows: { f: Field; say: string[] }[]; more: number; ends: { t: string; say: string[] }[] }
function full(c: Class, n: number, names: boolean, from?: Set<string>, to?: Set<string>): Full {
  const ends = [['From', from], ['To', to]].flatMap(([t, s]) => (s ? [{ t: t as string, say: wrap([...(s as Set<string>)].sort().join(', '), FONT.s, CW - PAD * 2 - 46) }] : []))
  const count = c.count ? wrap(c.count, FONT.s, CW - PAD * 2 - 6) : [], fields = mainFields(c, n + 1), l = fields.length > n ? fields.slice(0, n - 1) : fields, rows = l.map(f => ({ f, say: names ? patterns(f).flatMap(p => rawLines(p, CW - PAD * 2 - 46)) : wrap(fieldName(f), FONT.m, CW - PAD * 2 - 42) })), more = c.fields.length - rows.length, title = wrap(c.name, TITLE, CW - PAD * 2 - 44)
  return { id: c.id, title, w: CW, c, names, count, rows, more, ends, h: (ends.length ? 9 : 0) + ends.reduce((a, e) => a + e.say.length * LOW + 2, 0) + 34 + (title.length - 1) * LINE + count.length * LOW + (rows.length ? 9 : 0) + rows.reduce((a, r) => a + r.say.length * LINE + 4, 0) + (more ? 23 : 0) + 7 }
}
/** The drawing that comes out largest in the window, tried with columns of different height. */
function roomy(size: { w: number; h: number }, make: (tall: number) => Diagram): Diagram {
  let best: Diagram | null = null, top = 0
  for (const k of [1.1, 0.95, 0.8, 0.66, 0.5]) { const d = make(size.h / k), z = Math.min(1, (size.w - 40) / d.w, (size.h - 90) / d.h); if (z > top * 1.03) { best = d; top = z } }
  return best!
}
/** The size of the drawing area. It only counts in steps, so that dragging the edge of the window does not lay out everything all the time. */
function useRoom(): [(el: HTMLDivElement | null) => void, { w: number; h: number } | null] {
  const [ref, s] = useSize<HTMLDivElement>(), w = Math.round(s.w / 60) * 60, h = Math.round(s.h / 60) * 60
  return [ref, useMemo(() => (w ? { w, h } : null), [w, h])]
}
const Card = memo(function Card({ d, x, y, look, onHover, onFocus }: { d: Full; x: number; y: number; look: string; onHover: (id: string | null) => void; onFocus: (c: Class) => void }) {
  const { c } = d
  return (
    <article className={cx('cm-card', `sc-${c.scope}`, look)} style={{ transform: `translate(${x}px, ${y}px)`, width: d.w, height: d.h }} onPointerEnter={() => onHover(c.id)} onPointerLeave={() => onHover(null)} onDoubleClick={() => onFocus(c)}>
      <button type="button" className="t" title={c.text} onClick={() => open(c)}><b>{d.title.map((l, i) => <i key={i}>{l}</i>)}</b><small>{num(c.keys.length)}</small></button>
      {d.count.map((l, i) => <p key={i}>{l}</p>)}
      {d.rows.length > 0 && <ul className={cx(d.names && 'raw')}>{d.rows.map(({ f, say }) => <li key={f.name}><button type="button" title={`${f.name}\n${f.text}`} onClick={() => open(f.keys[0])}><span>{say.map((l, i) => <i key={i}>{l}</i>)}</span>{f.keys.length > 1 && <small>×{num(f.keys.length)}</small>}</button></li>)}</ul>}
      {d.more > 0 && <button type="button" className="more" onClick={() => open(c)}>{d.rows.length ? `and ${many(d.more, 'more field', 'more fields')}` : many(d.more, 'field')}</button>}
      {d.ends.length > 0 && <dl title="Links with other parts of the mod. View, “Classes of other parts” draws them.">{d.ends.map(e => <div key={e.t}><dt>{e.t}</dt><dd>{e.say.map((l, i) => <i key={i}>{l}</i>)}</dd></div>)}</dl>}
    </article>
  )
})
/** The links behind a line, with the functions that make it. */
function EdgeBox({ e, at, onClose }: { e: { title: string; edges: ClassEdge[] }; at: { x: number; y: number; w: number; h: number }; onClose?: () => void }) {
  const fns = [...new Set(e.edges.flatMap(x => [...x.fns, ...(x.both ? x.back : [])]))].sort((a, b) => b.touches.length - a.touches.length), left = at.x > at.w - 420
  return (
    <aside className={cx('cm-edge', onClose && 'pinned')} data-still data-scroll style={{ left: left ? undefined : at.x + 14, right: left ? at.w - at.x + 14 : undefined, top: at.y < at.h * 0.6 ? at.y + 10 : undefined, bottom: at.y < at.h * 0.6 ? undefined : at.h - at.y + 10 }}>
      {onClose && <button type="button" className="x" aria-label="Close" onClick={onClose}>×</button>}
      <ul>{e.edges.map(x => <LinkText key={x.id} e={x} />)}</ul>
      {fns.length > 0 && (onClose ? <><h4>{many(fns.length, 'function')} in the script</h4><p className="chipline"><Few list={fns} n={12} render={f => <FnChip key={f.i} f={f} />} /></p></> : <p className="dimm">{many(fns.length, 'function')} in the script. Click to see them.</p>)}
    </aside>
  )
}
/** Drawing of a laid out diagram with hover, lines that can be clicked and their explanation. */
function Board({ d, lines, edgesOf, fitKey, label, legend, home, children, onPlain }: { d: Diagram; lines: Line[]; edgesOf: (id: string) => ClassEdge[]; fitKey: string; label: string; legend: boolean; home?: string; children: React.ReactNode; onPlain?: () => void }) {
  const host = useRef<HTMLDivElement>(null), stage = useRef<StageRef>(null), [tip, setTip] = useState<{ id: string; x: number; y: number; w: number; h: number; pin: boolean } | null>(null), at = useRef({ x: 0, y: 0 })
  useEffect(() => setTip(null), [fitKey])
  const show = useCallback((id: string | null, pin = false) => { const b = host.current!.getBoundingClientRect(); setTip(t => (t?.pin && !pin ? t : id ? { id, x: at.current.x - b.left, y: at.current.y - b.top, w: b.width, h: b.height, pin } : null)) }, []), hover = useCallback((id: string | null) => show(id), [show]), pick = useCallback((id: string) => show(id, true), [show])
  const drawn = useMemo(() => (tip ? lines.map(l => (l.id === tip.id ? { ...l, on: true, off: false } : l)) : lines), [lines, tip]), h = home ? d.nodes.get(home) : undefined, es = tip && edgesOf(tip.id)
  return (
    <div className="cm-fill" ref={host} onPointerMove={e => { at.current = { x: e.clientX, y: e.clientY } }}>
      <Stage ref={stage} w={d.w} h={d.h} fitKey={fitKey} label={label} home={h} most={1} pad={26} foot={<Legend script={legend} />} onEscape={() => { if (tip?.pin) { setTip(null); return true } if (getLoc().params.see || !onPlain) return false; onPlain(); return true }} over={es && es.length > 0 && <EdgeBox e={{ title: '', edges: es }} at={tip} onClose={tip.pin ? () => setTip(null) : undefined} />}>
        <Lines w={d.w} h={d.h} list={drawn} onHover={hover} onPick={pick} />
        {children}
      </Stage>
    </div>
  )
}

/** One system: its classes with their fields, all links drawn. Classes of other systems stand at the edges, on the side their numbers come from or go to. */
/** Whether the classes of other systems are drawn too: by itself only where the picture stays readable. */
function useOthers(system: System | null, wide: boolean): [boolean, (v: boolean) => void] {
  const [v, set] = useText('do'), usual = !!system && few(system, wide)
  return [v === '' ? usual : v === '1', x => set(x === usual ? '' : x ? '1' : '0', true)]
}
const few = (s: System, wide: boolean) => s.classes.length < (wide ? 9 : 6)
function Inside({ code, system, size, least, hits, picked, names, onFocus }: Part & { system: System; size: { w: number; h: number } }) {
  const [hover, setHover] = useState<string | null>(null), back = useCallback(() => setParams({ dsys: null }, true), []), [others] = useOthers(system, size.w > 2400)
  const plan = useMemo(() => {
    const own = new Set(system.classes), wide = new Set(own)
    const from = new Map<Class, Set<string>>(), to = new Map<Class, Set<string>>(), note = (m: typeof from, c: Class, s: System) => { const l = m.get(c); if (l) l.add(s.name); else m.set(c, new Set([s.name])) }
    for (const e of classEdges(code)) if (own.has(e.from) !== own.has(e.to)) { if (others) { wide.add(e.from); wide.add(e.to) } else { if (own.has(e.to) || e.both) note(from, own.has(e.to) ? e.to : e.from, own.has(e.to) ? e.from.system : e.to.system); if (own.has(e.from) || e.both) note(to, own.has(e.from) ? e.from : e.to, own.has(e.from) ? e.to.system : e.from.system) } }
    const edges = edgesAmong(code, wide, least).filter(e => (own.has(e.from) || own.has(e.to)) && (e.bond !== 'script' || (own.has(e.from) && own.has(e.to))))
    const net = new Map<Class, number>()
    for (const e of edges) for (const [x, s] of [[e.from, 1], [e.to, -1]] as const) if (!own.has(x)) net.set(x, (net.get(x) ?? 0) + (e.both ? 0 : s))
    const outs = new Map<string, Far>(), where = new Map<Class, string>()
    for (const [c, s] of [...net].sort((a, b) => a[0].i - b[0].i)) {
      const side = s >= 0 ? 'in' : 'out', id = `${side}:${c.system.id}`, o: Far = outs.get(id) ?? { id, w: 212, h: 31, system: c.system, rows: [] }, say = wrap(c.name, FONT.m, 190)
      o.rows.push({ c, say }); o.h += say.length * LINE + 4; outs.set(id, o); where.set(c, id)
    }
    const cards = new Map(system.classes.map(c => [c.id, full(c, (system.classes.length > 9 ? 5 : 7) + (size.h > 1150 ? 5 : 0), names, from.get(c), to.get(c))])), node = (c: Class) => where.get(c) ?? c.id
    // lines between the same two boxes become one
    const m = new Map<string, ClassEdge[]>()
    for (const e of edges) { const a = node(e.from), b = node(e.to), id = `${e.bond === 'script' ? 'script' : e.bond}|${a}|${b}`; const l = m.get(id); if (l) l.push(e); else m.set(id, [e]) }
    const list = [...m], boxes = [...cards.values(), ...outs.values()], links = list.map(([, [e]]) => ({ from: node(e.from), to: node(e.to) }))
    const d = roomy(size, tall => layered(boxes, links, { tall, wide: Math.max(size.w * 1.05, tall * 1.4), gapX: 58, gapY: 20 }))
    return { own, outs: [...outs.values()], cards, m, list, d, node }
  }, [code, system, least, others, size, names])
  const lines = useMemo(() => plan.d.wires.map(w => { const [id, es] = plan.list[w.i], hit = hover && (id.split('|')[1] === hover || id.split('|')[2] === hover); return line(es[0], w.pts, { id, w: es[0].bond === 'script' ? undefined : 1.3 + Math.min(2, es.length * 0.3), start: es[0].bond === 'part' ? 'diamond' : es.some(e => e.both) ? 'arrow' : 'none', ...(hover ? { on: !!hit, off: !hit } : {}) }) }), [plan, hover])
  const near = useMemo(() => { if (!hover) return null; const s = new Set([hover]); for (const id of plan.m.keys()) { const [, a, b] = id.split('|'); if (a === hover) s.add(b); if (b === hover) s.add(a) } return s }, [plan, hover])
  const look = (c: Class, id: string) => cx(near && !near.has(id) && 'far', c === picked && 'picked', hits && (hits.has(c) ? 'hit' : 'miss'))
  return (
    <Board d={plan.d} lines={lines} edgesOf={id => plan.m.get(id) ?? []} fitKey={`${system.id}${least}${others}`} label={`Classes of ${system.name}`} legend={!!least} onPlain={back}>
      {[...plan.cards.values()].map(c => { const p = plan.d.nodes.get(c.id)!; return <Card key={c.id} d={c} x={p.x} y={p.y} look={look(c.c, c.id)} onHover={setHover} onFocus={onFocus} /> })}
      {plan.outs.map(o => <Outside key={o.id} o={o} p={plan.d.nodes.get(o.id)!} faded={!!near && !near.has(o.id)} picked={picked} hits={hits} onHover={setHover} onFocus={onFocus} />)}
    </Board>
  )
}

/** A link as the neighbour would say it; "it" is the class in the middle. The second word is for links that are written down at the class in the middle. */
const SAYS: Record<Link['kind'], [string, string]> = { feeds: ['feeds it', 'gets from it'], reads: ['reads it', 'is read by it'], 'sums into': ['is summed into it', 'sums it up'], copies: ['copies it', 'is copied by it'], has: ['has it', 'is part of it'], 'part of': ['is part of it', 'has it'], 'refers to': ['refers to it', 'it refers to this'] }

/** One class in the middle, on the left what gives to it, on the right what takes from it. The neighbours say in words how; with two steps their own neighbours stand outside, collected by system. */
interface Near { id: string; w: number; h: number; c: Class; left: boolean; say: { kind: string; text: string[] }[] }
interface Far { id: string; w: number; h: number; system: System; rows: { c: Class; say: string[] }[] }
function Focus({ code, middle, steps, size, least, hits, picked, names, onFocus }: Part & { middle: Class; steps: number; size: { w: number; h: number } }) {
  const [hover, setHover] = useState<string | null>(null), back = useCallback(() => setParams({ dfoc: null, dsys: middle.system.id }, true), [middle])
  const plan = useMemo(() => {
    const first = around(code, middle, 1)
    if (least) for (const e of edgesAmong(code, new Set(code.classes), least).filter(e => e.bond === 'script' && (e.from === middle || e.to === middle)).sort((a, b) => b.fns.length - a.fns.length).slice(0, 10)) { first.add(e.from); first.add(e.to) }
    const own = edgesAmong(code, first, least).filter(e => e.from === middle || e.to === middle), other = (e: ClassEdge) => (e.from === middle ? e.to : e.from), net = new Map<Class, number>()
    for (const e of own) net.set(other(e), (net.get(other(e)) ?? 0) + (e.both ? 0 : (e.from === middle ? 1 : -1) * (e.bond === 'flow' ? 3 : 1)))
    const near = [...first].filter(c => c !== middle).map((c): Near => {
      const said = new Map<string, string[]>()
      for (const e of own.filter(e => other(e) === c)) {
        if (e.bond === 'script') said.set(e.from === c ? 'feeds it' : 'gets from it', [`${many(e.fns.length, 'function')} in the script`])
        for (const l of e.links) { const k = SAYS[l.link.kind][l.of === c ? 0 : 1]; said.set(k, [...(said.get(k) ?? []), ...(l.link.text ? wrap(l.link.text, FONT.s, 214) : [])]) }
      }
      const say = [...said].map(([kind, text]) => ({ kind, text }))
      return { id: c.id, w: 236, c, left: (net.get(c) ?? 0) < 0, say, h: 14 + LOW + wrap(c.name, FONT.b, 214).length * LINE + (say.length ? 4 : 0) + say.reduce((a, s) => a + LOW + 2 + s.text.length * LOW, 0) }
    })
    // layout edges run from left to right, whatever the way of the numbers: `turn` remembers it
    const links: { from: string; to: string; turn: boolean; edges: ClassEdge[] }[] = own.map(e => { const l = near.find(n => n.c === other(e))!.left; return { from: l ? other(e).id : middle.id, to: l ? middle.id : other(e).id, turn: (e.from === middle) === l, edges: [e] } }), far = new Map<string, Far>()
    if (steps > 1) for (const e of classEdges(code)) for (const [a, b] of [[e.from, e.to], [e.to, e.from]]) {
      const n = near.find(x => x.c === a)
      if (!n || first.has(b)) continue
      const id = `${n.left ? 'l' : 'r'}:${b.system.id}`, f: Far = far.get(id) ?? { id, w: 212, h: 31, system: b.system, rows: [] }
      if (!f.rows.some(r => r.c === b)) { const say = wrap(b.name, FONT.m, 190); f.rows.push({ c: b, say }); f.h += say.length * LINE + 4 }
      far.set(id, f)
      const from = n.left ? id : n.id, to = n.left ? n.id : id, l = links.find(x => x.from === from && x.to === to)
      if (l) l.edges.push(e); else links.push({ from, to, turn: (e.from === a) === n.left, edges: [e] })
    }
    const card = full(middle, 14, names), boxes = [card, ...near, ...far.values()], make = (tall: number) => layered(boxes, links, { tall, gapX: 64, gapY: 14 })
    return { card, near, far: [...far.values()], links, d: steps > 1 ? make(Infinity) : roomy(size, make) }
  }, [code, middle, steps, least, size, names])
  const lines = useMemo(() => plan.d.wires.map(w => { const l = plan.links[w.i], e = l.edges[0], own = l.from === middle.id || l.to === middle.id, hit = hover && (l.from === hover || l.to === hover), both = l.edges.some(x => x.both); return line(e, l.turn ? [...w.pts].reverse() : w.pts, { id: String(w.i), start: e.bond === 'part' ? 'diamond' : both ? 'arrow' : 'none', ...(own ? {} : { w: 1.1 }), ...(hover ? { on: !!hit, off: !hit } : {}) }) }), [plan, hover])
  const near = useMemo(() => { if (!hover || hover === middle.id) return null; const s = new Set([hover, middle.id]); for (const l of plan.links) { if (l.from === hover) s.add(l.to); if (l.to === hover) s.add(l.from) } return s }, [plan, hover, middle])
  return (
    <Board d={plan.d} lines={lines} edgesOf={id => plan.links[+id]?.edges ?? []} fitKey={`${middle.id}${steps}${least}`} label={`Links of ${middle.name}`} legend={!!least} home={middle.id} onPlain={back}>
      <Card d={plan.card} x={plan.d.nodes.get(middle.id)!.x} y={plan.d.nodes.get(middle.id)!.y} look="middle" onHover={setHover} onFocus={onFocus} />
      {plan.near.map(n => { const p = plan.d.nodes.get(n.id)!; return (
        <button type="button" key={n.id} className={cx('cm-near', `sc-${n.c.scope}`, near && !near.has(n.id) && 'far', n.c === picked && 'picked', hits && (hits.has(n.c) ? 'hit' : 'miss'))} style={{ transform: `translate(${p.x}px, ${p.y}px)`, width: n.w, height: n.h }} title={n.c.text} onPointerEnter={() => setHover(n.id)} onPointerLeave={() => setHover(null)} onClick={() => open(n.c)} onDoubleClick={() => onFocus(n.c)}>
          {wrap(n.c.name, FONT.b, 214).map((l, i) => <b key={i}>{l}</b>)}<small>{n.c.system.name}</small>{n.say.map((s, i) => <span key={i}><em>{s.kind}</em>{s.text.map((l, j) => <i key={j}>{l}</i>)}</span>)}
        </button>) })}
      {plan.far.map(o => <Outside key={o.id} o={o} p={plan.d.nodes.get(o.id)!} faded={!!near && !near.has(o.id)} picked={picked} hits={hits} onHover={setHover} onFocus={onFocus} />)}
      {plan.near.length === 0 && <p className="cm-none" style={{ left: 0, top: plan.card.h + 14, width: 420 }}>No links are written down for this class. View, “Links found in the script” shows which classes the functions connect it with.</p>}
    </Board>
  )
}
/** Classes of another system in one box. */
const Outside = ({ o, p, faded, picked, hits, onHover, onFocus }: { o: Far; p: { x: number; y: number }; faded: boolean; picked: Class | null; hits: Set<Class> | null; onHover: (id: string | null) => void; onFocus: (c: Class) => void }) => (
  <article className={cx('cm-out', faded && 'far')} style={{ transform: `translate(${p.x}px, ${p.y}px)`, width: o.w, height: o.h }} onPointerEnter={() => onHover(o.id)} onPointerLeave={() => onHover(null)}>
    <a href="#" title={`All links of ${o.system.name}`} onClick={e => { e.preventDefault(); setParams({ dsys: o.system.id, dfoc: null }, true) }}>{o.system.name}</a>
    <ul>{o.rows.map(({ c, say }) => <li key={c.id}><button type="button" className={cx(`sc-${c.scope}`, c === picked && 'picked', hits && (hits.has(c) ? 'hit' : 'miss'))} title={c.text} onClick={() => open(c)} onDoubleClick={() => onFocus(c)}>{say.map((l, i) => <i key={i}>{l}</i>)}</button></li>)}</ul>
  </article>
)
