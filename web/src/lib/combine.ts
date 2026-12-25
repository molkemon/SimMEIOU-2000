/**
 * The order in which seeds, provinces and formulas come together. The rule stands in server/simlab/aggregate.py: every seed is
 * worked out completely by itself, provinces combined (by the server) and formulas applied (here), and the median comes last.
 */

/** The median of the seeds, row by row. A seed whose formula has no result there does not count. */
export function overSeeds(l: ArrayLike<number>[]): Float64Array {
  if (l.length === 1) return Float64Array.from(l[0])
  const n = l[0]?.length ?? 0, out = new Float64Array(n), v: number[] = []
  for (let r = 0; r < n; r++) {
    v.length = 0
    for (const s of l) if (s[r] === s[r]) v.push(s[r])
    v.sort((a, b) => a - b)
    const h = (v.length - 1) / 2
    out[r] = v.length ? (v[Math.floor(h)] === v[Math.ceil(h)] ? v[Math.floor(h)] : (v[Math.floor(h)] + v[Math.ceil(h)]) / 2) : NaN
  }
  return out
}

/** For the game a value that is not set is 0. In a formula it counts so where another key of the formula has a value; where none has one the row stays empty. */
export function unsetAsZero(cols: Float64Array[]): void {
  if (cols.length < 2) return
  for (let r = 0; r < cols[0].length; r++) {
    let any = false
    for (const c of cols) if (c[r] === c[r]) { any = true; break }
    if (any) for (const c of cols) if (c[r] !== c[r]) c[r] = 0
  }
}
