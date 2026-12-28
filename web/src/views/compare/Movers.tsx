import { useMemo } from 'react'
import { fmt, signed, signedPct } from '../../lib/format'
import { cssAt } from '../../lib/palettes'
import { useDiffPalette } from '../../state/colours'
import { change, type Mover, movers } from '../../lib/movers'
import { NOISE, SIGNAL_HINT } from '../../lib/signal'
import type { Rows } from '../../state/data'
import { cx } from '../../ui/base'
import type { NoiseMode } from '../../ui/Noise'

interface Props { /** Of the measure: a percentage changes in points. */ unit?: string; rows: Rows; a: Float64Array; b: Float64Array; by: 'diff' | 'ratio'; sig: Uint8Array | null; noise: NoiseMode; onOpen: (i: number) => void }
/** Largest changes in both directions, as bars from a common middle. */
export function Movers({ unit, rows, a, b, by, sig, noise, onOpen }: Props) {
  const pal = useDiffPalette(), m = useMemo(() => movers(a, b, by, i => !(noise === 'hide' && sig?.[i] === NOISE)), [a, b, by, sig, noise])
  const row = ({ i, d }: Mover, first: string, second: string, bar = true) => (
    <li key={i} className={cx(noise === 'fade' && sig?.[i] === NOISE && 'faint')}>
      <button type="button" className={cx(!bar && 'nobar')} title={`${rows.names[i]}: ${fmt(a[i], 4)} to ${fmt(b[i], 4)}. ${SIGNAL_HINT[sig?.[i] ?? 0]}. Click to see it on the map.`} onClick={() => onOpen(i)}><span>{rows.names[i]}</span>{bar && <i><u style={{ width: `${(100 * Math.abs(d)) / m.max}%`, background: cssAt(pal, d < 0 ? 0.08 : 0.92) }} /></i>}<b>{first}</b><small>{second}</small></button>
    </li>
  )
  const list = (l: Mover[], neg: boolean, title: string) => (
    <div><h3>{title}</h3>
      <ul className={cx('movers', neg && 'neg')}>
        {l.map(x => { const p = signedPct(change(a[x.i], b[x.i])), v = signed(b[x.i] - a[x.i]); return unit === '%' ? row(x, v, `to ${fmt(b[x.i])}`) : by === 'diff' ? row(x, v, p) : row(x, p, v) })}
        {!l.length && <li className="hintline">{noise === 'hide' && sig ? 'Nothing beyond the noise' : 'None'}</li>}
      </ul>
    </div>
  )
  const more = (l: Mover[], total: number, title: string, hint: string) => total > 0 && (
    <div className="small"><h3>{title}{total > l.length && <small> {total} in all, these changed most</small>}</h3><p className="hintline">{hint}</p>
      <ul className="movers">{l.map(x => row(x, `${fmt(a[x.i])} → ${fmt(b[x.i])}`, a[x.i] ? signedPct(change(a[x.i], b[x.i])) : 'new', false))}</ul></div>
  )
  return (
    <div className="mv2">{list(m.up, false, 'Higher in B')}{list(m.down, true, 'Lower in B')}
      {more(m.faint, m.faintTotal, 'From almost nothing', `Below ${fmt(m.limit)} in A, a hundredth of what is usual. A large percentage says little there, so look at the values.`)}
      {more(m.born, m.bornTotal, 'From nothing', '0 in A: there is no percentage.')}</div>
  )
}
