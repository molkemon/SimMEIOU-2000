import { useInfiniteQuery } from '@tanstack/react-query'
import { useVirtualizer } from '@tanstack/react-virtual'
import { RotateCcw } from 'lucide-react'
import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../../api'
import type { Knob, Literal } from '../../api/types'
import { lit } from '../../lib/format'
import { movedBy, numberName } from '../../lib/number'
import { change, draft } from '../../state/draft'
import { whenRead } from '../../state/ready'
import { Btn, Busy, cx, Empty, Num } from '../../ui/base'
import { FnNote } from '../../ui/KeyNote'
import { Nothing } from '../../ui/Nothing'
import { Snippet } from '../../ui/Source'
import { explain } from '../../ui/Wiki'

const PAGE = 200
/** The statement with the number of this row marked: a line can hold many. */
const Marked = ({ l }: { l: Literal }) => (l.at == null || !l.text ? l.stmt : <>{l.at > 60 && '… '}{l.stmt.slice(l.at > 60 ? l.at - 44 : 0, l.at)}<mark>{l.text}</mark>{l.stmt.slice(l.at + l.text.length)}</>)
/** Every number of the reachable script, searchable, each one adjustable. */
export function Literals({ source, q, waiting, knobs }: { source: string; q: string; knobs: Knob[]; /** The version is still being read. */ waiting?: string }) {
  const dq = useDeferredValue(q), changes = draft.use(s => s.changes), [sel, setSel] = useState<Literal | null>(null), host = useRef<HTMLDivElement>(null)
  const r = useInfiniteQuery({ queryKey: ['literals', source, dq], queryFn: ({ pageParam }) => whenRead(source, () => api.literals(source, { q: dq, limit: PAGE, offset: pageParam })), initialPageParam: 0, getNextPageParam: (l, all) => { const n = all.reduce((a, p) => a + p.items.length, 0); return n < l.total ? n : undefined }, enabled: !!source, staleTime: Infinity, placeholderData: p => p })
  const items = useMemo(() => r.data?.pages.flatMap(p => p.items) ?? [], [r.data]), total = r.data?.pages[0]?.total ?? 0
  const moved = useMemo(() => movedBy(knobs, changes), [knobs, changes]), of = useMemo(() => { const m = new Map<string, Knob>(); for (const k of knobs) for (const t of k.targets) if (!m.has(t)) m.set(t, k); return m }, [knobs])
  const v = useVirtualizer({ count: items.length, getScrollElement: () => host.current, estimateSize: () => 48, overscan: 12 }), rows = v.getVirtualItems(), end = rows.at(-1)?.index ?? 0
  useEffect(() => { if (end > items.length - 40 && r.hasNextPage && !r.isFetchingNextPage) void r.fetchNextPage() }, [end, items.length, r])
  useEffect(() => { setSel(s => items.find(i => i.id === s?.id) ?? items[0] ?? null) }, [items])
  return (
    <div className="lits">
      <p className="hintline">{r.isLoading || waiting ? 'Reading the script' : `${total.toLocaleString('en-US')} numbers`}. Short names: SF peasants, NM nomads, RE residents, NO nobles, BG burghers, CL clergy. Goods have numbers, 1 is food. <button type="button" className="lnk" onClick={() => explain('Glossary')}>All names</button></p>
      <div className={cx('list', r.isPlaceholderData && 'dim')} ref={host}>
        {r.error && !waiting && <Empty title="The numbers could not be loaded">{r.error.message}</Empty>}{(r.isLoading || waiting) && <Busy>{waiting || 'Loading'}</Busy>}{!waiting && !r.isLoading && !items.length && !r.error && <Nothing what="number" q={q}>The script uses short names: peasants are SF, food is good 1. The knobs understand everyday words.</Nothing>}
        <div style={{ height: v.getTotalSize(), position: 'relative' }}>
          {rows.map(i => { const l = items[i.index], c = changes[l.id], m = moved.get(l.id), k = of.get(l.id), now = m ? m.value(l.value) : l.value, name = numberName(l.id, l); return (
            <div key={l.id} className={cx('lit', sel?.id === l.id && 'sel', (c || m) && 'changed')} style={{ transform: `translateY(${i.start}px)` }} onClick={() => setSel(l)}>
              <span className="t"><b>{name.name}</b> <code><Marked l={l} /></code><small>{l.def} · {l.file.split('/').at(-1)}:{l.line}{l.used_by > 1 && ` · used ${l.used_by}×`}{m ? <em> · {c ? 'replaces' : 'set by'} the knob “{m.knob.label}”</em> : k && ` · part of the knob “${k.label}”`}</small></span>
              {(c || m) && <small className="was">{lit(l.value)}</small>}
              <Num label={`${name.name} in ${l.def}`} value={c ? (c.op === 'scale' ? l.value * c.value : c.value) : now} step={Math.abs(l.value) >= 10 ? 1 : Math.abs(l.value) >= 1 ? 0.1 : 0.01} width={84} onChange={x => change(l.id, x === now ? null : x, 'set', m ? undefined : l.value)} />
              <Btn small kind="ghost" aria-label="Reset" title={`Back to ${lit(now)}`} icon={<RotateCcw size={14} />} style={{ visibility: c ? undefined : 'hidden' }} onClick={() => change(l.id, null)} />
            </div>) })}
        </div>
      </div>
      {sel && <FnNote source={source} name={sel.def} keyName={sel.key} />}
      {sel && <Snippet source={source} file={sel.file} line={sel.line} mark={sel.def} around={9} col={sel.col} text={sel.text} />}
    </div>
  )
}
