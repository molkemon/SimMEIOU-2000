/** How well a name fits what was typed: 0 the same, 1 begins with it, 2 every word begins a word of the name, 3 somewhere inside, 9 not at all. */
export function rankOf(q: string, names: string[]): number {
  const s = fold(q), w = s.split(/\s+/).filter(Boolean)
  let best = 9
  for (const n of names) {
    const t = fold(n)
    if (t === s) return 0
    if (t.startsWith(s)) best = Math.min(best, 1)
    else if (w.length && w.every(x => begins(t, x))) best = Math.min(best, 2)
    else if (s.length > 3 && w.every(x => t.includes(x))) best = Math.min(best, 3)
  }
  return best
}
/** Lower case without accents, and the names of cities that changed their spelling. */
export const fold = (s: string) => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\bnanking\b/g, 'nanjing').replace(/\bpeking\b/g, 'beijing').trim()
/** Does a word of the text begin with this? */
export const begins = (t: string, x: string) => { for (let i = t.indexOf(x); i >= 0; i = t.indexOf(x, i + 1)) if (i === 0 || !/[\p{L}\d]/u.test(t[i - 1])) return true; return false }
export function best<T>(l: T[], names: (x: T) => string[], q: string, n: number): { x: T; r: number }[] {
  return l.map(x => ({ x, r: rankOf(q, names(x)) })).filter(o => o.r < 9).sort((a, b) => a.r - b.r || names(a.x)[0].length - names(b.x)[0].length).slice(0, n)
}

/** Words people use for what the script calls otherwise. Each stands for any of the others. */
const SAME = [
  ['eat', 'food', 'hunger', 'starve', 'harvest', 'crop'], ['consumption', 'consume', 'demand', 'need', 'needs', 'want', 'wanted'], ['peasant', 'farmer', 'serf', 'commoner', 'rural', 'village'], ['worker', 'labour', 'labor', 'job', 'hands', 'work'],
  ['money', 'wealth', 'savings', 'coin', 'income'], ['price', 'cost', 'expensive', 'cheap', 'inflation'], ['city', 'town', 'urban', 'resident'], ['army', 'soldier', 'troop', 'military', 'regiment'], ['ship', 'navy', 'fleet', 'naval'], ['road', 'infrastructure', 'infra'],
  ['merchant', 'burgher', 'trade'], ['church', 'priest', 'clergy'], ['noble', 'elite', 'aristocracy'], ['workshop', 'industry', 'factory', 'manufacture'], ['wool', 'cloth', 'textile', 'fibre', 'fiber'], ['wood', 'timber', 'forest', 'firewood', 'fuel'], ['spice', 'exotic', 'sugar', 'tea'], ['cow', 'sheep', 'herd', 'pasture', 'livestock'],
]
/** What else a knob is asked for by, with the weight of its title: “peasants eat less” means how much they need, not where the food grows. */
export const ALIAS: Record<string, string> = {
  'needs.common_steps': 'peasants nomads residents eat hunger need want use', 'needs.comfort_elites': 'nobles burghers clergy need use', 'needs.luxury_elites': 'nobles burghers clergy need use',
  'needs.direct_food_SF': 'own harvest', 'needs.direct_food_elite': 'eat hunger',
}
const CLASS = ['peasant', 'nomad', 'resident', 'burgher', 'noble', 'clergy']
/** The one class somebody asked for, when the knob moves it only together with others. */
export function together(q: string, label: string, description: string): string | null {
  const in_ = (t: string) => CLASS.filter(c => begins(fold(t), c)), [one, ...more] = in_(q)
  return one && !more.length && !in_(label).includes(one) && in_(description).length > 1 && in_(description).includes(one) ? one : null
}
/** Words that say a direction or nothing at all. */
const EMPTY = new Set(['less', 'more', 'lower', 'higher', 'fewer', 'of', 'the', 'per', 'a', 'to', 'for', 'and', 'in', 'how', 'much', 'make', 'raise', 'reduce'])
const stem = (w: string) => (w.length > 3 ? w.replace(/(ies)$/, 'y').replace(/([^s])s$/, '$1') : w)
/** The words of a search with their relatives, the typed word first. */
export function wanted(q: string): string[][] {
  const w = fold(q).split(/\s+/).filter(Boolean), real = w.filter(x => !EMPTY.has(x))
  return (real.length ? real : w).map(x => { const s = stem(x); return [s, ...(s.length > 2 ? SAME.filter(l => l.some(y => y === s || (s.length > 3 && y.startsWith(s)))).flat().filter(y => y !== s) : [])] })
}
/** Points of a thing with a title and more text for a search, 0: a word is missing. Words count from their beginning: “eat” is not in “wheat”. */
export function points(want: string[][], title: string, more: string): number {
  const t = fold(title), m = fold(more)
  let sum = 1
  for (const [x, ...rel] of want) {
    const p = begins(t, x) ? 8 : begins(m, x) ? 4 : rel.some(r => begins(t, r)) ? 3 : rel.some(r => begins(m, r)) ? 1 : 0
    if (!p) return 0
    sum += p
  }
  return sum
}
