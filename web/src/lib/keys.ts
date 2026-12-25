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

export interface Preset { id: string; label: string; expr: string; unit?: string; needs: string[]; scale?: 'log' | 'linear'; per?: boolean }
const P = (id: string, label: string, expr: string, unit = '', extra: Partial<Preset> = {}): Preset => ({ id, label, expr, unit, needs: [...new Set(expr.match(/[A-Z][A-Za-z]*_\w+/g) ?? [])], ...extra })
/** Income of everybody: the six classes of Class_Wealth. Literati are counted among the residents, the state is left out. Prov_Income exists in keys.txt, but nothing sets it. */
export const INCOME = '(SF_Income + NM_Income + RE_Income + NO_Income + BG_Income + CL_Income)'
/** Ready made measures. Only those whose keys exist in the source are offered. */
export const PRESETS: Preset[] = [
  P('pop', 'Population', 'Class_Total', 'thousand', { scale: 'log' }),
  P('density', 'Population density', 'Class_Total * 1000 / km2', 'per km²', { scale: 'log' }),
  P('urban', 'Urbanisation', '100 * Class_Urban / Class_Total', '%'),
  P('income', 'Income per 1000 people', `${INCOME} / Class_Total`, '¤', { scale: 'log' }),
  P('wealth', 'Savings per 1000 people', 'Class_Wealth / Class_Total', '¤', { scale: 'log' }),
  P('food', 'Food price', 'TN_ProvPrc1', '¤ per unit'),
  P('foodbal', 'Food supply / demand', 'TN_ProvSply1 / TN_ProvDmnd1', '', { scale: 'log' }),
  P('size', 'Industry size', 'ProdT_Size', '', { scale: 'log' }),
  P('profit', 'Industry profit', 'ProdT_ProfitPerc', '%'),
  P('tax', 'Tax revenue per 1000 people', 'TaxD_Total / Class_Total', '¤', { scale: 'log' }),
  P('soil', 'Soil', 'Land_Soil'),
  P('land', 'Land size', 'Land_Size'),
  P('temp', 'Average temperature', 'Land_AvgTemp', '°C'),
  P('rain', 'Rain', 'Land_Rain'),
  P('nobles', 'Noble loyalty', 'Prov_NOLoy'),
]
/** What a comparison of two runs shows about the world, in groups. */
export const WORLD: { title: string; hint?: string; rows: { label: string; expr: string; unit?: string }[] }[] = [
  { title: '', rows: ['pop', 'income', 'wealth', 'size', 'profit', 'foodbal', 'tax', 'nobles'].map(id => PRESETS.find(p => p.id === id)!) },
  { title: 'Prices, ¤ per unit', hint: 'Weighted by people', rows: [['1', 'Food'], ['2', 'Salt'], ['4', 'Fibre'], ['5', 'Fuel'], ['6', 'Raw materials'], ['10', 'Timber'], ['9', 'Exotics'], ['21', 'Consumer products'], ['22', 'Military products'], ['23', 'Naval products'], ['24', 'Industrial products'], ['25', 'Luxury products']].map(([g, label]) => ({ label, expr: `TN_ProvPrc${g}` })) },
  { title: 'Needs met', hint: 'Above 82.5 % a class grows, below it shrinks', rows: [['SF', 'Peasants'], ['NM', 'Nomads'], ['RE', 'Residents'], ['BG', 'Burghers'], ['NO', 'Nobles'], ['CL', 'Clergy']].map(([c, label]) => ({ label, unit: '%', expr: `100 * ${c}_FillLifeC` })) },
]
export const needs = (expr: string) => expr.match(/[A-Z][A-Za-z]*_\w+/g) ?? []
export const GOODS: [string, string][] = [['1', 'Food'], ['2', 'Salt'], ['4', 'Fibre'], ['5', 'Fuel'], ['6', 'Raw materials'], ['9', 'Exotics'], ['10', 'Timber'], ['21', 'Consumer products'], ['22', 'Military products'],
  ['23', 'Naval products'], ['24', 'Industrial products'], ['25', 'Luxury products'], ['41', 'Knowledge'], ['51', 'Commerce capacity']]
export const SLOTS = 16
/** Values of MEIOU's own log in words. It counts only land that belongs to a country; maps, tables and the comparison count all land. */
export const LOG: Record<string, string> = {
  'Global Food Price': 'Food price, ¤ in owned land', 'Total Wealth': 'Savings of all, ¤ x100', 'Expected Wealth Change': 'Money made minus taken, ¤ x100', 'Industry Sales': 'Industry sales, ¤ x100', 'Pop Consumption': 'Consumption, ¤ x100', 'Total Wage': 'Wages, ¤ x100',
  'Trade Balance': 'Trade balance, ¤ x100', 'Infra Funding': 'Spent on infrastructure, ¤ x100', 'Class Pop Total': 'People in owned land, x100,000',
}
export const LOG_NOTE = 'Runs, health checks and MEIOU’s graphs count only land that belongs to a country (about 388 million people), as MEIOU’s own log does. Map, tables and comparison count everybody (about 420 million). So their food price and population differ a little.'
