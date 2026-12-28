import { useQuery } from '@tanstack/react-query'
import { ChevronRight, CornerDownRight, Dices, Eye, Repeat } from 'lucide-react'
import { createContext, Fragment, type ReactNode, useContext, useMemo, useState } from 'react'
import { api } from '../../api'
import { type Code, type Cond, type Expr, type Node, type Part, type Told as Told1, uncolour } from '../../lib/code'
import { fmt, full, pct } from '../../lib/format'
import { argLabel, type Block, blocks, type CallLine, callOf, clashes, condWidth, factors, realArgs, scopeWords, shares, terms, width } from '../../lib/told'
import { firstWrites, go, keysIn, result, type Where } from '../../lib/toldnumbers'
import { whenRead } from '../../state/ready'
import { Btn, Busy, cx } from '../../ui/base'
import { FnChip, KeyChip } from './chips'
import { useNumbers, Val, type Look as Numbers } from './numbers'
import './told.css'

/** Texts of the game without their colour signs; the script keeps them. */
const tidy = (t: Told1): Told1 => { const s = JSON.stringify(t.sections); return s.includes('\u00a7') ? { ...t, sections: JSON.parse(uncolour(s)) as Told1['sections'] } : t }
export const useTold = (ref: string, name: string, kind: string, args: Record<string, string> | null, on = true) =>
  useQuery({ queryKey: ['told', ref, name, kind, args && JSON.stringify(args)], queryFn: () => whenRead(ref, () => api.explain(ref, name, kind, args ?? undefined)).then(tidy), enabled: on && !!name, staleTime: Infinity, retry: false })

interface Look { code: Code; gitRef: string; /** Names of the script instead of plain words. */ named: boolean; /** Letters that fit into a line. */ room: number; depth: number; /** Words that stand for several things here. */ same: ReadonlySet<string>; /** The line that is read, and from which line on a key has another value than at the end of the run. */ line: number; first: ReadonlyMap<string, number> | null; outer: ((k: string) => boolean) | null; /** Values of a run, the place the words are about, and the one the function runs on. */ num: Numbers | null; at: Where; root: Where }
const Ctx = createContext<Look>(null!), NONE: ReadonlySet<string> = new Set()
const useName = () => { const { code, named } = useContext(Ctx); return (k: string) => (named ? k : code.key.get(k)?.label || k) }
const MINUS = '\u2212', n1 = (v: number) => (Math.abs(v) >= 10_000 ? v.toLocaleString('en-US', { maximumFractionDigits: 6 }) : String(v)).replace('-', MINUS)

/** Written further up, or in this very line: the value at the end of the run is not the one that counts here. */
const stale = (l: Look, k: string) => (l.first?.get(k) ?? Infinity) <= l.line || !!l.outer?.(k)
/** left: the key a line sets, whose value would only confuse. */
function K({ k, of, dim, left }: { k: string; of?: string; dim?: boolean; left?: boolean }) {
  const look = useContext(Ctx), { code, named, num, at, root, same } = look, key = code.key.get(k), v = num && key && !left && !stale(look, k) ? num(k, go(of, at, root)) : null
  return <span className="tk">{key ? <KeyChip k={key} named={named || key.field?.role === 'scratch' || !key.label} dim={dim || key.field?.role === 'scratch'} raw={same.has(key.label)} /> : <code className="open" title="Depends on how it is called">{k}</code>}{of && <small> of {named ? scopeWords(of) : of}</small>}{v != null && <Val v={v} unit={key!.field?.unit} />}</span>
}
/** tell: what it is called in the script matters, as many modifiers share one name. */
function P({ p, tell }: { p: Part; tell?: boolean }) {
  const { code, named, same } = useContext(Ctx)
  if (typeof p === 'string') return named ? scopeWords(p) : p
  if ('k' in p) return <K k={p.k} of={p.of} />
  if ('d' in p) { const f = code.fn.get(p.d); return f ? <FnChip f={f[0]} /> : <code>{p.d}</code> }
  return p.text && !named ? <><span className="nm" title={p.n}>{p.text}</span>{(tell || same.has(p.text)) && <> <code className="also">{p.n}</code></>}</> : <code className="nm">{p.n}</code>
}
const Say = ({ s }: { s: Part[] }) => <>{s.map((p, i) => <P key={i} p={p} tell={i > 0 && /modifier/.test(String(s[i - 1]))} />)}</>
/** The same words about another place. */
function At({ at, children }: { at: Where; children: ReactNode }) { const look = useContext(Ctx), next = useMemo(() => ({ ...look, at }), [look, at]); return at === look.at ? children : <Ctx.Provider value={next}>{children}</Ctx.Provider> }
/** The value of an argument, in words where they are known. */
function Value({ name, v }: { name: string; v: Part }) {
  const { code, named } = useContext(Ctx)
  if (typeof v !== 'string') return <P p={v} />
  const l = named ? null : argLabel(code, name, v)
  return l ? <span title={v}>{l}</span> : code.key.get(v) ? <K k={v} /> : <span className="v">{v.replace(/^-/, MINUS)}</span>
}

// ---- formulas

const atom = (e: Expr) => !Array.isArray(e) || e[0] === 'fn'
const plus = (e: Expr) => Array.isArray(e) && (e[0] === '+' || e[0] === '-')
/** inside: what stands around it, for the brackets. */
function E({ e, inside = '', deep = 0 }: { e: Expr; inside?: '' | '*' | '/'; deep?: number }): ReactNode {
  const { room } = useContext(Ctx), name = useName()
  if (typeof e === 'number') return <span className="v">{inside && e < 0 ? `(${n1(e)})` : n1(e)}</span>
  if (!Array.isArray(e)) return 'k' in e ? <K k={e.k} of={e.of} /> : <span className="x">{e.x}</span>
  if (e[0] === 'fn') {
    const w = String(e[1]), a = <E e={e[2]} deep={/^cut to|^whole number/.test(w) ? deep : deep + 1} />
    return /square root/.test(w) ? <span className="root"><b>√</b><span>{a}</span></span> : /without sign/.test(w) ? <span className="abs">{a}</span> : /to the power/.test(w) ? <span className="pow">e<sup>{a}</sup></span> : /^cut to|^whole number/.test(w) ? <span className="fnx">{!!deep && '('}{a}<small>, {/^cut/.test(w) ? w.replace(/:$/, '') : 'without decimals'}</small>{!!deep && ')'}</span> : <span className="fnx"><em>{w.replace(/:$/, '')}</em> ({a})</span>
  }
  if (e[0] === '+' || e[0] === '-') {
    const l = terms(e), long = l.length > 1 && width(e, name) > room - deep * 6
    const body = long ? <span className="sum">{l.map((t, i) => <span key={i} className="term"><b>{t.minus ? MINUS : i ? '+' : ''}</b><span><E e={t.e} inside={t.minus && plus(t.e) ? '*' : ''} deep={deep + 1} /></span></span>)}</span>
      : l.map((t, i) => <Fragment key={i}>{(i > 0 || t.minus) && <b className="op">{t.minus ? MINUS : '+'}</b>}<E e={t.e} inside={t.minus && plus(t.e) ? '*' : ''} deep={deep + 1} /></Fragment>)
    return inside ? <span className={cx('paren', long && 'tall')}><i>(</i><span className="in">{body}</span><i>)</i></span> : long ? body : <span className="ln">{body}</span>
  }
  if (e[0] === '*') {
    // a plain number reads better in front of a large bracket than below it
    const l = factors(e), tall = l.some(f => plus(f) && width(f, name) > room - deep * 6)
    if (tall) return <span className="ln tallrow">{[...l].sort((x, y) => Number(typeof y === 'number') - Number(typeof x === 'number')).map((f, i) => <Fragment key={i}>{i > 0 && <b className="op">×</b>}<E e={f} inside={i || typeof f !== 'number' ? '*' : ''} deep={deep + 1} /></Fragment>)}</span>
    return <span className="ln">{l.map((f, i) => <Fragment key={i}>{i > 0 && <b className="op">×</b>}<E e={f} inside="*" deep={deep + 1} /></Fragment>)}</span>
  }
  const [, a, b] = e as ['/', Expr, Expr]
  if (deep < 3 && !(atom(a) && typeof b === 'number')) return <span className="frac"><span><E e={a} deep={deep + 1} /></span><span><E e={b} deep={deep + 1} /></span></span>
  return <span className="ln"><E e={a} inside="*" deep={deep + 1} /><b className="op">/</b><E e={b} inside="/" deep={deep + 1} /></span>
}
const VERB: Record<string, string> = { '=': '=', '+': 'goes up by', '-': 'goes down by', '*': 'is multiplied by', '/': 'is divided by' }

// ---- conditions
const CMP: Record<string, string> = { '>=': '≥', '<=': '≤', '!=': '≠', '=': '=', '<': '<', '>': '>' }
function C({ c, not, top }: { c: Cond; not?: boolean; top?: boolean }): ReactNode {
  const { room, at, root } = useContext(Ctx), name = useName()
  switch (c[0]) {
    case 'not': return c[1][0] === 'not' ? <C c={c[1][1]} not={not} top={top} /> : c[1][0] === 'and' || c[1][0] === 'or' ? <C c={c[1]} not={!not} top={top} /> : <C c={c[1]} not={!not} />
    case 'cmp': return <span className="ln">{not && <b className="no">not</b>}<E e={c[1]} deep={2} /><b className="op">{CMP[c[2]]}</b><E e={c[3]} deep={2} /></span>
    case 'say': return <span className="saying">{not && <b className="no">not:</b>} <CallOr s={c[1]} trigger /></span>
    case 'in': return <span className="saying">{not && <b className="no">not:</b>} <em className="place"><Say s={c[1]} /></em>{c[2] && <At at={go(c[1].map(p => (typeof p === 'string' ? p : '')).join('') || '?', at, root)}>: <C c={c[2]} /></At>}</span>
    case 'when': return <span className="conds when">{not && <small>not:</small>}{c[1].map(([a, b], i) => <span key={i}>{a ? <><b className="if">{i ? 'or if' : 'if'}</b><C c={a} /><b className="and">then</b></> : <b className="if">otherwise</b>}<C c={b} /></span>)}</span>
    case 'some': return <span className="conds"><small>{not ? (c[3] === 'at least' ? 'fewer than' : 'at least') : c[3]} {c[1]} of these</small>{c[2].map((x, i) => <span key={i}><C c={x} /></span>)}</span>
    case 'count': return <span className="saying">{not && <b className="no">not:</b>} {({ '>=': 'at least', '<': 'fewer than', '=': 'exactly', '>': 'more than', '<=': 'at most' } as Record<string, string>)[c[3]] ?? c[3]} <span className="v">{c[2]}</span> {c[1]}{c[4] && <At at={null}><b className="and">where</b><C c={c[4]} /></At>}</span>
    case 'raw': return <span className="saying">{not && <b className="no">not:</b>} <code className="rawc">{c[1]}</code></span>
    default: {
      const l = c.slice(1) as Cond[], and = c[0] === 'and'
      if (l.length === 1) return <C c={l[0]} not={not} top={top} />
      if (l.length < 4 && condWidth(c, name) < room && !l.some(x => x[0] === 'and' || x[0] === 'or')) return <span className={cx('ln', !top && 'grp')}>{not && <b className="no">not</b>}{(not || !top) && <i>(</i>}{l.map((x, i) => <Fragment key={i}>{i > 0 && <b className="and">{and ? 'and' : 'or'}</b>}<C c={x} /></Fragment>)}{(not || !top) && <i>)</i>}</span>
      return <span className="conds"><small>{not ? (and ? 'not all of these' : 'none of these') : and ? 'all of these' : 'one of these'}</small>{l.map((x, i) => <span key={i}><C c={x} /></span>)}</span>
    }
  }
}

// ---- calls that open in place
function Inside({ name, trigger, args, line }: { name: string; trigger?: boolean; args: CallLine['args']; line: number }) {
  const look = useContext(Ctx), outer = useMemo(() => (look.num ? (k: string) => stale({ ...look, line: line || look.line }, k) : null), [look, line]), f = look.code.fn.get(name), fn = f?.find(x => (x.kind === 'trigger') === !!trigger) ?? f?.[0], first = useTold(look.gitRef, name, fn?.kind ?? '', null, !!fn)
  // the sentence writes the arguments in words: the script of the function knows their real names
  const real = useMemo(() => (first.data ? realArgs(args, first.data.script) : {}), [first.data, args]), need = !!first.data && Object.keys(real).length > 0 && JSON.stringify(real) !== JSON.stringify(first.data.args), second = useTold(look.gitRef, name, fn?.kind ?? '', real, need), d = need ? second.data : first.data, err = first.error ?? second.error
  if (!fn) return <p className="inside none">Its script is not part of the mod.</p>
  return <div className="inside">{fn.text && <p className="why">{fn.text}</p>}{err ? <p className="why">{err.message}</p> : !d ? <Busy>Opening</Busy> : <Numbered told={d} look={{ ...look, depth: look.depth + 1, room: Math.max(34, look.room - 5), root: look.at, outer }}><Sections told={d} plain /></Numbered>}</div>
}
/** A sentence. If it calls a function, that one can be opened below it. */
function CallOr({ s, trigger }: { s: Part[]; trigger?: boolean }) {
  const { depth, code } = useContext(Ctx), c = callOf(s), [open, setOpen] = useState(false), can = !!c && depth < 5 && !!code.fn.get(c.name)
  if (!c) return <Say s={s} />
  return <>{can && <Twist open={open} onClick={() => setOpen(o => !o)} name={c.name} />}<P p={{ d: c.name }} />{c.args.length > 0 && <span className="args">{c.args.map(a => <span key={a.name}>{a.name} <b><Value name={a.name} v={a.value} /></b></span>)}</span>}<Say s={c.rest} />{open && <Inside name={c.name} args={c.args} trigger={trigger} line={0} />}</>
}
const Twist = ({ open, onClick, name }: { open: boolean; onClick: () => void; name: string }) => <button type="button" className="twist" aria-expanded={open} aria-label={`${open ? 'Close' : 'Open'} ${name} here`} title={open ? 'Close it' : 'Open it here'} onClick={onClick}><ChevronRight size={13} /></button>

function Calls({ b }: { b: Extract<Block, { g: 'calls' }> }) {
  const [open, setOpen] = useState(-1), { depth, code } = useContext(Ctx), can = depth < 5 && !!code.fn.get(b.name), one = b.vary.length === 1, val = (r: CallLine, n: string) => r.args.find(a => a.name === n)!.value
  const head = <><P p={{ d: b.name }} />{b.same.length > 0 && <span className="args">{b.same.map(a => <span key={a.name}>{a.name} <b><Value name={a.name} v={a.value} /></b></span>)}</span>}</>
  return <>
    {head}<small className="times">{b.rows.length} times{b.vary.length ? one ? `, for ${b.vary[0]}` : '' : ''}</small>
    {one ? <span className="each">{b.rows.map((r, i) => <button type="button" key={r.line} data-line={r.line} aria-expanded={open === i} disabled={!can} title="Open it here" onClick={() => setOpen(o => (o === i ? -1 : i))}><Value name={b.vary[0]} v={val(r, b.vary[0])} /></button>)}</span>
      : b.vary.length > 0 && <table className="calls"><thead><tr>{can && <th />}{b.vary.map(n => <th key={n}>{n}</th>)}</tr></thead><tbody>{b.rows.map((r, i) => <tr key={r.line} data-line={r.line} className={cx(open === i && 'on')}>{can && <td><Twist open={open === i} name={b.name} onClick={() => setOpen(o => (o === i ? -1 : i))} /></td>}{b.vary.map(n => <td key={n}><Value name={n} v={val(r, n)} /></td>)}</tr>)}</tbody></table>}
    {open >= 0 && <Inside key={open} name={b.name} args={b.rows[open].args} line={b.rows[open].line} />}
  </>
}

/** Asks for the values of all keys of one function at once. */
function Numbered({ told, look, children }: { told: Told1; look: Look; children: ReactNode }) {
  const keys = useMemo(() => keysIn(told), [told]), num = useNumbers(look.code, keys), { code, gitRef, named, room, depth, at, root, outer } = look, first = useMemo(() => (num ? firstWrites(told, code) : null), [num, told, code]), same = useMemo(() => clashes(told, k => code.key.get(k)?.label), [told, code])
  const v = useMemo<Look>(() => ({ code, gitRef, named, room, depth, at, root, num, first, outer, same, line: 0 }), [code, gitRef, named, room, depth, at, root, num, first, outer, same])
  return <Ctx.Provider value={v}>{children}</Ctx.Provider>
}
/** What stands inside is read at this line. */
function Here({ line, children }: { line: number; children: ReactNode }) { const look = useContext(Ctx), next = useMemo(() => ({ ...look, line }), [look, line]); return look.num ? <Ctx.Provider value={next}>{children}</Ctx.Provider> : children }
/** The formula worked out, if every part of it has a value that counts at this line. */
function Sum({ e }: { e: Expr }) {
  const look = useContext(Ctx), { num, at, root } = look, v = num && Array.isArray(e) ? result(e, (k, of) => (stale(look, k) ? null : num(k, go(of, at, root)))) : null
  return v == null ? null : <span className="calc" title={`${full(v)}, worked out from the values at the end of the run`}>with these numbers: <b>{fmt(v)}</b></span>
}

// ---- steps
const Row = ({ line, to, children, quiet }: { line: number; to?: number; children: ReactNode; quiet?: boolean }) => {
  const { depth } = useContext(Ctx)
  return <div className={cx('st', quiet && 'quiet')} {...(depth ? {} : { 'data-line': line, 'data-to': to })}><i className="no">{depth ? '' : line}</i><div>{children}</div></div>
}
function Step({ b }: { b: Block }) {
  if (b.g === 'calls') return <Row line={b.rows[0].line} to={b.rows[b.rows.length - 1].line}><Calls b={b} /></Row>
  if (b.g === 'sets') return <Sets b={b} />
  return <One n={b.n} />
}
const FEW = 3
/** Many keys set to the same number: the first ones, and how many more. */
function Sets({ b }: { b: Extract<Block, { g: 'sets' }> }) {
  const [all, setAll] = useState(false), n = b.nodes.length, l = all || n <= 6 ? b.nodes : b.nodes.slice(0, FEW)
  return <Row line={b.nodes[0].line} to={b.nodes[n - 1].line} quiet={b.helper || b.op === '='}><span className="ln many">{l.map((x, i) => <span key={i}><K k={x.key} of={x.of} dim={b.helper} left />{i < l.length - 1 && ','}</span>)}{n > 6 && <button type="button" className="lnk" onClick={() => setAll(a => !a)}>{all ? 'show fewer' : `and ${n - FEW} more`}</button>}<b className="verb">{b.op === '=' ? '=' : { '+': 'go up by', '-': 'go down by', '*': 'are multiplied by', '/': 'are divided by' }[b.op]}</b><span className="v">{n1(b.e)}</span></span></Row>
}
const inner = (n: Extract<Node, { t: 'in' }>, at: Where, root: Where): Where => (n.loop ? null : n.dice || n.shown ? at : go(n.at ?? '?', at, root))
const One = ({ n }: { n: Node }) => <Here line={n.line}><One1 n={n} /></Here>
/** What else decides how likely a branch is. */
const Odds = ({ c, more }: { c?: Cond; more?: [string | number, Cond | null][] }) => <>{c && <p className="cond"><b className="if">Only if</b><C c={c} top /></p>}{more?.map(([f, m], i) => <p className="cond" key={i}>Its chance times <span className="v">{f}</span>{m && <><b className="and">if</b><C c={m} top /></>}</p>)}</>
function One1({ n }: { n: Node }) {
  const { at, root } = useContext(Ctx)
  if (n.t === 'raw') return <Row line={n.line}><pre className="raw" title="Script that has no words yet">{n.s}</pre></Row>
  if (n.t === 'math') return <Row line={n.line} quiet={n.helper && !n.result}><span className="eq"><span className="lhs">{n.result && <span className="res" title="The function that calls this one goes on with this value">Result:</span>}{n.var ? <code title="A variable of the game, not a key of MEIOU">{n.key}</code> : <K k={n.key} of={n.of} dim={n.helper} left />}<b className="verb">{VERB[n.op]}</b></span><span className="rhs"><E e={n.e} /><Sum e={n.e} /></span></span></Row>
  if (n.t === 'say') return <Row line={n.line} quiet={!!n.quiet}><CallOr s={n.s} /></Row>
  if (n.t === 'in' && n.shown) return <Row line={n.line}><Shown n={n} /></Row>
  const part = n.t === 'in' && n.dice ? shares(n.b) : null
  if (part) return <Row line={n.line}><p className="cond"><Dices size={13} aria-hidden /><em className="place">One of these by chance</em></p>{part.map((x, i) => <div className="dice" key={i}><p><b>{pct(x.share)}</b><i style={{ '--w': x.share } as React.CSSProperties} /></p><Odds c={x.c} more={x.more} /><Steps l={x.b} /></div>)}</Row>
  if (n.t === 'in') return <Row line={n.line}><p className="cond">{n.dice ? <Dices size={13} aria-hidden /> : n.loop ? <Repeat size={13} aria-hidden /> : <CornerDownRight size={13} aria-hidden />}<em className="place"><Say s={n.s} /></em>{n.c && <At at={inner(n, at, root)}><b className="and">where</b><C c={n.c} top /></At>}</p>{n.more && <Odds more={n.more} />}<At at={inner(n, at, root)}><Steps l={n.b} /></At></Row>
  return <Row line={n.line}>{n.arms.map((a, i) => <Fragment key={i}><p className="cond"><b className="if">{n.t === 'while' ? 'As long as' : i ? (a.c ? 'or if' : 'otherwise') : 'If'}</b>{a.c && <C c={a.c} top />}</p><Steps l={a.b} /></Fragment>)}</Row>
}
/** What stands in a tooltip only: the player reads it, nothing of it happens here. */
function Shown({ n }: { n: Extract<Node, { t: 'in' }> }) {
  const [open, setOpen] = useState(false)
  return <div className="shown"><p className="cond"><Twist open={open} name="the tooltip" onClick={() => setOpen(o => !o)} /><Eye size={13} aria-hidden />Only shown to the player, not done here</p>{open && <Steps l={n.b} />}</div>
}
const PART = 90
function Steps({ l }: { l: Node[] }) {
  const b = useMemo(() => blocks(l), [l]), [n, setN] = useState(PART)
  if (!b.length) return <div className="steps"><p className="why">Nothing happens.</p></div>
  return <div className="steps">{b.slice(0, n).map((x, i) => <Step key={i} b={x} />)}{b.length > n && <Btn small onClick={() => setN(n + PART * 3)}>{(b.length - n).toLocaleString('en-US')} more steps</Btn>}</div>
}
/** What changes how much the computer likes a choice. Behind a click: it is often longer than what the choice does. */
function Weights({ l, what = 'this weight' }: { l: [string | number, Cond | null][]; what?: string }) {
  const [open, setOpen] = useState(false)
  return <div className="weights"><button type="button" className="lnk" aria-expanded={open} onClick={() => setOpen(!open)}>{l.length} {l.length === 1 ? 'thing changes' : 'things change'} {what}</button>{open && l.map(([f, c], i) => <p className="cond" key={i}>times <span className="v">{f}</span>{c && <><b className="and">if</b><C c={c} /></>}</p>)}</div>
}
function Sections({ told, plain }: { told: Told1; plain?: boolean }) {
  const some = told.sections.filter(s => s.b?.length || s.c || (s.name && s.name.n !== 'no_localisation'))
  if (!some.length) return <p className="why">It does nothing: its script is empty or switched off.</p>
  return <>{some.map((s, i) => <section key={i} className="sec">
    {(s.title || s.name) && <h4 {...(plain ? {} : { 'data-line': s.line })}>{s.title}{s.name && s.name.n !== 'no_localisation' && <span> {s.name.text ? <>“{s.name.text}”</> : <code>{s.name.n}</code>}</span>}{s.ai != null && <small title="How much the computer likes this choice, compared with the others"> computer: weight {s.ai}</small>}</h4>}
    {s.aiMore && <Weights l={s.aiMore} />}
    {s.c && <p className="cond">{s.b && <b className="if">Only if</b>}<C c={s.c} top /></p>}{s.b && <Steps l={s.b} />}
  </section>)}</>
}
/** One function told in sentences and formulas. */
export function Told({ told, code, gitRef, named, room, root }: { told: Told1; code: Code; gitRef: string; named: boolean; room: number; root: Where }) {
  return <Numbered told={told} look={{ code, gitRef, named, room, depth: 0, num: null, at: root, root, same: NONE, line: 0, first: null, outer: null }}><div className="told">{told.about?.more && <Weights l={told.about.more} what="the waiting time" />}<Sections told={told} /></div></Numbered>
}
