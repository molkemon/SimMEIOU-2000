/**
 * Is a difference between two runs an effect, or only the dice?
 *
 * The same rule as server/simlab/ensembles.py, here for formulas. Both sides have several seeds: paired by seed when the
 * seed lists agree (d = B - A per seed, t = mean / (sd / sqrt n), n - 1 degrees of freedom), else Welch's t.
 * clear: above the two sided 99 % limit of Student's t, weak: above the 90 % limit, noise: the rest.
 * One run per side: the difference is held against the spread of a baseline ensemble, sd * sqrt(2) for two single runs.
 * Nothing to measure the dice with: unknown. No number is ever guessed.
 */
export const UNKNOWN = 0, NOISE = 1, WEAK = 2, CLEAR = 3
export type Signal = 0 | 1 | 2 | 3
export const SIGNAL_WORD = ['unknown', 'noise', 'weak', 'clear'] as const
export const SIGNAL_HINT = ['Not known: there is nothing to measure the dice with', 'Not more than the dice do by themselves', 'Perhaps real: above the 90 % limit', 'Real, more than the dice can do: above the 99 % limit. That says nothing about how big it is'] as const

/** Two sided 90 % and 99 % limits of Student's t for 1 to 30 degrees of freedom. */
const T90 = [6.314, 2.92, 2.353, 2.132, 2.015, 1.943, 1.895, 1.86, 1.833, 1.812, 1.796, 1.782, 1.771, 1.761, 1.753, 1.746, 1.74, 1.734, 1.729, 1.725, 1.721, 1.717, 1.714, 1.711, 1.708, 1.706, 1.703, 1.701, 1.699, 1.697]
const T99 = [63.657, 9.925, 5.841, 4.604, 4.032, 3.707, 3.499, 3.355, 3.25, 3.169, 3.106, 3.055, 3.012, 2.977, 2.947, 2.921, 2.898, 2.878, 2.861, 2.845, 2.831, 2.819, 2.807, 2.797, 2.787, 2.779, 2.771, 2.763, 2.756, 2.75]
export function critical(df: number): [number, number] {
  if (!(df >= 1)) return [Infinity, Infinity]
  const i = Math.min(30, Math.floor(df)) - 1
  return [T90[i], T99[i]]
}
const judge = (t: number, df: number): Signal => { const [weak, clear] = critical(df); return t > clear ? CLEAR : t > weak ? WEAK : NOISE }
const stat = (v: number[]) => { const n = v.length, m = v.reduce((a, b) => a + b, 0) / n; return { n, m, s2: n > 1 ? v.reduce((a, b) => a + (b - m) ** 2, 0) / (n - 1) : NaN } }
/** Differences below the last digit of an EU4 variable are none at all. */
const flat = (d: number, s: number) => Math.abs(d) < 5e-7 * Math.max(1, s)

export function signalOf(a: number[], b: number[], paired: boolean): Signal {
  const n = Math.min(a.length, b.length)
  if (paired && a.length === b.length) {
    const d: number[] = []
    for (let i = 0; i < n; i++) if (Number.isFinite(a[i]) && Number.isFinite(b[i])) d.push(b[i] - a[i])
    if (d.length < 2) return UNKNOWN
    const { m, s2, n: k } = stat(d)
    if (flat(m, Math.abs(a[0]))) return NOISE
    return s2 === 0 ? CLEAR : judge(Math.abs(m) / Math.sqrt(s2 / k), k - 1)
  }
  const x = stat(a.filter(Number.isFinite)), y = stat(b.filter(Number.isFinite))
  if (x.n < 2 || y.n < 2) return UNKNOWN
  const u = x.s2 / x.n, v = y.s2 / y.n, d = Math.abs(y.m - x.m)
  if (flat(d, Math.abs(x.m))) return NOISE
  return u + v === 0 ? CLEAR : judge(d / Math.sqrt(u + v), (u + v) ** 2 / (u ** 2 / (x.n - 1) + v ** 2 / (y.n - 1)))
}
/** Judges every row. members: one array of row values per seed. */
export function signals(a: ArrayLike<number>[], b: ArrayLike<number>[], paired: boolean, n: number): Uint8Array {
  const out = new Uint8Array(n)
  if (a.length < 2 || b.length < 2) return out
  for (let r = 0; r < n; r++) out[r] = signalOf(a.map(m => m[r]), b.map(m => m[r]), paired)
  return out
}
/** One run per side, the dice known from an ensemble of one unchanged version. */
export function signalsBy(a: ArrayLike<number>, b: ArrayLike<number>, floor: ArrayLike<number>[], n: number): Uint8Array {
  const out = new Uint8Array(n)
  if (floor.length < 3) return out
  for (let r = 0; r < n; r++) {
    const { s2, n: k } = stat(floor.map(f => f[r]).filter(Number.isFinite)), d = Math.abs(b[r] - a[r])
    if (!(k >= 3) || !Number.isFinite(d)) continue
    const s = Math.sqrt(2 * s2)
    out[r] = flat(d, Math.abs(a[r])) ? NOISE : s === 0 ? CLEAR : judge(d / s, k - 1)
  }
  return out
}
export function median(v: number[]): number {
  const s = v.filter(Number.isFinite).sort((x, y) => x - y), h = (s.length - 1) / 2
  return s.length ? (s[Math.floor(h)] + s[Math.ceil(h)]) / 2 : NaN
}
/** Median and band of several courses: lowest and highest below eight members, else the middle 80 %. */
export function bandOf(m: ArrayLike<number>[]): { mid: Float64Array; lo: Float64Array; hi: Float64Array } {
  const n = Math.min(...m.map(x => x.length)), mid = new Float64Array(n), lo = new Float64Array(n), hi = new Float64Array(n)
  for (let i = 0; i < n; i++) {
    const s = m.map(x => x[i]).filter(Number.isFinite).sort((a, b) => a - b), q = (p: number) => { const x = p * (s.length - 1), k = Math.floor(x); return s.length ? s[k] + (s[Math.min(s.length - 1, k + 1)] - s[k]) * (x - k) : NaN }
    mid[i] = q(0.5); lo[i] = q(s.length < 8 ? 0 : 0.1); hi[i] = q(s.length < 8 ? 1 : 0.9)
  }
  return { mid, lo, hi }
}
