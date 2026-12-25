export type RGB = [number, number, number]
const hex = (s: string): RGB => [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16)) as RGB
const lin = (c: number) => ((c /= 255) <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
const gam = (c: number) => Math.round(255 * Math.min(1, Math.max(0, c <= 0.0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - 0.055)))
function toLab([r, g, b]: RGB): RGB {
  const R = lin(r), G = lin(g), B = lin(b)
  const l = Math.cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B)
  const m = Math.cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B)
  const s = Math.cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B)
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s]
}
function fromLab([L, a, b]: RGB): RGB {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3
  return [gam(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s), gam(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s), gam(-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s)]
}
export const oklch = (L: number, C: number, h: number): RGB => fromLab([L, C * Math.cos((h * Math.PI) / 180), C * Math.sin((h * Math.PI) / 180)])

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
export const PALETTES: Record<string, Def> = {
  survey: { label: 'Survey', dark: ['#173640', '#1f5a62', '#358174', '#72a877', '#bcca80', '#f6eebb'], light: ['#f1eec4', '#c5cf8a', '#7fb07f', '#3f8a7c', '#245f69', '#163a48'] },
  blue: { label: 'Blue', dark: rev(BLUES), light: BLUES },
  ember: { label: 'Ember', dark: ['#33211f', '#6b2f23', '#a94a22', '#db7a2c', '#f2b45a', '#fdebb8'], light: ['#fbe9bf', '#f2b866', '#dd7f33', '#ad4b24', '#722f22', '#3a1d1a'] },
  viridis: { label: 'Viridis', dark: ['#440154', '#414487', '#2a788e', '#22a884', '#7ad151', '#fde725'], light: ['#fde725', '#7ad151', '#22a884', '#2a788e', '#414487', '#440154'] },
  grey: { label: 'Grey', dark: ['#26333a', '#5b6b72', '#98a6ab', '#eef3f4'], light: ['#eef1f2', '#a9b4b8', '#66757b', '#232f35'] },
  // blue and orange mean run A and run B, so a difference has other colours. The middle is lighter than land without a value
  purplegreen: { label: 'Purple to green', diverging: true, dark: ['#d59bff', '#a86ade', '#8d7c9c', '#8b9496', '#5f9a7b', '#2fb068', '#8df0a4'], light: ['#4f1b86', '#8e55c4', '#cdb3e4', '#f3f4f2', '#a9d9b4', '#3f9d5e', '#0d5a2c'] },
  browngreen: { label: 'Brown to teal', diverging: true, dark: ['#ffce7a', '#d08c3a', '#a18a68', '#8b9496', '#5a9a90', '#2fb3a0', '#96f0dc'], light: ['#7a4410', '#c17a26', '#eac58d', '#f3f4f2', '#96d3c0', '#2b9a80', '#0c5748'] },
  redblue: { label: 'Red to blue', diverging: true, dark: ['#ff8f84', '#e0524f', '#a3696b', '#8b9496', '#5c86ad', '#3d8fe6', '#9ccbff'], light: ['#9c1f27', '#dc4a48', '#f3aba2', '#f3f4f2', '#9fc7f2', '#2f7fd8', '#124a92'] },
}
export const SEQUENTIAL = Object.keys(PALETTES).filter(k => !PALETTES[k].diverging)
export const DIVERGING = Object.keys(PALETTES).filter(k => PALETTES[k].diverging)
const done = new Map<string, Uint8Array>()
export function palette(name: string, dark: boolean, reverse = false): Uint8Array {
  const id = `${name}/${dark}/${reverse}`
  let r = done.get(id)
  if (!r) {
    const p = PALETTES[name] ?? PALETTES.survey, s = dark ? p.dark : p.light ?? p.dark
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
/** Colours of chart series (dark, light), each at least 3:1 against its background. Lines cross freely, so no two that somebody could confuse share a line pattern: checked for all pairs, colour blindness included. */
export const SERIES = [
  ['#338ced', '#257de0'], ['#e76624', '#cf4d10'], ['#00a888', '#007f68'], ['#d28e05', '#a87900'],
  ['#e24d8b', '#d23f7e'], ['#0aac23', '#008a17'], ['#9887ef', '#6a4ce2'], ['#e0454f', '#c0202c'],
] as const
/** Line patterns. In the first eight: unbroken for blue, orange and teal, nearly unbroken for pink, green and violet, dash and dot for amber and red. From the ninth series on the colours come back with short dashes, from the 17th with dots. */
const FIRST = ['', '', '', '10 3 2 3', '16 3', '16 3', '16 3', '10 3 2 3'], LATER = ['5 3', '2 3.5'], LINES_B = ['1.5 3', '1.5 6', '1.5 3 1.5 9'], /** Lines that MEIOU itself draws dashed. */ OWN = ['8 6', '3 7']
export interface SeriesStyle { color: string; dash?: string }
/** The look of the n-th series. b: the same series of the second run, which is drawn thin and dotted. Beyond 24 there is only grey. */
export function seriesStyle(i: number, dark: boolean, b = false): SeriesStyle {
  const k = Math.floor(i / SERIES.length), t = dark ? 0 : 1
  return k < 3 ? { color: SERIES[i % SERIES.length][t], dash: (b ? LINES_B[k] : k ? LATER[k - 1] : FIRST[i]) || undefined } : { color: dark ? '#7f8f95' : '#7b898e', dash: b ? '1.5 3' : undefined }
}
export const seriesColor = (i: number, dark: boolean) => seriesStyle(i, dark).color
/** A good keeps its look in every graph, whatever other goods are drawn. */
const GOOD = ['food', 'salt', 'fib', 'fuel', 'raw', 'timber', 'exotic', 'consumer', 'military', 'naval', 'industrial', 'luxury', 'knowledge']
/** Looks of the lines of one of MEIOU's graphs. Its own colours repeat after ten; its dashed lines stay dashed. */
export function graphStyles(series: { name: string; style?: string }[], dark: boolean, b = false): SeriesStyle[] {
  const good = series.map(s => GOOD.findIndex(g => s.name.toLowerCase().startsWith(g)))
  if (series.length > 2 && good.every(g => g >= 0) && new Set(good).size === good.length) return good.map(g => seriesStyle(g, dark, b))
  const own = (s: { style?: string }) => !!s.style && s.style !== 'solid'
  if (series.length <= SERIES.length) return series.map((s, i) => { const o = seriesStyle(i, dark, b); return own(s) ? { ...o, dash: OWN[+b] } : o })
  let solid = 0, dashed = 0
  return series.map(s => (own(s) ? { color: SERIES[dashed++ % SERIES.length][dark ? 0 : 1], dash: OWN[+b] } : seriesStyle(solid++, dark, b)))
}
