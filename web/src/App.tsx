import { useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleHelp, CloudOff, Ellipsis, FlaskConicalOff, KeyRound, Link, LogOut, MoonStar, Search, Settings2, Sun, SwatchBook, X } from 'lucide-react'
import { Component, lazy, type ReactNode, Suspense, useEffect, useRef, useState } from 'react'
import { api } from './api'
import { onUnauthorised } from './api/http'
import { ApiError } from './api/types'
import { useMe, useQueueFeed } from './state/data'
import { useApply } from './state/colours'
import { useFinished } from './state/finished'
import { draft } from './state/draft'
import { getLoc, go, link, setParams, useLoc } from './state/router'
import { fail, ui } from './state/store'
import { Btn, Busy, covered, cx, Empty, Kbd, Pop, Toasts } from './ui/base'
import { LostRun } from './ui/Blank'
import { Help, Palette, share, toggleTheme } from './ui/Palette'
import { Brand, PlacesDialog, SetupScreen } from './ui/Places'
import { QueueChip, QueueDrawer } from './ui/Queue'
import { TokensDialog } from './ui/Tokens'
import { Slots, useSides } from './ui/Slots'
import { SourceDialog } from './ui/SourcePicker'
import { VIEWS } from './ui/views'
import { explain, WikiReader } from './ui/Wiki'
import './ui/top.css'

/** The code of a view did not arrive: the server is away, or it has a newer version of the app whose files have other names. */
class Missing extends Error {}
const page = (f: () => Promise<{ default: () => ReactNode }>) => lazy(() => f().catch(() => { throw new Missing('The server does not answer.') }))
const PAGES: Record<string, React.LazyExoticComponent<() => ReactNode>> = {
  map: page(() => import('./views/MapView')), build: page(() => import('./views/BuildView')), runs: page(() => import('./views/RunsView')), charts: page(() => import('./views/ChartsView')),
  tables: page(() => import('./views/TablesView')), compare: page(() => import('./views/CompareView')), history: page(() => import('./views/HistoryView')), output: page(() => import('./views/OutputView')), code: page(() => import('./views/CodeView')),
}
const ColoursDialog = lazy(() => import('./ui/Colours').then(m => ({ default: m.ColoursDialog })))
/** The browser remembers a failed download for as long as the page lives, so the page has to be loaded again. Its address holds everything. It does that by itself as soon as the server answers, but never twice in a row. */
function Reload() {
  const [no, setNo] = useState(false), load = () => { sessionStorage.setItem('simmeiou-reload', String(Date.now())); location.reload() }
  useEffect(() => { const look = () => { if (Date.now() - Number(sessionStorage.getItem('simmeiou-reload') ?? 0) > 20_000) api.status().then(load, () => {}) }, t = setInterval(look, 3000); look(); return () => clearInterval(t) }, [])
  return <main className="center"><Empty title="The server does not answer" icon={<CloudOff size={22} />}><p>{no ? 'Still no answer. ' : ''}This page opens by itself as soon as it does. Nothing is lost.</p><Btn onClick={() => void api.status().then(load, () => setNo(true))}>Try now</Btn></Empty></main>
}

class Guard extends Component<{ children: ReactNode; id: string }, { e: Error | null }> {
  state = { e: null as Error | null }
  static getDerivedStateFromError(e: Error) { return { e } }
  componentDidUpdate(p: { id: string }) { if (p.id !== this.props.id && this.state.e) this.setState({ e: null }) }
  render() { return this.state.e instanceof Missing ? <Reload /> : this.state.e ? <main className="center"><Empty title="This view has stopped"><p>{this.state.e.message}</p><Btn onClick={() => this.setState({ e: null })}>Try again</Btn></Empty></main> : this.props.children }
}

function Login() {
  const c = useQueryClient(), [name, setName] = useState(''), [code, setCode] = useState(''), [err, setErr] = useState<ApiError | null>(null), [wait, setWait] = useState(false), [taken, setTaken] = useState('')
  // a name is enough where the door is open; a name that belongs to somebody needs the code of that person
  const door = useQuery({ queryKey: ['door'], queryFn: () => api.door(), staleTime: Infinity }), open = !!door.data?.open, ask = !open || (!!taken && taken === name.trim().toLowerCase())
  const enter = () => { setWait(true); setErr(null); api.login(name.trim(), ask ? code.trim() : '').then(m => { c.setQueryData(['me'], m); void c.invalidateQueries() }, (e: ApiError) => { if (open && e.status === 409) setTaken(name.trim().toLowerCase()); setErr(e) }).finally(() => setWait(false)) }
  if (door.isLoading) return <main className="login"><Busy>Looking around</Busy></main>
  return (
    <main className="login">
      <form onSubmit={e => { e.preventDefault(); enter() }}>
        <h1><Brand /></h1><p>The MEIOU and Taxes start simulation, outside the game.</p>
        <label>{open ? 'Your name or nickname' : 'Your name'}<input type="text" value={name} autoFocus required maxLength={40} autoComplete="username" onChange={e => { setName(e.target.value); setErr(null) }} /></label>
        {!ask && <p className="hintline">The others see it beside your runs. This browser remembers you.</p>}
        {ask && <label>Personal code<input type="password" value={code} required={!open} autoComplete="current-password" onChange={e => setCode(e.target.value)} /></label>}
        {err && <div className="note bad" role="alert"><div><b>{err.message}</b>{open && err.status === 409 ? <p>Take another one. If it is yours and you have a personal code, enter it here.</p> : err.hint ? <p>{err.hint}</p> : !open && <p>Both have to be exactly as you got them from the person who runs this SimMEIOU.</p>}</div></div>}
        <Btn kind="primary" type="submit" disabled={wait}>{wait ? 'Checking' : 'Enter'}</Btn>
      </form>
    </main>
  )
}

function useKeysEverywhere() {
  const s = useSides()
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); return ui.set(u => ({ panel: u.panel === 'palette' ? 'none' : 'palette' })) }
      const t = e.target as HTMLElement
      if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || ui.get().panel !== 'none' || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable || covered()) return
      const n = +e.key
      if (n >= 1 && n <= VIEWS.length) return go(VIEWS[n - 1].id)
      const act: Record<string, () => void> = {
        '?': () => ui.set({ panel: 'help' }), q: () => ui.set({ panel: 'queue' }), t: toggleTheme, l: () => void share(), x: () => { if (s.b) setParams({ a: s.b, b: s.a }, true) },
        '/': () => { e.preventDefault(); document.querySelector<HTMLInputElement>('main [data-search], main .search input, main .keyin input')?.focus() },
      }
      act[e.key]?.()
    }
    addEventListener('keydown', f)
    return () => removeEventListener('keydown', f)
  }, [s.a, s.b])
}

/** Everything about the app itself that is not needed every minute. */
function More({ items }: { items: { label: string; key?: string; icon: ReactNode; run: () => void }[] }) {
  const [open, setOpen] = useState(false), ref = useRef<HTMLButtonElement>(null)
  return <><Btn ref={ref} kind="ghost" className="more" aria-label="Menu" aria-haspopup="dialog" aria-expanded={open} title="Link, settings, colours" icon={<Ellipsis size={16} />} onClick={() => setOpen(o => !o)} />{open && <Pop anchor={ref} align="end" onClose={() => setOpen(false)} width={270} className="menu">{items.map((x, i) => <button type="button" key={x.label} data-first={i === 0 || undefined} onClick={() => { setOpen(false); x.run() }}>{x.icon}<span>{x.label}</span>{x.key && <Kbd>{x.key}</Kbd>}</button>)}</Pop>}</>
}

function Shell() {
  const { view } = useLoc(), lost = useSides().lostA, panel = ui.use(s => s.panel), theme = ui.use(s => s.theme), met = ui.use(s => s.met), me = useMe().data!, c = useQueryClient(), tokens = useQuery({ queryKey: ['tokens'], queryFn: () => api.tokens(), staleTime: 300_000, enabled: me.features.tokens !== false }).data, fake = useQuery({ queryKey: ['status'], queryFn: () => api.status(), staleTime: 300_000 }).data?.mock, id = PAGES[view] ? view : 'map', Page = PAGES[id]
  useQueueFeed(); useFinished(); useKeysEverywhere()
  useEffect(() => { document.title = `${VIEWS.find(v => v.id === id)?.label} · SimMEIOU 2000` }, [id])
  const tools = [
    { label: 'Copy a link to this view', key: 'L', icon: <Link size={16} />, run: () => void share() },
    ...(me.features.local_sources ? [{ label: 'Folders and settings', key: '', icon: <Settings2 size={16} />, run: () => ui.set({ panel: 'places' }) }] : []),
    ...(tokens ? [{ label: 'API tokens for scripts and agents', key: '', icon: <KeyRound size={16} />, run: () => ui.set({ panel: 'tokens' }) }] : []),
    { label: 'Colours and colour blindness', key: '', icon: <SwatchBook size={16} />, run: () => ui.set({ panel: 'colours' }) },
    { label: theme === 'dark' ? 'Light colours' : 'Dark colours', key: 'T', icon: theme === 'dark' ? <Sun size={16} /> : <MoonStar size={16} />, run: toggleTheme },
    ...(!me.local ? [{ label: `Log out ${me.name}`, key: '', icon: <LogOut size={16} />, run: () => { void api.logout().then(() => c.resetQueries({ queryKey: ['me'] }), fail) } }] : []),
  ]
  return (
    <>
      <button type="button" className="skip btn" onClick={() => { const m = document.querySelector('main'); if (m) { m.tabIndex = -1; m.focus() } }}>Skip to the page</button>
      <header className="top">
        <a className="home" href={link('map')} aria-label="SimMEIOU 2000, map"><Brand /></a>
        <nav aria-label="Views">{VIEWS.map((v, i) => <a key={v.id} href={link(v.id)} aria-current={v.id === id ? 'page' : undefined} title={`${v.label} (${i + 1})`} onClick={e => { if (e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); go(v.id) }}><v.icon size={16} aria-hidden /><span>{v.label}</span></a>)}</nav>
        <Slots />
        {fake && <span className="fake" title="The simulation engine is not installed or this is the demo. Every result is made up."><FlaskConicalOff size={14} aria-hidden /><span>Made up<em> numbers</em></span></span>}
        <QueueChip />
        <div className="tools">
          <button type="button" className="find" onClick={() => ui.set({ panel: 'palette' })} aria-label="Find anything"><Search size={15} aria-hidden /><Kbd>Ctrl K</Kbd></button>
          <More items={tools} />
          <Btn kind="ghost" aria-label="Help" title="Help, keys and formulas (?)" icon={<CircleHelp size={16} />} onClick={() => ui.set({ panel: 'help' })} />
        </div>
      </header>
      {!met && <p className="hello"><span><b>This is the world of 1356 as MEIOU calculates it before a campaign starts.</b><i> Look at it on the map, change a number in Build and compare, or ask in Code what a value means.</i></span><Btn small onClick={() => explain('Home')}>What is this?</Btn><Btn small kind="ghost" aria-label="Do not show this again" title="Do not show this again" icon={<X size={14} />} onClick={() => ui.set({ met: true })} /></p>}
      <Guard id={id + getLoc().arg}><Suspense fallback={<main className="center"><Busy>Loading</Busy></main>}>{lost && id !== 'build' && id !== 'runs' && id !== 'code' ? <LostRun /> : <Page />}</Suspense></Guard>
      {panel === 'palette' && <Palette />}{panel === 'help' && <Help />}{panel === 'queue' && <QueueDrawer />}{panel === 'tokens' && <TokensDialog />}{panel === 'colours' && <Suspense><ColoursDialog /></Suspense>}{panel === 'wiki' && <WikiReader />}{panel === 'source' && <SourceDialog ask={ui.get().ask} onPick={s => { draft.set({ ref: s.id, base_run: undefined }); go('build') }} onClose={() => { if (ui.get().panel === 'source') ui.set({ panel: 'none' }) }} />}{panel === 'places' && me.features.local_sources && <PlacesDialog />}
    </>
  )
}

export function App() {
  const theme = ui.use(s => s.theme), me = useMe(), c = useQueryClient(), [ready, setReady] = useState(false), skip = ui.use(s => s.noGit)
  const setup = useQuery({ queryKey: ['setup'], queryFn: () => api.setup(), enabled: !!me.data?.local, staleTime: Infinity })
  useEffect(() => { document.documentElement.dataset.theme = theme; document.querySelector('meta[name=theme-color]')?.setAttribute('content', theme === 'dark' ? '#101a1e' : '#f7f9f9') }, [theme])
  useApply()
  useEffect(() => { onUnauthorised.fn = () => c.setQueryData(['me'], null) }, [c])
  // once it is open the first page stays until somebody presses Start, also when the last thing it needs was just found
  const asked = useRef(false)
  if (setup.data && !setup.data.done && !(setup.data.eu4?.ok && skip)) asked.current = true
  const out = me.data === null || (me.error instanceof ApiError && me.error.status === 401)
  let body: ReactNode
  if (out) body = <Login />
  else if (me.error) body = <main className="center"><Empty title="No connection"><p>{me.error.message}</p><Btn onClick={() => void me.refetch()}>Try again</Btn></Empty></main>
  else if (!me.data || (me.data.local && setup.isLoading)) body = <main className="center"><Busy>Connecting</Busy></main>
  else if (me.data.local && asked.current && !ready) body = <SetupScreen onDone={() => { setReady(true); ui.set({ noGit: true }); if (!getLoc().params.a) go('build') }} />
  else body = <Shell />
  return <div className={cx('app')}>{body}<Toasts /></div>
}
