import { useVirtualizer } from '@tanstack/react-virtual'
import { ArrowDown, ArrowUp } from 'lucide-react'
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { decimals, fixed, MINUS } from '../lib/format'
import { cx } from './base'

export interface Col {
  id: string; label: string; side?: 'A' | 'B'; title?: string; width: number; text?: ArrayLike<string>; num?: ArrayLike<number>
  /** Shown small under the name. */ unit?: string; format?: (v: number) => string; sign?: boolean; /** Faded or left out: 1 or 2 per row. */ dull?: ArrayLike<number>; /** Draws a bar from the middle, for changes. */ delta?: boolean; color?: (i: number) => string | undefined
}
export type Sort = { id: string; desc: boolean }[]
export const sortCodec = { read: (s: string): Sort => s.split('|').filter(Boolean).map(x => (x[0] === '-' ? { id: x.slice(1), desc: true } : { id: x, desc: false })), write: (v: Sort) => v.map(x => (x.desc ? '-' : '') + x.id).join('|') }
const CO = new Intl.Collator('en', { numeric: true, sensitivity: 'base' })
/** Order of the rows by several columns. Rows without a value always come last. */
export function order(n: number, cols: Col[], sort: Sort, keep: Uint8Array | null): number[] {
  const ix: number[] = [], by = sort.map(s => ({ c: cols.find(c => c.id === s.id), d: s.desc ? -1 : 1 })).filter(b => b.c)
  for (let i = 0; i < n; i++) if (!keep || keep[i]) ix.push(i)
  return ix.sort((a, b) => {
    for (const { c, d } of by) {
      if (c!.text) { const r = CO.compare(c!.text[a], c!.text[b]); if (r) return r * d; continue }
      const x = c!.num![a], y = c!.num![b], nx = Number.isNaN(x), ny = Number.isNaN(y)
      if (nx || ny) { if (nx !== ny) return nx ? 1 : -1 } else if (x !== y) return (x - y) * d
    }
    return a - b
  })
}
const whole = (a: ArrayLike<number>) => { for (let i = 0; i < a.length; i++) if (Number.isFinite(a[i]) && a[i] % 1) return false; return true }
const largest = (a: ArrayLike<number>) => { let m = 0; for (let i = 0; i < a.length; i++) { const v = Math.abs(a[i]); if (v > m && v < Infinity) m = v } return m }
/** Tab separated for a spreadsheet, or CSV for a file. Numbers in full, without grouping. */
export function toText(cols: Col[], rows: number[], sep: ',' | '\t'): string {
  const q = (s: string) => (sep === ',' && /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s), v = (c: Col, i: number) => (c.text ? q(c.text[i]) : Number.isNaN(c.num![i]) ? '' : String(Number(c.num![i].toFixed(6))))
  return [cols.map(c => q(c.side ? `${c.label} ${c.side}` : c.label)).join(sep), ...rows.map(i => cols.map(c => v(c, i)).join(sep))].join('\n').replaceAll(MINUS, '-')
}

interface Props { cols: Col[]; rows: number[]; sort: Sort; onSort: (s: Sort) => void; onOpen?: (i: number) => void; selected?: (i: number) => boolean; label: string; dim?: boolean; rowTitle?: string }
const RH = 28
/** Virtual table: thousands of rows, first column fixed, sorting by several columns with Shift. */
export function Grid({ cols, rows, sort, onSort, onOpen, selected, label, dim, rowTitle }: Props) {
  const host = useRef<HTMLDivElement>(null), [at, setAt] = useState(-1), v = useVirtualizer({ count: rows.length, getScrollElement: () => host.current, estimateSize: () => RH, overscan: 14 }), total = cols.reduce((a, c) => a + c.width, 0)
  const span = useMemo(() => new Map(cols.filter(c => c.delta).map(c => { const a = Array.from(c.num!).filter(Number.isFinite).map(Math.abs).sort((x, y) => x - y); return [c.id, a[Math.floor(a.length * 0.98)] || 1] })), [cols])
  const digits = useMemo(() => new Map(cols.map(c => [c.id, c.num && !c.format && !whole(c.num) ? decimals(largest(c.num)) : 0])), [cols])
  const cell = (c: Col, i: number) => { if (c.text) return c.text[i]; const x = c.num![i]; return Number.isNaN(x) ? '' : c.format ? c.format(x) : (c.sign && x > 0 ? '+' : '') + fixed(x, digits.get(c.id)!) }
  useEffect(() => { setAt(-1) }, [rows])
  const press = (c: Col, shift: boolean) => {
    const o = sort.find(s => s.id === c.id), first = !c.text, next = o ? (o.desc === first ? { id: c.id, desc: !first } : null) : { id: c.id, desc: first }
    if (!shift) return onSort(next ? [next] : [])
    onSort(o ? sort.flatMap(s => (s.id !== c.id ? [s] : next ? [next] : [])) : [...sort, next!])
  }
  const tpl = { gridTemplateColumns: cols.map(c => `minmax(${c.width}px, ${c.text ? c.width * 1.3 : c.width}fr)`).join(' '), minWidth: total }
  const key = (e: React.KeyboardEvent) => {
    const d = { ArrowDown: 1, ArrowUp: -1, PageDown: 25, PageUp: -25, Home: -1e9, End: 1e9 }[e.key]
    if (d) { e.preventDefault(); const n = Math.min(rows.length - 1, Math.max(0, at + d)); setAt(n); v.scrollToIndex(n) } else if (e.key === 'Enter' && at >= 0) onOpen?.(rows[at])
  }
  const go = useRef(onOpen)
  go.current = onOpen
  const open = useCallback((i: number, at: number) => { setAt(at); go.current?.(i) }, []), look = useMemo<Look>(() => ({ cols, span, cell, tpl }), [cols, span, digits]) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className={cx('dgrid', dim && 'dim')} ref={host} role="table" aria-label={label} aria-rowcount={rows.length} tabIndex={0} onKeyDown={key}>
      <div className="ghead" role="row" style={tpl}>{cols.map(c => {
        const s = sort.findIndex(x => x.id === c.id)
        return (
          <button type="button" role="columnheader" key={c.id} className={cx(!c.text && 'n')} aria-sort={s < 0 ? 'none' : sort[s].desc ? 'descending' : 'ascending'} title={`${c.title ?? c.label}${c.side ? `, run ${c.side}` : ''}\nClick to sort, Shift click to add to the sorting`} onClick={e => press(c, e.shiftKey)}>
            <span>{c.label}{c.unit && <small> {c.unit}</small>}</span>{c.side && <i className={c.side === 'A' ? 'ka' : 'kb'} />}{s >= 0 && <em>{sort[s].desc ? <ArrowDown size={12} /> : <ArrowUp size={12} />}{sort.length > 1 && s + 1}</em>}
          </button>
        )
      })}</div>
      <div style={{ height: v.getTotalSize(), minWidth: total, position: 'relative' }}>
        {v.getVirtualItems().map(it => <Row key={it.key} look={look} i={rows[it.index]} at={it.index} here={at === it.index} sel={!!selected?.(rows[it.index])} title={rowTitle} onOpen={open} />)}
      </div>
    </div>
  )
}

interface Look { cols: Col[]; span: Map<string, number>; cell: (c: Col, i: number) => string; tpl: React.CSSProperties }
/** Drawn once: scrolling only adds the rows that come into view. */
const Row = memo(function Row({ look, i, at, here, sel, title, onOpen }: { look: Look; i: number; at: number; here: boolean; sel: boolean; title?: string; onOpen: (i: number, at: number) => void }) {
  return (
    <div role="row" title={title} aria-rowindex={at + 1} className={cx('drow', here && 'at', sel && 'sel', at % 2 === 1 && 'odd')} style={{ ...look.tpl, transform: `translateY(${at * RH}px)` }} onClick={() => onOpen(i, at)}>
      {look.cols.map(c => {
        if (c.dull?.[i] === 2) return <span role="cell" key={c.id} className="n dull" title="Only noise">·</span>
        const x = c.num?.[i] ?? NaN, w = c.delta && !Number.isNaN(x) ? Math.min(1, Math.abs(x) / look.span.get(c.id)!) * 22 : 0
        return <span role="cell" key={c.id} className={cx(!c.text && 'n', c.delta && 'delta', c.dull?.[i] === 1 && 'dull')}>{c.color && <i className="sw" style={{ background: c.color(i) }} />}{w > 0.5 && <u className={x < 0 ? 'neg' : 'pos'} style={{ width: `${w}%` }} />}{look.cell(c, i)}</span>
      })}
    </div>
  )
})
