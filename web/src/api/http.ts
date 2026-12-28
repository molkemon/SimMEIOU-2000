import { decodeTable } from '../lib/binary'
import { type Api, ApiError, type ClimateScenario, type Detected, type GameSim, type HistoryMetric, type HistoryPlace, type HistorySource, type Literal, type Observation, type Token, type Run, type RunProgress, type RunState, type SeedPreset, type Setup, type SweepRaw, type WorldItem } from './types'

const q = (o: Record<string, string | number | undefined>) => {
  const p = new URLSearchParams()
  for (const k in o) if (o[k] != null && o[k] !== '') p.set(k, String(o[k]))
  const s = p.toString()
  return s ? `?${s}` : ''
}
const e = encodeURIComponent
/** Relative to the page, so the app also works below a path. */
const BASE = new URL('./api', location.href.split('#')[0]).pathname

export const onUnauthorised = { fn: () => {} }

async function send(path: string, init?: RequestInit): Promise<Response> {
  let r: Response
  try { r = await fetch(BASE + path, { credentials: 'same-origin', ...init }) } catch { throw new ApiError('The server does not answer. Is SimMEIOU 2000 running?') }
  if (r.ok) return r
  if (r.status === 401 && path !== '/login') onUnauthorised.fn()
  let msg = `${r.status} ${r.statusText}`, hint: string | undefined, code: string | undefined
  try { const j = await r.json(); msg = j.error ?? j.detail ?? msg; hint = j.hint; code = j.code } catch { /* no JSON body */ }
  throw new ApiError(msg, r.status, hint, code)
}
const get = async <T>(path: string) => (await send(path)).json() as Promise<T>
async function write<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await send(path, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) })
  const t = await r.text()
  return (t ? JSON.parse(t) : undefined) as T
}

/** Parts that a server may not have (yet): 404 means there is nothing. */
async function maybe<T>(p: Promise<T>, none: T): Promise<T> { try { return await p } catch (x) { if (x instanceof ApiError && (x.status === 404 || x.status === 405)) return none; throw x } }
const items = <T>(r: T[] | { items: T[] }) => (Array.isArray(r) ? r : r.items)

export const http: Api = {
  me: () => get('/me'),
  door: () => get('/login'),
  login: async (name, code) => { await write('POST', '/login', { name, code }); return get('/me') },
  logout: () => write('POST', '/logout'),
  status: () => get('/status'),
  queue: () => get('/queue'),
  queueEvents(on, link) {
    let es: EventSource, again = 0, off = 0, dead = false
    // the browser reconnects by itself after a break; after an error of a proxy it gives up, and then it is done here
    const up = () => { clearTimeout(off); off = 0; link?.(true) }, down = () => { off ||= window.setTimeout(() => link?.(false), 2500) }
    const open = () => {
      const take = (m: MessageEvent) => { up(); const d = JSON.parse(m.data); if (d?.running) on(d) }
      es = new EventSource(`${BASE}/queue/events`); es.onopen = up; es.onmessage = take; es.addEventListener('queue', take)
      es.onerror = () => { down(); if (es.readyState === EventSource.CLOSED && !dead) { get('/me').catch(() => null); again = window.setTimeout(open, 4000) } }
    }
    open()
    return () => { dead = true; clearTimeout(again); clearTimeout(off); es.close() }
  },
  estimate: (iters, runs) => get(`/queue/estimate${q({ iters, runs })}`),
  moveJob: (id, to) => write('POST', `/runs/${e(id)}/move`, { to }),
  pauseQueue: paused => write('POST', '/queue/pause', { paused }),
  sources: (s, kind) => get(`/sources${q({ q: s, kind })}`),
  resolveSource: input => write('POST', '/sources/resolve', { input }),
  lookSource: id => get(`/sources/${e(id)}`),
  prepareSource: id => write('POST', `/sources/${e(id)}/prepare`),
  sourceEvents(id, on, end) {
    const es = new EventSource(`${BASE}/sources/${e(id)}/events`)
    const stop = () => { es.close(); end() }
    const take = (m: MessageEvent) => { const d = JSON.parse(m.data); on(d); if (d.error || d.phase === 'done' || d.phase === 'failed') stop() }
    es.onmessage = take
    es.addEventListener('progress', take); es.addEventListener('phase', take)
    es.onerror = () => { if (es.readyState === EventSource.CLOSED) stop() }
    return () => es.close()
  },
  refreshSources: repo => write('POST', '/sources/refresh', { repo }),
  setup: async () => { try { return await get<Setup>('/setup') } catch (x) { if (x instanceof ApiError && x.status === 404) return null; throw x } },
  saveSetup: s => write('POST', '/setup', s),
  detectFolders: async () => (await write<{ items: Detected[] }>('POST', '/folders/detect')).items,
  listDir: path => get(`/fs/list${q({ path })}`),
  addRepo: (path, label) => write('POST', '/repos', { path, label }),
  removeRepo: id => write('DELETE', `/repos/${e(id)}`),
  addFolder: (path, label) => write('POST', '/folders', { path, label }),
  removeFolder: id => write('DELETE', `/folders/${e(id)}`),
  sourceDiff: (id, against) => get(`/sources/${e(id)}/diff${q({ against })}`),
  sourcePatch: async (id, against) => (await send(`/sources/${e(id)}/diff${q({ against, as: 'patch' })}`)).blob(),
  compareWorld: async (a, b, iter) => (await get<{ items: WorldItem[] }>(`/compare/world${q({ a, b, iter: iter ?? undefined })}`)).items,
  knobs: ref => get(`/knobs${q({ ref })}`),
  patches: ref => get(`/patches${q({ ref })}`),
  literals: (ref, o) => get(`/literals${q({ ref, ...o })}`),
  literalsById: async (ref, ids) => (await get<{ items: Literal[] }>(`/literals?ref=${e(ref)}${ids.slice(0, 60).map(i => `&id=${e(i)}`).join('')}`)).items,
  source: (ref, file, from, to) => get(`/source${q({ ref, file, from, to })}`),
  keys: ref => get(`/keys${q({ ref })}`),
  code: ref => get(`/code${q({ ref })}`),
  codeDiff: (ref, against, tip) => get(`/code/diff${q({ ref, against, since: tip ? 'tip' : undefined })}`),
  explain: (ref, name, kind, args) => get(`/code/explain${q({ ref, name, kind, args: Object.entries(args ?? {}).map(([k, v]) => `${k}=${v}`).join(',') })}`),
  staticData: ref => get(`/static${q({ ref })}`),
  mapUrl: (ref, file) => `${BASE}/map/${file}${q({ ref })}`,
  runs: () => get('/runs'),
  run: id => get(`/runs/${e(id)}`),
  members: async id => (await get<{ runs: Run[] }>(`/ensembles/${e(id)}`)).runs,
  baseline: async () => { try { return (await get<{ baseline: Run | null }>('/baseline')).baseline } catch { return null } },
  gameSims: async () => (await get<{ items: GameSim[] }>('/ingame')).items,
  gameSaves: () => get('/saves'),
  openSave: w => write('POST', '/saves', w),
  uploadSave: async f => (await send(`/saves/upload${q({ name: f.name, time: Math.floor(f.lastModified / 1000) })}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: f })).json(),
  politics: id => get(`/runs/${e(id)}/politics`),
  openSim: sha => write('POST', '/ingame', { sha }),
  historyMetrics: async () => items(await maybe(get<HistoryMetric[] | { items: HistoryMetric[] }>('/history/metrics'), [])),
  historySources: async () => items(await maybe(get<HistorySource[] | { items: HistorySource[] }>('/history/sources'), [])),
  historyPlaces: async ref => items(await maybe(get<{ items: HistoryPlace[] }>(`/history/places${q({ ref })}`), { items: [] })),
  observations: async o => items(await maybe(get<Observation[] | { items: Observation[] }>(`/history/observations${q(o)}`), [])),
  runHistory: (id, o = {}) => get(`/runs/${e(id)}/history${q(o)}`),
  climates: async ref => items(await maybe(get<ClimateScenario[] | { items: ClimateScenario[] }>(`/history/climate${q({ ref })}`), [])),
  tokens: async () => { const r = await maybe(get<Token[] | { items: Token[] } | null>('/tokens'), null); return r && items(r) },
  createToken: t => write('POST', '/tokens', t),
  revokeToken: id => write('DELETE', `/tokens/${e(id)}`),
  setBaseline: id => write('POST', '/baseline', { id }),
  seeds: async () => { try { return (await get<{ presets: SeedPreset[] }>('/seeds')).presets } catch { return [] } },
  createRun: spec => write('POST', '/runs', spec),
  patchRun: (id, p) => write('PATCH', `/runs/${e(id)}`, p),
  deleteRun: id => write('DELETE', `/runs/${e(id)}`),
  cancelRun: id => write('POST', `/runs/${e(id)}/cancel`),
  runEvents(id, on) {
    const es = new EventSource(`${BASE}/runs/${e(id)}/events`)
    es.addEventListener('progress', m => on.progress?.(JSON.parse(m.data) as RunProgress))
    es.addEventListener('state', m => {
      const d = JSON.parse(m.data), s = (typeof d === 'string' ? d : d.state) as RunState
      on.state?.(s)
      if (s === 'done' || s === 'failed' || s === 'cancelled') es.close()
    })
    es.addEventListener('log', m => { let t = m.data; try { const d = JSON.parse(m.data); t = typeof d === 'string' ? d : d.line ?? d.text ?? m.data } catch { /* plain text */ } on.log?.(t) })
    return () => es.close()
  },
  runIndex: id => get(`/runs/${e(id)}/index`),
  series: (id, scope, ids, keys, seeds) => get(`/runs/${e(id)}/series${q({ scope, ids: ids.join(','), keys: keys.join(','), seeds: seeds ? 1 : undefined })}`),
  async table(id, scope, keys, iter, how) {
    const r = await send(`/runs/${e(id)}/table${q({ scope, keys: keys.join(','), iter, agg: how?.agg ?? undefined, seeds: how?.seeds ? 1 : undefined, land: how?.land, names: scope === 'province' ? undefined : 1 })}`)
    return decodeTable(await r.arrayBuffer(), r.headers.get('X-Keys')?.split(',') ?? keys, r.headers.get('X-Seeds')?.split(',').length ?? 1, Number(r.headers.get('X-Names') ?? 0))
  },
  graphs: id => get(`/runs/${e(id)}/graphs`),
  graph: (id, g, band) => get(`/runs/${e(id)}/graphs/${e(g)}${band ? '?band=1' : ''}`),
  checks: id => get(`/runs/${e(id)}/checks`),
  changes: w => write('POST', '/changes', w),
  changesFile: async (w, as) => (await send(`/changes/${as}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(w) })).blob(),
  saves: () => get('/apply'),
  savePreview: w => write('POST', '/apply/preview', w),
  save: token => write('POST', '/apply', { token }),
  undoSave: id => write('POST', '/apply/undo', { id }),
  startState: w => write('POST', '/apply/start', w),
  exportUrl: (id, what, query = {}) => `${BASE}/runs/${e(id)}/export/${what}${q(query)}`,
  createSweep: (base, knob, values) => write('POST', '/sweeps', { base, knob, values }),
  async sweep(id) { const s = await get<SweepRaw>(`/sweeps/${e(id)}`); return { id, knob: s.knob, values: s.values, runs: s.runs } },
}
