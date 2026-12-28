/** Colours as numbers: OKLab, contrast, and how people with a colour blindness see them. */
export type RGB = [number, number, number]
/** #rrggbb, or #rgb: the build shortens colours of the stylesheet. */
export const hex = (s: string): RGB => (s.length < 7 ? [1, 2, 3].map(i => parseInt(s[i] + s[i], 16)) : [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16))) as RGB
export const toHex = (c: ArrayLike<number>) => `#${Array.from(c, v => Math.round(v).toString(16).padStart(2, '0')).join('')}`
/** What somebody types or pastes: with or without #, three or six digits. */
export function readHex(s: string): string | undefined {
  const m = /^\s*#?([0-9a-f]{3}|[0-9a-f]{6})\s*$/i.exec(s)?.[1].toLowerCase()
  return m && `#${m.length === 3 ? [...m].map(c => c + c).join('') : m}`
}
const lin = (c: number) => ((c /= 255) <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
const gam = (c: number) => Math.round(255 * Math.min(1, Math.max(0, c <= 0.0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - 0.055)))
export function toLab([r, g, b]: RGB): RGB {
  const R = lin(r), G = lin(g), B = lin(b)
  const l = Math.cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B)
  const m = Math.cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B)
  const s = Math.cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B)
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s]
}
export function fromLab([L, a, b]: RGB): RGB {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3
  return [gam(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s), gam(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s), gam(-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s)]
}
export const oklch = (L: number, C: number, h: number): RGB => fromLab([L, C * Math.cos((h * Math.PI) / 180), C * Math.sin((h * Math.PI) / 180)])
/** The same colour, lighter or darker. */
export const withL = (c: string, L: number) => { const [, a, b] = toLab(hex(c)); return toHex(fromLab([L, a, b])) }
/** t of b in a, in OKLab. */
export const mix = (a: string, b: string, t: number) => { const x = toLab(hex(a)), y = toLab(hex(b)); return toHex(fromLab(x.map((v, i) => v * (1 - t) + y[i] * t) as RGB)) }

const lum = (c: RGB) => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])
/** Contrast as the web guidelines count it, 1 to 21. */
export function contrast(a: string, b: string): number { const x = lum(hex(a)), y = lum(hex(b)); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05) }
/** a drawn over b with that opacity, as the browser mixes it. */
export const over = (a: string, b: string, alpha: number) => { const x = hex(a), y = hex(b); return toHex(x.map((v, i) => v * alpha + y[i] * (1 - alpha))) }
/** The nearest lighter or darker shade of a colour for which `ok` holds: hue and strength stay as far as they can. */
export function shade(c: string, ok: (c: string) => boolean): string {
  if (ok(c)) return c
  const L = toLab(hex(c))[0]
  for (let d = 0.01; d < 1; d += 0.01) for (const l of [L + d, L - d]) if (l > 0 && l < 1) { const x = withL(c, l); if (ok(x)) return x }
  return c
}

export type Sight = 'deutan' | 'protan' | 'tritan'
export const SIGHTS: Sight[] = ['deutan', 'protan', 'tritan']
/** Machado, Oliveira and Fernandes 2009, a cone type missing completely; for linear light. */
export const SEE: Record<Sight, number[]> = {
  protan: [0.152286, 1.052583, -0.204868, 0.114503, 0.786281, 0.099216, -0.003882, -0.048116, 1.051998],
  deutan: [0.367322, 0.860646, -0.227968, 0.280085, 0.672501, 0.047413, -0.01182, 0.04294, 0.968881],
  tritan: [1.255528, -0.076749, -0.178779, -0.078411, 0.930809, 0.147602, 0.004733, 0.691367, 0.3039],
}
/** A colour as somebody with that colour blindness sees it. */
export function seen(c: RGB, by: Sight | null): RGB {
  if (!by) return c
  const l = c.map(lin), m = SEE[by]
  return [0, 3, 6].map(i => gam(m[i] * l[0] + m[i + 1] * l[1] + m[i + 2] * l[2])) as RGB
}
/** Distance of two colours in OKLab for that eye. 0.02 is just visible side by side, black and white are 1 apart. */
export function apart(a: RGB, b: RGB, by: Sight | null = null): number { const x = toLab(seen(a, by)), y = toLab(seen(b, by)); return Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]) }
