import { useQueries } from '@tanstack/react-query'
import { useMemo, useRef, useState } from 'react'
import { api } from '../../api'
import type { TableResult } from '../../api/types'
import type { Code, Key } from '../../lib/code'
import { keyScope } from '../../lib/codesearch'
import { fmt, full } from '../../lib/format'
import { best } from '../../lib/search'
import type { Where } from '../../lib/toldnumbers'
import { type Side, useAllKeys, useMe, useSide } from '../../state/data'
import { useHistoryPlaces } from '../../state/history'
import { setParams, useLoc, useText } from '../../state/router'
import { useRunWorld } from '../../state/saves'
import { useSeries } from '../../state/series'
import { Pop, SearchBox, Spark, Tick } from '../../ui/base'
import { origin, RunMenu, useSides } from '../../ui/Slots'
import { HOME, panel } from './state'

export interface Place { id: number; tag: string; name: string; country: string; /** Chosen as a country: its provinces' values are those of the capital. */ whole: boolean }
const PARIS = 183
/** The run whose numbers are shown, and the place. */
export function useNumberSource() {
  const { a } = useSides(), side = useSide(a), world = useRunWorld(side?.run).data, [p] = useText('xz'), kept = panel.use(s => s.place), on = !!side && side.run.iter > 0, want = p || kept
  const place = useMemo<Place | null>(() => {
    if (!world) return null
    const c = /^[A-Z]\w\w$/.test(want) ? world.country.get(want) : undefined, id = c ? c.capital : +want || PARIS, v = world.byId.get(id) ?? world.byId.get(world.land[0])
    return v ? { id: v.id, tag: c?.tag ?? v.owner, name: c?.name ?? v.name, country: c?.name ?? world.label('owner', v.owner), whole: !!c } : null
  }, [world, want])
  return { on: on && !!place, side, world, place }
}
export type Look = (k: string, where: Where) => number | null
const PART = 60
/** Values of keys at the end of the run, for every province and every country at once. */
export function useTables(side: Side | undefined, keys: string[], on: boolean) {
  const jobs = useMemo(() => (on && side ? (['province', 'country'] as const).flatMap(scope => { const l = keys.filter(k => side[scope].has(k)).sort(); return Array.from({ length: Math.ceil(l.length / PART) }, (_, i) => ({ scope, keys: l.slice(i * PART, (i + 1) * PART) })) }) : []), [side, keys, on])
  const res = useQueries({ queries: jobs.map(j => ({ queryKey: ['told-numbers', side!.run.id, side!.run.state === 'done' ? 'done' : side!.run.iter, j.scope, j.keys.join()], queryFn: () => api.table(side!.run.id, j.scope, j.keys), staleTime: Infinity, gcTime: 120_000 })) }), stamp = res.map(r => r.dataUpdatedAt).join()
  return useMemo(() => {
    const out = new Map<string, { t: TableResult; col: Float32Array; row: Map<string, number> }>()
    jobs.forEach((j, i) => { const t = res[i].data; if (!t) return; const row = new Map<string, number>(); t.ids.forEach((id, n) => row.set(j.scope === 'country' && t.names ? t.names[n] : String(id), n)); t.keys.forEach((k, c) => out.set(`${j.scope}:${k}`, { t, col: t.cols[c], row })) })
    return { tables: out, ready: res.every(r => !r.isLoading) }
  }, [jobs, stamp]) // eslint-disable-line react-hooks/exhaustive-deps
}
/** Looks up what a key is at the end of the run. always: even when the formulas are to stand without numbers. Helper values are not kept, places that are not known have none. */
export function useNumbers(code: Code, keys: string[], always = false): Look | null {
  const { on: any, side, place, world } = useNumberSource(), chosen = panel.use(s => s.values), on = any && (chosen || always), { tables, ready } = useTables(side, keys, on)
  return useMemo(() => {
    if (!on || !side || !place || !world || !ready) return null
    return (k, where) => {
      const key = code.key.get(k), home = key && keyScope(key)
      if (!key || where === null || home === 'scratch' || key.field?.role === 'scratch') return null
      const at = where === 'any' ? (home === 'country' ? 'country' : 'province') : where === 'capital' ? 'province' : where, id = where === 'capital' ? world.country.get(place.tag)?.capital : at === 'province' ? place.id : place.tag, t = tables.get(`${at}:${k}`), n = id ? t?.row.get(String(id)) : undefined, v = n == null ? NaN : t!.col[n]
      if (v === v) return v
      // for the game a value that is not set is 0
      return side.final && id && (home === 'both' || home === at) && (n != null || !t) ? 0 : null
    }
  }, [on, side, place, world, ready, tables, code])
}

/** Whether values of a run stand in the formulas, of which run, and of which place. country: the function runs in a country. */
export function NumbersControl({ gitRef, country }: { gitRef: string; country: boolean }) {
  const { side, world, place } = useNumberSource(), on = panel.use(s => s.values), { cref } = useLoc().params, [open, setOpen] = useState<'' | 'run' | 'place'>(''), [q, setQ] = useState(''), runRef = useRef<HTMLButtonElement>(null), placeRef = useRef<HTMLButtonElement>(null), known = useHistoryPlaces(side?.run.ref ?? '')
  const hits = useMemo(() => {
    if (!world || !q.trim() || open !== 'place') return []
    const also = new Map<number, string[]>()
    for (const p of known) if (p.kind === 'place') for (const i of p.provinces) also.set(i, [...(also.get(i) ?? []), p.label.replace(/ \(.*\)$/, ''), ...(p.names ?? [])])
    return [...best(world.countries.filter(c => c.provinces !== 0 && c.label), c => [c.name, c.tag], q, 5).map(({ x, r }) => ({ id: x.tag, name: x.name, hint: 'Country', r })), ...best(world.provinces.filter(p => !p.sea && !p.lake && !p.wasteland && p.x != null), p => [p.name, String(p.id), ...(p.capital ? [p.capital] : []), ...(also.get(p.id) ?? [])], q, 12).map(({ x, r }) => ({ id: String(x.id), name: x.name, hint: [world.label('owner', x.owner), world.label('region', x.region)].filter(Boolean).join(', '), r: r + 0.1 }))].sort((a, b) => a.r - b.r)
  }, [world, q, open, known])
  if (!side) return null
  const take = (id: string) => { panel.set({ place: id, values: true }); setParams({ xz: id }); setOpen(''); setQ('') }
  return (
    <div className="cd-real">
      <Tick checked={on} title={'Values at the end of the run. They stand only where a line really sees them: not for helpers, and not for what the function itself has changed before.'} onChange={v => panel.set({ values: v })}>Show values of a run</Tick>
      <p>Run <button type="button" ref={runRef} className="lnk" title={origin(side.run)} onClick={() => setOpen('run')}>{side.run.name}</button></p>
      <p>{country ? 'Country' : 'Place'} <button type="button" ref={placeRef} className="lnk" onClick={() => setOpen('place')}>{place ? (country ? place.country : place.name) : '…'}</button></p>
      {open === 'run' && <Pop anchor={runRef} onClose={() => setOpen('')} width={400}><RunMenu value={side.run.id} onPick={id => { setOpen(''); if (id) setParams({ a: id, cref: cref || (gitRef === HOME ? HOME : gitRef) }, true) }} /></Pop>}
      {open === 'place' && <Pop anchor={placeRef} onClose={() => { setOpen(''); setQ('') }} width={340} className="cs-choices cu-pop"><SearchBox autoFocus value={q} onChange={setQ} placeholder="Province or country" onKeyDown={e => { if (e.key === 'Enter' && hits[0]) take(hits[0].id) }} /><div className="names">{hits.map(h => <button type="button" key={h.id} onClick={() => take(h.id)}><b>{h.name}</b><small>{h.hint}</small></button>)}{!hits.length && <p>{q ? `Nothing found for “${q}”.` : 'Its values stand in the formulas; those of its owner where the owner is meant.'}</p>}</div></Pop>}
    </div>
  )
}
/** Whose values stand in the formulas, in a few words. */
export function NumbersNote({ country }: { country: boolean }) {
  const { on, side, place } = useNumberSource(), want = panel.use(s => s.values)
  return want && on && side && place ? <p className="cd-whose"><i /> values at the end of “{side.run.name}”, in {country ? place.country : place.name}</p> : null
}
/** A number in a formula: short, the full one on its title. */
export const Val = ({ v, unit }: { v: number; unit?: string }) => <span className="val" title={`${full(v)}${unit ? ` ${unit}` : ''} at the end of the run`}>{fmt(v)}</span>

/** What a key is in the run: here, where it is lowest and highest, and how it got there. */
export function KeyNumbers({ k, code, player }: { k: Key; code: Code; /** Somebody asked in a sentence: probably about a game of their own. */ player?: boolean }) {
  const saves = !!useMe().data?.features.saves
  const { on, side, world, place } = useNumberSource(), one = useMemo(() => [k.name], [k]), scope = keyScope(k), look = useNumbers(code, one, true), { tables } = useTables(side, one, on), keys = useAllKeys(side?.run.ref ?? ''), info = useMemo(() => new Map(keys.map(x => [x.key, x])), [keys])
  const at = scope === 'country' ? 'country' : 'province', t = tables.get(`${at}:${k.name}`), course = useSeries([{ side: on ? side : undefined, scope: at, ids: !place ? [] : [at === 'country' ? place.tag : place.id], expr: on && side?.[at].has(k.name) ? k.name : '' }], info, world)[0], line = course.byId.get(at === 'country' ? place?.tag ?? '' : place?.id ?? 0)
  const ends = useMemo(() => {
    if (!t || !world) return null
    const l = at === 'country' ? [...t.row].filter(([tag]) => (world.country.get(tag)?.provinces ?? 0) > 0).map(([tag, n]) => [world.label('owner', tag), t.col[n], tag] as const) : world.land.map(id => [world.byId.get(id)!.name, t.col[t.row.get(String(id)) ?? -1], String(id)] as const), some = l.filter(x => x[1] === x[1])
    if (some.length < 2) return null
    let lo = some[0], hi = some[0]
    for (const x of some) { if (x[1] < lo[1]) lo = x; if (x[1] > hi[1]) hi = x }
    return { lo, hi, n: some.length }
  }, [t, world, at])
  if (!on || !side || !place || scope === 'scratch' || scope === 'world') return null
  const v = look?.(k.name, 'any')
  if (v == null && !ends) return null
  const pick = (id: string) => { panel.set({ place: id }); setParams({ xz: id }) }
  return (
    <><div className="cd-now">
      <p><b title={v == null ? undefined : full(v)}>{v == null ? '–' : fmt(v, 4)}</b> <span title={`At the end of “${side.run.name}”`}>in {at === 'country' ? place.country : place.name}</span>{ends && <><span>lowest <button type="button" className="lnk" onClick={() => pick(ends.lo[2])}>{ends.lo[0]}</button> {fmt(ends.lo[1])}</span><span title={`Of ${ends.n.toLocaleString('en-US')} ${at === 'country' ? 'countries' : 'provinces'} with a value`}>highest <button type="button" className="lnk" onClick={() => pick(ends.hi[2])}>{ends.hi[0]}</button> {fmt(ends.hi[1])}</span></>}</p>
      {line && line.length > 2 && <span title="How it got there, over the iterations of the run"><Spark values={[...line]} w={110} h={28} /></span>}
    </div>{player && saves && !side.run.save && at === 'province' && <p className="cd-note">This is the start of a game. For your own campaign press “Open save” at the top, then “Show on the world map” here.</p>}</>
  )
}
