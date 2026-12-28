import { AppWindow, Box, Building2, CalendarClock, FileCode2, Gavel, KeyRound, Layers, type LucideIcon, Puzzle, Split, SquareFunction, Type, Zap } from 'lucide-react'
import type { Class, Code, File, Fn, Key, System } from '../../lib/code'
import { selOf } from '../../lib/code'
import { link, setParams } from '../../state/router'
import { cx } from '../../ui/base'
import './chips.css'

export type Thing = Key | Fn | Class | System | File
/** Opens something of the code in the panel at the side, at its first part. It stays in the history, so "back" works. */
export const open = (x: Thing) => setParams({ see: selOf(x), xi: null }, true)
const press = (x: Thing) => (e: React.MouseEvent) => { if (e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); e.stopPropagation(); open(x) }
/** What a link needs to open something at the side, and to show its card when the pointer rests on it (Cards.tsx). */
export const to = (x: Thing) => ({ href: link('code', '', { see: selOf(x), xi: null }), onClick: press(x), 'data-sel': selOf(x) })

/** A key by its name in plain words; the name in the script stands on its card, or beside it with `raw`, or instead of it with `named`. */
export const KeyChip = ({ k, raw, note, named, dim }: { k: Key; raw?: boolean; note?: string; named?: boolean; dim?: boolean }) => <a className={cx('chip-k', named && 'named', dim && 'dim2')} {...to(k)}>{named ? k.name : k.label || k.name}{raw && !named && k.label && <code>{k.name}</code>}{note && <i>{note}</i>}</a>
export const FnChip = ({ f, note }: { f: Fn; note?: string }) => <a className={cx('chip-f', `kind-${f.kind}`)} {...to(f)}>{f.name}{note && <i>{note}</i>}</a>
export const ClassChip = ({ c, note }: { c: Class; note?: string }) => <a className="chip-c" {...to(c)}>{c.name}{note && <i>{note}</i>}</a>
export const SystemChip = ({ s, note }: { s: System; note?: string }) => <a className="chip-s" {...to(s)}>{s.name}{note && <i>{note}</i>}</a>
export const FileChip = ({ f, note }: { f: File; note?: string }) => <a className="chip-d" {...to(f)}>{f.path.split('/').pop()}{note && <i>{note}</i>}</a>

const ICONS: Record<string, LucideIcon> = { key: KeyRound, class: Box, system: Layers, file: FileCode2, effect: SquareFunction, trigger: Split, event: Zap, decision: Gavel, text: Type, interface: AppWindow, on_action: CalendarClock, building: Building2 }
/** One sign per kind of thing, the same everywhere on the page. title: says the kind where no word does. */
export const KindIcon = ({ kind, size = 14, title }: { kind: string; size?: number; title?: string }) => { const I = ICONS[kind] ?? Puzzle, i = <I size={size} className="kico" aria-hidden />; return title ? <span className="kico-t" role="img" aria-label={title} title={title}>{i}</span> : i }

/** What every tab of the page gets. */
export interface TabProps { code: Code; /** What is open at the side, '' = nothing. */ sel: string; /** The version, a source id. */ gitRef: string }
