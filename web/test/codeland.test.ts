import { describe, expect, it } from 'vitest'
import { type RawCode, readCode } from '../src/lib/code'
import { systemFlows } from '../src/lib/codegraph'
import { breakName, bundles, cells, COAST, eyeOn, flight, hold, home, kindAt, type Land, landOf, markAt, markR, namesOf, placeOf, readEye, ROW, seaWay, strongest, tiesOf, writeEye, zoomAt } from '../src/lib/codeland'

/** Three parts with files of many sizes, two classes, and somebody who calls, writes and reads. more: functions added to the first file. */
const raw = (more = 0): RawCode => {
  const files: RawCode['files'] = Array.from({ length: 40 }, (_, i) => [`common/f${i}.txt`, ['work', 'trade', 'far'][i % 3], '']), items: RawCode['items'] = [], keys = Array.from({ length: 70 }, (_, i) => `K_${i}`)
  files.forEach((_, f) => { for (let i = 0; i < 2 + ((f * 7) % 31); i++) items.push([`Do_Something_${f}_${i}`, ['effect', 'trigger', 'event', 'text'][(f + (i > 9 ? 1 : 0)) % 4], f, i + 1, 'c', '']) })
  for (let i = 0; i < more; i++) items.push([`Late_${i}`, 'effect', 0, 900 + i, 'c', ''])
  return {
    systems: ['work', 'trade', 'far'].map(id => ({ id, name: `Part ${id}`, text: '' })), sets: {}, build: null, cost: null, year: [], files, items, keys: keys.map((n, i) => [n, `a${i}`, i + 1, '', 0, 0, 0, `Key: number ${i}`, '']),
    classes: [{ id: 'a', name: 'Shop', system: 'work', scope: 'province', text: '', fields: [{ key: 'K', name: 'K', text: '', sets: [], keys: keys.slice(0, 60).map((_, i) => [i]) }] }, { id: 'b', name: 'Market', system: 'trade', scope: 'province', text: '', fields: [{ key: 'K', name: 'K', text: '', sets: [], keys: keys.slice(60).map((_, i) => [60 + i]) }] }],
    calls: [[0, 1, 1], [0, 2, 3], [5, 0, 1]], touch: [[0, 0, '=', 'c', 1], [0, 61, 'r', 'c', 2], [3, 0, 'r', 'c', 1], [4, 0, 'r', 'c', 1]],
  }
}
const code = readCode(raw()), land = landOf(code), width = (s: string) => s.length * 6
const at = (l: Land, name: string) => { const m = l.marks.findIndex(x => x.name === name); return [l.x[m], l.y[m]] }

describe('the map of the code', () => {
  it('gives every function and key a place of its own', () => {
    expect(land.marks).toHaveLength(code.fns.length + 70); expect(new Set(land.marks).size).toBe(land.marks.length)
    for (const p of land.plots) for (const q of land.plots) if (p.i < q.i) expect(Math.hypot(p.x - q.x, p.y - q.y)).toBeGreaterThan(p.r + q.r)
    for (const s of land.isles) for (const q of land.isles) if (s.i < q.i) expect(Math.hypot(s.x - q.x, s.y - q.y)).toBeGreaterThan(s.r + q.r + COAST * 2)
    for (const p of land.plots) for (let i = p.from; i < p.from + p.n; i++) expect(Math.hypot(land.x[i] - p.x, land.y[i] - p.y)).toBeLessThan(p.r)
  })
  it('is the same map every time', () => { const b = landOf(readCode(raw())); expect([...b.x]).toEqual([...land.x]); expect([...b.y]).toEqual([...land.y]) })
  it('moves little when a function is added', () => {
    const b = landOf(readCode(raw(1))), d = land.marks.map(m => { const [x, y] = at(land, m.name), [u, v] = at(b, m.name); return Math.hypot(x - u, y - v) }).sort((x, y) => x - y)
    expect(b.marks).toHaveLength(land.marks.length + 1); expect(d[Math.floor(d.length * 0.6)]).toBeLessThan(3)
  })
  it('changes one place of a field for one function more', () => { for (const n of [7, 30, 200]) { const a = cells(n), b = cells(n + 1); if (a.cx === b.cx && a.cy === b.cy) { const on = new Set(b.at.keys()); expect([...a.at.keys()].every(k => on.has(k))).toBe(true) } } })
  it('puts the kinds of a file one after the other', () => { for (const p of land.plots) for (let i = p.from + 1; i < p.from + p.n; i++) expect(kindAt(land.marks[i])).toBeGreaterThanOrEqual(kindAt(land.marks[i - 1])) })
  it('finds what lies under the pointer', () => {
    land.marks.forEach((_, i) => { expect(markAt(land, land.x[i], land.y[i])).toBe(i); expect(markAt(land, land.x[i] + 0.3, land.y[i] - 0.2)).toBe(i) })
    expect(markAt(land, land.w, land.h)).toBe(-1); expect(placeOf(land, code.fns[3])).toMatchObject({ mark: land.fnAt[3] }); expect(placeOf(land, code.cls.get('b')!)!.plot.n).toBe(10)
  })
  it('shows names that never touch a mark or another name, and none goes away again', () => {
    for (const p of land.plots) {
      const n = namesOf(land, p, width), g = cells(p.n)
      for (const k of [50, 70, 100, 170]) n.forEach((a, i) => {
        if (a.from > k) return
        expect(markR(k) + a.lines.length * ROW).toBeLessThan((Math.sqrt(3) / 2) * k - markR(k))
        n.forEach((b, j) => { if (j > i && b.from <= k && g.row[i] === g.row[j]) expect(Math.abs(g.x[i] - g.x[j]) * k).toBeGreaterThanOrEqual((a.w + b.w) / 2) })
      })
    }
  })
  it('breaks names at their joints', () => { expect(breakName('TN_DoTradeAfterHelper', width, 80).join('')).toBe('TN_DoTradeAfterHelper'); expect(breakName('Short', width)).toEqual(['Short']) })
})

describe('what hangs together', () => {
  it('knows the direction of a line', () => {
    const of = (x: Parameters<typeof tiesOf>[1]) => tiesOf(land, x).map(t => `${land.marks[t.at].name} ${t.tone} ${t.out ? 'out' : 'in'}`).sort()
    expect(of(code.fns[0])).toEqual([`${code.fns[1].name} call out`, `${code.fns[2].name} call out`, `${code.fns[5].name} call in`, 'K_0 write out', 'K_61 read in'].sort())
    expect(of(code.key.get('K_0')!)).toEqual([`${code.fns[0].name} write in`, `${code.fns[3].name} read out`, `${code.fns[4].name} read out`].sort())
  })
  it('makes one line of those that go to the same place', () => { const b = bundles(tiesOf(land, code.key.get('K_0')!), m => land.plots[land.plotOf[m]].isle); expect(b.filter(x => x.out).reduce((n, x) => n + x.n, 0)).toBe(2) })
  it('leads flows around the parts they do not belong to', () => {
    for (const a of land.isles) for (const b of land.isles) if (a !== b) { const w = seaWay(land, a, b); expect(w.length).toBeGreaterThan(3); for (let i = 0; i < w.length; i += 2) for (const s of land.isles) if (s !== a && s !== b) expect(s.plots.every(p => Math.hypot(p.x - w[i], p.y - w[i + 1]) > p.r + 1)).toBe(true) }
  })
  it('draws the strongest flows and at least one for every part', () => {
    const s = code.systems, l = [{ from: s[0], to: s[1], n: 9 }, { from: s[1], to: s[0], n: 8 }, { from: s[2], to: s[0], n: 1 }, { from: s[0], to: s[2], n: 0.5 }]
    expect(strongest(l, 1, f => f.n).map(f => f.n)).toEqual([9, 1]); expect(systemFlows(code).length).toBeGreaterThan(0)
  })
})

describe('the camera', () => {
  it('writes a place into the address and finds it again, on every screen', () => {
    for (const [w, h] of [[1046, 560], [3100, 1230]]) { const e = eyeOn(land.isles[1].x + 3, land.isles[1].y - 2, 9, w, h), t = writeEye(land, e, w, h), b = readEye(land, t, w, h)!; expect(t.length).toBeLessThan(24); expect(Math.hypot(b.x - e.x, b.y - e.y)).toBeLessThan(0.1); expect(b.k / e.k).toBeCloseTo(1, 1) }
    expect(readEye(land, 'nowhere,1,2,3', 900, 600)).toBeNull(); expect(readEye(land, 'work,x,2,3', 900, 600)).toBeNull(); expect(readEye(land, 'work,1,2', 900, 600)).toBeNull(); expect(readEye(land, 'work,1,2,0', 900, 600)).toBeNull()
  })
  it('keeps what is under the pointer in its place', () => { const a = { x: 3, y: 4, k: 5 }, b = zoomAt(a, 20, 700, 100, 900, 600), w = (e: typeof a) => [e.x + (700 - 450) / e.k, e.y + (100 - 300) / e.k]; expect(w(b)[0]).toBeCloseTo(w(a)[0]); expect(w(b)[1]).toBeCloseTo(w(a)[1]) })
  it('ends far out with the whole world in the middle', () => { const h = home(land, 900, 600); expect(hold({ x: 50, y: 50, k: h.k / 3 }, land, 900, 600)).toEqual(h); expect(hold({ x: 1e6, y: 0, k: 60 }, land, 900, 600).x).toBeLessThanOrEqual(land.w / 2); expect(hold({ x: 0, y: 0, k: 1e6 }, land, 900, 600).k).toBeLessThan(200) })
  it('flies from here to there', () => { const a = { x: -50, y: 0, k: 60 }, b = { x: 50, y: 10, k: 60 }, f = flight(a, b, 900); expect(f.at(0).x).toBeCloseTo(-50); expect(f.at(1)).toEqual(b); expect(f.at(0.5).k).toBeLessThan(60); expect(flight(a, a, 900).at(0.5).k).toBeCloseTo(60) })
})
