/** Facts of the id raster that the map needs: extents, label anchors and which provinces touch. */
export interface Geo {
  width: number; height: number; ids: Uint16Array; max: number
  count: Uint32Array
  /** x0, y0, x1, y1 per province. */
  box: Int32Array
  /** Centre of the province, moved inside if it falls out. */
  cx: Float32Array; cy: Float32Array
  /** Touching pairs: a * 65536 + b, a < b. */
  pairs: Uint32Array
}
export function analyse(ids: Uint16Array, width: number, height: number): Geo {
  let max = 0
  for (let i = 0; i < ids.length; i++) if (ids[i] > max) max = ids[i]
  const n = max + 1, count = new Uint32Array(n), box = new Int32Array(n * 4), sx = new Float64Array(n), sy = new Float64Array(n)
  for (let i = 0; i < n; i++) { box[i * 4] = box[i * 4 + 1] = 1e9; box[i * 4 + 2] = box[i * 4 + 3] = -1 }
  const pairs = new Set<number>()
  for (let y = 0; y < height; y++) {
    const row = y * width
    let x = 0
    while (x < width) {
      const id = ids[row + x], x0 = x
      while (x < width && ids[row + x] === id) {
        if (y) { const u = ids[row + x - width]; if (u !== id) pairs.add(u < id ? u * 65536 + id : id * 65536 + u) }
        x++
      }
      const len = x - x0, b = id * 4
      count[id] += len; sx[id] += ((x0 + x - 1) / 2) * len; sy[id] += y * len
      if (x0 < box[b]) box[b] = x0
      if (x - 1 > box[b + 2]) box[b + 2] = x - 1
      if (y < box[b + 1]) box[b + 1] = y
      if (y > box[b + 3]) box[b + 3] = y
      const r = ids[row + (x < width ? x : 0)]
      if (r !== id) pairs.add(r < id ? r * 65536 + id : id * 65536 + r)
    }
  }
  const cx = new Float32Array(n), cy = new Float32Array(n)
  for (let i = 0; i < n; i++) {
    if (!count[i]) continue
    const mx = sx[i] / count[i], my = sy[i] / count[i]
    cx[i] = mx + 0.5; cy[i] = my + 0.5
    if (ids[Math.round(my) * width + Math.round(mx)] === i) continue
    let best = Infinity
    for (let y = box[i * 4 + 1]; y <= box[i * 4 + 3]; y++) for (let x = box[i * 4]; x <= box[i * 4 + 2]; x++) {
      if (ids[y * width + x] !== i) continue
      const d = (x - mx) ** 2 + (y - my) ** 2
      if (d < best) { best = d; cx[i] = x + 0.5; cy[i] = y + 0.5 }
    }
  }
  return { width, height, ids, max, count, box, cx, cy, pairs: Uint32Array.from(pairs) }
}
