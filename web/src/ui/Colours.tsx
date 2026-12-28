import { ArrowRightLeft, Copy, Pencil, Plus, Trash2 } from 'lucide-react'
import { type CSSProperties, useId, useState } from 'react'
import { apart, hex, readHex, SEE, type Sight, SIGHTS } from '../lib/colour'
import { cssGradient, diverges, FIRST, LINES, palette } from '../lib/palettes'
import { allCss, asText, type Choice, cleanName, fromText, MARKS, markFaults, type Own, tones, VISIONS, type Vision, weakParts } from '../lib/scheme'
import { usedBy } from '../lib/looks'
import { faults, hardFor, lineFaults, safeFor } from '../lib/sight'
import { THEMES } from '../map/Stage'
import { colours, setVision } from '../state/colours'
import { looks, repaintAll } from '../state/looks'
import { isDark, toast, ui } from '../state/store'
import { Badge, Btn, copy, cx, Modal, Seg, Sel, Tick } from './base'
import { HelpLink } from './HelpLink'
import { Mark, PaletteList } from './PaletteList'
import './colours.css'

/** A palette while somebody makes it. */
interface Draft { /** The palette it was before. */ from?: string; name: string; low: string; /** null: grey on dark, nearly white on light. */ mid: string | null; high: string; kind: 'd' | 's' }
const START: Record<Draft['kind'], Draft> = { d: { kind: 'd', name: '', low: '#c0392b', mid: null, high: '#2980b9' }, s: { kind: 's', name: '', low: '#20404a', mid: null, high: '#ffe9a8' } }
const codeOf = (d: Draft) => [d.kind, d.low.slice(1), ...(d.mid ? [d.mid.slice(1)] : d.kind === 'd' ? ['auto'] : []), d.high.slice(1)].join('-')
const draftOf = ({ code, name }: Own): Draft => { const [kind, ...c] = code.split('-'), mid = c.length === 3 && c[1] !== 'auto' ? `#${c[1]}` : null; return { from: code, name, kind: kind as Draft['kind'], low: `#${c[0]}`, mid, high: `#${c.at(-1)}` } }
const EYE: Record<Sight, string> = { deutan: 'red-green blindness (deutan)', protan: 'red-green blindness (protan)', tritan: 'blue-yellow blindness (tritan)' }

function Field({ label, value, onChange }: { label: string; value: string; onChange: (hex: string) => void }) {
  const [t, setT] = useState<string | null>(null)
  return (
    <span className="colfield"><span>{label}</span><input type="color" aria-label={label} value={value} onChange={e => { setT(null); onChange(e.target.value) }} />
      <input type="text" aria-label={`${label}, as text`} spellCheck={false} maxLength={9} value={t ?? value} className={cx(t != null && !readHex(t) && 'bad')} onChange={e => { setT(e.target.value); const h = readHex(e.target.value); if (h && e.target.value.replace('#', '').trim().length === 6) onChange(h) }} onBlur={() => { const h = t != null && readHex(t); if (h) onChange(h); setT(null) }} /></span>
  )
}
/** What to know about a palette, honestly. */
function notes(code: string): string[] {
  const l = [hardFor(faults(code))], d = diverges(code)
  if (d) for (const dark of [true, false]) { const p = palette(code, dark), i = 128 * 3; if (apart([p[i], p[i + 1], p[i + 2]], hex(THEMES[dark ? 'dark' : 'light'].land)) < 0.03) l.push(`On the ${dark ? 'dark' : 'light'} map the middle looks like land without a value.`) }
  return l.filter(Boolean)
}
const Bars = ({ code }: { code: string }) => <div className="colbars">{[true, false].map(dark => <span key={String(dark)} style={{ background: THEMES[dark ? 'dark' : 'light'].land, color: dark ? '#e8eeee' : '#15242a' }}><i style={{ background: cssGradient(palette(code, dark)) }} />{dark ? 'dark' : 'light'}</span>)}</div>

function Editor({ d, onChange, onDone }: { d: Draft; onChange: (d: Draft) => void; onDone: () => void }) {
  const code = codeOf(d), said = notes(code), safe = safeFor(faults(code)), own = colours.use(s => s.own), twice = own.some(o => o.code === code && code !== d.from)
  const save = () => {
    const o: Own = { code, name: cleanName(d.name) || 'My colours' }
    if (d.from && d.from !== code) repaintAll(d.from, code)
    colours.set(s => ({ own: d.from ? s.own.map(x => (x.code === d.from ? o : x)) : [...s.own, o], ...(d.from ? { diff: s.diff === d.from ? code : s.diff, seq: s.seq === d.from ? code : s.seq } : d.kind === 'd' ? { diff: code, swap: false } : { seq: code }) }))
    onDone()
  }
  return (
    <form className="coledit" onSubmit={e => { e.preventDefault(); if (!twice) save() }}>
      <label className="colname">Name<input type="text" value={d.name} maxLength={40} placeholder="My colours" onChange={e => onChange({ ...d, name: e.target.value })} /></label>
      <div className="colfields"><Field label={d.kind === 'd' ? 'Lower' : 'Low'} value={d.low} onChange={low => onChange({ ...d, low })} />
        {d.mid && <Field label="Middle" value={d.mid} onChange={mid => onChange({ ...d, mid })} />}<Field label={d.kind === 'd' ? 'Higher' : 'High'} value={d.high} onChange={high => onChange({ ...d, high })} /></div>
      <Tick checked={!!d.mid} onChange={v => onChange({ ...d, mid: v ? (d.kind === 'd' ? '#c8c8c8' : '#7fa88a') : null })}>{d.kind === 'd' ? 'Own middle, else grey on dark and white on light' : 'With a colour in the middle'}</Tick>
      <Bars code={code} />
      <p className={cx('hintline', said.length > 0 && 'hard')} role="status">{twice ? 'You have these colours already.' : said.join(' ') || (safe && `${safe[0].toUpperCase()}${safe.slice(1)}.`)}</p>
      <div className="row"><Btn small kind="primary" type="submit" disabled={twice}>{d.from ? 'Save' : 'Save and use'}</Btn><Btn small onClick={onDone}>Cancel</Btn></div>
    </form>
  )
}

function Mine({ draft, setDraft }: { draft: Draft | null; setDraft: (d: Draft | null) => void }) {
  const own = colours.use(s => s.own), dark = isDark(), [text, setText] = useState(''), [sure, setSure] = useState(''), found = fromText(text), of = looks.use(s => s.of), going = own.find(o => o.code === sure), n = going ? usedBy(of, sure) : 0, c = colours.use(), main = going && (c.diff === sure ? 'lower and higher' : c.seq === sure ? 'values' : '')
  const add = () => {
    if (!found) return
    if (!own.some(o => o.code === found.code)) colours.set(s => ({ own: [...s.own, found] }))
    toast(`“${found.name}” is in your list`, 'ok'); setText('')
  }
  const drop = (o: Own) => { if (sure !== o.code) return setSure(o.code); setSure(''); colours.set(s => ({ own: s.own.filter(x => x.code !== o.code), ...(s.diff === o.code && VISIONS[s.vision].set), ...(s.seq === o.code && { seq: 'survey' }) })) }
  return (
    <section className="colmine"><h3>Your own</h3>
      {own.length > 0 && !draft && <ul>{own.map(o => <li key={o.code}><i style={{ background: cssGradient(palette(o.code, dark)) }} /><span title={o.name}>{o.name}</span>
        <Btn small kind="ghost" icon={<Pencil size={13} />} title={`Change “${o.name}”`} aria-label={`Change “${o.name}”`} onClick={() => setDraft(draftOf(o))} /><Btn small kind="ghost" icon={<Copy size={13} />} title="Copy as text, to give it to somebody" aria-label={`Copy “${o.name}” as text`} onClick={() => void copy(asText(o)).then(() => toast('Copied. Others can paste it here, under “Your own”.', 'ok'))} />
        <Btn small kind={sure === o.code ? 'danger' : 'ghost'} icon={<Trash2 size={13} />} title={`Delete “${o.name}”`} aria-label={`Delete “${o.name}”`} onClick={() => drop(o)} onBlur={() => setSure('')}>{sure === o.code ? 'Really?' : undefined}</Btn></li>)}</ul>}
      {going && (n > 0 || main) && <p className="hintline" role="status">{n > 0 && `${n} value${n > 1 ? 's' : ''} on the map still use${n > 1 ? '' : 's'} “${going.name}” and keep${n > 1 ? '' : 's'} its colours. `}{main && `It is also your choice for ${main}, which goes back to the ready colours.`}</p>}
      {draft ? <Editor key={draft.from ?? draft.kind} d={draft} onChange={setDraft} onDone={() => setDraft(null)} /> : <>
        <div className="row"><Btn small icon={<Plus size={13} />} onClick={() => setDraft(START.d)}>New palette for differences</Btn><Btn small icon={<Plus size={13} />} onClick={() => setDraft(START.s)}>For values</Btn></div>
        <div className="colpaste"><input type="text" value={text} placeholder="Paste a palette somebody gave you" aria-label="Paste a palette" spellCheck={false} onChange={e => setText(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); add() } }} /><Btn small disabled={!found} onClick={add}>Add</Btn></div>
        {text.trim() && !found && <p className="hintline">That is no palette. It looks like d-c0392b-auto-2980b9 Red and blue.</p>}</>}
    </section>
  )
}

/** Everything that the colours touch, in small. */
function Preview({ c, seq }: { c: Choice; seq: string }) {
  const dark = isDark(), [eye, setEye] = useState<'' | Sight>(''), id = useId().replace(/\W/g, ''), t = dark ? 0 : 1, set = LINES[c.lines].set, look = tones(c, dark)
  const rows: [string, string, string, number][] = [['Food price', '1.31', '1.18', -10], ['Fuel price', '0.84', '0.97', 15], ['Savings', '212M', '231M', 9]]
  return (
    <section className="colshow"><div className="row"><h3>Preview</h3><Sel label="Preview as seen with" value={eye} onChange={setEye} options={[{ id: '', label: 'as you see it' }, ...SIGHTS.map(s => ({ id: s, label: `as seen with ${EYE[s]}` }))]} /></div>
      {eye && <svg width={0} height={0} aria-hidden><filter id={id}><feColorMatrix type="matrix" values={[0, 3, 6].map(i => [...SEE[eye].slice(i, i + 3), 0, 0].join(' ')).join(' ') + ' 0 0 0 1 0'} /></filter></svg>}
      <div className="colbox" style={{ ...allCss(c, dark), ...(eye && { filter: `url(#${id})` }) } as CSSProperties}>
        <div className="colscale"><i style={{ background: cssGradient(palette(c.diff, dark, c.swap)) }} /><span>lower in B</span><span>the same</span><span>higher in B</span></div>
        <table className="vals"><thead><tr><th>Measure</th><th><i className="ka" />A</th><th><i className="kb" />B</th><th>Change</th></tr></thead><tbody>{rows.map(([n, a, b, p]) => <tr key={n}><th>{n}</th><td>{a}</td><td>{b}</td><td className="chg"><u className={p < 0 ? 'neg' : 'pos'} style={{ width: `${Math.abs(p) * 2.8}%` }} /><span>{p < 0 ? '−' : '+'}{Math.abs(p)}%</span></td></tr>)}</tbody></table>
        <p className="row"><Badge kind="ok">fine</Badge><Badge kind="warn">look at it</Badge><Badge kind="bad">wrong</Badge></p>
        <svg viewBox="0 0 320 74" className="collines" role="img" aria-label="Eight lines">{set.map((s, i) => <path key={i} d={`M2 ${8 + i * 8.4}C80 ${i % 2 ? 2 : 70} 170 ${66 - i * 8} 318 ${6 + ((i * 5) % 8) * 8.6}`} fill="none" stroke={s[t]} strokeWidth={2} strokeDasharray={FIRST[i] || undefined} />)}</svg>
        <div className="colscale"><i style={{ background: cssGradient(palette(seq, dark)) }} /><span>low</span><span>high</span></div>
      </div>
      {look.moved && <p className="hintline">Run A and run B are not blue and orange with this choice: that would look too much like lower and higher.</p>}
    </section>
  )
}

/** The colours of this browser, for everybody who uses it: no rights needed, nothing goes to the server. */
export function ColoursDialog() {
  const c = colours.use(), dark = isDark(), t = dark ? 0 : 1, close = () => ui.set({ panel: 'none' }), [draft, setDraft] = useState<Draft | null>(null), weak = weakParts(c)
  const now = draft ? (draft.kind === 'd' ? { ...c, diff: codeOf(draft), swap: false } : c) : c
  return (
    <Modal label="Colours" className="colours" onClose={close}>
      <header><h2>Colours <HelpLink page="Colours" what="colours" /></h2></header>
      <div className="coleye"><span>Colour vision</span><Seg<Vision> label="Colour vision" value={c.vision} onChange={setVision} options={(Object.keys(VISIONS) as Vision[]).map(v => ({ id: v, label: VISIONS[v].label }))} />
        <small>{weak.length ? `Hard to tell apart with this: ${weak.join(', ')}.` : 'One click changes differences, good and bad, lines and bars together. Kept in this browser only.'}</small></div>
      <div className="colcols scroll">
        <div className="colpick">
          <section><div className="row"><h3>Lower and higher</h3><Btn small kind="ghost" on={c.swap} icon={<ArrowRightLeft size={13} />} onClick={() => colours.set(s => ({ swap: !s.swap }))}>Swap the ends</Btn></div><PaletteList first="d" only value={c.diff} onPick={diff => colours.set({ diff })} /></section>
          <section><h3>Values</h3><PaletteList first="s" only value={c.seq} onPick={seq => colours.set({ seq })} /></section>
          <section><h3>Good and bad</h3><div role="radiogroup" aria-label="Good and bad">{Object.keys(MARKS).map(id => <button type="button" role="radio" key={id} aria-checked={id === c.marks} className={cx('palrow', id === c.marks && 'on')} onClick={() => colours.set({ marks: id })}><b>{MARKS[id].set[t].map(x => <i key={x} style={{ background: x }} />)}</b><span>{MARKS[id].label}</span><Mark f={markFaults(id)} /></button>)}</div></section>
          <section><h3>Lines and bars</h3><div role="radiogroup" aria-label="Lines and bars">{Object.keys(LINES).map(id => <button type="button" role="radio" key={id} aria-checked={id === c.lines} className={cx('palrow', id === c.lines && 'on')} onClick={() => colours.set({ lines: id })}><b>{LINES[id].set.map(x => <i key={x[t]} style={{ background: x[t] }} />)}</b><span>{LINES[id].label}</span><Mark f={lineFaults(id)} /></button>)}</div></section>
        </div>
        <div className={cx('colside', draft && 'editing')}><Preview c={now} seq={draft?.kind === 's' ? codeOf(draft) : c.seq} /><Mine draft={draft} setDraft={setDraft} /></div>
      </div>
    </Modal>
  )
}
