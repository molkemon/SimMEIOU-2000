import { useQueries, useQuery } from '@tanstack/react-query'
import { Maximize2, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../../api'
import type { Graph, GraphInfo, Run } from '../../api/types'
import { change } from '../../lib/movers'
import { signed, signedPct, fmt } from '../../lib/format'
import { isEnsemble } from '../../state/data'
import { turns } from '../../lib/turns'
import { flag, oneOf } from '../../lib/url'
import { useParam, useText } from '../../state/router'
import { useLines } from '../../state/colours'
import { Btn, Busy, cx, Empty, SearchBox, Tick } from '../../ui/base'
import { asPercent, type Line, LineChart } from '../../ui/Chart'
import { Nothing } from '../../ui/Nothing'

const stamp = (r: Run) => (r.state === 'done' ? 'done' : Math.floor(r.iter / 10))
/** The server works out one graph after the other. Asked for all at once they would all arrive together at the end. */
const turn = turns(2)
/** Loads what comes near the screen, and keeps it. */
function useSeen() {
  const ref = useRef<HTMLDivElement>(null), [seen, set] = useState(false)
  useEffect(() => { if (!ref.current || seen) return; const o = new IntersectionObserver(e => { if (e.some(x => x.isIntersecting)) set(true) }, { rootMargin: '400px' }); o.observe(ref.current); return () => o.disconnect() }, [seen])
  return [ref, seen] as const
}
/** Both runs over each other, or only what is different: small changes disappear in the thickness of the lines. */
export type Show = 'both' | 'diff' | 'ratio'
export const showC = oneOf<Show>('both', 'diff', 'ratio')
const diffText = (v: number | null | undefined, d = 3) => signed(v, x => fmt(x, d)), ratioText = (v: number | null | undefined) => signedPct(v)
interface CardProps { show: Show; log: boolean; g: GraphInfo; a: Run; b?: Run; range: [number, number] | null; onRange: (r: [number, number] | null) => void; big?: boolean; onOpen: () => void }
function Card({ show, log, g, a, b, range, onRange, big, onOpen }: CardProps) {
  const [ref, seen] = useSeen(), look = useLines(), runs = b ? [a, b] : [a]
  const res = useQueries({ queries: runs.map(r => ({ queryKey: ['graph', r.id, g.id, stamp(r), !!big], queryFn: ({ signal }) => turn(() => api.graph(r.id, g.id, big && isEnsemble(r)), signal), enabled: seen || !!big, staleTime: Infinity, placeholderData: (p: Graph | undefined) => p })) }), [ga, gb] = [res[0]?.data, res[1]?.data], err = res.find(r => r.error)?.error
  const lines = useMemo(() => {
    const l: Line[] = [], la = look.graph(ga?.series ?? []), lb = look.graph(gb?.series ?? [], true), one = ga?.series.length === 1 && !!gb, band = (s: Graph['series'][number]) => (s.low && s.high ? { lo: s.low.map(v => v ?? NaN), hi: s.high.map(v => v ?? NaN) } : undefined)
    if (show !== 'both' && ga && gb) {
      const at = new Map(gb.x.map((x, i) => [x, i])), xs = ga.x.filter(x => at.has(x)), pos = new Map(ga.x.map((x, i) => [x, i]))
      ga.series.forEach((s, i) => { const o = gb.series.find(x => x.name === s.name); if (o) l.push({ id: s.name, name: s.name, color: la[i].color, dash: la[i].dash, x: xs, values: xs.map(x => { const p = s.values[pos.get(x)!], q = o.values[at.get(x)!]; if (p == null || q == null) return null; const v = show === 'diff' ? q - p : change(p, q); return Number.isFinite(v) ? v : null }) }) })
      return l
    }
    ga?.series.forEach((s, i) => l.push({ id: `a${s.name}`, name: one ? 'A' : s.name, color: one ? 'var(--a)' : la[i].color, values: s.values, x: ga.x, dash: one ? undefined : la[i].dash, group: one ? 'A' : s.name, band: band(s) }))
    gb?.series.forEach((s, i) => l.push({ id: `b${s.name}`, name: one ? 'B' : `${s.name}, B`, color: one ? 'var(--b)' : lb[i].color, values: s.values, x: gb.x, dash: one ? undefined : lb[i].dash, thin: true, group: one ? 'B' : s.name, band: band(s) }))
    return l
  }, [ga, gb, look, show])
  const delta = show !== 'both' && !!gb, height = big ? Math.max(420, innerHeight - 330) : 190
  return (
    <div className={cx('gcard', big && 'big')} ref={ref}>
      {ga ? <LineChart x={ga.x} lines={lines} log={!delta && (big ? log : ga.scale === 'log')} ends={big} format={delta ? (show === 'ratio' ? ratioText : ga.format === 'percent' ? (v, d) => signed(v, x => asPercent(x, d)) : diffText) : ga.format === 'percent' ? asPercent : undefined} height={height} range={range} onRange={onRange} label={g.title} title={<button type="button" className="lnk" title={g.what} onClick={onOpen}>{g.title}</button>} sub={delta ? `${show === 'diff' ? 'B − A' : 'Change from A to B'}${show === 'diff' && (ga.unit || g.unit) ? `, ${ga.unit || g.unit}` : ''}` : ga.unit || g.unit} tools={!big && <Btn small kind="ghost" aria-label={`Enlarge ${g.title}`} title="Enlarge" icon={<Maximize2 size={13} />} onClick={onOpen} />} dim={res[0].isPlaceholderData} />
        : <div className="gwait"><b>{g.title}</b>{err && <p className="note bad">{err.message}</p>}</div>}
    </div>
  )
}
export function Catalogue({ a, b, range, onRange }: { a: Run; b?: Run; range: [number, number] | null; onRange: (r: [number, number] | null) => void }) {
  const { data, error } = useQuery({ queryKey: ['graphs', a.id], queryFn: () => api.graphs(a.id), staleTime: Infinity, placeholderData: p => p }), [group, setGroup] = useText('cg'), [q, setQ] = useText('cq'), [open, setOpen] = useText('gid'), [showP] = useParam('gm', showC, 'both'), show = b ? showP : 'both', [logP, setLog] = useParam<boolean | null>('gl', flag as never, null)
  const groups = useMemo(() => { const m = new Map<string, number>(); for (const g of data ?? []) { const k = g.group ?? `Page ${g.page ?? 1}`; m.set(k, (m.get(k) ?? 0) + 1) } return [...m] }, [data]), w = q.toLowerCase().split(/\s+/).filter(Boolean), cur = group || (q ? '' : groups[0]?.[0] ?? '')
  const list = (data ?? []).filter(g => (!cur || cur === 'all' || (g.group ?? `Page ${g.page ?? 1}`) === cur) && w.every(x => `${g.title} ${g.group ?? ''} ${g.what ?? ''} ${g.doc ?? ''}`.toLowerCase().includes(x))), big = data?.find(g => g.id === open)
  const log = logP ?? big?.id === 'prices_log'
  if (error) return <Empty title="The graphs could not be loaded">{error.message}</Empty>
  return (
    <div className="cat">
      <nav aria-label="Graph groups"><SearchBox value={q} onChange={v => { setQ(v); if (v) setGroup(null) }} placeholder="Search graphs" />
        <button type="button" className={cx(cur === 'all' && 'on')} onClick={() => { setOpen(null); setQ(null); setGroup('all') }}>All graphs<i>{data?.length}</i></button>{groups.map(([g, n]) => <button type="button" key={g} className={cx(cur === g && 'on')} onClick={() => { setOpen(null); setQ(null); setGroup(g, true) }}>{g}<i>{n}</i></button>)}</nav>
      <div className="scroll">
        {!data && <div className="center"><Busy>Loading graphs</Busy></div>}
        {big && <section className="bigwrap"><div className="row gbar"><Btn small kind="ghost" icon={<X size={14} />} onClick={() => setOpen(null, true)}>Back to all</Btn>{show === 'both' && <Tick checked={log} onChange={v => setLog(v)}>Logarithmic</Tick>}</div><Card show={show} log={log} g={big} a={a} b={b} range={range} onRange={onRange} big onOpen={() => setOpen(null, true)} />{(big.what || big.look) && <div className="about">{big.what && <p>{big.what}</p>}{big.look && <p><b>How to read it.</b> {big.look}</p>}</div>}</section>}
        {!big && <div className="gcards">{list.map(g => <Card key={g.id} show={show} log={false} g={g} a={a} b={b} range={range} onRange={onRange} onOpen={() => setOpen(g.id, true)} />)}</div>}
        {data && !list.length && !big && <Nothing what="graph" q={q} onClear={() => setQ(null)} />}
      </div>
    </div>
  )
}
