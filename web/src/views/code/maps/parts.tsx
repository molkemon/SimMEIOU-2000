import { memo, useDeferredValue, useEffect, useId, useMemo, useRef, useState } from 'react'
import type { Class, Code, Cost, Field, Fn, Key } from '../../../lib/code'
import { KINDS, SCOPES } from '../../../lib/code'
import { find, type Pt, smooth, type Thing } from '../../../lib/codegraph'
import { cx, Pop, SearchBox } from '../../../ui/base'
import { about, ms } from '../ui'

// ---- text that has to be measured before it is laid out
export const FONT = { s: "400 12.5px 'IBM Plex Sans Condensed'", m: "400 13.5px 'IBM Plex Sans Condensed'", b: "600 13.5px 'IBM Plex Sans Condensed'", h: "600 15px 'IBM Plex Sans Condensed'", c: "400 12.5px 'IBM Plex Mono'" }
/** Height of a line in small text and script, and in normal text. Boxes whose size is worked out before they are drawn count with it. */
export const LOW = 16, LINE = 18
let pen: CanvasRenderingContext2D | null = null
const widths = new Map<string, number>()
export function textWidth(s: string, font: string): number {
  const id = font + s
  let w = widths.get(id)
  if (w == null) { pen ??= document.createElement('canvas').getContext('2d')!; pen.font = font; w = pen.measureText(s).width; if (widths.size > 60_000) widths.clear(); widths.set(id, w) }
  return w
}
/** Lines of a text in a width. Script names may break after _ and . */
export function wrap(s: string, font: string, width: number): string[] {
  if (textWidth(s, font) <= width) return [s]
  const out: string[] = []
  let line = ''
  for (const p of s.split(/(?<=[\s_.\-/])/)) { if (line && textWidth((line + p).trimEnd(), font) > width) { out.push(line.trimEnd()); line = p } else line += p }
  return [...out, line.trimEnd()]
}
/** True as soon as the fonts of the app are there: before that every measured width is wrong. */
export function useFonts(): boolean {
  const [ok, set] = useState(() => Object.values(FONT).every(f => document.fonts.check(f)))
  useEffect(() => { if (!ok) void Promise.all(Object.values(FONT).map(f => document.fonts.load(f))).finally(() => { widths.clear(); set(true) }) }, [ok])
  return ok
}

// ---- words
export const num = (n: number) => n.toLocaleString('en-US')
export const many = (n: number, one: string, more = `${one}s`) => `${num(n)} ${n === 1 ? one : more}`
export const kindOf = (f: Fn) => KINDS[f.kind] ?? f.kind[0].toUpperCase() + f.kind.slice(1).replace(/_/g, ' ')
/** "{class}: savings" without the hole: "Savings". Holes inside become words. */
export function fieldName(f: Field): string { const s = f.name.replace(/^\{[\w-]+\}:\s*/, '').replace(/\{([\w-]+)\}/g, (_, w: string) => `[${w.replace(/\d+$/, '')}]`); return s[0].toUpperCase() + s.slice(1) }
export const say = (x: Thing) => ('touches' in x && 'code' in x ? x.label || x.name : x.name)
export const what = (x: Thing) => ('touches' in x && 'code' in x ? 'Key' : 'kind' in x ? kindOf(x) : 'fields' in x ? 'Class' : 'System')
export const costSay = (c: Cost) => `${about(c)}${ms(c.total ?? c.own)} ${c.per === 'run' ? 'each time it runs' : 'a year'}`

// ---- lines
export interface Line { id: string; pts: Pt[]; look: string; /** Width in px. */ w?: number; end?: 'arrow' | 'open' | 'none'; start?: 'arrow' | 'diamond' | 'none'; on?: boolean; off?: boolean }
const arrow = (p: Pt, from: Pt, s: number) => { const d = p[0] >= from[0] ? 1 : -1; return `M${p[0]} ${p[1]}l${-d * s * 1.7} ${-s}v${2 * s}z` }
/** Lines between boxes. Every end runs level, so the arrow heads need no angle. */
export const Lines = memo(function Lines({ list, w, h, onHover, onPick, className }: { list: Line[]; w: number; h: number; onHover?: (id: string | null) => void; onPick?: (id: string, e: React.MouseEvent) => void; className?: string }) {
  const order = useMemo(() => [...list].sort((a, b) => Number(!!a.on) - Number(!!b.on)), [list])
  return (
    <svg className={cx('cm-lines', className)} width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden>{order.map(l => {
      const d = smooth(l.pts), a = l.pts[0], b = l.pts[l.pts.length - 1], s = 3 + Math.min(3, (l.w ?? 1.5) * 0.7)
      return (
        <g key={l.id} className={cx('ln', l.look, l.on && 'on', l.off && 'off')}>
          <path d={d} strokeWidth={l.w ?? 1.5} />
          {l.end !== 'none' && <path className={l.end === 'open' ? 'open' : 'tip'} d={arrow(b, l.pts[l.pts.length - 2], s)} />}
          {l.start === 'arrow' && <path className="tip" d={arrow(a, l.pts[1], s)} />}
          {l.start === 'diamond' && <path className="tip" d={`M${a[0]} ${a[1]}l${l.pts[1][0] >= a[0] ? 7 : -7} -4.5l${l.pts[1][0] >= a[0] ? 7 : -7} 4.5l${l.pts[1][0] >= a[0] ? -7 : 7} 4.5z`} />}
          {(onHover || onPick) && <path className="hit" d={d} onPointerEnter={onHover && (() => onHover(l.id))} onPointerLeave={onHover && (() => onHover(null))} onClick={onPick && (e => onPick(l.id, e))} />}
        </g>
      )
    })}</svg>
  )
})

// ---- a field to choose a key, a function or a class
export function Pick({ code, onPick, placeholder, value, want, autoFocus }: { code: Code; onPick: (x: Key | Fn | Class) => void; placeholder: string; value?: Thing | null; want?: (x: Key | Fn | Class) => boolean; autoFocus?: boolean }) {
  const [q, setQ] = useState<string | null>(null), late = useDeferredValue(q ?? ''), box = useRef<HTMLDivElement>(null), [at, setAt] = useState(0), id = useId()
  const hits = useMemo(() => (late ? find(code, late, 14, want) : []), [code, late, want]), open = q != null && !!late, cur = Math.min(at, hits.length - 1)
  const take = (x: Key | Fn | Class) => { setQ(null); setAt(0); onPick(x); (document.activeElement as HTMLElement | null)?.blur() }
  return (
    <div className="cm-pick" ref={box}>
      <SearchBox value={q ?? (value ? say(value) : '')} onChange={v => { setQ(v); setAt(0) }} placeholder={placeholder} autoFocus={autoFocus} role="combobox" aria-expanded={open} aria-controls={id} aria-activedescendant={open && hits.length ? `${id}${cur}` : undefined}
        onFocus={e => e.target.select()} onBlur={() => setTimeout(() => setQ(null), 160)}
        onKeyDown={e => {
          if (e.key === 'Enter' && hits[cur]) { e.preventDefault(); take(hits[cur].x) } else if (e.key === 'Escape' && q != null) { e.stopPropagation(); setQ(null) }
          else if (open && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) { e.preventDefault(); setAt((cur + (e.key === 'ArrowDown' ? 1 : -1) + hits.length) % Math.max(1, hits.length)) }
        }} />
      {open && <Pop anchor={box} onClose={() => setQ(null)} className="cm-hits" width={440}>
        <div role="listbox" id={id} aria-label={placeholder}>{hits.map(({ x }, i) => (
          <button key={what(x) + x.i} type="button" role="option" id={`${id}${i}`} aria-selected={i === cur} tabIndex={-1} onPointerDown={e => e.preventDefault()} onPointerMove={() => setAt(i)} onClick={() => take(x)}><b>{say(x)}</b><code>{say(x) === x.name ? '' : x.name}</code><small>{what(x)}</small></button>
        ))}{!hits.length && <p>Nothing is called like this.</p>}</div>
      </Pop>}
    </div>
  )
}

// ---- classes
export const scopeSay = (c: Class) => SCOPES[c.scope].name
/** The fields that say most about a class: what is carried on and what comes out, before inputs, helpers and what is only shown. */
const RANK: Record<string, number> = { state: 0, result: 1, input: 2, id: 3, display: 4, scratch: 5, unused: 6 }
export const mainFields = (c: Class, n: number): Field[] => { const l = c.fields.filter(f => f.keys.length).map((f, i) => ({ f, i, r: RANK[f.role ?? 'state'] ?? 2 })).sort((a, b) => a.r - b.r || a.i - b.i).slice(0, n); return l.sort((a, b) => a.i - b.i).map(x => x.f) }
