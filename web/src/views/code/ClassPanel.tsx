import { ChevronRight, Copy, Search } from 'lucide-react'
import { createContext, Fragment, useContext, useMemo, useState } from 'react'
import { type Class, type Code, type Field, type Fn, isWrite, type Link, SCOPES } from '../../lib/code'
import { alike } from '../../lib/told'
import { patterns, ROLES } from '../../lib/codesearch'
import { toast } from '../../state/store'
import { Btn, copy, cx, SearchBox } from '../../ui/base'
import { count } from './Cards'
import { ClassChip, FnChip, KeyChip } from './chips'
import { CopyBtn, type PanelProps, Part, Parts, Say } from './Detail'
import { Matrix } from './Matrix'
import { only, useNames } from './state'
import { NamesSwitch } from './ui'

const say = (s: string) => s.replace(/_/g, ' '), Sets = createContext<(id: string) => string>(() => '')
/** Prod_S<slot>Size with the part that changes set apart, "Industry {slot}: size" too. Its title says what can stand there. */
const Holes = ({ s, raw }: { s: string; /** As the script writes it, brackets and all. */ raw?: boolean }) => { const range = useContext(Sets); return <>{s.split(/(<[\w|]+>|\{\w+\})/).map((p, i) => (i % 2 ? <var key={i} title={p.includes('|') ? undefined : range(p.slice(1, -1))}>{raw ? p : say(p.slice(1, -1))}</var> : p))}</> }
const BACK: Record<Link['kind'], string> = { has: 'part of', 'part of': 'has', feeds: 'fed by', reads: 'read by', 'sums into': 'sums up', copies: 'copied by', 'refers to': 'named by' }
interface F { f: Field; w: number; r: number }

const linksOf = (c: Class, code: Code) => [...c.links.flatMap(x => { const to = code.cls.get(x.to); return to ? [{ kind: x.kind as string, to, text: x.text }] : [] }), ...code.classes.flatMap(o => (o === c ? [] : o.links.filter(x => x.to === c.id).map(x => ({ kind: BACK[x.kind] ?? x.kind, to: o, text: x.text }))))].filter((x, i, a) => a.findIndex(y => y.to === x.to) === i)
const Names = ({ f }: { f: Field }) => { const l = [f.key].flat(); return <code>{l.slice(0, 2).map((p, i) => <Fragment key={p}>{i > 0 && ', '}<Holes s={p} /></Fragment>)}{l.length > 2 && ` and ${l.length - 2} more`}</code> }
/** All patterns of a field, one below the other, and what they mean below them. */
const Raw = ({ f }: { f: Field }) => <>{patterns(f).map(p => <code key={p}><Holes s={p} raw /></code>)}<small><Holes s={f.name} /></small></>
/** The keys of a field with their real names. */
function Real({ f }: { f: Field }) {
  const [all, setAll] = useState(false), n = f.keys.length, l = all ? f.keys : f.keys.slice(0, 48)
  return <><p className="cd-chips real">{l.map(k => <KeyChip key={k.i} k={k} named />)}</p><p className="cd-line">{n > 48 && <button type="button" className="lnk" onClick={() => setAll(a => !a)}>{all ? 'Show fewer' : `${(n - 48).toLocaleString('en-US')} more`}</button>}<button type="button" className="lnk" onClick={() => void copy(f.keys.map(k => k.name).join('\n')).then(() => toast(`${count(n, 'key')} copied`, 'ok'))}>{n === 1 ? 'Copy it' : `Copy all ${n.toLocaleString('en-US')}`}</button></p></>
}
function Rows({ l, c, code, wide, names }: { l: F[]; c: Class; code: Code; wide: boolean; names: boolean }) {
  const [open, setOpen] = useState<Field | null>(null), range = useContext(Sets)
  return <>{l.map(({ f, w, r }) => { const on = open === f; return (
    <Fragment key={[f.key].flat()[0]}>
      <tr className={cx('field', on && 'on')} onClick={() => setOpen(on ? null : f)}>
        <th><button type="button" aria-expanded={on} title={on ? 'Close' : f.text}><ChevronRight size={13} aria-hidden /><span className={cx(names && 'raw')}>{names ? <Raw f={f} /> : <Holes s={f.name} />}</span></button></th>
        {wide && <><td className="say"><Say code={code} s={f.text} /></td>{!names && <td className="pat"><Names f={f} /></td>}</>}
        <td className="u">{f.unit}</td>
        {wide && <><td className="ro">{f.role && <span title={ROLES[f.role]?.text}>{ROLES[f.role]?.name ?? f.role}</span>}</td><td className="n">{f.keys.length.toLocaleString('en-US')}</td></>}
        <td className={cx('n', !w && 'zero')}>{w}</td><td className={cx('n', !r && 'zero')}>{r}</td>
      </tr>
      {on && <tr className="keys"><td colSpan={wide ? 8 : 4}>
        {!wide && <p><Say code={code} s={f.text} /></p>}
        {!wide && <p className="cd-note">{!names && <><Names f={f} />{patterns(f).length === 1 && <CopyBtn text={patterns(f)[0]} title="Copy the pattern" />}</>}{f.role && <> {!names && '· '}{ROLES[f.role]?.name ?? f.role}</>}{f.scope && f.scope !== c.scope && <> · {SCOPES[f.scope].name}</>}</p>}
        {f.sets.map(s => range(s) && <p className="cd-note" key={s}><var>{say(s)}</var>: {range(s)}</p>)}
        {names ? <Real f={f} /> : f.keys.length > 1 ? <Matrix field={f} code={code} /> : <p className="cd-chips">{f.keys.map(k => <KeyChip key={k.i} k={k} raw />)}</p>}
      </td></tr>}
    </Fragment>) })}</>
}
/** The guide to a class: what it is, how it lives, what each of its fields means. */
export function ClassPanel({ c, code, wide }: PanelProps & { c: Class }) {
  const [q, setQ] = useState(''), [idle, setIdle] = useState(false), [names] = useNames(), links = useMemo(() => linksOf(c, code), [c, code])
  const { fields, who } = useMemo(() => {
    const all = new Map<Fn, { w: Set<Field>; r: Set<Field> }>()
    const fields = c.fields.map(f => { const w = new Set<Fn>(), r = new Set<Fn>(); for (const k of f.keys) for (const t of k.touches) { const side = isWrite(t.op) ? 'w' : 'r'; (side === 'w' ? w : r).add(t.fn); let o = all.get(t.fn); if (!o) all.set(t.fn, (o = { w: new Set(), r: new Set() })); o[side].add(f) } return { f, w: w.size, r: r.size } })
    const top = (side: 'w' | 'r') => [...all].map(([fn, o]) => ({ fn, n: o[side].size })).filter(x => x.n && x.fn.kind !== 'text' && x.fn.kind !== 'interface').sort((a, b) => b.n - a.n || b.fn.callers.length - a.fn.callers.length)
    return { fields, who: { w: alike(top('w'), x => x.fn.name), r: alike(top('r'), x => x.fn.name) } }
  }, [c])
  const range = useMemo(() => (id: string) => { const v = Object.values(code.sets[id] ?? {}); return !v.length ? '' : v.every(x => /^\d+$/.test(x)) ? (v.length > 2 ? `${v[0]} to ${v[v.length - 1]}` : v.join(', ')) : v.length > 24 ? `${v.slice(0, 22).join(', ')} and ${v.length - 22} more` : v.join(', ') }, [code])
  const table = () => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean), hit = fields.filter(({ f }) => words.every(w => `${f.name} ${f.text} ${f.unit ?? ''} ${f.group ?? ''} ${[f.key].flat().join(' ')}`.toLowerCase().includes(w))), used = hit.filter(x => x.f.role !== 'unused'), off = hit.filter(x => x.f.role === 'unused'), groups = [...new Set(used.map(x => x.f.group ?? ''))], cols = wide ? (names ? 7 : 8) : 4, keys = hit.flatMap(x => x.f.keys)
    return <>
      <div className="cd-bar"><SearchBox value={q} onChange={setQ} placeholder="Find a field" /><NamesSwitch /><span className="cu-gap" /><Btn small kind="ghost" icon={<Copy size={14} />} aria-label="Copy the names of the keys" title={`Copy the names of ${q ? 'the found' : 'all'} ${count(keys.length, 'key')}, one per line`} onClick={() => void copy(keys.map(k => k.name).join('\n')).then(() => toast(`${count(keys.length, 'key')} copied`, 'ok'))} /><Btn small icon={<Search size={13} />} title={`All ${count(c.keys.length, 'key')} of this class as a list`} onClick={() => only({ kind: 'key', cls: c.id })}>List the keys</Btn></div>
      {hit.length ? <table className={cx('cd-table', wide && 'full')}><thead><tr><th>Field</th>{wide && <><th>What it means</th>{!names && <th>Name in the script</th>}</>}<th>Unit</th>{wide && <><th>Role</th><th className="n">Keys</th></>}<th className="n" title="How many functions write it">Written</th><th className="n" title="How many functions read it">Read</th></tr></thead>
        <tbody>{groups.map(g => <Fragment key={g}>{(groups.length > 1 || g) && <tr className="grp"><th colSpan={cols}>{g || 'Others'}</th></tr>}<Rows l={used.filter(x => (x.f.group ?? '') === g)} c={c} code={code} wide={wide} names={names} /></Fragment>)}
          {off.length > 0 && <><tr className="grp"><th colSpan={cols}>{idle || q || !used.length ? 'Given up' : <button type="button" className="lnk" onClick={() => setIdle(true)}>Show {count(off.length, 'field')} that {off.length === 1 ? 'was' : 'were'} given up</button>}</th></tr>{(idle || !!q || !used.length) && <Rows l={off} c={c} code={code} wide={wide} names={names} />}</>}</tbody></table>
        : <p className="cd-none">Nothing found for “{q}”. <button type="button" className="lnk" onClick={() => setQ('')}>Show all fields</button></p>}
    </>
  }
  const top = 20, fns = (k: 'w' | 'r') => who[k].length > 0 && <Part key={k} title={k === 'w' ? 'Write it' : 'Read it'}><ul className="cd-rows">{who[k].slice(0, top).map(({ first: x, more }) => <li key={x.fn.i}><span><FnChip f={x.fn} />{(x.fn.title || x.fn.text) && <small>{x.fn.title || x.fn.text}</small>}</span><span className="op">{count(x.n, 'field')}{more > 0 && <small>and {more} like it</small>}</span></li>)}</ul>{who[k].length > top && <button type="button" className="lnk more" onClick={() => only({ cls: c.id, kind: 'effect,trigger,event', sort: k === 'w' ? '-writes' : '-reads' })}>{who[k].length - top} more</button>}</Part>
  return (
    <Sets.Provider value={range}>
      <p className="cd-say"><Say code={code} s={c.text} /></p><p className="cd-note">{SCOPES[c.scope].text}</p>
      <Parts wide={wide} list={[{ id: 'f', label: 'Fields', n: c.fields.length, title: 'The values it is made of', body: table },
        ...(links.length ? [{ id: 'l', label: 'Linked classes', n: links.length, half: true, body: () => <ul className="cd-links">{links.map(x => <li key={x.kind + x.to.id}><span>{x.kind}</span><p><ClassChip c={x.to} />{x.text && <small>{x.text}</small>}</p></li>)}</ul> }] : []),
        ...(c.life ? [{ id: 'y', label: 'Its year', half: true, body: () => <p className="cd-say small"><Say code={code} s={c.life!} /></p> }] : []),
        ...(who.w.length || who.r.length ? [{ id: 'by', label: 'Functions', title: 'Who writes and reads its keys', body: () => <div className={wide ? 'cd-two' : 'cd-stack'}>{fns('w')}{fns('r')}</div> }] : [])]} />
    </Sets.Provider>
  )
}
