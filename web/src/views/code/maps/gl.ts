import { COAST, type Eye, kindAt, type Land, markR } from '../../../lib/codeland'

type V4 = [number, number, number, number]
/** What one frame looks like. Colours from 0 to 1. */
export interface Look { eye: Eye; w: number; h: number; dpr: number; /** From the mask before to the one now, 0 to 1. */ t: number; land: V4; plot: V4; core: V4; /** Parts with a line around them. */ rings: { isle: number; colour: V4; w: number }[] }

const ROUND = `#version 300 es
in vec2 corner; in vec3 disc; in vec2 who;
uniform vec4 eye; uniform float grow, k, only; uniform vec4 colour, other;
out vec2 at; out float rad; flat out vec4 c;
void main() {
  rad = disc.z * k + grow; at = corner * (rad + 1.); c = mix(colour, other, who.y);
  vec2 p = (disc.xy - eye.xy) * k + at;
  gl_Position = only >= 0. && who.x != only ? vec4(2., 2., 2., 1.) : vec4(p * eye.zw * vec2(1., -1.), 0., 1.);
}`
const ROUND_F = `#version 300 es
precision highp float; in vec2 at; in float rad; flat in vec4 c; out vec4 o;
void main() { float a = clamp(rad - length(at) + .5, 0., 1.) * c.a; o = vec4(c.rgb * a, a); }`
const MARK = `#version 300 es
in vec2 corner; in vec2 pos; in vec4 tint; in vec2 form; in vec2 seen;
uniform vec4 eye; uniform float k, r, t, even;
out vec2 at; flat out float rad; flat out int shape; flat out vec4 c;
void main() {
  rad = r * mix(form.y, 86., even); at = corner * (rad * 1.15 + 1.); shape = int(form.x + .5); c = vec4(tint.rgb, tint.a * mix(seen.x, seen.y, t));
  gl_Position = vec4(((pos - eye.xy) * k + at) * eye.zw * vec2(1., -1.), 0., 1.);
}`
/** Every kind has its own shape: key, effect, trigger, event, decision, interface, text, the rest. */
const MARK_F = `#version 300 es
precision highp float; in vec2 at; flat in float rad; flat in int shape; flat in vec4 c; out vec4 o;
float box(vec2 p, vec2 b, float q) { vec2 d = abs(p) - b + q; return length(max(d, 0.)) + min(max(d.x, d.y), 0.) - q; }
void main() {
  vec2 p = at / rad, q = abs(p); float px = 1. / rad, d;
  if (shape == 0) d = length(p) - 1.;
  else if (shape == 1) d = box(p, vec2(.88), .18);
  else if (shape == 2) d = (q.x + q.y - 1.13) * .7071;
  else if (shape == 3) d = max(q.x * .866 + p.y * -.5 - .52, p.y - .82);
  else if (shape == 4) d = max(q.x * .866 + q.y * .5, q.y) - .92;
  else if (shape == 5) { d = box(p, vec2(1., .8), .12); if (rad > 2.5) d = max(d, -box(p - vec2(0., .14), vec2(.68, .36), .0)); }
  else if (shape == 6) d = box(p, vec2(1., .42), .1);
  else { d = length(p) - .95; if (rad > 2.5) d = max(d, .5 - length(p)); }
  float a = clamp(.5 - d / px, 0., 1.) * c.a; if (a < .004) discard; o = vec4(c.rgb * a, a);
}`

/** Draws all marks, fields and coasts with WebGL. Knows nothing about names and lines. */
export class Marks {
  private gl: WebGL2RenderingContext; private round: WebGLProgram; private mark: WebGLProgram; private at: Record<string, WebGLUniformLocation | null> = {}
  private buf: Record<string, WebGLBuffer> = {}; private vRound: WebGLVertexArrayObject; private vMark: WebGLVertexArrayObject; private land: Land; private seen: Uint8Array<ArrayBuffer>
  /** null: this browser has no WebGL 2. */
  static on(canvas: HTMLCanvasElement, land: Land): Marks | null { const gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: 'high-performance' }); return gl ? new Marks(gl, land) : null }
  private constructor(gl: WebGL2RenderingContext, land: Land) {
    this.gl = gl; this.land = land; this.seen = new Uint8Array(land.marks.length * 2).fill(255)
    const sh = (t: number, s: string) => { const x = gl.createShader(t)!; gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(`Shader: ${gl.getShaderInfoLog(x)}`); return x }
    const prog = (v: string, f: string, id: string) => { const p = gl.createProgram()!; gl.attachShader(p, sh(gl.VERTEX_SHADER, v)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, f)); gl.linkProgram(p); const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS) ?? 0; for (let i = 0; i < n; i++) { const u = gl.getActiveUniform(p, i)!.name; this.at[id + u] = gl.getUniformLocation(p, u) } return p }
    this.round = prog(ROUND, ROUND_F, 'r.'); this.mark = prog(MARK, MARK_F, 'm.')
    const n = land.marks.length, discs = new Float32Array(land.plots.length * 5), pos = new Float32Array(n * 2), form = new Uint8Array(n * 2).fill(255)
    land.plots.forEach((p, i) => discs.set([p.x, p.y, p.r, p.isle.i, 'keys' in p.of ? 1 : 0], i * 5))
    for (let i = 0; i < n; i++) { pos[i * 2] = land.x[i]; pos[i * 2 + 1] = land.y[i]; form[i * 2] = kindAt(land.marks[i]) }
    this.form = form
    const fill = (id: string, d: BufferSource) => { gl.bindBuffer(gl.ARRAY_BUFFER, (this.buf[id] = gl.createBuffer()!)); gl.bufferData(gl.ARRAY_BUFFER, d, gl.STATIC_DRAW) }
    const attr = (p: WebGLProgram, name: string, size: number, type: number, norm: boolean, stride: number, off: number, step = 1) => { const a = gl.getAttribLocation(p, name); if (a < 0) return; gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, size, type, norm, stride, off); gl.vertexAttribDivisor(a, step) }
    fill('quad', new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1])); fill('discs', discs); fill('pos', pos); fill('tint', new Uint8Array(n * 4)); fill('form', form); fill('seen', this.seen)
    this.vRound = gl.createVertexArray(); gl.bindVertexArray(this.vRound)
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buf.quad); attr(this.round, 'corner', 2, gl.FLOAT, false, 0, 0, 0); gl.bindBuffer(gl.ARRAY_BUFFER, this.buf.discs); attr(this.round, 'disc', 3, gl.FLOAT, false, 20, 0); attr(this.round, 'who', 2, gl.FLOAT, false, 20, 12)
    this.vMark = gl.createVertexArray(); gl.bindVertexArray(this.vMark)
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buf.quad); attr(this.mark, 'corner', 2, gl.FLOAT, false, 0, 0, 0); gl.bindBuffer(gl.ARRAY_BUFFER, this.buf.pos); attr(this.mark, 'pos', 2, gl.FLOAT, false, 0, 0)
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buf.tint); attr(this.mark, 'tint', 4, gl.UNSIGNED_BYTE, true, 0, 0); gl.bindBuffer(gl.ARRAY_BUFFER, this.buf.form); attr(this.mark, 'form', 2, gl.UNSIGNED_BYTE, false, 0, 0); gl.bindBuffer(gl.ARRAY_BUFFER, this.buf.seen); attr(this.mark, 'seen', 2, gl.UNSIGNED_BYTE, true, 0, 0)
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
  }
  private form: Uint8Array<ArrayBuffer>
  private send(id: string, d: Uint8Array<ArrayBuffer>) { this.gl.bindBuffer(this.gl.ARRAY_BUFFER, this.buf[id]); this.gl.bufferSubData(this.gl.ARRAY_BUFFER, 0, d) }
  /** Four bytes per mark. */
  tint(rgba: Uint8Array<ArrayBuffer>) { this.send('tint', rgba) }
  /** Size of every mark, 1 = as large as there is room. */
  sizes(of: (i: number) => number) { for (let i = 0; i < this.land.marks.length; i++) this.form[i * 2 + 1] = Math.round(of(i) * 100); this.send('form', this.form) }
  /** How clearly every mark is seen, 0 to 255. What was set before fades into it with `t`. */
  mask(of: (i: number) => number) { const s = this.seen; for (let i = 0; i < s.length; i += 2) { s[i] = s[i + 1]; s[i + 1] = of(i / 2) } this.send('seen', s) }
  draw(l: Look) {
    const { gl, at } = this, W = Math.round(l.w * l.dpr), H = Math.round(l.h * l.dpr), k = l.eye.k * l.dpr, c = gl.canvas
    if (c.width !== W || c.height !== H) { c.width = W; c.height = H }
    gl.viewport(0, 0, W, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT)
    gl.useProgram(this.round); gl.bindVertexArray(this.vRound); gl.uniform4f(at['r.eye'], l.eye.x, l.eye.y, 2 / W, 2 / H); gl.uniform1f(at['r.k'], k)
    const all = (grow: number, a: V4, b: V4, only = -1) => { gl.uniform1f(at['r.grow'], grow); gl.uniform4fv(at['r.colour'], a); gl.uniform4fv(at['r.other'], b); gl.uniform1f(at['r.only'], only); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.land.plots.length) }
    for (const r of l.rings) all(COAST * k + r.w * l.dpr, r.colour, r.colour, r.isle)
    all(COAST * k, l.land, l.land); all(0, l.plot, l.core)
    gl.useProgram(this.mark); gl.bindVertexArray(this.vMark); gl.uniform4f(at['m.eye'], l.eye.x, l.eye.y, 2 / W, 2 / H); gl.uniform1f(at['m.k'], k); gl.uniform1f(at['m.r'], (markR(l.eye.k) * l.dpr) / 100); gl.uniform1f(at['m.t'], l.t); gl.uniform1f(at['m.even'], 1 - Math.min(1, Math.max(0, (l.eye.k - 4) / 7)))
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.land.marks.length)
  }
  end() { this.gl.getExtension('WEBGL_lose_context')?.loseContext() }
}

/** The same without WebGL: slower, all marks as squares. */
export function plain(g: CanvasRenderingContext2D, land: Land, l: Look, tint: Uint8Array, seen: (i: number) => number) {
  const { eye: { x, y, k }, w, h, dpr } = l, css = (c: V4) => `rgba(${c.slice(0, 3).map(v => Math.round(v * 255)).join()},${c[3]})`, r = Math.max(0.5, markR(k) * 0.8)
  g.canvas.width = Math.round(w * dpr); g.canvas.height = Math.round(h * dpr); g.setTransform(dpr, 0, 0, dpr, w / 2 * dpr, h / 2 * dpr)
  const discs = (grow: number, c: V4, only = -1) => { g.fillStyle = css(c); g.beginPath(); for (const p of land.plots) if (only < 0 || p.isle.i === only) { const q = p.r * k + grow, px = (p.x - x) * k, py = (p.y - y) * k; if (Math.abs(px) < w / 2 + q && Math.abs(py) < h / 2 + q) { g.moveTo(px + q, py); g.arc(px, py, q, 0, 7) } } g.fill() }
  for (const q of l.rings) discs(COAST * k + q.w, q.colour, q.isle)
  discs(COAST * k, l.land); discs(0, l.plot)
  for (let i = 0; i < land.marks.length; i++) { const px = (land.x[i] - x) * k, py = (land.y[i] - y) * k; if (Math.abs(px) > w / 2 + r || Math.abs(py) > h / 2 + r) continue; g.globalAlpha = seen(i) / 255; g.fillStyle = `rgb(${tint[i * 4]},${tint[i * 4 + 1]},${tint[i * 4 + 2]})`; g.fillRect(px - r, py - r, r * 2, r * 2) }
  g.globalAlpha = 1
}
