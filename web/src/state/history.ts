import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { api } from '../api'
import type { Confidence, HistoryMetric, HistoryPlace, HistoryRow, HistorySource, Observation, Run, Verdict } from '../api/types'
import type { Level } from '../ui/Chart'
import { useMe, type World } from './data'
import { whenRead } from './ready'

export function useHistoryMetrics() {
  const on = useMe().data?.features.history !== false, { data } = useQuery({ queryKey: ['history', 'metrics'], queryFn: () => api.historyMetrics(), staleTime: Infinity, enabled: on })
  return useMemo(() => (on ? data : []), [on, data])
}
export function useHistorySources(): Map<string, HistorySource> {
  const on = !!useHistoryMetrics()?.length, { data } = useQuery({ queryKey: ['history', 'sources'], queryFn: () => api.historySources(), staleTime: Infinity, enabled: on })
  return useMemo(() => new Map(data?.map(s => [s.id, s])), [data])
}
const NONE: HistoryPlace[] = []
/** The places of the collection on the map of a version: cities by the names people know, and historical regions. */
export function useHistoryPlaces(ref: string): HistoryPlace[] {
  const on = !!useHistoryMetrics()?.length
  return useQuery({ queryKey: ['history', 'places', ref], queryFn: () => whenRead(ref, () => api.historyPlaces(ref)), staleTime: Infinity, enabled: on && !!ref }).data ?? NONE
}
/** Colours of the verdicts for the map, dark and light. The same as --h-... in styles.css: neither those of run A and B nor those of a warning. */
export const VERDICT_RGB: Record<Verdict, [[number, number, number], [number, number, number]]> = { inside: [[47, 179, 160], [18, 133, 122]], near: [[120, 164, 155], [112, 172, 163]], low: [[176, 112, 232], [142, 85, 196]], high: [[235, 200, 70], [196, 146, 0]], not_comparable: [[118, 130, 135], [150, 162, 166]] }
export const useRunHistory = (run: Run | undefined, metric?: string) => useQuery({ queryKey: ['history', run?.id, run?.state, metric], queryFn: () => api.runHistory(run!.id, { metric }), enabled: run?.state === 'done', staleTime: Infinity, placeholderData: p => p })

export const VERDICT: Record<Verdict, { word: string; hint: string; color: string }> = {
  inside: { word: 'inside', hint: 'The sim lies within the range of the source', color: 'var(--h-in)' }, near: { word: 'near', hint: 'Just outside the range of the source', color: 'var(--h-near)' },
  low: { word: 'too low', hint: 'The sim lies below the range of the source', color: 'var(--h-low)' }, high: { word: 'too high', hint: 'The sim lies above the range of the source', color: 'var(--h-high)' },
  not_comparable: { word: 'not comparable', hint: 'Shown for orientation, not scored', color: 'var(--h-not)' },
}
export const CONFIDENCE: Record<Confidence, string> = { A: 'A: contemporary count or measurement', B: 'B: solid record or reconstruction', C: 'C: scholarly estimate', D: 'D: rough guess' }
export const years = (o: Observation) => (o.year_to && o.year_to !== o.year ? `${o.year} to ${o.year_to}` : String(o.year))
/** Provinces an observation speaks about. The world has none of its own. */
export function placeOf(w: World, o: Observation, places: Map<string, HistoryPlace>): number[] {
  if (o.place_type === 'world') return []
  if (o.place_type === 'province') return [Number(o.place)]
  if (o.place_type === 'group') return places.get(String(o.place))?.provinces ?? []
  const r = w.rows(o.place_type), i = r.index.get(o.place)
  return i == null ? [] : r.members[i]
}
/** Everything a place can be looked up by: its own names, and the areas, regions and countries it mostly lies in. The world lies in none. */
export function wordsOf(w: World, o: Observation, places: Map<string, HistoryPlace>): string {
  const ids = placeOf(w, o, places), n = new Map<string, number>(), known = places.get(String(o.place))
  for (const i of ids) { const p = w.byId.get(i); if (p) for (const t of new Set([p.name, w.label('area', p.area), w.label('region', p.region), w.label('superregion', p.superregion), w.label('continent', p.continent), w.label('owner', p.owner)])) if (t) n.set(t, (n.get(t) ?? 0) + 1) }
  return [o.place_label, o.place, ...(known?.names ?? []), ...[...n].filter(([, c]) => c >= ids.length * 0.6).map(([t]) => t)].join(' ')
}
export const placeMap = (l: HistoryPlace[]) => new Map(l.map(p => [p.id, p]))
/** Is the sim measured in the unit of the source, so that both can stand on one axis? */
export const sameAxis = (r: HistoryRow) => r.sim != null && r.best != null

const same = (a: string, b: string) => a.replace(/\s/g, '') === b.replace(/\s/g, '')
/** Sources as levels in a chart of the same measure. Only numbers that can be compared directly, and only for the start of the game. */
export function useLevels(rows: HistoryRow[], metrics: HistoryMetric[] | undefined, expr: string): Level[] {
  return useMemo(() => { const m = metrics?.find(x => x.comparability === 'direct' && x.expr && same(x.expr, expr)); return m ? rows.filter(r => r.metric === m.id && r.verdict !== 'not_comparable').slice(0, 4).map(r => ({ id: r.id, label: `${years(r)}, source ${r.confidence}`, title: `${r.place_label}, ${years(r)}: ${r.best ?? ''} (${r.low ?? '?'} to ${r.high ?? '?'})`, lo: r.low, best: r.best, hi: r.high })) : [] }, [rows, metrics, expr])
}
