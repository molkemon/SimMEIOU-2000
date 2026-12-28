import { ChevronsLeft, ChevronsRight, Copy, ExternalLink, X } from 'lucide-react'
import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import { type Code, type File, type Fn, type Key, readSel, type Sel } from '../../lib/code'
import { fnScope, linked, yearWords } from '../../lib/codesearch'
import { mistakes } from '../../lib/codesay'
import { link, setParams, useText } from '../../state/router'
import { toast } from '../../state/store'
import { Btn, copy, cx, Empty, useSize } from '../../ui/base'
import { kindName } from './Cards'
import { FileChip, FnChip, KeyChip, SystemChip, type TabProps, to } from './chips'
import { ClassPanel } from './ClassPanel'
import { FnPanel } from './FnPanel'
import { KeyPanel } from './KeyPanel'
import { FilePanel, SystemPanel } from './PlacePanel'
import { FUNCTION, panel } from './state'
import { Tabs } from './ui'
import './detail.css'

export interface PanelProps extends TabProps { /** Inner width in pixels. */ width: number; wide: boolean }
const copied = (s: string) => void copy(s).then(() => toast(`${s} copied`, 'ok'))
export const CopyBtn = ({ text, title = 'Copy the name' }: { text: string; title?: string }) => <button type="button" className="cd-cp" title={title} aria-label={title} onClick={() => copied(text)}><Copy size={14} aria-hidden /></button>
/** The name in the script, ready to be copied. */
export const Name = ({ name }: { name: string }) => <span className="cd-name"><code>{name}</code><CopyBtn text={name} /></span>
/** A text of the guide in which the names of keys and functions are links. */
export const Say = ({ code, s }: { code: Code; s: string }) => <>{linked(code, s).map((p, i) => (typeof p === 'string' ? p : p.name ? 'kind' in p.x ? <FnChip key={i} f={p.x} /> : <KeyChip key={i} k={p.x} named /> : <a key={i} className="chip-k" {...to(p.x)}>{p.text}</a>))}</>
/** A part of the panel with its heading. */
export const Part = ({ title, note, children, className }: { title: ReactNode; note?: ReactNode; children: ReactNode; className?: string }) => <section className={cx('cd-part', className)}><h3>{title}{note != null && note !== '' && <small>{note}</small>}</h3>{children}</section>
/** The parts of a panel: one at a time behind tabs, or all below each other when the panel fills the page. half: two of these stand side by side there. */
export function Parts({ list, wide }: { list: { id: string; label: string; n?: number; title?: string; half?: boolean; body: () => ReactNode }[]; wide: boolean }) {
  const [at, setAt] = useText('xi'), one = list.find(x => x.id === at) ?? list[0]
  if (!one) return null
  if (!wide) return <><Tabs className="cd-tabs" label="Parts" value={one.id} onChange={v => setAt(v === list[0].id ? null : v)} options={list} /><div className="cd-one" role="tabpanel">{one.body()}</div></>
  return <div className="cd-all">{list.map(x => <Part key={x.id} title={x.label} note={x.n?.toLocaleString('en-US')} className={cx(x.half && 'half')}>{x.body()}</Part>)}</div>
}
/** What the Doctor found here, one sentence each. Harmless leftovers are not told. */
export function Mistakes({ code, x }: { code: Code; x: Fn | File }) {
  const l = useMemo(() => mistakes(code, x), [code, x]), [all, setAll] = useState(false)
  if (!l.length) return null
  return <div className="cd-check"><b>{l.some(m => m.sure) ? 'A mistake in the script' : 'Probably a mistake'}</b><ul>{(all ? l : l.slice(0, 4)).map(m => <li key={m.id}>{m.say.map((p, i) => (typeof p === 'string' ? p : 'f' in p ? <FnChip key={i} f={p.f} /> : <code key={i}>{p.n}</code>))} <a className="lnk" href={link('code', '', { tab: 'doctor', dg: m.group })}>What to do</a></li>)}</ul>{l.length > 4 && <button type="button" className="lnk more" onClick={() => setAll(a => !a)}>{all ? 'Show fewer' : `${l.length - 4} more`}</button>}</div>
}
/** File and line: opens the script, copies the place, or shows it on GitHub. */
export function Spot({ code, f, onLine }: { code: Code; f: Fn; onLine?: () => void }) {
  const at = `${f.file.path}:${f.line}`
  return <span className="cd-spot"><FileChip f={f.file} />:{onLine ? <button type="button" className="lnk" title="Show the script" onClick={onLine}>{f.line}</button> : f.line}<CopyBtn text={at} title="Copy path:line" />{code.blob && <a href={`${code.blob}${f.file.path.split('/').map(encodeURIComponent).join('/')}#L${f.line}`} target="_blank" rel="noreferrer" className="cd-cp" title="Show it on GitHub" aria-label="Show it on GitHub"><ExternalLink size={14} aria-hidden /></a>}</span>
}
/** Other pages that show the same thing. */
export const Elsewhere = ({ x, when, children }: { x: Fn | Key; when: string; children?: ReactNode }) => { const s = 'kind' in x ? `f:${x.kind}:${x.name}` : `k:${x.name}`; return <p className="cd-else">{children}<button type="button" className="lnk" title="What it is connected with, as a picture" onClick={() => setParams({ tab: 'map', mv: 'n', see: s }, true)}>Neighbours</button><button type="button" className="lnk" title="In the course of a game year" onClick={() => setParams({ tab: 'year', see: s }, true)}>{when}</button></p> }

const SCOPE: Record<string, string> = { country: 'country scope', province: 'province scope', both: 'country and province scope', any: 'in the scope of its caller' }
function headOf(s: Sel, code: Code): { line: ReactNode; title: string; code?: string; more?: ReactNode } {
  if (s.t === 'key') return { line: <>Key in {s.key.cls ? <SystemChip s={s.key.cls.system} /> : 'no part of the mod yet'}</>, title: s.key.label || s.key.name, code: s.key.label ? s.key.name : undefined, more: s.key.field?.unit }
  if (s.t === 'fn') { const f = s.fn, t = f.title || (f.text ? '' : yearWords(code).get(f)?.name); return { line: <><span title={FUNCTION}>{kindName(f.kind)}</span> in <SystemChip s={f.system} />, {SCOPE[fnScope(f.scopes)]}</>, title: t || f.name, code: t ? f.name : undefined } }
  if (s.t === 'class') return { line: <>Class in <SystemChip s={s.cls.system} />{s.cls.count && `, ${s.cls.count.replace(/^[A-Z](?=[a-z])/, c => c.toLowerCase())}`}</>, title: s.cls.name }
  if (s.t === 'system') return { line: 'Part of the mod', title: s.system.name }
  return { line: <>File in <SystemChip s={s.file.system} /></>, title: s.file.path.split('/').pop()!, code: s.file.path }
}
/** The panel at the side: whatever `sel` names. */
export default function Detail(p: TabProps) {
  const { code, sel } = p, s = useMemo(() => readSel(code, sel), [code, sel]), [wideP, setWide] = useText('xw'), wide = !!wideP, own = panel.use(x => x.width), body = useRef<HTMLDivElement | null>(null), [size, { w }] = useSize<HTMLDivElement>(), box = useRef<HTMLElement>(null)
  useEffect(() => { body.current?.scrollTo(0, 0) }, [sel])
  const drag = (e: React.PointerEvent) => {
    const right = box.current!.getBoundingClientRect().right, move = (m: PointerEvent) => panel.set({ width: Math.round(Math.max(420, Math.min(innerWidth - 420, right - m.clientX))) }), up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); document.body.style.cursor = '' }
    e.preventDefault(); document.body.style.cursor = 'col-resize'; addEventListener('pointermove', move); addEventListener('pointerup', up)
  }
  const head = s ? headOf(s, code) : null, mono = !!s && (s.t === 'fn' || s.t === 'key') && head!.title === (s.t === 'fn' ? s.fn.name : s.key.name), props = { ...p, width: w || 560, wide }, ref = useMemo(() => (el: HTMLDivElement | null) => { body.current = el; size(el) }, [size])
  return (
    <aside className={cx('cd', wide && 'wide')} ref={box} style={wide || !own ? undefined : { width: own }} aria-label={head?.title ?? 'Details'}>
      {!wide && <div className="cd-grip" role="separator" aria-orientation="vertical" aria-label="Width of the panel" tabIndex={0} title="Drag to change the width, double click for the usual one" onPointerDown={drag} onDoubleClick={() => panel.set({ width: 0 })} onKeyDown={e => { const d = e.key === 'ArrowLeft' ? 40 : e.key === 'ArrowRight' ? -40 : 0; if (d) { e.preventDefault(); panel.set({ width: Math.max(420, Math.min(innerWidth - 420, box.current!.offsetWidth + d)) }) } }} />}
      <header>
        {head && <div><small>{head.line}</small><p className="cd-title"><span role="heading" aria-level={2} className={cx(mono && 'mono')}>{head.title}</span>{mono && <CopyBtn text={head.title} />}{head.code && <Name name={head.code} />}{head.more && <small>{head.more}</small>}</p></div>}<span className="gap" />
        <Btn small kind="ghost" aria-label={wide ? 'Back to the side' : 'Use the whole page'} title={wide ? 'Back to the side (Esc)' : 'Use the whole page'} icon={wide ? <ChevronsRight size={16} /> : <ChevronsLeft size={16} />} onClick={() => setWide(wide ? null : '1', true)} />
        <Btn small kind="ghost" aria-label="Close" title={wide ? 'Close' : 'Close (Esc)'} icon={<X size={16} />} onClick={() => setParams({ see: null, xw: null }, true)} />
      </header>
      <div className="cd-body" ref={ref}>
        {!s ? <Empty title="Not in this version">Nothing here is called {sel.replace(/^\w:([a-z_]+:)?/, '')}. It may exist in another version, or under another name.</Empty>
          : s.t === 'key' ? <KeyPanel key={sel} k={s.key} {...props} /> : s.t === 'fn' ? <FnPanel key={sel} f={s.fn} {...props} /> : s.t === 'class' ? <ClassPanel key={sel} c={s.cls} {...props} /> : s.t === 'system' ? <SystemPanel key={sel} s={s.system} {...props} /> : <FilePanel key={sel} f={s.file} {...props} />}
      </div>
    </aside>
  )
}
