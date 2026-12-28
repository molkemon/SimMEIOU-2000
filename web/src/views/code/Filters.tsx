import { SlidersHorizontal } from 'lucide-react'
import { type ReactNode, useMemo, useState } from 'react'
import type { Code } from '../../lib/code'
import { find, FN, type Found, type Index, isFnKind, ONLY, ROLES, SCOPE_NAMES, sift, sortRows, NO_FILTER } from '../../lib/codesearch'
import { cx, SearchBox, Tick } from '../../ui/base'
import { list as listC } from '../../lib/url'
import { kindMany, kindName } from './Cards'
import { KindIcon } from './chips'
import { ask, FUNCTION, P, useSearch } from './state'
import { arrows, Chosen, Menu, Tabs } from './ui'

interface Choice { id: string; label: string; n: number; icon?: ReactNode; hint?: string }
const num = (n: number) => n.toLocaleString('en-US'), cap = (s: string) => s.replace(/^./, c => c.toUpperCase())
type Group = 'only' | 'kind' | 'system' | 'scope' | 'cls' | 'role' | 'file' | 'touch' | 'call'
const GROUPS: { id: Group; label: string; hint?: string }[] = [{ id: 'only', label: 'Only show' }, { id: 'kind', label: 'Kind' }, { id: 'system', label: 'Part of the mod' }, { id: 'scope', label: 'Scope' }, { id: 'cls', label: 'Class' }, { id: 'role', label: 'Role of the key' }, { id: 'file', label: 'File' }, { id: 'touch', label: 'Touches the key' }, { id: 'call', label: 'Calls the function' }]
const LABEL = Object.fromEntries(GROUPS.map(g => [g.id, g.label])) as Record<Group, string>
const PLAIN = ['key', FN, 'class', 'file']

/** The choices of one filter, with how many each would show. */
function Choices({ choices, chosen, onChange, search }: { choices: Choice[]; chosen: string[]; onChange: (v: string[]) => void; search: boolean }) {
  const [q, setQ] = useState(''), w = q.toLowerCase().split(/\s+/).filter(Boolean), list = choices.filter(c => (c.n > 0 || chosen.includes(c.id)) && w.every(x => `${c.label} ${c.id}`.toLowerCase().includes(x)))
  return <>
    {search && <SearchBox value={q} onChange={setQ} placeholder={`Find in ${num(choices.filter(c => c.n > 0).length)}`} onKeyDown={e => { if (e.key === 'Enter' && list[0]) { onChange([...new Set([...chosen, list[0].id])]); setQ('') } }} />}
    <div className="cs-list1">{list.slice(0, 200).map(c => <Tick key={c.id} checked={chosen.includes(c.id)} title={c.hint} onChange={v => onChange(v ? [...chosen, c.id] : chosen.filter(x => x !== c.id))}><span>{c.icon}{c.label}</span><em>{num(c.n)}</em></Tick>)}{!list.length && <p>Nothing found.</p>}{list.length > 200 && <p>{num(list.length - 200)} more, type to find them.</p>}</div>
  </>
}
/** "Touches a key", "calls a function": the thing is searched for by name. */
function Named({ ix, value, of, onChange }: { ix: Index; value: string; of: 'key' | 'fn'; onChange: (v: string) => void }) {
  const [q, setQ] = useState(''), [at, setAt] = useState(0)
  const hits = useMemo(() => { if (!q.trim()) return []; const h = find(ix, q), f = sift(ix, h, NO_FILTER); return sortRows(ix, f.rows.filter(i => ix.rows[i].t === of), h, []).slice(0, 40).map(i => ix.rows[i]) }, [ix, q, of]), take = (v: string) => { onChange(v); setQ('') }
  return <>
    <SearchBox autoFocus value={q} onChange={v => { setQ(v); setAt(0) }} placeholder={of === 'key' ? 'Which key' : 'Which function'} onKeyDown={e => { if (e.key === 'Enter' && hits[at]) take(hits[at].name); else if (e.key === 'ArrowDown') { e.preventDefault(); setAt(i => Math.min(hits.length - 1, i + 1)) } else if (e.key === 'ArrowUp') { e.preventDefault(); setAt(i => Math.max(0, i - 1)) } }} />
    <div className="cs-list1 names" role="listbox">{hits.map((r, i) => <button type="button" role="option" key={`${r.kind}${r.name}`} aria-selected={i === at} onPointerMove={() => setAt(i)} onClick={() => take(r.name)}>{of === 'key' ? <b>{r.label || r.name}</b> : null}<code>{r.name}</code></button>)}{!!q.trim() && !hits.length && <p>Nothing found for “{q.trim()}”.</p>}
      {!q.trim() && <p>{of === 'key' ? 'Shows every function that writes or reads this key.' : 'Shows everything that calls this function.'}{value && <> Now: <code>{value}</code></>}</p>}</div>
  </>
}

/** Kinds as tabs. Every single kind of function stands in the filters. */
export function KindTabs({ found }: { found: Found }) {
  const { f } = useSearch(), c = found.counts.kind, fns = [...c].reduce((a, [k, n]) => a + (isFnKind(k) ? n : 0), 0), one = !f.kind.length ? '' : f.kind.every(k => k === FN || isFnKind(k)) ? FN : f.kind.length === 1 ? f.kind[0] : '?'
  return <Tabs label="What to show" value={one} onChange={v => ask({ kind: v || null }, true)} options={[{ id: '', label: 'Everything', n: found.all }, { id: 'key', label: 'Keys', n: c.get('key') ?? 0, title: 'Numbers the script remembers for a province or a country' }, { id: FN, label: 'Functions', n: fns, title: `${FUNCTION}. Texts, windows and the like stand here too` }, { id: 'class', label: 'Classes', n: c.get('class') ?? 0, title: 'Keys that belong together' }, { id: 'file', label: 'Files', n: c.get('file') ?? 0 }]} />
}
const useChoices = (code: Code, found: Found) => useMemo(() => {
  const c = found.counts, by = (m: Map<string, number>, l: Omit<Choice, 'n'>[], sort = true): Choice[] => { const o = l.map(x => ({ ...x, n: m.get(x.id) ?? 0 })); return sort ? o.sort((a, b) => b.n - a.n) : o }
  return {
    only: by(c.only, ONLY.map(o => ({ id: o.id, label: o.label, hint: o.hint })), false), kind: by(c.kind, [...new Set([...c.kind.keys()])].map(k => ({ id: k, label: cap(kindMany(k)), icon: <KindIcon kind={k} /> }))),
    system: by(c.system, code.systems.map(s => ({ id: s.id, label: s.name, hint: s.text }))), scope: by(c.scope, Object.entries(SCOPE_NAMES).map(([id, label]) => ({ id, label }))), cls: by(c.cls, code.classes.map(x => ({ id: x.id, label: x.name, hint: x.text }))),
    role: by(c.role, Object.entries(ROLES).map(([id, r]) => ({ id, label: r.name, hint: r.text }))), file: by(c.file, [...code.files, ...code.made].map(x => ({ id: x.path, label: x.path.split('/').pop()!, hint: [x.path, x.text].filter(Boolean).join('\n') }))),
  }
}, [code, found])
/** All filters behind one button: their names at the left, the choices of one at the right. */
export function FilterMenu({ code, ix, found }: { code: Code; ix: Index; found: Found }) {
  const { f } = useSearch(), on = GROUPS.some(g => (g.id === 'kind' ? f.kind.some(k => !PLAIN.includes(k)) : f[g.id].length > 0))
  return <Menu label="Filters" width={720} on={on} icon={<SlidersHorizontal size={14} aria-hidden />} className="cs-filter"><Panel code={code} ix={ix} found={found} /></Menu>
}
function Panel({ code, ix, found }: { code: Code; ix: Index; found: Found }) {
  const { f } = useSearch(), [at, setAt] = useState<Group>('only'), l = useChoices(code, found), put = (k: keyof typeof P, v: string[]) => ask({ [k]: listC.write(v) || null }, true), say = sayer(code)
  return (
    <div className="cs-two">
      <div className="cs-names" role="tablist" aria-orientation="vertical" aria-label="Filters" onKeyDown={arrows}>{GROUPS.map(g => { const v = f[g.id], shown = typeof v === 'string' ? v && say(g.id, v) : v.filter(x => g.id !== 'kind' || !PLAIN.includes(x)).map(x => say(g.id, x)).join(', '); return <button type="button" role="tab" key={g.id} aria-selected={at === g.id} tabIndex={at === g.id ? 0 : -1} data-first={at === g.id || undefined} onClick={() => setAt(g.id)}><span>{g.label}</span>{shown && <b>{shown}</b>}</button> })}</div>
      <div className={cx('cs-side')} role="tabpanel" aria-label={LABEL[at]}>{at === 'touch' || at === 'call' ? <Named key={at} ix={ix} of={at === 'touch' ? 'key' : 'fn'} value={f[at]} onChange={v => ask({ [at]: v || null, ...(v && f.kind.length > 0 && !f.kind.some(k => k === FN || isFnKind(k)) && { kind: null }) }, true)} />
        : <Choices key={at} choices={l[at]} chosen={f[at]} search={at === 'cls' || at === 'file'} onChange={v => put(at, at === 'kind' ? v.filter(k => k !== FN) : v)} />}</div>
    </div>
  )
}
const sayer = (code: Code) => (g: Group, id: string): string => (g === 'only' ? ONLY.find(o => o.id === id)?.label ?? id : g === 'kind' ? cap(id === FN ? 'functions' : id === 'key' || id === 'class' || id === 'file' || id === 'system' ? kindMany(id) : kindMany(id)) : g === 'system' ? code.system.get(id)?.name ?? id : g === 'scope' ? SCOPE_NAMES[id] ?? id : g === 'cls' ? code.cls.get(id)?.name ?? id : g === 'role' ? ROLES[id]?.name ?? kindName(id) : g === 'file' ? id.split('/').pop()! : g === 'touch' ? code.key.get(id)?.label || id : id)
/** What is chosen beside the kinds that have a tab. */
export function ChosenFilters({ code }: { code: Code }) {
  const { f } = useSearch(), say = sayer(code), none = Object.fromEntries(Object.keys(P).filter(k => k !== 'q').map(k => [k, null]))
  const list = GROUPS.flatMap(g => { const v = f[g.id], l = typeof v === 'string' ? (v ? [v] : []) : g.id === 'kind' && v.length === 1 && PLAIN.includes(v[0]) ? [] : v; return l.map(x => ({ id: g.id + x, label: g.id === 'only' ? say(g.id, x) : g.label, ...(g.id !== 'only' && { value: say(g.id, x) }), title: g.id === 'only' ? ONLY.find(o => o.id === x)?.hint : g.id === 'touch' || g.id === 'file' ? x : undefined, onRemove: () => ask({ [g.id]: typeof v === 'string' ? null : listC.write(v.filter(y => y !== x)) || null }, true) })) })
  return <Chosen list={list} onClear={() => ask(none, true)} />
}
