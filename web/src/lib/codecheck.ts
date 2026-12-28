import { type Code, type CodeDiff, type File, type Fn, isWrite, type Key, type System } from './code'
import { ms } from './codesearch'

/** What is probably wrong in the script of a version (Doctor), and what a version does differently from another one (Changes). Pure functions, no drawing. */

const once = <T>(make: (c: Code) => T) => { const m = new WeakMap<Code, T>(); return (c: Code): T => { let r = m.get(c); if (!r) m.set(c, (r = make(c))); return r } }
const uniq = <T>(l: T[]) => [...new Set(l)]
export const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`

// ---- the doctor
/** sure: does not exist. likely: nearly certainly not meant. look: worth a look. tidy: harmless leftovers. guide: words that are missing. */
export type Sure = 'sure' | 'likely' | 'look' | 'tidy' | 'guide'
export const SURE: Record<Sure, { name: string; text: string }> = {
  sure: { name: 'Certain', text: 'It cannot work the way it is written' }, likely: { name: 'Likely', text: 'Nearly everywhere else it is done differently' }, look: { name: 'Worth a look', text: 'It may be meant this way' },
  tidy: { name: 'Probably left over', text: 'Nothing uses it. But a flag that is never set can also mean that a chain of events never begins' }, guide: { name: 'Missing words', text: 'What this guide does not explain yet' },
}
export interface Finding {
  id: string; /** What does not exist, when that is the finding. */ missing?: string; keys: Key[]; fn: Fn | null; /** Who does it. */ by: Fn[]; system: System; note: string
  /** Where it stands, when that is a line and not a function. */ spot?: { path: string; line: number; file?: File }
  /** What was probably meant; a name alone when the map does not hold it. */ meant?: Key | Fn | string
}
export interface Group { id: string; sure: Sure; title: string; /** What the thing in a row is. */ of: 'key' | 'function' | 'event' | 'argument' | 'line'; /** Heading of the first column, when that is something else. */ head?: string; /** What is true when nothing was found. */ fine: string; what: string; effect: string; fix: string; /** What was left out, or what the check cannot see. */ blind?: string; /** Heading of the last column. */ who: string; list: Finding[] }

/** Everything the game can reach: it starts events, windows, texts and the like by itself, and these start the functions. */
export const awake = once((c): ReadonlySet<Fn> => {
  const on = new Set(c.fns.filter(f => f.kind !== 'effect' && f.kind !== 'trigger')), todo = [...on]
  for (let f = todo.pop(); f; f = todo.pop()) for (const x of f.calls) if (!on.has(x.to)) { on.add(x.to); todo.push(x.to) }
  return on
})

/** Letters to change until one name is the other, at most `most`. */
function apart(a: string, b: string, most: number): number {
  if (Math.abs(a.length - b.length) > most) return most + 1
  let row = Array.from({ length: b.length + 1 }, (_, i) => i)
  for (let i = 1; i <= a.length; i++) {
    const next = [i]
    let low = i
    for (let j = 1; j <= b.length; j++) { next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); if (next[j] < low) low = next[j] }
    if (low > most) return most + 1
    row = next
  }
  return row[b.length]
}
/** The name that was probably meant, when there is exactly one that is close. */
export function nearest<T extends { name: string }>(name: string, all: T[]): T | undefined {
  const n = name.toLowerCase(), most = Math.min(3, Math.floor(name.length / 5))
  let best = most + 1, hit: T | undefined, twice = false
  for (const x of all) { const d = apart(n, x.name.toLowerCase(), Math.min(most, best)); if (d < best) { best = d; hit = x; twice = false } else if (d === best && hit && x.name !== hit.name) twice = true }
  return best <= most && !twice ? hit : undefined
}

/** Kinds that the script itself names. Others may exist once per DLC on purpose. */
const OWN = new Set(['effect', 'trigger', 'event', 'decision', 'interface', 'text'])
const FREE = /^(UNUSED_|Del_)/, CONSTANT = /^DEFINE_/, START = /^starting_/
/** Keys of the same field of a class belong in one row. */
function rows(group: string, keys: Key[], by: (k: Key) => Fn[], note: (l: Key[]) => string, home: System): Finding[] {
  const m = new Map<string, Key[]>()
  for (const k of keys) { const at = k.cls && k.field ? `${k.cls.id}/${k.cls.fields.indexOf(k.field)}` : k.name, l = m.get(at); if (l) l.push(k); else m.set(at, [k]) }
  return [...m.values()].map(l => { const who = uniq(l.flatMap(by)); return { id: `${group}:${l[0].name}`, keys: l, fn: null, by: who, system: l[0].cls?.system ?? who[0]?.system ?? home, note: note(l) } })
}
const users = (k: Key, write: boolean) => uniq(k.touches.filter(t => isWrite(t.op) === write).map(t => t.fn))
const MOD = /modif/i
/** Share of the work of a function that is giving and taking modifiers. */
export function modifierShare(f: Fn): number {
  const l = Object.entries(f.cost?.kinds ?? {}), all = l.reduce((a, x) => a + x[1], 0)
  return all > 0 ? l.reduce((a, x) => a + (MOD.test(x[0]) ? x[1] : 0), 0) / all : 0
}

export const diagnose = once((c): Group[] => {
  // MEIOU writes .004 in one file and .4 in another. The map only holds events that do something, so the other events of the file tell how it counts
  const zeros = (n: string): Fn | string | undefined => {
    const at = n.lastIndexOf('.') + 1, no = n.slice(at), kin = c.fns.filter(f => f.kind === 'event' && f.name.slice(0, at) === n.slice(0, at)).map(f => f.name.slice(at)).find(x => /^0\d+$/.test(x))
    if (!at || !/^\d+$/.test(no)) return undefined
    const twin = c.fns.find(f => f.kind === 'event' && f.name !== n && f.name.slice(0, at) === n.slice(0, at) && /^\d+$/.test(f.name.slice(at)) && +f.name.slice(at) === +no)
    return twin ?? (kin && no.length < kin.length ? n.slice(0, at) + no.padStart(kin.length, '0') : undefined)
  }
  const live = awake(c), home = c.system.get('other') ?? c.systems[0], calls = c.fns.filter(f => f.kind === 'effect' || f.kind === 'trigger'), of = (k: string) => c.checks.filter(x => x.kind === k)
  const missing = (id: string, l: Code['checks'], meant: (n: string) => Key | Fn | string | undefined, note = ''): Finding[] => l.map(x => ({ id: `${id}:${x.what}`, missing: x.what, keys: [], fn: null, by: x.by, system: x.by[0]?.system ?? home, note, meant: meant(x.what) }))
  const awakeOnly = (l: Code['checks']) => l.map(x => ({ ...x, by: x.by.filter(f => live.has(f)) })).filter(x => x.by.length), asleep = (l: Code['checks']) => l.filter(x => !x.by.some(f => live.has(f)))
  const nearKey = (n: string) => nearest(n, c.keys), nearFn = (n: string) => nearest(n, calls)
  const events = of('event'), twin = new Map(events.map(x => [x.what, zeros(x.what)])), out: Group[] = []
  const add = (g: Group) => { out.push(g) }
  const broken = of('syntax').map((x): Finding => {
    const m = /^(.*?):(\d+): *(.*)$/s.exec(x.what), file = m ? c.files.find(f => f.path === m[1]) : undefined
    return { id: `syntax:${x.what}`, keys: [], fn: null, by: [], system: file?.system ?? home, note: m ? m[3].replace(/^./, y => y.toUpperCase()) : x.what, ...(m && { spot: { path: m[1], line: +m[2], file } }) }
  }), loose = (x: Finding) => /has one \] too many/.test(x.note)

  add({ id: 'syntax', sure: 'sure', title: 'Brackets and quotes that do not match', of: 'line', who: '', fine: 'all brackets and quotes match', what: 'A bracket or a quote is opened and not closed, closed twice, or nothing stands behind the =.', effect: 'The game reads the rest of the file in the wrong way: everything behind this line can be lost, often without a word in error.log.', fix: 'Correct the line first, before anything else on this page: other findings in the same file may only come from it.', list: broken.filter(x => !loose(x)) })
  add({ id: 'open', sure: 'sure', title: 'Optional blocks that are never left out', of: 'line', who: '', fine: 'every optional block can be left out', what: 'A block that belongs to an argument, [[argument] … ], has one ] too many behind the name, so the condition ends before the block begins.', effect: 'The lines of the block run in every call, also in those that do not give the argument.', fix: 'Take the second ] behind the name away: [[argument] … ].', list: broken.filter(loose) })
  add({ id: 'nokey', sure: 'sure', title: 'Keys that do not exist', of: 'key', who: 'Used in', fine: 'no missing key in script that runs', what: 'The script sets or asks for a key that is not in the list of keys.', effect: 'The game drops the line silently: nothing is stored, and a question is never answered with yes.', fix: 'Correct the name, or add the key to vars.txt and run keys_2_createeffects.py.', list: missing('nokey', awakeOnly(of('key')), nearKey) })
  add({ id: 'nofn', sure: 'sure', title: 'Functions that do not exist', of: 'function', who: 'Called in', fine: 'no missing function', what: 'The script calls an effect or a trigger that nobody has written.', effect: 'The game skips the line and writes one into error.log while it loads.', fix: 'Correct the name, or delete the line when the function is gone for good.', list: missing('nofn', awakeOnly(of('function')), nearFn) })
  add({ id: 'noevent', sure: 'sure', title: 'Events that do not exist', of: 'event', who: 'Started in', fine: 'no missing event', what: 'The script starts an event that is in no file.', effect: 'Nothing happens at this point, and whatever should follow does not come.', fix: 'Correct the number, or delete the line.', list: missing('noevent', awakeOnly(events.filter(x => !twin.get(x.what))), n => nearest(n, c.fns.filter(f => f.kind === 'event'))) })
  add({ id: 'noarg', sure: 'sure', title: 'Calls that leave something out', of: 'argument', who: 'Called without it in', fine: 'no call leaves an argument out', what: 'A function needs an argument, and a call does not give it.', effect: 'The place where it belongs stays empty, so every line with it does nothing or logs an error.', fix: 'Add the argument to the call, or let the function do without it with [[argument] … ].', list: of('argument').filter(x => x.fn && live.has(x.fn)).map(x => ({ id: `noarg:${x.fn!.name}:${x.what}`, missing: x.what, keys: [], fn: x.fn, by: x.by, system: x.fn!.system, note: '' })) })

  add({ id: 'flagmod', sure: 'likely', title: 'Asks for a flag that is a modifier', of: 'function', head: 'Flag', who: 'Asked in', fine: 'no modifier is asked for as a flag', what: 'The script asks for a flag, but only a modifier of this name is ever given.', effect: 'The question is always answered with no.', fix: 'Ask with has_country_modifier or has_province_modifier.', list: missing('flagmod', of('flagmod'), () => undefined) })
  add({ id: 'place', sure: 'likely', title: 'Called in the wrong scope', of: 'function', who: 'Called there by', fine: 'no function is called in the wrong scope', what: 'Nearly all calls of this function stand in the other scope: in a province instead of a country, or the other way round.', effect: 'It asks for or sets values that this scope does not have. They count as 0 there, and lines made for the other scope end up in error.log.', fix: 'Step into the right scope first, for example with owner = { … } or capital_scope = { … }.', blind: 'Setting starting values on single provinces on purpose looks the same.', list: of('scope').filter(x => x.fn && live.has(x.fn) && !x.by.every(f => /^(on_startup|POP_StartUp\.\d+)$/.test(f.name))).map(x => ({ id: `place:${x.fn!.name}`, keys: [], fn: x.fn, by: x.by, system: x.by[0]?.system ?? x.fn!.system, note: x.what === 'c' ? 'Called in country scope, made for provinces' : 'Called in province scope, made for countries' })) })

  const asked = c.keys.filter(k => k.touches.length > 0 && !k.touches.some(t => isWrite(t.op))), unset = asked.filter(k => k.touches.some(t => live.has(t.fn))), dead = asked.length - unset.length, given = unset.filter(k => k.field?.role === 'input' || START.test(k.name))
  const inFile = (kind: 'twice' | 'owner' | 'branch' | 'again' | 'mixup', say: (what: string) => string) => of(kind).flatMap(x => x.by.map(f => { const m = /^(\d+): *(.*)$/s.exec(x.what)!; return { id: `${kind}:${f.name}:${m[2]}`, keys: [], fn: null, by: [f], system: f.system, note: say(m[2]), spot: { path: f.file.path, line: +m[1], file: f.file } } }))
  const named = (w: string) => { const m = /^(\w+) ([+-])= (.+)$/.exec(w); return m ? `${c.key.get(m[1])?.label || m[1]} ${m[2] === '+' ? 'gets' : 'loses'} the value of ${m[3] === 'PREV' ? 'the previous scope' : c.key.get(m[3])?.label || m[3]} two times` : w }
  add({ id: 'double', sure: 'likely', title: 'Added twice', of: 'line', who: 'In', fine: 'nothing is added twice', what: 'The same line stands twice in one block, so a value is added or taken off two times.', effect: 'The sum is too high by one whole share.', fix: 'Delete the second line.', list: inFile('twice', named) })
  add({ id: 'again', sure: 'likely', title: 'The same work twice in a row', of: 'line', who: 'In', fine: 'no block stands there twice in a row', what: 'The same if-block, or the same line of work, stands there two times, one right behind the other.', effect: 'What it does is done twice: a sum grows too much, or time is spent for nothing.', fix: 'Delete the second one, or correct the name in it: often it was copied and one word was not changed.', list: inFile('again', x => x.replace(/^./, y => y.toUpperCase())) })
  add({ id: 'mixup', sure: 'likely', title: 'Probably the wrong key', of: 'line', who: 'In', fine: 'no key looks mixed up with its neighbour', what: 'A key is set, and the next line goes on working with another key. The one that was set is never worked on.', effect: 'One key keeps a raw value, the other one gets a change that was not meant for it.', fix: 'Write the name of the key that was set in the second line too.', list: inFile('mixup', x => x.replace(/^./, y => y.toUpperCase())) })
  add({ id: 'branch', sure: 'likely', title: 'Branches that never run', of: 'line', who: 'In', fine: 'no branch repeats a condition', what: 'The condition of this else_if already stood in an earlier branch of the same if.', effect: 'The earlier branch always wins, and what stands here never happens.', fix: 'Correct the condition: usually a number or a name was not changed after copying.', list: inFile('branch', () => 'Same condition as an earlier branch') })
  add({ id: 'ownerless', sure: 'likely', title: 'The owner of a country', of: 'line', who: 'In', fine: 'owner is only asked for in provinces', what: 'The script asks for the owner while it stands in a country. Only provinces have an owner.', effect: 'The whole block is skipped, with a line in error.log at best.', fix: 'Take the owner = { … } away, or step into a province first.', list: inFile('owner', () => 'owner in a country') })
  const POWER: Record<string, string> = { adm: 'administrative', dip: 'diplomatic', mil: 'military' }, bills = new Map<string, Fn[]>()
  for (const x of of('price')) if (x.fn) { const k = `${x.what}|${x.fn.name.replace(/\d+/g, '#').replace(/_([A-Z]{2})\w+?(#)?(Raise|Lower)$/, '_$1$3')}`, l = bills.get(k); if (l) l.push(x.fn); else bills.set(k, [x.fn]) }
  add({ id: 'price', sure: 'likely', title: 'Asks for more or less than it costs', of: 'function', who: 'The same in', fine: 'every button asks for what it takes', what: 'The condition of a button asks for another amount of monarch power than the action takes.', effect: 'The button stays grey although the shown price could be paid, or the power falls below zero.', fix: 'Write the same number in both places.', list: [...bills].map(([k, l]) => ({ id: `price:${l[0].name}`, keys: [], fn: l[0], by: l.slice(1), system: l[0].system, note: k.split('|')[0].split(', ').map(x => { const [p, a, b] = x.split(' '); return a === b ? `${b} ${POWER[p]} power` : `asks for ${a} ${POWER[p]} power, takes ${b}` }).join('; ') + (l.length > 1 ? ` (${l.length} steps)` : '') })) })
  const flags = of('flag').map(x => { const m = /^(\S+)(?: \(meant: (.+)\?\))?$/.exec(x.what)!; return { id: `flag:${m[1]}`, missing: m[1], keys: [], fn: null, by: x.by, system: x.by[0]?.system ?? home, note: '', ...(m[2] && { meant: m[2] }) } }).sort((a, b) => b.by.length - a.by.length), never = 'The answer is always no, so a choice, a condition or a whole chain of events never comes.'
  add({ id: 'flagtypo', sure: 'likely', title: 'Flags with a slip in the name', of: 'function', head: 'Flag', who: 'Asked in', fine: 'no flag name looks like a slip', what: 'The script asks for a flag that no line sets, and there is one with nearly the same name.', effect: never, fix: 'Use the name that is set.', list: flags.filter(x => x.meant) })
  add({ id: 'flag', sure: 'tidy', title: 'Flags that are never set', of: 'function', head: 'Flag', who: 'Asked in', fine: 'every flag that is asked for is set somewhere', what: 'The script asks for a flag, but no line sets it.', effect: never, fix: 'Set the flag where it belongs, or delete the question.', blind: 'Most of them belong to content that was removed. Missions, history and start data were searched, the interface folder was not.', list: flags.filter(x => !x.meant) })
  add({ id: 'unset', sure: 'look', title: 'Read, never written', of: 'key', who: 'Read in', fine: 'every key that is read is also written', what: 'The script asks for these keys, but no line of it ever gives them a value.', effect: 'They are always 0: a sum misses a part, a question always gets the same answer.', fix: 'Take the reading line out, or find out who should have set the key.', blind: `The start data (history, start simulation) is not read here: a key that only gets its value there is listed too.${given.length ? ` ${plural(given.length, 'more key')} that the guide knows as given at the start ${given.length === 1 ? 'is' : 'are'} left out.` : ''}${dead ? ` ${plural(dead, 'more key')} ${dead === 1 ? 'is' : 'are'} only read in functions that nothing calls.` : ''}`, list: rows('unset', unset.filter(k => !given.includes(k)), k => users(k, false), l => (l.some(k => k.texts) ? `Shown in ${plural(l.reduce((a, k) => a + k.texts, 0), 'text')}, always 0` : ''), home) })
  add({ id: 'shown', sure: 'look', title: 'Shown, never written', of: 'key', who: '', fine: 'every key in a text is also written', what: 'A text of the game shows these keys, but the script never touches them.', effect: 'If the text is still on screen somewhere, the player reads 0.', fix: 'Take the number out of the text, or delete the text when nothing uses it.', blind: 'Whether the text itself is still used is not checked.', list: rows('shown', c.keys.filter(k => k.texts > 0 && !k.touches.length && !START.test(k.name)), () => [], l => plural(l.reduce((a, k) => a + k.texts, 0), 'text'), home) })
  add({ id: 'twin', sure: 'look', title: 'Event numbers written in another way', of: 'event', who: 'Started in', fine: 'event numbers are written alike', what: 'No event has exactly this number, but the events of the same file are written with zeros in front: .4 here, .004 there.', effect: 'Probably nothing, as the game reads the number and not the letters. Searching for the event misses the place.', fix: 'Write the number the way the event itself does.', list: missing('twin', awakeOnly(events.filter(x => twin.get(x.what))), n => twin.get(n)) })
  const paid = c.fns.filter(f => f.cost && f.cost.per !== 'run' && (f.cost.own ?? 0) > 0), all = paid.reduce((a, f) => a + f.cost!.own!, 0)
  if (all > 0) add({ id: 'heavy', sure: 'look', title: 'Takes much of the time', of: 'function', who: 'Called by', fine: 'no function takes much more time than others', what: 'Each of these takes at least 1 percent of the time of the whole script by itself, without what it calls.', effect: 'The game stands still longer on the days they run.', fix: 'Skip places where nothing changed, and give or take a modifier only when it is a different one.', list: paid.filter(f => f.cost!.own! >= all / 100).sort((a, b) => b.cost!.own! - a.cost!.own!).slice(0, 25).map(f => { const m = modifierShare(f); return { id: `heavy:${f.kind}:${f.name}`, keys: [], fn: f, by: uniq(f.callers.map(x => x.from)), system: f.system, note: `${f.cost!.how === 'measured' ? '' : '≈ '}${ms(f.cost!.own!)} a year, ${(f.cost!.own! / all * 100).toFixed(1)}% of all${m >= 0.5 ? `. ${Math.round(m * 100)}% of its work is giving and taking modifiers` : ''}` } }) })
  const names = new Map<string, Fn[]>()
  for (const f of c.fns) if (OWN.has(f.kind)) { const k = `${f.kind}:${f.name}`, l = names.get(k); if (l) l.push(f); else names.set(k, [f]) }
  add({ id: 'twice', sure: 'look', title: 'Defined twice', of: 'function', who: 'The other one', fine: 'no name is defined twice', what: 'Two definitions of the same kind have the same name.', effect: 'Only one of them counts, and it is not defined which one: the build reads the files in no fixed order. A change in the other does nothing.', fix: 'Delete one of them, or give it its own name.', list: [...names.values()].filter(l => l.length > 1).map(l => ({ id: `twice:${l[0].kind}:${l[0].name}`, keys: [], fn: l[0], by: l.slice(1), system: l[0].system, note: `Also in ${l.slice(1).map(f => `${f.file.path.split('/').pop()}:${f.line}`).join(', ')}` })) })

  const written = c.keys.filter(k => !k.texts && k.touches.length > 0 && !k.touches.some(t => t.op === 'r')), unread = written.filter(k => k.touches.some(t => live.has(t.fn))), idle = written.length - unread.length
  add({ id: 'unread', sure: 'tidy', title: 'Written, never read', of: 'key', who: 'Written in', fine: 'every key that is written is also read', what: 'These keys get a value, but no line of script asks for it and no text shows it.', effect: 'Nothing that a player sees. The work costs a little time and every value makes the save larger.', fix: 'Delete the lines that write it, then the slot is free for something new.', blind: `${idle ? `${plural(idle, 'more key')} ${idle === 1 ? 'is' : 'are'} only written in functions that nothing calls. ` : ''}Values that are kept for a later idea look the same.`, list: rows('unread', unread, k => users(k, true), l => (l.every(k => k.field?.role === 'unused') ? 'Known as out of use' : ''), home) })
  const lonely = calls.filter(f => !f.callers.length && !f.elsewhere), nobody = lonely.filter(f => f.name[0] !== '_'), low = lonely.length - nobody.length
  add({ id: 'nocall', sure: 'tidy', title: 'Never called', of: 'function', who: '', fine: 'every function is called', what: 'No other part of the script names these effects and triggers.', effect: 'Nothing: the game never runs them.', fix: 'Delete them, or call them where they were meant to be.', blind: `${low ? `${plural(low, 'more function')} with _ at the start of the name ${low === 1 ? 'is' : 'are'} left out. ` : ''}Missions, units, names of governments and the interface folder are not read here. Search the whole mod for the name before you delete one.`, list: nobody.map(f => ({ id: `nocall:${f.kind}:${f.name}`, keys: [], fn: f, by: [], system: f.system, note: '' })) })
  add({ id: 'idle', sure: 'tidy', title: 'Events nothing starts', of: 'event', who: '', fine: 'every event is started by something', what: 'These events only run when something starts them, and no line of the script does.', effect: 'They never happen, and neither does what they lead to.', fix: 'Start them where they belong, or delete them.', blind: 'The app does not read missions itself. It knows the names that the missions of v3.0-dev use, so an event that only a new mission starts can stand here by mistake.', list: of('idle').filter(x => x.fn).map(x => ({ id: `idle:${x.fn!.name}`, keys: [], fn: x.fn, by: [], system: x.fn!.system, note: '' })) })
  add({ id: 'asleep', sure: 'tidy', title: 'Broken lines that never run', of: 'key', who: 'Used in', fine: 'no broken lines in unused functions', what: 'These names do not exist, but only functions that nothing calls use them.', effect: 'Nothing, as long as nobody calls the function.', fix: 'Delete the function around them. Before you call it again, repair it.', list: [...missing('asleep', asleep(of('key')), nearKey, 'Key'), ...missing('asleep', asleep(of('function')), nearFn, 'Function'), ...missing('asleep', asleep(events), n => twin.get(n), 'Event')] })
  const slots = c.keys.filter(k => FREE.test(k.name) && !k.touches.length && !k.texts), still = c.keys.filter(k => !FREE.test(k.name) && !k.touches.length && !k.texts), bare = still.filter(k => !CONSTANT.test(k.name) && !START.test(k.name)), set = still.length - bare.length
  add({ id: 'slots', sure: 'tidy', title: 'Free key slots', of: 'key', who: '', fine: 'no free key slots', what: 'Keys that were given up on purpose: their names begin with UNUSED_ or Del_, and nothing touches them.', effect: 'Nothing. They wait for the next new key.', fix: 'Rename one in vars.txt instead of adding a line at the end, then run keys_2_createeffects.py.', list: rows('slots', slots, () => [], () => '', home) })
  add({ id: 'bare', sure: 'tidy', title: 'Nothing touches it', of: 'key', who: '', fine: 'every key is used', what: 'No line of script writes or reads these keys, and no text shows them.', effect: 'Nothing. They are free slots that do not say so.', fix: 'Rename them to UNUSED_… or use the slot for something new.', blind: `${[slots.length && `${plural(slots.length, 'more key')} ${slots.length === 1 ? 'is' : 'are'} known as free: see “Free key slots”.`, set && `${plural(set, 'constant or start value', 'constants and start values')} ${set === 1 ? 'is' : 'are'} left out.`].filter(Boolean).join(' ')} Start data, missions and the interface folder are not read here.`.trim(), list: rows('bare', bare, () => [], () => '', home) })

  add({ id: 'old', sure: 'guide', title: 'Explained, but changed since', of: 'function', who: '', fine: 'no sentence is out of date', what: 'The script of these functions is not the one their sentence was written for.', effect: 'The sentence in this guide may be out of date.', fix: 'Read the function and correct the sentence.', list: c.fns.filter(f => f.old).map(f => ({ id: `old:${f.kind}:${f.name}`, keys: [], fn: f, by: [], system: f.system, note: f.text })) })
  add({ id: 'mute', sure: 'guide', title: 'Functions without a sentence', of: 'function', who: 'Called by', fine: 'every function has a sentence', what: 'Nobody has written down what these effects and triggers are for.', effect: 'Whoever finds one has to read its script.', fix: 'Add a sentence to the guide, or a comment in the line above the function.', list: calls.filter(f => !f.text).map(f => ({ id: `mute:${f.kind}:${f.name}`, keys: [], fn: f, by: uniq(f.callers.map(x => x.from)), system: f.system, note: '' })) })
  add({ id: 'classless', sure: 'guide', title: 'Keys without a class', of: 'key', who: 'Used in', fine: 'every key has a class', what: 'New keys that the guide does not know yet: they have no name in plain words and no place among the classes.', effect: 'They are hard to find here, and stand with their script name everywhere.', fix: 'Add them to a class of the guide.', list: c.keys.filter(k => !k.cls && !FREE.test(k.name)).map(k => ({ id: `classless:${k.name}`, keys: [k], fn: null, by: uniq(k.touches.map(t => t.fn)), system: k.touches[0]?.fn.system ?? home, note: '' })) })
  return out
})

/** What is left of the groups after hiding and choosing a system. Groups without a row stay, with an empty list. */
export function pick(groups: Group[], system: string, hidden: ReadonlySet<string>, showHidden: boolean): Group[] {
  return groups.map(g => ({ ...g, list: g.list.filter(f => (!system || f.system.id === system) && (showHidden || !hidden.has(f.id))) }))
}
/** How many things a group is about: siblings of a key share one row. */
export const things = (g: Group) => g.list.reduce((a, f) => a + Math.max(1, f.keys.length), 0)
/** "18", or where siblings share a row "18 rows, 54 keys". */
export const amount = (g: Group) => { const n = things(g); return n === g.list.length ? n.toLocaleString('en-US') : `${plural(g.list.length, 'row')}, ${plural(n, 'key')}` }
/** What was looked for and not found, in one sentence. What is probably left over and missing words are not worth a mention. */
export function fineText(groups: Group[]): string {
  const l = groups.filter(g => !g.list.length && (g.sure === 'sure' || g.sure === 'likely' || g.sure === 'look')).map(g => g.fine)
  return l.length ? `Checked and fine: ${l.length > 1 ? `${l.slice(0, -1).join(', ')} and ${l[l.length - 1]}` : l[0]}.` : ''
}
/** Things worth looking at: leftovers and missing words are counted apart. */
export const toLook = (groups: Group[]) => groups.reduce((a, g) => a + (g.sure === 'tidy' || g.sure === 'guide' ? 0 : g.list.length), 0)
const place = (f: Fn) => `${f.file.path}:${f.line}`
const some = (l: string[], n: number) => l.slice(0, n).join(', ') + (l.length > n ? ` and ${(l.length - n).toLocaleString('en-US')} more` : '')
/** A group as text for a chat or an issue. */
export function groupText(g: Group, version: string, most = 60): string {
  const line = (f: Finding) => {
    const head = f.spot ? `${f.spot.path}:${f.spot.line}` : f.missing ? `\`${f.missing}\`${f.fn ? ` missing in calls of \`${f.fn.name}\`` : ''}` : f.keys.length ? `${some(f.keys.map(k => `\`${k.name}\``), 4)}${f.keys[0].label ? ` (${f.keys[0].label}${f.keys.length > 1 ? ', …' : ''})` : ''}` : `\`${f.fn!.name}\` (${place(f.fn!)})`
    return `- ${[head, f.meant && `perhaps \`${typeof f.meant === 'string' ? f.meant : f.meant.name}\``, f.note, f.by.length && g.who && `${g.who.toLowerCase()} ${some(f.by.map(b => `\`${b.name}\` (${place(b)})`), 3)}`].filter(Boolean).join('; ')}`
  }
  return [`**${g.title}** (${amount(g)}, ${version})`, `${g.what} ${g.effect}`, '', ...g.list.slice(0, most).map(line), ...(g.list.length > most ? [`- … and ${(g.list.length - most).toLocaleString('en-US')} more`] : [])].join('\n')
}

// ---- two versions
export type Changed = CodeDiff['changed'][number]
export type How = 'works' | 'numbers' | 'same'
export const howOf = (x: Changed): How => (x.same ? 'same' : x.numbers ? 'numbers' : 'works')
/** A piece of a line. was: the number that stood here before. hit: this word is what differs. */
export interface Piece { s: string; was?: string; hit?: boolean }
/** ~ is a line in which only numbers differ, told once; - and + with hits belong together. */
export interface DiffRow { t: ' ' | '-' | '+' | '~' | '…'; depth: number; pieces: Piece[] }
const cut = (s: string) => s.match(/\s+|\d+(?:\.\d+)?(?![\w.])|[\w.$:@]*\w|./g) ?? [], NUMBER = /^\d+(\.\d+)?$/
/** Longest common part of two lists of words, as flags. */
function common(a: string[], b: string[]): { a: boolean[]; b: boolean[]; n: number } {
  const w = b.length + 1, t = new Uint16Array((a.length + 1) * w), x = a.map(() => false), y = b.map(() => false)
  for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--) t[i * w + j] = a[i] === b[j] ? t[(i + 1) * w + j + 1] + 1 : Math.max(t[(i + 1) * w + j], t[i * w + j + 1])
  for (let i = 0, j = 0; i < a.length && j < b.length;) if (a[i] === b[j]) { x[i++] = y[j++] = true } else if (t[(i + 1) * w + j] >= t[i * w + j + 1]) i++; else j++
  return { a: x, b: y, n: t[0] }
}
const words = (l: string[]) => l.filter(x => x.trim() && /\w/.test(x))
function alike(a: string[], b: string[]): number {
  const x = words(a), y = words(b)
  if (!x.length || !y.length) return 0
  return 2 * common(x, y).n / (x.length + y.length)
}
const bare = (s: string) => s.replace(/\d+(\.\d+)?/g, '#')
/** One line for two that differ in numbers only. */
function stepped(was: string, now: string): DiffRow | null {
  const x = cut(was.trimStart()), y = cut(now.trimStart())
  if (x.length !== y.length || !x.every((s, k) => s === y[k] || (NUMBER.test(s) && NUMBER.test(y[k])))) return null
  return { t: '~', depth: (now.length - now.trimStart().length) >> 1, pieces: join(y.map((s, k) => (s === x[k] ? { s } : { s, was: x[k] }))) }
}
/** Where a function has the same lines with other numbers, a line belongs to the one in the same place. Comparing them as text can pair level 3 of before with level 2 of now. Null when they do not match place by place. */
function inPlace(lines: Changed['lines']): DiffRow[] | null {
  const out: DiffRow[] = []
  for (let i = 0; i < lines.length;) {
    if (lines[i][0] === '…') { out.push({ t: '…', depth: 0, pieces: [] }); i++; continue }
    const was: string[] = [], now: string[] = []
    for (; i < lines.length && lines[i][0] !== '…'; i++) { if (lines[i][0] !== '+') was.push(lines[i][1]); if (lines[i][0] !== '-') now.push(lines[i][1]) }
    if (was.length !== now.length) return null
    for (let k = 0; k < was.length; k++) { const r = bare(was[k]) === bare(now[k]) ? stepped(was[k], now[k]) : null; if (!r) return null; out.push(was[k] === now[k] ? { ...r, t: ' ' } : r) }
  }
  return out
}
const DENSE = 3000
/** The lines of a change made ready to be read: a removed line stands with the one that replaced it, and says which words differ. */
export function pairUp(lines: Changed['lines'], numbers = false): DiffRow[] {
  const placed = numbers ? inPlace(lines) : null
  if (placed) return placed
  const out: DiffRow[] = [], row = (t: DiffRow['t'], s: string, pieces?: Piece[]): DiffRow => { const depth = (s.length - s.trimStart().length) >> 1; return { t, depth, pieces: pieces ?? [{ s: s.trimStart() }] } }
  for (let i = 0; i < lines.length;) {
    const [t, s] = lines[i]
    if (t === '…') { out.push({ t, depth: 0, pieces: [] }); i++; continue }
    if (t === ' ') { out.push(row(' ', s)); i++; continue }
    const minus: string[] = [], plus: string[] = []
    for (; i < lines.length && (lines[i][0] === '-' || lines[i][0] === '+'); i++) (lines[i][0] === '-' ? minus : plus).push(lines[i][1])
    if (!minus.length || !plus.length || minus.length * plus.length > DENSE) { out.push(...minus.map(x => row('-', x)), ...plus.map(x => row('+', x))); continue }
    // the best way through both lists that keeps their order
    const a = minus.map(x => cut(x.trimStart())), b = plus.map(x => cut(x.trimStart())), w = b.length + 1, best = new Float64Array((a.length + 1) * w), like = a.map(x => b.map(y => { const v = alike(x, y); return v >= 0.5 ? v : 0 }))
    for (let m = a.length - 1; m >= 0; m--) for (let p = b.length - 1; p >= 0; p--) best[m * w + p] = Math.max(best[(m + 1) * w + p], best[m * w + p + 1], like[m][p] ? best[(m + 1) * w + p + 1] + like[m][p] : 0)
    let m = 0, p = 0
    while (m < a.length || p < b.length) {
      if (m < a.length && p < b.length && like[m][p] && best[m * w + p] === best[(m + 1) * w + p + 1] + like[m][p]) {
        const x = a[m], y = b[p], one = stepped(minus[m], plus[p])
        if (one) out.push(one)
        else { const c = common(x, y); out.push(row('-', minus[m], join(x.map((s, k) => ({ s, hit: !c.a[k] })))), row('+', plus[p], join(y.map((s, k) => ({ s, hit: !c.b[k] }))))) }
        m++; p++
      } else if (m < a.length && (p >= b.length || best[(m + 1) * w + p] >= best[m * w + p + 1])) out.push(row('-', minus[m++]))
      else out.push(row('+', plus[p++]))
    }
  }
  return out
}
/** Only the lines that differ, each below the conditions it stands under. */
export function under(rows: DiffRow[]): DiffRow[] {
  const keep = new Set<number>()
  rows.forEach((r, i) => {
    if (r.t === ' ' || r.t === '…') return
    keep.add(i)
    for (let j = i - 1, d = r.depth; j >= 0 && d > 0 && rows[j].t !== '…'; j--) if (rows[j].depth < d) { d = rows[j].depth; keep.add(j) }
  })
  return rows.filter((_, i) => keep.has(i))
}
/** Neighbours of the same sort become one piece. A space between two words that differ belongs to them. */
function join(l: Piece[]): Piece[] {
  const out: Piece[] = []
  l.forEach((p, i) => {
    const q = !p.s.trim() ? { s: p.s, hit: !!l[i - 1]?.hit && !!l[i + 1]?.hit } : p, last = out[out.length - 1]
    if (last && q.was === undefined && last.was === undefined && !!last.hit === !!q.hit) last.s += q.s
    else out.push({ s: q.s, ...(q.was !== undefined && { was: q.was }), ...(q.hit && { hit: true }) })
  })
  return out
}
/** Splits a piece into words that may be names of keys or functions, and what stands between. A short small word is never a name. */
export function namesIn(s: string): { s: string; name: boolean }[] {
  const out: { s: string; name: boolean }[] = []
  let at = 0
  for (const m of s.matchAll(/[A-Za-z_][\w.]*\w/g)) { if (!/[A-Z_]/.test(m[0]) || m[0].length < 4) continue; if (m.index > at) out.push({ s: s.slice(at, m.index), name: false }); out.push({ s: m[0], name: true }); at = m.index + m[0].length }
  if (at < s.length) out.push({ s: s.slice(at), name: false })
  return out
}

export interface Part { system: System; changed: { x: Changed; fn: Fn; how: How; /** Others with exactly the same change. */ also: Fn[] }[]; fresh: Fn[] }
export interface Differences { parts: Part[]; /** Changed, but not in the map of the shown version. */ lost: Changed[]; works: number; numbers: number; same: number; fresh: number; gone: CodeDiff['gone']; keys: { fresh: Key[]; gone: string[]; /** Free slots that got a name, and keys that became free slots. */ used: number; freed: number }; more: number; none: boolean }
/** Changed functions of a part, with those that share a change. */
export const countOf = (p: Part, how?: How) => p.changed.reduce((a, e) => a + (!how || e.how === how ? 1 + e.also.length : 0), 0)
const RANK: Record<How, number> = { works: 0, numbers: 1, same: 2 }
export function differences(c: Code, d: CodeDiff): Differences {
  const parts = new Map<System, Part>(), at = (s: System) => { let p = parts.get(s); if (!p) parts.set(s, (p = { system: s, changed: [], fresh: [] })); return p }, find = (x: { name: string; kind: string }) => c.fn.get(x.name)?.find(f => f.kind === x.kind), lost: Changed[] = [], n = { works: 0, numbers: 0, same: 0 }
  for (const x of d.changed) { const fn = find(x), how = howOf(x); n[how]++; if (fn) at(fn.system).changed.push({ x, fn, how, also: [] }); else lost.push(x) }
  for (const x of d.new) { const fn = find(x); if (fn) at(fn.system).fresh.push(fn) }
  for (const p of parts.values()) {
    const m = new Map<string, Part['changed'][number]>()
    p.changed = p.changed.filter(e => { const k = e.x.lines.filter(l => l[0] === '-' || l[0] === '+').map(l => l.join('')).join('\n'), first = k ? m.get(k) : undefined; if (first) { first.also.push(e.fn); return false } if (k) m.set(k, e); return true })
  }
  for (const p of parts.values()) { p.changed.sort((a, b) => RANK[a.how] - RANK[b.how] || a.fn.file.i - b.fn.file.i || a.fn.line - b.fn.line); p.fresh.sort((a, b) => a.file.i - b.file.i || a.line - b.line) }
  const work = (p: Part) => countOf(p, 'works') * 3 + countOf(p, 'numbers') * 2 + p.fresh.length
  return { parts: [...parts.values()].sort((a, b) => work(b) - work(a) || a.system.i - b.system.i), lost, ...n, fresh: d.new.length, gone: d.gone, more: d.more,
    keys: { fresh: d.keys.new.map(k => c.key.get(k)).filter(k => !!k), gone: d.keys.gone, used: d.keys.gone.filter(k => FREE.test(k)).length, freed: d.keys.new.filter(k => FREE.test(k)).length }, none: !d.changed.length && !d.new.length && !d.gone.length && !d.keys.new.length && !d.keys.gone.length }
}

/** Who may work differently when a function writes something else: step 1 reads what it writes, step 2 reads what those write, and so on. Helper values stay inside. */
export function ripple(f: Fn, steps = 4): { keys: Key[]; steps: Fn[][] } {
  const out: Fn[][] = [], seen = new Set<Fn>([f]), known = new Set<Key>(), written = (l: Fn[]) => uniq(l.flatMap(x => x.touches.filter(t => isWrite(t.op) && t.key.field?.role !== 'scratch' && t.key.cls?.scope !== 'scratch' && !known.has(t.key)).map(t => t.key))), first = written([f])
  let keys = first
  for (let i = 0; i < steps && keys.length; i++) {
    const next: Fn[] = []
    for (const k of keys) { known.add(k); for (const t of k.touches) if (t.op === 'r' && !seen.has(t.fn)) { seen.add(t.fn); next.push(t.fn) } }
    if (!next.length) break
    out.push(next); keys = written(next)
  }
  return { keys: first, steps: out }
}

const say = (r: DiffRow) => r.pieces.map(p => (p.was === undefined ? p.s : `${p.was} → ${p.s}`)).join('')
/** The changes in short, for a pull request or a chat. */
export function changesText(d: Differences, version: string, against: string, most = 12): string {
  const n = [d.works && `${plural(d.works, 'function')} ${d.works === 1 ? 'works' : 'work'} differently`, d.numbers && `${d.works ? d.numbers.toLocaleString('en-US') : plural(d.numbers, 'function')} with other numbers`, d.fresh && `${d.fresh.toLocaleString('en-US')} new`, d.gone.length && `${d.gone.length.toLocaleString('en-US')} removed`, d.keys.fresh.length && plural(d.keys.fresh.length, 'new key')].filter(Boolean).join(', '), out = [`**${version} compared with ${against}**`, `${n || 'No difference in the logic'}.`]
  for (const p of d.parts) {
    const l = p.changed.filter(x => x.how !== 'same')
    if (!l.length && !p.fresh.length) continue
    out.push('', `**${p.system.name}**`)
    for (const { x, fn, how, also } of l.slice(0, most)) {
      const rows = how === 'numbers' ? pairUp(x.lines, true).filter(r => r.t === '~') : []
      out.push(`- \`${fn.name}\`${also.length ? ` and ${also.length} more with the same change` : ''}${fn.title || fn.text ? `: ${fn.title || fn.text.split(/(?<=\.)\s/)[0]}` : ''}${rows.length ? `\n${rows.slice(0, 3).map(r => `  - ${say(r)}`).join('\n')}${rows.length > 3 ? `\n  - … ${rows.length - 3} more` : ''}` : ''}`)
    }
    if (l.length > most) out.push(`- … and ${l.length - most} more`)
    for (const f of p.fresh.slice(0, most)) out.push(`- new: \`${f.name}\`${f.title || f.text ? `: ${f.title || f.text.split(/(?<=\.)\s/)[0]}` : ''}`)
    if (p.fresh.length > most) out.push(`- … and ${p.fresh.length - most} more new ones`)
  }
  if (d.gone.length) out.push('', `Removed: ${some(d.gone.map(x => `\`${x.name}\``), 20)}`)
  return out.join('\n')
}
