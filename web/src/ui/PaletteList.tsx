import { Eye } from 'lucide-react'
import { cssGradient, DIVERGING, diverges, isOwn, palette, SEQUENTIAL } from '../lib/palettes'
import { labelOf } from '../lib/scheme'
import { type Eye as Sees, faults, hardFor, markFor, safeFor } from '../lib/sight'
import { colours } from '../state/colours'
import { isDark } from '../state/store'
import { cx } from './base'
import './colours.css'

/** Who can read these colours, in words, behind every entry. Measured, not claimed; the whole sentence on hover. */
export function Mark({ f }: { f: Sees[] }) {
  const all = !f.length, safe = safeFor(f)
  return <small className={cx('eye', all && 'all', !safe && 'none')} title={[safe && !all && `${safe[0].toUpperCase()}${safe.slice(1)}.`, all ? 'Easy to tell apart with red-green and with blue-yellow blindness.' : hardFor(f)].filter(Boolean).join(' ')}>{all && <Eye size={13} aria-hidden />}{markFor(f)}</small>
}
function PaletteRow({ name, on, onPick }: { name: string; on: boolean; onPick: () => void }) {
  const own = colours.use(s => s.own), dark = isDark()
  return <button type="button" role="radio" aria-checked={on} className={cx('palrow', on && 'on')} onClick={onPick}><i style={{ background: cssGradient(palette(name, dark)) }} /><span>{labelOf(name, own)}</span><Mark f={faults(name)} /></button>
}
/** All palettes, in each group first those that everybody can read. d: for differences, s: for plain values. */
export function PaletteList({ first, only, value, onPick }: { first: 'd' | 's'; /** Leaves the other kind out. */ only?: boolean; value: string; onPick: (name: string) => void }) {
  const own = colours.use(s => s.own), mine = own.map(o => o.code).filter(c => !only || (diverges(c) ? 'd' : 's') === first), readable = (l: string[]) => ['colour-blind safe', 'red-green safe', 'blue-yellow safe', 'not colour-blind safe'].flatMap(m => l.filter(n => markFor(faults(n)) === m))
  const d: [string, string[]] = ['Two sides', readable(DIVERGING)], s: [string, string[]] = ['From low to high', readable(SEQUENTIAL)], groups = [...(first === 'd' ? [d, s] : [s, d]).slice(0, only ? 1 : 2), ['Your own', isOwn(value) && !mine.includes(value) ? [...mine, value] : mine] as [string, string[]]].filter(g => g[1].length)
  return <div role="radiogroup" aria-label="Palette" className="pallist">{groups.map(([t, l]) => <div key={t}>{groups.length > 1 && !(only && t !== 'Your own') && <h3>{t}</h3>}{l.map(n => <PaletteRow key={n} name={n} on={n === value} onPick={() => onPick(n)} />)}</div>)}</div>
}
