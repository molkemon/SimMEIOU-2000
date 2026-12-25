const cache = new Map<string, Intl.NumberFormat>()
function nf(max: number, min = 0) {
  const k = `${max}/${min}`
  let f = cache.get(k)
  if (!f) cache.set(k, (f = new Intl.NumberFormat('en-US', { maximumFractionDigits: max, minimumFractionDigits: min })))
  return f
}
export const MINUS = '\u2212'
const neg = (s: string) => s.replace('-', MINUS)

/** Compact number for labels: 1,284 / 12.9K / 4.2M / 0.013. */
export function fmt(v: number | null | undefined, digits = 3): string {
  if (v == null || Number.isNaN(v)) return '–'
  if (!Number.isFinite(v)) return v > 0 ? '∞' : `${MINUS}∞`
  const a = Math.abs(v)
  if (a === 0) return '0'
  for (const [d, u] of [[1e12, 'T'], [1e9, 'B'], [1e6, 'M'], [1e4, 'K']] as const)
    if (a >= d) return neg(nf(Math.max(0, digits - 1 - Math.floor(Math.log10(a / (u === 'K' ? 1e3 : d))))).format(v / (u === 'K' ? 1e3 : d))) + u
  if (a >= 1000) return neg(nf(0).format(v))
  if (a < 1e-4) return neg(v.toExponential(1))
  return neg(nf(Math.min(8, Math.max(0, digits - 1 - Math.floor(Math.log10(a))))).format(v))
}
/** Full number for tables and exact read-outs: EU4 variables have three decimals. */
export function full(v: number | null | undefined, digits = 3): string {
  if (v == null || Number.isNaN(v)) return '–'
  if (!Number.isFinite(v)) return fmt(v)
  const a = Math.abs(v)
  return neg(nf(a >= 1e6 ? 0 : a >= 1e4 ? Math.min(1, digits) : a > 0 && a < 0.01 ? 5 : digits, a >= 1e4 ? 0 : 0).format(v))
}
/** Decimals that suit a whole column, so that the points line up. EU4 keeps three. */
export const decimals = (max: number) => (max >= 1e5 ? 0 : max >= 1e4 ? 1 : max >= 1000 ? 2 : 3)
export const fixed = (v: number, d: number) => neg(nf(d, d).format(Number(v.toFixed(d)) || 0))
export const signed = (v: number | null | undefined, f: (v: number) => string = fmt) => (v == null || Number.isNaN(v) ? '–' : v > 0 ? `+${f(v)}` : f(v))
export function pct(v: number | null | undefined, digits = 1): string {
  if (v == null || !Number.isFinite(v)) return '–'
  const s = nf(Math.abs(v) >= 10 ? 0 : digits).format(v * 100 === 0 ? 0 : v * 100)
  return `${neg(s)}%`
}
/** A change in percent. A tiny one keeps a digit that is not 0: +0% beside two different values would be a riddle. */
export function signedPct(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return '–'
  const a = Math.abs(v) * 100, sign = v > 0 ? '+' : ''
  return a > 0 && a < 0.05 ? (a < 0.0001 ? `${v > 0 ? '+' : MINUS}0.0…%` : `${v > 0 ? '+' : MINUS}${nf(4).format(Number(a.toPrecision(1)))}%`) : sign + pct(v)
}
export function duration(s: number | null | undefined): string {
  if (s == null || !Number.isFinite(s)) return '–'
  if (s < 10) return `${s.toFixed(1)} s`
  if (s < 90) return `${Math.round(s)} s`
  const m = Math.floor(s / 60)
  return m < 60 ? `${m} min ${Math.round(s % 60)} s` : `${Math.floor(m / 60)} h ${m % 60} min`
}
export function ago(date: string | null | undefined, now = Date.now()): string {
  if (!date) return '–'
  const s = (now - Date.parse(date)) / 1000
  if (Number.isNaN(s)) return date
  if (s < 60) return 'now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  if (s < 86400 * 30) return `${Math.floor(s / 86400)} d ago`
  return day(date)
}
export const day = (d: string) => (d ? d.slice(0, 10) : '–')
export const short = (sha?: string) => (sha ? sha.slice(0, 9) : '')
/** Exact value of a script number, without float noise. */
export const lit = (v: number) => String(Number(v.toFixed(6)))
/** One scale for values that stand side by side, joined with the unit: 419,600 thousand is 419.6 million, and its range is written the same way. */
export function scaled(values: (number | null | undefined)[], unit = '', digits = 4): { f: (v: number | null | undefined) => string; unit: string } {
  const m = unit.match(/^thousand\b(.*)$/)
  if (!m) return { f: v => fmt(v, digits), unit: unit === 'degC' ? '°C' : unit }
  const top = Math.max(0, ...values.filter((v): v is number => v != null && Number.isFinite(v)).map(Math.abs)) * 1000, [d, u] = top >= 1e9 ? [1e9, 'billion'] : top >= 1e6 ? [1e6, 'million'] : top >= 1e4 ? [1e3, 'thousand'] : [1, m[1] ? '' : 'people']
  return { f: v => (v == null ? '–' : fmt((v * 1000) / d, digits)), unit: `${u}${m[1]}`.trim() }
}
/** Numbers along an axis: as many digits as it takes to tell them apart. */
export function axis(ticks: number[], f: (v: number, digits?: number) => string = fmt): (v: number) => string {
  for (let d = 3; d < 9; d++) if (new Set(ticks.map(t => f(t, d))).size === new Set(ticks).size) return v => f(v, d)
  return v => f(v)
}
/** A range that does not turn a difference in the last digits into a cliff: at least 1 % of the value high. */
export function steady(lo: number, hi: number, part = 0.01): [number, number] {
  const want = Math.max(Math.abs(lo), Math.abs(hi)) * part, more = (want - (hi - lo)) / 2
  return more > 0 ? [lo - more, hi + more] : [lo, hi]
}
