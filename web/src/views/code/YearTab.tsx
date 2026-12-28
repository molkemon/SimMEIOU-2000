import { ArrowRight, ChevronRight } from 'lucide-react'
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { type Class, type Code, type Fn, type Key, readSel, selOf, type YearPart } from '../../lib/code'
import { dayOf, type Hit, reach, stepEvents, type StepRef, whenRuns, yearly, yearSpans, yearSteps } from '../../lib/codegraph'
import { flag } from '../../lib/url'
import { setParams, useParam, useText } from '../../state/router'
import { Btn, cx, Empty, Tick } from '../../ui/base'
import { ClassChip, FnChip, SystemChip, type TabProps, to } from './chips'
import { Few, steps } from './extras/parts'
import { many, num, Pick, say } from './maps/parts'
import { arrows, Bar, Gap, ms, Time } from './ui'
import './maps.css'

const HOWS = ['runs', 'writes', 'reads'] as const, SAYS = { runs: 'runs it', writes: 'writes it', reads: 'reads it' }, IS = { runs: 'runs', writes: 'written', reads: 'read' }
const thing = (c: Code, s: string): Key | Fn | Class | null => { const r = readSel(c, s); return r?.t === 'key' ? r.key : r?.t === 'fn' ? r.fn : r?.t === 'class' ? r.cls : null }
/** What a step does with the chosen thing every time it runs. Empty: only single events lead there. */
const always = (l?: Hit[]) => l?.filter(h => !h.single) ?? []
const count = (l: Iterable<Hit[]>, how: Hit['how']) => { let n = 0; for (const h of l) if (always(h).some(x => x.how === how)) n++; return n }
const Mark = ({ how }: { how: Hit['how'] }) => <i className={cx('d', how)} aria-hidden />

/** What the game does in which month, one line per step. */
export default function YearTab({ code, sel }: TabProps) {
  const x = thing(code, sel), [only, setOnly] = useParam('yo', flag, false), [all, setAll] = useParam('yx', flag, false), [span] = useText('yp'), [flips, setFlips] = useState<ReadonlySet<string>>(new Set()), [at, setAt] = useState('jan')
  const hits = useMemo(() => (x ? whenRuns(code, x) : null), [code, x]), spans = useMemo(() => yearSpans(code.year), [code]), body = useRef<HTMLDivElement>(null), begun = useRef(false)
  const by = useMemo(() => { const m = new Map<YearPart, StepRef[]>(); for (const s of yearSteps(code)) { const l = m.get(s.part); if (l) l.push(s); else m.set(s.part, [s]) } return m }, [code])
  const flip = useCallback((id: string) => setFlips(s => { const n = new Set(s); if (!n.delete(id)) n.add(id); return n }), [])
  const jump = useCallback((id: string, smooth: boolean) => { const el = body.current?.querySelector(`[data-span="${CSS.escape(id)}"]`); el?.scrollIntoView({ block: 'start', behavior: smooth && !matchMedia('(prefers-reduced-motion: reduce)').matches ? 'smooth' : 'auto' }) }, [])
  useEffect(() => { jump(span || 'jan', begun.current); begun.current = true }, [span, jump])
  // something new was chosen: show the first step that has to do with it, unless one is in sight
  useEffect(() => {
    if (!hits?.size || !body.current) return
    const l = [...hits].sort((a, b) => Number(!always(a[1]).length) - Number(!always(b[1]).length)).map(e => e[0]), months = new Set(spans.filter(s => s.month).flatMap(s => s.parts)), row = (s: StepRef) => body.current?.querySelector(`[data-step="${CSS.escape(`${s.part.id}:${s.n}`)}"]`), b = body.current.getBoundingClientRect()
    if (l.some(s => { const r = row(s)?.getBoundingClientRect(); return r && r.top >= b.top + 30 && r.bottom <= b.bottom })) return
    row(l.find(s => months.has(s.part) && always(hits.get(s)).length) ?? l[0])?.scrollIntoView({ block: 'center' })
  }, [hits, spans])
  const scrolled = (e: React.UIEvent<HTMLElement>) => { const b = e.currentTarget, y = b.getBoundingClientRect().top + 60; let id = ''; for (const s of b.querySelectorAll<HTMLElement>('[data-span]')) if (s.getBoundingClientRect().top <= y) id = s.dataset.span!; if (id && id !== at) setAt(id) }
  if (!code.year.length) return <div className="cm"><div className="center"><Empty title="No calendar for this version">The list of what the game runs in which month is not there yet.</Empty></div></div>
  const strong = hits ? [...hits.values()].filter(l => always(l).length).length : 0, weak = (hits?.size ?? 0) - strong
  return (
    <div className="cm cm-year">
      <Bar label="Year">
        <Pick code={code} value={x} onPick={y => setParams({ see: selOf(y) }, true)} placeholder="When does a function run, when does a key change?" />
        {hits && x && <p className="cm-answer" role="status">{hits.size ? <>{HOWS.map(h => ({ h, n: count(hits.values(), h) })).filter(e => e.n).map(({ h, n }) => <span key={h}><Mark how={h} />{IS[h]} in {many(n, 'step')}</span>)}{weak > 0 && <span className="dimm rest" title="Only an event that chance or a player starts leads there, so it happens to single countries">{num(weak)} {strong ? 'more ' : ''}through single events</span>}</> : <span title={'kind' in x ? 'A click of a player, a decision, a chance event or the interface may still start it.' : 'Only events outside of the calendar, decisions or the interface touch it.'}>{say(x)} is in no step of the calendar.</span>}</p>}
        <Gap />
        {hits && hits.size > 0 && <Tick checked={only} onChange={v => setOnly(v)}>Only these steps</Tick>}
        <Btn small on={all} title="Shows of every step what it does, writes and reads" onClick={() => { setFlips(new Set()); setAll(!all) }}>Open all</Btn>
      </Bar>
      <nav className="cm-strip" aria-label="Parts of the year" onKeyDown={arrows}>{spans.map(s => {
        const mine = hits ? s.parts.flatMap(p => by.get(p) ?? []).map(e => hits.get(e)).filter(l => !!l) : []
        return <button type="button" key={s.id} aria-current={s.id === at ? 'true' : undefined} tabIndex={s.id === at ? 0 : -1} disabled={!s.parts.length} title={s.title || 'Nothing runs in this month'} onClick={() => { setParams({ yp: s.id }, true); jump(s.id, true) }}><b>{s.name}</b>{mine.length > 0 && <span>{HOWS.map(h => ({ h, n: count(mine, h) })).filter(e => e.n).map(({ h, n }) => <span key={h} title={`${SAYS[h]}: ${many(n, 'step')}`}><Mark how={h} />{n}</span>)}</span>}</button>
      })}</nav>
      <div className={cx('cm-ybody', !!hits?.size && 'asked')} ref={body} onScroll={scrolled} onKeyDown={steps('[data-row]')}>{spans.map(s => <div key={s.id} data-span={s.id}>{s.parts.map(p => {
        const l = by.get(p) ?? [], sum = s.id === 'start' ? { ms: 0, sure: true } : yearly(l), shown = only && hits ? l.filter(e => always(hits.get(e)).length) : l, single = only && hits ? l.filter(e => hits.has(e) && !always(hits.get(e)).length) : [], about = `p:${p.id}`, more = `s:${p.id}`
        if (!shown.length && !single.length) return null
        const row = (e: StepRef) => <Step key={e.n} code={code} s={e} hit={hits?.get(e)} faded={!!hits?.size && !always(hits.get(e)).length} open={flips.has(`${p.id}:${e.n}`) !== all} onFlip={flip} />
        return (
          <section key={p.id}>
            <header><h3>{p.name}</h3><small>{p.when}</small><small>{many(l.length, 'step')}</small>{sum.ms > 0 && <small title={`Of the steps that run every year, with everything they call${sum.sure ? '' : '. A part of it was not measured but counted or estimated'}`}>{sum.sure ? '' : '≈ '}{ms(sum.ms)} a year</small>}{p.text && <button type="button" className="cm-turn" aria-expanded={flips.has(about)} onClick={() => flip(about)}>About this part<ChevronRight size={13} aria-hidden /></button>}</header>
            {p.text && flips.has(about) && <p className="cm-text">{p.text}</p>}
            <ol>{shown.map(row)}</ol>
            {single.length > 0 && <><button type="button" className="cm-turn alone" aria-expanded={flips.has(more)} onClick={() => flip(more)}>{many(single.length, 'step')} only through single events<ChevronRight size={13} aria-hidden /></button>{flips.has(more) && <ol>{single.map(row)}</ol>}</>}
          </section>
        )
      })}</div>)}</div>
    </div>
  )
}

/** Writing and reading by the same way are told once. */
const ways = (hit: Hit[]) => { const m = new Map<string, { hows: Hit['how'][]; via: Fn[]; single: boolean }>(); for (const h of hit) { const id = h.via.map(f => f.i).join(), e = m.get(id); if (e) e.hows.push(h.how); else m.set(id, { hows: [h.how], via: h.via, single: h.single }) } return [...m.values()] }
/** The first and the last two of a long way, null for what is between. */
const short = (l: Fn[]): (Fn | null)[] => (l.length > 4 ? [l[0], null, ...l.slice(-2)] : l)

const Step = memo(function Step({ code, s, hit, faded, open, onFlip }: { code: Code; s: StepRef; hit?: Hit[]; faded: boolean; open: boolean; onFlip: (id: string) => void }) {
  const id = `${s.part.id}:${s.n}`, sure = always(hit)
  return (
    <li className={cx(faded && 'faded', open && 'open')} data-step={id} data-row="">
      <div className="row" onClick={e => { if (!(e.target as Element).closest('a, button')) onFlip(id) }}>
        <span className="n">{s.n + 1}</span><span className="day">{dayOf(s.part, s.step.day)}</span>
        <button type="button" aria-expanded={open} onClick={() => onFlip(id)}>{s.step.name}<ChevronRight size={13} aria-hidden /></button>
        {s.fn ? <a className="chip-f" {...to(s.fn)} tabIndex={open ? undefined : -1}>{s.fn.name}</a> : <code title="Not found in this version">{s.step.event}</code>}
        <small>{s.step.only}</small>
        <span className="rel">{HOWS.filter(h => sure.some(e => e.how === h)).map(h => <span key={h}><Mark how={h} />{SAYS[h]}</span>)}{hit && !sure.length && <small>single events</small>}</span>
        <span className="cost"><Time c={s.cost} /></span>
      </div>
      {open && <More code={code} s={s} hit={hit} />}
    </li>
  )
})
function More({ code, s, hit }: { code: Code; s: StepRef; hit?: Hit[] }) {
  const r = useMemo(() => (s.fn ? reach(code, s.fn, stepEvents(code)) : null), [code, s]), sys = code.system.get(s.step.system ?? '') ?? s.fn?.system
  return (
    <div className="more">
      <p>{s.step.text}</p>
      <dl>
        {hit && ways(hit).map(({ hows, via, single }) => <div key={hows[0]}><dt><Mark how={hows[0]} />{hows.length > 1 ? 'Writes and reads it' : SAYS[hows[0]].replace(/^./, c => c.toUpperCase())}</dt><dd className="via">{via.length > 1 ? short(via.slice(1)).map((f, i) => <span key={i}>{i > 0 && <ArrowRight size={12} aria-label="then" />}{f ? <FnChip f={f} /> : <small title={via.map(v => v.name).join(' > ')}>{num(via.length - 4)} more</small>}</span>) : <span>in the event itself</span>}{single && <small>through a single event</small>}</dd></div>)}
        <Classes l={r?.writes} t="Writes" /><Classes l={r?.reads} t="Reads" />
        {sys && <div><dt>Part of the mod</dt><dd><SystemChip s={sys} /></dd></div>}
      </dl>
    </div>
  )
}
/** The classes a step writes or reads, the ones with the most keys first; what is only shown comes last. */
function Classes({ l, t }: { l?: Map<Class, Set<Key>>; t: string }) {
  const s = useMemo(() => [...(l ?? [])].sort((a, b) => Number(a[0].system.id === 'display') - Number(b[0].system.id === 'display') || b[1].size - a[1].size), [l])
  return s.length ? <div><dt>{t}</dt><dd><Few list={s} n={5} render={([c, k]) => <ClassChip key={c.id} c={c} note={`${num(k.size)} ${k.size === 1 ? 'key' : 'keys'}`} />} /></dd></div> : null
}
