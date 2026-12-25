import type { Country, Label, Politics, Province, StaticData } from '../api/types'

/** Who owned a province, and its culture and religion. */
type Now = [owner: string, culture: string, religion: string]
/** 1454.1.11 as a number that sorts, as the server writes it. */
export const dayOf = (year: number, month = 1, day = 1) => year * 10000 + month * 100 + day
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
/** 1454.1.11 in words. */
export function dateWords(d: string): string { const [y, m, n] = d.split('.').map(Number); return `${n} ${MONTHS[m - 1] ?? ''} ${y}` }
/** The first year with a whole history: the campaign begins on the last day of the year before. */
export const FIRST = 1357

/** The provinces on a day of the past, or (null) at the date of the save. */
export function asOf(p: Politics, day: number | null): Map<number, Now> {
  if (day == null || day >= p.day) return new Map(Object.entries(p.provinces).map(([id, [o, c, r]]) => [Number(id), [o, c, r]]))
  const out = new Map<number, Now>(Object.keys(p.provinces).map(id => [Number(id), ['', '', '']]))
  ;(['owner', 'culture', 'religion'] as const).forEach((f, i) => { for (const [id, d, v] of p.history[f]) if (d != null && d <= day) { const x = out.get(id); if (x) x[i] = v } })
  return out
}
/** [year, provinces] of a country from the first year to the save. */
export function landOf(p: Politics, tag: string): [number, number][] {
  const last = Math.floor(p.day / 10000), delta = new Map<number, number>(), had = new Map<number, boolean>(), out: [number, number][] = []
  for (const [id, d, v] of [...p.history.owner].sort((a, b) => (a[1] ?? p.day) - (b[1] ?? p.day))) {
    const is = v === tag, was = had.get(id) ?? false
    if (is === was) continue
    had.set(id, is)
    // what happens during a year counts from the first day of the next one
    const day = d ?? p.day, y = Math.max(FIRST, Math.floor(day / 10000) + (day % 10000 > 101 ? 1 : 0))
    delta.set(y, (delta.get(y) ?? 0) + (is ? 1 : -1))
  }
  let n = 0
  for (let y = FIRST; y < last; y++) { n += delta.get(y) ?? 0; out.push([y, n]) }
  return [...out, [Math.max(FIRST, last), Object.values(p.provinces).filter(v => v[0] === tag).length]]
}

/** Where the name of a country fits: the middle, slope and size of its largest connected part. Provinces touch when their middles are about as far apart as they are wide. */
export function labelOf(ps: Province[], width = 5632): Label | undefined {
  const l = ps.filter(p => p.x != null && p.px)
  if (!l.length) return
  const root = l.map((_, i) => i), r = l.map(p => Math.sqrt((p.px ?? 1) / Math.PI)), find = (i: number): number => { while (root[i] !== i) i = root[i] = root[root[i]]; return i }
  for (let i = 0; i < l.length; i++) for (let j = 0; j < i; j++) { const dx = l[i].x! - l[j].x!, dy = l[i].y! - l[j].y!, m = (r[i] + r[j]) * 1.7; if (dx * dx + dy * dy < m * m) root[find(i)] = find(j) }
  const parts = new Map<number, number[]>()
  l.forEach((_, i) => { const k = find(i); (parts.get(k) ?? parts.set(k, []).get(k)!).push(i) })
  const size = (a: number[]) => a.reduce((n, i) => n + l[i].px!, 0), part = [...parts.values()].reduce((a, b) => (size(b) > size(a) ? b : a)), total = size(part)
  let xs = part.map(i => l[i].x!)
  if (Math.max(...xs) - Math.min(...xs) > width / 2) xs = xs.map(x => (x > width / 2 ? x - width : x))
  const mean = (f: (n: number) => number) => part.reduce((a, i, n) => a + f(n) * l[i].px!, 0) / total, mx = mean(n => xs[n]), my = mean(n => l[part[n]].y!)
  const own = mean(n => l[part[n]].px! / (4 * Math.PI)), sxx = own + mean(n => (xs[n] - mx) ** 2), syy = own + mean(n => (l[part[n]].y! - my) ** 2), sxy = mean(n => (xs[n] - mx) * (l[part[n]].y! - my))
  const mid = (sxx + syy) / 2, spread = Math.hypot((sxx - syy) / 2, sxy), side = (v: number) => Math.sqrt(Math.max(v, 0.01) * 12)
  return { x: mx, y: my, angle: (Math.atan2(2 * sxy, sxx - syy) / 2) * (180 / Math.PI), w: side(mid + spread), h: side(mid - spread) }
}

/** The map data of a version with the countries of a save, now or on a day of its past. */
export function withPolitics(s: StaticData, p: Politics, day: number | null): StaticData {
  const at = asOf(p, day), land = new Map<string, Province[]>()
  const provinces = s.provinces.map(x => {
    const n = at.get(x.id)
    if (!n) return x
    const y = { ...x, owner: n[0], culture: n[1] || x.culture, religion: n[2] || x.religion }
    if (n[0]) (land.get(n[0]) ?? land.set(n[0], []).get(n[0])!).push(y)
    return y
  })
  const known = new Map(s.countries.map(c => [c.tag, c])), tags = new Set([...known.keys(), ...land.keys()])
  const countries = [...tags].map((tag): Country => {
    const own = land.get(tag) ?? [], c = known.get(tag), now = p.countries[tag]
    return { ...(c ?? { tag, name: tag, color: '#969696', capital: 0 }), ...(now?.name && { name: now.name }), ...(now?.color && now.color !== '#969696' && { color: now.color }), provinces: own.length, km2: own.reduce((a, x) => a + x.km2, 0), label: labelOf(own) }
  })
  return { ...s, provinces, countries }
}
