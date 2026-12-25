import { FlaskConical, Play } from 'lucide-react'
import type { ReactNode } from 'react'
import { busy, useRuns } from '../state/data'
import { go, setParams } from '../state/router'
import { Bar, Btn, Busy, Empty } from './base'
import { defaultRun, RunMenu } from './Slots'

/** Where a view would show run A and there is none: why, and the one button that helps. */
export function NoRun({ children }: { children: ReactNode }) {
  const runs = useRuns().data, going = runs?.find(busy)
  if (!runs) return <main className="center"><Busy>Loading runs</Busy></main>
  return (
    <main className="center blank">
      {going ? <Empty title="The first run is on its way" icon={<Play size={22} />}><p>{children} “{going.name}” is at iteration {going.iter} of {going.iters}.</p><Bar value={going.iter / going.iters} busy /><Btn kind="primary" onClick={() => go('runs', going.id)}>Watch it</Btn></Empty>
        : <Empty title={runs.length ? 'No finished run yet' : 'Nothing simulated yet'} icon={<FlaskConical size={22} />}><p>{children}</p><span className="row"><Btn kind="primary" icon={<FlaskConical size={15} />} onClick={() => go('build')}>{runs.length ? 'Build a run' : 'Build the first run'}</Btn>{runs.length > 0 && <Btn onClick={() => go('runs')}>Look at the runs</Btn>}</span></Empty>}
    </main>
  )
}

/** The address names a run that cannot be shown. Never another run in its place: somebody would read the wrong numbers. */
export function LostRun() {
  const newest = defaultRun(useRuns().data)
  return (
    <main className="center blank">
      <div className="chooseb"><h2>This run cannot be shown</h2>
        <p className="lead">The address names a run that does not exist (any more), or that its author has not shared. Ask the person who sent the link, or choose another run.</p>
        {newest && <p><Btn onClick={() => setParams({ a: null }, true)}>Open the newest one, “{newest.name}”</Btn></p>}
        <RunMenu value="" onPick={v => v && setParams({ a: v }, true)} /></div>
    </main>
  )
}
