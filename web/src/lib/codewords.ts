import { fold } from './search'

/** Questions in plain words made ready for the search in the code: what may be left out, other forms of a word, and other words for the same thing. */
const FILLER = new Set(('a an the this that these those my your our their its i me we you he she it they us them why what which who whom whose where when how is are was were be been being am do does did done doing have has had can could will would shall should may might must not dont doesnt didnt isnt arent cant wont '
  + 'of to in on at by for from with and or so if then than as there here about into over out up get gets getting got go goes going come comes coming came make makes making let lets want wants really always never still even just much many some any all actually exactly happen happens work works tell show explain mean means please').split(' '))
/** Left out of a sentence, but not of two words typed alone. */
const SOFT = new Set('so too very low lower lowest high higher highest big bigger small smaller bad good fast faster slowly quickly often again suddenly'.split(' '))
/** Words for the same thing. The first ones are what the texts of the code use. */
const SAME: string[][] = [
  ['loyalty', 'loyal', 'disloyal', 'disloyalty', 'unhappy', 'angry'], ['dead', 'deaths', 'death', 'die', 'dies', 'died', 'dying', 'kill', 'kills', 'killed', 'killing', 'mortality'], ['grow', 'growth', 'grows', 'growing', 'grown', 'increase', 'increases', 'rise', 'rises', 'rising'],
  ['development', 'dev', 'develop', 'developed'], ['income', 'money', 'savings', 'wealth', 'earn', 'earns', 'earning', 'earnings', 'cash', 'gold', 'rich', 'profit', 'revenue'], ['poor', 'poverty', 'savings', 'income'], ['manpower', 'soldiers', 'soldier', 'army', 'troops', 'recruits', 'regiments'],
  ['food', 'hunger', 'hungry', 'starve', 'starving', 'starvation', 'famine', 'harvest', 'crop'], ['plague', 'disease', 'diseases', 'epidemic', 'pandemic', 'sick', 'sickness', 'illness'], ['unrest', 'rebels', 'rebel', 'rebellion', 'revolt', 'revolts', 'uprising'], ['autonomy', 'reach', 'control'],
  ['nobles', 'noble', 'nobility', 'aristocracy', 'aristocrats'], ['burghers', 'burgher', 'bourgeoisie', 'townsmen'], ['clergy', 'church', 'priests', 'priest'], ['peasants', 'peasant', 'farmers', 'farmer', 'serfs', 'commoners'], ['people', 'population', 'pops', 'pop', 'inhabitants'], ['births', 'birth', 'born', 'children'],
  ['tax', 'taxes', 'taxation'], ['price', 'prices', 'expensive', 'inflation', 'cheap'], ['ships', 'ship', 'navy', 'fleet', 'naval'], ['roads', 'road', 'infrastructure'], ['convert', 'conversion', 'converts', 'converting', 'religion', 'faith'], ['migration', 'migrate', 'migrants', 'emigration', 'immigration'], ['wage', 'wages', 'salary', 'pay'],
  ['industry', 'industries', 'factory', 'workshop', 'workshops'], ['trade', 'commerce', 'merchants', 'trading'], ['weather', 'climate', 'rain', 'temperature'], ['cost', 'costs', 'upkeep', 'expenses', 'spending'], ['decline', 'shrink', 'shrinks', 'shrinking', 'fall', 'falls', 'falling', 'drop', 'drops', 'loss'], ['reform', 'reforms', 'government'],
]
const SLOW = /^(lag|lags|laggy|lagging|performance|fps|slow|slows|slowed|slower|slowest|slowing|slowdown|stutter|stutters|stuttering|freeze|freezes|freezing|speed|perf)$/, WITH = /^(game|mod|script|code|down|eat|eats|eating|cost|costs|tick|ticks|month|year|january|census|time|causes|cause|bad|worst|most|biggest|heavy|expensive|function|functions|running|runs|run)$/

const uniq = <T>(l: T[]) => [...new Set(l)]
/** Other forms of a word that a name or a text may hold: growing, grows and grow. */
export function forms(w: string): string[] {
  const out: string[] = [], add = (s: string) => { if (s.length > 2 && s !== w) out.push(s) }
  if (/ies$/.test(w) && w.length > 4) add(w.slice(0, -3) + 'y')
  else if (/[^s]s$/.test(w) && w.length > 3) add(w.slice(0, -1))
  if (/ing$/.test(w) && w.length > 5) add(w.slice(0, -3).replace(/([^ls])\1$/, '$1'))
  if (/ed$/.test(w) && w.length > 4) add(w.slice(0, -2).replace(/([^ls])\1$/, '$1'))
  return uniq(out)
}
export interface Asked { /** Per word that counts: the word itself, its forms, other words for it. */ words: { w: string; forms: string[]; same: string[] }[]; /** Asked in a sentence: not every word has to be found. */ question: boolean; /** The question is what costs time. */ slow: boolean }
export function asked(q: string): Asked {
  const all = fold(q).replace(/[’']/g, '').split(/[\s,;:!?"“”()]+/).map(w => w.replace(/^\.+|\.+$/g, '')).filter(Boolean), hard = all.filter(w => !FILLER.has(w)), firm = hard.length < all.length ? hard.filter(w => !SOFT.has(w)) : hard, real = firm.length ? firm : hard, use = uniq(real.length ? real : all)
  return {
    words: use.map(w => { const f = forms(w); return { w, forms: f, same: uniq(SAME.filter(l => l.includes(w) || f.some(x => l.includes(x))).flat()).filter(x => x !== w && !f.includes(x)) } }),
    question: (real.length < all.length || /\?\s*$/.test(q)), slow: use.some(w => SLOW.test(w)) && use.every(w => SLOW.test(w) || WITH.test(w)),
  }
}
