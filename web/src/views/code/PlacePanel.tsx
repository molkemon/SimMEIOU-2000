import { Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { type File, type Fn, isWrite, type Key, type System } from '../../lib/code'
import { madeSay, ms, perYear, SCOPE_NAMES } from '../../lib/codesearch'
import { Btn } from '../../ui/base'
import { count, kindCount } from './Cards'
import { ClassChip, FileChip, FnChip, KeyChip, SystemChip } from './chips'
import { Mistakes, type PanelProps, Part, Parts } from './Detail'
import { only } from './state'
import { about } from './ui'

interface Shared { s: System; keys: Key[] }
/** Keys that cross the border of a part: written here and read elsewhere, or the other way round. */
function borders(fns: Fn[], own: System): { gives: Shared[]; takes: Shared[] } {
  const here = new Set(fns), seen = new Map<Key, { w: boolean; r: boolean }>()
  for (const f of fns) for (const t of f.touches) { const o = seen.get(t.key) ?? { w: false, r: false }; if (isWrite(t.op)) o.w = true; else o.r = true; seen.set(t.key, o) }
  const gives = new Map<System, Map<Key, number>>(), takes = new Map<System, Map<Key, number>>(), put = (m: typeof gives, s: System, k: Key) => { let l = m.get(s); if (!l) m.set(s, (l = new Map())); l.set(k, (l.get(k) ?? 0) + 1) }
  for (const [k, o] of seen) {
    if (k.field?.role === 'scratch' || k.cls?.scope === 'scratch') continue
    for (const t of k.touches) if (!here.has(t.fn) && t.fn.system !== own) { if (o.w && !isWrite(t.op)) put(gives, t.fn.system, k); if (o.r && !o.w && isWrite(t.op)) put(takes, t.fn.system, k) }
  }
  const out = (m: typeof gives) => [...m].map(([s, l]) => ({ s, keys: [...l].sort((a, b) => b[1] - a[1]).map(x => x[0]) })).sort((a, b) => b.keys.length - a.keys.length)
  return { gives: out(gives), takes: out(takes) }
}
function Border({ title, say, l }: { title: string; say: string; l: Shared[] }) {
  const [open, setOpen] = useState('')
  if (!l.length) return null
  return <Part title={title} note={say}><ul className="cd-border">{l.map(({ s, keys }) => { const all = open === s.id; return <li key={s.id}><span><SystemChip s={s} /><small>{count(keys.length, 'key')}</small></span><p className="cd-chips">{keys.slice(0, all ? 300 : 3).map(k => <KeyChip key={k.i} k={k} />)}{keys.length > 3 && <button type="button" className="lnk" onClick={() => setOpen(all ? '' : s.id)}>{all ? 'Show fewer' : `${keys.length - 3} more`}</button>}</p></li> })}</ul></Part>
}
const Borders = ({ b, wide }: { b: ReturnType<typeof borders>; wide: boolean }) => <div className={wide ? 'cd-two' : 'cd-stack'}><Border title="Gives to other parts" say="written here, read there" l={b.gives} /><Border title="Takes from other parts" say="written there, read here" l={b.takes} /></div>
const Best = ({ l, say }: { l: { f: Fn; v: number }[]; say: (v: number, f: Fn) => string }) => <ul className="cd-rows">{l.map(({ f, v }) => <li key={f.i}><span><FnChip f={f} />{(f.title || f.text) && <small>{f.title || f.text}</small>}</span><span className="op">{say(v, f)}</span></li>)}</ul>
const kindsOf = (fns: Fn[]) => { const m = new Map<string, number>(); for (const f of fns) m.set(f.kind, (m.get(f.kind) ?? 0) + 1); return [...m].sort((a, b) => b[1] - a[1]).slice(0, 5).map(([k, n]) => kindCount(n, k)).join(', ') }

export function SystemPanel({ s, wide }: PanelProps & { s: System }) {
  const b = useMemo(() => borders(s.fns, s), [s]), [all, setAll] = useState(false), files = useMemo(() => s.files.map(f => ({ f, cost: f.fns.reduce((a, x) => a + (perYear(x.cost, true) || 0), 0) })).sort((a, b) => b.cost - a.cost || b.f.fns.length - a.f.fns.length), [s]), pay = files.some(f => f.cost > 0), n = all ? files.length : 30
  const top = useMemo(() => { const sort = (l: { f: Fn; v: number }[]) => l.filter(x => x.v > 0).sort((a, b) => b.v - a.v).slice(0, 15); return { cost: sort(s.fns.map(f => ({ f, v: perYear(f.cost, true) || 0 }))), called: sort(s.fns.filter(f => f.kind === 'effect' || f.kind === 'trigger').map(f => ({ f, v: f.callers.reduce((a, c) => a + c.places, 0) }))) } }, [s])
  return (
    <>
      <p className="cd-say">{s.text}</p>
      <p className="cd-note">{kindsOf(s.fns)}</p>
      <div className="row cd-do"><Btn small icon={<Search size={14} />} onClick={() => only({ system: s.id })}>List everything in it</Btn></div>
      <Parts wide={wide} list={[
        ...(s.classes.length ? [{ id: 'c', label: 'Classes', n: s.classes.length, body: () => <ul className="cd-classes">{s.classes.map(c => <li key={c.id}><span><ClassChip c={c} /><small>{SCOPE_NAMES[c.scope]}, {count(c.keys.length, 'key')}</small></span><p>{c.text}</p></li>)}</ul> }] : []),
        ...(top.cost.length ? [{ id: 't', label: 'Most time', half: true, title: 'Own work in a game year', body: () => <Best l={top.cost} say={(v, f) => about(f.cost) + ms(v)} /> }] : []), ...(top.called.length ? [{ id: 'm', label: 'Most called', half: true, title: 'Calls in the script', body: () => <Best l={top.called} say={v => v.toLocaleString('en-US')} /> }] : []),
        ...(b.gives.length || b.takes.length ? [{ id: 'g', label: 'Other parts', title: 'What it gives to other parts of the mod and takes from them', body: () => <Borders b={b} wide={wide} /> }] : []),
        { id: 'f', label: 'Files', n: files.length, body: () => <><table className="cd-table files"><thead><tr><th>File</th><th className="n">Definitions</th>{pay && <th className="n">Time a year</th>}</tr></thead><tbody>{files.slice(0, n).map(({ f, cost }) => <tr key={f.i}><th><FileChip f={f} />{f.text && <p>{f.text}</p>}</th><td className="n">{f.fns.length || ''}</td>{pay && <td className="n">{cost > 0 ? ms(cost) : ''}</td>}</tr>)}</tbody></table>{files.length > n && <button type="button" className="lnk more" onClick={() => setAll(true)}>{files.length - n} more</button>}</> }]} />
    </>
  )
}
export function FilePanel({ f, code, wide }: PanelProps & { f: File }) {
  const b = useMemo(() => borders(f.fns, f.system), [f]), made = code.build?.generated.filter(g => g.file === f.path) ?? [], byLine = useMemo(() => [...f.fns].sort((a, b) => a.line - b.line), [f]), [all, setAll] = useState(false), n = all ? 1e9 : 60
  return (
    <>
      {f.text && <p className="cd-say">{f.text}</p>}
      <p className="cd-note">{kindsOf(f.fns)}{code.blob && !f.path.includes('*') && !f.generated && <>{f.fns.length > 0 && '. '}<a className="lnk" href={code.blob + f.path.split('/').map(encodeURIComponent).join('/')} target="_blank" rel="noreferrer">Show it on GitHub</a></>}</p>
      {made.map(g => <p key={g.by + (g.part ?? '')} className="cd-made">{g.part && `A part of it (${g.part}): `}{madeSay(g, code)}{g.from.length > 0 && <small> Made from {g.from.join(', ')}.</small>}</p>)}
      <Mistakes code={code} x={f} />
      {f.fns.length > 0 && <div className="row cd-do"><Btn small icon={<Search size={14} />} onClick={() => only({ file: f.path, kind: [...new Set(f.fns.map(x => x.kind))].join(',') })}>List what is in it</Btn><Btn small icon={<Search size={14} />} onClick={() => only({ file: f.path, kind: 'key' })}>List the keys it uses</Btn></div>}
      {!f.fns.length && <p className="cd-none">No effect, trigger or event: {f.generated ? 'a file the build scripts write.' : 'numbers and settings the game reads.'}</p>}
      <Parts wide={wide} list={[...(f.fns.length ? [{ id: 'd', label: 'In this file', n: f.fns.length, body: () => <><table className="cd-table files"><tbody>{byLine.slice(0, n).map(x => <tr key={x.i}><td className="n line">{x.line}</td><th><FnChip f={x} />{(x.title || x.text) && <p>{x.title || x.text}</p>}</th><td className="n">{x.cost ? about(x.cost) + ms(x.cost.own ?? x.cost.total) : ''}</td></tr>)}</tbody></table>{byLine.length > n && <button type="button" className="lnk more" onClick={() => setAll(true)}>{(byLine.length - n).toLocaleString('en-US')} more</button>}</> }] : []),
        ...(b.gives.length || b.takes.length ? [{ id: 'g', label: 'Other parts', title: 'What it gives to other parts of the mod and takes from them', body: () => <Borders b={b} wide={wide} /> }] : [])]} />
    </>
  )
}
