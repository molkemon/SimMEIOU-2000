import { analyse } from '../lib/geo'
import { decodePng } from '../lib/png'

self.onmessage = async (m: MessageEvent<{ url: string }>) => {
  try {
    const r = await fetch(m.data.url, { credentials: 'same-origin' })
    if (!r.ok) throw new Error(`The province map could not be loaded (${r.status})`)
    const p = await decodePng(await r.arrayBuffer()), n = p.width * p.height, ids = new Uint16Array(n), c = p.channels, d = p.data
    if (c < 3) throw new Error('The province map must be an RGB image')
    for (let i = 0, o = 0; i < n; i++, o += c) ids[i] = (d[o] << 16) | (d[o + 1] << 8) | d[o + 2]
    const g = analyse(ids, p.width, p.height)
    ;(self as unknown as Worker).postMessage({ geo: g }, [ids.buffer, g.count.buffer, g.box.buffer, g.cx.buffer, g.cy.buffer, g.pairs.buffer])
  } catch (e) { self.postMessage({ error: (e as Error).message }) }
}
