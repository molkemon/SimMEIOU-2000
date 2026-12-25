export type ScaleKind = 'linear' | 'log' | 'quantile' | 'diverging'
export interface Scale {
  kind: ScaleKind; min: number; max: number; mid: number
  /** Position in the palette, 0 to 1. NaN when the scale has no place for the value (no value, or <= 0 on a log scale). */
  t(v: number): number
  inv(t: number): number
  ticks(n?: number): number[]
}
const clamp01 = (x: number) => (x < 0 ? 0 : x > 1 ? 1 : x)

export function sortedFinite(data: ArrayLike<number>): Float64Array {
  let n = 0
  const a = new Float64Array(data.length)
  for (let i = 0; i < data.length; i++) if (Number.isFinite(data[i])) a[n++] = data[i]
  return a.subarray(0, n).sort()
}
export function quantile(sorted: ArrayLike<number>, q: number): number {
  if (!sorted.length) return NaN
  const p = clamp01(q) * (sorted.length - 1), i = Math.floor(p), f = p - i
  return f ? sorted[i] * (1 - f) + sorted[i + 1] * f : sorted[i]
}
export function niceStep(span: number, n: number): number {
  const raw = span / Math.max(1, n), p = 10 ** Math.floor(Math.log10(raw)), r = raw / p
  return (r >= 7.07 ? 10 : r >= 3.16 ? 5 : r >= 1.41 ? 2 : 1) * p
}
export function linearTicks(min: number, max: number, n = 5): number[] {
  if (!(max > min)) return Number.isFinite(min) ? [min] : []
  const s = niceStep(max - min, n), out: number[] = []
  for (let k = Math.ceil(min / s - 1e-9); k * s <= max + s * 1e-9; k++) out.push(Number((k * s).toPrecision(12)))
  return out
}
export function logTicks(min: number, max: number, n = 6): number[] {
  if (!(min > 0) || !(max > min)) return []
  const lo = Math.floor(Math.log10(min)), hi = Math.ceil(Math.log10(max)), out: number[] = []
  const mult = hi - lo <= 2 ? [1, 2, 5] : hi - lo <= 4 ? [1, 3] : [1]
  const skip = Math.max(1, Math.ceil(((hi - lo) * mult.length) / (n * 1.6)))
  let i = 0
  for (let e = lo; e <= hi; e++) for (const m of mult) {
    const v = Number((m * 10 ** e).toPrecision(6))
    if (v >= min * 0.999 && v <= max * 1.001 && i++ % skip === 0) out.push(v)
  }
  return out.length > 1 ? out : linearTicks(min, max, n)
}

export function makeScale(kind: ScaleKind, min: number, max: number, sorted: Float64Array = new Float64Array(), mid = 0): Scale {
  if (kind === 'log') {
    const pos = min > 0 ? min : quantile(sorted.filter(v => v > 0), 0) || 1e-3
    const lo = Math.log(pos), hi = Math.log(Math.max(max, pos * 1.0001)), span = hi - lo || 1
    return {
      kind, min: pos, max: Math.max(max, pos), mid,
      t: v => (v > 0 ? clamp01((Math.log(v) - lo) / span) : NaN),
      inv: t => Math.exp(lo + t * span), ticks: n => logTicks(pos, max, n),
    }
  }
  if (kind === 'quantile') {
    const s = sorted.filter(v => v >= min && v <= max)
    const rank = (v: number) => {
      let a = 0, b = s.length
      while (a < b) { const m = (a + b) >> 1; if (s[m] < v) a = m + 1; else b = m }
      let c = a, d = s.length
      while (c < d) { const m = (c + d) >> 1; if (s[m] <= v) c = m + 1; else d = m }
      return s.length > 1 ? clamp01(((a + c - 1) / 2) / (s.length - 1)) : 0.5
    }
    return {
      kind, min, max, mid, t: v => (Number.isNaN(v) ? NaN : rank(v)), inv: t => quantile(s, t),
      ticks: (n = 5) => Array.from({ length: n + 1 }, (_, i) => quantile(s, i / n)),
    }
  }
  if (kind === 'diverging') {
    const r = Math.max(Math.abs(max - mid), Math.abs(mid - min)) || 1
    return {
      kind, min: mid - r, max: mid + r, mid, t: v => (Number.isNaN(v) ? NaN : clamp01(0.5 + (v - mid) / (2 * r))),
      inv: t => mid + (t - 0.5) * 2 * r, ticks: n => linearTicks(mid - r, mid + r, n),
    }
  }
  const span = max - min || 1
  return { kind, min, max, mid, t: v => (Number.isNaN(v) ? NaN : clamp01((v - min) / span)), inv: t => min + t * span, ticks: n => linearTicks(min, max, n) }
}

/** Domain that ignores the outermost half percent, so one runaway province cannot flatten the map. */
export function autoDomain(sorted: Float64Array, kind: ScaleKind, mid = 0): [number, number] {
  if (!sorted.length) return [0, 1]
  if (kind === 'diverging') {
    const r = Math.max(Math.abs(quantile(sorted, 0.01) - mid), Math.abs(quantile(sorted, 0.99) - mid)) || Math.max(Math.abs(sorted[0] - mid), Math.abs(sorted[sorted.length - 1] - mid)) || 1
    return [mid - r, mid + r]
  }
  if (kind === 'quantile') return [sorted[0], sorted[sorted.length - 1]]
  if (kind === 'log') {
    const p = sorted.filter(v => v > 0)
    if (!p.length) return [0.001, 1]
    return [quantile(p, 0.01), quantile(p, 0.999)]
  }
  let lo = quantile(sorted, 0.005), hi = quantile(sorted, 0.985)
  if (lo > 0 && lo < hi * 0.35) lo = 0
  if (hi <= lo) { lo = sorted[0]; hi = sorted[sorted.length - 1] }
  return hi > lo ? [lo, hi] : [lo - 0.5, hi + 0.5]
}
/** Log for positive data over more than two decades, else linear. */
export function guessScale(sorted: Float64Array): ScaleKind {
  if (sorted.length < 5) return 'linear'
  const lo = quantile(sorted, 0.05), md = quantile(sorted, 0.5), hi = quantile(sorted, 0.98)
  return lo > 0 && md > 0 && hi / md > 12 ? 'log' : 'linear'
}
/** Histogram over the palette axis: bin i covers t in [i/n, (i+1)/n]. */
export function histogram(data: ArrayLike<number>, scale: Scale, n: number): Uint32Array {
  const h = new Uint32Array(n)
  for (let i = 0; i < data.length; i++) {
    const t = scale.t(data[i])
    if (!Number.isNaN(t)) h[Math.min(n - 1, Math.floor(t * n))]++
  }
  return h
}
