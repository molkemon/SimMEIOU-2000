import { CircleAlert, FunctionSquare } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { KeyInfo } from '../api/types'
import { FUNCTIONS, tryParse } from '../lib/expr'
import { cx, Pop } from './base'
import { openKey } from './KeyNote'

/** Helpers of a function and keys that nothing reads or writes: nobody looks for them by their words. */
const DULL = /\bhelper\b|\bscratch\b|\bnothing (touches|reads|writes|sets|uses)\b|\bread nowhere\b|\bnot used\b|\bunused\b/i
export function rankKeys(keys: KeyInfo[], q: string, limit = 60): KeyInfo[] {
  const words = q.toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return keys.slice(0, limit)
  const hit: [number, KeyInfo][] = []
  for (const k of keys) {
    const n = k.key.toLowerCase(), all = `${n} ${k.label ?? ''} ${k.description ?? ''} ${k.group}`.toLowerCase()
    let s = 0
    for (const w of words) {
      const i = n.indexOf(w)
      if (n === w) s += 100; else if (i === 0) s += 40; else if (i > 0) s += n[i - 1] === '_' ? 25 : 12; else if (` ${k.label?.toLowerCase() ?? ''}`.includes(` ${w}`)) s += k.label!.toLowerCase().startsWith(w) || k.label!.toLowerCase().endsWith(w) ? 24 : 18; else if (all.includes(w)) s += 3; else { s = -1; break }
    }
    if (s > 0) hit.push([s - n.length / 20 - (n !== words[0] && DULL.test(`${k.label ?? ''} ${k.description ?? ''}`) ? 60 : 0), k])
  }
  return hit.sort((a, b) => b[0] - a[0]).slice(0, limit).map(x => x[1])
}

interface Props { value: string; onCommit: (v: string) => void; keys: KeyInfo[]; error?: string; placeholder?: string; label: string; autoFocus?: boolean }
/** A key or a formula, with completion of the word at the caret. Commits on Enter, on a choice and when left. */
export function KeyInput({ value, onCommit, keys, error, placeholder = 'Key or formula', label, autoFocus }: Props) {
  const [t, setT] = useState(value), [open, setOpen] = useState(false), [at, setAt] = useState(0), [caret, setCaret] = useState(value.length)
  const /** Left with Esc: what was typed does not count. */ dropped = useRef(false), box = useRef<HTMLDivElement>(null), input = useRef<HTMLInputElement>(null), list = useRef<HTMLDivElement>(null)
  useEffect(() => setT(value), [value])
  const word = useMemo(() => {
    // several plain words look for a key by its meaning: peasant income
    if (/^[A-Za-z]+( +[A-Za-z]+)+ *$/.test(t) && rankKeys(keys, t, 1).length) return { from: 0, to: t.length, text: t.trim() }
    const l = t.slice(0, caret).match(/[A-Za-z_]\w*$/)?.[0] ?? '', r = t.slice(caret).match(/^\w*/)?.[0] ?? ''
    return { from: caret - l.length, to: caret + r.length, text: l }
  }, [t, caret, keys])
  const options = useMemo(() => {
    if (!open) return []
    const fn = word.text ? Object.keys(FUNCTIONS).filter(f => f.startsWith(word.text.toLowerCase())).slice(0, 3).map(f => ({ key: `${f}(`, group: 'Function', scopes: [], description: FUNCTIONS[f] }) as KeyInfo) : []
    return [...rankKeys(keys, word.text, 50), ...fn]
  }, [open, keys, word.text])
  useEffect(() => { list.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' }) }, [at])
  const own = t.trim() ? tryParse(t).error : undefined, bad = own ?? (t === value ? error : undefined)
  const commit = (v = t) => { setOpen(false); if (v.trim() !== value && (!v.trim() || !tryParse(v).error)) onCommit(v.trim()) }
  const take = (k: string) => {
    const n = t.slice(0, word.from) + k + t.slice(word.to), c = word.from + k.length
    setT(n); setCaret(c); setAt(0)
    if (!k.endsWith('(')) { setOpen(false); if (n.trim() === k) commit(n) }
    requestAnimationFrame(() => { input.current?.focus(); input.current?.setSelectionRange(c, c) })
  }
  const key = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); if (!open) setOpen(true); else setAt(i => Math.min(options.length - 1, i + 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setAt(i => Math.max(0, i - 1)) }
    else if (e.key === 'Enter') {
      e.preventDefault()
      if (open && word.text && options[at] && !keys.some(k => k.key === word.text)) take(options[at].key); else { commit(); input.current?.blur() }
    } else if (e.key === 'Tab' && open && word.text && options[at]) { e.preventDefault(); take(options[at].key) }
    else if (e.key === 'Escape') { if (open && options.length) { e.stopPropagation(); setOpen(false) } else { dropped.current = true; setT(value); setOpen(false); input.current?.blur() } }
  }
  return (
    <div className={cx('keyin', bad && !open && 'bad')} ref={box}>
      <div className="wrap">
        <FunctionSquare size={15} aria-hidden />
        <input ref={input} value={t} autoFocus={autoFocus} aria-label={label} placeholder={placeholder} spellCheck={false} autoComplete="off" role="combobox" aria-expanded={open} aria-invalid={!!bad}
          onChange={e => { setT(e.target.value); setCaret(e.target.selectionStart ?? 0); setOpen(true); setAt(0) }} onSelect={e => setCaret((e.target as HTMLInputElement).selectionStart ?? 0)}
          onFocus={e => { if (!/\W/.test(value)) e.target.select() }} onBlur={() => { if (!open && !dropped.current) commit(); dropped.current = false }} onKeyDown={key} />
      </div>
      {bad && !open && <p className="err"><CircleAlert size={13} aria-hidden />{bad}</p>}
      {open && options.length > 0 && (
        <Pop anchor={box} onClose={() => commit()} width={Math.max(380, box.current?.offsetWidth ?? 0)} className="complete">
          <div role="listbox" ref={list}>
            {options.map((k, i) => (
              <button type="button" key={k.key} role="option" aria-selected={i === at} onPointerMove={() => setAt(i)} onPointerDown={e => e.preventDefault()} onClick={() => take(k.key)}>
                {k.label ? <><b className="words">{k.label}</b><small>{k.group}</small><span><code>{k.key}</code>{k.description}</span></> : <><b>{k.key}</b><small>{k.group}</small>{k.description && <span>{k.description}</span>}</>}
              </button>
            ))}
          </div>
          {options[at]?.label && <p className="keyopen"><button type="button" className="lnk" onPointerDown={e => e.preventDefault()} onClick={() => { setOpen(false); openKey(options[at].key) }}>Open “{options[at].label}” in Code</button><small>who writes it, who reads it</small></p>}
        </Pop>
      )}
    </div>
  )
}
