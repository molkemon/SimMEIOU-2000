import { useMemo } from 'react'
import { number } from '../lib/url'
import { useAllKeys, useSide, useWorld } from '../state/data'
import { go, useLoc, useParam } from '../state/router'
import { Btn, Busy, Empty, Num } from '../ui/base'
import { NoRun } from '../ui/Blank'
import { HelpLink } from '../ui/HelpLink'
import { useSides } from '../ui/Slots'
import { Catalogue } from './charts/Catalogue'
import { Own } from './charts/Own'

export default function ChartsView() {
  const ids = useSides(), sa = useSide(ids.a), sb = useSide(ids.b), a = sa?.run.ingame && sb && !sb.run.ingame ? sb : sa, b = sb === a || sb?.run.ingame ? undefined : sb, { arg, params } = useLoc(), ref = a?.run.ref ?? '', list = useAllKeys(ref), keys = useMemo(() => new Map(list.map(k => [k.key, k])), [list]), world = useWorld(ref).data, sides = useMemo(() => ({ a, b }), [a, b])
  const [from, setFrom] = useParam<number | null>('x0', number as never, null), [to, setTo] = useParam<number | null>('x1', number as never, null), [iter, setIter] = useParam<number | null>('it', number as never, null), last = Math.max(a?.run.iter ?? 0, b?.run.iter ?? 0), range = useMemo<[number, number] | null>(() => (from != null || to != null ? [from ?? 0, to ?? last] : null), [from, to, last])
  const onRange = (r: [number, number] | null) => { setFrom(r ? r[0] : null); setTo(r ? r[1] : null) }, own = arg === 'own', still = own && ['scatter', 'dist', 'rank'].includes(params.ct)
  if (!ids.a) return <NoRun>The graphs show how the world of a run came about.</NoRun>
  if (!a) return <main className="center"><Empty title="A moment"><Busy>The graphs appear as soon as the run has a few iterations</Busy></Empty></main>
  if (a.run.save) return <main className="center"><Empty title="No curves for a saved game">A save knows its numbers only for its own date. Its past borders are on the map, under the years at the bottom.</Empty></main>
  if (a.run.ingame) return <main className="center"><Empty title="No curves for a sim of the game">The committed files hold only the end state of the world. Compare it on the map, in Tables or in Compare.</Empty></main>
  return (
    <main className="charts">
      <div className="bbar">
        <div className="tabs" role="tablist"><button type="button" role="tab" aria-selected={!own} onClick={() => go('charts')}>MEIOU's graphs</button><button type="button" role="tab" aria-selected={own} onClick={() => go('charts', 'own')}>Own chart</button></div>
        {still ? <div className="rng"><span>At iteration</span><Num label="At iteration" value={iter ?? last} min={0} max={last} step={10} width={64} onChange={v => setIter(v >= last ? null : v)} /></div> : <div className="rng"><span>Iterations</span><Num label="From iteration" value={range?.[0] ?? 0} min={0} max={last} width={56} onChange={v => onRange([v, range?.[1] ?? last])} /><span>to</span><Num label="To iteration" value={range?.[1] ?? last} min={1} max={last} width={56} onChange={v => onRange([range?.[0] ?? 0, v])} />{[['All', null], ['Without the first 50', [50, last]], ['Last 100', [Math.max(0, last - 100), last]]].map(([n, r]) => <button type="button" key={n as string} className={`pill${JSON.stringify(range) === JSON.stringify(r) ? ' on' : ''}`} onClick={() => onRange(r as [number, number] | null)}>{n as string}</button>)}</div>}
        {range && !still && <Btn small kind="ghost" onClick={() => onRange(null)}>Show all</Btn>}
        <HelpLink page="Charts-and-graphs" what="charts and MEIOU's graphs" />
      </div>
      {own ? <Own world={world} keys={keys} list={list} sides={sides} iter={iter} range={range} onRange={onRange} /> : <Catalogue a={a.run} b={b?.run} range={range} onRange={onRange} />}
    </main>
  )
}
