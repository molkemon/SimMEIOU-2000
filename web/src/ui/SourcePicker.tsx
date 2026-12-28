import { useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleAlert, CloudOff, FolderGit2, FolderOpen, GitBranch, GitCommitHorizontal, GitCompareArrows, GitMerge, GitPullRequest, History, RefreshCw, Search, Tag, TriangleAlert } from 'lucide-react'
import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { ApiError, type Source, type SourceKind } from '../api/types'
import { ago, day, short } from '../lib/format'
import { client, useKnobs, useLocal, usePatches, useSources } from '../state/data'
import { draft } from '../state/draft'
import { follow } from '../state/ready'
import { go, setParams, useLoc } from '../state/router'
import { FOLDER_SAVED, fail, store, toast, ui } from '../state/store'
import { Badge, Bar, Btn, Busy, cx, Empty, Modal, SearchBox } from './base'
import { HelpLink } from './HelpLink'
import { MAP_ONCE } from './MapWait'

const ICON: Record<SourceKind, ReactNode> = { folder: <FolderOpen size={15} />, local_branch: <FolderGit2 size={15} />, remote_branch: <GitBranch size={15} />, commit: <GitCommitHorizontal size={15} />, pr: <GitPullRequest size={15} />, tag: <Tag size={15} /> }
const KIND: Record<SourceKind, string> = { folder: 'Folder', local_branch: 'Local branch', remote_branch: 'Branch', commit: 'Commit', pr: 'Pull request', tag: 'Tag' }
type Tab = 'all' | 'folder' | 'local_branch' | 'remote_branch' | 'pr' | 'merged' | 'recent'

export const sourceTitle = (s: Source) => (s.kind === 'pr' && s.pr && !s.label.includes(' ') ? `${s.label} ${s.pr.title}` : s.label)
/** What to show for a source id when the source itself is not in the list. */
export const shortRef = (ref: string) => { const [kind, ...r] = ref.split(':'), t = (r.length > 1 ? r.slice(1).join(':') : r[0] ?? kind).replace(/^origin\//, ''); return kind === 'pr' ? `#${t.replace('#merge', ' merged')}` : /^[0-9a-f]{40}$/.test(t) ? short(t) : t }
export const refName = (r: { ref: string; source?: Source }) => r.source?.label ?? shortRef(r.ref)
export function useSourceOf(ref: string): Source | undefined {
  const l = useSources().data?.items
  return useMemo(() => l?.find(s => s.id === ref), [l, ref])
}
export function SourceName({ id }: { id: string }) {
  const s = useSourceOf(id)
  return <span className="srcname" title={s ? `${KIND[s.kind]} in ${s.repo || 'a folder'}\n${s.subject}` : id}>{s && ICON[s.kind]}<span>{s ? sourceTitle(s) : shortRef(id)}</span></span>
}

const PHASE: Record<string, string> = { resolve: 'Looking it up', fetch: 'Fetching from GitHub', extract: 'Unpacking', parse: 'Reading the script', map: MAP_ONCE, done: 'Ready' }
interface Preparing { phase: string; progress: number; error?: string }
/** Everything that comes out of the script of a version. */
const OF_SCRIPT = ['knobs', 'keys', 'patches', 'literals', 'climates', 'source', 'place', 'literal']
/** A link, a number of a pull request, a commit, two versions with dots between them, or a path: something to look up, not to search for. */
export const isLink = (q: string) => /^https?:|^#\d+$|^[0-9a-f]{7,40}$|^\S+\/\S+#\d+$|^\S+?\.{2,3}\S+$|^(\/|~\/|[A-Za-z]:[\\/])/.test(q.trim())
/** What is known about the preparation of every source, so that the page beside the field can say it too. */
const preparing = store<{ of: Record<string, Preparing | null> }>({ of: {} })
export const usePreparing = (id: string): Preparing | null => preparing.use(s => s.of[id] ?? null)
export const phaseName = (p: Preparing | null) => (p ? PHASE[p.phase] ?? p.phase : '')
/** Follows the preparation of a source: fetching, extracting, parsing. */
export function usePrepare(s: Source | undefined): Preparing | null {
  const c = useQueryClient(), st = usePreparing(s?.id ?? '')
  useEffect(() => {
    if (!s) return
    const id = s.id, set = (v: Preparing | null | ((p: Preparing | null) => Preparing | null)) => preparing.set(o => ({ of: { ...o.of, [id]: typeof v === 'function' ? v(o.of[id] ?? null) : v } }))
    set(null)
    if (s.prepared) return
    let off = () => {}, dead = false
    set({ phase: 'Waiting', progress: 0 })
    // the script is read before the map is drawn: knobs and numbers need not wait for the map
    let read = false
    const fresh = () => { if (read) return; read = true; for (const k of OF_SCRIPT) void c.invalidateQueries({ queryKey: [k, id] }) }
    api.prepareSource(id).then(() => { if (!dead) off = follow(id, e => { set(e); if (e.phase === 'map') fresh() }, () => { set(p => (p?.error ? p : null)); fresh(); void c.invalidateQueries({ queryKey: ['static', id] }); void c.invalidateQueries({ queryKey: ['sources'] }) }) }, e => set({ phase: '', progress: 0, error: (e as Error).message }))
    return () => { dead = true; off() }
  }, [s?.id, s?.prepared, c]) // eslint-disable-line react-hooks/exhaustive-deps
  return st
}

/** A folder on this machine can change between two looks at it: when the window comes back, or SimMEIOU wrote into it, it is read again. */
export function useFolderWatch(ref: string) {
  const c = useQueryClient(), last = useRef({ at: Date.now(), of: '', tree: '' })
  useEffect(() => {
    if (!ref.startsWith('folder:') || ref.includes('@')) return
    const look = (first = false) => {
      const l = last.current
      if (!first && Date.now() - l.at < 3000) return
      l.at = Date.now()
      api.prepareSource(ref).then(s => {
        const tree = s?.snapshot ?? '', was = l.of === ref ? l.tree : ''
        last.current = { at: Date.now(), of: ref, tree }
        if (!was || !tree || was === tree) return
        for (const k of OF_SCRIPT) void c.invalidateQueries({ queryKey: [k, ref] })
        void c.invalidateQueries({ queryKey: ['sources'] })
        toast('The folder has changed: its script was read again')
      }, () => {})
    }
    look(true)
    const f = () => look()
    const now = () => look(true)
    addEventListener('focus', f); addEventListener(FOLDER_SAVED, now)
    return () => { removeEventListener('focus', f); removeEventListener(FOLDER_SAVED, now) }
  }, [ref, c])
}

/** Queues two runs that differ only in the source and opens the comparison. The server reads both versions by itself; the fixes are the ones that each version needs. */
export async function runBoth(before: string, after: Source, what: string | [string, string]) {
  const base = await api.resolveSource(before), d = draft.get()
  const spec = { ...(d.visibility && { visibility: d.visibility }), iters: d.iters, seed: d.seed, ...(d.seeds > 1 && { seeds: d.seeds }), patches: null, overrides: [], finalise: d.finalise, record: { province_every: d.every } }
  const [x, y] = typeof what === 'string' ? [`${what}, before`, `${what}, after`] : what
  const a = await api.createRun({ ...spec, name: x, ref: base.id }), b = await api.createRun({ ...spec, name: y, ref: after.id })
  toast(`Both runs are queued: ${d.iters} iterations, ${d.seeds} seed${d.seeds > 1 ? 's' : ''} each`, 'ok')
  refreshLists()
  go('compare', '', { a: a.id, b: b.id, it: null })
}
const refreshLists = () => { void client.invalidateQueries({ queryKey: ['queue'] }); void client.invalidateQueries({ queryKey: ['runs'] }) }
/** The two versions that belong together: a pull request and its base, a commit and the one before, a sim and the sim before, two sides of a compare link. */
export function bothOf(s: Source): { label: string; hint: string; run: () => Promise<void> } | null {
  const n = s.commits ? `, ${s.commits} commit${s.commits > 1 ? 's' : ''} between them` : ''
  if (s.kind === 'pr' && s.pr) return { label: 'PR vs its base', hint: `Queues a run of ${s.pr.base}, where the pull request started, and one of #${s.pr.number}, then compares them`, run: () => runBoth(s.base_sha ?? s.pr!.base, s, `#${s.pr!.number}`) }
  if (s.base_label && s.base_sha && s.sha && !s.sim && !s.base_label.startsWith('the sim')) return { label: `Compare with ${s.base_label.slice(0, 24)}`, hint: `Queues a run of ${s.base_label} and one of ${short(s.sha)}${n}, then compares them`, run: () => runBoth(s.base_sha!, s, [`Before: ${s.base_label!}`, `After: ${s.label}`]) }
  if (s.base_label && s.base_sha) return { label: 'Since the last sim', hint: `This commit only holds the result of a sim, the script is the one of its parent. Queues a run of ${s.base_label} and one of ${short(s.sha)}${n}, then compares them`, run: () => runBoth(s.base_sha!, s, short(s.sha)) }
  if (s.kind === 'commit' && s.base_sha) return { label: 'Before vs after', hint: 'Queues a run of the commit before and one of this commit, then compares them', run: () => runBoth(s.base_sha!, s, short(s.sha)) }
  return null
}
/** On the page of the code nothing is calculated: there the two versions that belong together are shown beside each other. */
async function showBoth(s: Source) {
  const x = s.base_sha ? s : await api.lookSource(s.id), base = x.base_sha ? `commit:${x.base_sha}` : s.pr ? `remote:${s.repo}:${s.pr.base}` : ''
  if (!base) throw new ApiError('It is not known what this version began with', 422, 'Choose the version to compare with yourself.')
  setParams({ cref: s.id, tab: 'changes', va: base, vk: null, vs: null, see: null }, true)
}
const lookOf = (s: Source): ReturnType<typeof bothOf> => (s.kind === 'pr' || s.base_sha ? { label: 'Show its changes', hint: s.kind === 'pr' && s.pr ? `Shows the code of #${s.pr.number} and what it changes in ${s.pr.base}` : `Shows this version and what is different from ${s.base_label ?? 'the commit before'}`, run: () => showBoth(s) } : null)
export const mergeOf = (subject: string) => { const m = /^Merge pull request #(\d+) from [^/\s]+\/(\S+)/.exec(subject); return m && { n: m[1], branch: m[2] } }
/** What a merged pull request is called: its merge commit only names the branch. It never changes, so it is asked for once. */
export const titleQuery = (n: string) => ({ queryKey: ['prtitle', n], staleTime: Infinity, gcTime: Infinity, retry: false, queryFn: async () => { const s = await api.lookSource(`pr:MEIOU-and-Taxes:${n}`); return { title: s.pr?.title ?? '', url: s.url ?? '' } } })
/** The last merged pull requests of the branch everybody works on, found by walking back from its newest commit. */
export function useMerged(on: boolean, most = 12): Source[] | undefined {
  const { data } = useQuery({ queryKey: ['merged', most], enabled: on, staleTime: 300_000, retry: false, queryFn: async () => {
    const out: Source[] = []
    let id: string | undefined = (await api.status()).base_ref ?? undefined
    if (id) id = `commit:${(await api.lookSource(id)).sha}`
    for (let n = 0; id && n < 60 && out.length < most; n++) { const s: Source = await api.lookSource(id), m = mergeOf(s.subject); if (m) out.push({ ...s, label: `#${m.n} ${m.branch}`, subject: m.branch }); id = s.base_sha && `commit:${s.base_sha}` }
    return Promise.all(out.map(async s => { const n = /^#(\d+)/.exec(s.label)![1], t = await client.fetchQuery(titleQuery(n)).catch(() => null); return t?.title ? { ...s, label: `#${n} ${t.title}` } : { ...s, subject: '' } }))
  } })
  return data
}

function Row({ s, on, look, onPick, onDone }: { s: Source; on: boolean; look: boolean; onPick: (s: Source) => void; onDone: () => void }) {
  const both = look ? lookOf(s) : bothOf(s), [w, setW] = useState(false)
  return (
    <div className={cx('src', on && 'on')}>
      <button type="button" className="main" onClick={() => onPick(s)}>
        <span className="ico">{ICON[s.kind]}</span>
        <span className="t"><b>{sourceTitle(s)}</b>{s.kind !== 'pr' && s.subject && <small>{s.subject}</small>}{s.kind === 'pr' && s.pr && <small>{s.pr.head} into {s.pr.base}</small>}</span>
        <span className="b">
          {s.dirty && <Badge kind="warn" icon={<TriangleAlert size={12} />} title={s.warnings.join('\n')}>Uncommitted changes</Badge>}
          {s.pr && <Badge kind={s.pr.state}>{s.pr.state}</Badge>}
          {s.prepared && <Badge title="Already read by the server, starts at once">Ready</Badge>}
          {s.sha && <code>{short(s.sha)}</code>}
        </span>
        <span className="w">{s.author && <span>{s.author}</span>}<time title={s.date}>{ago(s.date)}</time></span>
      </button>
      {both && <Btn small icon={<GitCompareArrows size={14} />} title={both.hint} disabled={w} onClick={() => { setW(true); both.run().then(onDone, fail).finally(() => setW(false)) }}>{both.label}</Btn>}
    </div>
  )
}

export function SourceDialog({ value, onPick, onClose, title = 'Choose a source', ask = '' }: { value?: string; onPick: (s: Source) => void; onClose: () => void; title?: string; /** What to look up at once. */ ask?: string }) {
  const local = useLocal(), { data, isLoading, error } = useSources(), c = useQueryClient(), recent = ui.use(s => s.recent), look = useLoc().view === 'code', merged = useMerged(look)
  const [tab, setTab] = useState<Tab>(() => (recent.length ? 'recent' : 'remote_branch')), [q, setQ] = useState(ask), [found, setFound] = useState<Source | null>(null), [err, setErr] = useState<ApiError | null>(null), [wait, setWait] = useState(false), [fetching, setFetching] = useState(false)
  const link = isLink(q)
  const seq = useRef(0)
  const resolve = (text = q.trim()) => {
    if (!text) return
    const n = ++seq.current
    setWait(true); setErr(null); setFound(null)
    api.resolveSource(text).then(s => { if (n === seq.current) setFound(s) }, e => { if (n === seq.current) setErr(e) }).finally(() => { if (n === seq.current) setWait(false) })
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { setErr(null); setFound(null); seq.current++; setWait(false); if (!link) return; const t = setTimeout(() => resolve(), 350); return () => clearTimeout(t) }, [q])
  const items = data?.items ?? [], w = q.toLowerCase().split(/\s+/).filter(Boolean)
  const match = (s: Source) => link || w.every(x => `${s.label} ${s.subject} ${s.author} ${s.pr?.title ?? ''} ${s.sha ?? ''}`.toLowerCase().includes(x))
  // the newest hit comes first, but a name that is or begins with the search before all others
  const near = (s: Source) => { const n = s.label.toLowerCase(), x = q.trim().toLowerCase(); return n === x ? 0 : n.startsWith(x) ? 1 : n.includes(x) ? 2 : 3 }
  const inTab = (t: Tab) => (t === 'all' ? [...items].sort((a, b) => near(a) - near(b) || Number(recent.includes(b.id)) - Number(recent.includes(a.id))) : t === 'recent' ? [...recent.map(id => items.find(s => s.id === id)).filter(s => !!s), ...items.filter(s => (s.kind === 'commit' || s.kind === 'tag') && !recent.includes(s.id))] : t === 'merged' ? merged ?? [] : items.filter(s => s.kind === t)).filter(match)
  const searching = !!w.length && !link
  useEffect(() => { setTab(t => (searching ? (t === 'recent' || t === 'remote_branch' ? 'all' : t) : t === 'all' ? (recent.length ? 'recent' : 'remote_branch') : t)) }, [searching]) // eslint-disable-line react-hooks/exhaustive-deps
  const tabs: { id: Tab; label: string; icon: ReactNode }[] = [
    ...(searching ? [{ id: 'all' as const, label: 'Everything', icon: <Search size={14} /> }] : []),
    { id: 'recent', label: 'Recent', icon: <History size={14} /> }, { id: 'remote_branch', label: local ? 'Remote branches' : 'Branches', icon: ICON.remote_branch }, { id: 'pr', label: 'Pull requests', icon: ICON.pr }, ...(look ? [{ id: 'merged' as const, label: 'Merged', icon: <GitMerge size={14} /> }] : []),
    ...(local ? [{ id: 'local_branch' as const, label: 'Local branches', icon: ICON.local_branch }, { id: 'folder' as const, label: 'Folders', icon: ICON.folder }] : []),
  ]
  const pick = (s: Source) => { ui.set(u => ({ recent: [s.id, ...u.recent.filter(x => x !== s.id)].slice(0, 12) })); if (!items.some(x => x.id === s.id)) c.setQueryData(['sources'], { ...data, items: [s, ...items] }); onPick(s); onClose() }
  const stale = data?.stale, list = inTab(tab), both = found && (look ? lookOf(found) : bothOf(found))
  const refresh = () => { setFetching(true); api.refreshSources().then(() => c.invalidateQueries({ queryKey: ['sources'] }), fail).finally(() => setFetching(false)) }
  return (
    <Modal label={title} onClose={onClose} className="picker">
      <header><h2>{title} <HelpLink page="Choosing-a-source" what="choosing a source" /></h2><Btn kind="ghost" small icon={<RefreshCw size={14} className={cx(fetching && 'spin')} />} onClick={refresh} disabled={fetching}>Refresh from GitHub</Btn></header>
      <SearchBox autoFocus value={q} onChange={setQ} placeholder={local ? 'Paste a GitHub link or folder path, or type a branch, tag, commit or #number' : 'Paste a GitHub link, or type a branch, tag, commit or #number'}
        onKeyDown={e => { if (e.key === 'Enter') { if (found) pick(found); else if (!link && list.length) pick(list[0]); else if (!link && inTab('all').length) pick(inTab('all')[0]); else resolve() } }} />
      {stale && <p className="note warn"><CloudOff size={14} aria-hidden />Could not refresh from GitHub{typeof stale === 'object' && stale.since ? `, last fetched ${ago(stale.since)}` : ''}. Known sources still work.</p>}
      {wait && <p className="note"><Busy>Looking it up on GitHub</Busy></p>}
      {err && <div className="note bad"><CircleAlert size={15} aria-hidden /><div><b>{err.message}</b>{err.hint && <p>{err.hint}</p>}</div></div>}
      {found && (
        <div className="found">
          <Row s={{ ...found }} on={found.id === value} look={look} onPick={pick} onDone={onClose} />
          <p>{found.warnings.map(x => <span key={x} className="note warn"><TriangleAlert size={13} />{x}</span>)}
            <Btn kind="primary" small onClick={() => pick(found)}>Use this source</Btn>
            {found.kind === 'pr' && !found.id.endsWith('#merge') && <Btn small title="The state GitHub would create by merging it now" onClick={() => pick({ ...found, id: `${found.id}#merge`, label: `${found.label} merged`, prepared: false })}>Use it merged into {found.pr?.base}</Btn>}
            {both && <small>{both.hint}.</small>}</p>
        </div>
      )}
      <div className="tabs" role="tablist">{tabs.map(t => <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}>{t.icon}{t.label}{!(isLoading || (t.id === 'merged' && !merged)) && <i>{inTab(t.id).length}</i>}</button>)}</div>
      <div className="srclist">
        {isLoading && <Busy>Loading sources</Busy>}
        {error && <Empty title="The sources could not be loaded">{error.message}</Empty>}
        {list.map(s => <Row key={s.id} s={s} on={s.id === value} look={look} onPick={tab === 'merged' ? x => void showBoth(x).then(onClose, fail) : pick} onDone={onClose} />)}
        {data && !list.length && (tab === 'merged' && !merged ? <Busy>Looking through the branch</Busy> : tab === 'folder' || tab === 'local_branch' ? <Empty title={q ? 'Nothing matches' : 'Nothing registered yet'}>Add a MEIOU folder or git checkout of this machine.</Empty> : <Empty title={q ? 'Nothing matches here' : 'Nothing here'}>{searching && inTab('all').length ? <>But {inTab('all').length} elsewhere. <Btn small onClick={() => setTab('all')}>Show them</Btn></> : 'Paste a link to look it up on GitHub, or press Enter to ask GitHub for this name. Two versions with three dots between them are compared: abc1234...v3.0-dev.'}</Empty>)}
      </div>
      {local && <footer><Btn small kind="ghost" icon={<FolderOpen size={14} />} onClick={() => { onClose(); ui.set({ panel: 'places' }) }}>Folders and checkouts of this machine</Btn><span>Runs from folders and local branches stay on this machine until you publish them.</span></footer>}
    </Modal>
  )
}

/** The one control for choosing a source, with its state below. */
export function SourceField({ value, onChange, title, compact }: { value: string; onChange: (id: string) => void; title?: string; compact?: boolean }) {
  useFolderWatch(value)
  const [open, setOpen] = useState(false), s = useSourceOf(value), prep = usePrepare(s), knobs = useKnobs(value).data, ready = !prep || prep.error || prep.phase === 'map'
  usePatches(ready ? value : '')
  const missing = knobs?.knobs.filter(k => k.available === false) ?? []
  return (
    <div className="srcfield">
      <button type="button" className="field" onClick={() => setOpen(true)}>
        {s ? <><span className="ico">{ICON[s.kind]}</span><span className="t"><b>{sourceTitle(s)}</b><small>{[s.sha && short(s.sha), s.author, s.date && day(s.date)].filter(Boolean).join(' · ')}</small></span></> : <span className="t"><b>{value ? shortRef(value) : 'Choose a source'}</b><small>Branch, pull request, commit</small></span>}
        <span className="go">Change</span>
      </button>
      {s?.dirty && <p className="note warn"><TriangleAlert size={13} aria-hidden />Includes changes that are not committed. They are copied when you queue.</p>}
      {prep && !prep.error && <p className="note"><Bar value={prep.progress} busy />{PHASE[prep.phase] ?? prep.phase}</p>}
      {prep?.error && <p className="note bad"><CircleAlert size={13} aria-hidden />{prep.error}</p>}
      {!compact && ready && missing.length > 0 && <details className="note"><summary>{missing.length} knob{missing.length > 1 ? 's do' : ' does'} not exist in this source</summary>{missing.map(k => k.label).join(', ')}</details>}
      {open && <SourceDialog value={value} title={title} onPick={x => onChange(x.id)} onClose={() => setOpen(false)} />}
    </div>
  )
}
