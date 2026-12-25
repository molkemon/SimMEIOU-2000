import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleCheck, CircleHelp, FileArchive, FileDiff, FlaskConical, HardDriveDownload, RotateCcw, TriangleAlert, X } from 'lucide-react'
import { Fragment, useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import type { ChangedFile, Changes, Conflict, ConflictKind, Run, RunSpec, Saved, SavePreview, StartState, Wanted } from '../api/types'
import { parseDiff } from '../lib/diff'
import { ago, lit } from '../lib/format'
import { useMe } from '../state/data'
import { go } from '../state/router'
import { draft } from '../state/draft'
import { fail, FOLDER_SAVED, toast } from '../state/store'
import { Badge, Btn, Busy, cx, download, Empty, Modal, Tick } from './base'
import { HelpLink } from './HelpLink'
import { queueRun } from './Queue'

/** A run, or the run that is being built. */
export type What = { run: Run } | { draft: RunSpec }
/** What the person changed. The fixes of SimMEIOU are not that: every run has them unless they are switched off. */
export const ownChanges = (r: RunSpec) => r.overrides.length > 0 || !!r.climate
export const hasChanges = (r: RunSpec) => ownChanges(r) || (r.patches?.length ?? 0) > 0
/** Fixes are written only when somebody says so: nobody shall commit a change that he never made. Without own changes they are all there is to look at. */
const start = (w: What): Partial<Wanted> => (ownChanges('run' in w ? w.run : w.draft) ? { patches: [] } : {})
const wanted = (w: What): Wanted => ('run' in w ? { run: w.run.id } : { draft: w.draft })
/** Only own work on a folder or branch of this machine is saved into src. Everything from GitHub is a download, for the owner too. The server decides the same again. */
export const isLocalRef = (ref: string) => /^(folder|local):/.test(ref)
export function useSavable(what: { run: Run } | { ref: string } | null) {
  const here = useMe().data?.features.save === true
  return here && !!what && ('run' in what ? what.run.savable === true : isLocalRef(what.ref))
}
const count = (n: number, word: string) => `${n.toLocaleString('en-US')} ${word}${n === 1 ? '' : 's'}`

/** Own local work goes back into its MEIOU folder, everything else is shown and downloaded. `of` says which of the two. */
export function SaveButton({ of, what, small, label, kind, disabled }: { of: { run: Run } | { ref: string }; what: () => What; small?: boolean; label?: (here: boolean) => string; kind?: 'plain' | 'primary' | 'ghost'; disabled?: boolean }) {
  const here = useSavable(of), [open, setOpen] = useState<What | null>(null)
  return <>
    <Btn small={small} kind={kind} disabled={disabled} icon={here ? <HardDriveDownload size={small ? 14 : 15} /> : <FileDiff size={small ? 14 : 15} />} title={here ? 'Writes the changed numbers into the MEIOU folder they came from. You see every line before.' : 'The changed numbers in the script files, as a patch or as files'} onClick={() => setOpen(what())}>{label?.(here) ?? (here ? 'Save to src' : 'Download changes')}</Btn>
    {open && (here ? <SaveDialog what={open} onClose={() => setOpen(null)} /> : <ChangesDialog what={open} onClose={() => setOpen(null)} />)}
  </>
}

/** Patch and files, for those who cannot or do not want to save into a folder. */
function Downloads({ w, disabled }: { w: Wanted; disabled?: boolean }) {
  const [busy, setBusy] = useState(''), name = `simmeiou-${w.run ?? 'changes'}`
  const get = (as: 'patch' | 'files') => { setBusy(as); api.changesFile(w, as).then(b => { const f = as === 'patch' ? `${name}.patch` : `${name}-files.zip`; download(f, b); toast(`${f} saved`, 'ok') }, fail).finally(() => setBusy('')) }
  return <>
    <Btn disabled={disabled || !!busy} icon={<FileDiff size={15} />} title="For git apply" onClick={() => get('patch')}>Download patch</Btn>
    <Btn disabled={disabled || !!busy} icon={<FileArchive size={15} />} title="The changed script files as a zip" onClick={() => get('files')}>Download changed files</Btn>
  </>
}

/** Hundreds of numbers may stand in one line: what is the same between two changes is cut. */
const brief = (p: string, first: boolean, last: boolean, all: number) => (all < 200 || p.length < 90 ? p : `${first ? p.slice(0, 24) : p.slice(0, 20)} … ${last ? '' : p.slice(-44)}`)

function Diff({ text }: { text: string }) {
  const lines = useMemo(() => parseDiff(text), [text])
  return (
    <div className="code udiff"><pre>{lines.map((l, i) => l.kind === '@' ? (i > 0 && <div key={i} className="gap" />) : (
      <div key={i} className={cx(l.kind === '+' && 'add', l.kind === '-' && 'del')}><i>{l.kind === '-' ? '−' : l.line}</i><span>{l.parts ? l.parts.map((p, n) => (n % 2 ? <b key={n}>{p}</b> : <Fragment key={n}>{brief(p, n === 0, n === l.parts!.length - 1, l.text.length)}</Fragment>)) : l.text}{'\n'}</span></div>))}</pre></div>
  )
}

function FileRow({ f, open }: { f: ChangedFile; open: boolean }) {
  const [on, set] = useState(open), notes = f.literals.filter(l => l.note)
  return (
    <details className="sfile" open={on} onToggle={e => set(e.currentTarget.open)}>
      <summary><code>{f.path}</code>{f.generated && <Badge kind="warn" title={`Written by ${f.generated.by} from ${f.generated.source}`}>made by {f.generated.by}</Badge>}<small>{count(f.numbers, 'number')}{f.lines !== f.numbers && ` in ${count(f.lines, 'line')}`}</small></summary>
      {on && <>
        {f.summary && <table className="vals"><thead><tr><th>What moves</th><th>Numbers</th><th>Least</th><th>Mean</th><th>Most</th></tr></thead><tbody>{f.summary.map(s => <tr key={s.key}><th>{s.key}</th><td>{s.numbers.toLocaleString('en-US')}</td>{[s.lowest, s.mean, s.highest].map((v, i) => <td key={i}>{v > 0 && '+'}{lit(v)}</td>)}</tr>)}</tbody></table>}
        <Diff text={f.diff} />
        {f.cut && <p className="hintline">{f.cut}.</p>}
        {notes.slice(0, 8).map(l => <p key={`${l.line}:${l.col}`} className="hintline">Line {l.line}, {l.label}: {l.to} is {l.note}.</p>)}{notes.length > 8 && <p className="hintline">{notes.length - 8} more numbers were rounded.</p>}
      </>}
    </details>
  )
}

const TITLE: Record<ConflictKind, string> = { value: 'The folder has another value', moved: 'The place is not certain', missing: 'Not in this folder', constant_differs: 'Script and constants.txt disagree', constant_partial: 'Part of a constant', constant_values: 'One constant, several values', generated: 'Written by a script of MEIOU' }
/** What only a person can decide. The same answer can be given for all of a kind, except for places. */
function Conflicts({ list, choose }: { list: Conflict[]; choose: (id: string, option: string | null, kind?: ConflictKind) => void }) {
  const kinds = [...new Set(list.map(c => c.kind))]
  return <>{kinds.map(k => {
    const l = list.filter(c => c.kind === k), left = l.filter(c => !c.choice).length, all = l[0].options.filter(o => !/^(at|all):/.test(o.id) && l.every(c => c.options.some(x => x.id === o.id)))
    return (
      <section key={k} className={cx('ask', left > 0 && 'open')}>
        <h3>{left ? <CircleHelp size={15} aria-hidden /> : <CircleCheck size={15} aria-hidden />}{TITLE[k]}{l.length > 1 && <small>{left ? `${left} of ${l.length} open` : `${l.length} decided`}</small>}</h3>
        {l.length > 2 && all.length > 0 && <div className="row"><small>For all {l.length}:</small>{all.map(o => <Btn small key={o.id} onClick={() => choose(k, o.id, k)}>{{ ours: 'write mine', theirs: 'keep the folder’s', scaled: 'scale the folder’s', skip: 'leave them out', write: 'write them', both: 'write both places', all: 'write every place', script: 'only the script' }[o.id] ?? o.label}</Btn>)}</div>}
        {l.slice(0, 40).map(c => (
          <fieldset key={c.id}>
            <legend>{c.text}{c.stmt && <code>{c.file?.split('/').at(-1)}{c.line ? `:${c.line}` : ''} {c.stmt}</code>}</legend>
            {c.options.map(o => <label key={o.id} className="opt"><input type="radio" name={c.id} checked={c.choice === o.id} onChange={() => choose(c.id, o.id)} /><span>{o.label}</span></label>)}
          </fieldset>
        ))}
        {l.length > 40 && <p className="hintline">{l.length - 40} more of this kind. Decide them with the buttons above.</p>}
      </section>
    )
  })}</>
}

/** Fixes and climate of the run can be left out. */
function Parts({ p, set }: { p: Changes['parts']; set: (x: { patches?: string[]; climate?: boolean }) => void }) {
  if (!p.patches.length && !p.climate) return null
  const on = p.patches.filter(x => x.on).map(x => x.id)
  return <div className="f"><span>Beside your own numbers</span>{p.patches.map(x => <div key={x.id}><Tick checked={x.on} onChange={v => set({ patches: v ? [...on, x.id] : on.filter(i => i !== x.id) })}>Also the fix “{x.title}”</Tick>{!x.on && <small className="under">Not in MEIOU yet, but this run used it. Without it MEIOU gives slightly other results than the run.</small>}</div>)}{p.climate && <Tick checked={p.climate.on} onChange={v => set({ climate: v })}>Climate scenario: {p.climate.id}</Tick>}</div>
}

/** Files in which only a fix or a climate changes something come after the person's own numbers. */
const extra = (f: ChangedFile) => f.literals.length > 0 && f.literals.every(l => /^(patch|climate):/.test(l.by))
function Body({ d, asks }: { d: Changes; asks?: React.ReactNode }) {
  return <>
    {asks}
    {d.warnings.map(w => <p key={w} className="note warn"><TriangleAlert size={14} aria-hidden /><span>{w}</span></p>)}
    {d.files.length > 0 && <div className="sfiles">{[...d.files].sort((a, b) => Number(extra(a)) - Number(extra(b))).map((f, i) => <FileRow key={f.path} f={f} open={i === 0 && !f.summary} />)}</div>}
  </>
}
const Head = ({ title, sub, onClose }: { title: string; sub: string; onClose: () => void }) => <header><div><h2>{title} <HelpLink page="Export-and-Save-to-src" what="export and Save to src" /></h2><small>{sub}</small></div><Btn kind="ghost" aria-label="Close" icon={<X size={16} />} onClick={onClose} /></header>

export function ChangesDialog({ what, onClose }: { what: What; onClose: () => void }) {
  const [over, setOver] = useState<Partial<Wanted>>(() => start(what)), w = { ...wanted(what), ...over }, { data, error, isFetching } = useQuery({ queryKey: ['changes', w], queryFn: () => api.changes(w), placeholderData: keepPreviousData, retry: false })
  return (
    <Modal label="Changed numbers" className="save" onClose={onClose}>
      <Head title="Changed numbers in the script" sub={'run' in what ? what.run.name : what.draft.name} onClose={onClose} />
      <div className={cx('scroll', isFetching && data && 'dim')}>
        {error ? <Empty title="The changes could not be put together">{error.message}</Empty> : !data ? <Busy>Looking for the numbers in the script</Busy> : <>
          <Parts p={data.parts} set={x => setOver({ ...over, ...x })} />
          <Body d={data} asks={<Conflicts list={data.conflicts} choose={(id, o) => setOver({ ...over, choices: { ...over.choices, [id]: o! } })} />} />
          {!data.files.length && <Empty title="Nothing is changed">These numbers are the ones of the version itself.</Empty>}
        </>}
      </div>
      <footer><Downloads w={w} disabled={!data?.files.length} /><small>{data && `${count(data.numbers, 'number')} in ${count(data.files.length, 'file')}`}</small></footer>
    </Modal>
  )
}

function Done({ s, what, onUndo, onClose }: { s: Saved; what: What; onUndo: () => void; onClose: () => void }) {
  const [wait, setWait] = useState(false)
  const again = () => { setWait(true); queueRun(s.simulate).then(r => { onClose(); if ('run' in what) go('compare', '', { a: what.run.id, b: r.id }); else go('runs', r.id) }, e => { fail(e); setWait(false) }) }
  return <>
    <div className="scroll">
      <p className="saved"><CircleCheck size={20} aria-hidden /><span><b>{s.summary}</b><small>{s.folder.path}</small></span></p>
      {s.files.length > 0 && <table className="vals"><tbody>{s.files.map(f => <tr key={f.path}><th><code>{f.path}</code></th><td>{count(f.numbers, 'number')}</td></tr>)}</tbody></table>}
      {s.warnings.map(w => <p key={w} className="note warn"><TriangleAlert size={14} aria-hidden /><span>{w}</span></p>)}
      {s.next.length > 0 && <div><h3>What is left to do</h3><ol className="next">{s.next.map(x => <li key={x}>{x}</li>)}</ol></div>}
    </div>
    <footer><Btn kind="primary" disabled={wait} icon={<FlaskConical size={15} />} title="The same seeds and iterations, now with the numbers from the files. It should give exactly the same result." onClick={again}>Simulate this folder now</Btn>{s.id && <Btn icon={<RotateCcw size={15} />} onClick={onUndo}>Undo</Btn>}<Btn kind="ghost" onClick={onClose}>Close</Btn></footer>
  </>
}

/** Writes the start state of a run into the MEIOU folder the run came from. Only there: everybody else has the download. */
export function StartButton({ r, disabled }: { r: Run; disabled?: boolean }) {
  const here = useSavable({ run: r }), [open, setOpen] = useState(false)
  if (!here) return null
  return <>
    <Btn disabled={disabled} icon={<HardDriveDownload size={15} />} title="Replaces events/00-POP_Init-*.txt in the MEIOU folder of this run. It shows you where first, and can be undone." onClick={() => setOpen(true)}>Write into src</Btn>
    {open && <StartDialog r={r} onClose={() => setOpen(false)} />}
  </>
}
function StartDialog({ r, onClose }: { r: Run; onClose: () => void }) {
  const c = useQueryClient(), [wait, setWait] = useState(false), { data, error } = useQuery({ queryKey: ['start-state', r.id], queryFn: () => api.startState({ run: r.id }), retry: false, gcTime: 0, staleTime: 0, refetchOnWindowFocus: false }), [done, setDone] = useState<StartState | null>(null)
  const act = (p: Promise<unknown>) => { setWait(true); p.catch(fail).finally(() => { setWait(false); void c.invalidateQueries({ queryKey: ['sources'] }) }) }, f = data?.folder
  return (
    <Modal label="Write the start state into src" className="save" onClose={onClose}>
      <Head title="Write the start state into src" sub={r.name} onClose={onClose} />
      <div className="scroll">
        {error ? <Empty title="This cannot be written into src"><p>{error.message}</p></Empty> : !data ? <Busy>Looking at the folder</Busy> : done ? <>
          <p className="saved"><CircleCheck size={20} aria-hidden /><span><b>{done.summary}</b><small>{done.folder.path}</small></span></p>
          {!!done.next?.length && <div><h3>What is left to do</h3><ol className="next">{done.next.map(x => <li key={x}>{x}</li>)}</ol></div>}
        </> : <>
          <div className="f"><span>Into the folder of this run</span><b>{f!.label}{f!.branch && `, branch ${f!.branch}`}</b><small>{f!.path}{f!.dirty && ', with uncommitted changes'}</small></div>
          <p>These files are replaced. A backup is kept, so you can undo it, and nothing is committed.</p>
          <ul className="places">{data.files.map(x => <li key={x}><code>{x}</code></li>)}</ul>
          {data.warnings?.map(w => <p key={w} className="note warn"><TriangleAlert size={14} aria-hidden /><span>{w}</span></p>)}
        </>}
      </div>
      <footer>{done ? <>{done.id && <Btn icon={<RotateCcw size={15} />} disabled={wait} onClick={() => act(api.undoSave(done.id!).then(() => { toast('Taken back: the files are as they were', 'ok'); onClose() }))}>Undo</Btn>}<Btn kind="primary" onClick={onClose}>Close</Btn></>
        : <Btn kind="primary" data-first disabled={wait || !data?.files.length} icon={<HardDriveDownload size={15} />} onClick={() => act(api.startState({ token: data!.token! }).then(setDone))}>{wait ? 'Writing' : data ? `Write ${count(data.files.length, 'file')}` : 'Write'}</Btn>}</footer>
    </Modal>
  )
}

export function SaveDialog({ what, onClose }: { what: What; onClose: () => void }) {
  const c = useQueryClient(), before = useQuery({ queryKey: ['saves'], queryFn: () => api.saves(), staleTime: 0 }), [over, setOver] = useState<Partial<Wanted>>(() => start(what)), [done, setDone] = useState<Saved | null>(null), [wait, setWait] = useState(false), [bad, setBad] = useState('')
  const w = { ...wanted(what), ...over }, { data, error, isFetching, refetch } = useQuery<SavePreview>({ queryKey: ['save-preview', w], queryFn: () => api.savePreview(w), enabled: !done, placeholderData: keepPreviousData, retry: false, gcTime: 0, staleTime: 0, refetchOnWindowFocus: true })
  useEffect(() => { setBad('') }, [over])
  const undo = (id: string) => api.undoSave(id).then(() => { toast('Taken back: the files are as they were', 'ok'); setDone(null); void before.refetch(); void refetch(); void c.invalidateQueries({ queryKey: ['sources'] }) }, fail)
  const save = () => {
    if (!data) return
    setWait(true)
    api.save(data.token).then(s => { setDone(s); void c.invalidateQueries({ queryKey: ['sources'] }) }, e => { setBad((e as Error).message); void refetch() }).finally(() => setWait(false))
  }
  // what stands in the folder now is no change any more: a factor would be applied a second time
  const close = () => {
    if (done && 'draft' in what && what.draft.ref.startsWith('folder:')) {
      const old = draft.get().changes, left = { ...old }
      for (const o of what.draft.overrides) delete left[o.target]
      draft.set({ changes: left }); dispatchEvent(new Event(FOLDER_SAVED))
      toast('The saved numbers are part of the folder now, so they are gone from the list of changes', 'ok')
    }
    onClose()
  }
  const fresh = !!data && !isFetching, f = data?.folder, saves = before.data?.saves.filter(s => s.can_undo) ?? []
  return (
    <Modal label="Save to src" className="save" onClose={close}>
      <Head title="Save to src" sub={'run' in what ? what.run.name : what.draft.name} onClose={close} />
      {done ? <Done s={done} what={what} onUndo={() => void undo(done.id!)} onClose={close} /> : <>
        <div className={cx('scroll', isFetching && data && 'dim')}>
          <>
            {f && <div className="f"><span>Back into the folder of these numbers</span><b>{f.label}{f.branch && `, branch ${f.branch}`}</b><small>{f.path}{f.dirty && ', with uncommitted changes'}</small></div>}
            {bad && <p className="note bad" role="alert">{bad}</p>}
            {error ? <Empty title="This cannot be saved into src"><p>{error.message}</p></Empty> : !data ? <Busy>Looking for the numbers in the files</Busy> : <>
              <Parts p={data.parts} set={x => setOver({ ...over, ...x })} />
              <Body d={data} asks={<Conflicts list={data.conflicts} choose={(id, o, kind) => { const ch = { ...over.choices }; if (kind) for (const x of data.conflicts) if (x.kind === kind) delete ch[x.id]; ch[id] = o!; setOver({ ...over, choices: ch }) }} />} />
              {!data.files.length && !data.open && <Empty title={data.already ? 'Already there' : 'Nothing to save'}>{data.already ? 'The folder has these numbers.' : 'Nothing is left to write with these choices.'}</Empty>}
              {!data.open && data.files.length > 0 && data.differs.total > 0 && <details className="note"><summary>{count(data.differs.total, 'other file')} of this folder differ{data.differs.total === 1 && 's'} from the version of the run, so its result there can differ too</summary>{data.differs.files.join(', ')}{data.differs.total > data.differs.files.length && ' …'}</details>}
            </>}
            {saves.length > 0 && <details className="note"><summary>Saved before</summary><ul className="places">{saves.slice(0, 8).map(s => <li key={s.id}><span><b>{s.name || 'Numbers'}</b><small>{s.start ? 'Start state' : count(s.numbers, 'number')} in {count(s.files.length, 'file')}, {ago(s.created)}, {s.folder}</small></span><Btn small icon={<RotateCcw size={13} />} onClick={() => void undo(s.id)}>Undo</Btn></li>)}</ul></details>}
          </>
        </div>
        <footer><Btn kind="primary" data-first disabled={!fresh || wait || !!data.open || !data.files.length} icon={<HardDriveDownload size={15} />} onClick={save}>{wait ? 'Saving' : data?.open ? `${count(data.open, 'question')} open` : data?.files.length ? `Save ${count(data.numbers, 'number')} in ${count(data.files.length, 'file')}` : 'Save'}</Btn><Downloads w={{ ...wanted(what), ...(over.patches && { patches: over.patches }), ...(over.climate === false && { climate: false }) }} /><small>Never commits. Undo is possible.</small></footer>
      </>}
    </Modal>
  )
}
