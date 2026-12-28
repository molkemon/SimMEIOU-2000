import { GitBranch, RotateCcw, X } from 'lucide-react'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { oneOf } from '../lib/url'
import { useCode, useRunState } from '../state/data'
import { setParams, useLoc, useParam, useText } from '../state/router'
import { Btn, Busy, covered, Empty, Kbd, SearchBox } from '../ui/base'
import { HelpLink } from '../ui/HelpLink'
import { shortRef, SourceDialog, sourceTitle } from '../ui/SourcePicker'
import { usePrOf, useSourceNow } from './code/extras/data'
import { Cards } from './code/Cards'
import type { TabProps } from './code/chips'
import Detail from './code/Detail'
import SearchTab from './code/SearchTab'
import { Tabs } from './code/ui'
import { ask, HOME, panel, results, useSearch, waited } from './code/state'
import './code/view.css'

const TABS: { id: Tab; label: string; hint: string; of: React.ComponentType<TabProps> }[] = [
  { id: 'search', label: 'Search', hint: 'Keys, functions, classes and files, searched and sorted', of: SearchTab }, { id: 'year', label: 'Year', hint: 'What happens when in a game year', of: lazy(() => import('./code/YearTab')) },
  { id: 'changes', label: 'Changes', hint: 'What one version does differently from another', of: lazy(() => import('./code/ChangesTab')) }, { id: 'classes', label: 'Classes', hint: 'What the mod is made of, and which keys belong together', of: lazy(() => import('./code/ClassesTab')) },
  { id: 'map', label: 'Connections', hint: 'How everything hangs together', of: lazy(() => import('./code/MapTab')) },
  { id: 'doctor', label: 'Doctor', hint: 'What is probably a mistake in the script', of: lazy(() => import('./code/DoctorTab')) }, { id: 'build', label: 'How it is built', hint: 'The scripts that write parts of the code', of: lazy(() => import('./code/BuildTab')) },
]
type Tab = 'search' | 'classes' | 'map' | 'year' | 'changes' | 'doctor' | 'build'
/** The part of the wiki page that explains a tab. */
const HELP: Partial<Record<Tab, string>> = { classes: 'classes', map: 'connections', year: 'year', changes: 'changes', doctor: 'doctor', build: 'how-it-is-built' }
const tabC = oneOf<Tab>('search', 'classes', 'map', 'year', 'changes', 'doctor', 'build')

function Head({ gitRef, tab }: { gitRef: string; tab: Tab }) {
  const { q } = useSearch(), [pick, setPick] = useState(false), src = useSourceNow(gitRef), pr = usePrOf(src), input = useRef<HTMLInputElement>(null), name = pr ? `#${pr.n} ${pr.title}` : src ? sourceTitle(src) : gitRef ? shortRef(gitRef) : 'Choose a version'
  return (
    <header className="cv-head">
      <button type="button" className="cv-ver" title={`The code of ${name}${src?.subject ? `\n${src.subject}` : ''}\nClick to look at another version`} onClick={() => setPick(true)}><GitBranch size={15} aria-hidden /><span>{gitRef ? <>Code of <b>{name}</b></> : name}</span></button>
      <SearchBox inputRef={input} data-search="" value={q} placeholder="Search keys, functions, classes, files" onChange={v => (tab === 'search' ? ask({ q: v || null }) : ask({ q: v || null }, true))}
        onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); if (tab === 'search') results.open(); else setParams({ tab: null }, true) } else if (e.key === 'ArrowDown') { e.preventDefault(); results.focus() } else if (e.key === 'Escape') { e.stopPropagation(); input.current?.blur() } }} />
      {!q && <span className="cv-slash" aria-hidden><Kbd>/</Kbd></span>}
      <Tabs label="Parts of this page" value={tab} onChange={t => setParams({ tab: t === 'search' ? null : t }, true)} options={TABS.map(t => ({ id: t.id, label: t.label, title: t.hint, ...(t.id === 'classes' && { before: 'For modders' }) }))} />
      <HelpLink page="The-code-page" at={HELP[tab]} what={tab === 'search' ? 'the Code page' : TABS.find(t => t.id === tab)!.label} />
      {pick && <SourceDialog title="Which version of the code" value={gitRef} onPick={s => setParams({ cref: s.id === HOME ? null : s.id }, true)} onClose={() => setPick(false)} />}
    </header>
  )
}

/** Reading a version takes a while the first time: says how long it has been. */
function Reading({ name, more }: { name: string; /** Another version is read after this one. */ more: boolean }) {
  const [s, setS] = useState(0)
  useEffect(() => { const t = setInterval(() => setS(x => x + 1), 1000), from = Date.now(); return () => { clearInterval(t); if (Date.now() - from > 3000) waited.at = Date.now() } }, [])
  return <div className="center"><Empty title={`${more ? 'Step 1 of 2: reading' : 'Reading'} the code of ${name}`}>{more ? 'Two versions that nobody has opened yet take up to a minute' : 'A version that nobody has opened yet takes up to half a minute'}, later it opens at once.<p className="cv-wait"><Busy>{s > 1 ? `${s} seconds so far` : 'Every file of the mod is being read'}</Busy></p></Empty></div>
}

export default function CodeView() {
  // somebody who comes from a run sees the code that run was made with
  const [cref] = useText('cref'), { a = '' } = useLoc().params, run = useRunState(a), ref = cref || (a && !run.lost ? run.run?.ref ?? '' : HOME), [sel] = useText('see'), [place] = useText('sel'), [tab] = useParam<Tab>('tab', tabC, 'search'), [wide] = useText('xw')
  const { data: code, error, refetch, isFetching } = useCode(ref), Show = TABS.find(t => t.id === tab)!.of
  // a place chosen on the map is the one whose numbers stand in the formulas. It stays chosen there
  useEffect(() => { if (/^\d+$|^country:\w{3}$/.test(place)) panel.set({ place: place.replace('country:', '') }) }, [place])
  useEffect(() => {
    const f = (e: KeyboardEvent) => { if (e.key === 'Escape' && !e.defaultPrevented && !covered() && sel) { e.preventDefault(); setParams(wide ? { xw: null } : { see: null }, true) } }
    addEventListener('keydown', f)
    return () => removeEventListener('keydown', f)
  }, [sel, wide])
  return (
    <main className="codeview">
      <h1 className="unseen">The code of MEIOU and Taxes</h1>
      <Head gitRef={ref} tab={tab} />
      {code ? (
        <div className="cv-body">
          <section className="cv-main"><Suspense fallback={<div className="center"><Busy>Loading</Busy></div>}><Show code={code} sel={sel} gitRef={ref} /></Suspense></section>
          {sel.includes(':') && <Detail code={code} sel={sel} gitRef={ref} />}
          <Cards code={code} />
        </div>
      ) : error && !isFetching ? <div className="center"><Empty title="This version could not be read"><p>{error.message}</p><p className="row cv-wait"><Btn icon={<RotateCcw size={15} />} onClick={() => void refetch()}>Try again</Btn>{ref !== HOME && <Btn icon={<X size={15} />} onClick={() => setParams({ cref: HOME }, true)}>Back to v3.0-dev</Btn>}</p></Empty></div>
        : <Reading name={ref ? shortRef(ref) : 'this run'} more={tab === 'changes'} />}
    </main>
  )
}
