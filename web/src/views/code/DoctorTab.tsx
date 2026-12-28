import { useVirtualizer } from '@tanstack/react-virtual'
import { ChevronRight, Eye, EyeOff } from 'lucide-react'
import { memo, useMemo, useRef } from 'react'
import { amount, diagnose, type Finding, fineText, type Group, groupText, pick, plural, SURE, type Sure, toLook } from '../../lib/codecheck'
import { list, oneOf } from '../../lib/url'
import { setParams, useParam, useText } from '../../state/router'
import { store } from '../../state/store'
import { Btn, cx, Empty, Sel, Tick } from '../../ui/base'
import { shortRef, useSourceOf } from '../../ui/SourcePicker'
import { FnChip, KeyChip, KindIcon, type TabProps, to } from './chips'
import { CopyBtn, Fns, Keys, Place, steps } from './extras/parts'
import { Bar, Gap, Menu } from './ui'
import './extras.css'

/** Findings that somebody does not want to see again. Kept in the browser, for all versions. */
const hidden = store({ ids: [] as string[] }, { key: 'simmeiou-code-doctor', pick: s => s })
const hide = (id: string, on: boolean) => hidden.set(s => ({ ids: on ? [...s.ids, id] : s.ids.filter(x => x !== id) }))
const KIND: Record<string, Group['of'][]> = { all: ['line', 'key', 'function', 'event', 'argument'], key: ['key'], function: ['function', 'argument'], event: ['event'] }
const kindC = oneOf('all', 'key', 'function', 'event'), FEW = 8, NONE: string[] = []
const n = (v: number) => v.toLocaleString('en-US')

const Row = memo(function Row({ f, off, who, blob }: { f: Finding; off: boolean; who: string; blob: string | null }) {
  const first = f.keys[0], says = f.fn ? f.fn.title || f.fn.text : '', text = f.note || says
  return (
    <div className={cx('cx-row', off && 'off')} data-row="">
      <div className="what">
        <KindIcon kind={f.spot ? 'file' : f.missing ? 'none' : first ? 'key' : f.fn!.kind} />
        <div>{f.spot ? <span className="cx-place cx-spot">{f.spot.file ? <a {...to(f.spot.file)}>{f.spot.path}</a> : f.spot.path}:{blob ? <a href={`${blob}${f.spot.path}#L${f.spot.line}`} target="_blank" rel="noreferrer" title="This line on GitHub">{f.spot.line}</a> : f.spot.line}</span> : f.missing ? <><code className="cx-missing">{f.missing}</code>{f.fn && <> in calls of <FnChip f={f.fn} /></>}{f.meant && <span className="cx-meant">Perhaps {typeof f.meant === 'string' ? <code>{f.meant}</code> : 'code' in f.meant ? <KeyChip k={f.meant} raw /> : <FnChip f={f.meant} />}</span>}</> : first ? <span className="cx-chips"><Keys list={f.keys} /></span> : <FnChip f={f.fn!} />}
          {text && <p title={f.note ? says || undefined : undefined}>{text}</p>}</div>
      </div>
      <div className="at">{f.fn ? <Place f={f.fn} /> : first?.line ? <span className="cx-place">vars.txt:{first.line}</span> : null}</div>
      <div className="who" data-who={who}>{who && f.by.length > 0 && <Fns list={f.by} />}</div>
      <Btn small kind="ghost" className="hide" icon={off ? <Eye size={14} /> : <EyeOff size={14} />} title={off ? 'Show it again' : 'Hide it: it is meant this way'} aria-label={off ? 'Show it again' : 'Hide it'} onClick={() => hide(f.id, !off)} />
    </div>
  )
})
const Why = ({ g }: { g: Group }) => <div className="cx-why"><dl><div><dt>What it is</dt><dd>{g.what}</dd></div><div><dt>In the game</dt><dd>{g.effect}</dd></div><div><dt>What to do</dt><dd>{g.fix}</dd></div></dl>{g.blind && <p>{g.blind}</p>}</div>
const Cols = ({ g }: { g: Group }) => <div className="cx-cols" aria-hidden><span>{g.head ?? { key: 'Key', function: 'Function', event: 'Event', argument: 'Argument', line: 'Line' }[g.of]}</span><span>{g.of !== 'line' && g.list.some(f => f.fn || f.keys.length) ? 'Line' : ''}</span><span>{g.who}</span><span /></div>
const Sign = ({ s }: { s: Sure }) => <span className={`cx-sure s-${s}`} title={SURE[s].text}>{SURE[s].name}</span>

/** One group with all its rows, however many. */
function Whole({ g, off, version, blob }: { g: Group; off: ReadonlySet<string>; version: string; blob: string | null }) {
  const host = useRef<HTMLDivElement>(null), v = useVirtualizer({ count: g.list.length, getScrollElement: () => host.current, estimateSize: () => 46, overscan: 12, getItemKey: i => g.list[i].id, scrollMargin: 0 })
  return (
    <div className="cx-page" ref={host} onKeyDown={steps('[data-row]')}>
      <header className="cx-title"><Sign s={g.sure} /><small>{amount(g)}</small><CopyBtn text={() => groupText(g, version)} /></header><Why g={g} />
      {g.list.length ? <><Cols g={g} /><div style={{ height: v.getTotalSize(), position: 'relative' }}>{v.getVirtualItems().map(i => <div key={i.key} data-index={i.index} ref={v.measureElement} className="cx-virt" style={{ transform: `translateY(${i.start}px)` }}><Row f={g.list[i.index]} off={off.has(g.list[i.index].id)} who={g.who} blob={blob} /></div>)}</div></> : <Empty title="Nothing here">Nothing is left with this choice.</Empty>}
    </div>
  )
}

/** What is probably wrong in the script of a version, found by the map of the code: one list of groups that open. */
export default function DoctorTab({ code, gitRef }: TabProps) {
  const [dg] = useText('dg'), [ds] = useText('ds'), [kind, setKind] = useParam('dk', kindC, 'all'), [dh] = useText('dh'), [flips, setFlips] = useParam('dx', list, NONE), ids = hidden.use(s => s.ids), off = useMemo(() => new Set(ids), [ids]), src = useSourceOf(gitRef), fine = useMemo(() => fineText(pick(diagnose(code).filter(g => KIND[kind].includes(g.of)), ds, off, true)), [code, kind, ds, off]), version = src?.kind === 'pr' ? src.label : src?.label ?? shortRef(gitRef)
  const found = useMemo(() => diagnose(code), [code]), all = useMemo(() => found.filter(g => KIND[kind].includes(g.of)), [found, kind]), groups = useMemo(() => pick(all, ds, off, dh === '1'), [all, ds, off, dh])
  const systems = useMemo(() => { const m = new Map<string, number>(); for (const g of pick(all, '', off, dh === '1')) for (const f of g.list) m.set(f.system.id, (m.get(f.system.id) ?? 0) + 1); return code.systems.filter(s => m.get(s.id)).map(s => ({ id: s.id, label: `${s.name} (${n(m.get(s.id)!)})` })) }, [all, code, off, dh])
  const look = toLook(groups), away = useMemo(() => found.reduce((a, g) => a + g.list.filter(f => off.has(f.id)).length, 0), [found, off]), one = groups.find(g => g.id === dg)
  const choose = (id: string | null) => setParams({ dg: id }, true), flip = (id: string) => setFlips(flips.includes(id) ? flips.filter(x => x !== id) : [...flips, id])
  const group = (g: Group) => {
    const open = flips.includes(g.id) !== (g.sure === 'sure'), why = flips.includes(`${g.id}?`), few = g.list.length > FEW + 2
    return (
      <section key={g.id} className={cx('cx-group', open && 'open')}>
        <button type="button" className="cx-fold" data-row="" aria-expanded={open} onClick={() => flip(g.id)}><ChevronRight size={14} aria-hidden /><b>{g.title}</b>{g.sure === 'tidy' || g.sure === 'guide' ? <span /> : <Sign s={g.sure} />}<small>{amount(g)}</small></button>
        {open && <div className="in">
          <p className="cx-tools"><button type="button" className="cm-turn" aria-expanded={why} onClick={() => flip(`${g.id}?`)}>Why it matters and what to do<ChevronRight size={13} aria-hidden /></button><CopyBtn text={() => groupText(g, version)} /></p>
          {why && <Why g={g} />}
          <Cols g={g} />{(few ? g.list.slice(0, FEW) : g.list).map(f => <Row key={f.id} f={f} off={off.has(f.id)} who={g.who} blob={code.blob} />)}
          {few && <button type="button" className="cm-turn alone" onClick={() => choose(g.id)}>Show all {n(g.list.length)}</button>}
        </div>}
      </section>
    )
  }
  return (
    <div className="cx cx-doctor">
      <Bar label="Doctor">
        {one ? <nav className="cm-crumbs"><a href="#" onClick={e => { e.preventDefault(); choose(null) }}>All findings</a><i>/</i><b>{one.title}</b></nav> : <><h2>{look ? `${plural(look, 'thing')} to look at` : 'Nothing to look at'}</h2><small className="cx-in">in {version}</small></>}
        <Gap />
        <Sel label="Part of the mod" value={ds} onChange={v => setParams({ ds: v || null })} options={[{ id: '', label: 'Part: all' }, ...systems]} /><Sel label="Kind" value={kind} onChange={v => setKind(v)} options={[{ id: 'all', label: 'Kind: all' }, { id: 'key', label: 'Keys only' }, { id: 'function', label: 'Functions only' }, { id: 'event', label: 'Events only' }]} />
        {away > 0 && <Menu label="View" on={dh === '1'}><div className="cm-opt"><Tick checked={dh === '1'} onChange={v => setParams({ dh: v ? '1' : null })}>Show {plural(away, 'hidden one')}</Tick></div></Menu>}
      </Bar>
      {one ? <Whole key={one.id} g={one} off={off} version={version} blob={code.blob} /> : (
        <div className="cx-page" onKeyDown={steps('[data-row]')}>
          {!look && <Empty title={ds || kind !== 'all' ? 'Nothing to look at here' : 'Nothing found'}>No check found a probable mistake.</Empty>}
          {groups.filter(g => g.list.length && g.sure !== 'tidy' && g.sure !== 'guide').map(group)}
          {(['tidy', 'guide'] as const).map(s => { const l = groups.filter(g => g.sure === s && g.list.length), open = flips.includes(`${s}*`); return l.length > 0 && <div key={s} className="cx-rest"><button type="button" className="cx-fold" data-row="" aria-expanded={open} onClick={() => flip(`${s}*`)}><ChevronRight size={14} aria-hidden /><b>{SURE[s].name}</b><span /><small>{n(l.reduce((a, g) => a + g.list.length, 0))}</small></button>{open && <div className="in"><p className="dimm">{SURE[s].text}.</p>{l.map(group)}</div>}</div> })}
          {fine && <div className="cx-rest"><button type="button" className="cx-fold" data-row="" aria-expanded={flips.includes('fine')} onClick={() => flip('fine')}><ChevronRight size={14} aria-hidden /><b>Checked and fine</b></button>{flips.includes('fine') && <div className="in"><p className="dimm">{fine.replace(/^Checked and fine: /, '').replace(/^./, c => c.toUpperCase())}</p></div>}</div>}
        </div>
      )}
    </div>
  )
}
