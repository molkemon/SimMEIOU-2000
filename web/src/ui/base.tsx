import { Check, ChevronDown, LoaderCircle, Minus, Search, X } from 'lucide-react'
import { type ButtonHTMLAttributes, type CSSProperties, type InputHTMLAttributes, type ReactNode, type Ref, type RefObject, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { lit, steady } from '../lib/format'
import { drop, toasts } from '../state/store'

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ')

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { kind?: 'plain' | 'primary' | 'ghost' | 'danger'; small?: boolean; icon?: ReactNode; on?: boolean }
export function Btn({ kind = 'plain', small, icon, on, className, children, ...p }: BtnProps & { ref?: Ref<HTMLButtonElement> }) {
  return <button type="button" className={cx('btn', kind, small && 'small', on && 'on', !children && 'square', className)} aria-pressed={on} {...p}>{icon}{children}</button>
}
/** Is something open that the single letter keys must not reach through? */
export const covered = () => !!document.querySelector('dialog[open], .pop')
/** A choice of a few. One stop for the Tab key, the arrow keys go through it. */
export function Seg<T extends string>({ value, onChange, options, label, small }: { value: T; onChange: (v: T) => void; options: { id: T; label: ReactNode; title?: string; disabled?: boolean }[]; label: string; small?: boolean }) {
  const key = (e: React.KeyboardEvent<HTMLDivElement>) => {
    const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key], l = options.filter(o => !o.disabled)
    if (!d || !l.length) return
    e.preventDefault(); e.stopPropagation()
    const n = l[(l.findIndex(o => o.id === value) + d + l.length) % l.length], host = e.currentTarget
    onChange(n.id); requestAnimationFrame(() => host.querySelector<HTMLElement>('[aria-checked=true]')?.focus())
  }
  const none = !options.some(o => o.id === value && !o.disabled)
  return (
    <div className={cx('seg', small && 'small')} role="radiogroup" aria-label={label} onKeyDown={key}>
      {options.map((o, i) => <button key={o.id} type="button" role="radio" aria-checked={o.id === value} tabIndex={o.id === value || (none && i === 0) ? 0 : -1} disabled={o.disabled} title={o.title} onClick={() => onChange(o.id)}>{o.label}</button>)}
    </div>
  )
}
export function Sel<T extends string>({ value, onChange, options, label, className }: { value: T; onChange: (v: T) => void; options: { id: T; label: string }[]; label: string; className?: string }) {
  return (
    <span className={cx('sel', className)}>
      <select aria-label={label} value={value} onChange={e => onChange(e.target.value as T)}>{options.map(o => <option key={o.id} value={o.id}>{o.label}</option>)}</select>
      <ChevronDown size={14} aria-hidden />
    </span>
  )
}
/** Exact number: commits on Enter or when left, arrow keys step, rubbish goes back to the last value. Enter leaves the field, so that the keys of the app work again. */
export function Num({ value, onChange, step = 1, min, max, label, className, width, disabled }: { value: number; onChange: (v: number) => void; step?: number; min?: number; max?: number; label: string; className?: string; width?: number; disabled?: boolean }) {
  const [t, setT] = useState<string | null>(null)
  const put = (v: number) => onChange(Math.min(max ?? Infinity, Math.max(min ?? -Infinity, Number(v.toFixed(6)))))
  const commit = () => { if (t != null) { const v = Number(t.replace(',', '.').replace('\u2212', '-')); if (t.trim() && Number.isFinite(v)) put(v) } setT(null) }
  return (
    <input className={cx('num', className)} style={width ? { width } : undefined} inputMode="decimal" aria-label={label} disabled={disabled} value={t ?? lit(value)} onFocus={e => e.target.select()}
      onChange={e => setT(e.target.value)} onBlur={commit}
      onKeyDown={e => {
        if (e.key === 'Enter') { commit(); (e.target as HTMLInputElement).blur() } else if (e.key === 'Escape') { setT(null); (e.target as HTMLInputElement).blur() }
        else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); setT(null); put(value + (e.key === 'ArrowUp' ? 1 : -1) * step * (e.shiftKey ? 10 : 1)) }
      }} />
  )
}
/** Slider with a mark at the default value. pos and inv map values to 0..1, so a knob may be logarithmic. */
export function Slider({ value, def, pos, inv, onChange, label, step, disabled }: { value: number; def: number; pos: (v: number) => number; inv: (t: number) => number; onChange: (v: number) => void; label: string; step: number; disabled?: boolean }) {
  const t = Math.min(1, Math.max(0, pos(value))), d = Math.min(1, Math.max(0, pos(def)))
  const round = (v: number) => { const s = Math.max(step, 1e-6), r = Math.round(v / s) * s; return Math.abs(pos(r) - d) < 0.006 ? def : Number(r.toFixed(6)) }
  return (
    <span className={cx('slider', value !== def && 'changed', disabled && 'off')} style={{ '--t': t, '--d': d, '--lo': Math.min(t, d), '--hi': Math.max(t, d) } as CSSProperties}>
      <input type="range" min={0} max={1000} value={Math.round(t * 1000)} disabled={disabled} aria-label={label} aria-valuetext={lit(value)} onChange={e => onChange(round(inv(+e.target.value / 1000)))} onDoubleClick={() => onChange(def)}
        onKeyDown={e => { const k = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[e.key]; if (k) { e.preventDefault(); onChange(Number((value + k * step * (e.shiftKey ? 10 : 1)).toFixed(6))) } }} />
    </span>
  )
}
/** Esc leaves the field, so that the keys of the app work again. */
export function SearchBox({ value, onChange, placeholder, inputRef, autoFocus, onKeyDown, ...p }: { value: string; onChange: (v: string) => void; inputRef?: RefObject<HTMLInputElement | null> } & Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange'>) {
  return (
    <label className="search">
      <Search size={15} aria-hidden />
      <input ref={inputRef} type="text" value={value} placeholder={placeholder} aria-label={placeholder} autoFocus={autoFocus} data-first={autoFocus || undefined} spellCheck={false} autoComplete="off" onChange={e => onChange(e.target.value)} onKeyDown={e => { onKeyDown?.(e); if (e.key === 'Escape' && !e.defaultPrevented) e.currentTarget.blur() }} {...p} />
      {value && <button type="button" aria-label="Clear" onClick={() => onChange('')}><X size={14} /></button>}
    </label>
  )
}
export const Kbd = ({ children }: { children: ReactNode }) => <kbd>{children}</kbd>
export const Badge = ({ children, kind, title, icon }: { children?: ReactNode; kind?: string; title?: string; icon?: ReactNode }) => <span className={cx('badge', kind)} title={title}>{icon}{children}</span>
export const Busy = ({ children }: { children?: ReactNode }) => <span className="busy" role="status"><LoaderCircle size={15} className="spin" aria-hidden />{children}</span>
export function Empty({ title, children, icon }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return <div className="empty">{icon}<b>{title}</b>{children && <div>{children}</div>}</div>
}
export function Tick({ checked, part, onChange, children, title }: { checked: boolean; /** Only some of what it stands for. */ part?: boolean; onChange: (v: boolean) => void; children?: ReactNode; title?: string }) {
  return <label className="tick" title={title}><input type="checkbox" checked={checked} aria-label={children ? undefined : title} aria-checked={part ? 'mixed' : checked} onChange={e => onChange(e.target.checked)} /><span className={cx('box', part && 'part')}>{part ? <Minus size={12} strokeWidth={3} aria-hidden /> : <Check size={12} strokeWidth={3} aria-hidden />}</span>{children && <span>{children}</span>}</label>
}
export const Bar = ({ value, busy }: { value: number; busy?: boolean }) => <span className={cx('bar', busy && 'live')} role="progressbar" aria-valuenow={Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100}><i style={{ transform: `scaleX(${Math.min(1, Math.max(0, value))})` }} /></span>

/** Closes on Escape and on a press outside. */
export function useDismiss(ref: RefObject<HTMLElement | null>, close: () => void, active = true, also?: RefObject<HTMLElement | null>) {
  const fn = useRef(close)
  fn.current = close
  useEffect(() => {
    if (!active) return
    const down = (e: PointerEvent) => { const t = e.target as Element; if (!ref.current?.contains(t) && !also?.current?.contains(t) && !t.closest?.('.pop')) fn.current() }
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); fn.current() } }
    addEventListener('pointerdown', down, true); addEventListener('keydown', key, true)
    return () => { removeEventListener('pointerdown', down, true); removeEventListener('keydown', key, true) }
  }, [active, ref, also])
}
/** Floating panel next to its anchor, moved to stay on the screen. */
export function Pop({ anchor, onClose, children, width, className, align = 'start' }: { anchor: RefObject<HTMLElement | null>; onClose: () => void; children: ReactNode; width?: number; className?: string; align?: 'start' | 'end' }) {
  const ref = useRef<HTMLDivElement>(null), [at, setAt] = useState<CSSProperties>({ visibility: 'hidden', left: 0, top: 0 })
  const host = anchor.current?.closest('dialog') ?? document.body
  useLayoutEffect(() => {
    const place = () => {
      const a = anchor.current?.getBoundingClientRect(), p = ref.current
      if (!a || !p) return
      const w = p.offsetWidth, h = p.scrollHeight, left = Math.max(8, Math.min(innerWidth - w - 8, align === 'end' ? a.right - w : a.left)), below = innerHeight - a.bottom - 12, above = a.top - 12
      setAt(below >= Math.min(h, 300) || below >= above ? { left, top: a.bottom + 5, maxHeight: below } : { left, bottom: innerHeight - a.top + 5, maxHeight: above })
    }
    place()
    const o = new ResizeObserver(place)
    if (ref.current) o.observe(ref.current)
    addEventListener('resize', place); addEventListener('scroll', place, true)
    return () => { o.disconnect(); removeEventListener('resize', place); removeEventListener('scroll', place, true) }
  }, [anchor, align])
  // the panel is measured while it is hidden, and a hidden field takes no focus: it gets it here, and the button gets it back
  const shown = at.visibility !== 'hidden'
  useEffect(() => { if (shown) ref.current?.querySelector<HTMLElement>('[data-first]')?.focus() }, [shown])
  useEffect(() => { const a = anchor.current; return () => { const on = document.activeElement; if (a instanceof HTMLButtonElement && (!on || on === document.body)) a.focus() } }, [anchor])
  useDismiss(ref, onClose, true, anchor)
  return createPortal(<div ref={ref} className={cx('pop', className)} style={{ ...at, width }}>{children}</div>, host)
}
/** A window. The cross stands at its top right, always at the same place. bare: a window that is only a field and a list. */
export function Modal({ onClose, children, label, className, bare }: { onClose: () => void; children: ReactNode; label: string; className?: string; bare?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  useLayoutEffect(() => { const d = ref.current!, from = document.activeElement as HTMLElement | null; if (!d.open) d.showModal(); d.querySelector<HTMLElement>('[data-first]')?.focus(); return () => { d.close(); if (from?.isConnected) from.focus?.() } }, [])
  return createPortal(
    <dialog ref={ref} className={cx('modal', className)} aria-label={label} onCancel={e => { e.preventDefault(); onClose() }} onPointerDown={e => { if (e.target === ref.current) onClose() }}>
      {!bare && <Btn kind="ghost" className="modalx" aria-label="Close" title="Close (Esc)" icon={<X size={16} />} onClick={onClose} />}{children}
    </dialog>, document.body)
}
export function Toasts() {
  const l = toasts.use(s => s.list)
  return <div className="toasts" role="status">{l.map(t => <div key={t.id} className={cx('toast', t.kind)}><span>{t.text}</span>{t.actions.map(a => <Btn small key={a.label} onClick={() => { drop(t.id); a.run() }}>{a.label}</Btn>)}<button type="button" aria-label="Dismiss" onClick={() => drop(t.id)}><X size={14} /></button></div>)}</div>
}
export function Spark({ values, w = 84, h = 22, color = 'currentColor', step }: { values: number[]; w?: number; h?: number; color?: string; step?: boolean }) {
  const v = values.filter(Number.isFinite)
  if (v.length < 2) return <svg width={w} height={h} aria-hidden />
  const [lo, hi] = steady(Math.min(...v), Math.max(...v)), r = hi - lo || 1, X = (i: number) => 2 + (i / (v.length - 1)) * (w - 6), Y = (x: number) => h - 3 - ((x - lo) / r) * (h - 6)
  const d = v.map((x, i) => (i ? (step ? `H${X(i).toFixed(1)}V${Y(x).toFixed(1)}` : `L${X(i).toFixed(1)} ${Y(x).toFixed(1)}`) : `M${X(0)} ${Y(x).toFixed(1)}`)).join('')
  return <svg width={w} height={h} className="spark" aria-hidden><path d={d} fill="none" stroke={color} strokeWidth={1.5} strokeLinejoin="round" /><circle cx={X(v.length - 1)} cy={Y(v[v.length - 1])} r={2.2} fill={color} /></svg>
}
export async function copy(text: string) {
  try { await navigator.clipboard.writeText(text) } catch {
    const t = document.createElement('textarea')
    t.value = text; t.style.position = 'fixed'; document.body.append(t); t.select(); document.execCommand('copy'); t.remove()
  }
}
export function download(name: string, data: Blob | string, type = 'text/csv') {
  const u = URL.createObjectURL(typeof data === 'string' ? new Blob([data], { type }) : data), a = document.createElement('a')
  a.href = u; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(u), 5000)
}
/** Size of an element, for charts and virtual lists. Works for elements that appear later. */
export function useSize<T extends HTMLElement>(): [(el: T | null) => void, { w: number; h: number }] {
  const [s, set] = useState({ w: 0, h: 0 }), obs = useRef<ResizeObserver | null>(null)
  const ref = useCallback((el: T | null) => {
    obs.current?.disconnect(); obs.current = null
    if (!el) return
    const m = () => set(p => (p.w === el.clientWidth && p.h === el.clientHeight ? p : { w: el.clientWidth, h: el.clientHeight }))
    obs.current = new ResizeObserver(m); obs.current.observe(el); m()
  }, [])
  return [ref, s]
}
