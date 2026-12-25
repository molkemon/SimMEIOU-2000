import type { WorldItem } from '../api/types'
import { INCOME, LOG, SAVINGS } from './keys'

/** One line of the comparison of two worlds: a formula over provinces, or a value of MEIOU's own log (times mul). Some open into what they are made of. */
export interface Line { id: string; label: string; unit?: string; expr?: string; log?: string; mul?: number; kids?: Line[]; hint?: string }
export interface Section { id: string; title: string; hint?: string; lines: Line[] }

/** The six classes with money of their own, the largest first. Literati are counted among the residents. */
export const CLASSES: [string, string][] = [['SF', 'Peasants'], ['NM', 'Nomads'], ['RE', 'Residents'], ['BG', 'Burghers'], ['NO', 'Nobles'], ['CL', 'Clergy']]
const X = (id: string, label: string, expr: string, unit = '', kids?: Line[], hint?: string): Line => ({ id, label, expr, unit, kids, hint })
const L = (log: string, label: string, unit = '', mul = 1): Line => ({ id: `log:${log}`, label, log, unit, mul })
const each = (id: string, f: (c: string) => string, unit: string) => CLASSES.map(([c, label]) => X(`${id}.${c}`, label, f(c), unit))
const all = (f: (c: string) => string) => `(${CLASSES.map(([c]) => f(c)).join(' + ')})`

/** Places whose prices and trade MEIOU writes into its log. */
const PLACES = ['Cairo', 'Cusco', 'Delhi', 'Gao', 'Malacca', 'Mexico', 'Mogadishu', 'Moscow', 'Nanking', 'Paris'], MARKETS = ['Venice', 'Genoa', 'Lübeck', 'Konstantinople', 'Paris', 'London', 'Al Qahira']
const price = (g: string, label: string, name = ''): Line => X(`price.${g}`, label, `TN_ProvPrc${g}`, '', name ? PLACES.map(p => L(`${p} ${name} Price`, p)) : undefined)

/** What a comparison of two runs shows about the world. */
export const SECTIONS: Section[] = [
  { id: 'people', title: 'People', lines: [
    X('pop', 'Population', 'Class_Total', 'thousand', each('pop', c => `${c}_Total`, 'thousand')),
    X('urban', 'Urbanisation', '100 * Class_Urban / Class_Total', '%'),
    X('needs', 'Needs met', `100 * ${all(c => `${c}_FillLifeC * ${c}_Total`)} / Class_Total`, '%', each('needs', c => `100 * ${c}_FillLifeC`, '%'), 'Mean of all people. Above 82.5 % a class grows, below it shrinks'),
  ] },
  { id: 'money', title: 'Wealth and income', hint: 'All people together, in ducats (¤)', lines: [
    X('wealth', 'Savings of the people', SAVINGS, '¤', [...each('wealth', c => `${c}_Wealth`, '¤'), X('wealth.per', 'Per 1000 people', `${SAVINGS} / Class_Total`, '¤')], 'What the six classes own. The fund for infrastructure is not in it'),
    X('income', 'Income of the people', INCOME, '¤', [...each('income', c => `${c}_Income`, '¤'), X('income.per', 'Per 1000 people', `${INCOME} / Class_Total`, '¤')]),
  ] },
  { id: 'state', title: 'State', lines: [
    X('ce', 'Communication efficiency', 'pv_ce', '%', undefined, 'How well the capital reaches its land, mean of all people in owned land. It lowers autonomy'),
    X('autonomy', 'Autonomy', 'local_autonomy', '%', undefined, 'How much of the land escapes the state, mean of all people in owned land. Runs of version 0.1.2 and older do not have it'),
    X('state', 'Income of the state', 'BU_Income', '¤', [L('BUTax Direct', 'Direct taxes', '¤', 100), L('BUTax Indirect', 'Indirect taxes', '¤', 100), X('state.property', 'State property', 'BU_IncomePrp', '¤'), X('state.tariff', 'Tariffs', 'Tariff_Income', '¤')], 'Its parts are before corruption'),
    X('military', 'Spent on the military', 'BU_SpendMP', '¤'),
    X('corruption', 'Lost to corruption', 'TaxD_Corruption', '¤', [['NO', 'To nobles'], ['CL', 'To clergy'], ['BG', 'To burghers']].map(([c, l]) => X(`corruption.${c}`, l, `${c}_IncomeCrpt`, '¤'))),
    X('loyal', 'Loyalty of the nobles', 'Prov_NOLoy', '', [X('loyal.BG', 'Burghers', 'Prov_BGLoy'), X('loyal.CL', 'Clergy', 'Prov_CLLoy')]),
  ] },
  { id: 'economy', title: 'Economy', lines: [
    X('size', 'Size of all industries', 'ProdT_Size', '', [['Agriculture', 'Farming'], ['Extraction', 'Mines and quarries'], ['Fishery', 'Fishing'], ['Forestry', 'Forestry'], ['Industrial', 'Workshops'], ['Commercial', 'Trade'], ['Academic', 'Learning']].map(([k, l]) => X(`size.${k}`, l, `Building_${k}`))),
    X('profit', 'Profit of industries', 'ProdT_ProfitPerc', '%'),
    X('foodbal', 'Food supply / demand', 'TN_ProvSply1 / TN_ProvDmnd1', '', [X('foodbal.s', 'Supply', 'TN_ProvSply1'), X('foodbal.d', 'Demand', 'TN_ProvDmnd1')]),
    X('trade', 'Size of trade', 'Building_Commercial', '', MARKETS.map(p => L(`${p} commercial size`, p))),
    X('infra', 'Fund for infrastructure', 'Infra_Wealth', '¤', [X('infra.in', 'Paid in', 'Infra_Income', '¤'), X('infra.out', 'Spent', 'Infra_Spend', '¤')]),
  ] },
  { id: 'prices', title: 'Prices, ¤ per unit', hint: 'Weighted by people. Open one for single places', lines: [
    price('1', 'Food', 'Food'), price('5', 'Fuel', 'Fuel'), price('2', 'Salt', 'Salt'), price('4', 'Fibre', 'Fiber'), price('6', 'Raw materials', 'Raw Material'), price('10', 'Timber', 'Timber'), price('9', 'Exotics', 'Exotics'),
    price('21', 'Consumer products'), price('22', 'Military products'), price('23', 'Naval products', 'Naval Product'), price('24', 'Industrial products'), price('25', 'Luxury products'),
  ] },
]
export const flat = (l: Line[]): Line[] => l.flatMap(x => [x, ...(x.kids ?? [])])

/** All lines with names that stand for themselves: “Savings of the people: Nobles”. */
export const WORLD_LINES = SECTIONS.flatMap(s => s.lines.flatMap(l => [l, ...(l.kids ?? []).map(k => ({ ...k, label: `${l.label}: ${k.label.toLowerCase()}` }))])).filter(l => l.expr)

/** Values of the log that the lines above show already, by another name or from all land. */
const SHOWN = new RegExp([
  '^(Total Wealth|Class Pop Total|Infra Wealth|Infra Funding|Bureau Income|BUTax (Total|Corruption|Property|Direct|Indirect)|Tariff_Income|Food Demand|Food Production)$', '^Global .* Price$', '^(Peasant|Nomad|Resident|Burgher|Noble|Clergy)s? (Wealth|Pop Total|Income Total)$',
  '^Fulfil (SF|NM|RE|BG|NO|CL) Life$', ' commercial (size|output)$', '^Bureau Spend (Manpower|Infra)$', '^Building \\w+ Total$', `^(${PLACES.join('|')}) .* Price$`,
].join('|')), /** Bookkeeping, and values that say the same as others. MEIOU added up Total Wage wrongly until 24 December 2026. */ DULL = /Leak Test|^Exceeded Stockpile|^WealthChange|^Expected|Profitability$|^Total Wage$/
/** Values that differ only in the place or the class they are about: one of them speaks for all. */
const family = (k: string) => k.replace(/^(Europe|Asia|SEA|NA|SA|CA|ME|India|Africa) /, '* ').replace(/\b(SF|NM|RE|BG|NO|CL|LT|UL|R)\b/g, '*').replace(/^(Peasant|Nomad|Resident|Burgher|Noble|Clergy|Tribal|Literati|Rural|Urban)s? /, '* ')
export interface Other extends WorldItem { rel: number; /** How many of its family changed clearly too. */ more: number }
/** What else changed the most: clear changes in MEIOU's log that no line above shows. Values near zero are left out, because their percentages say nothing. */
export function others(items: WorldItem[], most = 10): Other[] {
  const out: Other[] = [], seen = new Set<string>(), first = new Map<string, Other>(), some = items.some(x => x.signal === 'clear')
  for (const x of [...items].sort((a, b) => Math.abs(b.rel ?? 0) - Math.abs(a.rel ?? 0))) {
    if (x.a == null || x.b == null || x.rel == null || Math.min(Math.abs(x.a), Math.abs(x.b)) < 1 || Math.abs(x.rel) < 0.02 || SHOWN.test(x.key) || DULL.test(x.key) || (some ? x.signal !== 'clear' : x.signal === 'noise')) continue
    const same = `${x.a.toPrecision(6)}/${x.b.toPrecision(6)}`, f = `${family(x.key)}/${x.rel > 0}`, head = first.get(f)
    if (seen.has(same)) continue
    seen.add(same)
    if (head) { head.more++; continue }
    const o: Other = { ...x, rel: x.rel, more: 0 }
    first.set(f, o); out.push(o)
  }
  return out.slice(0, most)
}
/** MEIOU's own name of a value, in words where there are some. */
export const logName = (k: string) => LOG[k] ?? k
