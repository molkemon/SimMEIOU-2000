import { useQuery } from '@tanstack/react-query'
import { api } from '../api'
import type { Geo } from '../lib/geo'
import { mapReady } from './ready'

const jobs = new Map<string, Promise<Geo>>()
export function loadGeo(url: string): Promise<Geo> {
  let p = jobs.get(url)
  if (!p) {
    p = new Promise<Geo>((ok, no) => {
      const w = new Worker(new URL('./load.worker.ts', import.meta.url), { type: 'module' })
      w.onmessage = m => { w.terminate(); if (m.data.error) no(new Error(m.data.error)); else ok(m.data.geo) }
      w.onerror = e => { w.terminate(); no(new Error(e.message || 'The map could not be read')) }
      w.postMessage({ url: new URL(url, location.href).href })
    })
    p.catch(() => jobs.delete(url)); jobs.set(url, p)
  }
  return p
}
export const useGeo = (ref: string) => useQuery({ queryKey: ['geo', ref], queryFn: async () => { await mapReady(ref); return loadGeo(api.mapUrl(ref, 'provinces.png')) }, enabled: !!ref, staleTime: Infinity, gcTime: Infinity, placeholderData: p => p, structuralSharing: false })
