import { useQuery } from '@tanstack/react-query'
import { api } from '../api'
import type { GameSim, Run } from '../api/types'
import { client, isEnsemble, seedCount } from './data'
import { go } from './router'
import { toast } from './store'

/** Sims that people ran in the game and committed to MEIOU. */
export const useGameSims = (on = true) => useQuery({ queryKey: ['ingame'], queryFn: () => api.gameSims(), enabled: on, staleTime: 60_000 })

/** The finished run of such a sim. The first time the server reads its files, which takes some seconds, or half a minute for a version nobody has used here. */
export async function openSim(sha: string): Promise<Run> {
  let r = await api.openSim(sha)
  for (let i = 0; i < 400 && r.state !== 'done' && r.state !== 'failed'; i++) { await new Promise(f => setTimeout(f, 700)); r = await api.run(r.id) }
  void client.invalidateQueries({ queryKey: ['ingame'] })
  if (r.state !== 'done') throw new Error(r.error ? `This sim cannot be shown: ${r.error}` : 'Reading this sim takes too long. Try it again in a minute.')
  client.setQueryData(['run', r.id], r)
  return r
}
/** The game's sim as A and our own of the same version as B, computed first if there is none yet. */
export async function againstOurs(s: GameSim, runs: Run[]): Promise<void> {
  const sim = await openSim(s.sha), good = (r: Run) => r.sha === s.sha && !r.overrides.length && !r.climate && r.iters === sim.iters && r.finalise && !/^(failed|cancelled)$/.test(r.state)
  let ours = runs.filter(good).sort((x, y) => (isEnsemble(y) ? seedCount(y) : 1) - (isEnsemble(x) ? seedCount(x) : 1))[0]
  if (!ours || seedCount(ours) < 4) {
    ours = await api.createRun({ name: `Same version as the sim of ${s.date.slice(0, 10)}`, ref: `commit:${s.sha}`, iters: sim.iters, seed: 1, seeds: 4, patches: null, overrides: [], finalise: true })
    void client.invalidateQueries({ queryKey: ['runs'] }); void client.invalidateQueries({ queryKey: ['queue'] })
    if (ours.state !== 'done') toast('SimMEIOU computes the same version now, with 4 seeds. The comparison opens by itself', 'info')
  }
  go('compare', '', { a: sim.id, b: ours.id, it: null })
}
