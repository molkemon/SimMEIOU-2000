import type { CodeDiff, RawCode, Told } from '../../lib/code'

/** A tiny made-up mod: one class of people, one industry, three functions. */
export const code: RawCode = {
  systems: [{ id: 'people', name: 'People', text: 'Who lives in a province.' }, { id: 'production', name: 'Industries', text: 'What they make.' }],
  sets: { class: { SF: 'Peasants', NO: 'Nobles' }, slot: { 0: '0', 1: '1' } }, year: [{ id: 'jan', name: 'January', when: 'every year', steps: [{ event: 'DEMO.1', day: '+1', name: 'Work', text: 'Industries make goods.', system: 'production' }] }], build: null,
  classes: [
    { id: 'class', name: 'Population class', system: 'people', scope: 'province', text: 'One kind of people of a province.', count: '2 in every province', fields: [{ key: '<class>_Total', name: '{class}: people', text: 'How many there are, in thousands.', unit: 'thousand', group: 'Number', role: 'state', sets: ['class'], keys: [[0, 'SF'], [1, 'NO']] }], links: [{ to: 'industry', kind: 'feeds', text: 'work in it' }] },
    { id: 'industry', name: 'Industry slot', system: 'production', scope: 'province', text: 'One industry of a province.', count: 'up to 2', fields: [{ key: 'Prod_S<slot>Size', name: 'Industry {slot}: size', text: 'How large it is.', group: 'Size', role: 'state', sets: ['slot'], keys: [[2, '0'], [3, '1']] }] },
  ],
  files: [['events/demo.txt', 'production', 'The demo year.'], ['common/scripted_effects/demo.txt', 'production', 'Demo effects.']],
  items: [['DEMO.1', 'event', 0, 1, 'c', 'Starts the work of the year.', 'A year of work'], ['Demo_Work', 'effect', 1, 1, 'p', 'Lets the industry grow with its workers.'], ['Demo_Grow', 'effect', 1, 9, 'p', 'More people are born.']],
  keys: [['SF_Total', 'aaa', 1, '4:2', 3, 0, 0, 'Peasants: people', 'How many there are, in thousands.'], ['NO_Total', 'aab', 2, '4:2', 1, 0, 0, 'Nobles: people', 'How many there are, in thousands.'], ['Prod_S0Size', 'aac', 3, '', 0, 1, 0, 'Industry 0: size', 'How large it is.'], ['Prod_S1Size', 'aad', 4, '', 0, 1, 0, 'Industry 1: size', 'How large it is.']],
  calls: [[0, 1, 1], [0, 2, 1]], touch: [[1, 2, '+', 'p', 1], [1, 0, 'r', 'p', 1], [2, 0, '+', 'p', 1]],
  cost: { items: { 0: { n: 1, own: 0.1, total: 4, how: 'estimated' }, 1: { n: 100, own: 3, total: 3, how: 'counted' }, 2: { n: 100, own: 0.9, total: 0.9, how: 'measured' } } },
}
export const explain = (name: string): Told => ({ item: 1, args: {}, calls: [], file: 'common/scripted_effects/demo.txt', from: 1, to: 5, script: `${name} = {\n\tchange_key = { lhs = Prod_S0Size which = SF_Total }\n}`, sections: [{ title: '', b: [{ t: 'math', key: 'Prod_S0Size', op: '+', e: ['*', { k: 'SF_Total' }, 0.1], line: 2 }] }] })
export const diff: CodeDiff = { changed: [{ name: 'Demo_Work', kind: 'effect', numbers: true, same: false, lines: [['-', 'Prod_S0Size += SF_Total * 0.1'], ['+', 'Prod_S0Size += SF_Total * 0.2']] }], more: 0, new: [{ name: 'Demo_New', kind: 'effect' }], gone: [], keys: { new: [], gone: [] } }
