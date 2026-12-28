import { ChevronDown, X } from 'lucide-react'
import { createContext, Fragment, type ReactNode, useContext, useEffect, useRef, useState } from 'react'
import type { Cost } from '../../lib/code'
import { HOW, ms } from '../../lib/codesearch'
import { cx, Pop, Seg } from '../../ui/base'
import { useNames } from './state'
import './ui.css'

export { ms }

/** The one bar of a tab. What stands behind <Gap /> goes to the right end. */
export const Bar = ({ children, label, className }: { children: ReactNode; label?: string; className?: string }) => <div className={cx('cu-bar', className)} role={label ? 'group' : undefined} aria-label={label}>{children}</div>
export const Gap = () => <span className="cu-gap" />

/** Arrow keys, Home and End go through the buttons of a group: it is one stop for the Tab key. */
export function arrows(e: React.KeyboardEvent<HTMLElement>) {
  const l = [...e.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled), a[href]')], at = l.indexOf(document.activeElement as HTMLElement), n = { ArrowRight: at + 1, ArrowDown: at + 1, ArrowLeft: at - 1, ArrowUp: at - 1, Home: 0, End: l.length - 1 }[e.key]
  if (n == null || at < 0 || !l.length) return
  e.preventDefault(); e.stopPropagation(); l[(n + l.length) % l.length].focus()
}
/** Tabs. n: how many things stand behind one. Arrow keys go from one to the next, Enter or the space bar opens it. */
export function Tabs<T extends string>({ value, onChange, options, label, className }: { value: T; onChange: (v: T, e: React.MouseEvent) => void; options: { id: T; label: ReactNode; n?: number | null; title?: string; off?: boolean; /** Chosen together with others. */ on?: boolean; /** Words in front of it, where another sort of tabs begins. */ before?: string }[]; label: string; className?: string }) {
  const on = options.some(o => o.id === value), host = useRef<HTMLDivElement>(null)
  // where the tabs are wider than the page, the chosen one is in sight
  useEffect(() => { const h = host.current, b = h?.querySelector<HTMLElement>('[aria-selected=true]'); if (h && b && h.scrollWidth > h.clientWidth) h.scrollLeft = b.offsetLeft - h.offsetLeft - (h.clientWidth - b.offsetWidth) / 2 }, [value])
  return <div ref={host} className={cx('tabs cu-tabs', className)} role="tablist" aria-label={label} onKeyDown={arrows}>{options.map((o, i) => <Fragment key={o.id}>{o.before && <small className="cu-before" aria-hidden>{o.before}</small>}<button type="button" role="tab" aria-selected={o.on ?? o.id === value} tabIndex={o.id === value || (!on && !i) ? 0 : -1} disabled={o.off} title={o.title} onClick={e => onChange(o.id, e)}>{o.label}{o.n != null && <i>{o.n.toLocaleString('en-US')}</i>}</button></Fragment>)}</div>
}

/** Plain words or the names of the script, the same switch everywhere. */
export function NamesSwitch() {
  const [names, set] = useNames()
  return <Seg small label="Names of keys" value={names ? 'n' : 'w'} onChange={v => set(v === 'n')} options={[{ id: 'w', label: 'Words', title: 'Keys by what they mean' }, { id: 'n', label: 'Keys', title: 'Keys by their names in the script' }]} />
}

const Close = createContext(() => {})
/** A button that opens a panel: "View", "Filters". on: something in it is not as usual. Choices stay open, a MenuItem closes it. */
export function Menu({ label, children, width = 300, title, on, icon, bare, align = 'end', className }: { label: string; children: ReactNode | ((close: () => void) => ReactNode); width?: number; title?: string; on?: boolean; icon?: ReactNode; /** Only the icon is shown. */ bare?: boolean; align?: 'start' | 'end'; className?: string }) {
  const [open, setOpen] = useState(false), ref = useRef<HTMLButtonElement>(null), close = () => { setOpen(false); ref.current?.focus() }
  return (
    <>
      <button type="button" ref={ref} className={cx('btn small cu-menu', on && 'on', bare && 'bare')} aria-haspopup="dialog" aria-expanded={open} aria-label={bare ? label : undefined} title={title ?? (bare ? label : undefined)} onClick={() => setOpen(o => !o)}>{icon}{!bare && label}{!bare && <ChevronDown size={13} aria-hidden />}</button>
      {open && <Pop anchor={ref} onClose={() => setOpen(false)} width={width} align={align} className={cx('cu-pop', className)}><Close.Provider value={close}><div role="dialog" aria-label={label}>{typeof children === 'function' ? children(close) : children}</div></Close.Provider></Pop>}
    </>
  )
}
/** A named row of a menu: the control stands at the right. below: it needs the whole width. */
export const MenuRow = ({ label, children, below, title }: { label: ReactNode; children: ReactNode; below?: boolean; title?: string }) => <div className={cx('cu-row', below && 'below')} title={title}><span>{label}</span><div>{children}</div></div>
export const MenuHead = ({ children }: { children: ReactNode }) => <h3 className="cu-head">{children}</h3>
/** One thing to do, or a question to ask. on: it is what is shown now. */
export function MenuItem({ children, onClick, title, icon, on, off, stay }: { children: ReactNode; onClick: () => void; title?: string; icon?: ReactNode; on?: boolean; off?: boolean; /** The menu stays open. */ stay?: boolean }) {
  const close = useContext(Close)
  return <button type="button" className={cx('cu-item', on && 'on')} disabled={off} title={title} onClick={() => { if (!stay) close(); onClick() }}>{icon}<span>{children}</span></button>
}

/** What has been chosen, each with a cross, and a way to forget everything. Nothing is drawn when nothing is chosen. */
export function Chosen({ list, onClear }: { list: { id: string; label: string; value?: ReactNode; title?: string; onRemove: () => void }[]; onClear?: () => void }) {
  if (!list.length) return null
  return <div className="cu-chosen" role="group" aria-label="Chosen filters">{list.map(c => <button type="button" key={c.id} title={`${c.title ? `${c.title}\n` : ''}Click to remove`} onClick={c.onRemove}><span>{c.label}{c.value != null && <>: <b>{c.value}</b></>}</span><X size={13} aria-hidden /></button>)}{onClear && <button type="button" className="lnk" onClick={onClear}>Clear</button>}</div>
}

/** "≈" stands before every time that was not measured. v: the time, so that "< 0.01 ms" and 0 stay as they are. */
export const about = (c: Cost | null | undefined, v = 1) => (c && c.how !== 'measured' && v >= 0.01 ? '≈ ' : '')
export const howSay = (c: Cost) => `${HOW[c.how].name.replace(/^./, x => x.toUpperCase())}: ${HOW[c.how].text.replace(/^./, x => x.toLowerCase())}`
/** The time of a function. own: without what it calls. each: says that the time is one run when it has no year. */
export function Time({ c, own, each = true }: { c: Cost | null | undefined; own?: boolean; each?: boolean }) {
  const v = c && (own ? c.own : c.total ?? c.own)
  if (!c || v == null) return null
  return <span className="cu-time" title={`${ms(v)} ${c.per === 'run' ? 'each time it runs' : 'in a game year'}\n${howSay(c)}`}>{about(c, v)}{ms(v)}{c.per === 'run' && each && <small> each</small>}</span>
}
