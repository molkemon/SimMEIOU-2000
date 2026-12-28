import { overSeeds } from '../../lib/combine'
import { GOODS, SLOTS } from '../../lib/keys'
import { type Block, column, isEnsemble, type Side, type World } from '../../state/data'

/** Goods and industries are not places: their values sit in numbered keys of every province. */
export interface Entity { n: number; names: string[]; ids: string[]; cols: { id: string; label: string; title: string; unit?: string; /** Percent already: a change is given in points. */ points?: boolean }[] }
const G = [
  { id: 'price', label: 'Price', unit: '¤', title: 'TN_ProvPrc, mean of all provinces weighted by population' }, { id: 'demand', label: 'Demand', title: 'Sum of TN_ProvDmnd' }, { id: 'supply', label: 'Supply', title: 'Sum of TN_ProvSply' }, { id: 'ratio', label: 'Supply / demand', title: 'Total supply over total demand' },
  { id: 'low', label: 'Low price', unit: '¤', title: 'Price below which a tenth of the people live' }, { id: 'high', label: 'High price', unit: '¤', title: 'Price above which a tenth of the people live' }, { id: 'fill', label: 'Demand met', unit: '%', points: true, title: 'TN_ProvFill, weighted by population' }, { id: 'stored', label: 'In stock', title: 'Goods the merchants have in storage: sum of TN_SectorStockpile' }, { id: 'stock', label: 'Storage wanted', title: 'What the merchants want to keep: sum of TN_SectorStockpileSize' }, { id: 'spend', label: 'Spent', unit: '¤ a year', title: 'What buyers paid: demand times TN_SectorSpend, the money per unit wanted, added up over the provinces' },
]
const I = [
  { id: 'places', label: 'Provinces', title: 'Provinces with this industry' }, { id: 'size', label: 'Size', title: 'Sum of the sizes' }, { id: 'mean', label: 'Mean size', title: 'Size per province that has it' }, { id: 'income', label: 'Income', unit: '¤', title: 'Sum of Prod_S…Income' }, { id: 'spend', label: 'Spending', unit: '¤', title: 'Sum of Prod_S…Spend' },
  { id: 'profit', label: 'Profit', unit: '%', points: true, title: '100 × (income − spending) / spending' }, { id: 'per', label: 'Income per size', unit: '¤', title: 'Income over size' }, { id: 'soph', label: 'Skill', title: 'Prod_S…Soph, weighted by size' }, { id: 'thru', label: 'Throughput', title: 'Prod_S…Throughput, weighted by size' },
]
export function goodsOf(): Entity { return { n: GOODS.length, names: GOODS.map(g => g[1]), ids: GOODS.map(g => g[0]), cols: G } }
export function industriesOf(w: World): Entity {
  const g = w.groups.industry ?? {}, ids = Object.keys(g).length ? Object.keys(g) : Array.from({ length: 60 }, (_, i) => String(i + 1))
  return { n: ids.length, ids, names: ids.map(i => g[i]?.name ?? `Industry ${i}`), cols: I }
}
export type Out = { data?: Record<string, Float64Array>; /** The same for every seed. */ each?: Record<string, Float64Array>[]; error?: string; loading?: boolean }
const blank = (cols: { id: string }[], n: number) => Object.fromEntries(cols.map(c => [c.id, new Float64Array(n).fill(NaN)])) as Record<string, Float64Array>
/** Like everywhere else every seed is worked out by itself, and the median of the results comes last. */
function median(l: Record<string, Float64Array>[]): Record<string, Float64Array> { return l.length === 1 ? l[0] : Object.fromEntries(Object.keys(l[0]).map(k => [k, overSeeds(l.map(o => o[k]))])) }
const seedsIn = (l: (Block | null)[]) => Math.min(...l.filter(b => !!b).map(b => b.length), 16)
/** Every key of one good or slot is optional: older sources lack some. */
function reader(s: Side, it: number, has: (k: string) => boolean) {
  let loading = false, error: string | undefined
  const get = (k: string): Block | null => {
    if (!has(k)) return null
    const c = column(s.run.id, 'province', it, k, { each: isEnsemble(s.run) })
    if (c instanceof Error) { error ??= c.message; return null }
    if (!c) loading = true
    return c ?? null
  }
  return { get, state: () => ({ loading, error }) }
}
export function goodsTable(s: Side, it: number, prov: number[], has: (k: string) => boolean): Out {
  const r = reader(s, it, has), pop = r.get('Class_Total')
  const raw = GOODS.map(([g]) => ({ p: r.get(`TN_ProvPrc${g}`), d: r.get(`TN_ProvDmnd${g}`), s: r.get(`TN_ProvSply${g}`), f: r.get(`TN_ProvFill${g}`), k: r.get(`TN_SectorStockpileSize${g}`), h: r.get(`TN_SectorStockpile${g}`), m: r.get(`TN_SectorSpend${g}`) })), st = r.state()
  if (st.loading || st.error) return st
  const all = [pop, ...raw.flatMap(q => Object.values(q))]
  const each = Array.from({ length: seedsIn(all) }, (_, m) => goodsOne(raw.map(q => Object.fromEntries(Object.entries(q).map(([k, b]) => [k, b?.[m] ?? null])) as unknown as GoodCols), pop?.[m] ?? null, prov))
  return { data: median(each), each }
}
type GoodCols = Record<'p' | 'd' | 's' | 'f' | 'k' | 'h' | 'm', Float32Array | null>
function goodsOne(raw: GoodCols[], pop: Float32Array | null, prov: number[]): Record<string, Float64Array> {
  const o = blank(G, GOODS.length), sum = (a: Float32Array | null) => (a ? prov.reduce((t, p) => t + (a[p] || 0), 0) : NaN)
  const mean = (a: Float32Array | null) => { if (!a || !pop) return NaN; let x = 0, w = 0; for (const p of prov) if (a[p] > 0) { x += a[p] * (pop[p] || 0); w += pop[p] || 0 } return w ? x / w : NaN }
  raw.forEach((q, i) => {
    o.price[i] = mean(q.p); o.demand[i] = sum(q.d); o.supply[i] = sum(q.s); o.ratio[i] = o.demand[i] ? o.supply[i] / o.demand[i] : NaN; o.fill[i] = mean(q.f); o.stock[i] = sum(q.k); o.stored[i] = sum(q.h)
    // the same number stands in every province of a trade sector: money per unit, not an amount
    o.spend[i] = q.m && q.d ? prov.reduce((t, p) => t + (q.m![p] || 0) * (q.d![p] || 0), 0) : NaN
    if (!q.p || !pop) return
    const l = prov.filter(p => q.p![p] > 0 && pop[p] > 0).sort((a, b) => q.p![a] - q.p![b]), t = l.reduce((a, p) => a + pop[p], 0)
    let c = 0
    for (const p of l) { const b = c; c += pop[p]; if (b < t * 0.1 && c >= t * 0.1) o.low[i] = q.p[p]; if (b < t * 0.9 && c >= t * 0.9) o.high[i] = q.p[p] }
  })
  return o
}
export function industryTable(e: Entity, s: Side, it: number, prov: number[], has: (k: string) => boolean): Out {
  const r = reader(s, it, has), slots = Array.from({ length: SLOTS }, (_, k) => ({ id: r.get(`Prod_S${k}`), size: r.get(`Prod_S${k}Size`), inc: r.get(`Prod_S${k}Income`), sp: r.get(`Prod_S${k}Spend`), so: r.get(`Prod_S${k}Soph`), th: r.get(`Prod_S${k}Throughput`) })), st = r.state()
  if (st.loading || st.error) return st
  const all = slots.flatMap(q => Object.values(q))
  const each = Array.from({ length: seedsIn(all) }, (_, m) => industryOne(e, slots.map(q => Object.fromEntries(Object.entries(q).map(([k, b]) => [k, b?.[m] ?? null])) as unknown as SlotCols), prov))
  return { data: median(each), each }
}
type SlotCols = Record<'id' | 'size' | 'inc' | 'sp' | 'so' | 'th', Float32Array | null>
function industryOne(e: Entity, slots: SlotCols[], prov: number[]): Record<string, Float64Array> {
  const o = blank(I, e.n), at = new Map(e.ids.map((x, i) => [+x, i]))
  for (const c of ['places', 'size', 'income', 'spend', 'soph', 'thru']) o[c].fill(0)
  for (const q of slots) if (q.id) for (const p of prov) {
    const i = at.get(Math.round(q.id[p]))
    if (i == null) continue
    const z = q.size?.[p] || 0
    o.places[i]++; o.size[i] += z; o.income[i] += q.inc?.[p] || 0; o.spend[i] += q.sp?.[p] || 0; o.soph[i] += (q.so?.[p] || 0) * z; o.thru[i] += (q.th?.[p] || 0) * z
  }
  for (let i = 0; i < e.n; i++) { const z = o.size[i]; o.mean[i] = o.places[i] ? z / o.places[i] : NaN; o.per[i] = z ? o.income[i] / z : NaN; o.soph[i] = z ? o.soph[i] / z : NaN; o.thru[i] = z ? o.thru[i] / z : NaN; o.profit[i] = o.spend[i] ? (100 * (o.income[i] - o.spend[i])) / o.spend[i] : NaN }
  return o
}
