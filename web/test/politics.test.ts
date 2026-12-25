import { describe, expect, it } from 'vitest'
import type { Politics, Province, StaticData } from '../src/api/types'
import { asOf, dateWords, dayOf, labelOf, landOf, withPolitics } from '../src/lib/politics'

const p: Politics = {
  date: '1454.1.11', day: 14540111, player: 'SWE', country: 'Sweden', provinces: { 1: ['SWE', 'swedish', 'catholic', 'SWE'], 2: ['C00', 'danish', 'norse', 'C00'], 3: ['', 'sami', 'norse', ''] },
  countries: { SWE: { color: '#0714ff' }, C00: { name: 'Vinland', color: '#969696' } },
  history: { owner: [[1, 0, 'SWE'], [1, 13561231, 'DAN'], [1, 14100101, 'NOR'], [1, 14100101, 'SWE'], [2, 0, 'SWE'], [2, 14200601, 'DAN'], [2, null, 'C00']], culture: [[1, 0, 'swedish']], religion: [[1, 0, 'norse'], [1, 14000502, 'catholic']] },
}
const at = (day: number | null, id: number) => asOf(p, day).get(id)
describe('the past of a save', () => {
  it('knows who owned what on a day', () => {
    expect([at(dayOf(1357), 1)?.[0], at(dayOf(1410), 1)?.[0], at(dayOf(1400), 1)?.[2], at(dayOf(1401), 1)?.[2]]).toEqual(['DAN', 'SWE', 'norse', 'catholic'])
    expect(at(dayOf(1420), 2)?.[0]).toBe('SWE'); expect(at(dayOf(1421), 2)?.[0]).toBe('DAN')
  })
  it('is the save itself at its date, also what has no date', () => { expect(at(null, 2)?.[0]).toBe('C00'); expect(at(14540111, 2)?.[0]).toBe('C00'); expect(at(dayOf(1454), 2)?.[0]).toBe('DAN') })
  it('counts the land of a country the same way', () => {
    for (const tag of ['SWE', 'DAN', 'NOR']) for (const [y, n] of landOf(p, tag)) if (y < 1454) expect([tag, y, n]).toEqual([tag, y, [...asOf(p, dayOf(y)).values()].filter(v => v[0] === tag).length])
    expect(landOf(p, 'SWE').at(-1)).toEqual([1454, 1])
  })
  it('writes dates in words', () => expect(dateWords('1454.1.11')).toBe('11 January 1454'))
})
describe('the map of a save', () => {
  const prov = (id: number, x: number, y: number): Province => ({ id, name: `P${id}`, owner: 'OLD', culture: 'old', religion: 'old', x, y, px: 100, km2: 10 }) as Province
  const s = { provinces: [prov(1, 0, 0), prov(2, 12, 0), prov(3, 24, 0), prov(9, 50, 50)], countries: [{ tag: 'SWE', name: 'Sweden', color: '#111111', capital: 1 }, { tag: 'OLD', name: 'Old', color: '#222222', capital: 9 }], groups: {} } as StaticData
  const w = withPolitics(s, p, null)
  it('has its owners, and leaves alone what it does not name', () => expect(w.provinces.map(x => x.owner)).toEqual(['SWE', 'C00', '', 'OLD']))
  it('knows countries that were not there at the start', () => {
    const c = new Map(w.countries.map(x => [x.tag, x]))
    expect([c.get('C00')?.name, c.get('SWE')?.name, c.get('SWE')?.color, c.get('C00')?.color, c.get('SWE')?.km2]).toEqual(['Vinland', 'Sweden', '#0714ff', '#969696', 10])
  })
  it('puts a name on the largest part that holds together, along its length', () => {
    const l = labelOf([prov(1, 0, 0), prov(2, 11, 0), prov(3, 22, 0), prov(4, 900, 500)])!
    expect(l.x).toBeCloseTo(11); expect(Math.abs(l.angle)).toBeLessThan(1); expect(l.w).toBeGreaterThan(l.h * 2)
    expect(labelOf([])).toBeUndefined()
  })
})
