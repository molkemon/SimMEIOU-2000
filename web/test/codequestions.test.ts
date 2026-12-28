import { describe, expect, it } from 'vitest'
import { code as raw } from '../src/api/mock/code'
import { readCode, type RawCode, readSel, type Told, uncolour, unsign } from '../src/lib/code'
import { asked, forms } from '../src/lib/codewords'
import { buildIndex, find, FN, keyBehind, keyScope, linked, madeSay, NO_FILTER, often, patterns, plain, sift, sortRows, stem, yearWords } from '../src/lib/codesearch'
import { mistakes } from '../src/lib/codesay'
import { clashes, scopeWords } from '../src/lib/told'
import { firstWrites } from '../src/lib/toldnumbers'

/** A mod with the things people ask about. Keys: name, label, text. The first ones are read by a function. */
const KEYS: [string, string, string][] = [
  ['Prov_NOLoy', 'Nobles: loyalty', 'How loyal the nobles are to the state.'], ['Prov_BUPow', 'State reach', 'Power of the state in the province.'], ['Dev_Total', 'Total development', 'Sum of the three.'], ['Plague_DeadRaw0', 'Bubonic plague: dead people', 'How many died.'],
  ['BG_IncomeTrade', 'Burghers: income from trade', 'Money from the trade of the sector.'], ['Stat_MP', 'Manpower', 'Men who can be recruited.'], ['SF_Wealth', 'Peasants: savings', 'Money the class owns.'], ['Loy_Old', 'Nobles: loyalty (old)', 'Not in use.'], ['UNUSED_1', 'Nobles loyalty', 'A slot.'], ['Gone_Rate', 'Old rate', 'Given up.'],
]
const mod: RawCode = {
  ...raw, classes: [{ id: 'gone', name: 'Given up', system: 'people', scope: 'both', text: 'Old keys.', fields: [{ key: 'Gone_Rate', name: 'Rate', text: 'Given up.', role: 'unused', sets: [], keys: [[9]] }] }], checks: [['key', 'Prov_NOLoyy', -1, [0]], ['flag', 'never_set', -1, [0]], ['flagmod', 'some_modifier', -1, [0]], ['twice', '4: SF_Wealth += PREV', -1, [0]]],
  keys: KEYS.map(([n, l, t], i) => [n, `a${String.fromCharCode(97 + (i % 26))}x`, i + 1, '', 0, i === 9 ? 0 : -1, i === 9 ? 0 : -1, l, t]), items: [['DEMO.1', 'event', 0, 1, 'c', ''], ['Plague_Tick', 'effect', 1, 1, 'p', 'Lets every disease spread and kill.'], ['Slow_Work', 'effect', 1, 9, 'p', 'Does a lot.'], ['agenda', 'effect', 1, 20, 'p', 'Villages and flags.']], calls: [[0, 1, 1], [0, 2, 3]],
  touch: [...[0, 1, 2, 3, 4, 5, 6].flatMap(k => [[1, k, 'r', 'p', 1], [2, k, '=', 'p', 1]] as RawCode['touch']), [2, 9, '=', 'p', 1]], via: [[6, 1, 0]], blob: 'https://example.org/src/',
  cost: { items: { 1: { own: 2, total: 2, how: 'counted' }, 2: { own: 900, total: 900, how: 'measured', by: { 0: 900 } } } },
  build: { scripts: [{ id: 'names', file: 'build_scripts/names.py', name: 'Names', group: '', text: '', reads: [], writes: [], state: 'used' }], steps: [], generated: [{ file: 'localisation/names_l_english.yml', by: 'names', from: ['list.csv'], edit: 'the list ORDER in names.py' }, { file: 'out/', by: 'names', from: [] }], families: [] },
}
const code = readCode(mod), ix = buildIndex(code), top = (q: string, n = 1) => { const h = find(ix, q); return sortRows(ix, sift(ix, h, NO_FILTER).rows, h, []).slice(0, n).map(i => ix.rows[i].name) }

describe('questions in plain words', () => {
  it('leaves out what says nothing', () => { expect(asked('Why are my nobles disloyal?').words.map(w => w.w)).toEqual(['nobles', 'disloyal']); expect(asked('the').words.map(w => w.w)).toEqual(['the']); expect(asked('state reach').question).toBe(false); expect(asked('why is my manpower so low').words.map(w => w.w)).toEqual(['manpower']) })
  it('knows other forms of a word', () => { expect(forms('growing')).toEqual(['grow']); expect(forms('industries')).toEqual(['industry']); expect(forms('stopped')).toEqual(['stop']) })
  it('finds what players ask for', () => {
    expect(top('why are my nobles disloyal')).toEqual(['Prov_NOLoy']); expect(top('what does state reach do')).toEqual(['Prov_BUPow']); expect(top('why is my development not growing')).toEqual(['Dev_Total'])
    expect(top('how does the plague kill people')).toEqual(['Plague_DeadRaw0']); expect(top('what makes trade income')).toEqual(['BG_IncomeTrade']); expect(top('how many soldiers do I have')).toEqual(['Stat_MP'])
  })
  it('answers what is slow with the dearest functions', () => { for (const q of ['what eats my performance', 'lag', 'why is the game so slow?']) { expect(find(ix, q)!.slow).toBe(true); expect(top(q)).toEqual(['Slow_Work']) } })
  it('puts what is old or free at the end, unless its name was typed', () => { const l = top('nobles loyalty', 9); expect(l[0]).toBe('Prov_NOLoy'); expect(l.slice(-2).sort()).toEqual(['Loy_Old', 'UNUSED_1']); expect(top('Loy_Old')).toEqual(['Loy_Old']) })
  it('looks for short words at the beginning of words first', () => expect(top('age')).toEqual(['agenda']))
})
describe('names that the build makes', () => {
  it('leads to the key behind them', () => { for (const n of ['set_key_value_SF_Wealth', 'is_key_equal_rhs_SF_Wealth', 'GV_SF_Wealth', '[This.GV43_SF_Wealth]', '"[Root.Owner.GVP13_sf_wealth]"', '[This.agx.GetValue]']) expect(keyBehind(code, n)?.name, n).toBe('SF_Wealth'); expect(keyBehind(code, 'SF_Wealth')).toBeNull(); expect(top('GV43_SF_Wealth')).toEqual(['SF_Wealth']) })
  it('knows files that hold no script', () => { expect(code.made.map(f => f.path)).toEqual(['localisation/names_l_english.yml']); expect(readSel(code, 'd:localisation/names_l_english.yml')?.t).toBe('file'); expect(top('names english')).toEqual(['localisation/names_l_english.yml']); expect(madeSay(code.made[0].generated!, code)).toBe('Made by names.py. Edit instead: the list ORDER in names.py.') })
})
describe('texts of the guide', () => {
  it('links the word in front of a key in brackets, and names that stand alone', () => {
    const s = 'Weight: hierarchy (Prov_NOLoy) 0.8. See Slow_Work and (Plague_Tick), not Other_Name.', l = linked(code, s)
    expect(l.map(p => (typeof p === 'string' ? p : `[${p.text}>${p.x.name}]`)).join('')).toBe('Weight: [hierarchy>Prov_NOLoy] 0.8. See [Slow_Work>Slow_Work] and ([Plague_Tick>Plague_Tick]), not Other_Name.')
    expect(plain(code, s)).toBe('Weight: hierarchy 0.8. See Slow_Work and (Plague_Tick), not Other_Name.')
  })
  it('takes the signs for colours and icons out', () => { expect(uncolour('\u00a7YRequirements:\u00a7! ten')).toBe('Requirements: ten'); expect(uncolour('Change Settings\u00a7')).toBe('Change Settings'); expect(unsign('-Saxon\u00a3 Form Anglo-Saxon Nation')).toBe('Form Anglo-Saxon Nation'); expect(unsign('Pay \u00a3adm\u00a3 now')).toBe('Pay now') })
  it('finds what the names of a class have in common', () => {
    const cls = (...keys: (string | string[])[]) => ({ fields: keys.map(key => ({ key, name: '', text: '', sets: [], members: [], keys: [1, 2] })) }) as unknown as Parameters<typeof stem>[0]
    expect(stem(cls('Prod_S<slot>Size', 'Prod_S<slot>DmndB<property>', ['Prod_S<slot>Sply1', 'Prod_S<slot>Sply2']))).toBe('Prod_S<slot>\u2026'); expect(stem(cls('SP_<ship>'))).toBe('SP_<ship>'); expect(stem(cls('Mil_Fill', 'Mil_Cost', 'MP_Tot', 'MP_Max'))).toBe('Mil_\u2026, MP_\u2026')
    expect(patterns({ key: ['a', 'b'] } as unknown as Parameters<typeof patterns>[0])).toEqual(['a', 'b'])
  })
})
describe('what stands in the lists', () => {
  const only = (id: string) => sift(ix, null, { ...NO_FILTER, only: [id] }).rows.map(i => ix.rows[i].name)
  it('calls a slot free only when nothing touches it', () => { expect(only('free')).toEqual(['Loy_Old', 'UNUSED_1']); expect(only('clean')).toEqual(['Gone_Rate']) })
  it('has one word for every kind of function', () => expect(sift(ix, null, { ...NO_FILTER, kind: [FN] }).rows).toHaveLength(4))
  it('takes the words of the year where a function has none', () => { expect(yearWords(code).get(code.fns[0])?.name).toBe('Work'); expect(ix.rows.find(r => r.name === 'DEMO.1')).toMatchObject({ label: 'Work', text: 'Industries make goods.' }) })
  it('reads the scope of a key from its own writes', () => expect(keyScope(code.key.get('Gone_Rate')!)).toBe('province'))
  it('knows who hands a key over by name', () => expect(code.via.get(code.key.get('SF_Wealth')!)).toMatchObject([{ fn: { name: 'Plague_Tick' }, from: [{ name: 'DEMO.1' }] }]))
  it('counts in words', () => expect([1, 2, 3116, 0.5].map(often)).toEqual(['once', 'twice', '3,116 times', '0.5 times']))
})
describe('one function', () => {
  it('says what is wrong in whole sentences, and nothing about leftovers', () => {
    const l = mistakes(code, code.fns[0]).map(m => m.say.map(p => (typeof p === 'string' ? p : 'f' in p ? p.f.name : p.n)).join('')).sort()
    expect(l).toEqual(['It asks for the flag some_modifier, but only a modifier has this name: the answer is always no.', 'It uses the key Prov_NOLoyy, which does not exist: the game drops the line. Probably Prov_NOLoy is meant.', 'Line 4 stands there a second time: Peasants: savings gets the value of the previous scope two times.'])
  })
  const told: Told = { item: 0, args: {}, calls: [], file: '', from: 1, to: 1, script: '', sections: [{ title: '', b: [
    { t: 'math', key: 'Dev_Total', op: '=', e: { k: 'Stat_MP' }, line: 2 }, { t: 'say', s: [{ d: 'Slow_Work' }], call: 1, line: 5 }, { t: 'in', s: ['For every province'], loop: 1, line: 7, b: [{ t: 'math', key: 'Loy_Old', op: '+', e: 1, line: 9 }] },
    { t: 'say', s: ['Give the modifier ', { n: 'a_1', text: 'Plague' }], line: 11 }, { t: 'say', s: ['Give the modifier ', { n: 'a_2', text: 'Plague' }], line: 12 }, { t: 'raw', s: 'odd = { }', line: 13 }] }] }
  it('knows from which line on a key has another value', () => { const m = firstWrites(told, code); expect(m.get('Dev_Total')).toBe(2); expect(m.get('SF_Wealth')).toBe(5); expect(m.get('Loy_Old')).toBe(7); expect(m.has('Prov_Nothing')).toBe(false) })
  it('sees when two things have the same words', () => expect([...clashes(told, k => code.key.get(k)?.label)]).toEqual(['Plague']))
  it('writes scopes as the script does', () => expect(['the owner', 'In the capital', 'the province the event runs in (ROOT)', 'the place it is called from'].map(scopeWords)).toEqual(['owner', 'In capital_scope', 'ROOT', 'PREV']))
})
