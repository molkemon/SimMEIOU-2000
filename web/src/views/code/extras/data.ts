import { useQueries, useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { api } from '../../../api'
import type { Source } from '../../../api/types'
import { day, short } from '../../../lib/format'
import { useSources } from '../../../state/data'
import { whenRead } from '../../../state/ready'
import { type CodeDiff, uncolour } from '../../../lib/code'
import { mergeOf, shortRef, titleQuery, useSourceOf } from '../../../ui/SourcePicker'

/** The words may hold colour signs of the game's texts, the lines of the script keep theirs. */
const tidy = (d: CodeDiff): CodeDiff => ({ ...d, changed: d.changed.map(c => ({ ...c, lines: c.lines.map(([t, s]) => [t, uncolour(s)] as (typeof c.lines)[number]) })) })
export const useCodeDiff = (ref: string, against: string, tip = false) => useQuery({ queryKey: ['codediff', ref, against, tip], queryFn: () => whenRead(ref, () => whenRead(against, () => api.codeDiff(ref, against, tip))).then(tidy), enabled: !!ref && !!against && ref !== against, staleTime: Infinity, gcTime: 600_000, retry: false, structuralSharing: false })

export interface Against { id: string; label: string; hint: string }
const DAY = 86_400_000
/** Titles of merged pull requests by their number. */
function useTitles(subjects: string[]): Map<string, { title: string; url: string }> {
  const l = [...new Set(subjects.flatMap(s => mergeOf(s)?.n ?? []))], res = useQueries({ queries: l.map(titleQuery) })
  return new Map(l.flatMap((n, i) => (res[i].data?.title ? [[n, res[i].data!] as const] : [])))
}
const named = (label: string, titles: ReturnType<typeof useTitles>) => label.replace(/Merge pull request #(\d+) from [^/\s]+\/(\S+)/, (_, n: string, b: string) => `#${n} ${titles.get(n)?.title ?? b}`)
/** The source behind an id, also when it is not in the list. */
export function useSourceNow(id: string): Source | undefined {
  const listed = useSourceOf(id), found = useQuery({ queryKey: ['looked', id], queryFn: () => api.lookSource(id), enabled: !listed && !!id, staleTime: Infinity, retry: false }).data
  return listed ?? found
}
/** The pull request a version is, or that a merge commit brought in. */
export function usePrOf(s: Source | undefined): { n: string; title: string; url: string } | null {
  const m = s?.kind === 'commit' ? mergeOf(s.subject) : null, t = useTitles(m ? [s!.subject] : [])
  return s?.pr?.title ? { n: String(s.pr.number), title: s.pr.title, url: s.url ?? '' } : m ? { n: m.n, title: t.get(m.n)?.title ?? m.branch, url: t.get(m.n)?.url ?? s?.url ?? '' } : null
}
const state = (s: Source): Against => ({ id: s.id, label: `${day(s.date)}, ${s.subject || short(s.sha ?? '')}`, hint: `${short(s.sha ?? '')} by ${s.author}` })
/** What a version is best compared with: where a pull request or a commit began, else the branch everybody works on. That branch itself: how it was some days ago. The list of commits does not say which branch one is on, so only merges and sims are offered: single commits may never have reached the branch. */
export function useAgainsts(ref: string): Against[] {
  const src = useSourceOf(ref), list = useSources().data?.items, std = useQuery({ queryKey: ['status'], queryFn: () => api.status(), staleTime: 300_000 }).data?.base_ref
  const l = useMemo(() => {
    const out: Against[] = []
    if (!list || !std) return out
    if (src?.base_sha && src.kind !== 'remote_branch' && src.kind !== 'local_branch') out.push({ id: `commit:${src.base_sha}`, label: src.kind === 'pr' ? 'where the pull request began' : src.base_label ?? 'the commit before', hint: short(src.base_sha) })
    if (std !== ref) out.push({ id: std, label: shortRef(std), hint: 'The branch everybody works on' })
    const at = Date.parse(src?.date ?? list.find(s => s.id === std)?.date ?? ''), past = list.filter(s => s.kind === 'commit' && s.id !== ref && (s.sim || /^Merge pull request/.test(s.subject)) && at - Date.parse(s.date) > 0).sort((a, b) => Date.parse(b.date) - Date.parse(a.date))
    let last = at
    for (const s of past) { const t = Date.parse(s.date); if (out.length >= 5) break; if (last - t < (last === at ? 3 : 1) * DAY) continue; last = t; if (!out.some(o => o.id === s.id)) out.push(state(s)) }
    return out
  }, [src, list, std, ref]), titles = useTitles(l.map(a => a.label.replace(/^[^,]*, /, '')))
  return l.map(a => ({ ...a, label: named(a.label, titles) }))
}
export function useNameOf(id: string, known: Against[]): string {
  const listed = useSourceOf(id), k = known.find(x => x.id === id), found = useQuery({ queryKey: ['resolved', id], queryFn: () => api.resolveSource(id.replace(/^commit:/, '')), enabled: !k && !listed && id.startsWith('commit:'), staleTime: Infinity, retry: false }).data, s = listed ?? found, titles = useTitles(s && !k ? [s.subject] : [])
  return k?.label ?? (s ? (s.kind === 'commit' ? named(state(s).label, titles) : s.label) : shortRef(id))
}
