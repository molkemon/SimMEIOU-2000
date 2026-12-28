import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { apart, contrast, hex, over, readHex, seen, SIGHTS, toHex, toLab } from '../src/lib/colour'
import { cleanMemory, fromParams, type Memory, otherValue, recall, remember, repaint, toParams, usedBy } from '../src/lib/looks'
import { diverges, DIVERGING, isOwn, known, LINES, palette, PALETTES, SEQUENTIAL, stopsOf } from '../src/lib/palettes'
import { allCss, asText, type Choice, cleanChoice, cssOf, fromText, MARKS, markFaults, RUNS, tones, USUAL, VISIONS, type Vision, weakParts } from '../src/lib/scheme'
import { closest, EYES, faults, hardFor, lineFaults, markFor, measureLines, measureRamp, measureSides, NEED, safeFor } from '../src/lib/sight'

const PANEL = ['#142025', '#fbfcfc'], INK = ['#e8eeee', '#15242a'], OWN = ['d-c0392b-auto-2980b9', 'd-000000-ffffff-ffff00', 'd-ffffff-000000-ffffff', 'd-ff0000-auto-00ff00', 'd-101010-auto-fafafa']
const choice = (o: Partial<Choice>): Choice => ({ ...USUAL, ...o })

describe('eyes', () => {
  it('leaves grey alone and makes the famous pairs alike', () => {
    for (const e of SIGHTS) for (const g of ['#000000', '#808080', '#ffffff']) expect(apart(seen(hex(g), e), hex(g))).toBeLessThan(0.01)
    // the same red and green are far apart for most people and close for two kinds of eyes; yellow and pale pink for the third
    expect(apart(hex('#c05a3c'), hex('#7f8a2e'))).toBeGreaterThan(0.15); expect(apart(hex('#c05a3c'), hex('#7f8a2e'), 'deutan')).toBeLessThan(0.08)
    expect(apart(hex('#ffff00'), hex('#ffd5e5'))).toBeGreaterThan(0.15); expect(apart(hex('#ffff00'), hex('#ffd5e5'), 'tritan')).toBeLessThan(0.1)
  })
  it('counts contrast like the web guidelines', () => { expect(contrast('#000000', '#ffffff')).toBeCloseTo(21); expect(contrast('#777777', '#ffffff')).toBeCloseTo(4.48, 1) })
  it('reads what people type', () => { expect(readHex(' C0392B ')).toBe('#c0392b'); expect(readHex('#fff')).toBe('#ffffff'); expect(readHex('#ff')).toBeUndefined(); expect(readHex('red')).toBeUndefined(); expect(toHex(hex('#0a0b0c'))).toBe('#0a0b0c') })
})

describe('what the lists call safe', () => {
  const marks = Object.fromEntries(Object.keys(PALETTES).map(k => [k, safeFor(faults(k))]))
  it('is measured: every mark stands for distances that were reached in both themes', () => {
    for (const k in PALETTES) for (const e of EYES) {
      const ok = !faults(k).includes(e)
      if (diverges(k)) { const m = measureSides(k, e); expect(ok, `${k} ${e}`).toBe(m.sides >= NEED.sides && m.middle >= NEED.middle) } else { const m = measureRamp(k, e); expect(ok, `${k} ${e}`).toBe(m.step >= NEED.step && m.even) }
    }
  })
  it('says so for exactly these', () => expect(marks).toEqual({
    survey: 'colour-blind safe', blue: 'colour-blind safe', ember: 'colour-blind safe', viridis: 'colour-blind safe', grey: 'colour-blind safe', blueorange: 'colour-blind safe',
    orangepurple: 'safe for red-green blindness', redblue: 'safe for blue-yellow blindness', redgreen: 'safe for blue-yellow blindness', browngreen: 'safe for blue-yellow blindness', purplegreen: '',
  }))
  it('nothing is hard to read for everybody', () => { for (const k in PALETTES) expect(faults(k), k).not.toContain(null); for (const k in LINES) expect(lineFaults(k), k).not.toContain(null); for (const k in MARKS) expect(markFaults(k), k).not.toContain(null) })
  it('one click gives eyes what they can read', () => {
    for (const v of Object.keys(VISIONS) as Vision[]) { const c = choice({ vision: v, ...VISIONS[v].set }); expect(weakParts(c), v).toEqual([]) }
    expect(weakParts(choice({ vision: 'redgreen' }))).toEqual(['lower and higher', 'good and bad', 'lines'])
    expect(safeFor(lineFaults('strong'))).toBe('safe for red-green blindness'); expect(safeFor(lineFaults('vivid'))).toBe('safe for blue-yellow blindness'); expect(safeFor(lineFaults('usual'))).toBe('')
    expect(safeFor(markFaults('blueorange'))).toBe('colour-blind safe'); expect(safeFor(markFaults('greenred'))).toBe('')
  })
  it('wrong is the loudest: far from text and page, and stronger in colour than a warning', () => {
    const strong = (c: string, e: (typeof EYES)[number]) => { const [, a, b] = toLab(seen(hex(c), e)); return Math.hypot(a, b) }, TEXT = [['#e8eeee', '#a9b9be', '#82969d'], ['#15242a', '#475c63', '#64787f']], PAGE = [['#142025', '#1b2a30', '#0c1518'], ['#fbfcfc', '#eff3f3', '#dfe6e6']]
    for (const [id, eyes] of [['blueorange', EYES], ['tealred', [null, 'tritan']]] as const) for (const t of [0, 1]) for (const e of eyes) {
      const [, warn, bad] = MARKS[id].set[t], n = `${id} ${t} ${e}`
      for (const x of TEXT[t]) expect(apart(hex(bad), hex(x), e), `${n} ${x}`).toBeGreaterThanOrEqual(0.1)
      for (const x of PAGE[t]) expect(apart(hex(bad), hex(x), e), `${n} ${x}`).toBeGreaterThanOrEqual(0.3)
      expect(strong(bad, e), n).toBeGreaterThan(1.15 * strong(warn, e)); expect(strong(bad, e), n).toBeGreaterThan(0.09)
      if (id === 'blueorange') expect(contrast(toHex(seen(hex(bad), e)), toHex(seen(hex(PAGE[t][0]), e))), `${n} as it is seen`).toBeGreaterThanOrEqual(4.3)
      // the row behind it too
      const css = allCss(choice({ marks: id }), !t), row = (k: string) => { const [r, g, b, a] = css[k].match(/[\d.]+/g)!.map(Number); return over(toHex([r, g, b]), PAGE[t][0], a) }
      expect(apart(hex(row('--bad-wash')), hex(PAGE[t][0]), e), n).toBeGreaterThan(1.1 * apart(hex(row('--warn-wash')), hex(PAGE[t][0]), e))
    }
  })
  it('every entry of a list says who can read it, the usual one too', () => { expect(markFor(faults('blueorange'))).toBe('colour-blind safe'); expect(markFor(faults('orangepurple'))).toBe('red-green safe'); expect(markFor(faults('redblue'))).toBe('blue-yellow safe'); expect(markFor(faults('purplegreen'))).toBe('not colour-blind safe'); expect(hardFor(faults('purplegreen'))).toBe('Hard to tell apart for people with red-green or blue-yellow blindness.') })
  it('all pairs of lines stay apart, by colour alone or by colour and pattern', () => {
    for (const [id, eyes] of [['strong', [null, 'deutan', 'protan']], ['vivid', [null, 'tritan']]] as const) for (const e of eyes) { const m = measureLines(LINES[id].set, e); expect(m.same, `${id} ${e}`).toBeGreaterThan(0.17); expect(m.other, `${id} ${e}`).toBeGreaterThan(0.08) }
    for (const k in LINES) for (const s of LINES[k].set) for (const t of [0, 1]) expect(contrast(s[t], PANEL[t]), s[t]).toBeGreaterThanOrEqual(3)
  })
  it('known palettes of others are judged as their makers say', () => { expect(faults('d-d7191c-ffffbf-2c7bb6')).toEqual([]); expect(faults('d-e66101-f7f7f7-5e3c99')).toEqual([]); expect(hardFor(faults('d-00aa00-auto-dd0000'))).toMatch(/red-green/); expect(hardFor(faults('d-808080-auto-888888'))).toMatch(/everybody/) })
})

describe('the colours that follow from a choice', () => {
  const css = readFileSync(join(import.meta.dirname, '../src/styles.css'), 'utf8'), light = css.indexOf("[data-theme='light']"), root = [css.slice(0, light), css.slice(light, css.indexOf('}', light))]
  it('are those of the stylesheet for somebody who changes nothing', () => {
    for (const t of [0, 1]) { expect(cssOf(USUAL, !t)).toEqual({}); for (const [k, v] of Object.entries(allCss(USUAL, !t))) expect(root[t], `${k} ${v}`).toContain(`${k}: ${v};`) }
  })
  const all = [...DIVERGING, ...OWN].flatMap(diff => (Object.keys(VISIONS) as Vision[]).flatMap(vision => [false, true].map(swap => choice({ diff, vision, swap }))))
  it('text stays readable, marks stay visible, in both themes and for any own colours', () => {
    for (const c of all) for (const t of [0, 1]) {
      const x = tones(c, !t), n = `${c.diff} ${t}`
      for (const m of [x.lower, x.higher]) { expect(contrast(m, PANEL[t]), n).toBeGreaterThanOrEqual(3); for (const a of [0.38, 0.55]) expect(contrast(INK[t], over(m, PANEL[t], a)), `${n} ${m}`).toBeGreaterThanOrEqual(4.5) }
      for (const m of [x.a, x.b]) { expect(contrast(m, PANEL[t]), n).toBeGreaterThanOrEqual(4.4); expect(contrast(t ? '#ffffff' : '#0b1316', m), n).toBeGreaterThanOrEqual(4.5) }
    }
    for (const k in MARKS) for (const t of [0, 1]) for (const m of MARKS[k].set[t]) expect(contrast(m, PANEL[t]), `${k} ${m}`).toBeGreaterThanOrEqual(4.5)
  })
  it('run A and run B never look like lower and higher', () => {
    expect(tones(USUAL, true)).toMatchObject({ a: '#338ced', b: '#e76624', moved: false, lower: '#a86ade', higher: '#2fb068' })
    for (const diff of DIVERGING) for (const v of Object.keys(VISIONS) as Vision[]) for (const dark of [true, false]) {
      if (v !== 'usual' && diff !== VISIONS[v].set.diff) continue
      const x = tones(choice({ diff, vision: v }), dark)
      for (const e of VISIONS[v].eyes) for (const r of [x.a, x.b]) for (const m of [x.lower, x.higher]) expect(apart(hex(r), hex(m), e), `${diff} ${v} ${dark} ${e}`).toBeGreaterThanOrEqual(0.1)
      for (const e of VISIONS[v].eyes) expect(closest([x.a, x.b], e), `${diff} ${v} ${dark} ${e}`).toBeGreaterThanOrEqual(0.14)
      for (const e of VISIONS[v].eyes) expect(closest([x.inside, x.low, x.high], e), `history ${diff} ${v} ${dark} ${e}`).toBeGreaterThanOrEqual(0.12)
      if (diff !== USUAL.diff) for (const e of VISIONS[v].eyes) expect(apart(hex(x.inside), hex(x.near), e), `inside and near, ${diff} ${v} ${dark} ${e}`).toBeGreaterThanOrEqual(0.15)
    }
    for (const c of all) expect(tones(c, true).moved).toBe(tones(c, false).moved)
    expect(RUNS[0]).toEqual(['#338ced', '#1f6fd0'])
  })
  it('swaps the ends', () => { const x = tones(choice({ swap: true }), true); expect([x.lower, x.higher]).toEqual(['#2fb068', '#a86ade']) })
})

describe('own palettes', () => {
  it('are a code that says everything', () => {
    for (const c of OWN) { expect(isOwn(c)).toBe(true); expect(known(c)).toBe(true); expect(diverges(c)).toBe(true); expect(palette(c, true).length).toBe(768) }
    expect(isOwn('s-000000-ffffff')).toBe(true); expect(diverges('s-000000-ffffff')).toBe(false); for (const bad of ['d-000000-ffffff', 's-000000-auto-ffffff', 'd-00000g-auto-ffffff', 'toString', '']) expect(known(bad), bad).toBe(false)
    expect([...palette('rubbish', true)]).toEqual([...palette('survey', true)])
  })
  it('keep their ends off the land and the middle', () => { for (const dark of [true, false]) { const s = stopsOf('d-000000-auto-ffffff', dark); expect(apart(hex(s[0]), hex(s[2]))).toBeGreaterThan(0.1); expect(apart(hex(s[4]), hex(s[2]))).toBeGreaterThan(0.2) } })
  it('travel as text', () => {
    const o = { code: OWN[0], name: 'Red and blue' }; expect(fromText(asText(o))).toEqual(o); expect(fromText(`look: ${asText(o).toUpperCase()}\nnice?`)).toEqual({ code: OWN[0], name: 'RED AND BLUE' })
    expect(fromText('s-102030-ffeedd')).toEqual({ code: 's-102030-ffeedd', name: 'My colours' }); expect(fromText('d-102030-ffeedd')).toBeUndefined(); expect(fromText('d-102030-auto-ffeedd77 x')).toBeUndefined(); expect(fromText('hello')).toBeUndefined()
  })
  it('a broken store gives the usual colours and keeps what is sound', () => {
    for (const x of [null, 3, 'abc', [], { diff: 'survey', seq: 'redblue', marks: 'x', own: 7, vision: '__proto__' }]) expect(cleanChoice(x)).toEqual(USUAL)
    expect(cleanChoice({ vision: 'redgreen', marks: 'gone' })).toEqual({ ...USUAL, vision: 'redgreen', ...VISIONS.redgreen.set })
    const c = cleanChoice({ diff: OWN[0], own: [{ code: OWN[0], name: '  a   b ' }, { code: OWN[0], name: 'twice' }, { code: '<b>' }, null, { code: OWN[1] }], swap: 'yes' })
    expect(c).toEqual({ ...USUAL, diff: OWN[0], own: [{ code: OWN[0], name: 'a b' }, { code: OWN[1], name: 'My colours' }] })
  })
})

describe('what is remembered for a value', () => {
  it('belongs to this value, and apart to its difference', () => {
    let m: Memory = []
    m = remember(m, 'pv_ce', 'a', { pal: 'redblue' }); m = remember(m, 'local_autonomy', 'swipe', { rev: true, dom: [0, 50] }); m = remember(m, 'pv_ce', 'diff', { pal: 'blueorange', dom: [-5, 5] }); m = remember(m, 'pv_ce', 'ratio', { pal: 'blueorange', rev: true, dom: [-80, 80] })
    expect(recall(m, 'pv_ce', 'b')).toEqual({ pal: 'redblue' }); expect(recall(m, 'local_autonomy', 'a')).toEqual({ rev: true, dom: [0, 50] }); expect(recall(m, 'other', 'a')).toEqual({})
    expect(recall(m, 'pv_ce', 'diff')).toEqual({ pal: 'blueorange', rev: true, dom: [-5, 5] }); expect(recall(m, 'pv_ce', 'ratio')).toEqual({ pal: 'blueorange', rev: true, dom: [-80, 80] })
    expect(cleanMemory(JSON.parse(JSON.stringify(m)))).toEqual(m)
    m = remember(m, 'local_autonomy', 'a', {}); expect(m.map(e => e[0])).toEqual(['pv_ce'])
  })
  it('stays small, and the oldest goes first', () => {
    let m: Memory = []; for (let i = 0; i < 900; i++) m = remember(m, `Key_${i}`, 'a', { rev: true })
    expect(m.length).toBe(300); expect(m.at(-1)![0]).toBe('Key_899'); m = remember(m, 'Key_700', 'a', { pal: 'blue' }); expect(m.at(-1)![0]).toBe('Key_700'); expect(m.length).toBe(300)
    for (let i = 0; i < 200; i++) m = remember(m, `${'x'.repeat(1400)}${i}`, 'a', { rev: true }); expect(JSON.stringify(m).length).toBeLessThan(60_100); expect(m.length).toBeGreaterThan(20)
    expect(remember([], 'y'.repeat(5000), 'a', { rev: true })).toEqual([]); expect(remember([], '', 'a', { rev: true })).toEqual([])
  })
  it('survives rubbish', () => {
    for (const x of [null, 1, 'a', {}, [1, null, [], [3, {}], ['a'], ['b', 5], ['c', { plain: 7 }]]]) expect(cleanMemory(x)).toEqual([])
    expect(cleanMemory([['a', { plain: { pal: 'nope', rev: 'x', dom: [1, null], sc: 'log' }, diff: { sc: 'constructor' }, pct: ['1', 2] }], ['a', { plain: { rev: true } }]])).toEqual([['a', { plain: { rev: true } }]])
  })
  it('follows an own palette that is changed', () => expect(repaint([['a', { plain: { pal: OWN[0], rev: true } }], ['b', { diff: { pal: 'blue' } }]], OWN[0], OWN[1])).toEqual([['a', { plain: { pal: OWN[1], rev: true } }], ['b', { diff: { pal: 'blue' } }]]))
  it('counts the values of a palette', () => { const m: Memory = [['a', { plain: { pal: OWN[0] } }], ['b', { diff: { pal: OWN[0] } }], ['c', { plain: { pal: 'blue' } }]]; expect(usedBy(m, OWN[0])).toBe(2); expect(usedBy(m, OWN[1])).toBe(0) })
  it('and the address says the same', () => {
    const l = { sc: 'log' as const, pal: OWN[0], rev: true, dom: [0.00012, 5] as [number, number] }; expect(fromParams(toParams(l))).toEqual(l)
    expect(fromParams({ v: 'x' })).toBeNull(); expect(fromParams({ sc: 'auto' })).toEqual({}); expect(fromParams({ pal: 'nope', dom: '1,' })).toEqual({}); expect(fromParams({ rev: '0' })).toEqual({})
    expect(otherValue({ v: 'a' }, { v: 'b' })).toBe(true); expect(otherValue({ v: 'a' }, { v: 'a', sel: '1' })).toBe(false); expect(otherValue({}, { v: null })).toBe(false); expect(otherValue({ m: 'a' }, { m: 'b' })).toBe(false); expect(otherValue({ m: 'diff' }, { m: 'ratio' })).toBe(true); expect(otherValue({}, { m: 'diff' })).toBe(true)
  })
  it('every ready palette can stand in an address', () => { for (const k of [...SEQUENTIAL, ...DIVERGING]) expect(fromParams({ pal: k })).toEqual({ pal: k }) })
})
