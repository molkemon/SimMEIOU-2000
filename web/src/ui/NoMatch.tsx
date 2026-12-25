import { CircleHelp } from 'lucide-react'
import type { Hint } from '../lib/nomatch'

/** Below a filter that finds nothing: why, and the filter that was probably meant. */
export function NoMatch({ hint, onUse }: { hint?: Hint; onUse: (filter: string) => void }) {
  if (!hint) return null
  return <p className="note nomatchhint" role="status"><CircleHelp size={14} aria-hidden /><span>{hint.text}{hint.fix && <> <button type="button" className="lnk" onClick={() => onUse(hint.fix!)}>Use {hint.fix}</button></>}</span></p>
}
