import { apart, hex, type RGB, seen, type Sight, SIGHTS, toLab } from './colour'
import { diverges, FIRST, LINES, type LineSet, palette } from './palettes'

/** What has to stay apart for somebody to count as able to read the colours, as distances in OKLab. Stricter than "just visible": provinces and lines are not looked at side by side. */
export const NEED = { /** Any clearly low colour against any clearly high one. */ sides: 0.14, /** An end against the middle. */ middle: 0.12, /** Neighbours of nine steps along a ramp. */ step: 0.045, /** Two lines with the same pattern. */ lines: 0.1, /** Two lines with different patterns. */ patterns: 0.05, /** Good, warning and bad. */ marks: 0.13 }
export type Eye = Sight | null
export const EYES: Eye[] = [null, ...SIGHTS]
const at = (p: Uint8Array, t: number) => { const i = Math.round(t * 255) * 3; return [p[i], p[i + 1], p[i + 2]] as RGB }
const THEMES = [true, false]

/** The weakest places of a difference palette for one eye, in the worse of both themes. */
export function measureSides(name: string, eye: Eye): { sides: number; middle: number } {
  let sides = 9, middle = 9
  for (const dark of THEMES) {
    const p = palette(name, dark)
    for (let a = 0; a <= 5; a++) for (let b = 0; b <= 5; b++) sides = Math.min(sides, apart(at(p, a / 20), at(p, 1 - b / 20), eye))
    for (const t of [0, 1]) middle = Math.min(middle, apart(at(p, t), at(p, 0.5), eye))
  }
  return { sides, middle }
}
/** The smallest step of a ramp for one eye, and whether it only gets lighter or only darker. */
export function measureRamp(name: string, eye: Eye): { step: number; even: boolean } {
  let step = 9, even = true
  for (const dark of THEMES) {
    const p = palette(name, dark), c = Array.from({ length: 9 }, (_, i) => at(p, i / 8)), L = c.map(x => toLab(seen(x, eye))[0]), up = L[8] > L[0]
    for (let i = 1; i < 9; i++) { step = Math.min(step, apart(c[i - 1], c[i], eye)); if (L[i] > L[i - 1] !== up) even = false }
  }
  return { step, even }
}
/** Closest two of the eight lines, among those with the same pattern and among the others. */
export function measureLines(set: LineSet, eye: Eye): { same: number; other: number } {
  let same = 9, other = 9
  for (const t of [0, 1]) for (let i = 0; i < set.length; i++) for (let j = 0; j < i; j++) { const d = apart(hex(set[i][t]), hex(set[j][t]), eye); if (FIRST[i] === FIRST[j]) same = Math.min(same, d); else other = Math.min(other, d) }
  return { same, other }
}
export const closest = (l: string[], eye: Eye) => { let m = 9; for (let i = 0; i < l.length; i++) for (let j = 0; j < i; j++) m = Math.min(m, apart(hex(l[i]), hex(l[j]), eye)); return m }

const memo = new Map<string, Eye[]>()
/** Eyes for which a palette is hard to read. null among them: for everybody. */
export function faults(name: string): Eye[] {
  let r = memo.get(name)
  if (!r) {
    r = EYES.filter(e => { if (!diverges(name)) { const m = measureRamp(name, e); return m.step < NEED.step || !m.even } const m = measureSides(name, e); return m.sides < NEED.sides || m.middle < NEED.middle })
    if (memo.size > 300) memo.clear()
    memo.set(name, r)
  }
  return r
}
export const lineFaults = (id: string): Eye[] => EYES.filter(e => { const m = measureLines(LINES[id].set, e); return m.same < NEED.lines || m.other < NEED.patterns })
/** The mark behind a name in the lists: only what was measured. */
export function safeFor(f: Eye[]): string {
  const rg = !f.includes('deutan') && !f.includes('protan'), by = !f.includes('tritan')
  return f.includes(null) ? '' : rg && by ? 'colour-blind safe' : rg ? 'safe for red-green blindness' : by ? 'safe for blue-yellow blindness' : ''
}
/** The same in two or three words, for every entry of a list. Colours without a mark say so too. */
export function markFor(f: Eye[]): string {
  const s = safeFor(f)
  return s === 'safe for red-green blindness' ? 'red-green safe' : s === 'safe for blue-yellow blindness' ? 'blue-yellow safe' : s || 'not colour-blind safe'
}
/** The honest word about colours that fail. */
export function hardFor(f: Eye[]): string {
  if (f.includes(null)) return 'Hard to tell apart for everybody.'
  const rg = f.includes('deutan') || f.includes('protan'), by = f.includes('tritan')
  return rg || by ? `Hard to tell apart for people with ${[rg && 'red-green', by && 'blue-yellow'].filter(Boolean).join(' or ')} blindness.` : ''
}
