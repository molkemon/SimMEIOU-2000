import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it, vi } from 'vitest'
import type { Knob, Literal, Run } from '../src/api/types'
import { markBeside, markOf, newlyWrong } from '../src/lib/checks'
import { axis, fmt, scaled, steady } from '../src/lib/format'
import { type Block, type Inline, markdown } from '../src/lib/markdown'
import { movedBy, numberName, targetName } from '../src/lib/number'
import { graphStyles, SERIES } from '../src/lib/palettes'
import { best, points, rankOf, wanted } from '../src/lib/search'

vi.mock('../src/api', () => ({ api: {} }))
vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => {} })
const { referenceFor } = await import('../src/state/ensemble')

describe('search', () => {
  it('puts the name that was typed first', () => {
    const l = ['Mexico Basin', 'New Mexico', 'Mexico'].map(n => ({ n }))
    expect(best(l, x => [x.n], 'mexico', 5).map(o => o.x.n)).toEqual(['Mexico', 'Mexico Basin', 'New Mexico'])
    expect(rankOf('295', ['Moskva', '295'])).toBe(0); expect(rankOf('nanking', ['Yingtian', 'Nanjing'])).toBe(0)
  })
  it('does not find “eat” in “wheat”, but what people eat', () => {
    const w = wanted('peasants eat less')
    expect(points(w, 'Wheat: yield', 'Food a perfect field gives per season. Creates more.')).toBe(0)
    expect(points(w, 'Peasants: food grown for themselves', 'Share of their food need')).toBeGreaterThan(0)
    expect(points(wanted('consumption'), 'Commoners: demand per head', '')).toBeGreaterThan(0)
    expect(points(wanted('wheat yield'), 'Wheat: yield', '')).toBeGreaterThan(points(wanted('wheat yield'), 'Wheat: hands needed', 'lower yield'))
  })
})
describe('numbers and units', () => {
  it('writes thousands of thousands as millions, with the range in the same unit', () => {
    const u = scaled([45000, 20000, 90000], 'thousand', 3)
    expect([u.f(45000), u.f(20000), u.f(90000), u.unit]).toEqual(['45', '20', '90', 'million'])
    expect(scaled([419600], 'thousand').unit).toBe('million'); expect(scaled([0.5], 'thousand')).toMatchObject({ unit: 'people' }); expect(scaled([12.3], '¤').f(12.3)).toBe('12.3')
  })
  it('never labels two lines of an axis the same', () => { const t = [201.95, 202, 202.05], f = axis(t); expect(new Set(t.map(f)).size).toBe(3); expect(fmt(t[0])).toBe(fmt(t[1])) })
  it('does not draw a tiny difference over the whole height', () => { const [lo, hi] = steady(5.77, 5.7701, 0.02); expect(hi - lo).toBeCloseTo(0.1154, 3); expect(steady(1, 2)).toEqual([1, 2]) })
})
describe('names of script numbers', () => {
  const lit = (id: string, more: Partial<Literal> = {}): Literal => ({ id, file: 'common/scripted_effects/SYS-Land.txt', line: 570, def: 'Land_CalcCrops', stmt: '', value: 2.6, used_by: 1, ...more })
  it('says what happens to which key', () => {
    const id = 'common/scripted_effects/SYS-Land.txt#Land_CalcCrops#if.multiply_key.value#0'
    expect(numberName(id, lit(id, { key: 'Land_Wheat' }))).toMatchObject({ name: 'Land_Wheat ×', place: 'Land_CalcCrops, SYS-Land.txt:570' })
    expect(numberName('a/SYS-TN_Misc.txt#TN_GetDmndAll#TN_GetDmnd.FoodMult#0').name).toBe('TN_GetDmnd: FoodMult')
    const call = 'a/SYS-TN_Misc.txt#TN_GetDmndAll#TN_GetDmnd.FoodMult#0', temp = 'events/00-Province_Setup.txt#distance_calc.1#immediate.7.set_key.value#9'
    expect(numberName(call, lit(call, { key: 'FoodMult', of: 'SF' })).name).toBe('TN_GetDmnd peasants: FoodMult')
    expect(numberName(temp, lit(temp, { key: 'Land_AvgTemp' }))).toMatchObject({ name: 'Land_AvgTemp =', place: expect.stringMatching(/^province 7, distance_calc.1, /) })
  })
  it('knows which knob moves a number and what it becomes', () => {
    const k = { id: 'w', label: 'Wheat: yield', value: 2.6, mode: 'set', targets: ['x', 'y'] } as unknown as Knob, m = movedBy([k], { w: { op: 'set', value: 3.2 } })
    expect(m.get('y')!.value(2.6)).toBe(3.2); expect(movedBy([k], { w: { op: 'scale', value: 1.1 } }).get('x')!.value(2.6)).toBe(2.86); expect(targetName('w', [k], new Map())).toMatchObject({ label: 'Wheat: yield', was: 2.6 })
  })
})
describe('the measure of the dice', () => {
  const run = (id: string, o: Partial<Run>): Run => ({ id, name: id, ref: 'dev', iters: 350, seed: 1, patches: null, overrides: [], finalise: true, author: 'x', created: '2026-01-01', state: 'done', iter: 350, pinned: false, tags: [], summary: {}, ...o })
  const a = run('a', {}), b = run('b', {}), many = { ensemble: true, members: { total: 4 } }
  it('never borrows from a run with changed numbers, and does not change when another one is added', () => {
    const base = run('base', { ...many, created: '2026-01-02' }), changed = run('changed', { ...many, overrides: [{ target: 'k', op: 'set', value: 1 }] }), later = run('later', { ...many, created: '2026-02-01' }), far = run('far', { ...many, ref: 'other', created: '2025-01-01' }), short = run('short', { ...many, iters: 60, created: '2025-01-01' })
    expect(referenceFor(a, b, [changed])).toBeUndefined()
    expect(referenceFor(a, b, [far, short, changed, base])?.id).toBe('base'); expect(referenceFor(a, b, [later, far, changed, base])?.id).toBe('base')
    expect(referenceFor(run('s', many), b, [base])?.id).toBe('s'); expect(referenceFor(a, b, [base], far)?.id).toBe('far')
  })
})
describe('lines that somebody could confuse', () => it('never share a pattern', () => {
  const goods = ['food', 'salt', 'fib', 'fuel', 'raw', 'timber', 'exotic', 'consumer', 'military', 'naval', 'industrial', 'luxury', 'knowledge'].map(name => ({ name })), s = graphStyles(goods, true), col = (i: number) => SERIES.findIndex(c => c[0] === s[i].color)
  // pairs that red-green blindness or a quick look mixes up (checked against all pairs of the palette)
  for (const [p, q] of [[0, 6], [1, 3], [1, 5], [1, 7], [2, 4], [2, 7], [3, 5], [4, 7], [5, 7]]) for (let i = 0; i < 13; i++) for (let j = 0; j < 13; j++) if (i !== j && col(i) === p && col(j) === q && i < 8 && j < 8) expect(s[i].dash).not.toBe(s[j].dash)
}))

describe('the explanations in the app', () => {
  const dir = join(import.meta.dirname, '../../wiki'), pages = readdirSync(dir).filter(f => f.endsWith('.md'))
  const links = (l: Inline[]): string[] => l.flatMap(x => (typeof x === 'string' ? [] : x.t === 'img' ? [x.src] : x.t === 'a' ? [x.to, ...links(x.of)] : links(x.of))), all = (b: Block[]): string[] => b.flatMap(x => (x.t === 'pre' ? [] : x.t === 'table' ? [...x.head, ...x.rows.flat()].flatMap(links) : x.t === 'ul' || x.t === 'ol' ? x.items.flatMap(i => [...links(i.of), ...all(i.sub)]) : links((x as { of: Inline[] }).of)))
  it('reads every page, and every link and picture is there', () => {
    expect(pages.length).toBeGreaterThan(15)
    for (const p of pages) {
      const text = readFileSync(join(dir, p), 'utf8'), b = markdown(text)
      expect(b.length, p).toBeGreaterThan(0)
      for (const to of all(b)) { if (/^[\w-]+\.md/.test(to)) expect(pages, `${p}: ${to}`).toContain(to.split('#')[0]); if (to.startsWith('images/')) expect(readdirSync(join(dir, 'images')), `${p}: ${to}`).toContain(to.slice(7)) }
      const plain = JSON.stringify(b); expect(plain.match(/\]\(/), p).toBeNull(); expect(plain.match(/\*\*/), p).toBeNull()
    }
  })
  it('opens only pages that exist', () => {
    const src = join(import.meta.dirname, '../src'), files = readdirSync(src, { recursive: true, encoding: 'utf8' }).filter(f => f.endsWith('.tsx'))
    for (const f of files) for (const m of readFileSync(join(src, f), 'utf8').matchAll(/(?:HelpLink page="|explain\(')([^"']+)/g)) expect(pages, f).toContain(`${m[1]}.md`)
  })
  it('knows lists in lists, code and tables', () => {
    const b = markdown('# T\n\n1. one\n   more\n   - sub `x`\n2. two\n\n```\na | b\n```\n\n| a | b |\n|---|---|\n| *i* | [l](Home.md) |\n')
    expect(b.map(x => x.t)).toEqual(['h', 'ol', 'pre', 'table']); const ol = b[1] as Extract<Block, { t: 'ol' | 'ul' }>; expect(ol.items.length).toBe(2); expect(ol.items[0].sub[0].t).toBe('ul')
  })
})

describe('checks of short runs', () => it('are too early to judge, unless a run of the same length is inside the range', () => {
  const c = (id: string, status: 'ok' | 'bad', early = true) => ({ id, label: id, status, value: 1, early })
  expect(markOf(c('x', 'bad'))).toBe('early'); expect(markOf(c('x', 'bad', false))).toBe('bad'); expect(markOf(c('x', 'ok'))).toBe('ok')
  expect(markBeside(c('x', 'bad'), c('x', 'ok'), true)).toBe('bad'); expect(markBeside(c('x', 'bad'), c('x', 'ok'), false)).toBe('early'); expect(markBeside(c('x', 'bad'), c('x', 'bad'), true)).toBe('early')
  expect(newlyWrong([c('x', 'bad'), c('y', 'bad'), c('z', 'ok')], [c('x', 'ok'), c('y', 'bad'), c('z', 'bad')], true).map(x => x.id)).toEqual(['x'])
}))
