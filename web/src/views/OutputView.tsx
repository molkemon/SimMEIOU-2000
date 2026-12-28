import { ChartLine, FileArchive, FileDiff, GitCompare, Map as MapIcon, Sheet, TriangleAlert } from 'lucide-react'
import { Fragment, useMemo, useState } from 'react'
import { api } from '../api'
import type { Check, Run, Scope } from '../api/types'
import { fmt } from '../lib/format'
import { SAVINGS } from '../lib/keys'
import { isEnsemble, useAllKeys, useKnobs, usePatches, useRun } from '../state/data'
import { go } from '../state/router'
import { fail, toast, ui } from '../state/store'
import { Badge, Btn, Busy, cx, download, Empty, Sel } from '../ui/base'
import { NoRun } from '../ui/Blank'
import { knownSince, longDay, markBeside, markOf, newlyWrong } from '../lib/checks'
import { Early, MARK, tally, Tally, useChecks } from '../ui/Checks'
import { HelpLink } from '../ui/HelpLink'
import { KeyInput } from '../ui/KeyInput'
import { hasChanges, ownChanges, SaveButton, StartButton, useSavable } from '../ui/Save'
import { useSides } from '../ui/Slots'
import { refName } from '../ui/SourcePicker'
import { useAgainst, VersionHead, VersionList, VersionPatch } from '../ui/Versions'
import { filesOf } from '../state/versions'
import { titleOf } from './MapView'
import './pages.css'

/** Ranges and values in one style of numbers. */
const show = (v: unknown): string => (typeof v === 'number' ? fmt(v, 4) : v == null ? '–' : Array.isArray(v) ? (v[0] == null ? `up to ${show(v[1])}` : v[1] == null ? `from ${show(v[0])}` : `${show(v[0])} to ${show(v[1])}`) : String(v))
/** Values of the log that a map can show too. */
const ON_MAP: Record<string, string> = { 'Global Food Price': 'TN_ProvPrc1', 'Total Wealth': `${SAVINGS} / Class_Total`, 'Food Production': 'TN_ProvSply1 / TN_ProvDmnd1', 'Fulfil SF Life': 'SF_FillLife', 'Fulfil RE Life': 'RE_FillLife', 'Fulfil NM Life': 'NM_FillLife', 'Class Pop Total': 'Class_Total' }
/** Commits named in an explanation lead to the comparison with what was before. */
const Said = ({ text }: { text: string }) => <>{text.split(/\b([0-9a-f]{9})\b/).map((x, i) => (i % 2 ? <button type="button" key={i} className="lnk" title="Look at this commit, or simulate it against the sim before" onClick={() => ui.set({ panel: 'source', ask: x })}>{x}</button> : x))}</>

/** From a check to its cause: where on the map, since when, and what moves it. */
function Causes({ c, r, b }: { c: Check; r: Run; b: string }) {
  const knobs = useKnobs(r.ref).data?.knobs, key = c.where?.key ?? c.log?.map(x => ON_MAP[x]).find(Boolean) ?? '', first = key.match(/[A-Z][A-Za-z]*_\w+/)?.[0] ?? ''
  const movers = useMemo(() => (first ? knobs?.filter(k => k.available !== false && k.affects.some(a => a === first || (a.includes('*') && new RegExp(`^${a.replace(/\*/g, '.*')}$`).test(first)))).sort((x, y) => (y.impact ?? 0) - (x.impact ?? 0)).slice(0, 4) : undefined) ?? [], [knobs, first])
  if (!key && !c.log) return null
  return (
    <p className="row causes">
      {key && <Btn small icon={<MapIcon size={14} />} onClick={() => go('map', '', { v: key, f: c.where?.filter ?? null, m: b ? 'diff' : null, g: null, dom: null, br: null, it: null })}>{c.where ? 'Where: these provinces' : 'Where'}</Btn>}
      {c.log && <Btn small icon={<ChartLine size={14} />} onClick={() => go('charts', 'own', { cx: c.log!.slice(0, 4).map(x => `{${x}}`).join(' ; '), cs: null, ci: null, ct: null })}>Since when: over time</Btn>}
      {movers.length > 0 && <span>Knobs that move it: {movers.map((k, i) => <Fragment key={k.id}>{i > 0 && ', '}<button type="button" className="lnk" onClick={() => go('build', '', { kq: k.label, bt: null, kg: null })}>{k.label}</button></Fragment>)}</span>}
    </p>
  )
}

function Checks({ a, b }: { a: Run; b?: Run }) {
  const { data, error } = useChecks(a), other = useChecks(b).data, [open, setOpen] = useState('')
  if (a.save) return <Empty title="No checks for a saved game">They look at how the start simulation settles, and a save is one moment of a campaign.</Empty>
  if (a.ingame) return <Empty title="No checks for a sim of the game">They need the log that MEIOU writes in every iteration, and the committed files hold only the end state. Compare it with a run of SimMEIOU instead.</Empty>
  if (a.state !== 'done') return <Empty title="This run is not finished">Its checks come with its last iteration.</Empty>
  if (error) return <Empty title="The checks could not be run">{error.message}</Empty>
  if (!data) return <Busy>Checking</Busy>
  const worst = (c: Check) => Math.min(MARK[markOf(c)].rank, ...(other?.filter(o => o.id === c.id).map(o => MARK[markOf(o)].rank) ?? []))
  if (!data.length) return <Empty title="No checks">There are none for this source.</Empty>
  const early = [a, b].find((r, i) => r && tally(i ? other : data, 'early') > 0), alike = a.iters === b?.iters, newly = other ? newlyWrong(other, data, alike) : []
  // what is wrong comes first, wherever it belongs
  const isNew = (c: Check) => newly.some(x => x.id === c.id), old = (c: Check) => { const o = other?.find(x => x.id === c.id), k = knownSince(c); return k && !isNew(c) && (!o || o.status !== 'bad' || markOf(o) === 'early' || knownSince(o)) ? k : (o && markOf(c) !== 'bad' && !isNew(c) && knownSince(o)) || null }
  const known = data.filter(old), look = data.filter(c => !known.includes(c) && (worst(c) <= 1 || isNew(c))), fine = data.filter(c => !look.includes(c) && !known.includes(c)), sections = [...(look.length ? [{ id: 'look', title: 'Look at these', l: look }] : []), ...(known.length ? [{ id: 'known', title: `Wrong in every sim since ${longDay(old(known[0])!.date)}`, l: known }] : []), ...[...new Set(fine.map(c => c.group ?? ''))].map(g => ({ id: g, title: g, l: fine.filter(c => (c.group ?? '') === g) }))]
  return (
    <>
      <p className="lead">{b && <i className="ka" />}<Tally l={data} />.</p>
      {b && other && <p className="lead"><i className="kb" /><Tally l={other} />.{newly.length > 0 ? <> Newly wrong against A: <b>{newly.map(c => c.label).join('; ')}</b>.</> : ' Nothing is newly wrong against A.'}</p>}
      {early && <Early r={early} />}
      <p className="hintline">Click a line to see why it matters. Only land of a country counts here, as in MEIOU’s own log.</p>
      <div className={cx('checkhead', b && 'two')}><span /><span>Run A</span>{b && <span>Run B</span>}<span>Expected</span></div>
      {sections.map(g => (
        <section key={g.id}>{g.title && <h3>{g.title}</h3>}{g.id === 'known' && <p className="hintline">This is how MEIOU itself is since then. Your changes did not cause it.</p>}
          <ul className="checks">{g.l.sort((x, y) => worst(x) - worst(y)).map(c => {
            const o = other?.find(x => x.id === c.id), m = markBeside(c, o, alike), n = o && markBeside(o, c, alike), text = [c.detail, c.why ?? 'No explanation yet.'].filter(Boolean).join('. ')
            return (
              <li key={c.id} className={cx(m, isNew(c) && 'newly', g.id === 'known' && 'known')}>
                <button type="button" className={cx(b && 'two')} aria-expanded={open === c.id} onClick={() => setOpen(open === c.id ? '' : c.id)}><b>{(g.id === 'look' || g.id === 'known') && c.group && <small>{c.group} · </small>}{c.label}{c.unit && c.unit !== 'x' && <small title={/¤/.test(c.unit) ? '¤ is the ducat of the simulation. “×100”: counted in hundreds, as in MEIOU’s own log' : undefined}> {c.unit.replace(/\bx(?=\d)/, '×')}</small>}{g.id === 'known' && open !== c.id && <small className="because">{c.why}</small>}</b><span className="v" title={MARK[m].word}>{m !== 'ok' && MARK[m].icon}{show(c.value)}</span>{b && <span className="v" title={n && MARK[n].word}>{o && <>{n !== 'ok' && MARK[n!].icon}{show(o.value)}</>}</span>}<small className="x">{c.expected != null && show(c.expected)}</small></button>
                {open === c.id && <div className="why"><p>{(m === 'early' || n === 'early') && <b>{MARK.early.word}. </b>}{isNew(c) && o?.early && <b>Early, but run A of the same length is inside the range. </b>}<Said text={text} /></p><Causes c={c} r={a} b={b?.id ?? ''} /></div>}
              </li>
            )
          })}</ul>
        </section>
      ))}
    </>
  )
}

/** The change of a whole version, for example of a pull request, as a patch against another one. */
function VersionExport({ r, b }: { r: Run; b?: Run }) {
  const v = useAgainst(r.ref, r), bases = b && b.sha !== r.sha ? [{ id: filesOf(b), label: `B, “${b.name}”` }, ...v.bases] : v.bases, [id, pick] = useState(''), base = bases.find(x => x.id === id) ?? bases[0]
  if (!base) return null
  return <section><h3><GitCompare size={16} />What this version changed</h3><p>The difference between {refName(r)} and another version of MEIOU, as a patch for <code>git apply</code>.</p><VersionHead id={filesOf(r)} bases={bases} base={base} pick={pick} /><VersionList key={base.id} id={filesOf(r)} against={base} /><div className="row"><VersionPatch id={filesOf(r)} against={base} name={`simmeiou-${r.id}-version.patch`} /></div></section>
}

export default function OutputView() {
  const { a, b } = useSides(), r = useRun(a), rb = useRun(b), patches = usePatches(r?.ref ?? '').data, checks = useChecks(r).data, here = useSavable(r ? { run: r } : null), list = useAllKeys(r?.ref ?? ''), plain = useMemo(() => list.filter(k => k.group !== 'Province fields'), [list]), [scope, setScope] = useState<Scope>('province'), [cols, setCols] = useState<string[]>(['Class_Total', 'Class_Wealth', 'TN_ProvPrc1']), [busy, setBusy] = useState('')
  if (!r) return a ? <main className="center"><Busy>Loading the run</Busy></main> : <NoRun>Checks and exports are for run A.</NoRun>
  const get = async (what: 'popinit' | 'csv', name: string, q?: Record<string, string>) => {
    setBusy(what)
    try {
      const x = await fetch(api.exportUrl(r.id, what, q), { credentials: 'same-origin' })
      if (!x.ok) { let m = `The export failed (${x.status})`; try { m = (await x.json()).error ?? m } catch { /* no JSON body */ } throw new Error(m) }
      download(name, await x.blob()); toast(`${name} saved`, 'ok')
    } catch (e) { fail(e) } finally { setBusy('') }
  }
  const fixes = (r.patches ?? patches?.filter(p => p.default).map(p => p.id) ?? []).map(id => patches?.find(p => p.id === id)?.title).filter(Boolean), own = ownChanges(r), base = `simmeiou-${r.id}`, done = r.state === 'done', many = isEnsemble(r), add = (v: string) => { if (!v) return; if (!plain.some(k => k.key === v)) toast('Only plain keys can be exported here. For formulas use “Save as CSV” in Tables.'); else if (!cols.includes(v)) setCols([...cols, v]) }
  return (
    <main className="output">
      <div className="scroll"><div className="row"><h2>Checks: {r.name}</h2><HelpLink page="Health-checks" what="health checks" /></div><Checks a={r} b={rb?.ingame ? undefined : rb} /></div>
      <div className="scroll">
        <div className="row"><h2>Export{rb && ` of run A, “${r.name}”`}</h2><HelpLink page="Export-and-Save-to-src" what="export and Save to src" /></div>
        <section>
          <h3><FileArchive size={16} />Sim files for the game</h3>
          <p>The files 00-POP_Init-0 to 2, ready for <code>src/events</code> of {refName(r)}. They hold the state of every province and country after the last iteration.</p>
          {r.save ? <p className="note">This is a saved game, not a start of a campaign.</p> : r.ingame && <p className="note">This sim was made in the game: its files are in its commit already, {refName(r)}.</p>}
          {!done && <p className="note warn"><TriangleAlert size={14} />Only a finished run can be exported.</p>}
          {many && <p className="note warn"><TriangleAlert size={14} />A median is no state of the world, so the files are those of the most typical seed of this ensemble.</p>}
          {done && !r.finalise && <p className="note warn"><TriangleAlert size={14} />This run was not finalised. The game expects the finalised state.</p>}
          {done && tally(checks, 'early') > 0 && <p className="note warn"><TriangleAlert size={14} />Only {r.iters} iterations: prices still move in it. Good for a test, not as a start of a campaign.</p>}
          {fixes.length > 0 && <p className="note"><TriangleAlert size={14} />The run used a fix that is not in MEIOU yet: {fixes.join(', ')}.</p>}
          {r.overrides.length > 0 && <p className="note"><TriangleAlert size={14} />The run changed {r.overrides.length} number{r.overrides.length > 1 ? 's' : ''}. Save them too (below), or the game goes on with other numbers than the sim.</p>}
          <div className="row"><Btn kind="primary" disabled={!done || !!busy || r.ingame} onClick={() => void get('popinit', `${base}-POP_Init.zip`)}>{busy === 'popinit' ? 'Preparing' : 'Download the zip'}</Btn>
          <StartButton r={r} disabled={!done || !!busy || r.ingame} /></div>
        </section>
        <section>
          <h3><FileDiff size={16} />Numbers you changed in SimMEIOU</h3>
          {!hasChanges(r) ? <p>This run changed no number, so there is nothing to save.</p> : <>
          <p>{here ? 'Writes them back into the MEIOU folder of this run, constants.txt included. You see every line before, and nothing is committed.' : 'The numbers of this run in the script files, constants.txt included: to look at, as a patch for '}{!here && <><code>git apply</code>, or as the changed files.</>}</p>
          <div className="row"><SaveButton of={{ run: r }} kind={here && own ? 'primary' : 'plain'} label={() => (own ? (here ? 'Save to src' : 'Look at the changes') : 'Nothing of your own, look at the fix')} what={() => ({ run: r })} /></div></>}
        </section>
        {done && <VersionExport key={r.id} r={r} b={rb} />}
        <section>
          <h3><Sheet size={16} />Values as CSV</h3>
          <div className="row"><Sel label="Rows" value={scope} onChange={setScope} options={[{ id: 'province', label: 'Provinces' }, { id: 'country', label: 'Countries' }, { id: 'region', label: 'Regions' }, { id: 'area', label: 'Areas' }, { id: 'trade_node', label: 'Trade nodes' }]} />{cols.map(c => <Badge key={c} title={c}>{plain.find(k => k.key === c)?.label ?? titleOf(c)}<button type="button" aria-label={`Remove ${c}`} onClick={() => setCols(cols.filter(x => x !== c))}>×</button></Badge>)}</div>
          <KeyInput label="Add a key" placeholder="Add a key" keys={plain} value="" onCommit={add} />
          <Btn disabled={!cols.length || !!busy || r.iter === 0} onClick={() => void get('csv', `${base}-${scope}.csv`, { scope, keys: cols.join(',') })}>Download the CSV</Btn>
        </section>
      </div>
    </main>
  )
}
