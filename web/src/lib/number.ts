import type { Knob, Literal, Override } from '../api/types'
import { lit } from './format'

/** What a statement does with its number. */
const DOES: Record<string, string> = { set_key: '=', set_variable: '=', multiply_key: '×', multiply_variable: '×', divide_key: '÷', divide_variable: '÷', change_key: '+', change_variable: '+', add_key: '+', subtract_key: '−', subtract_variable: '−', check_key: '≥', check_variable: '≥' }
const CLASS: Record<string, string> = { SF: 'peasants', NM: 'nomads', RE: 'residents', BG: 'burghers', NO: 'nobles', CL: 'clergy' }
export interface NumberName { /** The key or argument with what happens to it: “Land_Wheat ×”. */ name: string; /** Where it stands, in short. */ place: string; key: string }
/** A number of the script by the name of the key it sets, multiplies or tests, not by the effect that thousands of others stand in. */
export function numberName(id: string, l?: Literal): NumberName {
  const [file, def, path = ''] = id.split('#'), steps = path.split('.'), last = steps.at(-1) ?? '', verb = steps.at(-2) ?? '', key = l?.key || (last && last !== 'value' ? last : '') || def || id
  const does = last === 'value' ? DOES[verb] : undefined
  const who = l?.of ? ` ${CLASS[l.of] ?? l.of}` : '', prov = steps[0] === 'immediate' && /^\d+$/.test(steps[1] ?? '') ? `province ${steps[1]}, ` : ''
  return { key, name: does ? `${key} ${does}` : verb && last !== 'value' && !/^(if|else|else_if|limit|while|\d+)$/.test(verb) ? `${verb}${who}: ${key}` : key, place: `${prov}${def ? `${def}, ` : ''}${(l?.file ?? file).split('/').at(-1)}${l ? `:${l.line}` : ''}` }
}
/** The name of whatever a run changed: a knob, or a single number. */
export function targetName(target: string, knobs: Knob[] | undefined, numbers: Map<string, Literal>): { label: string; place?: string; was?: number; knob?: Knob } {
  const k = target[0] === '@' ? knobs?.[+target.slice(1)] : knobs?.find(x => x.id === target)
  if (k) return { label: k.label, was: k.mode === 'scale' ? undefined : k.value, knob: k }
  if (!target.includes('#')) return { label: target }
  const l = numbers.get(target), n = numberName(target, l)
  return { label: n.name, place: n.place, was: l?.value }
}
/** Numbers of the script that changed knobs move, with the value they get. Hand-set ones come later and win. */
export function movedBy(knobs: Knob[], changes: Record<string, { op: Override['op']; value: number }>): Map<string, { knob: Knob; value: (was: number) => number }> {
  const m = new Map<string, { knob: Knob; value: (was: number) => number }>()
  for (const k of knobs) { const c = changes[k.id]; if (c) for (const t of k.targets) m.set(t, { knob: k, value: was => (c.op === 'scale' ? Number(lit(Number((was * c.value).toFixed(3)))) : c.value) }) }
  return m
}
