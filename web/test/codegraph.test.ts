import { describe, expect, it } from 'vitest'
import { type BuildMap, type RawCode, readCode } from '../src/lib/code'
import { around, beside, classEdges, dayOf, edgesAmong, exampleFor, find, fold, lanes, layered, madeFor, monthsIn, neighbours, reach, scriptGraph, scriptLinks, share, smooth, spread, stepEvents, systemFlows, way, whenRuns, yearly, yearSpans, yearSteps } from '../src/lib/codegraph'

const K = ['A_Size', 'A_Income', 'B_Price', 'Tmp_0']
const raw = (): RawCode => ({
  systems: [{ id: 'work', name: 'Work', text: '' }, { id: 'trade', name: 'Trade', text: '' }], sets: {}, build: null, cost: null,
  year: [{ id: 'jan', name: 'January', when: 'once a year', steps: [{ event: 'Pulse.1', day: '+1', name: 'One', text: '' }, { event: 'Pulse.2', day: '+1', name: 'Two', text: '' }, { event: 'Gone.1', name: 'Gone', text: '' }] }],
  files: [['work.txt', 'work', ''], ['trade.txt', 'trade', '']],
  items: [['Pulse.1', 'event', 0, 1, 'c', ''], ['Make', 'effect', 0, 9, 'p', ''], ['Sell', 'effect', 1, 1, 'p', ''], ['Show', 'effect', 1, 9, 'c', ''], ['Alone', 'effect', 1, 20, 'c', ''], ['Pulse.2', 'event', 1, 30, 'c', '']],
  keys: K.map((n, i) => [n, 'aa' + 'abcd'[i], i + 1, '', 0, 0, 0, n.replace('_', ': '), '']),
  classes: [
    { id: 'a', name: 'Workshop', system: 'work', scope: 'province', text: '', fields: [{ key: 'A', name: 'A', text: '', sets: [], keys: [[0], [1]] }], links: [{ to: 'b', kind: 'reads', text: 'prices' }] },
    { id: 'b', name: 'Market', system: 'trade', scope: 'province', text: '', fields: [{ key: 'B', name: 'B', text: '', sets: [], keys: [[2]] }], links: [{ to: 'a', kind: 'feeds' }, { to: 'gone', kind: 'has' }] },
    { id: 't', name: 'Helpers', system: 'work', scope: 'scratch', text: '', fields: [{ key: 'T', name: 'T', text: '', sets: [], keys: [[3]] }] },
  ],
  // Pulse.1 > Make > Sell, Pulse.2 > Show. Make writes A_Size and Tmp_0, Sell reads both and writes B_Price, Show reads B_Price and writes A_Income
  calls: [[0, 1, 1], [1, 2, 3], [5, 3, 1]],
  touch: [[1, 0, '=', 'p', 2], [1, 3, '=', 'p', 1], [2, 0, 'r', 'p', 1], [2, 3, 'r', 'p', 1], [2, 2, '*', 'p', 1], [3, 2, 'r', 'c', 1], [3, 1, '+', 'c', 1]],
})
const code = readCode(raw()), fn = (n: string) => code.fn.get(n)![0], key = (n: string) => code.key.get(n)!, cls = (n: string) => code.cls.get(n)!

describe('what hangs together', () => {
  it('counts keys that one system writes and another reads, without helpers', () => {
    const f = systemFlows(code).map(x => [x.from.id, x.to.id, x.keys.map(k => k.name).join(), x.calls.length])
    expect(f).toEqual([['work', 'trade', 'A_Size', 1]])
  })
  it('draws "A reads B" and "B feeds A" as one line with the numbers going from B to A', () => {
    const [e, ...rest] = classEdges(code)
    expect(rest).toHaveLength(0)
    expect([e.from.id, e.to.id, e.bond, e.links.length]).toEqual(['b', 'a', 'flow', 2])
  })
  it('finds links of classes in the functions', () => {
    expect([...scriptLinks(code).values()].map(l => `${l.from.id}>${l.to.id}:${l.fns.map(f => f.name)}`)).toEqual(['a>b:Sell', 'b>a:Show'])
    expect(edgesAmong(code, new Set(code.classes), 1)).toHaveLength(1)
    expect([...around(code, cls('a'), 1)].map(c => c.id)).toEqual(['a', 'b'])
  })
  it('puts what goes into a thing on the left and what comes out on the right', () => {
    const b = neighbours(key('B_Price')), rows = (id: string) => b.find(x => x.id === id)?.groups.flatMap(g => g.rows.map(r => ('name' in r.x ? r.x.name : ''))) ?? []
    expect([rows('wb'), rows('rb'), rows('src'), rows('dst')]).toEqual([['Sell'], ['Show'], ['Workshop'], ['Workshop']])
    const f = neighbours(fn('Sell'))
    expect(f.map(x => `${x.col}${x.id}${x.n}`)).toEqual(['-1r2', '-1in1', '1w1', '-2from1', '2for1'])
    expect(f.find(x => x.id === 'w')!.groups[0].rows[0].note).toBe('×')
  })
  it('finds the shortest way through calls, writes and reads, and none backwards', () => {
    const w = way(fn('Make'), key('A_Income'))!
    expect(w.length).toBe(4)
    expect(w.steps.map(s => s[0].name)).toEqual(['Make', 'Sell', 'B_Price', 'Show', 'A_Income'])
    expect(way(fn('Alone'), key('A_Income'))).toBeNull()
    expect(way(fn('Make'), fn('Make'))).toBeNull()
  })
  it('finds by script name first, then by words', () => {
    expect(find(code, 'a_size')[0].x.name).toBe('A_Size')
    expect(find(code, 'price b')[0].x.name).toBe('B_Price')
    expect(find(code, '')).toEqual([])
  })
})
describe('the year', () => {
  it('knows which steps get to a function or a key, and through what', () => {
    const [one, two, gone] = yearSteps(code), h = whenRuns(code, key('B_Price'))
    expect(gone.fn).toBeNull()
    expect(h.get(one)!.map(x => [x.how, x.via.map(f => f.name).join('>')])).toEqual([['writes', 'Pulse.1>Make>Sell']])
    expect(h.get(two)!.map(x => x.how)).toEqual(['reads'])
    expect(whenRuns(code, fn('Alone')).size).toBe(0)
    expect(whenRuns(code, fn('Sell')).get(one)![0].how).toBe('runs')
  })
  it('collects the classes of a step', () => {
    const r = reach(code, fn('Pulse.1'), stepEvents(code))
    expect([[...r.writes.keys()].map(c => c.id), [...r.reads.keys()].map(c => c.id)]).toEqual([['a', 'b'], ['a']])
  })
  it('reads months out of a text', () => {
    expect(monthsIn('every month')).toHaveLength(12)
    expect(monthsIn('2 January')).toEqual([0])
    expect(monthsIn('March to May')).toEqual([2, 3, 4])
    expect(monthsIn('once a game, it may happen on a march')).toEqual([2, 4])
    expect(monthsIn('at the start')).toEqual([])
  })
})
describe('layouts', () => {
  const box = (id: string, h = 40) => ({ id, w: 100, h }), hit = (a: { x: number; y: number; w: number; h: number }, b: typeof a) => a.x < b.x + b.w - 0.01 && b.x < a.x + a.w - 0.01 && a.y < b.y + b.h - 0.01 && b.y < a.y + a.h - 0.01
  it('lays out a graph with a circle: nothing overlaps, edges start and end at their boxes', () => {
    const ids = 'abcdefghij'.split(''), edges = [['a', 'b'], ['b', 'c'], ['c', 'a'], ['a', 'd'], ['d', 'e'], ['a', 'e'], ['f', 'e'], ['g', 'h']].map(([from, to]) => ({ from, to })), d = layered(ids.map((x, i) => box(x, 30 + i * 9)), edges)
    const n = [...d.nodes.values()]
    expect(n).toHaveLength(10)
    for (let i = 0; i < n.length; i++) for (let j = i + 1; j < n.length; j++) expect(hit(n[i], n[j]), `${n[i].id} ${n[j].id}`).toBe(false)
    for (const w of d.wires) {
      const a = d.nodes.get(edges[w.i].from)!, b = d.nodes.get(edges[w.i].to)!, [x, y] = w.pts[0], [u, v] = w.pts[w.pts.length - 1]
      expect(Math.min(Math.abs(x - a.x), Math.abs(x - a.x - a.w))).toBeLessThan(0.01); expect(y).toBeGreaterThan(a.y); expect(y).toBeLessThan(a.y + a.h)
      expect(Math.min(Math.abs(u - b.x), Math.abs(u - b.x - b.w))).toBeLessThan(0.01); expect(v).toBeGreaterThan(b.y); expect(v).toBeLessThan(b.y + b.h)
    }
    for (const p of n) { expect(p.x).toBeGreaterThanOrEqual(-0.01); expect(p.y).toBeGreaterThanOrEqual(-0.01); expect(p.x + p.w).toBeLessThanOrEqual(d.w + 0.01); expect(p.y + p.h).toBeLessThanOrEqual(d.h + 0.01) }
    expect(layered([], []).nodes.size).toBe(0)
  })
  it('splits a column that would be too high', () => {
    const l = Array.from({ length: 12 }, (_, i) => `n${i}`), e = l.map(to => ({ from: 'm', to })), high = layered([box('m'), ...l.map(x => box(x))], e), low = layered([box('m'), ...l.map(x => box(x))], e, { tall: 300 })
    expect(low.h).toBeLessThan(high.h); expect(low.w).toBeGreaterThan(high.w)
  })
  it('keeps order and distance when it spreads', () => {
    expect(spread([5, 5, 20], [1, 1, 1], () => 4)).toEqual([3, 7, 20])
  })
  it('places every class once in its lane', () => {
    const p = lanes([[{ id: 'province', classes: [cls('a'), cls('b')] }], [{ id: 'world', classes: [] }, { id: 'scratch', classes: [cls('t')] }]], 700, { cw: 200, ch: 25, gap: 10, head: 30, title: 20, pad: 10 })
    expect(p.groups.flatMap(g => g.classes.map(c => c.cls.id)).sort()).toEqual(['a', 'b', 't'])
    expect(p.lanes.map(l => l.id)).toEqual(['province', 'scratch'])
  })
  it('folds long lists into the room there is, and shows all of an opened one', () => {
    const g = neighbours(fn('Sell')).find(b => b.id === 'r')!.groups[0], big = { ...g, id: 'big', rows: Array.from({ length: 30 }, (_, i) => ({ ...g.rows[0], id: `r${i}` })) }, o = { row: () => 20, head: 20, more: 20 }
    const f = fold([big], 200, new Set(), o)
    expect(f.shown[0].show).toBe(8)
    expect(fold([big], 200, new Set(['big']), o).shown[0].show).toBe(30)
    expect(fold([big, { ...big, id: 'b2' }, { ...big, id: 'b3' }], 120, new Set(), o)).toMatchObject({ groups: 1, rows: 30 })
    expect(share([50, 400, 400], 450)).toEqual([50, 200, 200])
  })
  it('writes a line', () => { expect(smooth([[0, 0], [10, 0], [30, 20]])).toBe('M0.0 0.0L10.0 0.0C20.0 0.0 20.0 20.0 30.0 20.0') })
})
describe('the build', () => {
  it('fills patterns with a key', () => {
    const k = { name: 'SF_Total', code: 'aaq', format: '4:2 4:2:3 4:3 +1:3' }
    expect(madeFor('<op>_key_value_<key>', k)).toHaveLength(5)
    expect(madeFor('GV<digits><decimals>_<key>', k)).toEqual(['GV43_SF_Total'])
    expect(madeFor('GVP<digits><decimals>_<key>', k)).toEqual(['GVP13_SF_Total'])
    expect(madeFor('GV<digits><decimals><width>_<key>', k)).toEqual(['GV423_SF_Total'])
    expect(madeFor('<code>: "<Key name>"', k)).toEqual(['aaq: "SF Total"'])
    expect(madeFor('pin_<province>', k)).toEqual([])
    expect(exampleFor('SF_Total 4:3 -> [GV43_SF_Total]', { name: 'X_Y', code: 'abc' })).toBe('X_Y 4:3 -> [GV43_X_Y]')
  })
  it('links scripts by their files, but not by whole folders', () => {
    const s = (id: string, reads: string[], writes: string[]) => ({ id, file: `${id}.py`, name: id, group: 'keys', text: '', state: 'in use', reads, writes }), b = { scripts: [s('one', ['*.txt'], ['a.txt']), s('two', ['a.txt'], ['*.txt']), s('three', ['*.txt'], [])], steps: [], generated: [], families: [] } as BuildMap
    expect(scriptGraph(b, 'one').boxes.map(x => x.id)).toEqual(['script:one', 'file:*.txt:-1', 'file:a.txt:1', 'script:two'])
    expect(scriptGraph(b, 'nobody').boxes).toEqual([])
  })
})

describe('the calendar', () => {
  const part = (id: string, name: string, when: string) => ({ id, name, when, steps: [] })
  it('puts the parts in the order of a year', () => {
    const l = yearSpans([part('start', 'Start of a new game', 'once'), part('month', 'Every month: at once', 'on the 1st of every month'), part('jan', 'January: the census', 'once a year, 2 to 7 January'), part('year2', 'Every 2 years', 'every 2nd year'), part('events', 'When something happens', 'on the same day'), part('sim', 'The start simulation', 'by hand')])
    expect(l.map(s => s.id)).toEqual(['start', 'jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec', 'month', 'rarer', 'events'])
    expect(l[0].parts.map(p => p.id)).toEqual(['start', 'sim']); expect(l[2].parts).toEqual([])
  })
  it('says a day in words', () => { const jan = part('jan', 'January', 'once a year'), m = part('month', 'Every month', ''), e = part('events', 'Things', ''); expect([dayOf(jan, '+1'), dayOf(m, '+0'), dayOf(m, '+1'), dayOf(e, '+0'), dayOf(e, '+3'), dayOf(e, 'window'), dayOf(e, undefined)]).toEqual(['2 Jan', '1st', '2nd', 'at once', '+3 days', 'window', '']) })
  it('adds up yearly times only, and says when one was not measured', () => {
    const r = raw(); r.cost = { items: { 0: { total: 40, how: 'measured' }, 5: { total: 105_000, per: 'run', how: 'estimated' } } }
    expect(yearly(yearSteps(readCode(r)))).toEqual({ ms: 40, sure: true }); r.cost.items[5] = { total: 2, how: 'counted' }; expect(yearly(yearSteps(readCode(r)))).toEqual({ ms: 42, sure: false })
  })
  it('goes from box to box with the arrow keys', () => { const b = (x: number, y: number) => ({ x, y, w: 10, h: 10 }), l = [b(0, 0), b(20, 0), b(0, 20), b(22, 21)]; expect(beside(l, l[0], 'ArrowRight')).toBe(l[1]); expect(beside(l, l[0], 'ArrowDown')).toBe(l[2]); expect(beside(l, l[2], 'ArrowRight')).toBe(l[3]); expect(beside(l, l[0], 'ArrowUp')).toBeNull(); expect(beside(l, l[0], 'x')).toBeNull() })
})
