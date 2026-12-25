import { ArrowLeftRight, BookOpenText, ChartLine, FlaskConical, Flag, FunctionSquare, GitPullRequest, Hourglass, KeyRound, Link, ListTree, Map as MapIcon, MapPin, MoonStar, Play, Settings2, Table2, Waves } from 'lucide-react'
import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import type { Me, Run } from '../api/types'
import { PRESETS } from '../lib/keys'
import { best, rankOf } from '../lib/search'
import { client, SCOPES, useAllKeys, useKnobs, useMe, useRun, useRuns } from '../state/data'
import { useRunWorld } from '../state/saves'
import { useHistoryPlaces } from '../state/history'
import { getLoc, go, setParams, shareUrl } from '../state/router'
import { toast, ui } from '../state/store'
import { PAGE_NAMES, PAGE_OF } from '../lib/wiki'
import { Btn, copy, Kbd, Modal } from './base'
import { rankKeys } from './KeyInput'
import { defaultRun, useSides } from './Slots'
import { isLink } from './SourcePicker'
import { explain } from './Wiki'
import { VIEWS } from './views'

interface Item { id: string; label: string; hint?: string; kind: string; icon: ReactNode; run: () => void }
export const flyTo = (kind: string, id: string | number) => { const p = { sel: kind === 'province' ? String(id) : null, fly: `${kind}:${id}` }; if (getLoc().view === 'map') setParams(p); else go('map', '', p) }
export const toggleTheme = () => ui.set(s => ({ theme: s.theme === 'dark' ? 'light' : 'dark' }))
/** Copies the address of this view, with the runs in it, and says who can open it. */
export const share = async () => {
  const me = client.getQueryData<Me>(['me']), runs = client.getQueryData<Run[]>(['runs']) ?? [], p = getLoc().params, a = p.a ?? defaultRun(runs)?.id, own = runs.find(r => (r.id === a || r.id === p.b) && (r.visibility === 'local' || r.visibility === 'private'))
  const open = me?.local && me.public_address && !/\/\/localhost/.test(me.public_address) ? me.public_address : ''
  await copy(shareUrl({ a, b: p.b }, own ? '' : open))
  if (own) toast(`Link copied, but others cannot open it: “${own.name}” is ${own.visibility === 'local' ? 'only on this machine until you publish it' : 'only for you'}.`)
  else if (me?.local && !open) toast('Link copied. It works on this computer only: no address for others is set up.')
  else toast('Link copied. It opens exactly this view.', 'ok')
}

export function Palette() {
  const close = () => ui.set({ panel: 'none' }), [q, setQ] = useState(''), [at, setAt] = useState(0), list = useRef<HTMLDivElement>(null)
  const sides = useSides(), runs = useRuns().data, first = useRun(sides.a), a = first ?? defaultRun(runs), local = useMe().data?.features.local_sources, known = useHistoryPlaces(a?.ref ?? ''), world = useRunWorld(a).data, keys = useAllKeys(a?.ref ?? ''), knobs = useKnobs(a?.ref ?? '').data
  const fixed = useMemo<Item[]>(() => [
    ...VIEWS.map((v, i) => ({ id: `v${v.id}`, label: v.label, hint: String(i + 1), kind: 'Go to', icon: <v.icon size={15} />, run: () => go(v.id) })),
    { id: 'new', label: 'Build a new run', kind: 'Action', icon: <FlaskConical size={15} />, run: () => go('build') }, { id: 'queue', label: 'Open the queue', hint: 'Q', kind: 'Action', icon: <Hourglass size={15} />, run: () => ui.set({ panel: 'queue' }) },
    { id: 'link', label: 'Copy a link to this view', hint: 'L', kind: 'Action', icon: <Link size={15} />, run: () => void share() }, { id: 'swap', label: 'Swap run A and run B', hint: 'X', kind: 'Action', icon: <ArrowLeftRight size={15} />, run: () => sides.b && setParams({ a: sides.b, b: sides.a }, true) },
    { id: 'source', label: 'Choose a source: branch, pull request, commit', kind: 'Action', icon: <GitPullRequest size={15} />, run: () => ui.set({ panel: 'source', ask: '' }) },
    ...(local ? [{ id: 'places', label: 'Folders and settings of this machine', kind: 'Action', icon: <Settings2 size={15} />, run: () => ui.set({ panel: 'places' }) }] : []),
    { id: 'tokens', label: 'API tokens for scripts and agents', kind: 'Action', icon: <KeyRound size={15} />, run: () => ui.set({ panel: 'tokens' }) },
    { id: 'theme', label: 'Switch between dark and light', hint: 'T', kind: 'Action', icon: <MoonStar size={15} />, run: toggleTheme },
  ], [sides.a, sides.b, local])
  const items = useMemo<Item[]>(() => {
    const s = q.trim().toLowerCase(), hit = (t: string) => rankOf(s, [t]) < 9, show = (v: string) => go('map', '', { v })
    const preset = PRESETS.filter(p => hit(p.label)).slice(0, s ? 5 : 6).map(p => ({ id: `p${p.id}`, label: p.label, hint: p.expr, kind: 'Map value', icon: <MapIcon size={15} />, run: () => show(p.expr) }))
    if (!s) return [...fixed, ...preset]
    if (isLink(q)) return [{ id: 'link', label: `Look up ${q.trim().replace(/^https?:\/\/(www\.)?github\.com\/[^/]+\/[^/]+\//, '')}`, hint: 'to simulate it, or to compare it with what was before', kind: 'Source', icon: <GitPullRequest size={15} />, run: () => ui.set({ panel: 'source', ask: q.trim() }) }]
    // the names of the game and the ones people know: Moskva and Moscow
    const also = new Map<number, string[]>()
    for (const p of known) if (p.kind === 'place') for (const i of p.provinces) also.set(i, [...(also.get(i) ?? []), p.label.replace(/ \(.*\)$/, ''), ...(p.names ?? [])])
    const names = (p: { id: number; name: string; capital?: string }) => [p.name, String(p.id), ...(p.capital ? [p.capital] : []), ...(also.get(p.id) ?? [])]
    const place = (sea: boolean) => best(world?.provinces.filter(p => p.x != null && (p.sea || !!p.lake) === sea) ?? [], names, s, sea ? 2 : 7).map(({ x: p, r }) => { const other = names(p).find(n => n !== p.name && n !== String(p.id) && rankOf(s, [n]) < rankOf(s, [p.name])); return { r: sea ? 8 : r, id: `i${p.id}`, label: other ? `${p.name} (${other})` : p.name, hint: [world!.label('region', p.region), p.id].filter(Boolean).join(' · '), kind: sea ? 'Sea' : 'Province', icon: sea ? <Waves size={15} /> : <MapPin size={15} />, run: () => flyTo('province', p.id) } })
    const places = [
      ...best(world?.countries.filter(c => c.provinces !== 0 && c.label) ?? [], c => [c.name, c.tag], s, 5).map(({ x: c, r }) => ({ r, id: `c${c.tag}`, label: c.name, hint: c.tag, kind: 'Country', icon: <Flag size={15} />, run: () => flyTo('country', c.tag) })),
      ...(['superregion', 'region', 'area'] as const).flatMap(k => best(Object.entries(world?.groups[k] ?? {}).filter(([, g]) => !g.sea && g.label), ([, g]) => [g.name], s, 3).map(({ x: [id, g], r }) => ({ r: r + (k === 'area' ? 0.2 : k === 'region' ? 0.1 : 0), id: `g${id}`, label: g.name, kind: SCOPES.find(x => x.id === k)!.one, icon: <ListTree size={15} />, run: () => flyTo(k, id) }))),
      ...place(false), ...place(true),
    ].sort((x, y) => x.r - y.r)
    return [
      ...places.filter(p => p.r < 1), ...fixed.filter(x => hit(x.label)), ...preset, ...places.filter(p => p.r >= 1).slice(0, 14),
      ...rankKeys(keys, s, 9).map(k => ({ id: `k${k.key}`, label: k.key, hint: k.description ?? k.group, kind: 'Key', icon: <FunctionSquare size={15} />, run: () => show(k.key) })),
      ...best(knobs?.knobs ?? [], k => [k.label], s, 5).map(({ x: k }) => ({ id: `n${k.id}`, label: k.label, kind: 'Knob', icon: <FlaskConical size={15} />, run: () => go('build', '', { kq: k.label }) })),
      ...best(runs ?? [], r => [r.name, r.id], s, 5).map(({ x: r }) => ({ id: `r${r.id}`, label: r.name, hint: 'open as run A', kind: 'Run', icon: <Play size={15} />, run: () => setParams({ a: r.id }, true) })),
      ...best(PAGE_NAMES.map(p => ({ p, t: p.replace(/-/g, ' ') })), x => [x.t], s, 3).map(({ x }) => ({ id: `w${x.p}`, label: x.t, kind: 'Explained', icon: <BookOpenText size={15} />, run: () => explain(x.p) })),
      ...(rankKeys(keys, s, 1).length ? [{ id: 'table', label: `Table of ${rankKeys(keys, s, 1)[0].key}`, kind: 'Action', icon: <Table2 size={15} />, run: () => go('tables', '', { cols: rankKeys(keys, s, 1)[0].key }) }, { id: 'chart', label: `Chart of ${rankKeys(keys, s, 1)[0].key}`, kind: 'Action', icon: <ChartLine size={15} />, run: () => go('charts', 'own', { cx: rankKeys(keys, s, 1)[0].key }) }] : []),
    ]
  }, [q, fixed, world, keys, knobs, runs, known])
  useEffect(() => setAt(0), [q])
  useEffect(() => { list.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' }) }, [at])
  const run = (i?: Item) => { if (!i) return; close(); i.run() }
  return (
    <Modal label="Command palette" className="palette" onClose={close}>
      <input type="text" data-first autoFocus value={q} placeholder="Place, key, knob, run, command or a GitHub link" aria-label="Command palette" spellCheck={false} autoComplete="off" onChange={e => setQ(e.target.value)}
        onKeyDown={e => { if (e.key === 'ArrowDown') { e.preventDefault(); setAt(i => Math.min(items.length - 1, i + 1)) } else if (e.key === 'ArrowUp') { e.preventDefault(); setAt(i => Math.max(0, i - 1)) } else if (e.key === 'Enter') { e.preventDefault(); run(items[at]) } }} />
      <div role="listbox" ref={list}>
        {items.map((x, i) => <button type="button" role="option" aria-selected={i === at} key={x.id} onPointerMove={() => setAt(i)} onClick={() => run(x)}>{x.icon}<b>{x.label}</b>{x.hint && <span>{x.hint}</span>}<small>{x.kind}</small></button>)}
        {!items.length && <p>Nothing found for “{q}”.</p>}
      </div>
    </Modal>
  )
}

const KEYS: [string, [string, string][]][] = [
  ['Everywhere', [['Ctrl K', 'Find anything'], ['1 – 8', 'Change the view'], ['/', 'Search in this view'], ['Q', 'Queue'], ['X', 'Swap run A and B'], ['L', 'Copy a link to this view'], ['T', 'Dark or light'], ['Esc', 'Close, or clear the selection']]],
  ['Map', [['Space', 'Play the iterations'], ['← →', 'One recorded iteration back or on'], ['Home End', 'First or last iteration'], ['+ −', 'Zoom'], ['0', 'Whole world'], ['M', 'Next comparison mode'], ['P', 'Hide or show the panel'], ['F', 'Fly to the selection'], ['Ctrl click', 'Add to the selection'], ['Shift drag', 'Select a box']]],
  ['Build', [['Ctrl Enter', 'Queue this run, from anywhere in Build'], ['← →', 'Slider or number: one step, ten with Shift'], ['Enter', 'Take the number and leave the field'], ['Double click', 'Slider back to the default']]],
]
const LANG: [string, string][] = [
  ['Class_Total * 1000 / km2', 'Keys, province fields and + - * / ^'], ['100 * Class_Urban / sum(Class_Urban)', 'sum, mean, median, rank, share … over all rows'], ['share(Class_Total, region)', '… or within a group'],
  ['B.TN_ProvPrc1 / A.TN_ProvPrc1', 'A run by name'], ['{Global Food Price}', 'A world value of MEIOU\'s own log (charts over the world only)'], ['Class_Total / Class_Total@0', 'An iteration by number, @first or @last'], ['superregion = "France" and Land_Soil > 80', 'Conditions for filters, ~ means contains'], ['owner in (FRA, ENG)', 'Several values'],
]
export function Help() {
  const here = VIEWS.find(v => v.id === getLoc().view)
  return (
    <Modal label="Help" className="help" onClose={() => ui.set({ panel: 'none' })}>
      <header><h2>Help</h2></header>
      <p className="row wikilinks">{([[`This page: ${here?.label ?? 'Map'}`, PAGE_OF[here?.id ?? 'map']], ['First steps', 'Getting-started'], ['Words', 'Glossary'], ['Clear, weak, noise', 'Dice-and-noise'], ['Something is wrong', 'Troubleshooting'], ['All pages', 'Home']] as const).map(([label, page]) => <Btn small key={page} onClick={() => explain(page)}>{label}</Btn>)}</p>
      <div className="cols">{KEYS.map(([t, l]) => <section key={t}><h3>{t}</h3><dl>{l.map(([k, d]) => <div key={k}><dt>{k.split(' ').map((x, i) => (x === '–' ? ' – ' : <Kbd key={i}>{x}</Kbd>))}</dt><dd>{d}</dd></div>)}</dl></section>)}</div>
      <h3>Formulas</h3>
      <dl className="lang">{LANG.map(([k, d]) => <div key={k}><dt><code>{k}</code></dt><dd>{d}</dd></div>)}</dl>
      <p className="hintline">An unofficial fan tool, not affiliated with Paradox Interactive. <a href="./licenses.txt" target="_blank" rel="noreferrer">Libraries and fonts</a></p>
    </Modal>
  )
}
