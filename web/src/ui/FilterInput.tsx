import { CircleAlert, Filter } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { KeyInfo } from '../api/types'
import { isFilter, tryParse } from '../lib/expr'
import { EXAMPLES, type Option, suggest } from '../lib/suggest'
import type { World } from '../state/data'
import { namesOf } from '../state/filter'
import { cx, Pop } from './base'

interface Props { value: string; onCommit: (v: string) => void; keys: KeyInfo[]; world: World | undefined; error?: string; placeholder?: string }
/** A filter: plain words or conditions. It offers what fits at the caret. Enter filters with what stands there; a suggestion is taken with Tab, a click, or Enter after choosing it with the arrows. */
export function FilterInput({ value, onCommit, keys, world, error, placeholder = 'Filter: Paris, or owner = FRA' }: Props) {
  const [t, setT] = useState(value), [caret, setCaret] = useState(value.length), [open, setOpen] = useState(false), [at, setAt] = useState(-1)
  const dropped = useRef(false), box = useRef<HTMLDivElement>(null), input = useRef<HTMLInputElement>(null), list = useRef<HTMLDivElement>(null)
  useEffect(() => setT(value), [value])
  const s = useMemo(() => (open && world && t.trim() ? suggest(t, caret, keys, namesOf(world)) : null), [open, world, t, caret, keys]), help = open && !t.trim(), options = help ? EXAMPLES : s?.options ?? []
  useEffect(() => { list.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' }) }, [at])
  const commit = (v = t) => { if (v.trim() !== value) onCommit(v.trim()) }
  const take = (o: Option) => {
    const from = help ? 0 : s!.from, n = t.slice(0, from) + o.put + t.slice(help ? t.length : s!.to), c = from + o.put.length, whole = help || !/ $/.test(o.put)
    setT(n); setCaret(c); setAt(-1); setOpen(!whole)
    if (whole && (!isFilter(n) || !tryParse(n).error)) commit(n)
    requestAnimationFrame(() => { input.current?.focus(); input.current?.setSelectionRange(c, c) })
  }
  const key = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); if (!open) setOpen(true); else setAt(i => Math.min(options.length - 1, i + 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setAt(i => Math.max(-1, i - 1)) }
    else if (e.key === 'Enter') { e.preventDefault(); if (open && options[at]) take(options[at]); else { setOpen(false); commit() } }
    else if (e.key === 'Tab' && !e.shiftKey && open && !help && options.length) { e.preventDefault(); take(options[Math.max(0, at)]) }
    else if (e.key === 'Escape') { if (open) { e.stopPropagation(); setOpen(false) } else { dropped.current = true; setT(value); input.current?.blur() } }
  }
  const bad = t === value ? error : undefined, tab = !help && options.length > 0
  return (
    <div className={cx('keyin', bad && !open && 'bad')} ref={box}>
      <div className="wrap">
        <Filter size={14} aria-hidden />
        <input ref={input} value={t} aria-label="Filter" placeholder={placeholder} spellCheck={false} autoComplete="off" role="combobox" aria-expanded={open && options.length > 0} aria-invalid={!!bad}
          onChange={e => { setT(e.target.value); setCaret(e.target.selectionStart ?? 0); setOpen(true); setAt(-1) }} onSelect={e => setCaret((e.target as HTMLInputElement).selectionStart ?? 0)}
          onFocus={() => { if (!t.trim()) setOpen(true) }} onClick={() => { if (!t.trim()) setOpen(true) }} onBlur={() => { setOpen(false); if (!dropped.current) commit(); dropped.current = false }} onKeyDown={key} />
      </div>
      {bad && !open && <p className="err"><CircleAlert size={13} aria-hidden />{bad}</p>}
      {open && options.length > 0 && (
        <Pop anchor={box} onClose={() => setOpen(false)} width={Math.max(380, box.current?.offsetWidth ?? 0)} className="complete">
          <div role="listbox" ref={list}>
            {options.map((o, i) => (
              <button type="button" key={o.put} role="option" aria-selected={i === at} onPointerDown={e => e.preventDefault()} onClick={() => take(o)}>
                <b className={cx(!help && 'words')}>{o.label}</b><small>{o.group}</small>{(o.code || o.note) && <span>{o.code && <code>{o.code}</code>}{o.note}</span>}
              </button>
            ))}
          </div>
          <p className="keyopen"><small>{tab ? <><kbd>Tab</kbd> puts the first one in, <kbd>Enter</kbd> filters with what you typed</> : 'Click an example, or type a name'}</small></p>
        </Pop>
      )}
    </div>
  )
}
