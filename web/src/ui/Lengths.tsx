import { TriangleAlert } from 'lucide-react'
import type { Run } from '../api/types'
import { lengths, lengthsText } from '../lib/lengths'
import { Btn, cx } from './base'

export { alike, lengths, lengthsText } from '../lib/lengths'

/**
 * Says that run A and run B are shown at different iterations, with the way out of it. Nothing when they are at the same one, when one still runs or is a saved game.
 * iter and onIter: the iteration of the page (address parameter `it`, null for the end). small: one line for a narrow place.
 */
export function LengthNote({ a, b, iter, onIter, small }: { a?: Run; b?: Run; iter: number | null; onIter: (iter: number) => void; small?: boolean }) {
  const l = lengths(a, b, iter)
  if (!l?.uneven || l.going) return null
  return (
    <div className={cx('note warn uneven', small && 'small')} role="note"><TriangleAlert size={15} aria-hidden /><div>
      <b>{small ? `${lengthsText(l)}.` : `Different lengths: A is shown at iteration ${l.a}, B at ${l.b}.`}</b> {!small && <span>Prices go on moving, so these do not compare. </span>}
      <Btn small title={`Shows the values of iteration ${l.common} for both runs. Values that are only kept for the end are not there`} onClick={() => onIter(l.common)}>{small ? `Compare at ${l.common}` : `Compare both at iteration ${l.common}`}</Btn></div></div>
  )
}
