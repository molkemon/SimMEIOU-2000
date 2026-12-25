/** Invented "history" for the mock. Every source and note says so, nothing here is a real figure. */
import { hash } from '../../lib/palettes'
import type { ClimateScenario, Confidence, HistoryMetric, HistoryResult, HistoryRow, HistorySource, HistorySummary, Observation, StaticData, TableResult, Verdict } from '../types'

export const METRICS: HistoryMetric[] = [
  { id: 'population', label: 'Population', unit: 'thousand', comparability: 'direct', expr: 'Class_Total', group: 'People', description: 'All people living in the place.' }, { id: 'urban_share', label: 'Urban share', unit: '%', comparability: 'direct', expr: '100 * Class_Urban / Class_Total', group: 'People', description: 'Share of the people in towns.' },
  { id: 'food_price', label: 'Food price against the world', unit: 'x world', comparability: 'relative', expr: 'TN_ProvPrc1 / mean(TN_ProvPrc1)', group: 'Prices', description: 'Only relations can be compared: MEIOU money has no exchange rate to history.' }, { id: 'temperature', label: 'Average temperature', unit: '°C', comparability: 'direct', expr: 'Land_AvgTemp', group: 'Climate', description: 'Mean of the year.' },
  { id: 'gdp', label: 'Product per head', unit: 'invented $', comparability: 'context', group: 'Wealth', description: 'Shown for orientation, never scored.' },
]
export const SOURCES: HistorySource[] = [{ id: 'demo-hearths', title: 'Invented hearth count (demo data, not real)', authors: 'A. Nobody', year: 1999 }, { id: 'demo-atlas', title: 'Made-up atlas of populations (demo data, not real)', authors: 'B. Nobody', year: 1978 }, { id: 'demo-rings', title: 'Imaginary tree rings (demo data, not real)', authors: 'C. Nobody', year: 2013 }]
export const CLIMATES: ClimateScenario[] = [
  { id: 'script', label: 'As the script stands', default: true, description: 'The climate numbers of the source, unchanged.' },
  ...([['1356', 'Around 1356', '1340 to 1370', -0.3], ['spoerer', 'Spörer Minimum', '1450 to 1540', -0.6], ['maunder', 'Maunder Minimum, coldest decades', '1645 to 1715', -1.0], ['modern', 'Modern', '1961 to 1990', 0.2]] as const).map(([id, label, period, t]): ClimateScenario => ({ id, label, period, description: 'Invented demo values, not real reconstructions.', regions: ['Northern lands', 'Middle lands', 'Southern lands'].map((r, i) => ({ region: r, label: r, temp: +(t * (1.3 - 0.3 * i)).toFixed(2), temp_low: +(t * (1.3 - 0.3 * i) - 0.3).toFixed(2), temp_high: +(t * (1.3 - 0.3 * i) + 0.3).toFixed(2), rain: -2 * i, source: 'demo-rings', confidence: (['B', 'C', 'D'] as const)[i] })), sources: ['demo-rings'] })),
]
const u = (s: string) => hash(s) / 4294967296
type Rows = (scope: string, keys: string[]) => Promise<TableResult>
/** Mean and sum helpers over the provinces of a place. */
async function sims(table: Rows) {
  const t = await table('province', ['Class_Total', 'Class_Urban', 'TN_ProvPrc1', 'Land_AvgTemp']), at = new Map<number, number>(); t.ids.forEach((id, i) => at.set(id, i))
  const [P, U, F, T] = t.cols; let fw = 0, pw = 0; for (let i = 0; i < P.length; i++) { fw += F[i] * P[i]; pw += P[i] }
  return (metric: string, ids: number[]): number | null => {
    const ix = ids.map(i => at.get(i)).filter(i => i != null) as number[], sum = (c: Float32Array, w?: Float32Array) => ix.reduce((a, i) => a + c[i] * (w ? w[i] : 1), 0), p = sum(P)
    return !ix.length || !p ? null : metric === 'population' ? p : metric === 'urban_share' ? (100 * sum(U)) / p : metric === 'food_price' ? sum(F, P) / p / (fw / pw) : metric === 'temperature' ? sum(T, P) / p : null
  }
}
const members = (s: StaticData, o: Observation) => (o.place_type === 'province' ? [Number(o.place)] : s.provinces.filter(p => !p.sea && (p as unknown as Record<string, unknown>)[o.place_type === 'country' ? 'owner' : o.place_type] === o.place).map(p => p.id))
let made: Promise<Observation[]> | null = null
export function demo(s: StaticData, table: Rows): Promise<Observation[]> {
  return (made ??= (async () => {
    const sim = await sims(table), out: Observation[] = [], big = s.provinces.filter(p => !p.sea && !p.wasteland && p.owner).sort((a, b) => hash(`${a.id}h`) - hash(`${b.id}h`)).slice(0, 90)
    const add = (metric: string, type: Observation['place_type'], place: string | number, label: string, year: number, src: string, conf: Confidence, spread: number) => {
      const base = sim(metric, members(s, { place_type: type, place } as Observation)); if (base == null && metric !== 'gdp') return
      const k = `${metric}${type}${place}${year}${src}`, best = metric === 'gdp' ? 500 + 900 * u(k) : metric === 'temperature' ? base! + (u(k) - 0.5) * 3 : base! * Math.exp((u(k) - 0.5) * 1.1) * (1 + (year - 1356) / 900), d = metric === 'temperature' ? spread * 2 : best * spread
      out.push({ id: `demo-${out.length}`, metric, place_type: type, place, place_label: label, year, year_to: year % 100 === 56 ? null : year + 10, low: +(best - d).toFixed(2), best: +best.toFixed(2), high: +(best + d * 1.2).toFixed(2), source: src, locator: `p. ${1 + (hash(k) % 300)}`, method: (['count', 'estimate', 'reconstruction'] as const)[hash(k) % 3], confidence: conf, basis: 'invented', note: 'Invented for the demo. Not a real figure.' })
    }
    big.forEach((p, i) => { const c = (['A', 'B', 'C', 'D'] as const)[hash(`${p.id}c`) % 4]; add('population', 'province', p.id, p.name, i % 3 ? 1356 : 1340, 'demo-hearths', c, 0.12 + 0.1 * u(`${p.id}s`)); if (i % 2) for (const y of [1300, 1400, 1500, 1600]) add('population', 'province', p.id, p.name, y, i % 4 === 1 ? 'demo-atlas' : 'demo-hearths', 'C', 0.25); if (i % 3 === 0) { add('urban_share', 'province', p.id, p.name, 1350, 'demo-atlas', 'C', 0.3); add('population', 'province', p.id, p.name, 1350, 'demo-atlas', 'D', 0.4) } if (i % 4 === 0) add('food_price', 'province', p.id, p.name, 1351, 'demo-hearths', 'B', 0.15); if (i % 5 === 0) add('temperature', 'province', p.id, p.name, 1355, 'demo-rings', 'B', 0.3) })
    Object.entries(s.groups.region ?? {}).filter(([, g]) => !g.sea).slice(0, 40).forEach(([k, g], i) => { add('population', 'region', k, g.name, 1350, 'demo-atlas', 'C', 0.25); if (i % 3 === 0) add('gdp', 'region', k, g.name, 1350, 'demo-atlas', 'D', 0.3) })
    return out
  })())
}
export async function judge(s: StaticData, table: Rows, metric?: string): Promise<HistoryResult> {
  const sim = await sims(table), all = (await demo(s, table)).filter(o => !metric || o.metric === metric), rows = all.map((o): HistoryRow => {
    const m = METRICS.find(x => x.id === o.metric)!, inTime = o.year >= 1340 && o.year <= 1375, v = m.comparability === 'context' || !inTime ? null : sim(o.metric, members(s, o)), ratio = v == null || !o.best ? null : v / o.best
    const verdict: Verdict = v == null ? 'not_comparable' : v >= o.low! && v <= o.high! ? 'inside' : v >= o.low! * 0.85 && v <= o.high! * 1.15 ? 'near' : v < o.low! ? 'low' : 'high'
    return { ...o, sim: v, ratio, verdict, weight: { A: 1, B: 0.7, C: 0.4, D: 0.15 }[o.confidence], reason: m.comparability === 'context' ? 'Context only, never scored' : inTime ? undefined : 'Another time than the start of the game' }
  })
  const summary = METRICS.filter(m => !metric || m.id === metric).map((m): HistorySummary => { const l = rows.filter(r => r.metric === m.id), c = l.filter(r => r.verdict !== 'not_comparable'), n = (v: Verdict) => c.filter(r => r.verdict === v).length, q = c.map(r => r.ratio!).sort((a, b) => a - b); return { metric: m.id, observations: l.length, compared: c.length, places: new Set(c.map(r => r.place)).size, coverage: c.length ? Math.min(1, c.length / 700) : 0, coverage_solid: Math.min(1, c.filter(r => r.confidence !== 'D').length / 700), median_ratio: q.length ? q[q.length >> 1] : null, inside: n('inside'), near: n('near'), low: n('low'), high: n('high') } })
  return { rows, summary }
}
