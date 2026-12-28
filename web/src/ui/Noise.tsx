import { Dices } from 'lucide-react'
import { useMemo } from 'react'
import { CLEAR, NOISE, SIGNAL_HINT, SIGNAL_WORD, UNKNOWN, WEAK } from '../lib/signal'
import { oneOf } from '../lib/url'
import type { Judged } from '../state/ensemble'
import { useParam } from '../state/router'
import { cx, Seg } from './base'

export type NoiseMode = 'fade' | 'hide' | 'show'
const codec = oneOf<NoiseMode>('fade', 'hide', 'show')
export const useNoiseMode = () => useParam('nz', codec, 'fade')
export const Mark = ({ s }: { s: number | undefined }) => { const k = s ?? UNKNOWN; return <span className={cx('sig', SIGNAL_WORD[k])} title={SIGNAL_HINT[k]}>{SIGNAL_WORD[k]}</span> }

/** Says how many differences are real, and what to do with the rest. */
export function NoiseBar({ judged, sig, compact }: { judged: Judged; sig: Uint8Array | null; compact?: boolean }) {
  const [mode, setMode] = useNoiseMode(), n = useMemo(() => { const c = [0, 0, 0, 0]; sig?.forEach(s => c[s]++); return c }, [sig]), known = !!sig && n[NOISE] + n[WEAK] + n[CLEAR] > 0
  return (
    <div className={cx('noise', compact && 'compact')}>
      <p title={`${compact && judged.text ? `${judged.text}\n` : ''}Paired differences per seed against their spread. Clear: above the 99 % limit of Student's t, weak: above the 90 % limit. Among 4,000 provinces about 40 pass the 99 % limit by chance.`}><Dices size={14} aria-hidden />{known ? <span><b>{n[CLEAR].toLocaleString('en-US')}</b> clear, <b>{n[WEAK].toLocaleString('en-US')}</b> weak, <b>{n[NOISE].toLocaleString('en-US')}</b> noise</span> : <span>{judged.loading ? 'Measuring the dice' : judged.basis === 'length' ? 'Not judged: runs of different length' : 'Real or luck: not known'}</span>}</p>
      {!compact && <small>{judged.text}</small>}
      {known && <Seg small label="Differences that are only noise" value={mode} onChange={v => setMode(v)} options={[{ id: 'fade', label: 'Fade noise' }, { id: 'hide', label: 'Hide it' }, { id: 'show', label: 'Show it' }]} />}
    </div>
  )
}
