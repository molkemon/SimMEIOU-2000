export const VERT = `#version 300 es
void main(){ vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }`

/**
 * One full screen pass. The id raster is weighed with a cubic B-spline over 4x4 samples: the id with the largest sum
 * owns the pixel, and the share of samples of the same group gives the distance to that group's border. Borders are
 * therefore smooth curves at any zoom and lie exactly on the fill. Zoomed out, the same kernel is stretched over the
 * pixel's footprint and averages the colours.
 */
export const FRAG = `#version 300 es
precision highp float; precision highp int; precision highp usampler2DArray; precision highp usampler2D;
uniform usampler2DArray ids; uniform usampler2D attr;
uniform sampler2D colA, colB, bg, relief;
uniform vec2 size, origin, res, cam; uniform float zoom, swipe, reliefK, bgOn, lod;
uniform vec4 width, alpha;            // province, area, group, country borders
uniform vec3 ink, sea, land, mark, hover; uniform float coast;
out vec4 o;
uint idAt(vec2 t){
  float x = mod(t.x, size.x); int y = int(clamp(t.y, 0.0, size.y - 1.0)); int half_ = int(size.x) / 2; int xi = min(int(x), int(size.x) - 1);
  return texelFetch(ids, ivec3(xi % half_, y, xi / half_), 0).r;
}
ivec2 at(uint i){ return ivec2(int(i & 255u), int(i >> 8)); }
/* v = share of the group in the kernel. The distance to its border saturates half a kernel away, so a full share means: no line. */
float line(float v, float k, float w){ return w <= 0.0 ? 0.0 : (1.0 - smoothstep(max(w - 0.6, 0.0), w + 0.6, abs(2.0 * v - 1.0) * k)) * smoothstep(0.0, 0.07, 1.0 - v); }
void main(){
  vec2 px = gl_FragCoord.xy - origin; px.y = res.y - px.y;
  vec2 p = cam + (px - res * 0.5) / zoom;
  if (p.y < 0.0 || p.y >= size.y) { o = vec4(sea * 0.8, 1.0); return; }
  float u = max(1.0, 0.62 / zoom);
  vec2 q = p / u - 0.5, b = floor(q), f = q - b, g = 1.0 - f, f2 = f * f, f3 = f2 * f;
  vec4 wx = vec4(g.x*g.x*g.x, 3.0*f3.x - 6.0*f2.x + 4.0, -3.0*f3.x + 3.0*f2.x + 3.0*f.x + 1.0, f3.x) / 6.0;
  vec4 wy = vec4(g.y*g.y*g.y, 3.0*f3.y - 6.0*f2.y + 4.0, -3.0*f3.y + 3.0*f2.y + 3.0*f.y + 1.0, f3.y) / 6.0;
  uint id[16]; float w[16]; bool same = true;
  for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) {
    int k = j * 4 + i;
    id[k] = idAt((b + vec2(float(i) - 0.5, float(j) - 0.5)) * u); w[k] = wx[i] * wy[j];
    if (id[k] != id[0]) same = false;
  }
  uint best = id[5]; float s = 1.0;
  if (!same) {
    s = 0.0;
    for (int k = 0; k < 16; k++) { float t = 0.0; for (int m = 0; m < 16; m++) if (id[m] == id[k]) t += w[m]; if (t > s) { s = t; best = id[k]; } }
  }
  uvec4 A = texelFetch(attr, at(best), 0);
  bool right = swipe >= 0.0 && px.x > swipe;
  vec4 c = right ? texelFetch(colB, at(best), 0) : texelFetch(colA, at(best), 0);
  bool water = (A.a & 8u) != 0u;
  if ((A.a & 4u) != 0u) c.a *= 0.13;
  c.rgb *= c.a;
  vec4 near = vec4(s); float wland = 1.0, wsel = (A.a & 1u) != 0u ? 1.0 : 0.0, whov = (A.a & 2u) != 0u ? 1.0 : 0.0;
  if (!same) {
    vec4 rest = vec4(0.0); near = vec4(s, 0.0, 0.0, 0.0); wland = 0.0; wsel = 0.0; whov = 0.0;
    for (int k = 0; k < 16; k++) {
      uvec4 B = texelFetch(attr, at(id[k]), 0); bool wb = (B.a & 8u) != 0u;
      if (id[k] != best) { vec4 t = right ? texelFetch(colB, at(id[k]), 0) : texelFetch(colA, at(id[k]), 0); if ((B.a & 4u) != 0u) t.a *= 0.13; t.rgb *= t.a; rest += t * w[k]; }
      if (B.g == A.g || wb) near.y += w[k];
      if (B.b == A.b || wb) near.z += w[k];
      if (B.r == A.r || wb) near.w += w[k];
      if (wb == water) wland += w[k];
      if ((B.a & 1u) != 0u) wsel += w[k];
      if ((B.a & 2u) != 0u) whov += w[k];
    }
    float d1 = (2.0 * s - 1.0) / 1.333 * u * zoom;
    c = mix(rest / max(1.0 - s, 1e-4), c, zoom < 1.0 ? s : clamp(0.5 + d1, 0.0, 1.0));
  }
  float k = u * zoom / 1.333;
  float rel = texture(relief, vec2(p.x / size.x, p.y / size.y)).r * 2.0;
  vec3 back = bgOn > 0.5 ? textureLod(bg, p / size, lod).rgb : water ? sea : land * mix(1.0, rel, 0.5);
  vec3 col = back * (1.0 - c.a) + c.rgb * mix(1.0, rel, reliefK);
  if (!same) {
    if (!water) {
      col = mix(col, ink, line(near.x, k, width.x) * alpha.x);
      col = mix(col, ink, line(near.y, k, width.y) * alpha.y);
      col = mix(col, ink, line(near.z, k, width.z) * alpha.z);
      col = mix(col, ink, line(near.w, k, width.w) * alpha.w);
    } else col = mix(col, ink, line(s, k, 0.4) * alpha.x * 0.35);
    col = mix(col, ink, line(wland, k, 0.75) * coast);
  }
  if (wsel > 0.0) { col = mix(col, mark, wsel * 0.12); if (wsel < 1.0) col = mix(col, mark, line(wsel, k, 1.5)); }
  if (whov > 0.0) { col = mix(col, hover, whov * 0.10); if (whov < 1.0) col = mix(col, hover, line(whov, k, 1.1)); }
  o = vec4(col, 1.0);
}`
