/** Writes a picture as a PNG with 256 colours: for flat drawings that is a third of the size and looks the same. */
const EXACT = 64
/** Palette and the picture in it. The most frequent colours are kept exactly, the others share the rest by median cut. */
export function quantise(px: Uint8ClampedArray): { palette: Uint8Array; index: Uint8Array } {
  const n = px.length >> 2, count = new Map<number, number>(), at = (i: number) => (px[i * 4] << 16) | (px[i * 4 + 1] << 8) | px[i * 4 + 2]
  for (let i = 0, last = -1, run = 0; i <= n; i++) { const c = i < n ? at(i) : -2; if (c === last) run++; else { if (last >= 0) count.set(last, (count.get(last) ?? 0) + run); last = c; run = 1 } }
  const all = [...count].sort((a, b) => b[1] - a[1]), keep = all.length <= 256 ? all : all.slice(0, EXACT), where = new Map<number, number>(), pal: number[] = keep.map(([c], i) => (where.set(c, i), c))
  type Box = { l: [number, number][]; ch: number; cost: number }
  const box = (l: [number, number][]): Box => {
    let ch = 0, cost = 0
    for (const s of [16, 8, 0]) { let w = 0, m = 0, q = 0; for (const [c, k] of l) { const v = (c >> s) & 255; w += k; m += v * k; q += v * v * k } const e = q - (m * m) / w; if (e > cost) { cost = e; ch = s } }
    return { l, ch, cost }
  }
  if (keep.length < all.length) {
    const boxes = [box(all.slice(EXACT))]
    while (boxes.length < 256 - EXACT) {
      let k = 0
      boxes.forEach((b, i) => { if (b.cost > boxes[k].cost) k = i })
      const b = boxes[k]
      if (b.cost <= 0) break
      let w = 0, m = 0
      for (const [c, q] of b.l) { w += q; m += ((c >> b.ch) & 255) * q }
      const cut = m / w, lo = b.l.filter(([c]) => ((c >> b.ch) & 255) <= cut), hi = b.l.filter(([c]) => ((c >> b.ch) & 255) > cut)
      boxes.splice(k, 1, box(lo), box(hi))
    }
    for (const b of boxes) { const s = [0, 0, 0]; let w = 0; for (const [c, k] of b.l) { w += k; s[0] += (c >> 16) * k; s[1] += ((c >> 8) & 255) * k; s[2] += (c & 255) * k; where.set(c, pal.length) } const [r, g, u] = s.map(v => Math.round(v / w)); pal.push((r << 16) | (g << 8) | u) }
  }
  const palette = new Uint8Array(pal.length * 3), index = new Uint8Array(n)
  pal.forEach((c, i) => { palette[i * 3] = c >> 16; palette[i * 3 + 1] = (c >> 8) & 255; palette[i * 3 + 2] = c & 255 })
  for (let i = 0, last = -1, k = 0; i < n; i++) { const c = at(i); if (c !== last) { last = c; k = where.get(c)! } index[i] = k }
  return { palette, index }
}
const CRC = Uint32Array.from({ length: 256 }, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0 })
function chunk(name: string, data: Uint8Array): Uint8Array<ArrayBuffer> {
  const out = new Uint8Array(12 + data.length), v = new DataView(out.buffer)
  v.setUint32(0, data.length); for (let i = 0; i < 4; i++) out[4 + i] = name.charCodeAt(i)
  out.set(data, 8)
  let c = 0xffffffff
  for (let i = 4; i < 8 + data.length; i++) c = CRC[(c ^ out[i]) & 255] ^ (c >>> 8)
  v.setUint32(8 + data.length, (c ^ 0xffffffff) >>> 0)
  return out
}
export async function encodePng(width: number, height: number, px: Uint8ClampedArray): Promise<Blob> {
  const { palette, index } = quantise(px), raw = new Uint8Array((width + 1) * height), head = new Uint8Array(13), v = new DataView(head.buffer)
  for (let y = 0; y < height; y++) raw.set(index.subarray(y * width, (y + 1) * width), y * (width + 1) + 1)
  v.setUint32(0, width); v.setUint32(4, height); head[8] = 8; head[9] = 3
  const data = new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new CompressionStream('deflate'))).arrayBuffer())
  return new Blob([Uint8Array.of(0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a), chunk('IHDR', head), chunk('PLTE', palette), chunk('IDAT', data), chunk('IEND', new Uint8Array(0))], { type: 'image/png' })
}
