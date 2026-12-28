import { Copy, Download, Ellipsis } from 'lucide-react'
import { useDeferredValue, useEffect, useMemo, useRef } from 'react'
import { type Code, selOf } from '../../lib/code'
import { filtered, find, sift, sortRows } from '../../lib/codesearch'
import { type Sort, sortCodec, toText } from '../../ui/Grid'
import { setParams, useLoc } from '../../state/router'
import { toast } from '../../state/store'
import { Btn, copy, cx, download, Empty, Tick } from '../../ui/base'
import type { TabProps } from './chips'
import { ChosenFilters, FilterMenu, KindTabs } from './Filters'
import { column, columnsFor, List, type ListCol } from './List'
import { Overview } from './Overview'
import { ask, indexOf, MAKER, P, panel, PLACES, PLAYER, put, type Question, useSearch } from './state'
import { Bar, Gap, Menu, MenuHead, MenuItem } from './ui'
import './search.css'

function Questions({ code }: { code: Code }) {
  const items = (l: Question[]) => l.map(x => <MenuItem key={x.label} off={x.cost && !code.cost} title={x.hint} onClick={() => put(x)}>{x.label}</MenuItem>)
  return <Menu label="Questions" title="Good questions with one click" width={300}><MenuHead>About the game</MenuHead>{items(PLAYER)}<MenuHead>About the script</MenuHead>{items(MAKER)}<MenuHead>Places to start</MenuHead>{items(PLACES)}</Menu>
}
export default function SearchTab({ code, sel }: TabProps) {
  const now = useSearch(), s = useDeferredValue(now), ix = useMemo(() => indexOf(code), [code]), kept = panel.use(x => x.cols), rank = useLoc().params[P.sort]
  const hits = useMemo(() => find(ix, s.q), [ix, s.q]), found = useMemo(() => sift(ix, hits, s.f), [ix, hits, s.f])
  // the keys of one class or file are easiest to find in the order of their names
  const by = useMemo<Sort>(() => (s.sort.length || s.q || !(s.f.cls.length || s.f.file.length) ? s.sort : [{ id: 'script', desc: false }]), [s])
  const rows = useMemo(() => sortRows(ix, found.rows, hits, by.flatMap(x => { const c = column(x.id); return c ? [{ id: c.id, desc: x.desc, text: c.text, num: c.num }] : [] })).map(i => ix.rows[i]), [ix, found, hits, by])
  const types = useMemo(() => new Set(rows.map(r => r.t)), [rows]), set = useMemo(() => columnsFor(types, !!code.cost), [types, code]), words = useMemo(() => hits?.words ?? [], [hits]), stale = s !== now
  const mine = kept[set.id], shown = (c: ListCol) => !c.prio || (mine ?? set.usual).includes(c.id), cols = set.all.filter(c => shown(c) || s.sort.some(x => x.id === c.id))
  const flip = (id: string, on: boolean) => panel.set(p => ({ cols: { ...p.cols, [set.id]: set.all.filter(c => c.prio && (c.id === id ? on : shown(c))).map(c => c.id) } }))
  const table = (sep: ',' | '\t') => toText(set.all.map(c => ({ id: c.id, label: c.label, width: 0, ...(c.num ? { num: rows.map(c.num) } : { text: rows.map(c.id === 'says' ? r => (r.t === 'key' ? r.name : [r.label, r.text].filter(Boolean).join(': ')) : c.text!) }) })), rows.map((_, i) => i), sep)
  // another search is another question: what it does not find must not stand at the side as if it were the answer
  const was = useRef({ q: s.q, sel })
  useEffect(() => { const w = was.current; was.current = { q: s.q, sel }; if (s.q && s.q !== w.q && sel && sel === w.sel && !stale && !rows.some(r => selOf(r.x) === sel)) setParams({ see: null, xw: null }) }, [s.q, sel, rows, stale])
  return (
    <div className="cs" style={{ '--cw': `${s.idle ? 1634 : cols.reduce((a, c) => a + (c.most ?? c.w), 0)}px` } as React.CSSProperties}>
      <Bar className="cs-bar">
        <KindTabs found={found} /><Gap />
        {!s.idle && <><span className="cs-n">{rows.length.toLocaleString('en-US')} {rows.length === 1 ? 'result' : 'results'}</span><Questions code={code} /></>}
        <FilterMenu code={code} ix={ix} found={found} />
        {!s.idle && <Menu label="View" title="Which columns are shown" width={300} on={!!mine}>
          <MenuHead>Columns</MenuHead><div className="cs-cols">{set.all.filter(c => c.prio).map(c => <Tick key={c.id} checked={shown(c)} title={c.title} onChange={v => flip(c.id, v)}>{c.label}</Tick>)}</div>
          {mine && <MenuItem stay onClick={() => panel.set(p => { const c = { ...p.cols }; delete c[set.id]; return { cols: c } })}>Usual columns</MenuItem>}
        </Menu>}
        {!s.idle && <Menu label="Copy and save" bare icon={<Ellipsis size={16} aria-hidden />} width={260}>
          <MenuItem icon={<Copy size={14} />} title="All columns, to be pasted into a spreadsheet" onClick={() => void copy(table('\t')).then(() => toast(`${rows.length.toLocaleString('en-US')} rows copied`, 'ok'))}>Copy for a spreadsheet</MenuItem>
          <MenuItem icon={<Download size={14} />} onClick={() => download('meiou-code.csv', table(','))}>Save as CSV</MenuItem>
        </Menu>}
      </Bar>
      <ChosenFilters code={code} />
      {!s.idle && !!(hits?.slow || hits?.instead.length) && <p className="cs-told">{hits.slow && !rank && <>The functions that do the most work in a game year, worst first. <button type="button" className="lnk" onClick={() => setParams({ tab: 'year', yp: 'jan', see: null }, true)}>The Year shows when they run</button></>}{hits.instead.map(([a, b]) => { const k = code.key.get(b); return <span key={a}>{k && a.length > b.length ? <>“{a}” is made from the key <b>{k.name}</b>. </> : <>Nothing is called “{a}”, so this is “<b>{b}</b>”. </>}</span> })}</p>}
      {s.idle ? <Overview code={code} ix={ix} />
        : rows.length ? <List rows={rows} all={cols} words={words} sort={s.sort} sel={sel} dim={stale} onSort={v => ask({ sort: sortCodec.write(v) || null })} />
          : <div className={cx('center', stale && 'dim')}><Empty title={s.q ? `Nothing found for “${s.q}”` : 'Nothing fits these filters'}>{filtered(s.f) ? 'One of the filters may be too much.' : 'Try a part of the name, or a plain word such as wage, loyalty or harvest.'}{filtered(s.f) && <Btn onClick={() => setParams(Object.fromEntries(Object.entries(P).filter(([k]) => k !== 'q').map(([, p]) => [p, null])), true)}>Remove the filters</Btn>}</Empty></div>}
    </div>
  )
}
