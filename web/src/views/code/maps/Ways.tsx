import { ArrowLeftRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import type { Code, Fn, Key } from '../../../lib/code'
import { idOf, layered, way } from '../../../lib/codegraph'
import { Btn, cx, Empty } from '../../../ui/base'
import { KindIcon, to } from '../chips'
import { FONT, LINE, Lines, LOW, many, say, useFonts, wrap } from './parts'
import { Mini } from './Neighbours'
import { Stage } from './Stage'

/** The shortest paths from one thing to another: a function calls and writes, a key is read. */
export function Ways({ code, a, b, onSwap }: { code: Code; a: Key | Fn; b: Key | Fn; onSwap: () => void }) {
  const fonts = useFonts(), [hover, setHover] = useState<string | null>(null), w = useMemo(() => way(a, b), [code, a, b]), back = useMemo(() => !w && !!way(b, a), [w, a, b])
  const plan = useMemo(() => {
    if (!w || !fonts) return null
    const all = w.steps.flat(), W = 238, boxes = all.map(x => { const key = !('kind' in x), name = wrap(say(x), key ? FONT.b : FONT.c, W - 38), code = key && (x as Key).label ? wrap(x.name, FONT.c, W - 22) : []; return { x, name, code, id: idOf(x), w: W, h: 14 + name.length * LINE + code.length * LOW + LOW } })
    return { boxes, d: layered(boxes, w.edges.map(e => ({ from: e.a, to: e.b })), { gapX: 92, gapY: 14 }) }
  }, [w, fonts])
  if (a === b) return <div className="center"><Empty title="Choose two different things">A path needs a start and an end.</Empty></div>
  if (!w) return <div className="center"><Empty title="No path in this direction">{say(b)} does not follow from {say(a)}: no chain of calls, writes and reads of up to 12 steps leads there.{back && <><br />In the other direction there is one.<br /><Btn icon={<ArrowLeftRight size={15} />} onClick={onSwap}>Turn around</Btn></>}</Empty></div>
  if (!plan) return null
  const near = hover ? new Set([hover, ...w.edges.flatMap(e => (e.a === hover ? [e.b] : e.b === hover ? [e.a] : []))]) : null
  return (
    <div className="cm-fill"><Stage w={plan.d.w} h={plan.d.h} fitKey={`${idOf(a)}${idOf(b)}`} label={`Path from ${say(a)} to ${say(b)}`} most={1} least={0.7} pad={30} foot={<><span><b>{many(w.length, 'step')}</b></span><span><Mini look="write" />writes the key</span><span><Mini look="read" />is read by</span><span><Mini look="call" />calls</span>{w.more > 0 && <span>{many(w.more, 'more place')} on paths of the same length are not drawn</span>}</>}>
      <Lines w={plan.d.w} h={plan.d.h} list={plan.d.wires.map(l => { const e = w.edges[l.i]; return { id: String(l.i), pts: l.pts, look: e.tone, w: 1.8, off: !!hover && e.a !== hover && e.b !== hover } })} />
      {plan.boxes.map(n => { const p = plan.d.nodes.get(n.id)!, key = !('kind' in n.x); return (
        <a key={n.id} className={cx('cm-node', key ? 'key' : 'fn', (n.x === a || n.x === b) && 'end', near && !near.has(n.id) && 'far')} style={{ transform: `translate(${p.x}px, ${p.y}px)`, width: p.w, height: p.h }} {...to(n.x)} onPointerEnter={() => setHover(n.id)} onPointerLeave={() => setHover(null)}>
          <span><KindIcon kind={key ? 'key' : (n.x as Fn).kind} />{n.name.map((l, i) => <b key={i}>{l}</b>)}</span>{n.code.map((l, i) => <code key={i}>{l}</code>)}<small>{key ? (n.x as Key).cls?.name ?? '' : (n.x as Fn).system.name}</small>
        </a>) })}
    </Stage></div>
  )
}
