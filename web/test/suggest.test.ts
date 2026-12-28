import { describe, expect, it } from 'vitest'
import type { KeyInfo } from '../src/api/types'
import type { Names } from '../src/lib/nomatch'
import { suggest } from '../src/lib/suggest'

const TEXT: Record<string, string[]> = { superregion: ['France', 'British Isles', 'New France'], region: ['Upper France', 'Lower France'], owner: ['FRA', 'ENG'], religion: ['Catholic', 'Reformed'], name: ['Paris', 'Frankfurt'], continent: ['Europe'] }
const names: Names = { of: f => TEXT[f] ?? [], countries: [{ tag: 'FRA', name: 'France' }, { tag: 'ENG', name: 'England' }, { tag: 'XXX', name: 'Francia' }] }
const keys = [{ key: 'FRAbishops', label: 'Bishops of France', group: 'Other', scopes: [] }, { key: 'Land_Soil', label: 'Land: soil quality', group: 'Land', scopes: [] }, { key: 'superregion', group: 'x', scopes: [] }] as unknown as KeyInfo[]
const at = (t: string, caret = t.length) => suggest(t, caret, keys, names), puts = (t: string, caret?: number) => at(t, caret)?.options.map(o => o.put) ?? []
const used = (t: string, n = 0, caret?: number) => { const s = at(t, caret)!; return t.slice(0, s.from) + s.options[n].put + t.slice(s.to) }

describe('what a filter suggests', () => {
  it('a country by its name before one by its tag', () => {
    const l = [['FRM', 'Fermo'], ['KOL', 'Kölle'], ['FRA', 'France'], ['BRF', 'Upper Frisia']].map(([tag, name]) => ({ tag, name })), n: Names = { of: f => (f === 'owner' ? l.map(c => c.tag) : []), countries: l }, first = (t: string) => suggest(t, t.length, [], n)?.options.map(o => o.put)
    expect(first('owner = fr')).toEqual(['FRA', 'FRM', 'BRF'])
    expect(first('owner = frm')).toEqual(['FRM'])
    expect(first('fr')?.[0]).toBe('owner = FRA')
  })
  it('a name in quotation marks is that name', () => { expect(puts('"Pari')).toEqual(['name = Paris']); expect(used('"new fra"')).toBe('superregion = "New France"') })
  it('names of the field after =, never keys', () => {
    expect(puts('superregion = "Franc')).toEqual(['France', '"New France"'])
    expect(used('superregion = "Franc', 1)).toBe('superregion = "New France"')
    expect(used('superregion = "Franc" and Land_Soil > 1', 1, 20)).toBe('superregion = "New France" and Land_Soil > 1')
    expect(puts('owner = fra')).toEqual(['FRA'])
    expect(puts('owner = Engl')).toEqual(['ENG'])
    expect(puts('religion in (Catholic, ref')).toEqual(['Reformed'])
    expect(puts('superregion = ')).toHaveLength(3)
  })
  it('nothing where a number belongs or a name is complete', () => {
    for (const t of ['Land_Soil > ', 'Land_Soil > 8', 'Land_Soil > 80', 'owner = FRA', 'continent = "Europe"', 'Land_Soil > "x']) expect(puts(t), t).toEqual([])
  })
  it('and / or after a complete condition', () => {
    expect(puts('Land_Soil > 80 ')).toEqual(['and ', 'or '])
    expect(puts('superregion = "France" a')).toEqual(['and '])
    expect(puts('superregion = France an')).toEqual(['and '])
    expect(puts('Land_Soil > 80 and ')).toContain('region = ')
    expect(used('Land_Soil > 80 and reg')).toBe('Land_Soil > 80 and region = ')
  })
  it('fields, places, then numbers at the start', () => {
    expect(puts('super')).toEqual(['superregion = '])
    expect(puts('fran').slice(0, 2).sort()).toEqual(['owner = FRA', 'superregion = France'])
    expect(puts('fran')).toContain('name = Frankfurt')
    expect(puts('soil')).toEqual(['Land_Soil > '])
    expect(used('new fra')).toBe('superregion = "New France"')
    expect(puts('')).toEqual([])
  })
})
