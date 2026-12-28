import { useVirtualizer } from '@tanstack/react-virtual'
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight } from 'lucide-react'
import { memo, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { decimals, fixed, MINUS } from '../lib/format'
import { cx } from './base'

export interface Col {
  id: string; label: string; side?: 'A' | 'B'; /** The iteration of this side, when both sides stand at different ones. */ at?: number; title?: string; width: number; text?: ArrayLike<string>; num?: ArrayLike<number>; /** Long texts: takes the room that is left. */ long?: boolean
  /** Shown small under the name. */ unit?: string; format?: (v: number) => string; sign?: boolean; /** Faded or left out: 1 or 2 per row. */ dull?: ArrayLike<number>; /** Why a cell is empty, or its whole text: shown when it is pointed at. */ why?: (i: number) => string | undefined; /** Draws a bar from the middle, for changes. */ delta?: boolean; color?: (i: number) => string | undefined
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

interface Props { cols: Col[]; rows: number[]; sort: Sort; onSort: (s: Sort) => void; onOpen?: (i: number, shift?: boolean) => void; selected?: (i: number) => boolean; label: string; dim?: boolean; rowTitle?: string }
const RH = 28, /** Room at the right end for the button that shows more columns. */ MORE = 30
/** Virtual table: thousands of rows, first column fixed, sorting by several columns with Shift. */
export function Grid({ cols: all, rows, sort, onSort, onOpen, selected, label, dim, rowTitle }: Props) {
  // on a phone every column has to fit beside the first one
  const [w, setW] = useState(0), cols = useMemo(() => { if (!w || w > 560) return all; const first = Math.min(all[0]?.width ?? 0, 124); return all.map((c, i) => ({ ...c, width: i ? Math.min(c.width, w - first - MORE) : first, long: false })) }, [all, w])
  const host = useRef<HTMLDivElement>(null), [at, setAt] = useState(-1), v = useVirtualizer({ count: rows.length, getScrollElement: () => host.current, estimateSize: () => RH, overscan: 14 }), total = cols.reduce((a, c) => a + c.width, 0)
  // bars only behind the change that the table is sorted by, from nothing to the largest one shown
  const by = sort.map(s => s.id).join('|'), span = useMemo(() => new Map(cols.filter(c => c.delta && by.split('|').includes(c.id)).map(c => [c.id, rows.reduce((m, i) => { const v = Math.abs(c.num![i]); return v > m && v < Infinity ? v : m }, 0) || 1])), [cols, rows, by])
  const digits = useMemo(() => new Map(cols.map(c => [c.id, c.num && !c.format && !whole(c.num) ? decimals(largest(c.num)) : 0])), [cols])
  const cell = (c: Col, i: number) => { if (c.text) return c.text[i]; const x = c.num![i]; return Number.isNaN(x) ? '' : c.format ? c.format(x) : (c.sign && x > 0 ? '+' : '') + fixed(x, digits.get(c.id)!) }
  useEffect(() => { setAt(-1) }, [rows])
  const press = (c: Col, shift: boolean) => {
    const o = sort.find(s => s.id === c.id), first = !c.text, next = o ? (o.desc === first ? { id: c.id, desc: !first } : null) : { id: c.id, desc: first }
    if (!shift) return onSort(next ? [next] : [])
    onSort(o ? sort.flatMap(s => (s.id !== c.id ? [s] : next ? [next] : [])) : [...sort, next!])
  }
  // wide windows give the columns more room, but a name and its numbers stay together
  const tpl = { gridTemplateColumns: cols.map(c => `minmax(${c.width}px, ${Math.round(c.width * (c.long ? 3.4 : c.text ? 1.9 : 1.45))}px)`).join(' '), minWidth: total + MORE, paddingRight: MORE }
  const key = (e: React.KeyboardEvent) => {
    const d = { ArrowDown: 1, ArrowUp: -1, PageDown: 25, PageUp: -25, Home: -1e9, End: 1e9 }[e.key]
    if (d) { e.preventDefault(); const n = Math.min(rows.length - 1, Math.max(0, at + d)); setAt(n); v.scrollToIndex(n) } else if (e.key === 'Enter' && at >= 0) onOpen?.(rows[at])
  }
  const go = useRef(onOpen)
  go.current = onOpen
  const open = useCallback((i: number, at: number, shift?: boolean) => { setAt(at); go.current?.(i, shift) }, []), look = useMemo<Look>(() => ({ cols, span, cell, tpl }), [cols, span, digits]) // eslint-disable-line react-hooks/exhaustive-deps
  // a column that does not fit completely is not shown at all: a number without its first digit or its sign is a wrong number
  const id = useId(), [cut, setCut] = useState<{ off: number[]; more: number; room: number; back: boolean }>({ off: [], more: 0, room: 0, back: false })
  const fit = useCallback(() => {
    const h = host.current, head = h?.firstElementChild
    if (!h || !head) return
    const kids = [...head.querySelectorAll<HTMLElement>(':scope > [role=columnheader]')], first = kids[0]?.offsetWidth ?? 0, l = h.scrollLeft, edge = l + h.clientWidth, r = edge - MORE, off: number[] = []
    let more = 0, end = l + first
    kids.forEach((k, i) => {
      if (!i) return
      const a = k.offsetLeft, b = a + k.offsetWidth, alone = k.offsetWidth > h.clientWidth - first - MORE
      if (b > r + 1 && !(alone && a <= l + first + 1)) { more++; if (a < edge) off.push(i) } else if (a < l + first - 1) { if (b > l + first) off.push(i) } else end = Math.max(end, b)
    })
    setCut(o => { const n = { off, more, room: Math.max(0, edge - end), back: l > 1 }; return JSON.stringify(o) === JSON.stringify(n) ? o : n })
  }, [])
  useLayoutEffect(() => { fit() }, [fit, cols])
  useEffect(() => { const o = new ResizeObserver(() => { setW(host.current?.clientWidth ?? 0); fit() }); if (host.current) o.observe(host.current); return () => o.disconnect() }, [fit])
  const onward = () => {
    const h = host.current!, kids = [...h.querySelectorAll<HTMLElement>('.ghead > [role=columnheader]')], first = kids[0].offsetWidth, r = h.scrollLeft + h.clientWidth - MORE, next = kids.find((k, i) => i > 0 && k.offsetLeft + k.offsetWidth > r + 1 && k.offsetLeft - first > h.scrollLeft + 1)
    h.scrollTo({ left: cut.more && next ? next.offsetLeft - first : 0 })
  }
  return (
    <div className={cx('dgrid', dim && 'dim')} ref={host} role="table" aria-label={label} aria-rowcount={rows.length} tabIndex={0} onKeyDown={key} onScroll={fit} data-grid={id}>
      <div className="ghead" role="row" style={tpl}>{cols.map((c, i) => {
        const s = sort.findIndex(x => x.id === c.id)
        return (
          <button type="button" role="columnheader" key={c.id} style={{ gridColumn: i + 1 }} className={cx(!c.text && 'n')} aria-sort={s < 0 ? 'none' : sort[s].desc ? 'descending' : 'ascending'} title={`${c.title ?? c.label}${c.side ? `, run ${c.side}` : ''}${c.unit?.includes('¤') ? '\n¤ is the ducat of the simulation' : ''}\nClick to sort, Shift click to add to the sorting`} onClick={e => press(c, e.shiftKey)}>
            <span>{c.label}{c.unit && <small> {c.unit}</small>}</span>{c.side && <i className={c.side === 'A' ? 'ka' : 'kb'} />}{c.at != null && <small className="at">{c.side} at {c.at}</small>}{s >= 0 && <em>{sort[s].desc ? <ArrowDown size={12} /> : <ArrowUp size={12} />}{sort.length > 1 && s + 1}</em>}
          </button>
        )
      })}{(cut.more > 0 || cut.back) && <button type="button" className="gmore" title={cut.more ? 'Show the next columns' : 'Back to the first columns'} onClick={onward}>{cut.more > 0 ? <>{cut.room >= 84 && `${cut.more} more`}<ChevronRight size={14} aria-hidden /></> : <><ChevronLeft size={14} aria-hidden />{cut.room >= 84 && 'Back'}</>}</button>}</div>
      {cut.off.length > 0 && <style>{`[data-grid="${id}"] :is(.ghead, .drow) > :is(${cut.off.map(i => `:nth-child(${i + 1})`).join()}) { visibility: hidden; }`}</style>}
      <div style={{ height: v.getTotalSize(), minWidth: total + MORE, position: 'relative' }}>
        {v.getVirtualItems().map(it => <Row key={it.key} look={look} i={rows[it.index]} at={it.index} here={at === it.index} sel={!!selected?.(rows[it.index])} title={rowTitle} onOpen={open} />)}
      </div>
    </div>
  )
}

interface Look { cols: Col[]; span: Map<string, number>; cell: (c: Col, i: number) => string; tpl: React.CSSProperties }
/** Drawn once: scrolling only adds the rows that come into view. */
const Row = memo(function Row({ look, i, at, here, sel, title, onOpen }: { look: Look; i: number; at: number; here: boolean; sel: boolean; title?: string; onOpen: (i: number, at: number, shift?: boolean) => void }) {
  return (
    <div role="row" title={title} aria-rowindex={at + 1} className={cx('drow', here && 'at', sel && 'sel', at % 2 === 1 && 'odd')} style={{ ...look.tpl, transform: `translateY(${at * RH}px)` }} onClick={e => onOpen(i, at, e.shiftKey)}>
      {look.cols.map(c => {
        if (c.dull?.[i] === 2) return <span role="cell" key={c.id} className="n dull" title="Only noise">·</span>
        const x = c.num?.[i] ?? NaN, top = look.span.get(c.id), w = top && !Number.isNaN(x) ? (Math.abs(x) / top) * 46 : 0
        return <span role="cell" key={c.id} title={c.why?.(i) ?? (c.long ? c.text?.[i] : undefined)} className={cx(!c.text && 'n', c.delta && 'delta', c.dull?.[i] === 1 && 'dull')}>{c.color && <i className="sw" style={{ background: c.color(i) }} />}{w >= 3 && <u className={x < 0 ? 'neg' : 'pos'} style={{ width: w }} />}{look.cell(c, i)}</span>
      })}
    </div>
  )
})
