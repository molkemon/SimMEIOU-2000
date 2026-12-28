import { ChevronRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import { type Fn, isWrite, type Key, type Op, type Scope, SCOPES, type System } from '../../lib/code'
import { keyScope, letterName, perYear, ROLES } from '../../lib/codesearch'
import { go } from '../../state/router'
import { count } from './Cards'
import { ClassChip, FnChip, SystemChip } from './chips'
import { Elsewhere, type PanelProps, Parts, Say } from './Detail'
import { Matrix } from './Matrix'
import { KeyNumbers } from './numbers'
import { asked } from '../../lib/codewords'
import { only, useSearch } from './state'

const VERB: Record<Op, string> = { '=': 'sets', '+': 'adds', '-': 'takes away', '*': 'multiplies', '/': 'divides', r: 'reads' }
interface One { fn: Fn; ops: Set<Op>; scopes: Set<string>; places: number; weight: number; /** Those that hand the name of the key over. */ from: Fn[] }
type Group = { s: System; l: One[] }
/** Who touches a key, by part of the mod. What costs or is called most comes first. */
function useAccess(k: Key, write: boolean, via: PanelProps['code']['via']): { groups: Group[]; n: number } {
  return useMemo(() => {
    const by = new Map<Fn, One>(), at = (fn: Fn) => { let o = by.get(fn); if (!o) by.set(fn, (o = { fn, ops: new Set(), scopes: new Set(), places: 0, from: [], weight: (perYear(fn.cost) || 0) * 100 + fn.callers.reduce((a, c) => a + c.places, 0) + (fn.kind === 'event' ? 3 : 0) - (fn.kind === 'text' || fn.kind === 'interface' ? 5 : 0) })); return o }
    for (const t of k.touches) { if (isWrite(t.op) !== write) continue; const o = at(t.fn); o.ops.add(t.op); o.places += t.places; const s = letterName(t.scope); if (s) o.scopes.add(s) }
    if (write) for (const v of via.get(k) ?? []) at(v.fn).from.push(...v.from)
    const g = new Map<System, One[]>()
    for (const o of by.values()) { const l = g.get(o.fn.system); if (l) l.push(o); else g.set(o.fn.system, [o]) }
    return { n: by.size, groups: [...g].map(([s, l]) => ({ s, l: l.sort((a, b) => b.weight - a.weight || b.places - a.places), top: Math.max(...l.map(o => o.weight)) })).sort((a, b) => Number(b.s === k.cls?.system) - Number(a.s === k.cls?.system) || b.top - a.top) }
  }, [k, write, via])
}
/** Who calls a function with this key: many names are one line until somebody wants them all. */
function Via({ l }: { l: Fn[] }) {
  const [all, setAll] = useState(false), n = l.length > 5 ? 3 : l.length
  return <small className="via">called with it by {l.length > 5 && <>{count(l.length, 'function')}, such as </>}{(all ? l : l.slice(0, n)).map((f, i) => <span key={f.i}>{i > 0 && ', '}<FnChip f={f} /></span>)}{l.length > n && <> · <button type="button" className="lnk" aria-expanded={all} onClick={() => setAll(a => !a)}>{all ? 'Show fewer' : `all ${l.length.toLocaleString('en-US')}`}</button></>}</small>
}
function Access({ k, write, groups, wide }: { k: Key; write: boolean; groups: Group[]; wide: boolean }) {
  const [open, setOpen] = useState<Set<string>>(new Set()), few = write ? 6 : 3
  if (!groups.length) return <p className="cd-none">{write ? (k.touches.length || k.texts ? 'Nothing writes it: it is always 0.' : 'Nothing writes it.') : k.texts ? 'No function reads it, only texts of the game.' : 'Nothing reads it.'}</p>
  return <>{groups.map(({ s, l }) => { const all = open.has(s.id), show = all || l.length <= few + 1 ? l : l.slice(0, few), flip = () => setOpen(o => { const x = new Set(o); if (!x.delete(s.id)) x.add(s.id); return x }); return (
    <div className="cd-group" key={s.id}><h4><SystemChip s={s} />{l.length > 1 && <small>{l.length}</small>}</h4>
      <ul className="cd-rows">{show.map(o => <li key={`${o.fn.kind}${o.fn.name}`}><span><FnChip f={o.fn} />{wide && (o.fn.title || o.fn.text) && <small>{o.fn.title || o.fn.text}</small>}{o.from.length > 0 && <Via l={o.from} />}</span><span className="op">{write && [...o.ops].map(x => VERB[x]).join(', ')}{o.places > 1 && <i> {o.places}×</i>}{o.scopes.size > 0 && k.cls?.scope === 'both' && <small> {[...o.scopes].join(', ')}</small>}</span></li>)}</ul>
      {l.length > few + 1 && <button type="button" className="lnk more" onClick={flip}>{all ? 'Show fewer' : `${(l.length - few).toLocaleString('en-US')} more`}</button>}</div>) })}</>
}
/** Does the text of a family of keys speak of more than this one? */
function family(k: Key, sets: Record<string, Record<string, string>>): boolean {
  const f = k.field, at = f?.keys.indexOf(k) ?? -1
  if (!f || f.keys.length < 2 || k.text !== f.text) return false
  const t = k.text.toLowerCase()
  return f.sets.some((s, i) => Object.entries(sets[s] ?? {}).some(([m, name]) => m !== f.members[at]?.[i] && name.length > 3 && new RegExp(`\\b${name.toLowerCase().replace(/[^a-z ]/g, '.')}\\b`).test(t)))
}

export function KeyPanel({ k, code, wide }: PanelProps & { k: Key }) {
  const scope = keyScope(k) as Scope, s = SCOPES[scope], role = ROLES[k.field?.role ?? ''], forms = useMemo(() => (code.build?.families ?? []).filter(f => /^GV.*<key>/.test(f.pattern) && !/GVN|GVL/.test(f.pattern)), [code]), first = k.format.split(' ')[0], [more, setMore] = useState(false), w = useAccess(k, true, code.via), r = useAccess(k, false, code.via), all = useMemo(() => family(k, code.sets), [k, code]), { q } = useSearch(), question = useMemo(() => !!q && asked(q).question, [q])
  // a format 4:3 behind the first one makes GV43_, +1:3 makes GVP13_
  const names = [`GV_${k.name}`, ...k.format.split(' ').slice(1).filter(Boolean).map(f => `GV${f.replace('+', 'P').replace(/:/g, '')}_${k.name}`)]
  return (
    <>
      {k.text ? <p className="cd-say">{all && <small>For all of this kind: </small>}<Say code={code} s={k.text} /></p> : <p className="cd-none">Nobody has written down what it is for.</p>}
      <KeyNumbers k={k} code={code} player={question} />
      <p className="cd-note">{k.cls && <>Belongs to <ClassChip c={k.cls} />{k.field?.group && `, ${k.field.group}`}. </>}{s?.text} {role && <span title={role.name}>{role.text}.</span>}</p>
      <div className="cd-line"><Elsewhere x={k} when="When does it change">
        {(scope === 'province' || scope === 'both' || scope === 'node') && <button type="button" className="lnk" title={`Colours the world map by ${k.name}`} onClick={() => go('map', '', { v: k.name, dom: null, br: null })}>Show on the world map</button>}
        <button type="button" className="lnk" title="Lists every function that writes or reads it" onClick={() => only({ touch: k.name })}>List what touches it</button>
      </Elsewhere><button type="button" className="cd-more" aria-expanded={more} onClick={() => setMore(m => !m)}><ChevronRight size={13} aria-hidden />For modders</button></div>
      {more && <dl className="cd-facts">
        <div><dt>In saves</dt><dd><code>{k.code}</code>, line {k.line} of vars.txt</dd></div>
        {role && <div><dt>Role</dt><dd>{role.name}</dd></div>}{s && <div><dt>Scope</dt><dd>{s.name}</dd></div>}
        <div><dt>Shown in</dt><dd>{k.texts ? count(k.texts, 'text') : 'no text'}</dd></div>
        <div><dt>In a text</dt><dd>{names.map((n, i) => <span key={n}>{i > 0 && ', '}<code title={forms[Math.min(i, forms.length - 1)]?.text}>[{n}]</code></span>)}</dd></div>
        {k.format && <div><dt>Format</dt><dd><code>{k.format}</code>{first && first !== '-' && /^\d:\d/.test(first) && `, room for ${first[0]} digits and ${first[2]} decimals`}</dd></div>}
      </dl>}
      <Parts wide={wide} list={[{ id: 'w', label: 'Written by', n: w.n, half: true, body: () => <Access k={k} write groups={w.groups} wide={wide} /> }, { id: 'r', label: 'Read by', n: r.n, half: true, body: () => <Access k={k} write={false} groups={r.groups} wide={wide} /> },
        ...(k.field && k.field.keys.length > 1 ? [{ id: 's', label: 'Siblings', n: k.field.keys.length, title: 'Keys that mean the same for another class, good or slot', body: () => <Matrix key={k.field!.name} field={k.field!} code={code} now={k} /> }] : [])]} />
    </>
  )
}
