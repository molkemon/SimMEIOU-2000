import { ArrowLeftRight, Check, FlaskConical, LoaderCircle, Lock, Pin, X } from 'lucide-react'
import { Fragment, useMemo, useRef, useState } from 'react'
import type { GameSim, Run } from '../api/types'
import { ago } from '../lib/format'
import { defaultRun } from '../lib/runs'
import { seedCount, useMe, useRun, useRuns, useRunState } from '../state/data'
import { go, setParams, useLoc } from '../state/router'
import { againstOurs, openSim, useGameSims } from '../state/sims'
import { fail } from '../state/store'
import { Btn, Busy, cx, Pop, SearchBox, Seg } from './base'
import { Nothing } from './Nothing'
import { SaveButton, SaveMenu } from './Saves'
import { refName } from './SourcePicker'

export { defaultRun }
/** Run A and run B of the address. Only without a run A the usual one stands in (lib/runs.ts): a run that cannot be shown stays empty (lostA, lostB). */
export function useSides(): { a: string; b: string; lostA: boolean; lostB: boolean } {
  const { a = '', b = '' } = useLoc().params, runs = useRuns().data, lostA = useRunState(a).lost, lostB = useRunState(b).lost
  return useMemo(() => ({ a: lostA ? '' : a || (defaultRun(runs)?.id ?? ''), b: lostB ? '' : b, lostA, lostB }), [a, b, runs, lostA, lostB])
}
/** Where a run comes from, in a few words. */
export const origin = (r: Run) => (r.save ? 'Saved game' : `${refName(r)}, ${r.iter} iterations`)
/** The set-up of a run in a few lines, for titles. */
export const setup = (r: Run) => (r.save ? [r.name, r.save.file, `Read with the names of MEIOU ${refName(r)}`] : r.ingame ? [r.name, `${refName(r)}, ${r.iters} iterations`, 'Made in the game itself: only its end state is known'] : [r.name, `${refName(r)}, ${r.iters} iterations, ${seedCount(r)} seed${seedCount(r) > 1 ? 's' : ''}`, r.overrides.length ? `${r.overrides.length} number${r.overrides.length > 1 ? 's' : ''} or knobs changed` : 'No number changed', r.climate && `Climate: ${r.climate}`, r.notes]).filter(Boolean).join('\n')
/** Sims from the game itself: every result MEIOU has ever committed. */
function SimList({ onPick, value, q }: { onPick: (id: string) => void; value: string; q: string }) {
  const { data, error } = useGameSims(), runs = useRuns().data ?? [], [wait, setWait] = useState(''), w = q.toLowerCase().split(/\s+/).filter(Boolean)
  if (error) return <p>{error.message}</p>
  if (!data) return <p><Busy>Looking for the sims on GitHub</Busy></p>
  const list = data.filter(s => w.every(x => `${s.date.slice(0, 10)} ${s.author} ${s.subject} ${s.sha}`.toLowerCase().includes(x))), year = (s: GameSim) => s.date.slice(0, 4), open = (s: GameSim, f: () => Promise<void>) => { setWait(s.sha); f().catch(fail).finally(() => setWait('')) }
  return <>
    {list.map((s, i) => <Fragment key={s.sha}>
      {(i === 0 || year(s) !== year(list[i - 1])) && <h4>{year(s)}</h4>}
      <div className={cx('sim', s.run === value && 'on')}>
        <button type="button" disabled={!!wait} title={`${s.subject}\n${s.sha.slice(0, 9)}, ${s.author}, ${s.date.slice(0, 16).replace('T', ' ')}`} onClick={() => open(s, async () => onPick((await openSim(s.sha)).id))}>
          <span className="n">{wait === s.sha ? <LoaderCircle size={14} className="spin" /> : s.run === value ? <Check size={14} /> : null}</span>
          <span className="t"><b>{s.date.slice(0, 10)} {s.subject}</b><small>{s.author} · {s.sha.slice(0, 9)}</small></span>
        </button>
        <Btn small kind="ghost" disabled={!!wait} icon={<FlaskConical size={14} />} aria-label={`Compare the sim of ${s.date.slice(0, 10)} with SimMEIOU`} title="Compare it with SimMEIOU: the game's sim as A, our sim of the same version as B. If there is none yet, it is computed first" onClick={() => open(s, () => againstOurs(s, runs))} />
      </div>
    </Fragment>)}
    {!list.length && data.length > 0 && <Nothing what="sim" q={q} />}{!data.length && <p>{'No sim was found. The list needs the MEIOU repository from GitHub.'}</p>}
  </>
}
/** sims: whether sims of the game can be chosen too. They have no courses over the iterations. */
export function RunMenu({ onPick, value, none, not, sims = true }: { /** The run on the other side: nothing can be compared with itself. */ not?: string; onPick: (id: string | null) => void; value: string; none?: boolean; sims?: boolean }) {
  const runs = useRuns().data ?? [], saves = sims && !!useMe().data?.features.saves, [q, setQ] = useState(''), [tab, setTab] = useState<'ours' | 'game' | 'save'>(sims && value.startsWith('sim') ? 'game' : saves && value.startsWith('save') ? 'save' : 'ours'), w = q.toLowerCase().split(/\s+/).filter(Boolean), game = sims && tab === 'game'
  const list = runs.filter(r => r.iter > 0 && r.id !== not && w.every(x => `${r.name} ${r.id} ${r.author} ${r.ref} ${r.tags.join(' ')}`.toLowerCase().includes(x))).sort((x, y) => Number(y.pinned) - Number(x.pinned) || y.created.localeCompare(x.created))
  return (
    <div className="runmenu">
      {sims && <Seg label="Whose sims" value={tab} onChange={setTab} options={[{ id: 'ours', label: 'SimMEIOU', title: 'Runs that were computed here' }, { id: 'game', label: 'In-game sims', title: 'Sims that somebody ran in the game and committed to MEIOU' }, ...(saves ? [{ id: 'save' as const, label: 'Saved games', title: 'Your own games on this machine' }] : [])]} />}
      {tab === 'save' ? <SaveMenu value={value} onPick={r => onPick(r.id)} /> : <><SearchBox key={tab} autoFocus value={q} onChange={setQ} placeholder={game ? 'Date, author, text or commit' : 'Find a run'} onKeyDown={e => { if (e.key === 'Enter' && !game && list[0]) onPick(list[0].id) }} />
      <div>
        {none && value && <button type="button" onClick={() => onPick(null)}><X size={14} />No second run</button>}
        {game ? <SimList onPick={onPick} value={value} q={q} /> : <>{list.map(r => <button type="button" key={r.id} title={setup(r)} className={cx(r.id === value && 'on')} onClick={() => onPick(r.id)}>
          <span className="n">{r.id === value ? <Check size={14} /> : r.pinned ? <Pin size={13} /> : null}</span>
          <span className="t"><b>{r.name}</b><small>{refName(r)} · {r.author} · {ago(r.created)}</small></span>
          {r.visibility === 'local' && <Lock size={13} aria-label="Only on this machine" />}{r.visibility === 'private' && <Lock size={13} aria-label="Only for me" />}{r.state !== 'done' && <small className={r.state}>{r.state} at {r.iter}</small>}
        </button>)}
        {!list.length && (q ? <Nothing what="run" q={q} onClear={() => setQ('')} /> : <p>{not ? 'There is no other run yet. Build one, or take a sim from the game.' : 'There is no run yet.'}</p>)}</>}
      </div></>}
    </div>
  )
}
function Slot({ side, id, other, lost }: { side: 'a' | 'b'; id: string; other: string; lost: boolean }) {
  const [open, setOpen] = useState(false), ref = useRef<HTMLButtonElement>(null), r = useRun(id)
  return (
    <>
      <button ref={ref} type="button" className={cx('slot', side, !r && 'none')} aria-label={`Run ${side.toUpperCase()}: ${r?.name ?? (lost ? 'cannot be shown' : 'none')}`} title={r && setup(r)} onClick={() => setOpen(o => !o)}>
        <i>{side.toUpperCase()}</i><span>{r ? <><b>{r.name}</b><small>{r.save ? origin(r) : `${r.iter} iterations, ${refName(r)}`}</small></> : <small className={cx(lost && 'badc')}>{lost ? 'Not found' : side === 'b' ? 'Compare with …' : 'Choose a run'}</small>}</span>
      </button>
      {open && <Pop anchor={ref} onClose={() => setOpen(false)} width={400}><RunMenu none={side === 'b'} not={other === id ? undefined : other} value={id} onPick={v => { setOpen(false); setParams({ [side]: v }, true) }} /></Pop>}
    </>
  )
}
export function Slots() {
  const { a, b, lostA, lostB } = useSides()
  return <div className="slots"><SaveButton value={a} /><Slot side="a" other={b} id={a} lost={lostA} />{b && <Btn kind="ghost" small aria-label="Swap A and B" title="Swap A and B (X)" icon={<ArrowLeftRight size={15} />} onClick={() => setParams({ a: b, b: a }, true)} />}<Slot side="b" other={a} id={b} lost={lostB} /></div>
}
export const openRun = (r: Run) => go('runs', r.id)
