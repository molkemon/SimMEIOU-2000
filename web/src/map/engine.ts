import type { Geo } from '../lib/geo'
import { FRAG, VERT } from './shader'

export interface Camera { x: number; y: number; z: number }
export const FLAG = { selected: 1, hover: 2, dim: 4, water: 8 } as const
/** Province fills of one frame: RGBA per id, alpha 0 shows the ground. */
export interface Fill { a: Uint8Array; b?: Uint8Array | null }
export interface Borders { width: [number, number, number, number]; alpha: [number, number, number, number] }
export interface Theme { ink: string; sea: string; land: string; mark: string; hover: string }
type V3 = [number, number, number]
const rgb = (h: string): V3 => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255) as V3
const ROW = 256
export const MAX_ZOOM = 40
const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches

/** WebGL2 map: camera, drawing, hit test. Knows nothing about React or the meaning of the colours. */
export class MapEngine {
  readonly gl: WebGL2RenderingContext
  cam: Camera = { x: 2816, y: 900, z: 0.4 }
  width = 1; height = 1; dpr = 1
  geo: Geo | null = null
  swipe: number | null = null
  borders: (zoom: number) => Borders = () => ({ width: [0.4, 0.5, 0.7, 1], alpha: [0.3, 0.4, 0.5, 0.9] })
  /** Draws labels and the like above the map, in CSS pixels. */
  overlay: ((ctx: CanvasRenderingContext2D, e: MapEngine) => void) | null = null
  onCamera: (c: Camera) => void = () => {}
  minimap: { x: number; y: number; w: number; h: number } | null = null
  private prog: WebGLProgram; private loc: Record<string, WebGLUniformLocation | null> = {}
  private tex: Record<string, WebGLTexture> = {}
  private rows = 1; private attr = new Uint16Array(ROW * 4)
  private hasBg = false; private hasRelief = false
  private theme: Record<keyof Theme, V3> = { ink: [0, 0, 0], sea: [0, 0, 0], land: [0, 0, 0], mark: [1, 1, 1], hover: [1, 1, 1] }
  private frame = 0; private target: Camera | null = null; private flight: { from: Camera; to: Camera; t0: number; ms: number } | null = null
  private vel = { x: 0, y: 0 }; private anchor: { px: number; py: number } | null = null; private last = 0
  private ctx: CanvasRenderingContext2D
  canvas: HTMLCanvasElement; labels: HTMLCanvasElement
  dead = false

  constructor(canvas: HTMLCanvasElement, labels: HTMLCanvasElement) {
    this.canvas = canvas; this.labels = labels
    const gl = canvas.getContext('webgl2', { alpha: false, antialias: false, powerPreference: 'high-performance' })
    if (!gl) throw new Error('This browser cannot show the map: WebGL 2 is missing or switched off.')
    this.gl = gl; this.ctx = labels.getContext('2d')!
    const sh = (t: number, s: string) => { const x = gl.createShader(t)!; gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(`Map shader: ${gl.getShaderInfoLog(x)}`); return x }
    const p = (this.prog = gl.createProgram()!)
    gl.attachShader(p, sh(gl.VERTEX_SHADER, VERT)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, FRAG)); gl.linkProgram(p)
    if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) throw new Error(`Map shader: ${gl.getProgramInfoLog(p)}`)
    const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS) ?? 0
    for (let i = 0; i < n; i++) { const u = gl.getActiveUniform(p, i)!.name; this.loc[u] = gl.getUniformLocation(p, u) }
    gl.bindVertexArray(gl.createVertexArray())
    for (const k of ['ids', 'attr', 'colA', 'colB', 'bg', 'relief']) this.tex[k] = gl.createTexture()!
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1)
    this.grey('relief', 128); this.grey('bg', 20)
  }
  private grey(name: string, v: number) {
    const gl = this.gl
    gl.bindTexture(gl.TEXTURE_2D, this.tex[name])
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([v, v, v, 255]))
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR)
  }
  setGeo(geo: Geo) {
    const gl = this.gl, half = geo.width / 2
    this.geo = geo; this.rows = Math.ceil((geo.max + 1) / ROW)
    // the storage of a texture is fixed for ever, and another version of the mod can have another map
    gl.deleteTexture(this.tex.ids); this.tex.ids = gl.createTexture()!
    gl.bindTexture(gl.TEXTURE_2D_ARRAY, this.tex.ids)
    gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, gl.R16UI, half, geo.height, 2)
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 2); gl.pixelStorei(gl.UNPACK_ROW_LENGTH, geo.width)
    for (const l of [0, 1]) { gl.pixelStorei(gl.UNPACK_SKIP_PIXELS, l * half); gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, l, half, geo.height, 1, gl.RED_INTEGER, gl.UNSIGNED_SHORT, geo.ids) }
    gl.pixelStorei(gl.UNPACK_ROW_LENGTH, 0); gl.pixelStorei(gl.UNPACK_SKIP_PIXELS, 0); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1)
    gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MAG_FILTER, gl.NEAREST)
    this.attr = new Uint16Array(this.rows * ROW * 4)
    const blank = new Uint8Array(this.rows * ROW * 4)
    this.upload('colA', blank); this.upload('colB', blank); this.uploadAttr(); this.clamp(this.cam); this.draw()
  }
  async setImage(name: 'bg' | 'relief', url: string) {
    if (url === 'data:,') return
    const r = await fetch(url, { credentials: 'same-origin' })
    if (!r.ok || this.dead) return
    const blob = await r.blob(), gl = this.gl, max = gl.getParameter(gl.MAX_TEXTURE_SIZE) as number
    const small = max < 5632 || ((navigator as { deviceMemory?: number }).deviceMemory ?? 8) < 4 || name === 'relief'
    const im = await createImageBitmap(blob, small ? { resizeWidth: 2816, resizeHeight: 1152, resizeQuality: 'high' } : {})
    if (this.dead) return
    gl.bindTexture(gl.TEXTURE_2D, this.tex[name])
    gl.texImage2D(gl.TEXTURE_2D, 0, name === 'bg' ? gl.RGB8 : gl.R8, name === 'bg' ? gl.RGB : gl.RED, gl.UNSIGNED_BYTE, im)
    gl.generateMipmap(gl.TEXTURE_2D)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
    im.close()
    if (name === 'bg') this.hasBg = true; else this.hasRelief = true
    this.draw()
  }
  private upload(name: string, data: Uint8Array) {
    const gl = this.gl
    gl.bindTexture(gl.TEXTURE_2D, this.tex[name])
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, ROW, this.rows, 0, gl.RGBA, gl.UNSIGNED_BYTE, data)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST)
  }
  private uploadAttr() {
    const gl = this.gl
    gl.bindTexture(gl.TEXTURE_2D, this.tex.attr)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16UI, ROW, this.rows, 0, gl.RGBA_INTEGER, gl.UNSIGNED_SHORT, this.attr)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST)
  }
  /** Length of the arrays setFill and setGroups expect, in provinces. */
  get slots() { return this.rows * ROW }
  setFill(f: Fill) { if (!this.geo) return; this.upload('colA', f.a); this.upload('colB', f.b ?? f.a); this.draw() }
  /** Group numbers per province: country, area, and the group level that is emphasised. */
  setGroups(country: Uint16Array, area: Uint16Array, group: Uint16Array) {
    for (let i = 0; i < this.slots; i++) { this.attr[i * 4] = country[i] ?? 0; this.attr[i * 4 + 1] = area[i] ?? 0; this.attr[i * 4 + 2] = group[i] ?? 0 }
    this.uploadAttr(); this.draw()
  }
  setFlags(f: Uint8Array) { for (let i = 0; i < this.slots; i++) this.attr[i * 4 + 3] = f[i] ?? 0; if (this.geo) { this.uploadAttr(); this.draw() } }
  setTheme(t: Theme) { for (const k of Object.keys(t) as (keyof Theme)[]) this.theme[k] = rgb(t[k]); this.draw() }

  resize(w: number, h: number, dpr: number) {
    if (!w || !h) return
    this.width = w; this.height = h; this.dpr = dpr
    for (const c of [this.canvas, this.labels]) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr) }
    this.clamp(this.cam); this.paint()
  }
  // --- camera
  get minZoom() { const g = this.geo; return g ? Math.max(this.height / g.height, (this.width / g.width) * 0.6) : 0.2 }
  private clamp(c: Camera) {
    const g = this.geo
    if (!g) return c
    c.z = Math.min(MAX_ZOOM, Math.max(this.minZoom, c.z))
    const m = Math.min(g.height / 2, this.height / 2 / c.z)
    c.y = Math.min(g.height - m, Math.max(m, c.y))
    return c
  }
  private wrap() { const g = this.geo; if (g && !this.target && !this.flight) this.cam.x = ((this.cam.x % g.width) + g.width) % g.width }
  toMap(px: number, py: number, c = this.cam): [number, number] { return [c.x + (px - this.width / 2) / c.z, c.y + (py - this.height / 2) / c.z] }
  /** Screen position of a map point, on the copy of the world nearest to the middle. */
  toScreen(x: number, y: number): [number, number] {
    const W = this.geo?.width ?? 5632
    let d = (x - this.cam.x) % W
    if (d > W / 2) d -= W; else if (d < -W / 2) d += W
    return [this.width / 2 + d * this.cam.z, this.height / 2 + (y - this.cam.y) * this.cam.z]
  }
  hit(px: number, py: number): number {
    const g = this.geo
    if (!g) return 0
    const [x, y] = this.toMap(px, py), yi = Math.floor(y)
    return yi < 0 || yi >= g.height ? 0 : g.ids[yi * g.width + (((Math.floor(x) % g.width) + g.width) % g.width)]
  }
  setCamera(c: Camera) { this.stop(); this.cam = this.clamp({ ...c }); this.wrap(); this.draw() }
  stop() { this.target = null; this.flight = null; this.vel = { x: 0, y: 0 } }
  /** Zooms by a factor around a point of the screen, gliding. */
  zoomBy(f: number, px = this.width / 2, py = this.height / 2, smooth = true) {
    this.flight = null; this.vel = { x: 0, y: 0 }
    const from = this.target ?? this.cam, z = Math.min(MAX_ZOOM, Math.max(this.minZoom, from.z * f))
    const [mx, my] = this.toMap(px, py)
    const to = this.clamp({ x: mx - (px - this.width / 2) / z, y: my - (py - this.height / 2) / z, z })
    if (smooth && !calm()) { this.target = to; this.anchor = { px, py } } else { this.target = null; this.cam = to; this.wrap() }
    this.draw()
  }
  panBy(dx: number, dy: number) { this.target = null; this.flight = null; this.cam.x -= dx / this.cam.z; this.cam.y -= dy / this.cam.z; this.clamp(this.cam); this.wrap(); this.draw() }
  fling(vx: number, vy: number) { if (calm()) return; this.vel = { x: vx, y: vy }; this.draw() }
  flyTo(c: Camera, ms = 700) {
    const W = this.geo?.width ?? 5632, to = this.clamp({ ...c })
    while (to.x - this.cam.x > W / 2) to.x -= W
    while (to.x - this.cam.x < -W / 2) to.x += W
    this.stop()
    if (calm()) { this.cam = to; this.wrap() } else this.flight = { from: { ...this.cam }, to, t0: performance.now(), ms }
    this.draw()
  }
  /** Moves so that a box of map pixels is well in view. pad = covered screen edges: left, top, right, bottom. */
  fit(x0: number, y0: number, x1: number, y1: number, pad: [number, number, number, number] = [0, 0, 0, 0], max = 9) {
    const w = Math.max(80, this.width - pad[0] - pad[2]), h = Math.max(80, this.height - pad[1] - pad[3])
    const z = Math.min(max, (w * 0.72) / Math.max(6, x1 - x0), (h * 0.72) / Math.max(6, y1 - y0))
    this.flyTo({ x: (x0 + x1) / 2 + (pad[2] - pad[0]) / 2 / z, y: (y0 + y1) / 2 + (pad[3] - pad[1]) / 2 / z, z })
  }
  private step(now: number): boolean {
    const dt = Math.min(50, now - this.last || 16)
    if (this.flight) {
      const { from, to, t0, ms } = this.flight, t = Math.min(1, (now - t0) / ms), e = t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2
      // long flights rise in between, so that the way stays readable
      const far = Math.hypot(to.x - from.x, to.y - from.y), dip = Math.max(0, Math.log((far * Math.min(from.z, to.z)) / (this.width * 0.9) || 1))
      const z = Math.max(this.minZoom, Math.exp(Math.log(from.z) * (1 - e) + Math.log(to.z) * e - dip * 4 * e * (1 - e) * 0.6))
      this.cam = this.clamp({ x: from.x + (to.x - from.x) * e, y: from.y + (to.y - from.y) * e, z })
      if (t >= 1) { this.flight = null; this.cam = this.clamp({ ...to }) }
      return !!this.flight
    }
    if (this.target && this.anchor) {
      const k = 1 - Math.exp(-dt / 55), z = Math.exp(Math.log(this.cam.z) + (Math.log(this.target.z) - Math.log(this.cam.z)) * k), { px, py } = this.anchor
      const [mx, my] = this.toMap(px, py)
      this.cam = this.clamp({ x: mx - (px - this.width / 2) / z, y: my - (py - this.height / 2) / z, z })
      if (Math.abs(Math.log(this.target.z / z)) < 0.002) { this.target = null; return false }
      return true
    }
    if (Math.hypot(this.vel.x, this.vel.y) > 0.02) {
      this.cam.x -= (this.vel.x * dt) / this.cam.z; this.cam.y -= (this.vel.y * dt) / this.cam.z; this.clamp(this.cam)
      const f = Math.exp(-dt / 160); this.vel.x *= f; this.vel.y *= f
      return true
    }
    this.vel = { x: 0, y: 0 }
    return false
  }
  draw() {
    if (this.frame || this.dead) return
    this.frame = requestAnimationFrame(t => {
      this.frame = 0
      const more = this.step(t)
      this.last = t; this.wrap(); this.paint(); this.onCamera(this.cam)
      if (more) this.draw(); else this.last = 0
    })
  }
  // --- drawing
  private pass(c: Camera, x: number, y: number, w: number, h: number, scale: number, mini: boolean) {
    const gl = this.gl, g = this.geo!, L = this.loc, t = this.theme, z = c.z * scale
    gl.viewport(x, y, w, h); gl.scissor(x, y, w, h)
    const b = this.borders(c.z), k = Math.min(scale, 2)
    gl.uniform2f(L.origin, x, y); gl.uniform2f(L.res, w, h); gl.uniform2f(L.cam, c.x, c.y); gl.uniform1f(L.zoom, z); gl.uniform2f(L.size, g.width, g.height)
    gl.uniform1f(L.lod, Math.max(0, Math.log2(1 / z)))
    gl.uniform1f(L.swipe, this.swipe == null || mini ? -1 : this.swipe * w)
    gl.uniform1f(L.reliefK, this.hasRelief ? Math.min(0.42, 0.2 + c.z * 0.09) : 0); gl.uniform1f(L.bgOn, this.hasBg ? 1 : 0)
    if (mini) { gl.uniform4f(L.width, 0, 0, 0, 0); gl.uniform4f(L.alpha, 0, 0, 0, 0) }
    else { gl.uniform4f(L.width, b.width[0] * k, b.width[1] * k, b.width[2] * k, b.width[3] * k); gl.uniform4f(L.alpha, ...b.alpha) }
    gl.uniform1f(L.coast, mini ? 0.3 : Math.min(0.8, 0.35 + c.z * 0.2))
    for (const n of ['ink', 'sea', 'land', 'mark', 'hover'] as const) gl.uniform3f(L[n], ...t[n])
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
  private bind() {
    const gl = this.gl
    gl.useProgram(this.prog)
    ;['ids', 'attr', 'colA', 'colB', 'bg', 'relief'].forEach((n, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(n === 'ids' ? gl.TEXTURE_2D_ARRAY : gl.TEXTURE_2D, this.tex[n]); gl.uniform1i(this.loc[n], i) })
    gl.enable(gl.SCISSOR_TEST)
  }
  paint() {
    const gl = this.gl
    if (this.dead || gl.isContextLost()) return
    const W = this.canvas.width, H = this.canvas.height
    if (!this.geo) { gl.disable(gl.SCISSOR_TEST); gl.clearColor(...this.theme.sea, 1); gl.clear(gl.COLOR_BUFFER_BIT); return }
    this.bind()
    this.pass(this.cam, 0, 0, W, H, this.dpr, false)
    const m = this.minimap
    if (m) { const s = m.w / this.geo.width; this.pass({ x: this.geo.width / 2, y: this.geo.height / 2, z: s }, Math.round(m.x * this.dpr), Math.round(H - (m.y + m.h) * this.dpr), Math.round(m.w * this.dpr), Math.round(m.h * this.dpr), this.dpr, true) }
    const c = this.ctx
    c.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); c.clearRect(0, 0, this.width, this.height)
    if (this.overlay) this.overlay(c, this)
    if (m) this.frameMini(c, m)
  }
  private frameMini(c: CanvasRenderingContext2D, m: { x: number; y: number; w: number; h: number }) {
    const g = this.geo!, s = m.w / g.width, w = Math.min(m.w, (this.width / this.cam.z) * s), h = Math.min(m.h, (this.height / this.cam.z) * s)
    const x = (((this.cam.x * s - w / 2) % m.w) + m.w) % m.w, y = Math.min(m.h - h, Math.max(0, this.cam.y * s - h / 2))
    c.save(); c.beginPath(); c.rect(m.x, m.y, m.w, m.h); c.clip()
    c.strokeStyle = '#fff'; c.lineWidth = 1.5; c.shadowColor = '#000'; c.shadowBlur = 3
    for (const o of [0, -m.w]) if (w < m.w - 1) c.strokeRect(m.x + x + o + 0.75, m.y + y + 0.75, w - 1.5, h - 1.5)
    c.restore()
  }
  /** Draws any part of the map at any size, without labels. Used by the image export and the thumbnails. */
  snapshot(c: Camera, w: number, h: number): HTMLCanvasElement {
    const out = document.createElement('canvas'); out.width = w; out.height = h
    const o = out.getContext('2d')!, W = this.canvas.width, H = this.canvas.height, swipe = this.swipe
    // rendered in tiles of the canvas size, so the map on screen never has to change its size
    this.bind(); this.swipe = null
    for (let y = 0; y < h; y += H) for (let x = 0; x < w; x += W) {
      this.pass({ x: c.x + (x + W / 2 - w / 2) / c.z, y: c.y + (y + H / 2 - h / 2) / c.z, z: c.z }, 0, 0, W, H, 1, false)
      const tw = Math.min(W, w - x), th = Math.min(H, h - y)
      o.drawImage(this.canvas, 0, 0, tw, th, x, y, tw, th)
    }
    this.swipe = swipe; this.paint()
    return out
  }
  destroy() {
    this.dead = true; cancelAnimationFrame(this.frame)
    for (const t of Object.values(this.tex)) this.gl.deleteTexture(t)
    this.gl.deleteProgram(this.prog)
  }
}
