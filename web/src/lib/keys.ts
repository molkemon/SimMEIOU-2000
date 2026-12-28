import type { KeyInfo } from '../api/types'

/** How provinces are combined. The server does it (server/simlab/aggregate.py); without a choice every key has its own rule. */
export type Agg = 'sum' | 'mean' | 'weighted' | 'median' | 'max'
export const AGGS: { id: Agg; label: string; hint: string }[] = [
  { id: 'sum', label: 'Sum', hint: 'Add up every key first, then apply the formula. Right for amounts and for ratios of amounts.' },
  { id: 'weighted', label: 'Weighted', hint: 'Mean weighted by what the value is per: a price by people, a fulfilment by its class. Amounts by people.' },
  { id: 'mean', label: 'Mean', hint: 'Plain mean, every province counts the same' },
  { id: 'median', label: 'Median', hint: 'The middle province of the group' },
  { id: 'max', label: 'Highest', hint: 'The highest province of the group' },
]

/** Text and number fields of /static usable in any expression. */
export const TEXT_FIELDS = ['name', 'owner', 'area', 'region', 'superregion', 'continent', 'trade_node', 'terrain', 'climate', 'culture', 'religion'] as const
export const NUM_FIELDS = ['id', 'km2', 'lat', 'lon', 'x', 'y', 'provinces'] as const
export type TextField = (typeof TEXT_FIELDS)[number]
const FIELD_HELP: Record<string, string> = {
  name: 'Name', owner: 'Owner tag at the start', area: 'Area', region: 'Region', superregion: 'Superregion', continent: 'Continent', trade_node: 'Trade node', terrain: 'Terrain', climate: 'Climate', culture: 'Culture', religion: 'Religion',
  id: 'Province id', km2: 'True land area in km²', lat: 'Latitude', lon: 'Longitude', x: 'Map column', y: 'Map row', provinces: 'Number of provinces in the group (1 for a province)',
}
export const FIELDS: KeyInfo[] = [...TEXT_FIELDS, ...NUM_FIELDS].map(key => ({ key, scopes: ['province'], group: 'Province fields', description: FIELD_HELP[key] }))

/** The keys of MEIOU a formula asks for. Two of them are written small. */
export const needs = (expr: string) => expr.match(/\b(?:[A-Z][A-Za-z]*_\w+|pv_\w+|local_autonomy)\b/g) ?? []

export interface Preset { id: string; label: string; expr: string; unit?: string; needs: string[]; scale?: 'log' | 'linear'; per?: boolean }
const P = (id: string, label: string, expr: string, unit = '', extra: Partial<Preset> = {}): Preset => ({ id, label, expr, unit, needs: [...new Set(needs(expr))], ...extra })
/** What the six classes own and earn. Literati are counted among the residents, the state is left out. Class_Wealth holds the fund for infrastructure too, and nothing sets Prov_Income. */
export const SAVINGS = '(SF_Wealth + NM_Wealth + RE_Wealth + NO_Wealth + BG_Wealth + CL_Wealth)', INCOME = '(SF_Income + NM_Income + RE_Income + NO_Income + BG_Income + CL_Income)'
/** Ready made measures. Only those whose keys exist in the source are offered. */
export const PRESETS: Preset[] = [
  P('pop', 'Population', 'Class_Total', 'thousand', { scale: 'log' }),
  P('density', 'Population density', 'Class_Total * 1000 / km2', 'per km²', { scale: 'log' }),
  P('urban', 'Urbanisation', '100 * Class_Urban / Class_Total', '%'),
  P('income', 'Income per 1000 people', `${INCOME} / Class_Total`, '¤', { scale: 'log' }),
  P('wealth', 'Savings per 1000 people', `${SAVINGS} / Class_Total`, '¤', { scale: 'log' }),
  P('food', 'Food price', 'TN_ProvPrc1', '¤ per unit'),
  P('foodbal', 'Food supply / demand', 'TN_ProvSply1 / TN_ProvDmnd1', '', { scale: 'log' }),
  P('size', 'Industry size', 'ProdT_Size', '', { scale: 'log' }),
  P('profit', 'Industry profit', 'ProdT_ProfitPerc', '%'),
  P('ce', 'Communication efficiency', 'pv_ce', '%'),
  P('autonomy', 'Autonomy', 'local_autonomy', '%'),
  P('tax', 'Tax revenue per 1000 people', 'TaxD_Total / Class_Total', '¤', { scale: 'log' }),
  P('soil', 'Soil', 'Land_Soil'),
  P('land', 'Land size', 'Land_Size'),
  P('temp', 'Average temperature', 'Land_AvgTemp', '°C'),
  P('rain', 'Rain', 'Land_Rain'),
  P('nobles', 'Noble loyalty', 'Prov_NOLoy'),
]
export const GOODS: [string, string][] = [['1', 'Food'], ['2', 'Salt'], ['4', 'Fibre'], ['5', 'Fuel'], ['6', 'Raw materials'], ['9', 'Exotics'], ['10', 'Timber'], ['21', 'Consumer products'], ['22', 'Military products'],
  ['23', 'Naval products'], ['24', 'Industrial products'], ['25', 'Luxury products'], ['41', 'Knowledge'], ['51', 'Commerce capacity']]
export const SLOTS = 16
/** The map's values by topic. short: the name on its button, where the topic stands above it already. */
export interface Topic { id: string; name: string; values: (Preset & { short: string })[] }
const CLASSES: [string, string][] = [['SF', 'Peasants'], ['NM', 'Nomads'], ['RE', 'Residents'], ['NO', 'Nobles'], ['BG', 'Burghers'], ['CL', 'Clergy']], ESTATES: [string, string][] = [['NO', 'Nobles'], ['BG', 'Burghers'], ['CL', 'Clergy'], ['TR', 'Clans']]
const V = (short: string, label: string, expr: string, unit = '', scale?: 'log' | 'linear') => { const p = PRESETS.find(p => p.expr === expr); return p ? { ...p, short } : { ...P('', label, expr, unit, scale && { scale }), short } }, low = (s: string) => s.toLowerCase()
const TRADED = GOODS.filter(g => g[0] !== '51').map(([n, name]): [string, string, string] => [n, name, name.replace(' products', '').replace('Raw materials', 'Raw')])
export const TOPICS: Topic[] = [
  { id: 'people', name: 'People', values: [V('Density', '', PRESETS[1].expr), V('Number', '', 'Class_Total'), V('In towns', '', PRESETS[2].expr), ...CLASSES.map(([c, n]) => V(`${n} %`, `${n}, share of people`, `100 * ${c}_Total / Class_Total`, '%')), V('Births minus deaths', 'Births minus deaths per 1000 people', '1000 * (SF_Birth + NM_Birth + RE_Birth + NO_Birth + BG_Birth + CL_Birth) / Class_Total', 'a year')] },
  { id: 'needs', name: 'Needs met', values: [V('Everybody', 'Food and daily life, all people', 'Class_TotalFillLifeC', '%'), V('Rural people', 'Food and daily life, rural people', 'Class_RuralFillLifeC', '%'), V('Town people', 'Food and daily life, town people', 'Class_UrbanFillLifeC', '%'), V('Notables', 'Food and daily life, notables', 'Class_NotablesFillLifeC', '%', 'log')] },
  { id: 'savings', name: 'Savings', values: [V('Everybody', '', `${SAVINGS} / Class_Total`), ...CLASSES.map(([c, n]) => V(n, `Savings of 1000 ${low(n)}`, `${c}_Wealth / ${c}_Total`, '¤', 'log'))] },
  { id: 'income', name: 'Income', values: [V('Everybody', '', `${INCOME} / Class_Total`), ...CLASSES.map(([c, n]) => V(n, `Income of 1000 ${low(n)}`, `${c}_Income / ${c}_Total`, '¤', 'log'))] },
  { id: 'wages', name: 'Wages', values: ([['PR', 'Peasants', 'Peasant'], ['PNM', 'Nomads', 'Nomad'], ['PUL', 'Residents', 'Resident'], ['PLT', 'Literati', 'Literati'], ['PBG', 'Burghers', 'Burgher'], ['PNO', 'Nobles', 'Noble'], ['PCL', 'Clergy', 'Clergy']] as const).map(([k, n, one]) => V(n, `${one} wage`, `Class_${k}`, '¤ per unit')) },
  { id: 'prices', name: 'Prices', values: TRADED.map(([n, name, short]) => V(short, `${name}: price`, `TN_ProvPrc${n}`, '¤ per unit')) },
  { id: 'supply', name: 'Supply / demand', values: TRADED.map(([n, name, short]) => V(short, `${name}: supply / demand`, `TN_ProvSply${n} / TN_ProvDmnd${n}`, '', 'log')) },
  { id: 'industry', name: 'Industry', values: [V('Size', '', 'ProdT_Size'), V('Profit', '', 'ProdT_ProfitPerc'), V('Income', 'Industry income', 'ProdT_Income', '¤ a year', 'log'), V('At work', 'Industry throughput', 'ProdT_Throughput', '%'), V('Skill', 'Industry skill', 'ProdT_Soph', '%')] },
  { id: 'development', name: 'Development', values: [V('Total', 'Development', 'Dev_Total', 'points'), V('Rural', 'Rural development', 'Dev_Rural', 'points'), V('Urban', 'Urban development', 'Dev_Urban', 'points')] },
  { id: 'state', name: 'State', values: [V('Autonomy', '', 'local_autonomy'), V('Communication', '', 'pv_ce'), V('State reach', 'State reach', 'Prov_BUPow'), V('Corruption', 'Corruption', 'Prov_BULoy'), V('Taxes', '', 'TaxD_Total / Class_Total')] },
  { id: 'loyalty', name: 'Loyalty of the estates', values: ESTATES.map(([c, n]) => V(n, `Loyalty: ${low(n)}`, `Prov_${c}Loy`)) },
  { id: 'power', name: 'Power of the estates', values: ESTATES.map(([c, n]) => V(n, `Power: ${low(n)}`, `Prov_${c}Pow`)) },
  { id: 'unrest', name: 'Unrest', values: [V('Banditry', 'Causes of banditry', 'Unrest_GainBanditry'), V('Rebellion', 'Causes of rebellion', 'Unrest_GainRebellion'), V('Not held down', 'Unrest that nothing holds down', 'Unrest_Var')] },
  { id: 'infra', name: 'Infrastructure', values: ([['Pathing', 'Roads'], ['Harbourage', 'Harbours'], ['Irrigation', 'Irrigation'], ['Amenities', 'Amenities'], ['Garrison', 'Garrison'], ['Capitol', 'Capitol']] as const).map(([k, n]) => V(n, n, `Infra_${k}Size`, 'units')) },
  { id: 'land', name: 'Land', values: [V('Soil', '', 'Land_Soil'), V('Farmland', '', 'Land_Size'), V('Forest', 'Forest', 'Land_Forest'), V('Minerals', 'Minerals', 'Land_Resource'), V('Fish', 'Fishing grounds', 'Land_Fish')] },
  { id: 'climate', name: 'Climate', values: [V('Temperature', '', 'Land_AvgTemp'), V('Summer minus winter', 'Difference between summer and winter', 'Land_SeasonalTemp', '°C'), V('Rain', '', 'Land_Rain'), V('Flooding', 'Water from flooding', 'Land_Inundation')] },
]
/** Every ready made value once. */
export const VALUES: Preset[] = [...PRESETS, ...TOPICS.flatMap(t => t.values).filter(v => !PRESETS.some(p => p.expr === v.expr))].map(v => ({ ...v, id: v.id || v.expr }))
/** Values of MEIOU's own log in words. It counts only land that belongs to a country; maps, tables and the comparison count all land. */
export const LOG: Record<string, string> = {
  'Global Food Price': 'Food price, ¤ in owned land', 'Total Wealth': 'Savings of all, ¤ x100', 'Expected Wealth Change': 'Money made minus taken, ¤ x100', 'Industry Sales': 'Industry sales, ¤ x100', 'Pop Consumption': 'Consumption, ¤ x100', 'Total Wage': 'Wages, ¤ x100',
  'Trade Balance': 'Trade balance, ¤ x100', 'Infra Funding': 'Spent on infrastructure, ¤ x100', 'Class Pop Total': 'People in owned land, x100,000',
}
/** A value of the log in full: the log writes money in hundreds and people in hundred thousands. */
export function logOf(k: string): { label: string; unit: string; mul: number } {
  const [label, rest = ''] = (LOG[k] ?? k).split(/, (.*)/), x = rest.match(/x([\d,]+)/)
  return { label, unit: rest.includes('¤') ? '¤' : k === 'Class Pop Total' ? 'people' : '', mul: x ? Number(x[1].replace(/,/g, '')) : 1 }
}
export const LOG_NOTE = 'Runs, health checks and MEIOU’s graphs count only land that belongs to a country (about 388 million people), as MEIOU’s own log does. Map, tables and comparison count everybody (about 420 million). So their food price and population differ a little.'
