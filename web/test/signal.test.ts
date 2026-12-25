import { describe, expect, it } from 'vitest'
import { bandOf, CLEAR, critical, NOISE, signalOf, signals, signalsBy, UNKNOWN, WEAK } from '../src/lib/signal'

describe('signal or noise', () => {
  it('knows Student\'s t', () => { expect(critical(3)).toEqual([2.353, 5.841]); expect(critical(6.9)).toEqual([1.943, 3.707]); expect(critical(99)).toEqual([1.697, 2.75]); expect(critical(0)[0]).toBe(Infinity) })
  it('is unknown with one seed per side', () => { expect(signalOf([1], [2], true)).toBe(UNKNOWN); expect(signalOf([1], [2], false)).toBe(UNKNOWN); expect([...signals([[1, 2]], [[2, 3]], true, 2)]).toEqual([UNKNOWN, UNKNOWN]) })
  it('pairs by seed: a steady shift is clear even when the seeds differ a lot', () => {
    const a = [10, 14, 8, 12], b = [11, 15.1, 8.9, 13]
    expect(signalOf(a, b, true)).toBe(CLEAR); expect(signalOf(a, b, false)).toBe(NOISE)
  })
  it('weak lies between', () => expect(signalOf([0, 0, 0, 0], [1, 2, 0.4, 1.6], true)).toBe(WEAK))
  it('no difference is noise, an exact shift without spread is clear', () => { expect(signalOf([1, 2], [1, 2], true)).toBe(NOISE); expect(signalOf([1, 2, 3], [2, 3, 4], true)).toBe(CLEAR) })
  it('has about the promised rate of false alarms', () => {
    let s = 7; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647, g = () => Math.sqrt(-2 * Math.log(rnd())) * Math.cos(6.2831853 * rnd()), n = 4000
    const side = () => Array.from({ length: 4 }, () => Float64Array.from({ length: n }, g)), r = signals(side(), side(), true, n), c = (k: number) => r.filter(x => x >= k).length / n
    expect(c(WEAK)).toBeGreaterThan(0.08); expect(c(WEAK)).toBeLessThan(0.12); expect(c(CLEAR)).toBeLessThan(0.018)
  })
  it('uses a baseline ensemble for single runs', () => {
    const floor = [[100, 100], [102, 100], [98, 100], [101, 100], [99, 100]]
    expect([...signalsBy([100, 100], [102, 100.5], floor, 2)]).toEqual([NOISE, CLEAR]); expect([...signalsBy([100], [130], floor, 1)]).toEqual([CLEAR]); expect([...signalsBy([1], [2], floor.slice(0, 2), 1)]).toEqual([UNKNOWN])
  })
  it('band: extremes for few members, middle 80 % for many', () => {
    const f = bandOf([[1], [5], [3]]); expect([f.lo[0], f.mid[0], f.hi[0]]).toEqual([1, 3, 5])
    const m = bandOf(Array.from({ length: 11 }, (_, i) => [i])); expect([m.lo[0], m.mid[0], m.hi[0]]).toEqual([1, 5, 9])
  })
})
