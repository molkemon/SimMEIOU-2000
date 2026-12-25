import { BookOpenText, ExternalLink } from 'lucide-react'
import type { HistoryRow, HistorySource, Observation } from '../api/types'
import { scaled, signedPct } from '../lib/format'
import { CONFIDENCE, VERDICT } from '../state/history'
import { Badge, cx } from './base'

/** The best estimate with its range, in one unit: 45 million (20 to 90). */
export function Range({ o }: { o: Observation }) {
  const u = scaled([o.best, o.low, o.high], o.unit, 3), span = o.low != null && o.high != null && (o.low !== o.high || o.best == null)
  return <>{o.best != null && <b>{u.f(o.best)}</b>}{o.best == null && span && <b>{u.f(o.low)} to {u.f(o.high)}</b>}{u.unit && <small> {u.unit}</small>}{o.best != null && span && <small> ({u.f(o.low)} to {u.f(o.high)})</small>}</>
}
/** Notes and bases of the collection are written for its checks: as words for people. */
const BASIS: Record<string, string> = { borders: 'borders as of', plague_before: 'before the plague', plague_after: 'after the plague', plague_unknown: 'before or after the plague: not known', abs: 'absolute number', rel: 'against', share: 'share of' }
const said = (t: string) => t.split(/[;,]\s*/).map(p => { const [k, ...v] = p.split(/[=:]\s*/); return v.length ? `${BASIS[k.trim()] ?? k.replace(/_/g, ' ')} ${v.join(' ').replace(/_/g, ' ')}` : BASIS[p.trim()] ?? p.replace(/_/g, ' ') }).join(', ')
export const VerdictMark = ({ r }: { r: HistoryRow }) => <span className={cx('vm', r.verdict)} title={r.reason ?? VERDICT[r.verdict].hint}><i style={{ background: VERDICT[r.verdict].color }} />{VERDICT[r.verdict].word}{r.ratio != null && r.verdict !== 'not_comparable' && <small> {signedPct(r.ratio - 1)}</small>}</span>
/** Where a number comes from, always complete. */
export function Cite({ o, sources, short }: { o: Observation; sources: Map<string, HistorySource>; short?: boolean }) {
  const s = sources.get(o.source), link = s?.url && /^https?:\/\//.test(s.url) ? s.url : ''
  return (
    <div className={cx('cite', short && 'short')}>
      <p><BookOpenText size={13} aria-hidden /><span>{s ? [s.authors, s.year && `(${s.year})`].filter(Boolean).join(' ') : ''} <b>{s?.title ?? o.source}</b>{o.locator && `, ${o.locator}`}{link && <> <a href={link} target="_blank" rel="noreferrer noopener" aria-label="Open the source"><ExternalLink size={12} /></a></>}</span></p>
      {!short && <p className="row"><Badge title={CONFIDENCE[o.confidence]}>Confidence {o.confidence}</Badge>{o.method && <Badge>{o.method.replace(/_/g, ' ')}</Badge>}{o.basis && <small>{said(o.basis)}</small>}</p>}
      {!short && o.note && <p><small>{o.note}</small></p>}{!short && s?.note && <p><small>{s.note}</small></p>}
    </div>
  )
}
