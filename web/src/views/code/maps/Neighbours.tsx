import { useCallback, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { Class, Fn, Key } from '../../../lib/code'
import { fold, idOf, type NBlock, neighbours, type NRow, type Pt, share, type Thing, type Tone } from '../../../lib/codegraph'
import { cx, useSize } from '../../../ui/base'
import { ClassChip, FileChip, KindIcon, SystemChip, to } from '../chips'
import { costSay, FONT, type Line, LINE, Lines, LOW, many, num, say, scopeSay, textWidth, useFonts, what, wrap } from './parts'
import { calm, Stage } from './Stage'

type Mid = Key | Fn | Class
const WIDE = { near: 286, far: 226, mid: 262, gap: 84 }, SLIM = { near: 252, far: 192, mid: 232, gap: 50 }, TITLE = 28, HEAD = 24, MORE = 22, GAP = 16
interface Put { id: string; x: number; y: number; w: number; h: number; col: number; tone: Tone; row?: NRow; lines?: string[]; sub?: string; head?: NBlock['groups'][number]['head']; title?: string; more?: { open: string; n: number; text: string } }
const noteOf = (r: NRow) => [r.note, r.at].filter(Boolean).join('  ')
const sideOf = (c: number) => (c < 0 ? -1 : 1)

/** Text of the middle card, measured, so the picture knows its height. */
function middle(x: Mid, width: number) {
  const w = width - 28, name = wrap(say(x), FONT.h, w), code = 'touches' in x && 'code' in x && x.label ? wrap(x.name, FONT.c, w) : [], text = wrap(x.text || ('title' in x ? x.title : ''), FONT.s, w).filter(Boolean), t = text.length > 8 ? [...text.slice(0, 7), `${text[7]} …`] : text
  const where = 'scopes' in x && !('kind' in x) ? [...x.scopes].filter(s => s !== '?').map(s => (s === 'c' ? 'country' : 'province')).join(', ') || (x.scopes ? 'not known' : 'nowhere') : ''
  const facts: { t: string; say: string; el?: React.ReactNode }[] = 'fields' in x ? [{ t: 'Where', say: scopeSay(x) }, { t: 'Part', say: x.system.name, el: <SystemChip s={x.system} /> }, { t: 'Holds', say: `${many(x.fields.length, 'field')}, ${many(x.keys.length, 'key')}` }]
    : 'kind' in x ? [{ t: 'Part', say: x.system.name, el: <SystemChip s={x.system} /> }, { t: 'File', say: `${x.file.path.split('/').pop()}xx`, el: <FileChip f={x.file} /> }, ...(x.cost ? [{ t: 'Time', say: costSay(x.cost) }] : [])]
      : [...(x.cls ? [{ t: 'Class', say: x.cls.name, el: <ClassChip c={x.cls} /> }] : []), ...(x.field?.unit ? [{ t: 'Unit', say: x.field.unit }] : []), { t: 'Written', say: where }]
  const high = facts.map(f => wrap(f.say, FONT.m, w - 60).length * LINE + 4)
  return { name, code, t, facts, w: width, h: 22 + LOW + name.length * 20 + code.length * LOW + (t.length ? 8 + t.length * LOW : 0) + 8 + high.reduce((a, v) => a + v, 0) }
}

/** The picture "what is affected by what": the chosen thing in the middle, on the left what goes in, on the right what comes out, outside of it one step more. Everything that is clicked becomes the new middle. */
export function Neighbours({ x, steps }: { x: Mid; steps: number }) {
  const [box, size] = useSize<HTMLDivElement>(), fonts = useFonts(), H = Math.round(size.h / 40) * 40, [open, setOpen] = useState<{ of: Thing; on: ReadonlySet<string> }>({ of: x, on: new Set() }), [hover, setHover] = useState<string | null>(null)
  const on = open.of === x ? open.on : null, unfold = (id: string) => setOpen(o => ({ of: x, on: new Set([...(o.of === x ? o.on : []), id]) }))
  const blocks = useMemo(() => neighbours(x), [x]), COL = size.w < 1560 ? SLIM : WIDE, far = steps > 1 && size.w > 940, card = useMemo(() => (fonts ? middle(x, COL.mid) : null), [x, fonts, COL])
  const plan = useMemo(() => {
    if (!H || !card) return null
    const opened = on ?? new Set<string>(), lines = (r: NRow, w: number) => wrap(say(r.x), 'kind' in r.x ? FONT.c : FONT.m, w - 24 - (noteOf(r) ? textWidth(noteOf(r), FONT.s) + 10 : 0)), isKey = (r: NRow) => 'touches' in r.x && 'code' in r.x && !!r.x.label
    const cols = [-2, -1, 1, 2].map(c => { const l = blocks.filter(b => b.col === c && (far || Math.abs(c) === 1)); return { c, l } }).filter(o => o.l.length), items: Put[] = [], X = new Map<number, number>()
    // columns from left to right; the middle stands between -1 and 1
    let at = 0
    for (const c of [-2, -1, 0, 1, 2]) { if (c && !cols.some(o => o.c === c)) continue; X.set(c, at); at += (c === 0 ? COL.mid : Math.abs(c) === 1 ? COL.near : COL.far) + COL.gap }
    const W = at - COL.gap, scale = Math.max(0.7, Math.min(1, (size.w - 44) / W)), room = Math.max(420, (H - 36 - 44) / scale - 6), tall = new Map<number, number>()
    for (const { c, l } of cols) {
      const w = Math.abs(c) === 1 ? COL.near : COL.far, row = (r: NRow) => lines(r, w).length * LINE + (isKey(r) ? LOW : 0) + 6
      const need = l.map(b => TITLE + b.groups.reduce((a, g) => a + (g.head ? HEAD : 0) + g.rows.reduce((s, r) => s + row(r), 0) + 5, 0)), part = share(need, room - (l.length - 1) * GAP)
      let y = 0
      l.forEach((b, i) => {
        const f = fold(b.groups, opened.has(b.id) ? Infinity : part[i] - TITLE - b.groups.length * 2.5, opened, { row, head: HEAD, more: MORE })
        items.push({ id: `t:${b.id}`, x: X.get(c)!, y, w, h: TITLE, col: c, tone: b.tone, title: `${b.title}|${num(b.n)}${b.at ? `, ${b.at}` : ''}` }); y += TITLE
        for (const { g, show } of f.shown) {
          if (g.head) { items.push({ id: `h:${g.id}`, x: X.get(c)!, y, w, h: HEAD, col: c, tone: b.tone, head: g.head }); y += HEAD }
          for (const r of g.rows.slice(0, show)) { const h = row(r); items.push({ id: r.id, x: X.get(c)!, y, w, h, col: c, tone: b.tone, row: r, lines: lines(r, w), sub: isKey(r) ? r.x.name : undefined }); y += h }
          if (show < g.rows.length) { items.push({ id: `m:${g.id}`, x: X.get(c)!, y, w, h: MORE, col: c, tone: b.tone, more: { open: g.id, n: g.rows.length - show, text: `${num(g.rows.length - show)} more` } }); y += MORE }
          y += 5
        }
        if (f.groups) { const cls = b.groups[0].head && 'fields' in b.groups[0].head; items.push({ id: `m:${b.id}`, x: X.get(c)!, y, w, h: MORE, col: c, tone: b.tone, more: { open: b.id, n: f.rows, text: `${num(f.rows)} more in ${many(f.groups, cls ? 'class' : 'part', cls ? 'classes' : 'parts')}` } }); y += MORE }
        y += GAP
      })
      tall.set(c, y - GAP)
    }
    const h = Math.max(card.h, ...tall.values()), mid = { x: X.get(0)!, y: (h - card.h) / 2, w: COL.mid, h: card.h }
    for (const p of items) p.y += (h - tall.get(p.col)!) / 2
    return { items, mid, W, h }
  }, [blocks, card, H, on, far, COL, Math.round(size.w / 40)]) // eslint-disable-line react-hooks/exhaustive-deps
  // which rows belong together: with the hovered one, and one step further in
  const lit = useMemo(() => {
    if (!hover || !plan) return null
    const s = new Set([hover]), me = plan.items.find(p => p.id === hover)
    if (me?.row) { for (const t of me.row.to) s.add(t); for (const p of plan.items) if (p.row?.to.includes(hover)) s.add(p.id) } else if (me?.more) return s
    return s
  }, [hover, plan])
  const list = useMemo((): Line[] => {
    if (!plan) return []
    const { items, mid } = plan, out: Line[] = [], ends = new Map<string, Put>(), foldOf = new Map<string, Put>()
    for (const p of items) { if (p.row) ends.set(p.id, p); if (p.more) foldOf.set(p.more.open, p) }
    for (const s of [-1, 1]) {
      const l = items.filter(p => p.col === s && (p.row || p.more)), step = Math.min(9, (mid.h - 30) / Math.max(1, l.length)), top = Math.max(1, ...l.map(p => p.row?.w ?? 1))
      l.forEach((p, i) => {
        const y = mid.y + mid.h / 2 + (i - (l.length - 1) / 2) * step, a: Pt = s < 0 ? [p.x + p.w, p.y + p.h / 2] : [mid.x + mid.w, y], b: Pt = s < 0 ? [mid.x, y] : [p.x, p.y + p.h / 2]
        out.push({ id: p.id, pts: [a, b], look: cx(p.tone, p.more && 'folded'), w: p.more ? 1.2 : 1.1 + 2.4 * Math.sqrt((p.row!.w - 1) / top), on: undefined, off: !!lit && !lit.has(p.id) })
      })
    }
    // outer rows: to the row they belong to, or to the line that stands for the folded ones
    const block = new Map(blocks.flatMap(b => b.groups.flatMap(g => g.rows.map(r => [r.id, { g: g.id, b: b.id }] as const))))
    for (const p of items) if (Math.abs(p.col) === 2 && p.row) {
      const to = new Set<Put>()
      for (const t of p.row.to) { const w = ends.get(t) ?? foldOf.get(block.get(t)?.g ?? '') ?? foldOf.get(block.get(t)?.b ?? ''); if (w) to.add(w) }
      const left = p.col < 0
      ;[...to].slice(0, 40).forEach(t => { const a: Pt = left ? [p.x + p.w, p.y + p.h / 2] : [t.x + t.w, t.y + t.h / 2], b: Pt = left ? [t.x, t.y + t.h / 2] : [p.x, p.y + p.h / 2]; out.push({ id: `${p.id}>${t.id}`, pts: [a, b], look: `${p.tone} thin`, w: 1.1, end: 'none', off: !!lit && !(p.id === hover || t.id === hover), on: undefined }) })
    }
    return out
  }, [plan, blocks, lit, hover])
  // the thing that was clicked flies into the middle
  const midEl = useRef<HTMLElement>(null), from = useRef<{ x: number; y: number } | null>(null), go = useCallback((e: React.MouseEvent) => { const p = (e.target as Element).closest<HTMLElement>('[data-at]'); if (p) { const [a, b] = p.dataset.at!.split(',').map(Number); from.current = { x: a, y: b } } }, [])
  useLayoutEffect(() => {
    const m = plan?.mid, f = from.current
    from.current = null
    if (!m || !midEl.current || !f || calm()) return
    midEl.current.animate([{ transform: `translate(${f.x}px, ${f.y}px) scale(.7)`, opacity: 0.4 }, { transform: `translate(${m.x}px, ${m.y}px)`, opacity: 1 }], { duration: 300, easing: 'cubic-bezier(.2,.8,.2,1)' })
  }, [x]) // eslint-disable-line react-hooks/exhaustive-deps
  const key = `${idOf(x)}${far}${COL.mid}`
  return (
    <div className="cm-fill" ref={box}>{plan && card && <Stage w={plan.W} h={plan.h} fitKey={key} label={`What hangs together with ${say(x)}`} home={plan.mid} most={1} least={0.7} pad={22} foot={<><span title="= sets it, + − × ÷ changes it"><Mini look="write" />writes (= sets, + changes)</span><span><Mini look="read" />is read</span><span><Mini look="call" />calls</span><span>thicker: at more places</span><span>Click anything to put it in the middle</span></>}>
      <Lines w={plan.W} h={plan.h} list={list} className="cm-fresh" key={`l${key}`} />
      <article ref={midEl} className="cm-mid" style={{ width: plan.mid.w, height: plan.mid.h, transform: `translate(${plan.mid.x}px, ${plan.mid.y}px)` }}>
        <small><KindIcon kind={'fields' in x ? 'class' : 'kind' in x ? x.kind : 'key'} /> {what(x)}</small><h2>{card.name.map((l, i) => <span key={i}>{l}</span>)}</h2>{card.code.map((l, i) => <code key={i}>{l}</code>)}
        {card.t.length > 0 && <p>{card.t.map((l, i) => <i key={i}>{l}</i>)}</p>}
        <dl>{card.facts.map(f => <div key={f.t}><dt>{f.t}</dt><dd>{f.el ?? f.say}</dd></div>)}</dl>
      </article>
      <div className="cm-rows cm-fresh" key={key} onClickCapture={go}>{plan.items.map(p => {
        const at = { left: p.x, top: p.y, width: p.w, height: p.h }, dim = lit && !lit.has(p.id)
        if (p.title) { const [t, n] = p.title.split('|'); return <h3 key={p.id} className={cx(p.tone, sideOf(p.col) < 0 ? 'l' : 'r')} style={at}>{t}<small>{n}</small></h3> }
        if (p.head) return <a key={p.id} className="hd" style={at} data-at={`${p.x},${p.y}`} {...to(p.head)}>{p.head.name}</a>
        if (p.more) return <button key={p.id} type="button" className={cx('mo', dim && 'dimmed')} style={at} onPointerEnter={() => setHover(p.id)} onPointerLeave={() => setHover(null)} onClick={() => unfold(p.more!.open)}>{p.more.text}</button>
        const r = p.row!, fn = 'kind' in r.x
        return <a key={p.id} className={cx('rw', p.tone, fn && 'fn', dim && 'dimmed', p.id === hover && 'hot')} style={at} data-at={`${p.x},${p.y}`} {...to(r.x as Mid)} onPointerEnter={() => setHover(p.id)} onPointerLeave={() => setHover(null)} onFocus={e => { if (e.target.matches(':focus-visible')) setHover(p.id) }} onBlur={() => setHover(null)}><span>{p.lines!.map((l, i) => <b key={i}>{l}</b>)}{p.sub && <code>{p.sub}</code>}</span>{noteOf(r) && <small>{noteOf(r)}</small>}</a>
      })}</div>
      {!blocks.length && <p className="cm-none" style={{ left: 0, top: plan.mid.h + 12, width: 300 }}>Nothing in the script is linked with this.</p>}
    </Stage>}</div>
  )
}
export const Mini = ({ look }: { look: string }) => <Lines w={30} h={12} list={[{ id: look, pts: [[1, 6], [29, 6]], look, w: 1.8 }]} />
