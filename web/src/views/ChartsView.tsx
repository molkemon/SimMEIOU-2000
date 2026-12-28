import { useIsFetching } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { useMemo } from 'react'
import { number } from '../lib/url'
import { useAllKeys, useSide, useWorld } from '../state/data'
import { go, useLoc, useParam } from '../state/router'
import { Btn, Busy, Empty, Num, Seg } from '../ui/base'
import { NoRun } from '../ui/Blank'
import { HelpLink } from '../ui/HelpLink'
import { useSides } from '../ui/Slots'
import { Catalogue, showC } from './charts/Catalogue'
import { Own } from './charts/Own'
import { Bar, Gap, Menu, MenuItem, MenuRow, Tabs } from './code/ui'
import './charts/charts.css'

export default function ChartsView() {
  const ids = useSides(), sa = useSide(ids.a), sb = useSide(ids.b), a = sa?.run.ingame && sb && !sb.run.ingame ? sb : sa, b = sb === a || sb?.run.ingame ? undefined : sb, { arg, params } = useLoc(), ref = a?.run.ref ?? '', list = useAllKeys(ref), keys = useMemo(() => new Map(list.map(k => [k.key, k])), [list]), world = useWorld(ref).data, sides = useMemo(() => ({ a, b }), [a, b])
  const [from, setFrom] = useParam<number | null>('x0', number as never, null), [to, setTo] = useParam<number | null>('x1', number as never, null), [iter, setIter] = useParam<number | null>('it', number as never, null), last = Math.max(a?.run.iter ?? 0, b?.run.iter ?? 0), range = useMemo<[number, number] | null>(() => (from != null || to != null ? [from ?? 0, to ?? last] : null), [from, to, last])
  const onRange = (r: [number, number] | null) => { setFrom(r ? r[0] : null); setTo(r ? r[1] : null) }, own = arg === 'own', still = own && ['scatter', 'dist', 'rank'].includes(params.ct), [show, setShow] = useParam('gm', showC, 'both'), reading = useIsFetching({ queryKey: ['graph'] })
  if (!ids.a) return <NoRun>The graphs show how the world of a run came about.</NoRun>
  if (!a) return <main className="center"><Empty title="A moment"><Busy>The graphs appear as soon as the run has a few iterations</Busy></Empty></main>
  if (a.run.save) return <main className="center"><Empty title="No curves for a saved game">A save knows its numbers only for its own date. Its past borders are on the map, under the years at the bottom.</Empty></main>
  if (a.run.ingame) return <main className="center"><Empty title="No curves for a sim of the game">The committed files hold only the end state of the world. Compare it on the map, in Tables or in Compare.</Empty></main>
  return (
    <main className="charts">
      <Bar label="Charts">
        <Tabs label="Kind of charts" value={own ? 'own' : 'meiou'} onChange={v => go('charts', v === 'own' ? 'own' : '')} options={[{ id: 'meiou', label: 'MEIOU’s graphs' }, { id: 'own', label: 'Own chart' }]} />
        {!own && b && <><Seg small label="What the graphs show" value={show} onChange={v => setShow(v)} options={[{ id: 'both', label: 'A and B' }, { id: 'diff', label: 'B − A' }, { id: 'ratio', label: 'Change %' }]} /><small>{show === 'both' ? 'Strong lines are A, thin dotted ones B.' : 'Above 0: higher in B.'}</small></>}
        {!own && reading > 0 && <span className="reading"><Busy>Reading {reading} graph{reading > 1 ? 's' : ''}</Busy></span>}
        <Gap />
        {still ? <div className="rng"><span>At iteration</span><Num label="At iteration" value={iter ?? last} min={0} max={last} step={10} width={64} onChange={v => setIter(v >= last ? null : v)} /></div> : <>
          {range && <Btn small kind="ghost" icon={<X size={13} />} onClick={() => onRange(null)}>Show all</Btn>}
          <Menu label={range ? `Iterations ${range[0]} to ${range[1]}` : 'All iterations'} on={!!range} width={280} title="Which part of the run the graphs show">
            {([['All iterations', null], ['Without the first 50', [50, last]], ['Last 100', [Math.max(0, last - 100), last]]] as [string, [number, number] | null][]).map(([n, r]) => <MenuItem key={n} on={JSON.stringify(range) === JSON.stringify(r)} onClick={() => onRange(r)}>{n}</MenuItem>)}
            <MenuRow label="From"><Num label="From iteration" value={range?.[0] ?? 0} min={0} max={last} width={56} onChange={v => onRange([v, range?.[1] ?? last])} /><span>to</span><Num label="To iteration" value={range?.[1] ?? last} min={1} max={last} width={56} onChange={v => onRange([range?.[0] ?? 0, v])} /></MenuRow>
            <p className="hintline">Or drag over a graph. A double click shows all.</p>
          </Menu></>}
        <HelpLink page="Charts-and-graphs" what="charts and MEIOU's graphs" />
      </Bar>
      {own ? <Own world={world} keys={keys} list={list} sides={sides} iter={iter} range={range} onRange={onRange} /> : <Catalogue a={a.run} b={b?.run} range={range} onRange={onRange} />}
    </main>
  )
}
