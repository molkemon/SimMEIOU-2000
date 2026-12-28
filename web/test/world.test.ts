import { describe, expect, it, vi } from 'vitest'
import type { Knob, SourceDiff, WorldItem } from '../src/api/types'
import { parse, refs } from '../src/lib/expr'
import { needs, PRESETS, TOPICS, VALUES } from '../src/lib/keys'
import { decodePng } from '../src/lib/png'
import { encodePng, quantise } from '../src/lib/pngout'
import { flat, others, SECTIONS, WORLD_LINES } from '../src/lib/world'
import { delta, wrap } from '../src/views/compare/infographic'

vi.mock('../src/api', () => ({ api: {} }))
vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => {} })
const { changesOf } = await import('../src/state/versions')

const item = (key: string, a: number, b: number, signal: WorldItem['signal'] = 'clear'): WorldItem => ({ key, a, b, diff: b - a, rel: a ? (b - a) / Math.abs(a) : null, signal })

describe('the lines of the comparison', () => {
  const all = SECTIONS.flatMap(s => flat(s.lines))
  it('have ids of their own and formulas that can be read', () => {
    expect(new Set(all.map(l => l.id)).size).toBe(all.length)
    for (const l of all) { expect(!!l.expr !== !!l.log).toBe(true); if (l.expr) expect(refs(parse(l.expr)).length).toBeGreaterThan(0) }
  })
  it('know the reach of the state, and which keys it needs', () => {
    expect(['ce', 'autonomy'].map(id => all.find(l => l.id === id)?.expr)).toEqual(['pv_ce', 'local_autonomy'])
    expect(needs('100 - pv_ce + local_autonomy * Class_Total / mean(km2)')).toEqual(['pv_ce', 'local_autonomy', 'Class_Total'])
    expect(PRESETS.filter(p => ['ce', 'autonomy'].includes(p.id)).map(p => p.needs)).toEqual([['pv_ce'], ['local_autonomy']])
  })
  it('never take the fund for infrastructure for savings', () => expect(WORLD_LINES.some(l => l.expr!.includes('Class_Wealth'))).toBe(false))
})
describe('what else changed the most', () => {
  it('takes clear changes, the largest first', () => expect(others([item('Gold Income', 100, 110), item('Salt Demand', 100, 50), item('Fuel Demand', 100, 300, 'noise')]).map(o => o.key)).toEqual(['Salt Demand', 'Gold Income']))
  it('leaves out what stands above, what is nearly nothing, and bookkeeping', () => expect(others([item('Total Wealth', 1, 9), item('Paris Food Price', 1, 9), item('Venice commercial size', 1, 9), item('BUTax Special', 0.1, 0.9), item('Prod Leak Test', 1, 9), item('WealthChange Gold', 1, 9), item('Global Salt Price', 1, 9)])).toEqual([]))
  it('lets one value speak for its kind, and says the same thing once', () => {
    const o = others([item('SEA Food R Direct', 4, 16), item('India Food R Direct', 29, 102), item('Asia Food R Direct', 27, 9), item('Gold Income', 2, 3), item('Bureau Gold', 2, 3)])
    expect(o.map(x => [x.key, x.more])).toEqual([['SEA Food R Direct', 1], ['Asia Food R Direct', 0], ['Gold Income', 0]])
  })
})
describe('what a version has changed', () => {
  const knob = (id: string, targets: string[], more: Partial<Knob> = {}): Knob => ({ id, label: id, group: '', description: '', value: 1, min: 0, max: 9, step: 1, targets, edits: 0, history: [], affects: [], impact: 1, ...more })
  const diff: SourceDiff = { files: ['common/a.txt', 'events/00-POP_Init-0.txt'], script_changes: false, literals: [{ id: 'w1', from: 2, to: 3 }, { id: 'w2', from: 2, to: 3 }, { id: 's1', from: 1, to: 2 }, { id: 's2', from: 4, to: 8 }, { id: 'p1', from: 1, to: 5 }, { id: 'x', from: 7, to: 8 }, { id: 'n', from: null, to: 1 }] }
  const c = changesOf(diff, [knob('wheat', ['w1', 'w2'], { impact: 5 }), knob('all', ['s1', 's2'], { mode: 'scale', impact: 4 }), knob('part', ['p1', 'p2'], { mode: 'scale' }), knob('same', ['q']), knob('gone', ['w1'], { available: false })])
  it('names the knobs with old and new value, a factor, or how many numbers moved', () => expect(c.knobs.map(k => [k.knob.id, k.from, k.to, k.factor, k.count])).toEqual([['wheat', 2, 3, undefined, 2], ['all', undefined, undefined, 2, 2], ['part', undefined, undefined, undefined, 1]]))
  it('keeps the numbers no knob stands for, and forgets the files of a sim', () => { expect(c.rest.map(l => l.id)).toEqual(['x']); expect([c.total, c.added, c.gone, c.files]).toEqual([6, 1, 0, ['common/a.txt']]) })
})
describe('the picture', () => {
  it('writes the change in few words', () => {
    const f = (a: number, b: number, unit?: string) => delta({ label: '', a, b, p: (b - a) / a, unit })
    expect([f(100, 92.4), f(100, 150), f(100, 100.01), f(50, 52, '%')]).toEqual(['−7.6 %', '+50 %', '±0 %', '+2 pts'])
    expect(delta({ label: '', a: 0, b: 2, p: NaN })).toBe('new')
  })
  it('breaks a long title and keeps every word', () => { const l = wrap(s => s.length, 'one two three four five', 9, 2); expect(l).toEqual(['one two', 'three four five']) })
  it('keeps few colours exactly and reads back the same', async () => {
    const w = 40, h = 3, px = new Uint8ClampedArray(w * h * 4).map((_, i) => (i % 4 === 3 ? 255 : (i >> 2) % 7 * 30 + (i % 4)))
    const r = await decodePng(await (await encodePng(w, h, px)).arrayBuffer())
    expect([r.width, r.height]).toEqual([w, h])
    for (let i = 0; i < w * h; i++) expect([...r.data.slice(i * r.channels, i * r.channels + 3)]).toEqual([...px.slice(i * 4, i * 4 + 3)])
  })
  it('stays close to the colours when there are too many', () => {
    const n = 4096, px = new Uint8ClampedArray(n * 4).map((_, i) => (i % 4 === 3 ? 255 : i % 4 === 0 ? (i >> 2) & 255 : i % 4 === 1 ? ((i >> 2) * 7) & 255 : (i >> 8) & 255)), q = quantise(px)
    expect(q.palette.length).toBeLessThanOrEqual(768)
    let err = 0
    for (let i = 0; i < n; i++) for (let k = 0; k < 3; k++) err += Math.abs(px[i * 4 + k] - q.palette[q.index[i] * 3 + k])
    expect(err / n / 3).toBeLessThan(14)
  })
})

describe('topics of the map', () => {
  it('hold every ready made value once, with a name of its own', () => {
    const all = TOPICS.flatMap(t => t.values)
    expect(new Set(all.map(v => v.expr)).size).toBe(all.length)
    expect(new Set(VALUES.map(v => v.label)).size).toBe(VALUES.length)
    expect(PRESETS.filter(p => !all.some(v => v.expr === p.expr)).map(p => p.id)).toEqual([])
    for (const t of TOPICS) expect(t.values.length, t.name).toBeLessThan(14)
  })
})
