import type { TableResult } from '../api/types'

/** Decodes the /table response: u32 rows, u32 columns, i32 row ids, then one little-endian Float32 block per column (all keys, once per seed), then the names of the rows as JSON. */
export function decodeTable(buf: ArrayBuffer, keys: string[], seeds = 1, names = 0): TableResult {
  if (buf.byteLength < 8) throw new Error('Table response is too short')
  const head = new DataView(buf)
  const rows = head.getUint32(0, true), n = head.getUint32(4, true)
  const need = 8 + rows * 4 * (n + 1)
  if (buf.byteLength !== need + names) throw new Error(`Table response has ${buf.byteLength} bytes, expected ${need + names}`)
  if (keys.length * seeds !== n) throw new Error(`Table response has ${n} columns, ${keys.length * seeds} were named`)
  const cols: Float32Array[] = []
  for (let c = 0; c < n; c++) cols.push(new Float32Array(buf, 8 + rows * 4 * (c + 1), rows))
  return { ids: new Int32Array(buf, 8, rows), keys, cols, ...(names && { names: JSON.parse(new TextDecoder().decode(new Uint8Array(buf, need))) as string[] }) }
}

export function encodeTable(ids: ArrayLike<number>, cols: ArrayLike<number>[]): ArrayBuffer {
  const rows = ids.length, buf = new ArrayBuffer(8 + rows * 4 * (cols.length + 1))
  const head = new DataView(buf)
  head.setUint32(0, rows, true); head.setUint32(4, cols.length, true)
  new Int32Array(buf, 8, rows).set(ids)
  cols.forEach((c, i) => new Float32Array(buf, 8 + rows * 4 * (i + 1), rows).set(c))
  return buf
}
