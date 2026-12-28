import { deflateSync } from 'node:zlib'
import { describe, expect, it } from 'vitest'
import { decodeTable, encodeTable } from '../src/lib/binary'
import { closest, evaluate, type Env, isFilter, parse, refs, tryParse } from '../src/lib/expr'
import { fmt, full, MINUS, signedPct } from '../src/lib/format'
import { analyse } from '../src/lib/geo'
import { cssAt, DIVERGING, palette, PALETTES, SEQUENTIAL } from '../src/lib/palettes'
import { decodePng } from '../src/lib/png'
import { autoDomain, guessScale, histogram, linearTicks, logTicks, makeScale, quantile, sortedFinite } from '../src/lib/scales'
import { formatHash, json, list, modern, numbers, parseHash } from '../src/lib/url'

const data: Record<string, number[] | string[]> = {
  pop: [10, 20, 30, 0], area: [2, 0, 3, 4], region: ['France', 'France', 'Iberia', 'Iberia'], owner: ['FRA', 'ENG', 'CAS', 'CAS'],
}
const env: Env = { n: 4, column: r => (r.side === 'B' ? (data[r.name] as number[]).map(v => v * 2) : r.iter === 0 ? [1, 1, 1, 1] : data[r.name]), suggest: n => closest(n, Object.keys(data)) }
const ev = (s: string) => [...evaluate(parse(s), env)]

describe('expressions', () => {
  it('respects precedence and associativity', () => {
    expect(ev('1 + 2 * 3 ^ 2')[0]).toBe(19)
    expect(ev('10 - 3 - 2')[0]).toBe(5)
    expect(ev('-2 ^ 2')[0]).toBe(-4)
    expect(ev('2 ^ -1')[0]).toBe(0.5)
    expect(ev('2 ^ 3 ^ 2')[0]).toBe(512)
    expect(ev('10k / 5')[0]).toBe(2000)
    expect(ev('pop > 10 ? 1 : 2')).toEqual([2, 1, 1, 2])
  })
  it('gives no value for a division by zero', () => expect(ev('pop / area')).toEqual([5, NaN, 10, 0]))
  it('aggregates over all rows and within groups', () => {
    expect(ev('sum(pop)')).toEqual([60, 60, 60, 60])
    expect(ev('sum(pop, region)')).toEqual([30, 30, 30, 30])
    expect(ev('mean(pop, region)')).toEqual([15, 15, 15, 15])
    expect(ev('rank(pop)')).toEqual([3, 2, 1, 4])
    expect(ev('share(pop, region)').map(v => Math.round(v))).toEqual([33, 67, 100, 0])
    expect(ev('median(pop)')[0]).toBe(15)
    expect(ev('count(pop / area)')[0]).toBe(3)
  })
  it('reads the other run and other iterations', () => {
    expect(ev('B.pop - A.pop')).toEqual([10, 20, 30, 0])
    expect(ev('pop - pop@0')).toEqual([9, 19, 29, -1])
    expect(refs(parse('B.pop / pop@0 + pop + pop + x@last'))).toEqual([{ name: 'pop', side: 'B' }, { name: 'pop', iter: 0 }, { name: 'pop' }, { name: 'x', iter: 'last' }])
  })
  it('names with spaces stand in braces', () => expect(refs(parse('{Global Food Price} / { Class Pop Total }')).map(r => r.name)).toEqual(['Global Food Price', 'Class Pop Total']))
  it('filters by text, words and lists', () => {
    expect(ev('region = "france" and pop > 10')).toEqual([0, 1, 0, 0])
    expect(ev('owner = CAS')).toEqual([0, 0, 1, 1])
    expect(ev('owner in (FRA, "eng")')).toEqual([1, 1, 0, 0])
    expect(ev('not (region ~ ber) or pop >= 30')).toEqual([1, 1, 1, 0])
    expect(ev('owner != CAS && area = 0')).toEqual([0, 1, 0, 0])
    expect(ev('pop in (10, 30)')).toEqual([1, 0, 1, 0])
  })
  it('explains mistakes', () => {
    expect(tryParse('pop +').error).toMatch(/ends too early/)
    expect(tryParse('(pop').error).toMatch(/Missing "\)"/)
    expect(tryParse('pop $ 2').error).toMatch(/Unexpected character "\$"/)
    expect(tryParse('foo(pop)').error).toMatch(/Unknown function/)
    expect(tryParse('clamp(pop)').error).toMatch(/takes 3/)
    expect(() => ev('popp * 2')).toThrow(/Did you mean pop/)
    expect(() => ev('owner * 2')).toThrow(/is text/)
    expect(() => ev('popp = 2')).toThrow(/Unknown key/)
    expect(() => ev('pop > areaa')).toThrow(/Did you mean area/)
    expect(() => ev('region < 3')).toThrow(/compares numbers/)
    expect(tryParse('').node).toBeUndefined()
  })
  it('tells a filter from a search', () => { expect(isFilter('burgundy')).toBe(false); expect(isFilter('pop > 2')).toBe(true); expect(isFilter('owner in (FRA)')).toBe(true) })
})

describe('scales', () => {
  const s = sortedFinite([5, NaN, 1, 3, 2, 4, Infinity])
  it('sorts finite values and takes quantiles', () => { expect([...s]).toEqual([1, 2, 3, 4, 5]); expect(quantile(s, 0.5)).toBe(3); expect(quantile(s, 0.625)).toBe(3.5) })
  it('linear, log and diverging map and invert', () => {
    const l = makeScale('linear', 0, 10); expect(l.t(5)).toBe(0.5); expect(l.t(99)).toBe(1); expect(l.t(NaN)).toBeNaN(); expect(l.inv(0.3)).toBeCloseTo(3)
    const g = makeScale('log', 1, 1000); expect(g.t(10)).toBeCloseTo(1 / 3); expect(g.t(0)).toBeNaN(); expect(g.inv(g.t(42))).toBeCloseTo(42)
    const d = makeScale('diverging', -2, 8); expect(d.t(0)).toBe(0.5); expect(d.t(8)).toBe(1); expect(d.t(-8)).toBe(0); expect(d.inv(d.t(3))).toBeCloseTo(3)
  })
  it('quantile spreads ranks evenly', () => { const q = makeScale('quantile', 1, 5, s); expect([1, 2, 3, 4, 5].map(v => q.t(v))).toEqual([0, 0.25, 0.5, 0.75, 1]); expect(q.inv(0.5)).toBe(3) })
  it('ticks are clean', () => {
    expect(linearTicks(0, 1, 5)).toEqual([0, 0.2, 0.4, 0.6, 0.8, 1]); expect(linearTicks(-3, 7, 5)).toEqual([-2, 0, 2, 4, 6]); expect(linearTicks(2, 2)).toEqual([2])
    expect(logTicks(1, 100)).toEqual([1, 2, 5, 10, 20, 50, 100])
  })
  it('domain ignores runaways, scale guess sees long tails', () => {
    const v = sortedFinite([...Array.from({ length: 999 }, (_, i) => i / 100), 1e6]); expect(autoDomain(v, 'linear')[1]).toBeLessThan(11)
    const [lo, hi] = autoDomain(sortedFinite([-4, 1, 2]), 'diverging'); expect(lo).toBeCloseTo(-3.9); expect(hi).toBeCloseTo(3.9)
    expect(guessScale(sortedFinite(Array.from({ length: 100 }, (_, i) => Math.exp(i / 12))))).toBe('log'); expect(guessScale(s)).toBe('linear')
  })
  it('histogram counts every placed value once', () => expect([...histogram([0, 1, 5, 10, NaN], makeScale('linear', 0, 10), 5)]).toEqual([2, 0, 1, 0, 1]))
})

describe('palettes', () => {
  it('sequential ramps have monotone lightness in both themes', () => {
    for (const k of SEQUENTIAL) for (const dark of [true, false]) {
      const p = palette(k, dark), L = Array.from({ length: 16 }, (_, i) => p[i * 17 * 3] * 0.2126 + p[i * 17 * 3 + 1] * 0.7152 + p[i * 17 * 3 + 2] * 0.0722)
      for (let i = 1; i < 16; i++) expect(dark ? L[i] > L[i - 1] : L[i] < L[i - 1], `${k} ${dark} step ${i}`).toBe(true)
    }
  })
  it('diverging ramps have a neutral middle', () => { for (const k of DIVERGING) for (const d of [true, false]) { const p = palette(k, d); expect(Math.max(...p.slice(381, 384)) - Math.min(...p.slice(381, 384))).toBeLessThan(18) } })
  it('hits its end colours', () => expect(cssAt(palette('survey', true), 0)).toBe(`rgb(${[1, 3, 5].map(i => parseInt(PALETTES.survey.dark[0].slice(i, i + 2), 16)).join(',')})`))
})

describe('address', () => {
  it('survives a round trip', () => {
    const l = { view: 'map', arg: '', params: { a: 'r-12', v: '100 * Class_Urban / sum(Class_Total, region) & "x=#ü%"', cam: '2800.5,600,3.2', sel: '1,2' } }
    const h = formatHash(l); expect(parseHash(h)).toEqual(l); expect(h).toContain('cam=2800.5,600,3.2'); expect(h).not.toMatch(/\s/)
  })
  it('reads what is open on the page Code from an old address, and leaves the selection of the map alone', () => {
    const at = (h: string) => modern(parseHash(h)).params
    expect(at('#/code?sel=f:effect:POP_SetMod&tab=year')).toEqual({ see: 'f:effect:POP_SetMod', tab: 'year' }); expect(at('#/code?see=k:x&sel=231')).toEqual({ see: 'k:x', sel: '231' })
    expect(at('#/map?sel=231,country:FRA')).toEqual({ sel: '231,country:FRA' }); expect(at('#/map?sel=trade_node:x')).toEqual({ sel: 'trade_node:x' })
  })
  it('drops empty values and tolerates rubbish', () => { expect(formatHash({ view: 'runs', arg: 'a/b', params: { x: '' } })).toBe('#/runs/a/b'); expect(parseHash('')).toEqual({ view: '', arg: '', params: {} }); expect(parseHash('#/map?v=%E0%A4').params.v).toBe('%E0%A4') })
  it('codecs', () => { expect(list.read(list.write(['a,b', 'c']))).toEqual(['a,b', 'c']); expect(numbers.read('1,x')).toBeUndefined(); expect(json<{ a: number }>().read('{"a":1}')).toEqual({ a: 1 }); expect(json().read('{')).toBeUndefined() })
})

describe('binary', () => {
  it('decodes what it encodes', () => {
    const t = decodeTable(encodeTable([3, 7], [[1.5, -2], [0, 1e6]]), ['a', 'b'])
    expect([...t.ids]).toEqual([3, 7]); expect([...t.cols[0]]).toEqual([1.5, -2]); expect([...t.cols[1]]).toEqual([0, 1e6])
  })
  it('refuses a wrong size or column count', () => { const b = encodeTable([1], [[1]]); expect(() => decodeTable(b.slice(0, 12), ['a'])).toThrow(/bytes/); expect(() => decodeTable(b, ['a', 'b'])).toThrow(/columns/); expect(() => decodeTable(new ArrayBuffer(3), [])).toThrow() })
  it('is little endian', () => expect([...new Uint8Array(encodeTable([1], [])).slice(0, 4)]).toEqual([1, 0, 0, 0]))
})

describe('png', () => {
  const chunk = (t: string, d: Uint8Array) => { const o = new Uint8Array(12 + d.length), v = new DataView(o.buffer); v.setUint32(0, d.length); o.set(new TextEncoder().encode(t), 4); o.set(d, 8); return o }
  it('undoes every filter exactly', async () => {
    const w = 4, h = 5, px = Uint8Array.from({ length: w * h * 3 }, (_, i) => (i * 73 + 11) & 255), rows: number[] = []
    for (let y = 0; y < h; y++) {
      rows.push(y)
      for (let x = 0; x < w * 3; x++) {
        const o = y * w * 3 + x, a = x > 2 ? px[o - 3] : 0, b = y ? px[o - w * 3] : 0, c = x > 2 && y ? px[o - w * 3 - 3] : 0
        const p = a + b - c, pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c)
        rows.push((px[o] - [0, a, b, (a + b) >> 1, pa <= pb && pa <= pc ? a : pb <= pc ? b : c][y]) & 255)
      }
    }
    const head = new Uint8Array(13); new DataView(head.buffer).setUint32(0, w); new DataView(head.buffer).setUint32(4, h); head[8] = 8; head[9] = 2
    const file = Buffer.concat([Uint8Array.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', head), chunk('IDAT', deflateSync(Uint8Array.from(rows))), chunk('IEND', new Uint8Array())])
    const r = await decodePng(new Uint8Array(file).buffer); expect([r.width, r.height, r.channels]).toEqual([4, 5, 3]); expect([...r.data]).toEqual([...px])
  })
  it('refuses other files', async () => { await expect(decodePng(new ArrayBuffer(40))).rejects.toThrow(/Not a PNG/) })
})

describe('raster facts', () => {
  it('finds extents, neighbours and an inside anchor', () => {
    // province 1 is a U around 2; 3 touches 1 from the side and across the map edge
    const g = analyse(Uint16Array.from([1, 2, 1, 3, 1, 2, 1, 3, 1, 1, 1, 3]), 4, 3)
    expect([...g.count]).toEqual([0, 7, 2, 3]); expect([...g.box.slice(4, 8)]).toEqual([0, 0, 2, 2]); expect([...g.pairs].map(p => [p >>> 16, p & 65535]).sort()).toEqual([[1, 2], [1, 3]])
    expect(g.ids[Math.floor(g.cy[1]) * 4 + Math.floor(g.cx[1])]).toBe(1)
  })
})

describe('numbers', () => {
  it('compact', () => { expect([0, 1284, 12900, 4.2e6, 0.01345, -5].map(v => fmt(v))).toEqual(['0', '1,284', '12.9K', '4.2M', '0.0135', `${MINUS}5`]); expect(fmt(NaN)).toBe('–') })
  it('full and percent', () => { expect(full(1234.5678)).toBe('1,234.568'); expect(full(-0.001)).toBe(`${MINUS}0.001`); expect(signedPct(0.0512)).toBe('+5.1%'); expect(signedPct(-0.5)).toBe(`${MINUS}50%`); expect([0.00042, -0.00003, 0, 1e-9].map(v => signedPct(v))).toEqual(['+0.04%', `${MINUS}0.003%`, '0%', '+0.0…%']) })
})
