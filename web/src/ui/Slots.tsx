import { ArrowLeftRight, Check, Lock, Pin, X } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import type { Run } from '../api/types'
import { ago } from '../lib/format'
import { seedCount, useRun, useRuns, useRunState } from '../state/data'
import { go, setParams, useLoc } from '../state/router'
import { Btn, cx, Pop, SearchBox } from './base'
import { refName } from './SourcePicker'

/** The newest finished run, pinned ones first: what a fresh visit shows. */
export function defaultRun(runs: Run[] | undefined): Run | undefined {
  const d = runs?.filter(r => r.state === 'done')
  return d?.find(r => r.pinned) ?? d?.[0]
}
/** Run A and run B of the address. Only without a run A the newest one stands in: a run that cannot be shown stays empty (lostA, lostB). */
export function useSides(): { a: string; b: string; lostA: boolean; lostB: boolean } {
  const { a = '', b = '' } = useLoc().params, runs = useRuns().data, lostA = useRunState(a).lost, lostB = useRunState(b).lost
  return useMemo(() => ({ a: lostA ? '' : a || (defaultRun(runs)?.id ?? ''), b: lostB ? '' : b, lostA, lostB }), [a, b, runs, lostA, lostB])
}
/** The set-up of a run in a few lines, for titles. */
export const setup = (r: Run) => [r.name, `${refName(r)}, ${r.iters} iterations, ${seedCount(r)} seed${seedCount(r) > 1 ? 's' : ''}`, r.overrides.length ? `${r.overrides.length} number${r.overrides.length > 1 ? 's' : ''} or knobs changed` : 'No number changed', r.climate && `Climate: ${r.climate}`, r.notes].filter(Boolean).join('\n')
export function RunMenu({ onPick, value, none }: { onPick: (id: string | null) => void; value: string; none?: boolean }) {
  const runs = useRuns().data ?? [], [q, setQ] = useState(''), w = q.toLowerCase().split(/\s+/).filter(Boolean)
  const list = runs.filter(r => r.iter > 0 && w.every(x => `${r.name} ${r.id} ${r.author} ${r.ref} ${r.tags.join(' ')}`.toLowerCase().includes(x))).sort((x, y) => Number(y.pinned) - Number(x.pinned) || y.created.localeCompare(x.created))
  return (
    <div className="runmenu">
      <SearchBox autoFocus value={q} onChange={setQ} placeholder="Find a run" onKeyDown={e => { if (e.key === 'Enter' && list[0]) onPick(list[0].id) }} />
      <div>
        {none && value && <button type="button" onClick={() => onPick(null)}><X size={14} />No second run</button>}
        {list.map(r => <button type="button" key={r.id} title={setup(r)} className={cx(r.id === value && 'on')} onClick={() => onPick(r.id)}>
          <span className="n">{r.id === value ? <Check size={14} /> : r.pinned ? <Pin size={13} /> : null}</span>
          <span className="t"><b>{r.name}</b><small>{refName(r)} · {r.author} · {ago(r.created)}</small></span>
          {r.visibility === 'local' && <Lock size={13} aria-label="Only on this machine" />}{r.visibility === 'private' && <Lock size={13} aria-label="Only for me" />}{r.state !== 'done' && <small className={r.state}>{r.state} at {r.iter}</small>}
        </button>)}
        {!list.length && <p>No run matches.</p>}
      </div>
    </div>
  )
}
function Slot({ side, id, lost }: { side: 'a' | 'b'; id: string; lost: boolean }) {
  const [open, setOpen] = useState(false), ref = useRef<HTMLButtonElement>(null), r = useRun(id)
  return (
    <>
      <button ref={ref} type="button" className={cx('slot', side, !r && 'none')} aria-label={`Run ${side.toUpperCase()}: ${r?.name ?? (lost ? 'cannot be shown' : 'none')}`} title={r && setup(r)} onClick={() => setOpen(o => !o)}>
        <i>{side.toUpperCase()}</i><span>{r ? <><b>{r.name}</b><small>{refName(r)}, {r.iter} iterations</small></> : <small className={cx(lost && 'badc')}>{lost ? 'Not found' : side === 'b' ? 'Compare with …' : 'Choose a run'}</small>}</span>
      </button>
      {open && <Pop anchor={ref} onClose={() => setOpen(false)} width={400}><RunMenu none={side === 'b'} value={id} onPick={v => { setOpen(false); setParams({ [side]: v }, true) }} /></Pop>}
    </>
  )
}
export function Slots() {
  const { a, b, lostA, lostB } = useSides()
  return <div className="slots"><Slot side="a" id={a} lost={lostA} /><Btn kind="ghost" small aria-label="Swap A and B" title="Swap A and B (X)" disabled={!b} icon={<ArrowLeftRight size={15} />} onClick={() => setParams({ a: b, b: a }, true)} /><Slot side="b" id={b} lost={lostB} /></div>
}
export const openRun = (r: Run) => go('runs', r.id)
