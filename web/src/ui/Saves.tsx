import { Check, FileUp, Gamepad2, History, LoaderCircle } from 'lucide-react'
import { useRef, useState } from 'react'
import type { Run, SaveFile } from '../api/types'
import { ago } from '../lib/format'
import { dateWords } from '../lib/politics'
import { useMe } from '../state/data'
import { getLoc, go, setParams } from '../state/router'
import { openSave, useSaves } from '../state/saves'
import { fail } from '../state/store'
import { Btn, Busy, cx, Pop, SearchBox } from './base'

const what = (s: { country?: string; date?: string }) => `${s.country || 'Unknown'}, ${s.date ? dateWords(s.date) : 'no date'}`
/** The saved games of this machine: the newest autosave with one click, any file, and the list. Every installed game has its own tab, the one of Windows is the first. */
export function SaveMenu({ onPick, value }: { onPick: (r: Run) => void; value: string }) {
  const { data, error } = useSaves(), [q, setQ] = useState(''), [tab, setTab] = useState(''), [wait, setWait] = useState<{ id: string; say: string } | null>(null), file = useRef<HTMLInputElement>(null)
  const open = (id: string, w: Parameters<typeof openSave>[0]) => { if (wait) return; setWait({ id, say: 'Looking at the save' }); openSave(w, say => setWait({ id, say })).then(onPick, fail).finally(() => setWait(null)) }
  const installs = data?.installs ?? [], many = installs.length > 1, at = installs.some(i => i.name === tab) ? tab : installs[0]?.name
  const every = data?.items ?? [], items = every.filter(s => s.install === at), auto = items.find(s => s.auto && s.meiou), w = q.toLowerCase().split(/\s+/).filter(Boolean), hit = (t: string) => w.every(x => t.toLowerCase().includes(x))
  const list = items.filter(s => hit(`${s.name} ${s.folder} ${what(s)}`)), listed = new Set(every.map(s => s.run)), others = data?.open.filter(r => !listed.has(r.id) && hit(`${r.name} ${r.save?.file}`)) ?? []
  const row = (key: string, title: string, small: string, on: boolean, act: () => void, off?: string) => (
    <button type="button" key={key} disabled={!!wait || !!off} title={off} className={cx(on && 'on')} onClick={act}><span className="n">{wait?.id === key ? <LoaderCircle size={14} className="spin" /> : on ? <Check size={14} /> : null}</span><span className="t"><b>{title}</b><small>{off ?? small}</small></span></button>)
  const line = (s: SaveFile) => row(s.path, s.folder ? `${s.folder}/${s.name}` : s.name, `${what(s)} · ${ago(s.time)}`, !!s.run && s.run === value, () => open(s.path, { path: s.path }), s.error ?? (s.meiou ? undefined : `${what(s)} · not a game with MEIOU`))
  return (
    <div className="runmenu saves">
      {many && <div className="tabs" role="tablist" aria-label="Installed games">{installs.map(i => <button type="button" role="tab" key={i.name} title={i.path} disabled={!!wait} aria-selected={i.name === at} onClick={() => setTab(i.name)}>{i.name}<i>{every.filter(s => s.install === i.name).length}</i></button>)}</div>}
      <Btn kind="primary" data-first disabled={!auto || !!wait} icon={wait?.id === 'auto' ? <LoaderCircle size={15} className="spin" /> : <History size={15} />} title="The last autosave of a game with MEIOU" onClick={() => open('auto', { path: auto!.path })}>Newest autosave</Btn>
      <p className="hintline">{!data ? (error ? error.message : 'Looking for saved games') : auto ? `${what(auto)}, saved ${ago(auto.time)}` : 'There is no autosave of a game with MEIOU here.'}</p>
      <div className="row"><SearchBox value={q} onChange={setQ} placeholder="Find a save" /><Btn disabled={!!wait} icon={wait?.id === 'file' ? <LoaderCircle size={15} className="spin" /> : <FileUp size={15} />} title="Any .eu4 file of a game with MEIOU" onClick={() => file.current?.click()}>Choose a file</Btn></div>
      <input ref={file} type="file" accept=".eu4" hidden aria-label="A saved game" onChange={e => { const f = e.target.files?.[0]; e.target.value = ''; if (f) open('file', f) }} />
      {wait && <Busy>{wait.say}</Busy>}
      <div>
        {list.map(line)}
        {others.length > 0 && <h4>Opened from a file</h4>}{others.map(r => row(r.id, r.save!.file.replace(/\.eu4$/i, ''), r.name, r.id === value, () => onPick(r)))}
        {data && !list.length && !others.length && <p>{items.length ? 'No save matches.' : many ? 'This version of the game has no saves yet.' : 'No saved games were found. Choose a file instead.'}</p>}
      </div>
    </div>
  )
}
/** The way to the saves from everywhere. A save becomes run A, on a page that can show one. */
export function SaveButton({ value }: { value: string }) {
  const here = useMe().data?.features.saves, [open, setOpen] = useState(false), ref = useRef<HTMLButtonElement>(null)
  if (!here) return null
  const pick = (r: Run) => { setOpen(false); const p = { a: r.id, b: null, it: null, y: null, dom: null, br: null }; if (/^(map|tables|)$/.test(getLoc().view)) setParams(p, true); else go('map', '', p) }
  return <>
    <Btn ref={ref} kind="ghost" className="savegame" icon={<Gamepad2 size={16} />} title="Look into a saved game of EU4" aria-label="Open a saved game" aria-expanded={open} onClick={() => setOpen(o => !o)}>Open save</Btn>
    {open && <Pop anchor={ref} onClose={() => setOpen(false)} width={400}><SaveMenu value={value} onPick={pick} /></Pop>}
  </>
}
