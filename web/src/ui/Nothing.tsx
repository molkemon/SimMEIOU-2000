import type { ReactNode } from 'react'

/** Says that a search or filter found nothing, always in the same words, at the top left of the list, and always with the way out. what: "run", "knob" ... */
export function Nothing({ what, q, onClear, children, clear = 'Clear the search' }: { what: string; /** What was typed. */ q?: string; onClear?: () => void; /** What would help. */ children?: ReactNode; clear?: string }) {
  const t = q?.trim()
  return <div className="nothing" role="status"><p>No {what} fits{t ? <> <b>“{t}”</b></> : ' what is chosen'}.</p>{children && <p>{children}</p>}{onClear && <p><button type="button" className="lnk" onClick={onClear}>{clear}</button></p>}</div>
}
