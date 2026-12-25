import { drawing } from '../map/ready'
import { Busy } from './base'

/** Waiting for the map. When the server says that it has to draw this version's map first, that is said, because it can take a while. */
export function MapWait({ source, children }: { source: string; children: string }) {
  const on = drawing.use(s => !!s.of[source])
  return <Busy>{on ? MAP_ONCE : children}</Busy>
}
export const MAP_ONCE = 'Preparing the map of this version, only needed once. This can take about 20 seconds'
