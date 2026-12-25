import { http } from './http'
import type { Api } from './types'

/** ?mock=local|public|setup|login|stale, or VITE_API=mock (npm run mock). Everything else talks to the server. */
export const mockMode = new URLSearchParams(location.search).get('mock') ?? (import.meta.env.VITE_API === 'mock' ? 'local' : null)

export let api: Api = http
export async function initApi(): Promise<void> {
  if (mockMode == null) return
  const { createMock } = await import('./mock')
  api = await createMock(mockMode === '1' || mockMode === '' ? 'local' : mockMode)
}
