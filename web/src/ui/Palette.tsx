import { ArrowLeftRight, BookOpenText, Braces, ChartLine, FlaskConical, Flag, FunctionSquare, GitPullRequest, Hourglass, KeyRound, Link, ListTree, Map as MapIcon, MapPin, MoonStar, Play, Settings2, SwatchBook, Table2, Waves } from 'lucide-react'
import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import type { KeyInfo, Me, Run } from '../api/types'
import { type Code, KINDS, selOf } from '../lib/code'
import { find, NO_FILTER, sift, sortRows } from '../lib/codesearch'
import { PRESETS, VALUES } from '../lib/keys'
import { best, rankOf } from '../lib/search'
import { client, SCOPES, useAllKeys, useKnobs, useMe, useRun, useRuns } from '../state/data'
import { useRunWorld } from '../state/saves'
import { useHistoryPlaces } from '../state/history'
import { lookForLink } from '../state/looks'
import { getLoc, go, setParams, shareUrl } from '../state/router'
import { toast, ui } from '../state/store'
import { PAGE_NAMES, PAGE_OF } from '../lib/wiki'
import { Btn, copy, cx, Kbd, Modal } from './base'
import { rankKeys } from './KeyInput'
import { openKey } from './KeyNote'
import { indexOf } from '../views/code/state'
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
  await copy(shareUrl({ a, b: p.b, ...lookForLink() }, own ? '' : open))
  if (own) toast(`Link copied, but others cannot open it: “${own.name}” is ${own.visibility === 'local' ? 'only on this machine until you publish it' : 'only for you'}.`)
  else if (me?.local && !open) toast('Link copied. It works on this computer only: no address for others is set up.')
  else toast('Link copied. It opens exactly this view.', 'ok')
}

/** What people ask when they look for a page of the explanations. */
const ASKED: Record<string, string[]> = { Home: ['What is this?', 'What is SimMEIOU', 'About', 'Help', 'All explanations'], 'Getting-started': ['First steps', 'Start here', 'How do I begin'], 'Dice-and-noise': ['Clear, weak, noise', 'Luck', 'Seeds'], Troubleshooting: ['Something is wrong', 'Error'], Glossary: ['Words', 'What does a word mean'], 'How-exact-is-it': ['Can I trust this'], Colours: ['Colour blindness', 'Palettes'] }
const explained = (s: string): Item[] => best(PAGE_NAMES.map(p => ({ p, t: ASKED[p]?.[0] ?? p.replace(/-/g, ' '), names: [p.replace(/-/g, ' '), ...(ASKED[p] ?? [])] })), x => x.names, s, 3).map(({ x }) => ({ id: `w${x.p}`, label: x.t, hint: x.t === x.names[0] ? undefined : x.p === 'Home' ? 'and all other explanations' : x.names[0], kind: 'Explained', icon: <BookOpenText size={15} />, run: () => explain(x.p) }))
/** Keys in the order of the page Code when the code has been read, else by their words. Helpers and what nobody uses come last. */
function keysFor(code: Code | undefined, keys: KeyInfo[], s: string, n: number): KeyInfo[] {
  const ix = code && indexOf(code), h = ix && find(ix, s)
  if (!ix || !h?.n || h.instead.length) return rankKeys(keys, s, n)
  const of = new Map(keys.map(k => [k.key, k])), l = sortRows(ix, sift(ix, h, NO_FILTER).rows, h, []).map(i => ix.rows[i]).filter(r => r.t === 'key' && of.has(r.name)).slice(0, 80), dull = (r: (typeof l)[number]) => Number(r.role === 'scratch' || r.role === 'unused' || !r.used)
  return l.sort((a, b) => dull(a) - dull(b)).slice(0, n).map(r => of.get(r.name)!)
}
/** Functions, classes and keys of the page Code. Functions are only known when the code of a version has been read. parts: classes and parts of the mod, which say more than a single key. */
function inCode(code: Code | undefined, s: string, keys: KeyInfo[]): { parts: Item[]; rest: Item[] } {
  const at = (see: string) => go('code', '', { see, tab: null }), key = rankKeys(keys, s, 1)[0], rest: Item = { id: 'incode', label: `Search the code for “${s}”`, hint: 'keys, functions, events, files', kind: 'Code', icon: <Braces size={15} />, run: () => go('code', '', { xq: s, tab: null, see: null }) }
  const about: Item[] = key ? [{ id: 'keycode', label: `What is “${key.label ?? key.key}”`, hint: 'what it means, who writes and reads it', kind: 'Code', icon: <Braces size={15} />, run: () => openKey(key.key) }] : []
  if (!code) return { parts: [], rest: [...about, rest] }
  const ix = indexOf(code), h = find(ix, s)
  if (!h?.n || h.instead.length) return { parts: [], rest: [...about, rest] }
  const rows = sortRows(ix, sift(ix, h, NO_FILTER).rows, h, []).slice(0, 60).map(i => ix.rows[i]), take = (l: typeof rows, n: number) => l.slice(0, n).map(r => ({ id: `code${r.kind}${r.name}`, label: r.label || r.name, hint: [r.label && r.t === 'fn' && r.name, r.text].filter(Boolean).join(': '), kind: KINDS[r.kind] ?? (r.kind === 'class' ? 'Class' : r.kind === 'system' ? 'Part of the mod' : r.kind.replace(/_/g, ' ')), icon: <Braces size={15} />, run: () => at(selOf(r.x)) }))
  return { parts: take(rows.filter(r => r.t === 'class' || r.t === 'system'), 3), rest: [...take(rows.filter(r => r.t === 'fn'), 6), ...about, rest] }
}

export function Palette() {
  const close = () => ui.set({ panel: 'none' }), [q, setQ] = useState(''), [at, setAt] = useState(0), list = useRef<HTMLDivElement>(null)
  const sides = useSides(), runs = useRuns().data, first = useRun(sides.a), a = first ?? defaultRun(runs), local = useMe().data?.features.local_sources, known = useHistoryPlaces(a?.ref ?? ''), world = useRunWorld(a).data, keys = useAllKeys(a?.ref ?? ''), knobs = useKnobs(a?.ref ?? '').data
  const code = client.getQueryData<Code>(['code', a?.ref ?? '']) ?? client.getQueriesData<Code>({ queryKey: ['code'] }).map(x => x[1]).find(Boolean)
  const fixed = useMemo<Item[]>(() => [
    ...VIEWS.map((v, i) => ({ id: `v${v.id}`, label: v.label, hint: String(i + 1), kind: 'Go to', icon: <v.icon size={15} />, run: () => go(v.id) })),
    { id: 'new', label: 'Build a new run', kind: 'Action', icon: <FlaskConical size={15} />, run: () => go('build') }, { id: 'queue', label: 'Open the queue', hint: 'Q', kind: 'Action', icon: <Hourglass size={15} />, run: () => ui.set({ panel: 'queue' }) },
    { id: 'link', label: 'Copy a link to this view', hint: 'L', kind: 'Action', icon: <Link size={15} />, run: () => void share() }, { id: 'swap', label: 'Swap run A and run B', hint: 'X', kind: 'Action', icon: <ArrowLeftRight size={15} />, run: () => sides.b && setParams({ a: sides.b, b: sides.a }, true) },
    { id: 'source', label: 'Choose a source: branch, pull request, commit', kind: 'Action', icon: <GitPullRequest size={15} />, run: () => ui.set({ panel: 'source', ask: '' }) },
    ...(local ? [{ id: 'places', label: 'Folders and settings of this machine', kind: 'Action', icon: <Settings2 size={15} />, run: () => ui.set({ panel: 'places' }) }] : []),
    { id: 'tokens', label: 'API tokens for scripts and agents', kind: 'Action', icon: <KeyRound size={15} />, run: () => ui.set({ panel: 'tokens' }) },
    { id: 'colours', label: 'Colours and colour blindness', kind: 'Action', icon: <SwatchBook size={15} />, run: () => ui.set({ panel: 'colours' }) },
    { id: 'theme', label: 'Switch between dark and light', hint: 'T', kind: 'Action', icon: <MoonStar size={15} />, run: toggleTheme },
  ], [sides.a, sides.b, local])
  const items = useMemo<Item[]>(() => {
    const s = q.trim().toLowerCase(), hit = (t: string) => rankOf(s, [t]) < 9, show = (v: string) => go('map', '', { v })
    const preset = (s ? VALUES : PRESETS).filter(p => hit(p.label)).slice(0, s ? 5 : 6).map(p => ({ id: `p${p.id}`, label: p.label, hint: s ? p.expr : undefined, kind: 'Map value', icon: <MapIcon size={15} />, run: () => show(p.expr) }))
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
    ].sort((x, y) => x.r - y.r), told = inCode(code, s, keys)
    return [
      ...places.filter(p => p.r < 1), ...fixed.filter(x => hit(x.label)), ...explained(s), ...preset, ...places.filter(p => p.r >= 1).slice(0, 14),
      ...told.parts, ...keysFor(code, keys, s, 9).map(k => ({ id: `k${k.key}`, label: k.label ?? k.key, hint: k.label ? `${k.key}: ${k.description ?? ''}` : k.description ?? k.group, kind: 'Key', icon: <FunctionSquare size={15} />, run: () => show(k.key) })),
      ...told.rest,
      ...best(knobs?.knobs ?? [], k => [k.label], s, 5).map(({ x: k }) => ({ id: `n${k.id}`, label: k.label, kind: 'Knob', icon: <FlaskConical size={15} />, run: () => go('build', '', { kq: k.label }) })),
      ...best(runs ?? [], r => [r.name, r.id], s, 5).map(({ x: r }) => ({ id: `r${r.id}`, label: r.name, hint: 'open as run A', kind: 'Run', icon: <Play size={15} />, run: () => setParams({ a: r.id }, true) })),
      ...(rankKeys(keys, s, 1).length ? [{ id: 'table', label: `Table of ${rankKeys(keys, s, 1)[0].key}`, kind: 'Action', icon: <Table2 size={15} />, run: () => go('tables', '', { cols: rankKeys(keys, s, 1)[0].key }) }, { id: 'chart', label: `Chart of ${rankKeys(keys, s, 1)[0].key}`, kind: 'Action', icon: <ChartLine size={15} />, run: () => go('charts', 'own', { cx: rankKeys(keys, s, 1)[0].key }) }] : []),
    ]
  }, [q, fixed, world, keys, knobs, runs, known, code])
  useEffect(() => setAt(0), [q])
  useEffect(() => { list.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' }) }, [at])
  const run = (i?: Item) => { if (!i) return; close(); i.run() }
  return (
    <Modal bare label="Command palette" className="palette" onClose={close}>
      <input type="text" data-first autoFocus value={q} placeholder="Place, key, function, knob, run, command or a GitHub link" aria-label="Command palette" spellCheck={false} autoComplete="off" onChange={e => setQ(e.target.value)}
        onKeyDown={e => { if (e.key === 'ArrowDown') { e.preventDefault(); setAt(i => Math.min(items.length - 1, i + 1)) } else if (e.key === 'ArrowUp') { e.preventDefault(); setAt(i => Math.max(0, i - 1)) } else if (e.key === 'Enter') { e.preventDefault(); run(items[at]) } }} />
      <div role="listbox" ref={list}>
        {items.map((x, i) => <button type="button" role="option" aria-selected={i === at} key={x.id} onPointerMove={() => setAt(i)} onClick={() => run(x)}>{x.icon}<b>{x.label}</b>{x.hint && (x.hint.length === 1 ? <Kbd>{x.hint}</Kbd> : <span>{x.hint}</span>)}<small className={cx(items[i - 1]?.kind === x.kind && 'same')}>{x.kind}</small></button>)}
        {!items.length && <p>Nothing found for “{q}”.</p>}
      </div>
    </Modal>
  )
}

const KEYS: [string, [string, string][]][] = [
  ['Everywhere', [['Ctrl K', 'Find anything'], ['1 – 9', 'Change the view'], ['/', 'Search in this view'], ['Q', 'Queue'], ['X', 'Swap run A and B'], ['L', 'Copy a link to this view'], ['T', 'Dark or light'], ['Esc', 'Close, or clear the selection']]],
  ['Map', [['Space', 'Play the iterations'], ['← →', 'One recorded iteration back or on'], ['Home End', 'First or last iteration'], ['+ −', 'Zoom'], ['0', 'Whole world'], ['M', 'Next comparison mode'], ['P', 'Hide or show the panel'], ['F', 'Fly to the selection'], ['Ctrl click', 'Add to the selection'], ['Shift drag', 'Select a box']]],
  ['Code', [['↓', 'From the search into the results'], ['↑ ↓ Enter', 'Through the results, open one'], ['Esc', 'Close what is open at the side'], ['Shift click', 'Sort by one more column']]],
  ['Build', [['Ctrl Enter', 'Queue this run, from anywhere in Build'], ['← →', 'Slider or number: one step, ten with Shift'], ['Enter', 'Take the number and leave the field'], ['Double click', 'Slider back to the default']]],
]
const LANG: [string, string][] = [
  ['Class_Total * 1000 / km2', 'Keys, province fields and + - * / ^'], ['100 * Class_Urban / sum(Class_Urban)', 'sum, mean, median, rank, share … over all rows'], ['share(Class_Total, region)', '… or within a group'],
  ['B.TN_ProvPrc1 / A.TN_ProvPrc1', 'A run by name'], ['{Global Food Price}', 'A world value of MEIOU\'s own log (charts over the world only)'], ['Class_Total / Class_Total@0', 'An iteration by number, @first or @last'], ['superregion = "France" and Land_Soil > 80', 'Conditions for filters, ~ means contains'], ['owner in (FRA, ENG)', 'Several values'],
]
const KeyList = ({ of: [t, l] }: { of: (typeof KEYS)[number] }) => <section><h3>{t}</h3><dl>{l.map(([k, d]) => <div key={k}><dt>{k.split(' ').map((x, i) => (x === '–' ? ' – ' : <Kbd key={i}>{x}</Kbd>))}</dt><dd>{d}</dd></div>)}</dl></section>
/** The keys of this page first, those of the other pages behind a click. */
export function Help() {
  const here = VIEWS.find(v => v.id === getLoc().view) ?? VIEWS[0], now = KEYS.filter(([t], i) => !i || t === here.label), rest = KEYS.filter(k => !now.includes(k))
  return (
    <Modal label="Help" className="help" onClose={() => ui.set({ panel: 'none' })}>
      <header><h2>Help</h2></header>
      <p className="row wikilinks">{([['What is this?', 'Home'], [`This page: ${here.label}`, PAGE_OF[here.id]], ['First steps', 'Getting-started'], ['Words', 'Glossary'], ['Clear, weak, noise', 'Dice-and-noise'], ['Something is wrong', 'Troubleshooting']] as const).map(([label, page]) => <Btn small key={page} onClick={() => explain(page)}>{label}</Btn>)}</p>
      <div className="cols">{now.map(k => <KeyList key={k[0]} of={k} />)}</div>
      <details><summary>Keys on {rest.map(k => k[0]).join(', ').replace(/, (?=\w+$)/, ' and ')}</summary><div className="cols">{rest.map(k => <KeyList key={k[0]} of={k} />)}</div></details>
      <h3>Formulas</h3>
      <dl className="lang">{LANG.map(([k, d]) => <div key={k}><dt><code>{k}</code></dt><dd>{d}</dd></div>)}</dl>
      <p className="hintline">An unofficial fan tool, not affiliated with Paradox Interactive. <a href="./licenses.txt" target="_blank" rel="noreferrer">Libraries and fonts</a></p>
    </Modal>
  )
}
