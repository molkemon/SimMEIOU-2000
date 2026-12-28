import type { Code, File, Fn } from './code'
import { diagnose, type Finding } from './codecheck'

/** What the Doctor found about one function or one file, one sentence each. Harmless leftovers are not worth a word here. */
export interface Mistake { id: string; group: string; sure: boolean; /** Words, names of the script and functions. */ say: (string | { n: string } | { f: Fn })[]; line?: number }
const TELLS = new Set(['syntax', 'open', 'nokey', 'nofn', 'noevent', 'noarg', 'place', 'double', 'again', 'mixup', 'branch', 'ownerless', 'price', 'flagtypo', 'flagmod'])
const names = (l: Fn[], n = 3): Mistake['say'] => [...l.slice(0, n).flatMap((f, i) => [i ? ', ' : '', { f }]), l.length > n ? ` and ${l.length - n} more` : '']
export function mistakes(code: Code, x: Fn | File): Mistake[] {
  const out: Mistake[] = [], fn = 'kind' in x ? x : null
  for (const g of diagnose(code)) {
    if (!TELLS.has(g.id)) continue
    for (const f of g.list) if (fn ? f.fn === fn || f.by.includes(fn)  : (g.id === 'syntax' || g.id === 'open') && f.spot?.path === (x as File).path) out.push({ id: f.id, group: g.id, sure: g.sure === 'sure', say: sentence(g.id, f, fn), line: f.spot?.line })
  }
  return out
}
function sentence(id: string, f: Finding, here: Fn | null): Mistake['say'] {
  const n = f.missing ?? '', meant = f.meant ? [' Probably ', { n: typeof f.meant === 'string' ? f.meant : f.meant.name }, ' is meant.'] : [], own = f.fn === here, line = f.spot ? `Line ${f.spot.line}` : 'It'
  switch (id) {
    case 'syntax': return [`${line}: ${f.note.replace(/\.$/, '')}. The game may read the rest of the file in the wrong way.`]
    case 'nokey': return ['It uses the key ', { n }, ', which does not exist: the game drops the line.', ...meant]
    case 'nofn': return ['It calls ', { n }, ', which does not exist: the game skips the line.', ...meant]
    case 'noevent': return ['It starts the event ', { n }, ', which does not exist: nothing happens.', ...meant]
    case 'noarg': return own ? ['It needs ', { n }, ', but is called without it by ', ...names(f.by), '.'] : ['It calls ', { f: f.fn! }, ' without ', { n }, ', which that function needs.']
    case 'place': { const [a, b] = /in country scope/.test(f.note) ? ['country', 'province'] : ['province', 'country']; return own ? [`It is made for ${b} scope, but `, ...names(f.by), ` call${f.by.length === 1 ? 's' : ''} it in ${a} scope.`] : ['It calls ', { f: f.fn! }, ` in ${a} scope, but that function is made for ${b} scope.`] }
    case 'double': return [`${line} stands there a second time: ${f.note}.`]
    case 'open': return [`${line}: ${f.note.replace(/\.$/, '')}. The block runs in every call, also without the argument.`]
    case 'again': return [`${line} does the same work twice in a row: ${f.note.replace(/^./, x => x.toLowerCase())}.`]
    case 'mixup': return [`${line} probably works on the wrong key: ${f.note}.`]
    case 'flagmod': return ['It asks for the flag ', { n }, ', but only a modifier has this name: the answer is always no.']
    case 'branch': return [`${line}: this branch never runs, because an earlier one has the same condition.`]
    case 'ownerless': return [`${line} asks for the owner of a country. Only provinces have an owner, so the game skips the block.`]
    case 'price': return [f.note.includes('asks for') ? `The button ${f.note.replace(/ \(\d+ steps\)$/, '')}: the condition and the action do not match.` : 'The condition of the button asks for another price than the action takes.']
    case 'flagtypo': return ['It asks for the flag ', { n }, ', which no line sets.', ...meant]
    default: return [f.note]
  }
}
