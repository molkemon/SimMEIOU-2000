import { type Api, ApiError, type ChangedFile, type Changes, type Conflict, type RunSpec, type Saved, type SavePreview, type SaveRecord, type SaveTarget, type Wanted } from '../types'

/** The mock's version of "save the numbers": invented script lines around the changed numbers, with one conflict of each usual kind. */
export function mockSave(spec: (w: Wanted) => RunSpec & { id?: string }, nameOf: (target: string) => { label: string; value: number }, local: boolean, patches: { id: string; title: string }[]):
  Pick<Api, 'changes' | 'changesFile' | 'saves' | 'savePreview' | 'save' | 'undoSave' | 'startState'> {
  const wait = (ms: number) => new Promise(r => setTimeout(r, ms)), saves: SaveRecord[] = [], open = new Map<string, { w: Wanted; p: SavePreview }>()
  const folder: SaveTarget = { id: 'folder:work', label: 'Working copy', path: '/work/MEIOUandTaxes', branch: 'v3.0-prices', sha: '4fb336787', dirty: true }
  const file = (path: string, rows: [string, string, string][], more: Partial<ChangedFile> = {}): ChangedFile => ({
    path, numbers: rows.length, lines: rows.length, literals: rows.map(([l, from, to], i) => ({ id: `${path}#${i}`, line: 71 + 12 * i, col: 40, from, to, by: l, label: l })),
    diff: `diff --git a/${path} b/${path}\n--- a/${path}\n+++ b/${path}\n` + rows.map(([l, a, b], i) => { const n = 70 + 12 * i, s = (v: string) => (path === 'constants.txt' ? `${l} : ${v}\t\t# what it does\n` : `\t\tmultiply_key = { lhs = Tmp_${i} value = ${v} } # ${l}\n`); return `@@ -${n},3 +${n},3 @@\n \tif = {\n-${s(a)}+${s(b)} \t}\n` }).join(''), ...more,
  })
  const make = (w: Wanted, folder?: SaveTarget): Changes => {
    const s = spec(w), std = s.patches ?? [], on = w.patches ?? std, cold = !!s.climate && w.climate !== false, pick = (c: Omit<Conflict, 'choice'>): Conflict => ({ ...c, choice: w.choices?.[c.id] ?? w.choices?.[c.kind] ?? (folder ? null : c.options[0].id) })
    const rows = s.overrides.map(o => { const k = nameOf(o.target), v = o.op === 'scale' ? k.value * o.value : o.value; return [k.label, String(k.value), String(Number(v.toFixed(3)))] as [string, string, string] }), conflicts: Conflict[] = []
    if (rows.length) conflicts.push(pick({ id: 'constant:Growth_PointNeutralFill', kind: 'constant_differs', name: 'Growth_PointNeutralFill', text: 'Growth_PointNeutralFill is 0.85 in constants.txt but 0.825 in the script already.', options: [{ id: 'both', label: `write ${rows[0][2]} into the script and constants.txt` }, { id: 'script', label: 'write only the script; constants.txt keeps 0.85, and the next run of constants.py takes the change back' }, { id: 'skip', label: 'leave this constant out' }] }))
    if (rows.length > 1 && folder) conflicts.push(pick({ id: 'value:x', kind: 'value', file: 'common/scripted_effects/SYS-Growth.txt', line: 83, stmt: 'multiply_key = { lhs = Tmp_1 value = 0.9 }', text: `The folder has 0.9 here, the run started from ${rows[1][1]}.`, options: [{ id: 'ours', label: `write ${rows[1][2]}` }, { id: 'theirs', label: 'keep 0.9' }] }))
    if (cold) conflicts.push(pick({ id: 'generated:events/00-Province_Setup.txt', kind: 'generated', file: 'events/00-Province_Setup.txt', text: 'events/00-Province_Setup.txt is written by provsize.py: its next run overwrites these numbers. Their real source is the map and the climate and soil images, so a lasting change belongs there.', options: [{ id: 'write', label: 'write it anyway' }, { id: 'skip', label: 'leave this file out' }] }))
    const said = (id: string) => conflicts.find(c => c.id === id)?.choice, files: ChangedFile[] = []
    if (rows.length) files.push(file('common/scripted_effects/SYS-Growth.txt', rows))
    if (on.length) files.push(file('common/scripted_effects/SYS-Prod_Misc.txt', [['Fix: Growing period', '0.5', '0']]))
    if (said('constant:Growth_PointNeutralFill') === 'both') files.push(file('constants.txt', [['Growth_PointNeutralFill', '0.85', rows[0][2]]]))
    if (cold && said('generated:events/00-Province_Setup.txt') === 'write') files.push(file('events/00-Province_Setup.txt', [['Climate', '5.934', '5.434'], ['Climate', '6.365', '5.865']], { numbers: 4026, lines: 4026, cut: '4,026 numbers: only the first 8 are shown', generated: { by: 'provsize.py', source: 'the map' }, summary: [{ key: 'Land_AvgTemp', numbers: 4026, lowest: -0.7, mean: -0.42, highest: -0.2 }] }))
    return { files, numbers: files.reduce((n, f) => n + f.numbers, 0), already: 0, conflicts, open: conflicts.filter(c => !c.choice).length, warnings: folder ? ['the folder is on the branch v3.0-prices now, it was on v3.0-dev when the numbers were calculated'] : [], parts: { patches: std.map(id => ({ id, title: patches.find(p => p.id === id)?.title ?? id, on: on.includes(id) })), climate: s.climate ? { id: s.climate, on: cold } : null } }
  }
  const mine = () => { if (!local) throw new ApiError('not found', 404) }
  return {
    async changes(w) { await wait(300); return make(w) },
    async changesFile(w) { await wait(300); return new Blob([make(w).files.map(f => f.diff).join('')]) },
    async saves() { mine(); return { saves: [...saves] } },
    async savePreview(w) { mine(); await wait(500); if (!/^(folder|local):/.test(spec(w).ref)) throw new ApiError('these numbers belong to a version from GitHub: only numbers of a folder or branch of this machine can be saved into src', 403, 'download the patch or the changed files instead'); const token = `t${open.size}`, p: SavePreview = { ...make(w, folder), token, folder, differs: { total: 3, files: ['common/scripted_effects/SYS-Trade.txt', 'events/SYS-CensusNew.txt', 'keys.txt'] } }; open.set(token, { w, p }); return p },
    async save(token): Promise<Saved> {
      mine(); await wait(500)
      const { w, p } = open.get(token)!, s = spec(w), id = `save${saves.length}`, files = p.files.map(({ path, numbers, lines }) => ({ path, numbers, lines }))
      saves.unshift({ id, folder: p.folder.path, run: w.run, name: s.name, state: 'saved', numbers: p.numbers, created: new Date().toISOString(), files, can_undo: true })
      return { id, folder: p.folder, files, numbers: p.numbers, summary: `${files.length} files changed, ${p.numbers} numbers in ${p.numbers} lines`, warnings: p.warnings, next: ['Look at the change with git diff and commit it yourself: SimMEIOU never does.', 'Build the mod again (apply_scripts), so that the game sees the new numbers.', 'The start state (events/00-POP_Init-*.txt) still belongs to the old numbers: it needs a new sim.'], simulate: { ...s, name: `${s.name} (saved in src)`, ref: p.folder.id, overrides: [], patches: [], climate: undefined, base_run: w.run } }
    },
    async startState(w) {
      mine(); await wait(300)
      const files = [0, 1, 2].map(n => `events/00-POP_Init-${n}.txt`)
      if ('run' in w) return { token: `start${w.run}`, folder, files, warnings: [] }
      const id = `save${saves.length}`
      saves.unshift({ id, start: true, folder: folder.path, name: 'Start state', state: 'saved', numbers: 0, created: new Date().toISOString(), files: files.map(path => ({ path, numbers: 0 })), can_undo: true })
      return { id, seed: 1, folder, files, summary: '3 files written', next: ['Build the mod again.'] }
    },
    async undoSave(id) { mine(); await wait(300); const s = saves.find(x => x.id === id)!; Object.assign(s, { state: 'undone', can_undo: false }); return s },
  }
}
