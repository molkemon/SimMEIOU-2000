/**
 * A small made-up world, so that the mock runs right after a clone, without game or mod: a map of random cells on a few
 * continents, invented names and values. Everything follows from fixed seeds, so it always looks the same.
 */
import { hash, oklch } from '../../lib/palettes'
import { GOODS } from '../../lib/keys'
import type { Country, Group, KeyInfo, Knob, Label, Literal, Province, StaticData } from '../types'

const W = 5632, H = 2304, C = 88, NX = W / C, NY = Math.ceil(H / C)
const r = (...a: number[]) => { let h = 0x811c9dc5; for (const x of a) { h = Math.imul(h ^ (x | 0), 0x01000193); h ^= h >>> 13; h = Math.imul(h, 0x5bd1e995); h ^= h >>> 15 } return (h >>> 0) / 4294967296 }
const LAND: [number, number, number, number][] = [[1150, 620, 560, 420], [1500, 1500, 330, 520], [2900, 560, 640, 360], [2950, 1350, 480, 520], [4000, 620, 760, 440], [4500, 1050, 420, 300], [4900, 1650, 330, 230], [3350, 2050, 200, 90]]
const SY = ['ka', 'ro', 'lin', 'ter', 'mo', 'ves', 'an', 'dur', 'el', 'sta', 'bri', 'gor', 'ha', 'mir', 'ol', 'pen', 'qua', 'sel', 'tor', 'ur', 'wen', 'yr', 'zan', 'fel']
const name = (n: number, k: number) => { let s = ''; for (let i = 0; i < k; i++) s += SY[Math.floor(r(n, i, 77) * SY.length)]; return s[0].toUpperCase() + s.slice(1) }
const hex = (c: number[]) => `#${c.map(x => x.toString(16).padStart(2, '0')).join('')}`

interface Cell { x: number; y: number; id: number; land: boolean }
function cells(): Cell[] {
  const out: Cell[] = []
  for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) {
    const x = (i + 0.12 + 0.76 * r(i, j, 1)) * C, y = (j + 0.12 + 0.76 * r(i, j, 2)) * C
    const land = LAND.some(([a, b, p, q], k) => ((x - a) / p) ** 2 + ((y - b) / q) ** 2 < 0.8 + 0.35 * Math.sin(Math.atan2(y - b, x - a) * (3 + (k % 3)) + k) + 0.25 * (r(i, j, 3) - 0.5))
    out.push({ x, y, id: out.length + 1, land })
  }
  return out
}
function raster(c: Cell[]): Uint16Array {
  const ids = new Uint16Array(W * H)
  for (let y = 0; y < H; y++) {
    const j0 = Math.floor(y / C)
    for (let x = 0; x < W; x++) {
      const i0 = Math.floor(x / C), wx = x + 9 * Math.sin(y / 13) + 5 * Math.sin(y / 5 + x / 31), wy = y + 9 * Math.sin(x / 15) + 5 * Math.sin(x / 6 - y / 27)
      let best = 1e9, id = 0
      for (let j = Math.max(0, j0 - 1); j <= Math.min(NY - 1, j0 + 1); j++) for (let i = i0 - 1; i <= i0 + 1; i++) {
        const o = c[j * NX + ((i + NX) % NX)], d = (o.x + (i < 0 ? -W : i >= NX ? W : 0) - wx) ** 2 + (o.y - wy) ** 2
        if (d < best) { best = d; id = o.id }
      }
      ids[y * W + x] = id
    }
  }
  return ids
}
async function png(ids: Uint16Array): Promise<Blob> {
  const raw = new Uint8Array((W * 3 + 1) * H)
  for (let y = 0, o = 0, i = 0; y < H; y++) { o++; for (let x = 0; x < W; x++, i++, o += 3) { raw[o + 1] = ids[i] >> 8; raw[o + 2] = ids[i] & 255 } }
  const data = new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer()), crc = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n })
  const chunk = (t: string, d: Uint8Array) => { const o = new Uint8Array(12 + d.length), v = new DataView(o.buffer); v.setUint32(0, d.length); o.set(new TextEncoder().encode(t), 4); o.set(d, 8); let k = -1; for (let i = 4; i < 8 + d.length; i++) k = crc[(k ^ o[i]) & 255] ^ (k >>> 8); v.setUint32(8 + d.length, ~k >>> 0); return o }
  const head = new Uint8Array(13), v = new DataView(head.buffer)
  v.setUint32(0, W); v.setUint32(4, H); head[8] = 8; head[9] = 2
  return new Blob([Uint8Array.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', head), chunk('IDAT', data), chunk('IEND', new Uint8Array())], { type: 'image/png' })
}

function world(c: Cell[]): StaticData {
  const TER = ['plains', 'hills', 'forest', 'mountains', 'desert', 'steppe'], REL = ['sun', 'river', 'ancestors', 'book'], label = (l: Cell[]): Label => { const x = l.reduce((a, p) => a + p.x, 0) / l.length, y = l.reduce((a, p) => a + p.y, 0) / l.length; return { x, y, angle: 0, w: Math.max(60, Math.max(...l.map(p => p.x)) - Math.min(...l.map(p => p.x)) + 60), h: Math.max(50, Math.max(...l.map(p => p.y)) - Math.min(...l.map(p => p.y)) + 50) } }
  /** Groups of cells around random centres. */
  const near = (p: Cell, n: number, s: number) => { let b = 0, d = 1e12; for (let k = 0; k < n; k++) { const l = LAND[k % LAND.length], a = r(k, s, 1) * 6.283, q = Math.sqrt(r(k, s, 2)), e = (l[0] + Math.cos(a) * q * l[2] - p.x) ** 2 + (l[1] + Math.sin(a) * q * l[3] - p.y) ** 2; if (e < d) { d = e; b = k } } return b }
  const cont = (p: Cell) => LAND.reduce((b, l, k) => { const d = ((p.x - l[0]) / l[2]) ** 2 + ((p.y - l[1]) / l[3]) ** 2; return d < b[1] ? [k, d] : b }, [0, 1e9])[0]
  const provinces: Province[] = c.map(p => {
    const l = p.land, lat = 78 - (p.y / H) * 134, own = near(p, 40, 9), empty = l && r(p.id, 5) > 0.97
    return { id: p.id, name: l ? name(p.id, 3) : `${name(p.id >> 3, 2)} Sea`, area: l ? `area_${near(p, 170, 3)}` : `sea_${p.id >> 4}`, region: l ? `region_${near(p, 34, 4)}` : '', superregion: l ? `super_${near(p, 12, 6)}` : '', continent: l ? `continent_${cont(p)}` : '', trade_node: l ? `node_${near(p, 26, 7)}` : '', terrain: l ? TER[Math.floor(r(p.id, 8) * 6)] : 'ocean', climate: Math.abs(lat) < 22 ? 'tropical' : 'temperate', owner: l && !empty ? `T${String(own).padStart(2, '0')}` : '', culture: l ? `culture_${near(p, 60, 11)}` : '', religion: l ? REL[near(p, 16, 12) % 4] : '', sea: !l, lake: false, wasteland: empty, x: p.x, y: p.y, lat, lon: (p.x / W) * 360 - 180, km2: Math.round(C * C * 9 * Math.cos((lat * Math.PI) / 180)), px: C * C, bbox: [p.x - C / 2, p.y - C / 2, p.x + C / 2, p.y + C / 2] }
  })
  const of = (f: (p: Province) => string) => { const m = new Map<string, Cell[]>(); provinces.forEach((p, i) => { const k = f(p); if (k) (m.get(k) ?? m.set(k, []).get(k)!).push(c[i]) }); return m }
  const group = (f: (p: Province) => string, title: (k: string) => string): Record<string, Group> => Object.fromEntries([...of(f)].map(([k, l]) => [k, { name: title(k), color: hex(oklch(0.62, 0.1, hash(k) % 360)), sea: k.startsWith('sea'), ...(!k.startsWith('sea') && { label: label(l) }), km2: l.length * 7e4 }]))
  const say = (s: string) => (k: string) => `${name(hash(k), 2)}${s}`, cap = (k: string) => k[0].toUpperCase() + k.slice(1)
  const countries: Country[] = [...of(p => p.owner)].map(([tag, l]) => ({ tag, name: name(hash(tag), 2) + ['ia', 'land', 'mark', ''][hash(tag) % 4], color: hex(oklch(0.6, 0.12, (hash(tag) * 7) % 360)), capital: l[0].id, provinces: l.length, km2: l.length * 7e4, label: label(l) }))
  return { provinces, countries, groups: { area: group(p => p.area, say('')), region: group(p => p.region, say(' Region')), superregion: group(p => p.superregion, say('ia')), continent: group(p => p.continent, say('a')), trade_node: group(p => p.trade_node, say(' Market')), culture: group(p => p.culture, say('ish')), religion: group(p => p.religion, k => `Way of the ${cap(k)}`), terrain: group(p => p.terrain, cap), industry: Object.fromEntries(['Farms', 'Pasture', 'Woodcutters', 'Mines', 'Weavers', 'Smiths', 'Market halls', 'Schools'].map((n, i) => [String(i + 1), { name: n }])) } }
}

const BASE: [string, string, (p: Province, u: number) => number][] = [
  ['Class_Total', 'Population', (p, u) => 20 + 260 * u * u * u * (1.3 - Math.abs((p.lat ?? 0) - 30) / 80)], ['Class_Urban', 'Population', (_, u) => 1 + 24 * u ** 4], ['Class_Wealth', 'Population', (_, u) => 300 + 3500 * u * u], ['Prov_Income', 'Population', (_, u) => 10 + 160 * u * u],
  ['ProdT_Size', 'Production', (_, u) => 30 + 400 * u * u], ['ProdT_ProfitPerc', 'Production', (_, u) => -10 + 80 * u], ['TaxD_Total', 'Tax and administration', (_, u) => 1 + 14 * u * u], ['Prov_NOLoy', 'Estates and rights', (_, u) => 20 + 60 * u],
  ['Land_Size', 'Land and climate', (p, u) => (p.km2 / 1000) * (0.8 + 0.4 * u)], ['Land_Soil', 'Land and climate', (_, u) => 40 + 80 * u], ['Land_AvgTemp', 'Land and climate', p => 28 - Math.abs(p.lat ?? 0) * 0.55], ['Land_Rain', 'Land and climate', (_, u) => 200 + 1800 * u],
  ...GOODS.flatMap(([g], i): [string, string, (p: Province, u: number) => number][] => [[`TN_ProvPrc${g}`, 'Trade', (_, u) => 2 + i * 1.6 + 5 * u], [`TN_ProvDmnd${g}`, 'Trade', (_, u) => 4 + 30 * u], [`TN_ProvSply${g}`, 'Trade', (_, u) => 3 + 32 * u]]),
  ...[0, 1, 2].flatMap((s): [string, string, (p: Province, u: number) => number][] => [[`Prod_S${s}`, 'Production', (p, u) => 1 + Math.floor((s ? u : r(p.id, 3)) * 7.99)], [`Prod_S${s}Size`, 'Production', (_, u) => 5 + 90 * u], [`Prod_S${s}Income`, 'Production', (_, u) => 6 + 110 * u], [`Prod_S${s}Spend`, 'Production', (_, u) => 5 + 80 * u], [`Prod_S${s}Soph`, 'Production', (_, u) => 90 + 25 * u]]),
]
const SCRIPT = ['Demo_Demand', 'Demo_Supply', 'Demo_Price', 'Demo_Wages', 'Demo_Taxes', 'Demo_Growth'].map((d, i) => `# made-up script of the demo world\n${d} = {\n\tset_key = { lhs = Tmp_1 which = Class_Total }\n\tmultiply_key = { lhs = Tmp_1 value = ${0.1 + i * 0.05} }\n\tif = {\n\t\tlimit = { check_key = { lhs = Land_Soil value = ${50 + i * 5} } }\n\t\tchange_key = { lhs = Tmp_1 value = ${2 + i} } # good land\n\t}\n\tset_key = { lhs = ${['TN_ProvDmnd1', 'TN_ProvSply1', 'TN_ProvPrc1', 'Prov_Income', 'TaxD_Total', 'Class_Urban'][i]} which = Tmp_1 }\n}\n`).join('\n')

let made: Promise<Record<string, unknown>> | null = null
async function make(): Promise<Record<string, unknown>> {
  const c = cells(), s = world(c), n = c.length + 1, day = (d: number) => new Date(Date.UTC(2026, 5, 1) - d * 864e5).toISOString(), out: Record<string, unknown> = { 'static.json': s }
  out['map/provinces.png'] = URL.createObjectURL(await png(raster(c)))
  out['keys.json'] = BASE.map(([key, group]): KeyInfo => ({ key, group, scopes: ['province'], label: key.replace(/_/g, ' ') }))
  for (const [key, , f] of BASE) { const a = new Float32Array(n); for (const p of s.provinces) if (!p.sea && !p.wasteland) a[p.id] = f(p, 0.55 * (0.5 + 0.5 * Math.sin((p.x ?? 0) / 420 + (hash(key) % 7)) * Math.cos((p.y ?? 0) / 260 + (hash(key) % 5))) + 0.45 * r(p.id, hash(key))); out[`keys/${key}.f32`] = a.buffer }
  const lits: Literal[] = []; let def = ''
  SCRIPT.split('\n').forEach((l, i) => { const m = l.match(/^(\w+) = \{/); if (m) def = m[1]; for (const v of l.split('#')[0].matchAll(/value = (\d+(?:\.\d+)?)/g)) lits.push({ id: `demo.txt#${def}#${i}#1`, file: 'demo.txt', line: i + 1, def, stmt: l.trim(), value: +v[1], key: l.match(/lhs = (\w+)/)?.[1], used_by: 1 }) })
  out['literals.json'] = lits; out['src/demo.txt'] = SCRIPT
  const G = ['needs', 'prices', 'land'], T = ['Demand per head', 'Food from the land', 'Speed of prices', 'Wages', 'Tax rate', 'Growth of towns', 'Yield of good land', 'Stock kept back', 'Carrying cost']
  out['knobs.json'] = { groups: [{ id: 'needs', label: 'Needs', description: 'What people want.' }, { id: 'prices', label: 'Prices and money', description: 'How the market reacts.' }, { id: 'land', label: 'Land', description: 'What the ground gives.' }], knobs: T.map((label, i): Knob => { const v = +(0.1 + i * 0.07).toFixed(3), h = Array.from({ length: i % 5 }, (_, k) => ({ sha: `${hash(label + k).toString(16)}0`, date: day(k * 40), author: ['Ada', 'Bela', 'Edda'][k % 3], message: 'demo change', from: +(v * (0.7 + 0.1 * k)).toFixed(3), to: k ? +(v * (0.7 + 0.1 * (k - 1))).toFixed(3) : v })); return { id: `demo.${i}`, label, group: G[i % 3], description: 'A knob of the made-up demo world.', value: v, min: 0.01, max: +(v * 4).toFixed(2), step: 0.005, targets: [lits[i % lits.length].id], impact: 5 - (i % 5), edits: h.length, history: h, affects: [BASE[i][0]], available: true } }) }
  const goods = ['food', 'salt', 'fiber', 'fuel', 'raw', 'luxury'], col = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#bc8f8f']
  out['graphs.json'] = { graphs: ['Prices', 'Wealth', 'Demand', 'Supply', 'Wages', 'Population'].map((title, i) => ({ id: `demo_${i}${i ? '' : '_price'}`, title, page: 1, group: i < 3 ? 'Market' : 'People', unit: '', what: 'A graph of the demo world.', look: 'It should level out.', scale: 'linear', format: 'number', series: goods.slice(0, 6 - i).map((g, k) => ({ name: g, color: col[k], style: 'solid', entity: g })) })) }
  out['checks.json'] = { checks: ['Money stays constant', 'Prices settle', 'Nobody starves', 'No negative values'].map((label, i) => ({ id: `demo_check_${i}`, group: 'Demo', label, unit: '%', ok: [0, 5 + i], warn: [0, 10], why: 'An example of a check.' })) }
  const src = (id: string, kind: string, label: string, d: number, more = {}) => ({ id, kind, label, repo: 'MEIOU-and-Taxes/MEIOUandTaxes', sha: Array.from({ length: 5 }, (_, i) => hash(id + i).toString(16).padStart(8, '0')).join(''), date: day(d), author: ['Ada', 'Bela', 'Edda'][d % 3], subject: 'demo source', prepared: d < 2, warnings: [], ...more })
  out['sources.json'] = { items: [src('remote_branch:origin/v3.0-ProjectionFix', 'remote_branch', 'v3.0-ProjectionFix', 0), src('remote_branch:origin/v3.0-dev', 'remote_branch', 'v3.0-dev', 1), src('local_branch:work', 'local_branch', 'work', 2), src('pr:12', 'pr', '#12', 3, { base_sha: 'v3.0-dev', pr: { number: 12, title: 'Demo pull request', state: 'open', base: 'v3.0-dev', head: 'demo' } }), src('commit:demo', 'commit', 'demo', 4, { base_sha: 'v3.0-dev' })] }
  return out
}
/** The file of the made-up world, or undefined. */
export async function synthetic(file: string): Promise<unknown> { made ??= make(); return (await made)[file] }
