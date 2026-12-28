import { expect, it } from 'vitest'
import type { Run } from '../src/api/types'
import { logOf } from '../src/lib/keys'
import { defaultRun, HOME } from '../src/lib/runs'

const run = (id: string, more: Partial<Run> = {}) => ({ id, state: 'done', ref: HOME, iters: 350, overrides: [], pinned: false, ...more }) as unknown as Run
it('a fresh visit opens the settled world, not the last experiment', () => {
  const change = { overrides: [{ target: 'x', op: 'set', value: 1 }] } as Partial<Run>
  expect(defaultRun([run('test', { iters: 60 }), run('changed', change), run('plain'), run('older')])?.id).toBe('plain')
  expect(defaultRun([run('plain'), run('pin', { pinned: true, iters: 60 })])?.id).toBe('pin'); expect(defaultRun([run('going', { state: 'running' }), run('short', { iters: 60 })])?.id).toBe('short'); expect(defaultRun([])).toBeUndefined()
})
it('values of the log are said in full', () => {
  const s = logOf('Total Wealth'); expect([s.label, s.unit, s.mul]).toEqual(['Savings of all', '¤', 100]); expect(logOf('Class Pop Total')).toMatchObject({ label: 'People in owned land', unit: 'people', mul: 100_000 }); expect(logOf('Global Food Price')).toMatchObject({ unit: '¤', mul: 1 }); expect(logOf('Something')).toMatchObject({ label: 'Something', unit: '', mul: 1 })
})
