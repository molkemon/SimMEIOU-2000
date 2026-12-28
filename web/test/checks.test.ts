import { expect, it } from 'vitest'
import type { Check } from '../src/api/types'
import { knownSince, longDay } from '../src/lib/checks'
import checks from '../../knobs/checks.json'
import { plainWords } from '../src/lib/nomatch'
import { ALIAS, points, together, wanted } from '../src/lib/search'
import knobs from '../../knobs/knobs.json'

const why = '66 to 116 until 2026-12-20, about 45 in every sim since d47c39ef4: commit 2e3b1e2c2 cut the output.', c = (value: number, more = {}) => ({ id: 'x', label: 'x', status: 'bad', value, why, ...more }) as unknown as Check
it('a line that is wrong in MEIOU itself is known, another wrong value is not', () => {
  expect(knownSince(c(45.2))).toEqual({ date: '2026-12-20', sha: 'd47c39ef4' })
  expect(knownSince(c(12))).toBeNull(); expect(knownSince(c(45.2, { status: 'ok' }))).toBeNull(); expect(knownSince(c(45.2, { why: 'It has to be flat.' }))).toBeNull()
  expect(knownSince(c(42.5, { why: '0 to 5 % until 2026-12-20, 42 to 44 % in the sims since d47c39ef4.' }))?.sha).toBe('d47c39ef4')
  expect(longDay('2026-12-20')).toBe('20 December 2026')
})
it('every reason that names a commit is understood', () => {
  const l = (checks as unknown as { checks: { id: string; why: string }[] }).checks.filter(x => /sims? since [0-9a-f]{9}/.test(x.why))
  for (const x of l) { const v = +/until \S+ (?:about )?([\d.]+)/.exec(x.why)![1]; expect(knownSince(c(v, { why: x.why })), x.id).not.toBeNull() }
})
it('what people type finds the knob they mean', () => {
  const l = knobs.knobs as { id: string; label: string; description: string }[], find = (q: string) => l.map(k => ({ k, p: points(wanted(q), `${k.label} ${ALIAS[k.id] ?? ''}`, k.description) })).filter(x => x.p).sort((a, b) => b.p - a.p).map(x => x.k)
  for (const q of ['peasants eat less', 'hunger', 'peasants need less']) expect(find(q)[0]?.id, q).toBe('needs.common_steps')
  expect(together('peasants eat less', find('peasants eat less')[0].label, find('peasants eat less')[0].description)).toBe('peasant')
  expect(together('peasants food', 'Peasants: food grown for themselves', 'peasants and nobles')).toBeNull(); expect(Object.keys(ALIAS).every(id => l.some(k => k.id === id))).toBe(true)
})
it('quotation marks around a plain search', () => { expect(plainWords('"Paris"')).toBe('Paris'); expect(plainWords('“New France”')).toBe('New France') })
