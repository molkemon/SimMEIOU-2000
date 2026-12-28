import { describe, expect, it } from 'vitest'
import { code as raw } from '../src/api/mock/code'
import { type Node, readCode } from '../src/lib/code'
import { buildIndex, distance, find, fnScope, marks, ms, NO_FILTER, sift, sortRows, split } from '../src/lib/codesearch'
import { go, keysIn, result } from '../src/lib/toldnumbers'
import { argLabel, blocks, callOf, choices, factors, realArgs, terms, tokens } from '../src/lib/told'

const code = readCode(raw), ix = buildIndex(code)
const top = (q: string) => { const h = find(ix, q); return sortRows(ix, sift(ix, h, NO_FILTER).rows, h, []).map(i => ix.rows[i].name) }

describe('search in the code', () => {
  it('takes names apart', () => { expect(split('Prod_S3SizeCur')).toBe('prod s 3 size cur'); expect(split('TN_ProvPrc1')).toBe('tn prov prc 1') })
  it('puts the exact name first, however it is written', () => { expect(top('Prod_S1Size')[0]).toBe('Prod_S1Size'); expect(top('sf total')[0]).toBe('SF_Total'); expect(top('aad')[0]).toBe('Prod_S1Size') })
  it('finds plain words in any order, and titles of events', () => { expect(top('people peasants')[0]).toBe('SF_Total'); expect(top('year of work')[0]).toBe('DEMO.1') })
  it('forgives a typo and says so', () => { const h = find(ix, 'peasnats')!; expect(h.instead).toEqual([['peasnats', 'peasants']]); expect(h.n).toBeGreaterThan(0) })
  it('finds nothing for nonsense', () => expect(find(ix, 'xqzzy')!.n).toBe(0))
  it('counts every choice beside the other filters', () => {
    const f = sift(ix, null, { ...NO_FILTER, kind: ['effect'], system: ['production'] })
    expect(f.rows.map(i => ix.rows[i].name)).toEqual(['Demo_Work', 'Demo_Grow']); expect(f.counts.kind.get('event')).toBe(1); expect(f.counts.system.get('people')).toBeUndefined()
  })
  it('knows what nobody calls, reads or sets', () => {
    const only = (id: string) => sift(ix, null, { ...NO_FILTER, only: [id] }).rows.map(i => ix.rows[i].name)
    expect(only('nocall')).toEqual([]); expect(only('unread')).toEqual(['Prod_S0Size']); expect(only('free')).toEqual(['Prod_S1Size'])
  })
  it('narrows to what touches a key or calls a function', () => {
    expect(sift(ix, null, { ...NO_FILTER, touch: 'SF_Total' }).rows.map(i => ix.rows[i].name)).toEqual(['Demo_Work', 'Demo_Grow'])
    expect(sift(ix, null, { ...NO_FILTER, call: 'Demo_Grow' }).rows.map(i => ix.rows[i].name)).toEqual(['DEMO.1'])
  })
  it('sorts by numbers with the unknown last', () => {
    const all = ix.rows.map((_, i) => i), by = (desc: boolean) => sortRows(ix, all, null, [{ id: 'c', desc, num: r => r.cost?.total ?? NaN }]).map(i => ix.rows[i].name)
    expect(by(true).slice(0, 3)).toEqual(['DEMO.1', 'Demo_Work', 'Demo_Grow']); expect(by(false).slice(0, 3)).toEqual(['Demo_Grow', 'Demo_Work', 'DEMO.1'])
  })
  it('marks what was searched, without overlaps', () => expect(marks('Peasants: people', ['peas', 'peasant'])).toEqual([[0, 8]]))
  it('marks only where a word begins', () => { expect(marks('Admin_SetWage', ['wage'])).toEqual([[9, 13]]); expect(marks('Estate of the state', ['state'])).toEqual([[14, 19]]) })
  it('measures the way between two words', () => { expect(distance('salt', 'slat', 2)).toBe(1); expect(distance('salt', 'pepper', 2)).toBe(3) })
  it('says where a function runs and how long it takes', () => { expect(fnScope('?c')).toBe('country'); expect(fnScope('cp')).toBe('both'); expect(fnScope('?')).toBe('any'); expect(ms(12_340)).toBe('12.3 s'); expect(ms(0.4)).toBe('0.40 ms'); expect(ms(null)).toBe('') })
})

describe('a function in words', () => {
  const call = (d: string, line: number, ...a: string[]): Node => ({ t: 'say', call: 1, line, s: [{ d }, ...(a.length ? [' (', ...a.flatMap((x, i) => { const [n, v] = x.split('='); return [...(i ? [', '] : []), `${n} = `, v] }), ')'] : [])] })
  it('takes a call apart', () => { expect(callOf(['Set the flag'])).toBeNull(); expect(callOf([{ d: 'X' }])).toMatchObject({ name: 'X', args: [] }); expect(callOf((call('X', 1, 'slot=3', 'on=yes') as Extract<Node, { t: 'say' }>).s)?.args).toEqual([{ name: 'slot', value: '3' }, { name: 'on', value: 'yes' }]) })
  it('joins calls that differ in one thing, and settings to the same number', () => {
    const b = blocks([{ t: 'math', key: 'A', op: '=', e: 0, line: 1 }, { t: 'math', key: 'B', op: '=', e: 0, line: 2 }, call('X', 3, 'slot=0', 'on=yes'), call('X', 4, 'slot=1', 'on=yes'), call('Y', 5)])
    expect(b.map(x => x.g)).toEqual(['sets', 'calls', 'one']); expect(b[1]).toMatchObject({ vary: ['slot'], same: [{ name: 'on', value: 'yes' }] })
  })
  it('opens sums and products', () => {
    expect(terms(['-', ['+', { k: 'a' }, -3], ['-', { k: 'b' }, { k: 'c' }]])).toEqual([{ minus: false, e: { k: 'a' } }, { minus: true, e: 3 }, { minus: true, e: { k: 'b' } }, { minus: false, e: { k: 'c' } }])
    expect(factors(['*', ['*', { k: 'a' }, 2], ['/', { k: 'b' }, 3]])).toHaveLength(3)
  })
  it('names arguments and the ways to call', () => {
    expect(argLabel(code, 'class', 'SF')).toBe('Peasants'); expect(argLabel(code, 'who', 'NO')).toBe('Nobles'); expect(argLabel(code, 'slot', '1')).toBeNull()
    expect(choices(code, [{ class: 'SF', rate: '1' }, { class: 'NO', rate: '1' }])).toEqual(['Peasants', 'Nobles'])
    expect(realArgs([{ name: 'Base Wage', value: '4' }, { name: 'gone', value: '1' }, { name: 'open', value: '$x$' }], 'a = $Base_Wage$ b = $open$')).toEqual({ Base_Wage: '4' })
  })
  it('splits script into words, numbers and notes', () => expect(tokens('\tset_key = { lhs = $estate$_X value = -0.5 } # why').map(t => `${t.t}:${t.s.trim()}`).filter(s => !/^text/.test(s))).toEqual(['name:set_key', 'name:lhs', 'hole:$estate$_X', 'name:value', 'num:-0.5', 'note:# why']))
})

describe('real numbers in a function', () => {
  it('works a formula out only when every part is known', () => {
    const v = (k: string, of?: string) => (k === 'a' ? (of ? 7 : 3) : null)
    expect(result(['*', ['+', { k: 'a' }, { k: 'a', of: 'the owner' }], 2], v)).toBe(20); expect(result(['+', { k: 'a' }, { k: 'b' }], v)).toBeNull(); expect(result(['/', { k: 'a' }, 0], v)).toBeNull(); expect(result(['fn', 'whole part of', -2.7], v)).toBe(-2)
  })
  it('knows whose value is meant', () => { expect(go('the owner', 'province', 'province')).toBe('country'); expect(go('this place', 'country', 'province')).toBe('province'); expect(go('every neighbour', 'country', 'country')).toBeNull(); expect(go('the owner', null, 'province')).toBeNull() })
  it('asks for every key once', () => expect(keysIn({ item: 0, args: {}, calls: [], file: '', from: 1, to: 1, script: '', sections: [{ title: '', b: [{ t: 'if', line: 1, arms: [{ c: ['cmp', { k: 'x' }, '>=', 1], b: [{ t: 'math', key: 'y', op: '=', e: ['+', { k: 'x' }, { k: '$e$_z' }], line: 2 }] }] }] }] })).toEqual(['x', 'y']))
})
