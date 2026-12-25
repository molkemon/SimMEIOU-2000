import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Api, KeyInfo, Run, StaticData, TableResult } from '../src/api/types'
import { overSeeds, unsetAsZero } from '../src/lib/combine'
import { parse } from '../src/lib/expr'
import { change, movers } from '../src/lib/movers'
import { type Names, whyNone } from '../src/lib/nomatch'
import { graphStyles, seriesStyle } from '../src/lib/palettes'

const asked: unknown[][] = []
const table = vi.fn<Api['table']>()
vi.mock('../src/api', () => ({ api: { table: (...a: Parameters<Api['table']>) => { asked.push(a); return table(...a) } } }))
vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => {} })
const { makeWorld, outcome, outcomes, sideOf } = await import('../src/state/data')
const { combined, plan } = await import('../src/state/series')

const N = NaN, P = (id: number, region: string, owner = 'AAA') => ({ id, name: `P${id}`, area: 'a', region, superregion: 's', continent: 'c', trade_node: 't', terrain: '', owner, culture: '', religion: '', sea: false, wasteland: false, x: 1, y: 1, lat: 1, lon: 1, km2: 10 })
const world = makeWorld({ provinces: [P(1, 'north'), P(2, 'north', 'BBB'), P(3, 'south')], countries: [{ tag: 'BBB', name: 'Bee', color: '#000000', capital: 2 }, { tag: 'AAA', name: 'Ay', color: '#ffffff', capital: 1 }], groups: { region: { south: { name: 'South' }, north: { name: 'North' } } } } as StaticData)
const keys = new Map<string, KeyInfo>(['Price', 'People', 'Dead'].map(key => [key, { key, scopes: ['province'], group: '' }]))
let n = 0
const run = (more: Partial<Run> = {}): Run => ({ id: `r${++n}`, name: 'r', ref: 'x', iters: 10, iter: 10, seed: 1, patches: [], overrides: [], finalise: true, author: '', created: '', state: 'done', pinned: false, tags: [], summary: {}, ...more })
const side = (r: Run) => sideOf(r, { iters: [5, 10], final: true, keys: { province: ['Price', 'People'], country: [], world: ['Log'] } })
const wait = () => new Promise(r => setTimeout(r, 0))
const ctx = (r: Run, scope: 'province' | 'region' | 'country' | 'whole', b?: Run) => ({ world, rows: scope === 'whole' ? world.whole : world.rows(scope), agg: null, sides: { a: side(r), ...(b && { b: side(b) }) }, iter: null, keys })
/** Answers like the server: groups ready made, one block of columns per seed when asked. */
const answers = (seeds: Record<string, number[]>[], ids: number[], names?: string[]) => table.mockImplementation(async (_r, _s, k, _i, how): Promise<TableResult> => {
  const use = how?.seeds ? seeds : [Object.fromEntries(Object.keys(seeds[0]).map(x => [x, [...overSeeds(seeds.map(s => s[x]))]]))]
  return { ids: Int32Array.from(ids), keys: k, cols: use.flatMap(s => k.map(x => Float32Array.from(s[x]))), ...(names && { names }) }
})
beforeEach(() => { asked.length = 0; table.mockReset() })

describe('values of a run', () => {
  it('takes the median last: a formula is worked out for every seed', async () => {
    const r = run({ seeds: [1, 2, 3] })
    answers([{ Price: [1, 8], People: [1, 4] }, { Price: [9, 8], People: [3, 2] }, { Price: [4, 8], People: [4, 1] }], [0, 1], ['north', 'south'])
    const c = ctx(r, 'region'), node = parse('Price / People')
    expect(outcome(node, 'A', c).loading).toBe(true); await wait()
    const v = outcome(node, 'A', c).values!
    expect(v[world.rows('region').index.get('north')!]).toBe(1)                 // median of 1, 3, 1 and not 4 / 3
    expect(v[world.rows('region').index.get('south')!]).toBe(4)
    expect(asked).toEqual([[r.id, 'region', ['Price', 'People'], undefined, { agg: null, seeds: true }]])
    expect(outcomes(node, 'A', c).seeds!.length).toBe(3)
  })
  it('asks for medians when a key stands alone, and for every seed when noise is judged', async () => {
    const r = run({ seeds: 2 }); answers([{ Price: [1, 2, 3] }, { Price: [3, 4, 5] }], [1, 2, 3])
    const c = ctx(r, 'province'); outcome(parse('Price'), 'A', c); await wait()
    expect([...outcome(parse('Price'), 'A', c).values!]).toEqual([2, 3, 4]); expect(asked[0][4]).toEqual({ agg: null, seeds: false })
    outcomes(parse('Price'), 'A', c); await wait(); expect(outcomes(parse('Price'), 'A', c).seeds!.map(s => [...s])).toEqual([[1, 2, 3], [3, 4, 5]])
  })
  it('lets the server combine provinces for countries and the world, and finds rows by name', async () => {
    const r = run(); answers([{ Price: [7, 5] }], [0, 1], ['AAA', 'BBB'])
    const c = ctx(r, 'country'); outcome(parse('Price'), 'A', c); await wait()
    const v = outcome(parse('Price'), 'A', c).values!, ix = world.rows('country').index
    expect([v[ix.get('AAA')!], v[ix.get('BBB')!]]).toEqual([7, 5]); expect(asked[0][1]).toBe('owner')
    const w = run(); answers([{ Price: [3] }], [0], ['world']); outcome(parse('Price'), 'A', ctx(w, 'whole')); await wait()
    expect([...outcome(parse('Price'), 'A', ctx(w, 'whole')).values!]).toEqual([3]); expect(asked.at(-1)![1]).toBe('everything')
  })
  it('goes seed by seed over two runs with the same dice, by medians otherwise', async () => {
    const seeds = [{ Price: [1, 1, 1] }, { Price: [2, 2, 2] }, { Price: [6, 6, 6] }]
    for (const [second, each] of [[{ seeds: [1, 2, 3] }, true], [{ seeds: [4, 5, 6] }, false]] as const) {
      const a = run({ seeds: [1, 2, 3] }), b = run({ seeds: [...second.seeds] }); answers(seeds, [1, 2, 3]); asked.length = 0
      const c = ctx(a, 'province', b); outcome(parse('B.Price / A.Price'), 'A', c); await wait()
      expect([...outcome(parse('B.Price / A.Price'), 'A', c).values!]).toEqual([1, 1, 1]); expect(asked.map(x => (x[4] as { seeds: boolean }).seeds)).toEqual([each, each])
    }
  })
  it('says when a key has no values instead of showing an empty map', async () => {
    const r = run(); answers([{ Dead: [N, N, N], Price: [1, 2, 3] }], [1, 2, 3])
    const c = ctx(r, 'province'); outcome(parse('Dead'), 'A', c); await wait()
    expect(outcome(parse('Dead'), 'A', c).error).toMatch(/Dead has no value anywhere/)
    outcome(parse('Price + Dead'), 'A', c); await wait(); expect([...outcome(parse('Price + Dead'), 'A', c).values!]).toEqual([1, 2, 3])
  })
})
describe('courses', () => {
  const S = side(run({ seeds: [1, 2, 3] }))
  it('plans what the server combines', () => {
    const p = (scope: 'world' | 'country' | 'region', expr: string) => plan({ side: S, scope, ids: [], expr }, keys)
    expect(p('world', 'Price / Log').ask).toEqual([{ scope: 'everything', keys: ['Price'] }, { scope: 'world', keys: ['Log'] }])
    expect([p('country', 'Price').ask[0].scope, p('region', 'Price').ask[0].scope]).toEqual(['owner', 'region']); expect(p('region', 'Log').error).toMatch(/whole world/); expect(p('world', 'sum(Price)').error).toMatch(/No course/)
  })
  it('puts the log and the provinces on common iterations, every seed by itself', () => {
    const s = { side: S, scope: 'world' as const, ids: [], expr: 'Price / Log' }, o = combined(s, plan(s, keys), [
      { iters: [5, 10], series: [{ key: 'Price', id: 'world', values: [], seeds: [[2, 8], [6, 8], [8, 8]] }] },
      { iters: [4, 5, 9, 10], series: [{ key: 'Log', id: null, values: [], seeds: [[0, 1, 0, 2], [0, 2, 0, 2], [0, 8, 0, 1]] }] }], world)
    expect(o.x).toEqual([5, 10]); expect([...o.byId.get('world')!]).toEqual([2, 4]); expect([...o.bands!.get('world')!.lo]).toEqual([1, 4]); expect([...o.bands!.get('world')!.hi]).toEqual([3, 8])
  })
})
describe('small rules', () => {
  it('median of the seeds that have a result', () => expect([...overSeeds([[1, N, 5], [3, N, N], [9, N, 7]])]).toEqual([3, N, 6]))
  it('not set is 0 beside a value, and nothing where nothing is set', () => { const a = Float64Array.of(1, N, N), b = Float64Array.of(N, 2, N); unsetAsZero([a, b]); expect([[...a], [...b]]).toEqual([[1, 0, N], [0, 2, N]]); const c = Float64Array.of(N); unsetAsZero([c]); expect(c[0]).toBeNaN() })
})
describe('movers', () => {
  // 0: a large place, 1: the strongest change, in the lowest quarter; 2: almost nothing; 3: nothing; 4 to 9: ordinary
  const a = [100, 2, 0.001, 0, 10, 11, 12, 13, 14, 15], b = [101, 8, 0.05, 4, 9, 11, 12, 13, 14, 15]
  it('shows the strongest change also where the value was small', () => {
    const m = movers(a, b, 'ratio'); expect(m.up.map(x => x.i)).toEqual([1, 0]); expect(m.up[0].d).toBe(3); expect(m.max).toBe(3); expect(m.down.map(x => x.i)).toEqual([4])
  })
  it('names what started from almost nothing or nothing, instead of leaving it out', () => { const m = movers(a, b, 'ratio'); expect([m.faint.map(x => x.i), m.faintTotal, m.born, m.bornTotal]).toEqual([[2], 1, [{ i: 3, d: 4 }], 1]) })
  it('needs none of that for differences, and hides what it is told to', () => { const m = movers(a, b, 'diff', i => i !== 1); expect(m.up.map(x => x.i)).toEqual([3, 0, 2]); expect(m.faintTotal + m.bornTotal).toBe(0) })
  it('keeps the direction below zero', () => { expect(change(-2, -1)).toBe(0.5); expect(change(4, 3)).toBe(-0.25); expect(change(0, 3)).toBeNaN() })
})
describe('a filter that finds nothing', () => {
  const l: Record<string, string[]> = { superregion: ['France', 'Iberia'], region: ['Burgundy', 'Lower Rhine'], area: ['Flanders'], name: ['Paris'], owner: ['FRA', 'ENG'], trade_node: ['France'], culture: ['Flemish'] }, names: Names = { of: f => l[f] ?? [], countries: [{ tag: 'FRA', name: 'France' }, { tag: 'SCO', name: 'Scotland' }] }
  it('knows what else is called so', () => {
    expect(whyNone('region = "France" and Land_Soil > 80', names)).toEqual({ text: 'No region is called France, but a superregion and a trade node are.', fix: 'superregion = "France" and Land_Soil > 80' })
    expect(whyNone('area = paris', names)).toEqual({ text: 'No area is called paris, but a province is.', fix: 'name = "Paris"' })
    expect(whyNone('owner = France', names).fix).toBe('owner = FRA'); expect(whyNone('owner = SCO', names).text).toMatch(/owns no province/); expect(whyNone('region = Scotland', names).fix).toBe('owner = SCO')
  })
  it('sees typing mistakes', () => { expect(whyNone('region = "Burgundi"', names).fix).toBe('region = "Burgundy"'); expect(whyNone('flandres', names)).toEqual({ text: 'Nothing is called “flandres”. Did you mean Flanders?', fix: 'Flanders' }); expect(whyNone('region = "Atlantis"', names).fix).toBeUndefined() })
  it('says when the conditions exclude each other', () => expect(whyNone('superregion = France and area = Flanders', names).text).toMatch(/same place/))
})
describe('lines of a graph', () => {
  const goods = ['Food', 'Salt', 'Fiber', 'Fuel', 'Raw', 'Timber', 'Exotics', 'Consumer', 'Military', 'Naval', 'Industrial', 'Luxury', 'Knowledge'], look = (s: { color: string; dash?: string }) => `${s.color}/${s.dash ?? ''}`
  it('never draws two alike', () => {
    for (const dark of [true, false]) {
      const s = goods.map(name => ({ name })), a = graphStyles(s, dark), b = graphStyles(s, dark, true); expect(new Set([...a, ...b].map(look)).size).toBe(26)
      const taxes = Array.from({ length: 15 }, (_, i) => ({ name: `T${i}`, style: i < 6 ? 'dashed' : 'solid' })); expect(new Set([...graphStyles(taxes, dark), ...graphStyles(taxes, dark, true)].map(look)).size).toBe(30)
      expect(new Set(Array.from({ length: 24 }, (_, i) => look(seriesStyle(i, dark)))).size).toBe(24)
    }
  })
  it('gives a good the same look in every graph', () => { const all = graphStyles(goods.map(name => ({ name })), true), some = graphStyles(['Salt', 'Exotic', 'Knowledge'].map(name => ({ name })), true); expect(some).toEqual([all[1], all[6], all[12]]) })
  it('keeps the dashes MEIOU drew', () => expect(graphStyles([{ name: 'Rural', style: 'dashed' }, { name: 'Urban', style: 'solid' }], true).map(s => s.dash)).toEqual(['8 6', undefined]))
})
