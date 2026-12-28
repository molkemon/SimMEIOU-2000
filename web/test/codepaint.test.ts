import { expect, it, test } from 'vitest'
import { type RawCode, readCode } from '../src/lib/code'
import { costOf, hasCost, painter, sizeOf, rgb } from '../src/views/code/maps/paint'

const raw = (items: NonNullable<RawCode['cost']>['items']): RawCode => ({ systems: [{ id: 'a', name: 'A', text: '' }], sets: {}, year: [], build: null, classes: [], files: [['a.txt', 'a', '']], items: ['X', 'Y', 'Z'].map((n, i) => [n, 'event', 0, i, '', '']), keys: [], calls: [], touch: [], cost: { items } })
it('never puts a time per run on the scale of a year', () => {
  const c = readCode(raw({ 0: { own: 4791, how: 'measured' }, 1: { own: 42_696, per: 'run', how: 'estimated' }, 2: { own: 5, how: 'counted' } })), p = painter(c.fns, 'cost', true)
  expect(costOf(c.fns[1])).toBeNull(); expect(p.ramp!.hi).toBe(c.fns[0]); expect(p.of(c.fns[1])).toBe(p.legend[0].color); expect(p.of(c.fns[0])).not.toBe(p.of(c.fns[2]))
})
it('has no scale when nothing has a time in a year', () => { const c = readCode(raw({ 1: { own: 42, per: 'run', how: 'estimated' } })); expect(hasCost(c)).toBe(false); expect(painter(c.fns, 'cost', false).ramp).toBeUndefined() })
it('keeps keys, functions and events apart by colour and shape', () => {
  const r = raw({}); r.items = [['A', 'effect', 0, 1, '', ''], ['B', 'trigger', 0, 2, '', ''], ['C', 'event', 0, 3, '', ''], ['D', 'text', 0, 4, '', '']]; r.keys = [['K', 'aaa', 1, '', 0, 0, 0, '', '']]
  const c = readCode(r), p = painter([...c.keys, ...c.fns], 'kind', true)
  expect(new Set([...c.keys, ...c.fns].map(p.of)).size).toBe(5); expect(new Set(p.legend.map(l => l.shape)).size).toBe(5)
})
it('does not call a function idle that a file names which is not read here', () => {
  const r = raw({}); r.items = [['A', 'effect', 0, 1, '', ''], ['B', 'effect', 0, 2, '', '']]; r.elsewhere = { 1: 'missions' }
  const c = readCode(r), p = painter(c.fns, 'calls', true); expect(p.of(c.fns[0])).toBe(p.legend[0].color); expect(p.of(c.fns[1])).not.toBe(p.legend[0].color); expect(sizeOf(c.fns[0], 'cost')).toBeGreaterThan(0)
})

test('colours that the build of the stylesheet has shortened', () => { expect(rgb('#fff')).toEqual([255, 255, 255]); expect(rgb('#1c2')).toEqual(rgb('#11cc22')); expect(rgb('rgb(1, 2, 3)')).toEqual([1, 2, 3]) })
