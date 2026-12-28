import { CircleHelp } from 'lucide-react'
import { explain } from './Wiki'

/** A small "?" that opens the page which explains this part. */
export const HelpLink = ({ page, what, at }: { page: string; what: string; /** The heading on the page. */ at?: string }) => <button type="button" className="btn ghost small square helplink" onClick={e => { e.preventDefault(); e.stopPropagation(); explain(page, at) }} title={`Explained: ${what}`} aria-label={`Explained: ${what}`}><CircleHelp size={15} aria-hidden /></button>
