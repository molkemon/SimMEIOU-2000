import { apart, contrast, hex, mix, over, shade } from './colour'
import { DIVERGING, diverges, isOwn, known, LINES, PALETTES, SEQUENTIAL, stopsOf } from './palettes'
import { closest, type Eye, EYES, faults, lineFaults, NEED } from './sight'

/** The colours somebody has chosen for the whole app. Kept in the browser, the same for every page. */
export type Vision = 'usual' | 'redgreen' | 'blueyellow'
export interface Own { code: string; name: string }
export interface Choice { vision: Vision; /** Palette of differences: lower to higher. */ diff: string; swap: boolean; /** Palette of plain values. */ seq: string; marks: string; lines: string; own: Own[] }
export const USUAL: Choice = { vision: 'usual', diff: DIVERGING[0], swap: false, seq: SEQUENTIAL[0], marks: 'greenred', lines: 'usual', own: [] }
/** Good, warning and bad: dark theme, light theme. */
export const MARKS: Record<string, { label: string; set: [[string, string, string], [string, string, string]] }> = {
  greenred: { label: 'Green and red', set: [['#35c14b', '#fbb315', '#f0716f'], ['#087a18', '#8f5d00', '#c02a2c']] },
  // a missing cone turns pink and dark red into the grey of text: bad is a burning orange, light enough for eyes to which red is dark, and the warning beside it is quiet
  blueorange: { label: 'Blue and orange', set: [['#6cb4ff', '#f0e2a0', '#ff7a2e'], ['#0b68d6', '#3b3400', '#c43c00']] },
  tealred: { label: 'Teal and red', set: [['#2ec4a0', '#ffc83d', '#ff6060'], ['#007a66', '#7a5c00', '#c01830']] },
}
/** One click for people who see some colours alike. Each part was measured for these eyes (lib/sight.ts and its test). */
export const VISIONS: Record<Vision, { label: string; eyes: Eye[]; set: Pick<Choice, 'diff' | 'marks' | 'lines'> }> = {
  usual: { label: 'Usual', eyes: [null], set: { diff: USUAL.diff, marks: USUAL.marks, lines: USUAL.lines } },
  redgreen: { label: 'Red-green blindness', eyes: [null, 'deutan', 'protan'], set: { diff: 'blueorange', marks: 'blueorange', lines: 'strong' } },
  blueyellow: { label: 'Blue-yellow blindness', eyes: [null, 'tritan'], set: { diff: 'redblue', marks: 'tealred', lines: 'vivid' } },
}
export const markFaults = (id: string): Eye[] => EYES.filter(e => MARKS[id].set.some(s => closest(s, e) < NEED.marks))
/** What of the choice these eyes cannot tell apart well, in words. */
export function weakParts(c: Choice): string[] {
  const bad = (f: Eye[]) => VISIONS[c.vision].eyes.some(e => f.includes(e))
  return [bad(faults(c.diff)) && 'lower and higher', bad(markFaults(c.marks)) && 'good and bad', bad(lineFaults(c.lines)) && 'lines'].filter(x => !!x) as string[]
}

const MOST = 40
export const cleanName = (s: unknown) => (typeof s === 'string' ? s.replace(/\s+/g, ' ').trim().slice(0, 40) : '')
/** Whatever was found in the browser, made whole again. */
export function cleanChoice(x: unknown): Choice {
  const r = (x && typeof x === 'object' ? x : {}) as Record<string, unknown>, pick = <T extends string>(v: unknown, ok: (s: string) => boolean, d: T) => (typeof v === 'string' && ok(v) ? (v as T) : d), seen = new Set<string>()
  const vision = pick(r.vision, s => Object.hasOwn(VISIONS, s), USUAL.vision), { set } = VISIONS[vision]
  return {
    vision, diff: pick(r.diff, s => known(s) && diverges(s), set.diff), swap: r.swap === true, seq: pick(r.seq, s => known(s) && !diverges(s), USUAL.seq),
    marks: pick(r.marks, s => Object.hasOwn(MARKS, s), set.marks), lines: pick(r.lines, s => Object.hasOwn(LINES, s), set.lines),
    own: (Array.isArray(r.own) ? r.own : []).filter((o): o is Own => !!o && typeof o.code === 'string' && isOwn(o.code) && !seen.has(o.code) && !!seen.add(o.code)).slice(0, MOST).map(o => ({ code: o.code, name: cleanName(o.name) || 'My colours' })),
  }
}
export const labelOf = (name: string, own: Own[]) => PALETTES[name]?.label ?? own.find(o => o.code === name)?.name ?? 'Own colours'

/** A palette as text for a chat, and back. */
export const asText = (o: Own) => `${o.code} ${o.name}`
export function fromText(s: string): Own | undefined {
  const m = /\b(d-[0-9a-f]{6}-(?:[0-9a-f]{6}|auto)-[0-9a-f]{6}|s-[0-9a-f]{6}(?:-[0-9a-f]{6})?-[0-9a-f]{6})(?![\w-])[ \t]*([^\n]*)/i.exec(s), code = m?.[1].toLowerCase()
  return code && isOwn(code) ? { code, name: cleanName(m![2]) || 'My colours' } : undefined
}

// --- the colours that follow from the choice
const PANEL = ['#142025', '#fbfcfc'], INK = ['#e8eeee', '#15242a'], GREY = ['#8b9496', '#a9b4b8']
/** Colours for run A and run B, dark and light theme, cool ones first. Blue and orange stand for the two runs unless the colours of a difference look like them. */
export const RUNS: [string, string][] = [['#338ced', '#1f6fd0'], ['#b9dcff', '#2b4a6b'], ['#4fd3e0', '#0a6f80'], ['#b4d93c', '#5a7000'], ['#f06ab5', '#b3207a'], ['#f4b0ed', '#7d1d6b'], ['#f2e04a', '#6b5200'], ['#e76624', '#c84e0c']]
const LAST = RUNS.length - 1, /** Run colours and difference colours at least this far apart. */ CLEAR = 0.12
/** Inside, just outside, below and above the range of a historical source. */
const VERDICTS = [{ inside: '#2fb3a0', near: '#78a49b', low: '#b070e8', high: '#ebc846' }, { inside: '#12857a', near: '#70aca3', low: '#8e55c4', high: '#c49200' }], INSIDE: [string, string][] = [['#2fb3a0', '#12857a'], ['#ebc846', '#c49200'], ['#b070e8', '#8e55c4'], ['#7ee08a', '#2f7d32'], ['#d8e4e6', '#3c4f57'], ['#f09ac4', '#b3207a']], /** Not comparable, as it looks on the land. */ NOT = ['#566166', '#a9b4b8']

export interface Tones { lower: string; higher: string; a: string; b: string; /** The runs have other colours than blue and orange. */ moved: boolean; good: string; warn: string; bad: string; inside: string; near: string; low: string; high: string }
/** The two colours of a difference as bars and marks: visible on the panel, and text stays readable where it crosses them. */
function sides(c: Choice, dark: boolean): [string, string] {
  const t = dark ? 0 : 1, s = stopsOf(c.diff, dark), l = isOwn(c.diff) ? [s[0], s.at(-1)!] : [s[1], s.at(-2)!], ok = (x: string) => contrast(x, PANEL[t]) >= 3 && contrast(INK[t], over(x, PANEL[t], 0.55)) >= 4.5
  return (c.swap ? l.reverse() : l).map(x => shade(x, ok)) as [string, string]
}
function runs(c: Choice, eyes: Eye[]): [number, number] {
  const marks = [sides(c, true), sides(c, false)], cost = (i: number, j: number) => +(i !== 0) + +(j !== LAST)
  let best: [number, number] = [0, LAST], top = -1, change = 9
  // the runs are held against each other all the time, so they need more room between them. Blue and orange first, then a pair that keeps one of them, then the clearest of all
  for (let i = 0; i <= LAST; i++) for (let j = i + 1; j <= LAST; j++) {
    let m = 9
    for (const t of [0, 1]) for (const e of eyes) { const x = hex(RUNS[i][t]), y = hex(RUNS[j][t]); m = Math.min(m, apart(x, y, e) * 0.7, ...marks[t].flatMap(q => [apart(x, hex(q), e), apart(y, hex(q), e)])) }
    const n = m >= CLEAR ? cost(i, j) : 3
    if (n < change || (n === change && m > top)) { best = [i, j]; top = m; change = n }
  }
  return best
}
const memo = new Map<string, Tones>()
export function tones(c: Choice, dark: boolean): Tones {
  const id = [c.vision, c.diff, c.swap, c.marks, dark].join(), was = memo.get(id)
  if (was) return was
  const t = dark ? 0 : 1, eyes = VISIONS[c.vision].eyes, [lower, higher] = sides(c, dark), plain = c.diff === USUAL.diff && !c.swap && c.vision === 'usual', [i, j] = plain ? [0, LAST] : runs(c, eyes), [good, warn, bad] = MARKS[c.marks].set[t]
  const min = (a: string, l: string[]) => Math.min(...eyes.flatMap(e => l.map(q => apart(hex(a), hex(q), e))))
  // near is the paler sister of inside, half way to the grey of what cannot be compared: hills shade the land, so both steps have to be large
  const near = (x: string) => [0.4, 0.5, 0.6, 0.7, 0.8, 0.9].map(k => mix(x, GREY[t], k)).map(n => ({ n, d: Math.min(0.75 * min(n, [x]), min(n, [NOT[t], lower, higher])) })).reduce((a, b) => (b.d > a.d ? b : a))
  const far = (x: string) => Math.min(min(x, [lower, higher]), 1.3 * near(x).d), inside = INSIDE.map(x => x[t]).reduce((a, x) => (far(a) >= CLEAR || far(a) >= far(x) ? a : x))
  const r: Tones = { lower, higher, a: RUNS[i][t], b: RUNS[j][t], moved: i !== 0 || j !== LAST, good, warn, bad, ...(plain ? VERDICTS[t] : { inside, near: near(inside).n, low: lower, high: higher }) }
  if (memo.size > 100) memo.clear()
  memo.set(id, r)
  return r
}
const wash = (c: string, a: number) => `rgba(${hex(c).join(', ')}, ${a})`
/** The variables of styles.css that belong to a choice. Behind a line that is wrong lies more colour than behind one to look at. */
export function allCss(c: Choice, dark: boolean): Record<string, string> {
  const x = tones(c, dark), usual = x.bad === MARKS.greenred.set[dark ? 0 : 1][2]
  return {
    '--lower': x.lower, '--higher': x.higher, '--a': x.a, '--b': x.b, '--good': x.good, '--bad': x.bad, '--warn': x.warn, '--h-in': x.inside, '--h-near': x.near, '--h-low': x.low, '--h-high': x.high,
    '--bad-wash': usual ? (dark ? 'rgba(220, 60, 61, .14)' : 'rgba(192, 42, 44, .08)') : wash(x.bad, dark ? 0.24 : 0.16), '--warn-wash': usual ? (dark ? 'rgba(251, 179, 21, .11)' : 'rgba(190, 130, 0, .12)') : dark ? wash(x.warn, 0.06) : wash('#e8c53a', 0.13),
  }
}
/** Only what the choice changes. Nothing for the usual colours: then the stylesheet speaks for itself. */
export function cssOf(c: Choice, dark: boolean): Record<string, string> { const was = allCss(USUAL, dark); return Object.fromEntries(Object.entries(allCss(c, dark)).filter(([k, v]) => v !== was[k])) }
