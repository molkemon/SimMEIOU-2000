import { closest, isFilter, type Node, parse, walk } from './expr'

/** Why a filter finds nothing, and what would find something. */
export interface Hint { text: string; /** The filter as it was probably meant. */ fix?: string }
export interface Names { /** Every value of a text field, as it is compared: names, for owner the tags. */ of(field: string): readonly string[]; /** Names of the countries by tag. */ countries: { tag: string; name: string }[] }

const KIND: Record<string, string> = { superregion: 'a superregion', region: 'a region', area: 'an area', continent: 'a continent', trade_node: 'a trade node', name: 'a province', culture: 'a culture', religion: 'a religion', terrain: 'a terrain', climate: 'a climate' }
const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase(), word = (s: string) => (/^[A-Za-z_]\w*$/.test(s) ? s : `"${s}"`), esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
const list = (l: string[]) => (l.length > 1 ? `${l.slice(0, -1).join(', ')} and ${l.at(-1)}` : l[0])

/** The comparisons of a place or text field with a word: [field, word]. */
function asked(root: Node): [string, string][] {
  const out: [string, string][] = [], text = (n: Node) => (n.t === 'str' ? n.v : n.t === 'id' && !n.side && n.iter == null ? n.name : null)
  walk(root, n => {
    if (n.t === 'bin' && n.op === '=' && n.a.t === 'id') { const v = text(n.b); if (v != null) out.push([n.a.name, v]) }
    if (n.t === 'in' && n.x.t === 'id') for (const x of n.list) { const v = text(x); if (v != null) out.push([n.x.name, v]) }
  })
  return out.filter(([f]) => f === 'owner' || f in KIND)
}
/** A search in quotation marks means the words in them. */
export const plainWords = (s: string) => s.replace(/["“”„]/g, ' ').trim() || s.trim()
export function whyNone(src: string, names: Names): Hint {
  const everywhere = Object.keys(KIND)
  if (!isFilter(src)) {
    const said = plainWords(src), near = closest(said, everywhere.flatMap(f => [...names.of(f)]))
    return { text: `Nothing is called “${said}”${near ? `. Did you mean ${near}?` : ', no province and no country, region, culture or religion.'}`, fix: near }
  }
  for (const [field, v] of asked(parse(src))) {
    if (names.of(field).some(x => same(x, v))) continue
    const put = (f: string, to: string) => { const r = src.replace(new RegExp(`\\b${esc(field)}(\\s*=\\s*)(["']?)${esc(v)}\\2(?!\\w)`, 'i'), `${f}$1${f === 'owner' ? to : `"${to}"`}`); return r === src ? undefined : r }
    const land = names.countries.find(c => same(c.name, v) || same(c.tag, v)), kinds = everywhere.filter(f => f !== field && names.of(f).some(x => same(x, v)))
    if (field === 'owner') {
      if (land && !same(land.tag, v)) return { text: `owner is a tag: ${land.name} is ${land.tag}.`, fix: put('owner', land.tag) }
      if (land) return { text: `${land.name} owns no province at the start.` }
    }
    const what = field === 'owner' ? 'country' : (KIND[field] ?? field).replace(/^an? /, '')
    if (kinds.length) { const name = names.of(kinds[0]).find(x => same(x, v))!; return { text: `No ${what} is called ${v}, but ${list(kinds.map(f => KIND[f]))} ${kinds.length > 1 ? 'are' : 'is'}.`, fix: put(kinds[0], name) } }
    if (land) return { text: `No ${what} is called ${v}, but a country is: owner = ${land.tag}.`, fix: put('owner', land.tag) }
    const near = closest(v, names.of(field)), other = near ? undefined : everywhere.map(f => [f, closest(v, names.of(f))] as const).find(x => x[1])
    if (near) return { text: `No ${what} is called ${v}. Did you mean ${near}?`, fix: put(field, field === 'owner' ? near : near) }
    if (other) return { text: `No ${what} is called ${v}. There is ${KIND[other[0]]} ${other[1]}.`, fix: put(other[0], other[1]!) }
    return { text: `No ${what} is called ${word(v).replace(/^"|"$/g, '')}. ~ finds parts of names: ${field} ~ "${v.slice(0, 4)}".` }
  }
  return { text: 'Nothing meets the condition. Several conditions with “and” must all be true for the same place.' }
}
