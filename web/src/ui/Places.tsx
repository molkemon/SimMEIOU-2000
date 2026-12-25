import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowUp, CircleAlert, CircleCheck, Folder, FolderGit2, Gamepad2, GitBranch, Search, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api'
import type { Detected } from '../api/types'
import { useMe, useSources } from '../state/data'
import { fail, toast, ui } from '../state/store'
import { Btn, Busy, cx, Empty, Modal, Tick } from './base'
import { HelpLink } from './HelpLink'

/** Folder browser of the server's own machine. */
export function DirBrowser({ start = '', want, onPick }: { start?: string; want: 'meiou' | 'eu4'; onPick: (path: string) => void }) {
  const [path, setPath] = useState(start), [typed, setTyped] = useState<string | null>(null), { data, error, isFetching } = useQuery({ queryKey: ['fs', path], queryFn: () => api.listDir(path), placeholderData: p => p })
  return (
    <div className="dirs">
      <form onSubmit={e => { e.preventDefault(); if (typed != null) { setPath(typed); setTyped(null) } }}>
        <Btn small aria-label="Folder above" icon={<ArrowUp size={14} />} disabled={!data?.parent} onClick={() => { setPath(data!.parent!); setTyped(null) }} />
        <input type="text" aria-label="Folder path" spellCheck={false} value={typed ?? data?.path ?? path} onChange={e => setTyped(e.target.value)} /><Btn small type="submit" disabled={typed == null}>Go</Btn>
      </form>
      {error && <p className="note bad"><CircleAlert size={13} />{error.message}</p>}
      <div className={cx('list', isFetching && 'dim')}>
        {data?.dirs.map(d => <button type="button" key={d.path} className={cx(d[want] && 'hit')} onDoubleClick={() => onPick(d.path)} onClick={() => { setPath(d.path); setTyped(null) }}><Folder size={14} />{d.name}{d[want] && <small>{want === 'eu4' ? 'EU4 is here' : 'MEIOU is here'}</small>}</button>)}
        {data && !data.dirs.length && <p>No folders in here.</p>}
      </div>
      <Btn small kind="primary" disabled={!data} onClick={() => onPick(data!.path)}>Use this folder</Btn>
    </div>
  )
}

const add = (d: { path: string; label: string; kind: 'folder' | 'repo' }) => (d.kind === 'repo' ? api.addRepo(d.path, d.label) : api.addFolder(d.path, d.label))
export function PlacesBody() {
  const { data } = useSources(), c = useQueryClient(), [found, setFound] = useState<Detected[] | null>(null), [busy, setBusy] = useState(false), [browse, setBrowse] = useState<'folder' | 'repo' | null>(null)
  const again = () => c.invalidateQueries({ queryKey: ['sources'] }), repos = data?.repos.filter(r => r.kind === 'local') ?? [], folders = data?.folders ?? []
  const known = new Set([...repos.map(r => r.url), ...folders.map(f => f.path)])
  const put = (d: { path: string; label: string; kind: 'folder' | 'repo' }) => add(d).then(() => { toast(`${d.label} added`, 'ok'); setBrowse(null); return again() }, fail)
  return (
    <>
      <p className="lead">A git checkout offers all its branches. A folder offers exactly what is in it, uncommitted edits included. SimMEIOU reads them, and writes into them only when you choose <b>Save to src</b> and confirm the lines it shows.</p>
      <ul className="places">
        {repos.map(r => <li key={r.id}><FolderGit2 size={16} /><span><b>{r.label}</b><small>{r.url}</small></span><Btn small kind="ghost" aria-label={`Remove ${r.label}`} title="Remove from the list, the files stay" icon={<Trash2 size={14} />} onClick={() => api.removeRepo(r.id).then(again, fail)} /></li>)}
        {folders.map(f => <li key={f.id}><Folder size={16} /><span><b>{f.label}</b><small>{f.path}</small></span><Btn small kind="ghost" aria-label={`Remove ${f.label}`} title="Remove from the list, the files stay" icon={<Trash2 size={14} />} onClick={() => api.removeFolder(f.id).then(again, fail)} /></li>)}
        {!repos.length && !folders.length && <Empty title="Nothing added yet">Everything on GitHub works without this.</Empty>}
      </ul>
      <p className="row"><Btn small icon={<Search size={14} />} disabled={busy} onClick={() => { setBusy(true); api.detectFolders().then(setFound, fail).finally(() => setBusy(false)) }}>Find MEIOU on this machine</Btn>
        <Btn small icon={<FolderGit2 size={14} />} on={browse === 'repo'} onClick={() => setBrowse(b => (b === 'repo' ? null : 'repo'))}>Add a git checkout</Btn><Btn small icon={<Folder size={14} />} on={browse === 'folder'} onClick={() => setBrowse(b => (b === 'folder' ? null : 'folder'))}>Add a folder</Btn>{busy && <Busy>Searching the usual places</Busy>}</p>
      {found && <ul className="places found">{found.map(d => <li key={d.path}>{d.kind === 'repo' ? <FolderGit2 size={16} /> : <Folder size={16} />}<span><b>{d.label}</b><small>{d.path}</small>{d.detail && <small>{d.detail}</small>}</span>{known.has(d.path) ? <small>Added</small> : <Btn small kind="primary" onClick={() => void put(d)}>Add</Btn>}</li>)}{!found.length && <Empty title="No MEIOU found">Add it by hand, or work from GitHub.</Empty>}</ul>}
      {browse && <DirBrowser want="meiou" onPick={p => void put({ path: p, label: p.split(/[\\/]/).filter(x => x && x !== 'src' && x !== 'MEIOUandTaxes1').at(-1) ?? p, kind: browse })} />}
    </>
  )
}
/** Settings of the person at this machine that are no folders. */
function Defaults() {
  const c = useQueryClient(), me = useMe().data, [busy, setBusy] = useState(false)
  const put = (v: boolean) => { setBusy(true); api.saveSetup({ private_runs: v }).then(() => { toast(v ? 'New runs are only for you' : 'New runs are for everybody here', 'ok'); return c.invalidateQueries({ queryKey: ['me'] }) }, fail).finally(() => setBusy(false)) }
  return <section className="defaults"><h3>New runs</h3><Tick checked={!!me?.private_runs} onChange={v => { if (!busy) put(v) }}>Only for me, unless I say otherwise</Tick><p className="hintline">For runs of versions from GitHub, if you invited others to this server. They do not find such a run; in the queue it is a “private sim”. Runs from your folders stay on this machine anyway.</p><p className="hintline"><span>Others get in with a name and a code that you make for them on this machine. How: <HelpLink page="Hosting-it-for-others" what="inviting others" /></span></p></section>
}
export function PlacesDialog() {
  const close = () => ui.set({ panel: 'none' })
  return <Modal label="Folders and settings of this machine" className="placesdlg" onClose={close}><header><h2>Folders and settings of this machine</h2><Btn small onClick={close}>Done</Btn></header><PlacesBody /><Defaults /></Modal>
}

/** MEIOU copies found on the machine. Nothing is used before its owner says so; what lies below Downloads may come from anybody and is not ticked. */
function Proposals() {
  const c = useQueryClient(), { data } = useQuery({ queryKey: ['detect'], queryFn: () => api.detectFolders(), staleTime: Infinity }), [off, setOff] = useState<Record<string, boolean>>({}), [busy, setBusy] = useState(false)
  const list = (data ?? []).filter(d => !d.registered), on = (d: Detected) => off[d.path] ?? d.ticked !== false, chosen = list.filter(on)
  if (!data) return <Busy>Looking for MEIOU on this machine</Busy>
  if (!list.length) return null
  const use = async () => { setBusy(true); try { for (const d of chosen) { await api.addFolder(d.path, `${d.label} (working folder)`); if (d.kind === 'repo') await api.addRepo(d.path, d.label) } toast('Added', 'ok') } catch (x) { fail(x) } finally { setBusy(false); void c.invalidateQueries({ queryKey: ['detect'] }); void c.invalidateQueries({ queryKey: ['sources'] }) } }
  return (
    <div className="proposals">
      <p>Found on this machine. Tick what SimMEIOU may read. It writes there only when you save numbers into src yourself; all other folders are left alone.</p>
      <ul className="places found">{list.map(d => <li key={d.path}><Tick checked={on(d)} onChange={v => setOff(o => ({ ...o, [d.path]: v }))}><b>{d.label}</b><small>{d.path}</small>{d.ticked === false && <small>A download: only if you trust where it came from</small>}</Tick></li>)}</ul>
      <Btn small kind="primary" disabled={busy || !chosen.length} onClick={() => void use()}>Use the ticked ones</Btn>
    </div>
  )
}

/** First start on one's own machine: the game, git, and optionally local MEIOU copies. */
export function SetupScreen({ onDone }: { onDone: () => void }) {
  const c = useQueryClient(), { data, error } = useQuery({ queryKey: ['setup'], queryFn: () => api.setup() }), [err, setErr] = useState<{ message: string; hint?: string } | null>(null), [busy, setBusy] = useState(false), [browse, setBrowse] = useState(false)
  const choose = (eu4: string) => { setBusy(true); setErr(null); api.saveSetup({ eu4 }).then(s => { c.setQueryData(['setup'], s); setBrowse(false) }, setErr).finally(() => setBusy(false)) }
  if (error) return <main className="center"><Empty title="The setup could not be loaded">{error.message}</Empty></main>
  if (!data) return <main className="center"><Busy>Looking around</Busy></main>
  const ok = data.eu4?.ok, cand = data.eu4_candidates, git = data.git?.ok !== false
  return (
    <main className="setup">
      <h1>Welcome to <Brand /></h1>
      <p className="lead">Three things, then the first sim can start.</p>
      <section>
        <h2>{ok ? <CircleCheck size={18} className="okc" /> : <Gamepad2 size={18} />}Europa Universalis IV</h2>
        {ok ? <p>{data.eu4!.path}{data.eu4!.detail && ` (${data.eu4!.detail})`} <Btn small kind="ghost" onClick={() => setBrowse(b => !b)}>Change</Btn></p> : <p>The sim reads the vanilla files of your own game. {cand.length ? 'Is it one of these?' : <b>The game was not found in the usual places.</b>} {!cand.length && 'Choose the folder that contains map, common and events. In Steam: right click the game, Manage, Browse local files.'}</p>}
        {!ok && cand.map(p => <p key={p} className="cand"><code>{p}</code><Btn small kind="primary" disabled={busy} onClick={() => choose(p)}>Use this</Btn></p>)}
        {!ok && !browse && <Btn small icon={<Folder size={14} />} onClick={() => setBrowse(true)}>Choose the folder myself</Btn>}
        {browse && <DirBrowser want="eu4" onPick={choose} />}
        {err && <div className="note bad"><CircleAlert size={15} /><div><b>{err.message}</b>{err.hint && <p>{err.hint}</p>}</div></div>}
      </section>
      <section>
        <h2>{git ? <CircleCheck size={18} className="okc" /> : <GitBranch size={18} />}Git</h2>
        {git ? <p>Found{data.git?.detail && ` (${data.git.detail})`}. Branches, pull requests and commits come straight from GitHub.</p>
          : <><p><b>Git was not found.</b> Without it only folders on this machine can be simulated. Windows: install it from git-scm.com and keep the default choices. Linux: install the package <code>git</code>. Then check again, or start without it.</p><Btn small onClick={() => c.invalidateQueries({ queryKey: ['setup'] })}>Check again</Btn></>}
      </section>
      <section><h2><Folder size={18} />Your own MEIOU copies <small>optional</small></h2><Proposals /><PlacesBody /></section>
      <p className="row"><Btn kind="primary" disabled={!ok} onClick={() => { void api.saveSetup({ seen: true }).catch(() => null); onDone() }}>Start</Btn>{!ok && <span>Choose the EU4 folder first.</span>}</p>
    </main>
  )
}
export const Brand = () => <span className="brand">SimMEIOU<b>2000</b></span>
