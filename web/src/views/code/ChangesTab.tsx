import { useVirtualizer } from '@tanstack/react-virtual'
import { CalendarDays, ChevronRight, ExternalLink, RotateCcw } from 'lucide-react'
import { memo, type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import type { Code, Fn, YearPart } from '../../lib/code'
import { whenRuns } from '../../lib/codegraph'
import { changesText, countOf, type Differences, differences, type How, pairUp, plural, ripple, under } from '../../lib/codecheck'
import { oneOf } from '../../lib/url'
import { link, setParams, useParam, useText } from '../../state/router'
import { Btn, Busy, cx, Empty, Sel } from '../../ui/base'
import { shortRef, SourceDialog, useMerged } from '../../ui/SourcePicker'
import { VersionList } from '../../ui/Versions'
import { FnChip, KindIcon, type TabProps } from './chips'
import { useAgainsts, useCodeDiff, useNameOf, usePrOf, useSourceNow } from './extras/data'
import { CopyBtn, Few, Fns, Keys, Lines, Place, steps } from './extras/parts'
import { useNames, waited } from './state'
import { Bar, Gap, Menu, MenuHead, MenuItem, MenuRow, NamesSwitch } from './ui'
import './extras.css'

type Show = 'all' | How | 'new' | 'gone' | 'keys' | 'figures'
const showC = oneOf<Show>('all', 'works', 'numbers', 'same', 'new', 'gone', 'keys', 'figures')
const SHORT = 14
interface Look { names: boolean; open: ReadonlySet<string>; flip: (id: string) => void }

/** Who feels the change of a function, and when in the year it runs. */
function Effects({ f, code, open, flip }: { f: Fn; code: Code; open: boolean; flip: () => void }) {
  const r = useMemo(() => ripple(f, 3), [f]), parts = useMemo(() => { const m = new Map<YearPart, string[]>(); for (const [s, hits] of whenRuns(code, f)) if (hits.some(h => h.how === 'runs')) m.set(s.part, [...(m.get(s.part) ?? []), s.step.name]); return [...m] }, [f, code])
  if (!r.keys.length && !parts.length) return null
  const near = r.steps[0]?.length ?? 0
  return (
    <footer className="cx-eff">
      {parts.length > 0 && <p className="months"><CalendarDays size={13} aria-hidden /><Few list={parts} n={2} render={([p, l]) => <a key={p.id} href={link('code', '', { tab: 'year' })} title={l.join('\n')}>{p.name}</a>} /></p>}
      {r.keys.length > 0 && <button type="button" className="cm-turn" aria-expanded={open} onClick={flip}>Writes {plural(r.keys.length, 'key')}{near ? `, read by ${plural(near, 'other function')}` : ', which no other function reads'}<ChevronRight size={13} aria-hidden /></button>}
      {r.keys.length > 0 && <dl className={cx(open && 'open')}><dt>Writes</dt><dd><Keys list={r.keys} n={8} raw={false} /></dd>{r.steps.map((s, i) => <div key={i} style={{ display: 'contents' }}><dt>{i ? `Step ${i + 1}` : 'Read by'}<small>{s.length.toLocaleString('en-US')}</small></dt><dd><Fns list={s} n={i ? 6 : 12} /></dd></div>)}</dl>}
    </footer>
  )
}
const Card = memo(function Card({ e, code, look }: { e: Differences['parts'][number]['changed'][number]; code: Code; look: Look }) {
  const { x, fn, how, also } = e, id = `${fn.kind}:${fn.name}`, script = how === 'same' && !!x.raw?.length, lines = script ? x.raw! : x.lines, rows = useMemo(() => { const l = pairUp(lines, how === 'numbers'); return how === 'numbers' ? under(l) : l }, [lines, how]), all = look.open.has(id) || rows.length <= SHORT + 4, says = fn.title || fn.text
  return (
    <article className="cx-card" data-row="">
      <header><KindIcon kind={fn.kind} /><h4><FnChip f={fn} /></h4><Place f={fn} />{how === 'numbers' && <small title="The logic is the same, only numbers differ">only numbers</small>}{script && <small title="In words it reads the same as before, so these are the lines of the script">reads the same in words, lines of the script</small>}{says && <p title={fn.text || undefined}>{says}</p>}</header>
      {rows.length > 0 ? <Lines rows={all ? rows : rows.slice(0, SHORT)} code={code} names={look.names || script} script={script} /> : <p className="cx-none">The change does not show in words.</p>}
      {!all && <button type="button" className="cx-more" onClick={() => look.flip(id)}>{(rows.length - SHORT).toLocaleString('en-US')} more lines</button>}
      {!!x.cut && <p className="cx-none">{plural(x.cut, 'more line')} left out.</p>}
      {also.length > 0 && <p className="cx-also">The same change in <Fns list={also} n={6} /></p>}
      <Effects f={fn} code={code} open={look.open.has(`e:${id}`)} flip={() => look.flip(`e:${id}`)} />
    </article>
  )
})

function List({ d, code, show, system, names, head }: { d: Differences; code: Code; show: Show; system: string; names: boolean; head: ReactNode }) {
  const host = useRef<HTMLDivElement>(null), [open, setOpen] = useState<ReadonlySet<string>>(new Set()), look = useMemo<Look>(() => ({ names, open, flip: id => setOpen(s => { const n = new Set(s); if (!n.delete(id)) n.add(id); return n }) }), [names, open])
  const items = useMemo(() => {
    const out: { id: string; tall: number; at: ReactNode }[] = [], want = (h: How | 'new') => show === 'all' || show === h, n = (l: { also: Fn[] }[]) => l.reduce((a, e) => a + 1 + e.also.length, 0)
    for (const p of d.parts) {
      if (system && p.system.id !== system) continue
      const l = p.changed.filter(e => e.how !== 'same' && want(e.how)), like = p.changed.filter(e => e.how === 'same' && want('same')), seen = like.filter(e => e.x.raw?.length), same = like.filter(e => !e.x.raw?.length), fresh = want('new') ? p.fresh : []
      if (!l.length && !like.length && !fresh.length) continue
      out.push({ id: `s:${p.system.id}`, tall: 46, at: <h3 className="cx-sys">{p.system.name}<small>{[l.length && `${n(l)} changed`, fresh.length && `${fresh.length} new`, like.length && `${plural(n(like), 'function')} that ${n(like) === 1 ? 'reads' : 'read'} the same`].filter(Boolean).join(', ')}</small></h3> })
      for (const e of [...l, ...seen]) out.push({ id: `${e.fn.kind}:${e.fn.name}`, tall: 210, at: <Card e={e} code={code} look={look} /> })
      if (fresh.length) out.push({ id: `n:${p.system.id}`, tall: 40 + fresh.length * 44, at: <section className="cx-new">{show !== 'new' && <h4>New</h4>}<Few list={fresh} n={show === 'new' ? 200 : 8} render={f => <div key={f.i} data-row=""><KindIcon kind={f.kind} /><p><FnChip f={f} />{(f.title || f.text) && <span>{f.title || f.text}</span>}</p><Place f={f} /></div>} /></section> })
      if (same.length) out.push({ id: `r:${p.system.id}`, tall: 50, at: <section className="cx-same"><h4>Changed, but reads the same</h4><p><Fns list={same.flatMap(e => [e.fn, ...e.also])} n={show === 'same' ? 200 : 6} /></p></section> })
    }
    if (d.gone.length && !system && (show === 'all' || show === 'gone')) out.push({ id: 'gone', tall: 120, at: <section className="cx-same"><h3 className="cx-sys">Removed<small>{plural(d.gone.length, 'function')} the other version has</small></h3><p><Few list={d.gone} n={show === 'gone' ? 400 : 24} render={x => <code key={x.kind + x.name} className="cx-gone">{x.name}</code>} /></p></section> })
    if ((d.keys.fresh.length || d.keys.gone.length) && !system && (show === 'all' || show === 'keys')) out.push({ id: 'keys', tall: 200, at: <section className="cx-same"><h3 className="cx-sys">Keys<small>{d.keys.fresh.length} new names, {d.keys.gone.length} gone</small></h3>
      {d.keys.fresh.length > 0 && <><h4>New{d.keys.freed > 0 && <small>{plural(d.keys.freed, 'of them is a free slot', 'of them are free slots')} now</small>}</h4><p><Keys list={d.keys.fresh} n={show === 'keys' ? 400 : 16} /></p></>}
      {d.keys.gone.length > 0 && <><h4>Gone{d.keys.used > 0 && <small>{plural(d.keys.used, 'of them was a free slot', 'of them were free slots')} before</small>}</h4><p><Few list={d.keys.gone} n={show === 'keys' ? 400 : 16} render={k => <code key={k} className="cx-gone">{k}</code>} /></p></>}</section> })
    return out
  }, [d, code, show, system, look])
  const v = useVirtualizer({ count: items.length, getScrollElement: () => host.current, estimateSize: i => items[i].tall, overscan: 5, scrollMargin: 0, getItemKey: i => items[i].id })
  useEffect(() => { host.current?.scrollTo({ top: 0 }) }, [show, system])
  return (
    <div className="cx-page" ref={host} onKeyDown={steps('[data-row]')}>
      {head}
      {!items.length ? <Empty title="Nothing here">Nothing has changed with this choice.</Empty> : <div style={{ height: v.getTotalSize(), position: 'relative' }}>{v.getVirtualItems().map(i => <div key={i.key} data-index={i.index} ref={v.measureElement} className="cx-virt" style={{ transform: `translateY(${i.start}px)` }}>{items[i.index].at}</div>)}</div>}
      {d.more > 0 && show === 'all' && <p className="cx-none">{plural(d.more, 'more function')} changed. Two versions that are closer to each other show all of them.</p>}
    </div>
  )
}
/** The first time both versions are read and compared: says how long it has been. */
function Comparing({ name }: { name: string }) {
  const [s, setS] = useState(0), [second] = useState(() => Date.now() - waited.at < 90_000)
  useEffect(() => { const t = setInterval(() => setS(x => x + 1), 1000); return () => clearInterval(t) }, [])
  return <div className="center"><Empty title={`${second ? 'Step 2 of 2: comparing' : 'Comparing'} with ${name}`}>If nobody has opened that version yet, this takes up to half a minute{second && ' more'}. Later it opens at once.<p className="cv-wait"><Busy>{s > 1 ? `${s} seconds so far` : 'Reading both versions'}</Busy></p></Empty></div>
}

/** What a version does differently from another one, in plain words. */
export default function ChangesTab({ code, gitRef }: TabProps) {
  const [va] = useText('va'), [show, setShow] = useParam<Show>('vk', showC, 'all'), [vs] = useText('vs'), [vn] = useText('vn'), [tipP] = useText('vt'), tip = tipP === '1', [choose, setChoose] = useState(false), known = useAgainsts(gitRef), against = va || known[0]?.id || '', name = useNameOf(against, known), here = useSourceNow(gitRef), there = useSourceNow(against), pr = usePrOf(here), version = pr && !here?.pr ? `#${pr.n}` : here?.kind === 'commit' ? shortRef(gitRef) : here?.label ?? shortRef(gitRef)
  const { data, error, isFetching, refetch } = useCodeDiff(gitRef, against, tip), d = useMemo(() => (data ? differences(code, data) : undefined), [code, data]), [named, setNamed] = useNames(), names = vn ? vn === '1' : named, newer = here && there && Date.parse(there.date) > Date.parse(here.date)
  const count = (k: Show) => (!d ? 0 : k === 'new' ? d.fresh : k === 'gone' ? d.gone.length : k === 'keys' ? d.keys.fresh.length + d.keys.gone.length : k === 'works' || k === 'numbers' || k === 'same' ? d[k] : d.works + d.numbers + d.same + d.fresh)
  // addresses of before had a name of their own for this choice
  useEffect(() => { if (vn) { setNamed(vn === '1'); setParams({ vn: null }) } }, [vn]) // eslint-disable-line react-hooks/exhaustive-deps
  const set = (k: Show) => setShow(k, true), of = (p: Differences['parts'][number]) => countOf(p, show === 'all' ? undefined : show as How) + (show === 'all' || show === 'new' ? p.fresh.length : 0), whole = show === 'gone' || show === 'keys' || show === 'figures'
  const more = known.filter(k => k.id !== against).slice(0, 4), compareWith = (id: string) => setParams({ va: id === known[0]?.id ? null : id }, true), parts = d?.parts.map(p => ({ p, n: of(p) })).filter(x => x.n || x.p.system.id === vs) ?? []
  const kinds: { id: Show; label: string; say: (n: number) => string }[] = [{ id: 'works', label: 'Work differently', say: n => `${plural(n, 'function')} ${n === 1 ? 'works' : 'work'} differently` }, { id: 'numbers', label: 'Only numbers', say: n => `only numbers differ in ${plural(n, 'function')}` }, { id: 'same', label: 'Read the same', say: n => `${plural(n, 'function')} ${n === 1 ? 'reads' : 'read'} the same` }, { id: 'new', label: 'New', say: n => plural(n, 'new function') }, { id: 'gone', label: 'Removed', say: n => plural(n, 'removed function') }, { id: 'keys', label: 'Keys', say: n => `${plural(n, 'key')} came or went` }]
  const present = kinds.filter(k => count(k.id)), title = !d ? 'What changed' : d.none ? 'No difference in the logic' : show === 'figures' ? 'Numbers and knobs' : show !== 'all' ? kinds.find(k => k.id === show)!.say(count(show)).replace(/^./, c => c.toUpperCase()) : d.works ? kinds[0].say(d.works) : d.numbers ? `Only numbers changed, in ${plural(d.numbers, 'function')}` : d.fresh || d.gone.length ? 'Functions came or went' : 'Nothing works differently'
  const head = d && <header className="cx-head"><h2>{title}</h2>{pr && <p className="cx-pr">{pr.url ? <a href={pr.url} target="_blank" rel="noreferrer">#{pr.n} {pr.title}<ExternalLink size={12} aria-hidden /></a> : <>#{pr.n} {pr.title}</>}</p>}<p>in {version}, compared with {name}{data?.base ? <> as it was when both split (<code>{data.base.slice(0, 9)}</code>). <button type="button" className="lnk" title={`Also what ${name} got since then: it stands here as missing or older`} onClick={() => setParams({ vt: '1' }, true)}>Compare with it as it is now</button></> : tip ? <> as it is now. <button type="button" className="lnk" onClick={() => setParams({ vt: null }, true)}>Only what {version} did itself</button></> : <>.{newer && ' That one is newer: what it got since then stands here as missing.'}</>}</p>
    {show === 'all' ? <p className="cx-links">Also: {present.filter(k => k.id !== 'works' || !d.works).map(k => <span key={k.id}><button type="button" className="lnk" onClick={() => set(k.id)}>{k.say(count(k.id))}</button></span>)}<span><button type="button" className="lnk" title="Every number of the script that has another value, with the knobs that move it" onClick={() => set('figures')}>numbers and knobs</button></span></p> : <p className="cx-links"><button type="button" className="lnk" onClick={() => set('all')}>All changes</button></p>}
    {show === 'all' && <Other other={data?.other} blob={code.blob} url={pr?.url} />}</header>
  return (
    <div className="cx cx-changes">
      <Bar label="Changes">
        <span className="dimm">Compared with</span>
        <Menu label={name || 'Choose a version'} align="start" width={420} className="cx-with" title={there?.sha ? `${there.sha.slice(0, 9)} by ${there.author}` : 'Choose another version'}>{more.length > 0 && <MenuHead>Or with</MenuHead>}{more.map(k => <MenuItem key={k.id} title={k.hint} onClick={() => compareWith(k.id)}>{k.label}</MenuItem>)}<MenuItem onClick={() => setChoose(true)}>Another version or a pull request …</MenuItem><LastMerged now={gitRef} /></Menu>
        <Gap />
        {d && !d.none && <>
          <Sel label="Kind of change" value={show} onChange={set} options={[{ id: 'all', label: `All changes (${count('all').toLocaleString('en-US')})` }, ...kinds.filter(k => count(k.id) || k.id === show).map(k => ({ id: k.id, label: `${k.label} (${count(k.id).toLocaleString('en-US')})` })), { id: 'figures', label: 'Numbers and knobs' }]} />
          {!whole && <Sel label="Part of the mod" value={vs} onChange={v => setParams({ vs: v || null }, true)} options={[{ id: '', label: 'Part: all' }, ...parts.map(({ p, n }) => ({ id: p.system.id, label: `${p.system.name} (${n.toLocaleString('en-US')})` }))]} />}
          <Menu label="View" width={320} on={names}><MenuRow label="Names"><NamesSwitch /></MenuRow><div className="cm-opt"><CopyBtn text={() => changesText(d, version, against.startsWith('commit:') ? `${shortRef(against)}${there?.date ? ` of ${there.date.slice(0, 10)}` : ''}` : name)}>Copy the changes as text</CopyBtn></div></Menu>
        </>}
      </Bar>
      {show === 'figures' && against ? <div className="cx-page cx-figs">{head}<VersionList key={against} id={gitRef} against={{ id: against, label: name }} code={code} onLogic={() => set('works')} /></div>
        : d ? d.none ? <div className="cx-page">{pr && <p className="cx-pr">#{pr.n} {pr.title}</p>}{data?.other && <Other other={data.other} blob={code.blob} url={pr?.url} />}<Empty title="The same logic">{version} and {name} do the same: no function, event, decision or key differs. <button type="button" className="lnk" onClick={() => setChoose(true)}>Compare with another version</button></Empty></div> : <List d={d} code={code} show={show} system={whole ? '' : vs} names={names} head={head} />
          : error && !isFetching ? <div className="center"><Empty title="These versions could not be compared"><p>{error.message}</p><p className="row cv-wait"><Btn icon={<RotateCcw size={15} />} onClick={() => void refetch()}>Try again</Btn><Btn onClick={() => setChoose(true)}>Choose another version</Btn></p></Empty></div>
            : against === gitRef && against ? <Empty title="This is the same version">Choose another one to compare it with.</Empty> : <Comparing name={name || 'the version before'} />}
      {choose && <SourceDialog title="Compare with" value={against} onPick={s => compareWith(s.id)} onClose={() => setChoose(false)} />}
    </div>
  )
}
/** What came into the branch last, with one click. */
function LastMerged({ now }: { now: string }) {
  const s = useMerged(true, 1)?.[0]
  return <><MenuHead>What one pull request did</MenuHead>{s ? <MenuItem on={s.id === now} title={`Merged on ${s.date.slice(0, 10)}, compared with the commit before it`} onClick={() => setParams({ cref: s.id, va: s.base_sha ? `commit:${s.base_sha}` : null, vk: null, vs: null, see: null }, true)}>Last merged: {s.label}</MenuItem> : <p className="cm-opt dimm"><Busy>Looking for the last merged one</Busy></p>}</>
}
/** Changed files that hold no functions: counted by folder, listed when somebody asks. */
function Other({ other, blob, url }: { other?: Record<string, string[]>; blob: string | null; url?: string }) {
  const [open, setOpen] = useState(false), l = Object.entries(other ?? {}).filter(e => e[1].length).sort((a, b) => b[1].length - a[1].length)
  if (!l.length) return null
  const first = l.filter(e => !e[0].includes('.')).slice(0, 3), rest = l.filter(e => !first.includes(e)).reduce((a, e) => a + e[1].length, 0), say = (k: string) => k.split('/').pop()!.replace(/_/g, ' ')
  return <div className="cx-other"><button type="button" className="cm-turn" aria-expanded={open} onClick={() => setOpen(!open)}>More changed files, not shown here: {first.map(([k, f]) => `${plural(f.length, 'file')} with ${say(k)}`).join(', ')}{rest > 0 && `${first.length ? ' and ' : ''}${rest.toLocaleString('en-US')} more`}<ChevronRight size={13} aria-hidden /></button>{open && <><dl>{l.map(([k, f]) => <div key={k}><dt>{k}</dt><dd><Few list={f} n={12} render={p => (blob ? <a key={p} href={blob + p.split('/').map(encodeURIComponent).join('/')} target="_blank" rel="noreferrer" title={`${p}\nThe file on GitHub`}><code>{p.split('/').pop()}</code></a> : <code key={p} title={p}>{p.split('/').pop()}</code>)} /></dd></div>)}</dl>{url && <p><a className="lnk" href={/\/pull\/\d+$/.test(url) ? `${url}/files` : url} target="_blank" rel="noreferrer">The lines that differ, on GitHub</a></p>}</>}</div>
}
