import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { type Code, isWrite, KINDS, readSel, type Sel } from '../../lib/code'
import { fnScope, HOW, keyScope, madeSay, ms, plain, SCOPE_NAMES, yearWords } from '../../lib/codesearch'
import { about } from './ui'

const some = (l: string[], n = 3) => (l.length ? l.slice(0, n).join(', ') + (l.length > n ? ` and ${(l.length - n).toLocaleString('en-US')} more` : '') : 'nobody')
export const kindName = (k: string) => KINDS[k] ?? k.replace(/^./, c => c.toUpperCase()).replace(/_/g, ' ')
/** 3 effects, 1 trigger, 12 government names. */
export const kindMany = (k: string) => { const s = kindName(k).toLowerCase(); return /s$/.test(s) ? s : /[^aeo]y$/.test(s) ? s.replace(/y$/, 'ies') : `${s}s` }
export const kindCount = (n: number, k: string) => { const s = kindName(k).toLowerCase(); return `${n.toLocaleString('en-US')} ${n === 1 ? s.replace(/([^s])s$/, '$1') : kindMany(k)}` }
export const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`

function facts(s: Sel, code: Code): { title: string; code?: string; text: string; rows: [string, string][] } {
  if (s.t === 'key') {
    const k = s.key, by = (w: boolean) => [...new Set(k.touches.filter(t => isWrite(t.op) === w).map(t => t.fn.name))]
    return { title: k.label || k.name, code: k.name, text: plain(code, k.text), rows: [['Scope', SCOPE_NAMES[keyScope(k)] ?? ''], ['Unit', k.field?.unit ?? ''], ['Written by', some(by(true))], ['Read by', some(by(false))]] }
  }
  if (s.t === 'fn') { const f = s.fn, y = f.text ? undefined : yearWords(code).get(f), title = f.title || y?.name; return { title: title || f.name, code: title ? f.name : undefined, text: f.text || y?.text || '', rows: [['Kind', kindName(f.kind)], ['Scope', SCOPE_NAMES[fnScope(f.scopes)]], ['Called by', f.callers.length ? some([...new Set(f.callers.map(c => c.from.name))]) : ''], ['Time', f.cost ? `${about(f.cost)}${ms(f.cost.total ?? f.cost.own)} ${f.cost.per === 'run' ? 'each time' : 'a year'}, ${HOW[f.cost.how].name}` : '']] } }
  if (s.t === 'class') { const c = s.cls; return { title: c.name, text: plain(code, c.text), rows: [['Scope', SCOPE_NAMES[c.scope]], ['How many', c.count ?? ''], ['Holds', `${count(c.fields.length, 'field')}, ${count(c.keys.length, 'key')}`]] } }
  if (s.t === 'system') { const y = s.system; return { title: y.name, text: y.text, rows: [['Holds', `${count(y.classes.length, 'class', 'classes')}, ${count(y.fns.length, 'function')}, ${count(y.files.length, 'file')}`]] } }
  const f = s.file
  return { title: f.path.split('/').pop()!, code: f.path, text: [f.text, f.generated && madeSay(f.generated, code)].filter(Boolean).join(' '), rows: [['Part of', f.system.name], ['Holds', f.fns.length ? count(f.fns.length, 'definition') : '']] }
}
/** A small card for whatever carries data-sel, after the pointer has rested on it. One for the whole page. */
export function Cards({ code }: { code: Code }) {
  const [on, setOn] = useState<{ sel: Sel; box: DOMRect } | null>(null), ref = useRef<HTMLDivElement>(null), [at, setAt] = useState<React.CSSProperties>({ visibility: 'hidden' })
  useEffect(() => {
    let timer = 0, cur: Element | null = null, shown = false
    const hide = () => { clearTimeout(timer); cur = null; if (shown) { shown = false; setOn(null) } }
    const over = (e: PointerEvent) => {
      if (e.pointerType === 'touch') return
      const el = (e.target as Element).closest?.('[data-sel]') ?? null
      if (el === cur) return
      const fast = shown
      hide()
      if (!el || e.buttons) return
      cur = el
      timer = window.setTimeout(() => {
        const s = readSel(code, el.getAttribute('data-sel')!), boxes = [...el.getClientRects()], box = boxes.find(b => e.clientY >= b.top && e.clientY <= b.bottom && e.clientX >= b.left - 2 && e.clientX <= b.right + 2) ?? boxes[0]
        if (s && box && el.isConnected) { shown = true; setAt({ visibility: 'hidden' }); setOn({ sel: s, box }) }
      }, fast ? 90 : 380)
    }
    const scrolled = (e: Event) => { if (cur && (e.target as Node).contains(cur)) hide() }
    document.addEventListener('pointerover', over); document.addEventListener('pointerdown', hide, true); document.addEventListener('scroll', scrolled, true); document.addEventListener('keydown', hide, true); addEventListener('popstate', hide)
    return () => { hide(); document.removeEventListener('pointerover', over); document.removeEventListener('pointerdown', hide, true); document.removeEventListener('scroll', scrolled, true); document.removeEventListener('keydown', hide, true); removeEventListener('popstate', hide) }
  }, [code])
  useLayoutEffect(() => {
    if (!on || !ref.current) return
    const { offsetWidth: w, offsetHeight: h } = ref.current, b = on.box
    setAt({ left: Math.max(8, Math.min(innerWidth - w - 8, b.left)), top: b.bottom + 6 + h < innerHeight ? b.bottom + 6 : Math.max(8, b.top - h - 6) })
  }, [on])
  if (!on) return null
  const f = facts(on.sel, code)
  return createPortal(<div ref={ref} className="ccard" role="tooltip" style={at}><b>{f.title}</b>{f.code && <code>{f.code}</code>}{f.text && <p>{f.text}</p>}<dl>{f.rows.filter(r => r[1]).map(([a, b]) => <div key={a} style={{ display: 'contents' }}><dt>{a}</dt><dd>{b}</dd></div>)}</dl></div>, document.body)
}
