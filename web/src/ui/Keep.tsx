import { parse, refs } from '../lib/expr'
import type { Side } from '../state/data'
import { draft, recordAlso } from '../state/draft'
import { go } from '../state/router'
import { toast } from '../state/store'

/** Keys of a formula whose course a run did not keep. */
export function missing(expr: string, s: Side | undefined): string[] {
  if (!s?.kept) return []
  try { return [...new Set(refs(parse(expr)).map(r => r.name))].filter(k => s.province.has(k) && !s.kept!.has(k)) } catch { return [] }
}
/** Only about 45 values are kept over the iterations. Here one says which others he wants from the next run on. */
export function KeepCourse({ expr, side }: { expr: string; side: Side | undefined }) {
  const keys = missing(expr, side), also = draft.use(s => s.also), have = keys.every(k => also?.includes(k))
  if (!keys.length) return null
  if (side?.run.save) return <p className="hintline">A save knows this only for its own date.</p>
  if (side?.run.ingame) return <p className="hintline">A sim of the game has nothing over time: only its end is known.</p>
  return <p className="hintline keep"><span>{keys.join(', ')} {keys.length > 1 ? 'were' : 'was'} only kept for the end of this run, so there is no graph over time. {have ? 'Your next runs keep it.' : <button type="button" className="lnk" onClick={() => { recordAlso(keys); toast(`Your next runs keep ${keys.join(', ')} over time`, 'ok', { label: 'Build', run: () => go('build') }) }}>Keep it in the next runs</button>}</span></p>
}
