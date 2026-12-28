import { useQuery } from '@tanstack/react-query'
import { CircleAlert, CircleCheck, CircleMinus, Clock3, TriangleAlert } from 'lucide-react'
import { api } from '../api'
import type { Check, Run } from '../api/types'
import { useRun } from '../state/data'
import { cloneRun, draft } from '../state/draft'
import { go } from '../state/router'
import { knownSince, longDay, type Mark, markOf, newlyWrong } from '../lib/checks'
import { Btn, cx } from './base'

export const MARK: Record<Mark, { icon: React.ReactNode; word: string; rank: number }> = {
  bad: { icon: <CircleAlert size={16} className="badc" />, word: 'Wrong', rank: 0 }, warn: { icon: <TriangleAlert size={16} className="warnc" />, word: 'Look at it', rank: 1 }, early: { icon: <Clock3 size={16} className="nac" />, word: 'Too early to judge', rank: 2 },
  ok: { icon: <CircleCheck size={16} className="okc" />, word: 'Fine', rank: 3 }, na: { icon: <CircleMinus size={16} className="nac" />, word: 'Cannot be checked for this run', rank: 4 },
}
export const useChecks = (r: Run | undefined) => useQuery({ queryKey: ['checks', r?.id, r?.state], queryFn: () => api.checks(r!.id), enabled: r?.state === 'done', staleTime: Infinity })
export const tally = (l: Check[] | undefined, m: Mark) => l?.filter(c => markOf(c) === m).length ?? 0
/** “3 wrong, 5 to look at, 27 fine”, the bad news first. */
export function Tally({ l }: { l: Check[] }) {
  const old = l.map(c => (markOf(c) === 'bad' ? knownSince(c) : null)).filter(x => !!x), bad = tally(l, 'bad') - old.length, warn = tally(l, 'warn'), early = tally(l, 'early'), na = tally(l, 'na')
  return <>{bad ? <b className="badc">{bad} wrong</b> : early ? <b>{early} too early to judge</b> : <b>{old.length ? 'Nothing new wrong' : 'Nothing wrong'}</b>}{old.length > 0 && <>, {old.length} <span title="These are wrong in MEIOU itself, whatever you change">as in every sim since {longDay(old[0].date)}</span></>}{warn > 0 && `, ${warn} to look at`}{bad > 0 && early > 0 && `, ${early} too early to judge`}, {tally(l, 'ok')} fine{na > 0 && `, ${na} not applicable`}</>
}
export function Early({ r }: { r: Run }) {
  return <p className="note"><Clock3 size={14} aria-hidden /><span>After {r.iters} iterations prices or savings of “{r.name}” still move. The expected values are those of settled sims of about 350, so most lines cannot be judged yet: they are grey, not wrong. <button type="button" className="lnk" onClick={() => { cloneRun(r); draft.set({ iters: 350 }); go('build') }}>Build it with 350</button></span></p>
}
/** The verdict on a run in one line, with the worst lines by name. The whole list is one click away. */
export function Verdict({ id, against }: { id: string; /** Another run: then what became wrong against it. */ against?: string }) {
  const r = useRun(id), l = useChecks(r).data, before = useRun(against ?? ''), old = useChecks(before).data
  if (!l?.length) return null
  const open = () => go('output', '', { a: against ?? id, b: against ? id : null })
  if (against) {
    if (!old) return null
    const alike = r?.iters === before?.iters, worse = newlyWrong(l, old, alike), better = newlyWrong(old, l, alike)
    return <p className="verdict">{MARK[worse.length ? 'bad' : 'ok'].icon}<span><b>Health checks:</b> {worse.length ? <>newly wrong in B: {worse.map(c => c.label).join('; ')}. </> : 'nothing newly wrong in B. '}{better.length > 0 && <>No longer wrong: {better.map(c => c.label).join('; ')}. </>}{tally(l, 'early') > worse.filter(c => c.early).length && 'Others are too early to judge. '}<button type="button" className="lnk" onClick={open}>All checks</button></span></p>
  }
  const top = l.filter(c => markOf(c) === 'bad' && !knownSince(c))
  return <p className={cx('verdict')}>{MARK[top.length ? 'bad' : tally(l, 'early') ? 'early' : 'ok'].icon}<span><b>Health checks:</b> <Tally l={l} />. {top.length > 0 && `${top.slice(0, 4).map(c => c.label).join('; ')}${top.length > 4 ? ` and ${top.length - 4} more` : ''}. `}<Btn small onClick={open}>Open them</Btn></span></p>
}
