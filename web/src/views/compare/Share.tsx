import { dateWords } from '../../lib/politics'
import { ImageDown } from 'lucide-react'
import { useState } from 'react'
import { api } from '../../api'
import type { Run } from '../../api/types'
import { day, fmt, lit, short } from '../../lib/format'
import { parse } from '../../lib/expr'
import type { Geo } from '../../lib/geo'
import { SAVINGS } from '../../lib/keys'
import { change } from '../../lib/movers'
import { targetName } from '../../lib/number'
import { hash } from '../../lib/palettes'
import { type Choice, tones, USUAL } from '../../lib/scheme'
import { autoDomain, makeScale, sortedFinite } from '../../lib/scales'
import { CLASSES, flat, logName } from '../../lib/world'
import { still } from '../../map/MiniMap'
import { fillOf } from '../../map/values'
import { client, type Ctx, outcome, seedCount, type World } from '../../state/data'
import { colours, diffPalette } from '../../state/colours'
import { whenRead } from '../../state/ready'
import { fail, toast } from '../../state/store'
import { changesOf, filesOf, literalName, sameFiles } from '../../state/versions'
import { SIGNAL_WORD } from '../../lib/signal'
import { Btn, download } from '../../ui/base'
import { refName } from '../../ui/SourcePicker'
import type { Fact, Info, MapPart } from './infographic'
import type { WorldValues } from './World'

/** Counts up when the picture looks different: old ones in the store are not used any more. */
const LOOK = 1, STORE = 'simmeiou-infographic', MOST = 24
/** The colours of the picture as text: with others it is another picture. */
const paintOf = (c: Choice) => JSON.stringify([tones(c, true), c.diff, c.swap]), USUAL_PAINT = paintOf(USUAL)
const mine = new Map<string, Blob>()
/** Pictures that were made before, also in an earlier visit. */
async function kept(key: string): Promise<Blob | undefined> {
  const m = mine.get(key)
  if (m) return m
  try { const r = await (await caches.open(STORE)).match(key); return r && (await r.blob()) } catch { return }
}
async function keep(key: string, b: Blob) {
  mine.set(key, b)
  try { const c = await caches.open(STORE); await c.put(key, new Response(b)); const l = await c.keys(); for (const k of l.slice(0, Math.max(0, l.length - MOST))) await c.delete(k) } catch { /* no store here: it lives as long as the page */ }
}

async function values(expr: string, side: 'A' | 'B', c: Ctx): Promise<Float64Array | undefined> {
  const n = parse(expr)
  for (let i = 0; i < 600; i++) { const o = outcome(n, side, c); if (!o.loading) return o.values; await new Promise(f => setTimeout(f, 100)) }
}
/** The change in percent of every province on a map of the world. */
async function mapOf(expr: string, title: string, world: World, geo: Geo, refId: string, ctx: Ctx, w: number, h: number): Promise<MapPart | undefined> {
  const rows = world.rows('province'), c = { ...ctx, rows }, a = await values(expr, 'A', c), b = await values(expr, 'B', c)
  if (!a || !b) return
  const shown = Float64Array.from(a, (x, i) => 100 * change(x, b[i])), sorted = sortedFinite(shown), [lo, hi] = autoDomain(sorted, 'diverging'), p = { kind: 'diverging' as const, domain: [lo, hi] as [number, number], palName: '', stamp: '', scale: makeScale('diverging', lo, hi, sorted), pal: diffPalette(true) }
  const canvas = await still(geo, world, refId, true, n => fillOf({ rows, a, b, shown, loading: false }, shown, p, n, world, expr, true), w, h, { x: 2950, y: 930 })
  return { title, canvas, lo: `${fmt(lo, 2)} %`, hi: `+${fmt(hi, 2)} %` }
}
/** What makes the two runs different: numbers changed by hand first, then what the versions themselves changed. */
async function reasons(a: Run, b: Run): Promise<Info['changes']> {
  const rows: NonNullable<Info['changes']>['rows'] = [], more: string[] = [], most = 8
  const own = b.overrides.filter(o => !a.overrides.some(x => x.target === o.target && x.op === o.op && x.value === o.value)), id = filesOf(b), knobs = (await client.fetchQuery({ queryKey: ['knobs', b.ref], queryFn: () => whenRead(b.ref, () => api.knobs(b.ref)), staleTime: Infinity })).knobs
  if (own.length) {
    const nums = await api.literalsById(b.ref, own.map(o => o.target).filter(t => t.includes('#'))).catch(() => []), at = new Map(nums.map(l => [l.id, l]))
    for (const o of own) { const n = targetName(o.target, knobs, at); rows.push({ label: n.label, from: o.op === 'set' && n.was != null ? lit(n.was) : undefined, to: `${o.op === 'scale' ? '×' : ''}${lit(o.value)}` }) }
  }
  if (!sameFiles(a, b)) {
    const d = await client.fetchQuery({ queryKey: ['srcdiff', id, filesOf(a)], queryFn: () => whenRead(id, () => whenRead(filesOf(a), () => api.sourceDiff(id, filesOf(a)))), staleTime: Infinity }), c = changesOf(d, knobs)
    for (const m of c.knobs) rows.push({ label: m.knob.label, from: m.to != null ? lit(m.from!) : undefined, to: m.to != null ? lit(m.to) : m.factor != null ? `×${fmt(m.factor, 3)}` : `${m.count} number${m.count > 1 ? 's' : ''}` })
    for (const l of c.rest.slice(0, most)) rows.push({ label: `${literalName(l).name.replace(/ =$/, '')}${l.def ? `, ${l.def}` : ''}`, from: lit(l.from!), to: lit(l.to!) })
    const total = c.total
    if (total) more.push(`${total.toLocaleString('en-US')} number${total > 1 ? 's' : ''} in ${c.files.length} file${c.files.length > 1 ? 's' : ''}`)
    if (c.script) more.push('the script itself changed')
  }
  if ((a.climate ?? '') !== (b.climate ?? '')) more.push(`climate ${b.climate ?? 'as in MEIOU'}`)
  if (!rows.length && !more.length) return
  const say = more.join(', ')
  return { title: 'What was changed', rows: rows.slice(0, most), more: say && `${rows.length ? 'In all: ' : ''}${say}` }
}

interface Props { a: Run; b: Run; v: WorldValues; iter: number | null; world: World | undefined; geo: Geo | undefined; ctx: Ctx | null; refId: string }
async function build({ a, b, v, iter, world, geo, ctx, refId }: Props): Promise<Info> {
  const lines = new Map(v.sections.flatMap(s => flat(s.lines)).map(l => [l.id, l]))
  const fact = (id: string, label?: string): Fact | undefined => { const l = lines.get(id), x = v.of.get(id); return l && x && !x.error && Number.isFinite(x.a) && Number.isFinite(x.b) ? { label: label ?? l.label, unit: l.unit, a: x.a, b: x.b, p: x.p, s: x.s } : undefined }
  const some = (l: (Fact | undefined)[]) => l.filter(x => !!x), classes = (k: string) => some(CLASSES.map(([c]) => fact(`${k}.${c}`)))
  const EARN = ['Peasant', 'Nomad', 'Resident', 'Burgher', 'Noble', 'Clergy'].map(c => `${c} Income Total`), LOGS = [['Class Pop Total'], ['Total Wealth'], EARN, ['Global Food Price'], ['Global Fuel Price']], heads = [fact('pop'), fact('wealth', 'Savings'), fact('income', 'Income'), fact('price.1', 'Food price'), fact('price.5', 'Fuel price')]
  const ask = (r: Run) => api.series(r.id, 'world', [], LOGS.flat()).catch(() => undefined), [ca, cb, maps, changes] = await Promise.all([
    iter == null ? ask(a) : undefined, iter == null ? ask(b) : undefined,
    world && geo && ctx ? Promise.all([mapOf(`${SAVINGS} / Class_Total`, 'Savings per person: where they rise and fall', world, geo, refId, ctx, 2220, 684), mapOf('TN_ProvPrc1', 'Food price', world, geo, refId, ctx, 1090, 330)]).catch((): undefined[] => []) : Promise.resolve<(MapPart | undefined)[]>([]), reasons(a, b).catch(() => undefined),
  ])
  const line = (s: Awaited<ReturnType<typeof ask>>, ks: string[]) => { const l = ks.map(k => s?.series.find(x => x.key === k)?.values); return l.every(x => !!x) ? l[0]!.map((_, i) => l.reduce((n, x) => n + (x![i] ?? NaN), 0)) : undefined }, side = (r: Run) => ({ name: r.name, source: refName(r) === r.name ? '' : refName(r), sha: refName(r).includes(short(r.sha)) ? '' : short(r.sha) }), n = [seedCount(a), seedCount(b)]
  return {
    a: side(a), b: side(b), meta: a.save || b.save ? [a, b].map(r => (r.save ? dateWords(r.save.date) : 'start')).join(' → ') : `${iter ?? b.iters} iterations  ·  ${n[0] === n[1] ? n[0] : n.join(' and ')} ${Math.max(...n) > 1 ? 'throws of the dice each' : 'throw of the dice'}  ·  ${day(b.finished ?? b.created)}`,
    cards: heads.flatMap((f, i) => (f ? [{ ...f, ca: line(ca, LOGS[i]), cb: line(cb, LOGS[i]) }] : [])), wealth: classes('wealth'), income: classes('income'), needs: classes('needs'), people: classes('pop'),
    prices: some(['1', '5', '2', '4', '6', '10', '9', '21', '22', '23', '24', '25'].map(g => fact(`price.${g}`))),
    state: some([fact('ce'), fact('autonomy'), fact('state'), fact('military', 'State: military'), fact('corruption'), fact('size', 'Industries'), fact('profit', 'Industry profit'), fact('trade'), fact('infra', 'Infrastructure fund'), fact('urban')]),
    look: { ...tones(colours.get(), true), pal: diffPalette(true) }, others: v.others.slice(0, 8).map(o => ({ label: `${logName(o.key)}`, a: o.a!, b: o.b!, p: o.rel, s: SIGNAL_WORD.indexOf(o.signal) })), maps: maps.filter((m): m is MapPart => !!m), changes,
  }
}

/** Puts the comparison into the clipboard as a picture, for a chat for example. */
export function Infographic(p: Props) {
  const [wait, setWait] = useState(false), name = `simmeiou-${p.a.id}-${p.b.id}.png`, ready = !p.v.loading && !!p.world && !!p.geo && p.a.state === 'done' && p.b.state === 'done'
  const copy = () => {
    setWait(true)
    const paint = paintOf(colours.get())
    const key = `/infographic/${p.a.id}/${p.b.id}/${p.iter ?? 'end'}/${LOOK}-${hash(JSON.stringify([p.a.name, p.b.name, p.a.source?.label, p.b.source?.label, p.v.judged.basis, p.v.judged.from?.id]))}${paint === USUAL_PAINT ? '' : `-${hash(paint)}`}`
    const made = (async () => { const old = await kept(key); if (old) return old; const [{ render }, info] = await Promise.all([import('./infographic'), build(p)]), b = await render(info); void keep(key, b); return b })()
    const more = (b: Blob) => [{ label: 'Look at it', run: () => { const u = URL.createObjectURL(b); open(u, '_blank'); setTimeout(() => URL.revokeObjectURL(u), 60_000) } }, { label: 'Save it', run: () => download(name, b) }]
    // the clipboard has to be asked for at once, while the click still counts: the picture follows as a promise
    const put = typeof ClipboardItem === 'undefined' || !navigator.clipboard?.write ? Promise.reject(new Error('no clipboard')) : navigator.clipboard.write([new ClipboardItem({ 'image/png': made })])
    put.then(async () => toast('The infographic is in the clipboard', 'ok', more(await made)), async () => { const b = await made; download(name, b); toast('This browser does not let a page copy pictures, so the infographic was saved as a file', 'info', more(b)) }).catch(fail).finally(() => setWait(false))
  }
  return <Btn small icon={<ImageDown size={14} />} disabled={!ready || wait} title="Copies this comparison as a picture, to paste into Discord for example" onClick={copy}>{wait ? 'Drawing' : 'Copy infographic'}</Btn>
}
