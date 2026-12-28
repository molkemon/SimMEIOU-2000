import { describe, expect, it } from 'vitest'
import { type CodeDiff, type RawCode, readCode } from '../src/lib/code'
import { amount, awake, changesText, countOf, diagnose, differences, fineText, groupText, namesIn, nearest, pairUp, pick, ripple, things, toLook, under } from '../src/lib/codecheck'

const KEYS = ['SF_Loy', 'SF_Pow', 'NO_Loy', 'Old_Sum', 'UNUSED_Slot1', 'Plain_Free', 'DEFINE_X', 'Start_Val', 'Shown_Only', 'New_Key']
const raw: RawCode = {
  systems: [{ id: 'estates', name: 'Estates', text: '' }, { id: 'tax', name: 'Taxes', text: '' }], sets: {}, year: [], build: null, cost: { items: { 1: { own: 99, total: 120, how: 'counted', kinds: { modifier: 9, check: 1 } }, 3: { own: 0.1, total: 1, how: 'counted' }, 4: { own: 5000, total: 5000, how: 'counted', per: 'run' } } },
  classes: [{ id: 'estate', name: 'Estate', system: 'estates', scope: 'province', text: '', fields: [
    { key: '<e>_Loy', name: 'loyalty', text: '', sets: [], keys: [[0], [2]] }, { key: '<e>_Pow', name: 'power', text: '', sets: [], keys: [[1]] }, { key: 'x', name: 'x', text: '', role: 'unused', sets: [], keys: [[3], [4], [5], [6], [8]] }, { key: 'Start_Val', name: 'given', text: '', role: 'input', sets: [], keys: [[7]] }] }],
  files: [['events/a.txt', 'estates', ''], ['common/scripted_effects/b.txt', 'tax', '']],
  items: [['ev.001', 'event', 0, 1, 'c', 'Yearly.', 'The year'], ['Do_Loy', 'effect', 1, 5, 'p', 'Sets loyalty. Every year.'], ['Do_Dead', 'effect', 1, 9, '', ''], ['Do_Tax', 'effect', 1, 20, 'c', 'Adds up.'], ['ev.002', 'event', 0, 30, 'c', '']],
  keys: KEYS.map((k, i) => [k, `aa${i}`, i + 1, '', k === 'Shown_Only' ? 2 : 0, k === 'New_Key' ? -1 : 0, ({ 0: 0, 1: 1, 2: 0, 7: 3 } as Record<number, number>)[i] ?? 2, k === 'New_Key' ? '' : `Label ${k}`, '']),
  calls: [[0, 1, 1], [0, 3, 1]],
  touch: [[1, 1, '=', 'p', 1], [3, 1, 'r', 'c', 1], [1, 0, 'r', 'p', 1], [1, 2, 'r', 'p', 1], [3, 3, '=', 'c', 1], [1, 7, 'r', 'p', 1], [1, 9, '=', 'p', 1], [3, 9, 'r', 'p', 1]],
  checks: [['key', 'SF_Loyy', -1, [1]], ['key', 'Gone_Key', -1, [2]], ['event', 'ev.2', -1, [0]], ['event', 'other.7', -1, [0]], ['argument', 'type', 3, [0]], ['scope', 'c', 1, [0]], ['syntax', 'common/scripted_effects/b.txt:123: a { is never closed', -1, []]],
}
const code = readCode(raw), groups = diagnose(code), g = (id: string) => groups.find(x => x.id === id)

describe('doctor', () => {
  it('knows what the game can reach', () => { expect([...awake(code)].map(f => f.name).sort()).toEqual(['Do_Loy', 'Do_Tax', 'ev.001', 'ev.002']) })
  it('tells a missing key from one that only sleeping script uses', () => {
    expect(g('nokey')!.list.map(f => f.missing)).toEqual(['SF_Loyy'])
    expect((g('nokey')!.list[0].meant as { name: string }).name).toBe('SF_Loy')
    expect(g('asleep')!.list.map(f => f.missing)).toEqual(['Gone_Key'])
  })
  it('does not call an event missing that is only written with other zeros', () => { expect(g('twin')!.list.map(f => f.missing)).toEqual(['ev.2']); expect(g('noevent')!.list.map(f => f.missing)).toEqual(['other.7']) })
  it('puts broken brackets first, with their line', () => {
    expect(groups[0].id).toBe('syntax'); expect(groups[0].list[0]).toMatchObject({ note: 'A { is never closed', spot: { path: 'common/scripted_effects/b.txt', line: 123 }, system: { id: 'tax' } })
    expect(groupText(groups[0], 'dev')).toContain('- common/scripted_effects/b.txt:123; A { is never closed')
  })
  it('tells one ] too many from brackets that break the file', () => {
    const l = diagnose(readCode({ ...raw, checks: [...raw.checks!, ['syntax', 'common/scripted_effects/b.txt:7: [[RE]] has one ] too many: the block is always used', -1, []]] })), of = (id: string) => l.find(x => x.id === id)!
    expect(of('syntax').list).toHaveLength(1); expect(of('open').list[0]).toMatchObject({ spot: { line: 7 } }); expect(of('open').effect).toContain('every call')
  })
  it('knows work done twice, mixed up keys, flags that are modifiers and events nothing starts', () => {
    const l = diagnose(readCode({ ...raw, checks: [['again', '12: the same if-block', -1, [1]], ['mixup', '40: SF_Loy is set, SF_Pow goes on', -1, [3]], ['flagmod', 'is_rich', -1, [1]], ['idle', '', 4, []]] })), of = (id: string) => l.find(x => x.id === id)!.list
    expect(of('again')[0]).toMatchObject({ note: 'The same if-block', spot: { line: 12, path: 'common/scripted_effects/b.txt' } }); expect(of('mixup')[0].spot!.line).toBe(40); expect(of('flagmod')[0].missing).toBe('is_rich'); expect(of('idle')[0].fn!.name).toBe('ev.002')
  })
  it('counts rows and the keys in them, and says what is left out', () => {
    expect([g('unset')!.list.length, things(g('unset')!), amount(g('unset')!), amount(g('nocall')!)]).toEqual([1, 2, '1 row, 2 keys', '1'])
    const c = readCode({ ...raw, items: [...raw.items, ['_Old', 'effect', 1, 40, '', '']], keys: [...raw.keys, ['Dead_Sum', 'zz', 11, '', 0, -1, 0, '', '']], touch: [...raw.touch, [2, 10, '=', 'c', 1]] }), at = (id: string) => diagnose(c).find(x => x.id === id)!
    expect(at('nocall').blind).toContain('1 more function with _'); expect(at('unread').blind).toContain('1 more key is only written in functions that nothing calls'); expect(at('bare').blind).toMatch(/^1 more key is known as free: .* 1 constant or start value is left out/)
  })
  it('names in one line what was checked and is fine', () => {
    expect(fineText(groups)).toBe('Checked and fine: every optional block can be left out, no missing function, no modifier is asked for as a flag, nothing is added twice, no block stands there twice in a row, no key looks mixed up with its neighbour, no branch repeats a condition, owner is only asked for in provinces, every button asks for what it takes, no flag name looks like a slip and no name is defined twice.')
    expect(fineText(diagnose(readCode({ ...raw, checks: [], cost: null })))).toMatch(/^Checked and fine: all brackets and quotes match, every optional block can be left out, no missing key/); expect(fineText(diagnose(readCode({ ...raw, cost: null })))).not.toContain('time')
  })
  it('puts keys of one field into one row and leaves start values out', () => { expect(g('unset')!.list.map(f => f.keys.map(k => k.name))).toEqual([['SF_Loy', 'NO_Loy']]); expect(g('unset')!.blind).toContain('1 more key that') })
  it('finds what is written for nobody, shown for nothing and free', () => {
    expect(g('unread')!.list.flatMap(f => f.keys.map(k => k.name))).toEqual(['Old_Sum']); expect(g('shown')!.list[0].keys[0].name).toBe('Shown_Only')
    expect(g('slots')!.list[0].keys[0].name).toBe('UNUSED_Slot1'); expect(g('bare')!.list.flatMap(f => f.keys.map(k => k.name))).toEqual(['Plain_Free'])
    expect(g('nocall')!.list.map(f => f.fn!.name)).toEqual(['Do_Dead']); expect(g('mute')!.list.map(f => f.fn!.name)).toEqual(['Do_Dead']); expect(g('classless')!.list[0].keys[0].name).toBe('New_Key')
  })
  it('names heavy functions, but not those that only chance starts', () => { expect(g('heavy')!.list.map(f => f.fn!.name)).toEqual(['Do_Loy']); expect(g('heavy')!.list[0].note).toContain('90% of its work is giving and taking modifiers') })
  it('hides, chooses a system and counts without leftovers', () => {
    const all = toLook(groups), one = pick(groups, '', new Set(['nokey:SF_Loyy']), false)
    expect(toLook(one)).toBe(all - 1); expect(toLook(pick(groups, '', new Set(['nokey:SF_Loyy']), true))).toBe(all)
    expect(pick(groups, 'estates', new Set(), false).find(x => x.id === 'nokey')!.list).toEqual([])
  })
  it('writes a group as text', () => { expect(groupText(g('nokey')!, 'dev')).toBe('**Keys that do not exist** (1, dev)\nThe script sets or asks for a key that is not in the list of keys. The game drops the line silently: nothing is stored, and a question is never answered with yes.\n\n- `SF_Loyy`; perhaps `SF_Loy`; used in `Do_Loy` (common/scripted_effects/b.txt:5)') })
  it('guesses a name only when one is close', () => { const l = [{ name: 'Prov_Loy1' }, { name: 'Prov_Loy2' }, { name: 'Other_Thing' }]; expect(nearest('Prov_Loy3', l)).toBeUndefined(); expect(nearest('Other_Thin', l)?.name).toBe('Other_Thing'); expect(nearest('Nothing_Like', l)).toBeUndefined() })
})

const plain = (l: ReturnType<typeof pairUp>) => l.map(r => `${r.t}${r.depth}${r.pieces.map(p => (p.was !== undefined ? `{${p.was}>${p.s}}` : p.hit ? `[${p.s}]` : p.s)).join('')}`)
describe('changes', () => {
  it('tells other numbers in one line', () => { expect(plain(pairUp([[' ', 'if A:'], ['-', '  B = 0.125 * C1'], ['+', '  B = 0.15 * C1']]))).toEqual([' 0if A:', '~1B = {0.125>0.15} * C1']) })
  it('puts a changed line beside the one it replaces and marks the words', () => { expect(plain(pairUp([['-', 'Do (Elite = NO, amount = 5)'], ['-', 'Something else entirely'], ['+', 'DoProv (Elite = NO, amount = 5)']]))).toEqual(['-0[Do] (Elite = NO, amount = 5)', '+0[DoProv] (Elite = NO, amount = 5)', '-0Something else entirely']) })
  it('keeps numbers in their place when only numbers differ', () => {
    const l: CodeDiff['changed'][number]['lines'] = [['-', 'if Lvl = 1:'], ['-', '  x = 0.25'], [' ', 'if Lvl = 2:'], ['-', '  x = 0.3'], ['+', '  x = 0.35'], ['+', 'if Lvl = 3:'], ['+', '  x = 0.4']]
    expect(plain(pairUp(l, true))).toEqual(['~0if Lvl = {1>2}:', '~1x = {0.25>0.35}', '~0if Lvl = {2>3}:', '~1x = {0.3>0.4}'])
  })
  it('shows a changed line below its conditions', () => { expect(plain(under(pairUp([[' ', 'if A:'], [' ', '  if B:'], [' ', '    y = 1'], [' ', '  else:'], ['-', '    x = 1'], ['+', '    x = 2']])))).toEqual([' 0if A:', ' 1else:', '~2x = {1>2}']) })
  it('leaves out what the server left out', () => { expect(plain(pairUp([['+', 'a b'], ['…', ''], ['-', 'c d']]))).toEqual(['+0a b', '…0', '-0c d']) })
  it('finds names in a line, not small words', () => { expect(namesIn('if scale and SF_Loy >= 0.5 (type = Tmp_1)').filter(x => x.name).map(x => x.s)).toEqual(['SF_Loy', 'Tmp_1']) })
  const diff: CodeDiff = { more: 0, new: [{ name: 'ev.002', kind: 'event' }], gone: [{ name: 'Do_Old', kind: 'effect' }], keys: { new: ['New_Key'], gone: ['UNUSED_1', 'Lost'] }, changed: [
    { name: 'Do_Loy', kind: 'effect', numbers: true, same: false, lines: [['-', 'SF_Pow = 1'], ['+', 'SF_Pow = 2']] }, { name: 'Do_Tax', kind: 'effect', numbers: true, same: false, lines: [['-', 'SF_Pow = 1'], ['+', 'SF_Pow = 2']] }, { name: 'ev.001', kind: 'event', numbers: false, same: true, lines: [] }] }
  it('sorts by part and joins equal changes', () => {
    const d = differences(code, diff), tax = d.parts.find(p => p.system.id === 'tax')!
    expect([d.works, d.numbers, d.same, d.fresh, d.keys.used, d.none]).toEqual([0, 2, 1, 1, 1, false]); expect(tax.changed).toHaveLength(1); expect(tax.changed[0].also.map(f => f.name)).toEqual(['Do_Tax']); expect(countOf(tax, 'numbers')).toBe(2)
  })
  it('writes a short text', () => { const t = changesText(differences(code, diff), 'new', 'old'); expect(t).toContain('**new compared with old**\n2 functions with other numbers, 1 new, 1 removed, 1 new key.'); expect(t).toContain('- `Do_Loy` and 1 more with the same change: Sets loyalty.\n  - SF_Pow = 1 → 2'); expect(t).toContain('Removed: `Do_Old`') })
  it('follows a change outward', () => { const r = ripple(code.fn.get('Do_Loy')![0]); expect(r.keys.map(k => k.name)).toEqual(['SF_Pow', 'New_Key']); expect(r.steps.map(s => s.map(f => f.name))).toEqual([['Do_Tax']]) })
})
