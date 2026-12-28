import { expect, it } from 'vitest'
import { alike, lengths, lengthsText } from '../src/lib/lengths'

const run = (iter: number, more = {}) => ({ iter, state: 'done' as const, save: undefined, ...more })
it('two runs at their ends', () => {
  const l = lengths(run(60), run(350))!
  expect(l).toEqual({ a: 60, b: 350, common: 60, uneven: true, going: false }); expect(lengthsText(l)).toBe('A at 60, B at 350'); expect(lengths(run(350), run(350))!.uneven).toBe(false)
})
it('a chosen iteration counts for both, but no run is shown beyond its end', () => {
  expect(lengths(run(60), run(350), 60)!.uneven).toBe(false); expect(lengths(run(60), run(350), 200)).toMatchObject({ a: 60, b: 200, uneven: true, common: 60 })
})
it('one run, or a saved game, has nothing to compare; a run in progress says so', () => {
  expect(lengths(run(60), undefined)).toBeNull(); expect(lengths(run(1, { save: { file: 'x' } }), run(350))).toBeNull(); expect(lengths(run(10, { state: 'running' }), run(350))!.going).toBe(true)
  expect(alike(run(60), run(350))).toBe(false); expect(alike(run(60), run(60))).toBe(true)
})
