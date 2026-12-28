import { useVirtualizer } from '@tanstack/react-virtual'
import { ArrowDown, ArrowUp } from 'lucide-react'
import { Fragment, memo, type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { selOf } from '../../lib/code'
import { marks, perYear, ROLES, type Row, SCOPE_NAMES } from '../../lib/codesearch'
import { setParams } from '../../state/router'
import { cx, useSize } from '../../ui/base'
import type { Sort } from '../../ui/Grid'
import { kindName } from './Cards'
import { KindIcon } from './chips'
import { results } from './state'
import { Time } from './ui'

export interface ListCol { id: string; label: string; title?: string; w: number; /** Takes what is left, up to this width. */ most?: number; /** Columns with a high number leave first when it gets narrow. */ prio: number; text?: (r: Row) => string; num?: (r: Row) => number; cell?: (r: Row, words: string[], top: number) => ReactNode }
export const Marked = ({ text, words }: { text: string; words: string[] }) => {
  const m = marks(text, words)
  if (!m.length) return text
  let at = 0
  return <>{m.map(([a, b]) => { const pre = text.slice(at, a); at = b; return <Fragment key={a}>{pre}<mark>{text.slice(a, b)}</mark></Fragment> })}{text.slice(at)}</>
}
const N = (id: string, label: string, title: string, w: number, prio: number, get: (r: Row) => number): ListCol => ({ id, label, title, w, prio, num: get }), or = (on: boolean, v: number) => (on ? v : NaN)
const cost = (id: string, label: string, title: string, own: boolean, prio: number): ListCol => ({
  id, label, title, w: own ? 112 : 132, prio, num: r => perYear(r.cost, own),
  // a bar only where the list is sorted by it, and only when it is long enough to be one
  cell: (r, _, top) => { const v = perYear(r.cost, own); return <>{top > 0 && v / top >= 0.03 && <u style={{ width: `${Math.min(1, v / top) * 100}%` }} />}<Time c={r.cost} own={own} /></> },
})
const COLS: Record<string, ListCol> = {
  name: { id: 'name', label: 'Name', w: 250, most: 400, prio: 0, text: r => (r.t === 'fn' ? r.name : r.label || r.name), cell: (r, w) => <><KindIcon kind={r.kind} title={kindName(r.kind)} />{r.t === 'fn' ? <code><Marked text={r.name} words={w} /></code> : <Marked text={r.label || r.name} words={w} />}</> },
  says: { id: 'says', label: 'In the script, and what it is', w: 400, most: 720, prio: 0, text: r => (r.t === 'key' || r.t === 'class' ? r.name : r.label || r.text), cell: (r, w) => <>{(r.t === 'key' || r.t === 'class') && <code><Marked text={r.name} words={w} /></code>}{r.t === 'fn' && r.label && <b><Marked text={r.label} words={w} /></b>}<span className="t"><Marked text={r.t === 'file' && !r.text ? r.name : r.text} words={w} /></span></> },
  fname: { id: 'name', label: 'Name', w: 300, most: 400, prio: 0, text: r => r.name, cell: (r, w) => <><KindIcon kind={r.kind} title={kindName(r.kind)} /><code><Marked text={r.name} words={w} /></code></> },
  does: { id: 'does', label: 'What it does', w: 400, most: 720, prio: 0, text: r => r.label || r.text, cell: (r, w) => <>{r.label && <b><Marked text={r.label} words={w} /></b>}<span className="t"><Marked text={r.text} words={w} /></span></> },
  script: { id: 'script', label: 'In the script', w: 210, most: 300, prio: 0, text: r => r.name, cell: (r, w) => <code><Marked text={r.name} words={w} /></code> },
  about: { id: 'about', label: 'What it is', w: 300, most: 720, prio: 1, text: r => r.text, cell: (r, w) => <span className="t"><Marked text={r.text} words={w} /></span> },
  code: { id: 'code', label: 'Code', title: 'Three letters the game itself knows the key by', w: 56, prio: 7, text: r => r.code, cell: r => <code>{r.code}</code> },
  kind: { id: 'kind', label: 'Kind', w: 86, prio: 3, text: r => (r.kind === 'class' || r.kind === 'system' || r.kind === 'file' || r.kind === 'key' ? kindName(r.kind).replace(/^./, c => c.toUpperCase()) : kindName(r.kind)) },
  system: { id: 'system', label: 'Part of the mod', w: 176, prio: 3, text: r => (r.t === 'system' ? '' : r.system.name) },
  scope: { id: 'scope', label: 'Scope', title: 'Keys: what has them. Functions: what they run in', w: 150, prio: 4, text: r => SCOPE_NAMES[r.scope] ?? '' },
  cls: { id: 'cls', label: 'Class', w: 140, prio: 6, text: r => (r.t === 'key' ? r.cls?.name ?? '' : '') },
  role: { id: 'role', label: 'Role', w: 100, prio: 8, text: r => ROLES[r.role]?.name ?? '' },
  file: { id: 'file', label: 'File', w: 226, prio: 5, text: r => (r.file && r.t === 'fn' ? `${r.file.path.split('/').pop()}:${r.line}` : ''), cell: r => (r.file && r.t === 'fn' ? <code title={`${r.file.path}:${r.line}`}>{r.file.path.split('/').pop()}<i>:{r.line}</i></code> : '') },
  writers: N('writers', 'Written by', 'How many functions write it', 98, 2, r => or(r.t === 'key', r.writes)), readers: N('readers', 'Read by', 'How many functions read it', 88, 2, r => or(r.t === 'key', r.reads)), texts: N('texts', 'Texts', 'How many texts of the game show it', 76, 7, r => ('texts' in r.x ? r.x.texts : NaN)),
  writes: N('writes', 'Writes', 'How many keys it writes', 80, 5, r => or(r.t === 'fn', r.writes)), reads: N('reads', 'Reads', 'How many keys it reads', 78, 5, r => or(r.t === 'fn', r.reads)), callers: N('callers', 'Called', 'How many calls of it stand in the script', 84, 2, r => or(r.t === 'fn', r.callers)), calls: N('calls', 'Calls', 'How many functions it calls', 74, 6, r => or(r.t === 'fn', r.calls)),
  used: N('used', 'In use', 'Keys: functions and texts that use them. Functions: places that call them and functions they call. Classes: their keys', 84, 1, r => r.used),
  ms: cost('ms', 'Time a year', 'Seconds of waiting in one game year (January to December), including everything it calls', false, 1), own: cost('own', 'Own time', 'The same, without what it calls: shows where there is something to improve', true, 2),
  times: N('times', 'Runs a year', 'How often it runs in a game year', 118, 4, r => (r.cost?.per === 'run' ? NaN : r.cost?.n ?? NaN)),
  fields: N('fields', 'Fields', 'What it has', 80, 3, r => ('fields' in r.x ? r.x.fields.length : NaN)), keys: N('keys', 'Keys', 'How many keys belong to it', 78, 2, r => (r.t === 'class' ? r.used : NaN)), defs: N('defs', 'Functions', 'How many definitions it holds', 104, 2, r => (r.t === 'file' || r.t === 'system' ? r.used : NaN)),
}
/** The columns that say something about this kind of result, and those that are shown until somebody chooses others. */
export function columnsFor(types: Set<string>, costs: boolean): { id: string; all: ListCol[]; usual: string[] } {
  const one = types.size === 1 ? [...types][0] : '', id = one === 'system' ? 'file' : one || 'mixed', pay = costs ? ['ms', 'own', 'times'] : [], get = (l: string[]) => l.map(x => COLS[x])
  switch (id) {
    case 'key': return { id, all: get(['name', 'script', 'about', 'code', 'system', 'scope', 'cls', 'role', 'writers', 'readers', 'texts']), usual: ['about', 'system', 'writers', 'readers'] }
    case 'fn': return { id, all: get(['fname', 'does', 'kind', 'system', 'scope', 'writes', 'reads', 'callers', 'calls', ...pay, 'file']), usual: ['system', 'callers', 'ms', 'own'] }
    case 'class': return { id, all: get(['name', 'about', 'system', 'scope', 'fields', 'keys']), usual: ['about', 'system', 'scope', 'fields', 'keys'] }
    case 'file': return { id, all: get(['name', 'says', 'system', 'defs']), usual: ['system', 'defs'] }
    default: return { id, all: get(['name', 'says', 'kind', 'system', 'scope', 'cls', 'used', ...pay.slice(0, 1), 'file']), usual: ['system', 'used', 'ms'] }
  }
}
export const column = (id: string): ListCol | undefined => Object.values(COLS).find(c => c.id === id)
const RH = 28
/** What fits into the width: the least important columns leave first. */
function fitting(cols: ListCol[], w: number): ListCol[] {
  // a phone has room for the name and the number that matters
  if (w < 640) { const n = cols.find(c => c.num && !c.prio) ?? cols.find(c => c.num), name = cols.find(c => c.id === 'name') ?? cols[0]; return [{ ...name, w: w - (n?.w ?? 0), most: undefined }, ...(n ? [n] : [])] }
  let l = cols
  while (l.length > 2 && l.reduce((a, c) => a + c.w, 0) > w) { const out = l.reduce((a, c) => (c.prio >= a.prio ? c : a)); if (!out.prio) break; l = l.filter(c => c !== out) }
  return l
}

export function List({ rows, all, words, sort, onSort, sel, dim }: { rows: Row[]; all: ListCol[]; words: string[]; sort: Sort; onSort: (s: Sort) => void; sel: string; dim?: boolean }) {
  const host = useRef<HTMLDivElement | null>(null), [size, { w }] = useSize<HTMLDivElement>(), [at, setAt] = useState(-1), v = useVirtualizer({ count: rows.length, getScrollElement: () => host.current, estimateSize: () => RH, overscan: 14 })
  const must = sort.map(s => s.id), cols = useMemo(() => fitting(all.map(c => (must.includes(c.id) ? { ...c, prio: 0 } : c)), (w || 1200) - 2), [all, w, must.join()]), total = cols.reduce((a, c) => a + c.w, 0) // eslint-disable-line react-hooks/exhaustive-deps
  const tops = useMemo(() => new Map(cols.filter(c => c.id === 'ms' || c.id === 'own').map(c => [c.id, (sort[0]?.id === c.id ? rows.reduce((a, r) => Math.max(a, c.num!(r) || 0), 0) : 0)])), [cols, rows, sort])
  const tpl = useMemo(() => ({ gridTemplateColumns: cols.map(c => (c.most ? `minmax(${c.w}px, ${c.most}px)` : `${c.w}px`)).join(' '), minWidth: total, maxWidth: cols.reduce((a, c) => a + (c.most ?? c.w), 0) }), [cols, total])
  useEffect(() => { setAt(-1); v.scrollToOffset(0) }, [rows]) // eslint-disable-line react-hooks/exhaustive-deps
  // where the list stands when an address with something open is loaded
  const show = useCallback((i: number, push: boolean) => { const r = rows[i]; if (r) setParams({ see: selOf(r.x) }, push) }, [rows])
  const pick = useCallback((i: number) => { setAt(i); show(i, true) }, [show])
  results.open = () => pick(Math.max(0, at)); results.focus = () => { host.current?.focus(); if (at < 0 && rows.length) setAt(0) }
  const key = (e: React.KeyboardEvent) => {
    const d = { ArrowDown: 1, ArrowUp: -1, PageDown: 20, PageUp: -20, Home: -1e9, End: 1e9 }[e.key]
    if (d) { e.preventDefault(); const n = Math.min(rows.length - 1, Math.max(0, at + d)); setAt(n); v.scrollToIndex(n); if (sel) show(n, false) } else if (e.key === 'Enter' && at >= 0) { e.preventDefault(); pick(at) }
  }
  const press = (c: ListCol, shift: boolean) => {
    const o = sort.find(s => s.id === c.id), first = !c.text, next = o ? (o.desc === first ? { id: c.id, desc: !first } : null) : { id: c.id, desc: first }
    onSort(!shift ? (next ? [next] : []) : o ? sort.flatMap(s => (s.id !== c.id ? [s] : next ? [next] : [])) : [...sort, next!])
  }
  return (
    <div className={cx('dgrid', 'cs-list', dim && 'dim')} ref={el => { host.current = el; size(el) }} role="table" aria-label="Results" aria-rowcount={rows.length} tabIndex={0} onKeyDown={key}>
      <div className="ghead" role="row" style={tpl}>{cols.map(c => {
        const s = sort.findIndex(x => x.id === c.id)
        return <button type="button" role="columnheader" key={c.id} className={cx(c.num && 'n')} aria-sort={s < 0 ? 'none' : sort[s].desc ? 'descending' : 'ascending'} title={`${c.title ?? c.label}\nClick to sort, Shift click to add to the sorting`} onClick={e => press(c, e.shiftKey)}><span>{c.label}</span>{s >= 0 && <em>{sort[s].desc ? <ArrowDown size={12} /> : <ArrowUp size={12} />}{sort.length > 1 && s + 1}</em>}</button>
      })}</div>
      <div style={{ height: v.getTotalSize(), minWidth: total, position: 'relative' }}>
        {v.getVirtualItems().map(it => { const r = rows[it.index]; return r && <Line key={it.key} r={r} at={it.index} here={it.index === at} on={!!sel && selOf(r.x) === sel} cols={cols} tpl={tpl} tops={tops} words={words} onPick={pick} /> })}
      </div>
    </div>
  )
}
const Line = memo(function Line({ r, at, here, on, cols, tpl, tops, words, onPick }: { r: Row; at: number; here: boolean; on: boolean; cols: ListCol[]; tpl: React.CSSProperties; tops: Map<string, number>; words: string[]; onPick: (i: number) => void }) {
  return (
    <div role="row" aria-rowindex={at + 1} className={cx('drow', here && 'at', on && 'sel')} style={{ ...tpl, transform: `translateY(${at * RH}px)` }} onClick={() => onPick(at)}>
      {cols.map(c => { const x = c.num?.(r); return <span role="cell" key={c.id} data-sel={c.id === 'name' ? selOf(r.x) : undefined} className={cx(c.num && 'n', `c-${c.id}`, x === 0 && 'zero')}>{c.cell ? c.cell(r, words, tops.get(c.id) ?? 0) : c.text ? c.text(r) : Number.isNaN(x!) ? '' : x!.toLocaleString('en-US')}</span> })}
    </div>
  )
})
