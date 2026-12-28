import { ChevronRight, Copy } from 'lucide-react'
import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import { type BuildMap, type Code, type Key, readSel, selOf } from '../../lib/code'
import { exampleFor, layered, madeFor, scriptGraph } from '../../lib/codegraph'
import { flag, oneOf } from '../../lib/url'
import { setParams, useParam, useText } from '../../state/router'
import { toast } from '../../state/store'
import { Btn, copy, cx, Empty, SearchBox, Tick } from '../../ui/base'
import { FileChip, FnChip, type TabProps } from './chips'
import { Few, steps } from './extras/parts'
import { FONT, Lines, LOW, many, Pick, useFonts, wrap } from './maps/parts'
import { Stage } from './maps/Stage'
import { Bar, Gap, Menu, Tabs } from './ui'
import './maps.css'

type View = 'way' | 'scripts' | 'files' | 'names'
type Script = BuildMap['scripts'][number]
const viewC = oneOf<View>('way', 'scripts', 'files', 'names'), GROUPS = ['build', 'keys', 'generator', 'map and data', 'analysis', 'old']
const LOOK: Record<string, string> = { 'in use': 'ok', used: 'ok', broken: 'bad', stale: 'warn' }
const State = ({ s }: { s: string }) => <small className={cx('cm-state', LOOK[s])}>{s}</small>
const tidy = (p: string) => p.replace(/^MEIOUandTaxes1\//, '')
const isKey = (x: unknown): x is Key => !!x && typeof x === 'object' && 'code' in x

export default function BuildTab({ code, sel }: TabProps) {
  const [view, setView] = useParam('bv', viewC, 'way'), [id] = useText('bs'), [q, setQ] = useText('bq'), b = code.build, [all, setAll] = useParam('bx', flag, false), [old, setOld] = useParam('ba', flag, false)
  if (!b) return <div className="cm"><div className="center"><Empty title="Nothing about the build here">What the scripts of the build do is not written down for this version.</Empty></div></div>
  const goTo = (s: string) => setParams({ bv: 'scripts', bs: s, bq: null }, true)
  return (
    <div className="cm cm-build">
      <Bar label="How it is built">
        <Tabs label="Part of the build" value={view} onChange={v => { setQ(null); setView(v, true) }} options={[{ id: 'way', label: 'From src into the game' }, { id: 'scripts', label: 'Scripts', n: b.scripts.length }, { id: 'files', label: 'Made files', n: b.generated.length, title: 'Files that a script writes: do not change them by hand' }, { id: 'names', label: 'Made names', title: 'What the build makes from one key' }]} />
        <Gap />
        {(view === 'files' || view === 'scripts') && <SearchBox value={q} onChange={v => setQ(v)} placeholder={view === 'files' ? 'File or script' : 'Script, file or word'} />}
        {view === 'way' && <Btn small on={all} title="Shows of every step what it does" onClick={() => setAll(!all)}>Open all</Btn>}
        {view === 'scripts' && <Menu label="View" on={old}><div className="cm-opt"><Tick checked={old} onChange={v => setOld(v)}>Also old and broken scripts ({b.scripts.filter(s => s.state !== 'in use').length})</Tick></div></Menu>}
      </Bar>
      {view === 'way' ? <Way b={b} all={all} onScript={goTo} /> : view === 'scripts' ? <Scripts b={b} id={id} q={q} old={old} onScript={goTo} /> : view === 'files' ? <Files code={code} b={b} q={q} onScript={goTo} /> : <Names code={code} b={b} sel={sel} onScript={goTo} />}
    </div>
  )
}
const nameOf = (b: BuildMap, id?: string) => b.scripts.find(s => s.id === id)
const ScriptLink = ({ b, id, onScript }: { b: BuildMap; id?: string; onScript: (s: string) => void }) => { const s = nameOf(b, id); return s ? <button type="button" className="lnk script" title={s.text} onClick={() => onScript(s.id)}>{s.file.split('/').pop()}</button> : id ? <code>{id}</code> : null }

/** The steps of the build, one line each: what goes in, what comes out. A click tells what happens. */
function Way({ b, all, onScript }: { b: BuildMap; all: boolean; onScript: (s: string) => void }) {
  const [flips, setFlips] = useState<ReadonlySet<number>>(new Set()), flip = (n: number) => setFlips(s => { const x = new Set(s); if (!x.delete(n)) x.add(n); return x }), paths = (l?: string[]) => <span className="paths">{l?.map(p => <code key={p}>{tidy(p)}</code>)}</span>
  useEffect(() => setFlips(new Set()), [all])
  return (
    <div className="cm-scroll" onKeyDown={steps('[data-row]')}>
      <div className="cm-way"><header><span /><span>Step</span><span>Reads</span><span>Writes</span></header>
        <ol>{b.steps.map(s => { const open = flips.has(s.n) !== all; return <li key={s.n} data-row="" className={cx(open && 'open')}>
          <div className="row" onClick={e => { if (!(e.target as Element).closest('button')) flip(s.n) }}><span className="n">{s.n}</span><button type="button" aria-expanded={open} onClick={() => flip(s.n)}>{s.name}<ChevronRight size={13} aria-hidden /></button>{paths(s.reads)}{paths(s.writes)}</div>
          {open && <div className="more"><p>{s.text}</p>{s.script && <p><ScriptLink b={b} id={s.script} onScript={onScript} /></p>}</div>}
        </li> })}</ol></div>
    </div>
  )
}

function Scripts({ b, id, q, old, onScript }: { b: BuildMap; id: string; q: string; old: boolean; onScript: (s: string) => void }) {
  const w = useDeferredValue(q).toLowerCase().split(/\s+/).filter(Boolean), fits = (s: Script) => { const t = `${s.file} ${s.name} ${s.text} ${s.reads.join(' ')} ${s.writes.join(' ')} ${s.makes ?? ''}`.toLowerCase(); return w.every(x => t.includes(x)) }
  const cur = nameOf(b, id) ?? nameOf(b, 'keys_2_createeffects') ?? b.scripts[0], list = b.scripts.filter(s => (w.length ? fits(s) : old || s.state === 'in use' || s.state === 'used' || s === cur)), on = useRef<HTMLButtonElement>(null)
  const groups = [...new Set([...GROUPS, ...b.scripts.map(s => s.group)])].map(g => ({ g, l: list.filter(s => s.group === g) })).filter(x => x.l.length)
  useEffect(() => { on.current?.scrollIntoView({ block: 'nearest' }) }, [cur])
  return (
    <div className="cm-split">
      <aside className="cm-side"><div className="cm-list">
        {groups.map(({ g, l }) => <section key={g}><h3>{g[0].toUpperCase() + g.slice(1)}<small>{l.length}</small></h3><ul>{l.map(s => <li key={s.id}><button type="button" ref={s === cur ? on : undefined} className="cm-srow" aria-pressed={s === cur} title={tidy(s.file)} onClick={() => onScript(s.id)}><span>{s.name}</span>{s.state !== 'in use' && <State s={s.state} />}</button></li>)}</ul></section>)}
        {!groups.length && <p className="dimm">No script has these words.</p>}
      </div></aside>
      <div className="cm-main">
        <div className="cm-about"><h2>{cur.name} <State s={cur.state} /></h2><code>{tidy(cur.file)}</code><p>{cur.text}</p><dl>{cur.run && <div><dt>Run it</dt><dd>{cur.run}</dd></div>}{cur.makes && <div><dt>Makes</dt><dd>{cur.makes}</dd></div>}{cur.why && <div><dt>{cur.state === 'in use' ? 'Note' : `Why ${cur.state}`}</dt><dd>{cur.why}</dd></div>}</dl></div>
        <Graph b={b} s={cur} onScript={onScript} />
      </div>
    </div>
  )
}
function Graph({ b, s, onScript }: { b: BuildMap; s: Script; onScript: (s: string) => void }) {
  const fonts = useFonts(), plan = useMemo(() => {
    if (!fonts) return null
    const g = scriptGraph(b, s.id), W = 268, boxes = g.boxes.map(x => { const lines = wrap(tidy(x.label), FONT.c, W - 24); return { ...x, lines, w: W, h: 12 + lines.length * LOW } })
    return { g, boxes, d: layered(boxes, g.edges, { gapX: 66, gapY: 10 }) }
  }, [b, s, fonts])
  if (!plan) return null
  return (
    <div className="cm-fill"><Stage w={plan.d.w} h={plan.d.h} fitKey={s.id} label={`Files of ${s.name}`} most={1} least={0.75} pad={24} home={plan.d.nodes.get(`script:${s.id}`)} foot={<><span><i className="cm-boxkey s" />script</span><span><i className="cm-boxkey" />file</span><span>files go in on the left and come out on the right</span></>}>
      <Lines w={plan.d.w} h={plan.d.h} list={plan.d.wires.map(l => { const e = plan.g.edges[l.i], own = e.from === `script:${s.id}` || e.to === `script:${s.id}`; return { id: String(l.i), pts: l.pts, look: '', w: own ? 1.6 : 1.1, off: false, end: 'arrow' as const } })} />
      {plan.boxes.map(x => { const p = plan.d.nodes.get(x.id)!, st = { transform: `translate(${p.x}px, ${p.y}px)`, width: p.w, height: p.h }, in1 = x.lines.map((l, i) => <code key={i}>{l}</code>); return x.kind === 'script' ? <button type="button" key={x.id} className={cx('cm-file s', x.id === `script:${s.id}` && 'me')} style={st} title={nameOf(b, x.id.slice(7))?.text} onClick={() => onScript(x.id.slice(7))}>{in1}</button> : <div key={x.id} className="cm-file" style={st}>{in1}</div> })}
    </Stage></div>
  )
}

function Files({ code, b, q, onScript }: { code: Code; b: BuildMap; q: string; onScript: (s: string) => void }) {
  const w = useDeferredValue(q).toLowerCase().split(/\s+/).filter(Boolean), files = useMemo(() => new Map(code.files.map(f => [f.path, f])), [code]), l = b.generated.filter(g => { const t = `${g.file} ${g.by} ${g.from.join(' ')} ${g.edit ?? ''}`.toLowerCase(); return w.every(x => t.includes(x)) })
  return (
    <div className="cm-scroll"><p className="cm-hello left">A script writes these files. A change by hand is lost the next time it runs: change what stands under “Edit this”.</p>
      <table className="cm-table made"><thead><tr><th>File</th><th>Edit this</th><th>Made by</th><th>From</th></tr></thead><tbody>{l.map((g, i) => { const f = files.get(g.file); return <tr key={i}><td>{f ? <FileChip f={f} /> : <code>{tidy(g.file)}</code>}{f && l.some(o => o !== g && o.file.split('/').pop() === g.file.split('/').pop() && o.file !== g.file) && <small>{g.file.split('/').slice(0, -1).join('/')}</small>}{g.part && <small>{/\bonly\b/.test(g.part) ? g.part : `only ${g.part}`}</small>}</td><td>{g.edit}</td><td><ScriptLink b={b} id={g.by} onScript={onScript} /></td><td><Few list={g.from} n={3} render={p => <code key={p}>{tidy(p)}</code>} /></td></tr> })}</tbody></table>
      {!l.length && <p className="cm-hello">Nothing has these words.</p>}
    </div>
  )
}

/** Families of made names. With a key chosen they become the real names for this key. */
function Names({ code, b, sel, onScript }: { code: Code; b: BuildMap; sel: string; onScript: (s: string) => void }) {
  const [bk] = useText('bk'), s = readSel(code, sel), key = s?.t === 'key' ? s.key : code.key.get(bk) ?? code.key.get('SF_Wealth') ?? code.keys[0]
  const rows = useMemo(() => b.families.map(f => ({ f, made: madeFor(f.pattern, key) })), [b, key]), made = rows.filter(r => r.made.length), write = b.families.filter(f => !madeFor(f.pattern, key).length && f.example && exampleFor(f.example, key) !== f.example), rest = rows.filter(r => !r.made.length && !write.includes(r.f)).map(r => r.f)
  const put = (t: string) => { void copy(t); toast(`Copied: ${t}`) }, name = (t: string) => { const f = code.fn.get(t)?.[0]; return <span key={t} className="cm-made">{f ? <FnChip f={f} /> : <code>{t}</code>}<button type="button" aria-label={`Copy ${t}`} title="Copy" onClick={() => put(t)}><Copy size={12} /></button></span> }
  return (
    <div className="cm-scroll"><div className="cm-names">
      <header><h2>What the build makes from</h2><Pick code={code} value={key} want={isKey} placeholder="A key" onPick={k => setParams(sel.startsWith('k:') ? { bk: k.name, see: selOf(k) } : { bk: k.name }, true)} /><code>{key.name}</code><span className="dimm">variable <code>{key.code}</code>, line {key.line} of vars.txt{key.format && <>, format <code>{key.format}</code></>}</span></header>
      {write.length > 0 && <section><h3>What you write</h3><table className="cm-table"><tbody>{write.map(f => <tr key={f.pattern}><td>{name(exampleFor(f.example!, key))}</td><td>{f.text}</td></tr>)}</tbody></table></section>}
      <section><h3>Made for this key<small>{many(made.reduce((a, r) => a + r.made.length, 0), 'name')}</small></h3><table className="cm-table"><tbody>{made.map(({ f, made }) => <tr key={f.pattern}><td>{made.map(name)}</td><td>{f.text}</td></tr>)}</tbody></table></section>
      <section><h3>Other families<small>{rest.length}</small></h3><table className="cm-table"><thead><tr><th>Name</th><th>What it is</th><th>Example</th><th>Made by</th></tr></thead><tbody>{rest.map(f => <tr key={f.pattern}><td><code>{f.pattern}</code></td><td>{f.text}</td><td>{f.example && <code>{f.example}</code>}</td><td><ScriptLink b={b} id={f.by} onScript={onScript} /></td></tr>)}</tbody></table></section>
    </div></div>
  )
}
