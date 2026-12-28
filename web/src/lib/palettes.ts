import { fromLab, hex, mix, oklch, type RGB, toLab, withL } from './colour'
export { oklch, type RGB }

/** 256 colours, interpolated in OKLab. */
export function ramp(stops: string[]): Uint8Array {
  const lab = stops.map(s => toLab(hex(s))), out = new Uint8Array(256 * 3)
  for (let i = 0; i < 256; i++) {
    const p = (i / 255) * (lab.length - 1), k = Math.min(lab.length - 2, Math.floor(p)), f = p - k
    out.set(fromLab(lab[k].map((v, j) => v * (1 - f) + lab[k + 1][j] * f) as RGB), i * 3)
  }
  return out
}
interface Def { label: string; diverging?: boolean; dark: string[]; light?: string[] }
const rev = (a: string[]) => [...a].reverse()
const BLUES = ['#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#1757ac', '#0e3d7e']
const MID = ['#8b9496', '#f3f4f2']
export const PALETTES: Record<string, Def> = {
  survey: { label: 'Survey', dark: ['#173640', '#1f5a62', '#358174', '#72a877', '#bcca80', '#f6eebb'], light: ['#f1eec4', '#c5cf8a', '#7fb07f', '#3f8a7c', '#245f69', '#163a48'] },
  blue: { label: 'Blue', dark: rev(BLUES), light: BLUES },
  ember: { label: 'Ember', dark: ['#33211f', '#6b2f23', '#a94a22', '#db7a2c', '#f2b45a', '#fdebb8'], light: ['#fbe9bf', '#f2b866', '#dd7f33', '#ad4b24', '#722f22', '#3a1d1a'] },
  viridis: { label: 'Viridis', dark: ['#440154', '#414487', '#2a788e', '#22a884', '#7ad151', '#fde725'], light: ['#fde725', '#7ad151', '#22a884', '#2a788e', '#414487', '#440154'] },
  grey: { label: 'Grey', dark: ['#26333a', '#5b6b72', '#98a6ab', '#eef3f4'], light: ['#eef1f2', '#a9b4b8', '#66757b', '#232f35'] },
  // the first one is what everybody starts with. Where one of these is too near to the colours of run A and B, those give way (lib/scheme.ts). The middle is lighter than land without a value
  purplegreen: { label: 'Purple to green', diverging: true, dark: ['#d59bff', '#a86ade', '#8d7c9c', '#8b9496', '#5f9a7b', '#2fb068', '#8df0a4'], light: ['#4f1b86', '#8e55c4', '#cdb3e4', '#f3f4f2', '#a9d9b4', '#3f9d5e', '#0d5a2c'] },
  redgreen: { label: 'Red to green', diverging: true, dark: ['#ff8f84', '#e0524f', '#a3696b', '#8b9496', '#5f9a7b', '#2fb068', '#8df0a4'], light: ['#9c1f27', '#dc4a48', '#f3aba2', '#f3f4f2', '#a9d9b4', '#3f9d5e', '#0d5a2c'] },
  orangepurple: { label: 'Orange to purple', diverging: true, dark: ['#ffcf7a', '#ec8f2a', '#b08a5e', '#8b9496', '#8d7fb0', '#9a6ff0', '#cdb0ff'], light: ['#7a3a00', '#cf7414', '#f2c78f', '#f3f4f2', '#c9bce8', '#7d55c4', '#44208a'] },
  redblue: { label: 'Red to blue', diverging: true, dark: ['#ff8f84', '#e0524f', '#a3696b', '#8b9496', '#5c86ad', '#3d8fe6', '#9ccbff'], light: ['#9c1f27', '#dc4a48', '#f3aba2', '#f3f4f2', '#9fc7f2', '#2f7fd8', '#124a92'] },
  browngreen: { label: 'Brown to teal', diverging: true, dark: ['#ffce7a', '#d08c3a', '#a18a68', '#8b9496', '#5a9a90', '#2fb3a0', '#96f0dc'], light: ['#7a4410', '#c17a26', '#eac58d', '#f3f4f2', '#96d3c0', '#2b9a80', '#0c5748'] },
  blueorange: { label: 'Blue to orange', diverging: true, dark: ['#8cc4ff', '#4b97f5', '#6d8bb0', '#8b9496', '#b08a5e', '#ec8f2a', '#ffcf7a'], light: ['#0f3f86', '#2f7fd8', '#9fc7f2', '#f3f4f2', '#f2c78f', '#cf7414', '#7a3a00'] },
}
export const SEQUENTIAL = Object.keys(PALETTES).filter(k => !PALETTES[k].diverging)
export const DIVERGING = Object.keys(PALETTES).filter(k => PALETTES[k].diverging)

/** A palette somebody made. Its code is all there is to it, so a link or a remembered value works without the list it came from: d-low-middle-high for a difference (middle "auto" fits each theme), s-low-high or s-low-middle-high for plain values. */
const OWN_CODE = /^(?:d-[0-9a-f]{6}-(?:[0-9a-f]{6}|auto)-[0-9a-f]{6}|s-[0-9a-f]{6}(?:-[0-9a-f]{6})?-[0-9a-f]{6})$/
export const isOwn = (name: string) => OWN_CODE.test(name)
export const known = (name: string) => Object.hasOwn(PALETTES, name) || isOwn(name)
export const diverges = (name: string) => (isOwn(name) ? name[0] === 'd' : !!PALETTES[name]?.diverging)
/** The ends of a difference stay visible beside its middle and on the land of both themes, so very dark or light ones move a little. */
const REACH = [[0.52, 0.93], [0.28, 0.7]]
export function stopsOf(name: string, dark: boolean): string[] {
  if (isOwn(name)) {
    const c = name.slice(2).split('-').map(x => (x === 'auto' ? MID[dark ? 0 : 1] : `#${x}`))
    if (name[0] === 's') return c
    const [lo, hi] = REACH[dark ? 0 : 1], fit = (x: string) => { const L = toLab(hex(x))[0], l = Math.min(hi, Math.max(lo, L)); return l === L ? x : withL(x, l) }
    const [a, m, b] = [fit(c[0]), c[1], fit(c[2])]
    // the colours hold on for a while before they fade into the middle, as in the ready ones: small differences stay visible
    return [a, mix(a, m, 0.3), m, mix(b, m, 0.3), b]
  }
  const p = PALETTES[name] ?? PALETTES.survey
  return dark ? p.dark : p.light ?? p.dark
}
const done = new Map<string, Uint8Array>()
export function palette(name: string, dark: boolean, reverse = false): Uint8Array {
  const id = `${name}/${dark}/${reverse}`
  let r = done.get(id)
  if (!r) {
    const s = stopsOf(name, dark)
    if (done.size > 300) done.clear()          // while somebody drags a colour every step is a palette
    done.set(id, (r = ramp(reverse ? rev(s) : s)))
  }
  return r
}
export const cssAt = (p: Uint8Array, t: number) => { const i = Math.round(Math.min(1, Math.max(0, t)) * 255) * 3; return `rgb(${p[i]},${p[i + 1]},${p[i + 2]})` }
export function cssGradient(p: Uint8Array, dir = 'to right') {
  return `linear-gradient(${dir}, ${Array.from({ length: 17 }, (_, i) => cssAt(p, i / 16)).join(',')})`
}
export function hash(s: string): number {
  let h = 2166136261
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619)
  h ^= h >>> 15; h = Math.imul(h, 0x2c1b3c6d); h ^= h >>> 12
  return h >>> 0
}
/** Stable colour of a named category on the map (culture, religion, node). The name is always on hover. */
export function categoryColor(name: string, dark: boolean): RGB {
  const h = hash(name)
  return oklch((dark ? 0.46 : 0.66) + ((h >>> 10) % 5) * 0.045, 0.06 + ((h >>> 20) % 4) * 0.022, h % 360)
}
/** Colours of chart series (dark, light), each at least 3:1 against its background. Lines cross freely, so no two that somebody could confuse share a line pattern: checked for all pairs. With red-green blindness amber and red come close, for that there are other sets in LINES. */
export const SERIES = [
  ['#338ced', '#257de0'], ['#e76624', '#cf4d10'], ['#00a888', '#007f68'], ['#d28e05', '#a87900'],
  ['#e24d8b', '#d23f7e'], ['#0aac23', '#008a17'], ['#9887ef', '#6a4ce2'], ['#e0454f', '#c0202c'],
] as const
/** Line patterns. In the first eight: unbroken for blue, orange and teal, nearly unbroken for pink, green and violet, dash and dot for amber and red. From the ninth series on the colours come back with short dashes, from the 17th with dots. */
export const FIRST = ['', '', '', '10 3 2 3', '16 3', '16 3', '16 3', '10 3 2 3']
const LATER = ['5 3', '2 3.5'], LINES_B = ['1.5 3', '1.5 6', '1.5 3 1.5 9'], /** Lines that MEIOU itself draws dashed. */ OWN = ['8 6', '3 7']
export type LineSet = readonly (readonly [string, string])[]
/** Colours for lines and bars, always with the same patterns. The other two sets stay apart for people with a colour blindness: `faults` in lib/sight.ts measures it. */
export const LINES: Record<string, { label: string; set: LineSet }> = {
  usual: { label: 'Usual', set: SERIES },
  strong: { label: 'Strong contrast', set: [['#3383ff', '#003fab'], ['#f57400', '#7b4819'], ['#2edada', '#009b9b'], ['#ffb600', '#926600'], ['#c23ba3', '#8b1a73'], ['#87f49a', '#4f985c'], ['#b4a5ff', '#7a3efd'], ['#df6070', '#692e35']] },
  vivid: { label: 'Vivid', set: [['#3485cf', '#0084ff'], ['#b96e30', '#b17241'], ['#00fbdd', '#00584c'], ['#e9d93f', '#736900'], ['#ffa58e', '#af371a'], ['#56d752', '#008900'], ['#9855e1', '#5b1594'], ['#fb334f', '#ec334b']] },
}
export interface SeriesStyle { color: string; dash?: string }
/** The look of the n-th series. b: the same series of the second run, which is drawn thin and dotted. Beyond 24 there is only grey. */
export function seriesStyle(i: number, dark: boolean, b = false, set: LineSet = SERIES): SeriesStyle {
  const k = Math.floor(i / set.length), t = dark ? 0 : 1
  return k < 3 ? { color: set[i % set.length][t], dash: (b ? LINES_B[k] : k ? LATER[k - 1] : FIRST[i]) || undefined } : { color: dark ? '#7f8f95' : '#7b898e', dash: b ? '1.5 3' : undefined }
}
/** A good keeps its look in every graph, whatever other goods are drawn. */
const GOOD = ['food', 'salt', 'fib', 'fuel', 'raw', 'timber', 'exotic', 'consumer', 'military', 'naval', 'industrial', 'luxury', 'knowledge']
/** Looks of the lines of one of MEIOU's graphs. Its own colours repeat after ten; its dashed lines stay dashed. */
export function graphStyles(series: { name: string; style?: string }[], dark: boolean, b = false, set: LineSet = SERIES): SeriesStyle[] {
  const good = series.map(s => GOOD.findIndex(g => s.name.toLowerCase().startsWith(g)))
  if (series.length > 2 && good.every(g => g >= 0) && new Set(good).size === good.length) return good.map(g => seriesStyle(g, dark, b, set))
  const own = (s: { style?: string }) => !!s.style && s.style !== 'solid'
  if (series.length <= set.length) return series.map((s, i) => { const o = seriesStyle(i, dark, b, set); return own(s) ? { ...o, dash: OWN[+b] } : o })
  let solid = 0, dashed = 0
  return series.map(s => (own(s) ? { color: set[dashed++ % set.length][dark ? 0 : 1], dash: OWN[+b] } : seriesStyle(solid++, dark, b, set)))
}
