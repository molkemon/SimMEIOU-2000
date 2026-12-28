import { ChevronRight, Search } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import { type Call, type Cost, type Fn, isWrite, type Key, type Told as Told1 } from '../../lib/code'
import { fnScope, HOW, letterName, madeSay, ms, often, yearWords } from '../../lib/codesearch'
import { choices } from '../../lib/told'
import type { Where } from '../../lib/toldnumbers'
import { oneOf } from '../../lib/url'
import { useParam, useText } from '../../state/router'
import { Btn, Busy, cx, Seg, Sel } from '../../ui/base'
import { count } from './Cards'
import { FnChip, KeyChip } from './chips'
import { Elsewhere, Mistakes, type PanelProps, Parts, Say, Spot } from './Detail'
import { NumbersControl, NumbersNote } from './numbers'
import { Script } from './Script'
import { only, useNames } from './state'
import { Told, useTold } from './Told'
import { about, Gap, howSay, Menu, MenuRow, NamesSwitch, Time } from './ui'

type Show = 'words' | 'script' | 'both'
const showC = oneOf<Show>('words', 'script', 'both')
/** From this width on, words and script fit side by side. */
const BOTH = 900
const STEPS: Record<string, [one: string, many: string]> = { check: ['check', 'checks'], arith: ['calculation', 'calculations'], scope: ['change of scope', 'changes of scope'], export: ['number read from the game', 'numbers read from the game'], flag: ['flag set or cleared', 'flags set or cleared'], event: ['event started', 'events started'], modifier: ['modifier given or taken', 'modifiers given or taken'], other: ['other step', 'other steps'] }
/** Time in one line; more of it when it is asked for. */
function Price({ c }: { c: Cost }) {
  const run = c.per === 'run', total = c.total ?? c.own, kinds = Object.entries(c.kinds ?? {}).filter(([k, n]) => k !== 'idle' && n >= 1).sort((a, b) => b[1] - a[1]), rest = c.own != null && c.total != null && c.own < c.total * 0.999
  const rows: [string, string][] = [['Its own work', rest ? about(c) + ms(c.own) : ''], ['In what it calls', rest ? about(c) + ms(c.total! - c.own!) : ''], ['One run', !run && c.n ? about(c) + ms(total! / c.n) : ''], ['How we know', howSay(c)], ['Its steps', kinds.map(([k, n]) => `${Math.round(n).toLocaleString('en-US')} ${(STEPS[k] ?? [k, k])[Math.round(n) === 1 ? 0 : 1]}`).join(', ')]]
  return <dl className="cd-facts">{rows.filter(r => r[1]).map(([a, b]) => <div key={a}><dt>{a}</dt><dd>{b}</dd></div>)}</dl>
}
function Fold<T>({ l, n = 24, children }: { l: T[]; n?: number; children: (x: T) => React.ReactNode }) { const [all, setAll] = useState(false); return <p className="cd-chips">{(all ? l : l.slice(0, n)).map(children)}{l.length > n && <button type="button" className="lnk" onClick={() => setAll(a => !a)}>{all ? 'Show fewer' : `${(l.length - n).toLocaleString('en-US')} more`}</button>}</p> }
/** Keys by class, so that a long list says something. */
function Keys({ l, names }: { l: { key: Key; note: string }[]; names: boolean }) {
  const g = useMemo(() => { const m = new Map<string, { name: string; low: boolean; l: typeof l }>(); for (const x of l) { const c = x.key.cls, id = c?.id ?? '', o = m.get(id); if (o) o.l.push(x); else m.set(id, { name: c?.name ?? 'Without a class', low: c?.scope === 'scratch', l: [x] }) } return [...m.values()].sort((a, b) => Number(a.low) - Number(b.low) || b.l.length - a.l.length) }, [l])
  return <>{g.map(x => <div className="cd-keys" key={x.name}><h4>{x.name}</h4><Fold l={x.l} n={14}>{o => <KeyChip key={o.key.i} k={o.key} note={o.note} dim={x.low} named={names} />}</Fold></div>)}</>
}
/** Functions with what they do, and a note at the right. */
function Rows({ l, n = 30 }: { l: { f: Fn; note: React.ReactNode }[]; n?: number }) {
  const [all, setAll] = useState(false)
  return <><ul className="cd-rows">{(all ? l : l.slice(0, n)).map(({ f, note }) => <li key={f.i}><span><FnChip f={f} />{(f.title || f.text) && <small>{f.title || f.text}</small>}</span><span className="op">{note}</span></li>)}</ul>{l.length > n && <button type="button" className="lnk more" onClick={() => setAll(a => !a)}>{all ? 'Show fewer' : `${(l.length - n).toLocaleString('en-US')} more`}</button>}</>
}
const OPS: Record<string, string> = { '+': '+', '-': '\u2212', '*': '\u00d7', '/': '\u00f7' }, NO_CALLS: Record<string, string>[] = []
const when = (s: string) => s.replace(/\bevery 1 (\w+?)s?\b/, 'every $1').replace(/\(1 things change/, '(1 thing changes')
const nobody = (f: Fn, d?: Told1) => (f.elsewhere ? `Used by ${f.elsewhere}, which are not read here.` : f.kind === 'effect' || f.kind === 'trigger' ? 'Nothing in the script calls it.' : f.kind !== 'event' ? 'The game itself uses it.' : !d?.about ? 'Nothing we can see starts it.' : /by chance/i.test(d.about.when) ? `No other script starts it, the game does: ${when(d.about.when).replace(/^B/, 'b')}.` : 'Nothing we can see starts it.')

export function FnPanel({ f, code, gitRef, width, wide }: PanelProps & { f: Fn }) {
  const room = width >= BOTH, [show, setShow] = useParam('xv', showC, room ? 'both' : 'words'), [names] = useNames(), [callP, setCall] = useText('xn'), [more, setMore] = useState(false), first = useTold(gitRef, f.name, f.kind, null), setPart = useText('xi')[1]
  // one function is called in several ways: each has its own formulas
  const calls = first.data?.calls ?? NO_CALLS, want = callP.startsWith(`${f.name}~`) ? Math.max(0, Math.min(calls.length - 1, +callP.slice(f.name.length + 1) || 0)) : 0, other = useTold(gitRef, f.name, f.kind, calls[want] ?? null, want > 0), d = want ? other.data ?? first.data : first.data, error = first.error ?? (want ? other.error : null)
  const labels = useMemo(() => choices(code, calls), [code, calls]), box = useRef<HTMLDivElement>(null), split = show === 'both' && room, scope = fnScope(f.scopes), root: Where = scope === 'country' || scope === 'province' ? scope : 'any'
  const clear = () => box.current?.querySelectorAll('.at').forEach(x => x.classList.remove('at'))
  // the line under the pointer is marked in the words and in the script
  const mark = (e: React.MouseEvent) => {
    const el = (e.target as Element).closest<HTMLElement>('[data-line]'), host = box.current
    if (!host || !el || el.classList.contains('at')) return
    clear(); el.classList.add('at')
    const from = +el.dataset.line!, last = +(el.dataset.to ?? from)
    if (el.closest('.scr')) { const l = [...host.querySelectorAll<HTMLElement>('.told [data-line]')], hit = l.filter(x => +x.dataset.line! <= from && +(x.dataset.to ?? x.dataset.line!) >= from).pop() ?? l.find(x => +x.dataset.line! >= from && +x.dataset.line! < from + 9); hit?.classList.add('at'); return }
    const sc = host.querySelector('.scr'), lines = [...host.querySelectorAll<HTMLElement>('.scr [data-line]')].filter(x => +x.dataset.line! >= from && +x.dataset.line! <= last)
    lines.forEach(x => x.classList.add('at'))
    if (lines[0] && sc) { const r = lines[0].getBoundingClientRect(), b = sc.getBoundingClientRect(); if (r.top < b.top || r.bottom > b.bottom) sc.scrollTop += r.top - b.top - b.height / 3 }
  }
  const toLine = (e: React.MouseEvent) => { const l = (e.target as Element).closest<HTMLElement>('.st > .no')?.parentElement?.dataset.line; if (!l || show !== 'words') return; setShow(room ? 'both' : 'script', true); setTimeout(() => { const t = box.current?.querySelector<HTMLElement>(`.scr [data-line="${l}"]`); t?.classList.add('at'); t?.scrollIntoView({ block: 'center' }) }, 60) }
  const t = useMemo(() => {
    const w = new Map<Key, Set<string>>(), r = new Map<Key, Set<string>>(), mixed = f.touches.some(x => x.scope === 'c') && f.touches.some(x => x.scope === 'p')
    for (const x of f.touches) { const m = isWrite(x.op) ? w : r; let s = m.get(x.key); if (!s) m.set(x.key, (s = new Set())); if (isWrite(x.op) && x.op !== '=') s.add(OPS[x.op]); const l = letterName(x.scope); if (l && mixed && x.key.cls?.scope === 'both') s.add(l) }
    const out = (m: typeof w) => [...m].map(([key, s]) => ({ key, note: [...s].join(' ') })), list = (l: Call[], side: 'from' | 'to') => { const m = new Map<Fn, number>(); for (const c of l) m.set(c[side], (m.get(c[side]) ?? 0) + c.places); return [...m].map(([fn, n]) => ({ fn, n })).sort((a, b) => b.n - a.n) }
    // whose calls cost the most comes first, where that is known
    const by = f.cost?.by, time = (x: { fn: Fn }) => by?.[x.fn.i] ?? 0, callers = list(f.callers, 'from').sort((a, b) => time(b) - time(a))
    return { w: out(w), r: out(r), callees: list(f.calls, 'to').map(x => ({ f: x.fn, note: x.n > 1 ? count(x.n, 'call') : '' })), places: f.callers.reduce((a, c) => a + c.places, 0), callers: callers.map(x => ({ f: x.fn, note: <>{time(x) > 0 && <b title="Calculated: its time in a game year, shared out by the number of calls, and never more than the caller itself takes">≈ {ms(time(x))} a year</b>}{x.n > 1 && <span>{count(x.n, 'call')}</span>}</> })) }
  }, [f]), year = f.text ? undefined : yearWords(code).get(f), text = f.text || year?.text, c = f.cost, script = () => { setPart(null); setShow('script', true) }
  const what = () => (
    <section className="cd-told" ref={box} onMouseOver={mark} onMouseLeave={clear} onClick={toLine}>
      <div className="cd-bar">
        <Seg small label="How to show it" value={show} onChange={v => setShow(v)} options={[{ id: 'words', label: 'Words', title: 'What the script does, in sentences and formulas. Conditions stand as the script has them. The game keeps three decimals of every number, so long formulas can come out a little different' }, { id: 'script', label: 'Script' }, { id: 'both', label: 'Both' }]} />
        {want === 0 && <NumbersNote country={root === 'country'} />}<Gap />
        {show !== 'script' && <Menu label="View" width={340} on={names}>
          <MenuRow label="Names"><NamesSwitch /></MenuRow>
          <NumbersControl gitRef={gitRef} country={root === 'country'} />
        </Menu>}
      </div>
      {calls.length > 14 && <div className="cd-ways">Called for <Sel label="Called with" value={String(want)} onChange={v => setCall(`${f.name}~${v}`)} options={calls.map((_, i) => ({ id: String(i), label: labels[i] || `call ${i + 1}` }))} /><small>{calls.length} of its calls are listed</small></div>}
      {calls.length > 1 && calls.length <= 14 && <div className="cd-ways" role="radiogroup" aria-label="Called with">Called for {calls.map((x, i) => <button type="button" role="radio" key={i} aria-checked={i === want} title={Object.entries(x).map(([a, b]) => `${a} = ${b}`).join('\n')} onClick={() => setCall(i ? `${f.name}~${i}` : null)}>{labels[i] || `call ${i + 1}`}</button>)}</div>}
      {!!d?.left?.length && show !== 'script' && <p className="cd-left">Other calls also use {d.left.map((x, i) => <span key={x}>{i > 0 && ', '}<code>{x}</code></span>)}</p>}
      {error && !d ? <p className="cd-none">{error.message}</p> : !d ? <p className="cd-none"><Busy>Reading its script</Busy></p> : (
        <div className={cx('cd-split', split && 'side', show === 'both' && !room && 'below', want > 0 && other.isFetching && 'dim')}>
          {show !== 'script' && <Told told={d} code={code} gitRef={gitRef} named={names} root={root} room={Math.max(38, Math.floor(((split ? width / 2 : width) - 90) / 6.8))} />}
          {show !== 'words' && <Script text={d.script} from={d.from} code={code} args={d.args} />}
        </div>
      )}
    </section>
  )
  const list = [
    { id: 'do', label: 'What it does', body: what },
    { id: 'by', label: 'Called by', n: t.callers.length, title: count(t.places, 'call'), half: true, body: () => (t.callers.length ? <>{t.places > t.callers.length && <p className="cd-note">{count(t.places, 'call')} in {count(t.callers.length, 'function')}</p>}<Rows l={t.callers} />{t.callers.length > 30 && <Btn small icon={<Search size={13} />} onClick={() => only({ call: f.name })}>List them</Btn>}</> : <p className="cd-none">{nobody(f, first.data)}</p>) },
    ...(t.callees.length ? [{ id: 'calls', label: 'Calls', n: t.callees.length, half: true, body: () => <Rows l={t.callees} /> }] : []),
    ...(t.w.length ? [{ id: 'w', label: 'Writes', n: t.w.length, title: 'Keys it changes', half: true, body: () => <Keys l={t.w} names={names} /> }] : []), ...(t.r.length ? [{ id: 'r', label: 'Reads', n: t.r.length, title: 'Keys it asks for', half: true, body: () => <Keys l={t.r} names={names} /> }] : []),
  ]
  return (
    <>
      {text && <p className="cd-say"><Say code={code} s={text} />{f.old && <span className="cd-old" title="The script changed after this sentence was written. What stands below is made from the script of today.">changed since described</span>}</p>}
      {first.data?.about && <p className="cd-note">{when(first.data.about.when)}{first.data.about.once && ', only once in a game'}{first.data.about.hidden && ', the player does not see it'}</p>}
      <Mistakes code={code} x={f} />
      <div className="cd-line">{c && (c.total ?? c.own) != null && <><span><b><Time c={c} each={false} /></b> {c.per === 'run' ? 'each time it runs' : 'a year'}{c.n != null && c.n > 0 && c.per !== 'run' && `, runs ${often(c.n)}`}</span><button type="button" className="cd-more" aria-expanded={more} title={HOW[c.how].text} onClick={() => setMore(m => !m)}><ChevronRight size={13} aria-hidden />Details</button></>}<Spot code={code} f={f} onLine={script} /><Elsewhere x={f} when="When does it run" /></div>
      {more && c && <Price c={c} />}
      {f.file.generated && <p className="cd-note">{madeSay(f.file.generated, code)}</p>}
      <Parts list={list} wide={wide} />
    </>
  )
}
