import { useQuery } from '@tanstack/react-query'
import { FileDiff } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api'
import type { Run } from '../api/types'
import { lit } from '../lib/format'
import { useRun } from '../state/data'
import { fail, toast } from '../state/store'
import { type Base, type KnobMove, literalName, useBases, useVersionChanges, type VersionChanges } from '../state/versions'
import { Btn, Busy, download, Sel } from './base'
import { useSides } from './Slots'
import { useSourceOf } from './SourcePicker'

const n = (v: number, one: string, many = `${one}s`) => `${v.toLocaleString('en-US')} ${v === 1 ? one : many}`
/** What to measure a version against, with the choice of the person. */
export function useAgainst(ref: string, run?: Run): { bases: Base[]; base?: Base; pick: (id: string) => void } {
  const a = useRun(useSides().a), src = useSourceOf(ref), std = useQuery({ queryKey: ['status'], queryFn: () => api.status(), staleTime: 300_000 }).data?.base_ref, bases = useBases(ref, run?.source ?? src, a, std, run), [id, pick] = useState('')
  return { bases, base: bases.find(b => b.id === id) ?? bases[0], pick }
}
/** One line that says it all: how many numbers, and whether the script itself changed. */
export const summary = (c: VersionChanges) => (!c.files.length ? 'the same script' : [c.total && n(c.total, 'number'), c.added && `${c.added.toLocaleString('en-US')} new`, c.gone && `${c.gone.toLocaleString('en-US')} gone`, c.script ? 'the script itself changed' : !c.total && !c.added && !c.gone && n(c.files.length, 'file')].filter(Boolean).join(', '))
export const moved = (m: KnobMove) => (m.to != null ? <><s>{lit(m.from!)}</s> {lit(m.to)}</> : m.factor != null ? `×${lit(Number(m.factor.toPrecision(3)))}` : n(m.count, 'number'))

const FEW = 8
/** The numbers a version has changed against another one: first the knobs, then everything else. */
export function VersionList({ id, against, onKnob }: { id: string; against: Base; onKnob?: (label: string) => void }) {
  const { data: c, error, loading } = useVersionChanges(id, against.id), [all, setAll] = useState(false)
  if (error) return <p className="hintline">The difference to {against.label} is not known: {error.message}.</p>
  if (loading || !c) return <Busy>Comparing with {against.label}</Busy>
  if (!c.files.length) return <p className="hintline">The same script as {against.label}.</p>
  const knobs = all ? c.knobs : c.knobs.slice(0, FEW), left = all ? 200 : Math.max(0, FEW - knobs.length), rest = c.rest.slice(0, left), listed = c.knobs.length + c.rest.length - knobs.length - rest.length, hidden = Math.max(listed, c.total > 20_000 ? c.total - rest.length : 0)
  return <>
    <ul className="changes vers">
      {knobs.map(m => <li key={m.knob.id}><span>{onKnob ? <button type="button" className="lnk" onClick={() => onKnob(m.knob.label)}>{m.knob.label}</button> : m.knob.label}</span><b>{moved(m)}</b></li>)}
      {rest.map(l => { const x = literalName(l); return <li key={l.id}><span title={l.stmt || l.id}>{x.name}<small>{x.place}</small></span><b><s>{lit(l.from!)}</s> {lit(l.to!)}</b></li> })}
    </ul>
    {hidden > 0 && !all ? <button type="button" className="lnk" onClick={() => setAll(true)}>Show {hidden > 200 ? 'more' : `${hidden} more`}</button> : hidden > 0 && <p className="hintline">{hidden.toLocaleString('en-US')} more numbers. All of them are in Compare and in the patch.</p>}
  </>
}
/** Heading with the count and the choice of the other version. */
export function VersionHead({ id, bases, base, pick }: { id: string; bases: Base[]; base: Base; pick: (id: string) => void }) {
  const { data: c } = useVersionChanges(id, base.id)
  return <span className="vhead"><span>Different from</span>{bases.length > 1 ? <Sel label="Different from" value={base.id} onChange={pick} options={bases.map(b => ({ id: b.id, label: b.label }))} /> : <b>{base.label}</b>}{c && <small>{summary(c)}</small>}</span>
}
export function VersionPatch({ id, against, name }: { id: string; against: Base; name: string }) {
  const [wait, setWait] = useState(false), { data: c } = useVersionChanges(id, against.id)
  return <Btn disabled={wait || !c?.files.length} icon={<FileDiff size={15} />} title={`For git apply: turns ${against.label} into this version. Without the sim files`} onClick={() => { setWait(true); api.sourcePatch(id, against.id).then(b => { download(name, b); toast(`${name} saved`, 'ok') }, fail).finally(() => setWait(false)) }}>{wait ? 'Preparing' : 'Download the patch'}</Btn>
}
