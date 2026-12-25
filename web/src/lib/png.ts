/**
 * Exact PNG decoder for the province id map. A canvas round trip may alter the values (colour management, privacy
 * noise in getImageData), and one wrong bit is another province.
 * Supports 8 bit greyscale, RGB, palette and RGBA without interlacing.
 */
export interface Raster { width: number; height: number; channels: number; data: Uint8Array }

export async function decodePng(buf: ArrayBuffer): Promise<Raster> {
  const v = new DataView(buf), b = new Uint8Array(buf)
  if (v.byteLength < 33 || v.getUint32(0) !== 0x89504e47) throw new Error('Not a PNG file')
  let width = 0, height = 0, type = 0
  let palette: Uint8Array | null = null
  const idat: Uint8Array<ArrayBuffer>[] = []
  for (let p = 8; p + 8 <= b.length;) {
    const len = v.getUint32(p), id = v.getUint32(p + 4), at = p + 8
    if (id === 0x49484452) {
      width = v.getUint32(at); height = v.getUint32(at + 4); type = b[at + 9]
      if (b[at + 8] !== 8 || b[at + 12] !== 0 || ![0, 2, 3, 6].includes(type)) throw new Error('Unsupported PNG layout')
    } else if (id === 0x504c5445) palette = b.subarray(at, at + len)
    else if (id === 0x49444154) idat.push(b.subarray(at, at + len) as Uint8Array<ArrayBuffer>)
    else if (id === 0x49454e44) break
    p = at + len + 4
  }
  const raw = new Uint8Array(await new Response(new Blob(idat).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer())
  const ch = type === 2 ? 3 : type === 6 ? 4 : 1, stride = width * ch
  if (raw.length < (stride + 1) * height) throw new Error('PNG data is incomplete')
  const out = new Uint8Array(stride * height)
  for (let y = 0; y < height; y++) {
    const f = raw[y * (stride + 1)], s = y * (stride + 1) + 1, o = y * stride, u = o - stride
    for (let x = 0; x < stride; x++) {
      const left = x >= ch ? out[o + x - ch] : 0, up = y ? out[u + x] : 0
      let add = 0
      if (f === 1) add = left
      else if (f === 2) add = up
      else if (f === 3) add = (left + up) >> 1
      else if (f === 4) {
        const c = x >= ch && y ? out[u + x - ch] : 0
        const pa = Math.abs(up - c), pb = Math.abs(left - c), pc = Math.abs(left + up - 2 * c)
        add = pa <= pb && pa <= pc ? left : pb <= pc ? up : c
      } else if (f > 4) throw new Error('Bad PNG filter')
      out[o + x] = raw[s + x] + add
    }
  }
  if (type !== 3) return { width, height, channels: ch, data: out }
  if (!palette) throw new Error('PNG palette is missing')
  const rgb = new Uint8Array(width * height * 3)
  for (let i = 0; i < out.length; i++) rgb.set(palette.subarray(out[i] * 3, out[i] * 3 + 3), i * 3)
  return { width, height, channels: 3, data: rgb }
}
