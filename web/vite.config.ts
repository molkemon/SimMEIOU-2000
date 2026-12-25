import { createReadStream, existsSync, readdirSync, readFileSync, realpathSync, statSync } from 'node:fs'
import { join, normalize } from 'node:path'
import react from '@vitejs/plugin-react'
import type { Connect, Plugin } from 'vite'
import { defineConfig } from 'vitest/config'

const realpath = (p: string) => (existsSync(p) ? realpathSync(p) : p)
const MOCK = realpath(join(import.meta.dirname, '.mock'))

/** Serves the git-ignored dev data of the mock adapter at /mock-data (dev and preview only, never part of a build). */
function mockData(): Plugin {
  const handler: Connect.NextHandleFunction = (req, res, next) => {
    if (!req.url?.startsWith('/mock-data/')) return next()
    if (req.url === '/mock-data/status') { res.setHeader('Content-Type', 'application/json'); return res.end(JSON.stringify({ real: existsSync(join(MOCK, 'static.json')) })) }
    const file = normalize(join(MOCK, decodeURIComponent(req.url.slice(11).split('?')[0])))
    if (!file.startsWith(MOCK) || !existsSync(file) || !statSync(file).isFile()) { res.statusCode = 404; return res.end() }
    res.setHeader('Cache-Control', 'no-cache')
    res.setHeader('Content-Type', file.endsWith('.json') ? 'application/json' : file.endsWith('.png') ? 'image/png' : file.endsWith('.webp') ? 'image/webp' : 'application/octet-stream')
    res.setHeader('Content-Length', statSync(file).size)
    createReadStream(file).pipe(res)
  }
  return {
    name: 'mock-data',
    configureServer: s => { s.middlewares.use(handler) },
    configurePreviewServer: s => { s.middlewares.use(handler) },
  }
}

/** licenses.txt of the build: the licence texts of everything that is shipped with it, fonts included. */
function licences(): Plugin {
  const text = () => {
    const root = join(import.meta.dirname, 'node_modules'), seen = new Set<string>(), out: string[] = []
    const add = (name: string) => {
      const dir = join(root, name)
      if (seen.has(name) || !existsSync(join(dir, 'package.json'))) return
      seen.add(name)
      const p = JSON.parse(readFileSync(join(dir, 'package.json'), 'utf8')), file = readdirSync(dir).find(f => /^licen[cs]e/i.test(f))
      out.push(`${'='.repeat(100)}\n${p.name} ${p.version} (${p.license})\n\n${file ? readFileSync(join(dir, file), 'utf8').trim() : `Licence: ${p.license}. ${p.homepage ?? ''}`}\n`)
      Object.keys(p.dependencies ?? {}).forEach(add)
    }
    Object.keys(JSON.parse(readFileSync(join(import.meta.dirname, 'package.json'), 'utf8')).dependencies).sort().forEach(add)
    return `SimMEIOU 2000 is built with the following libraries and fonts.\n\n${out.join('\n')}`
  }
  return {
    name: 'licences', generateBundle() { this.emitFile({ type: 'asset', fileName: 'licenses.txt', source: text() }) },
    configureServer: s => { s.middlewares.use((q, r, next) => { if (q.url !== '/licenses.txt') return next(); r.setHeader('Content-Type', 'text/plain; charset=utf-8'); r.end(text()) }) },
  }
}

const proxy = { '/api': { target: process.env.SIMLAB_SERVER ?? 'http://127.0.0.1:8900', changeOrigin: false } }

export default defineConfig({
  base: './',
  // SIMLAB_TMP: a RAM disk for the caches, so that work on the app does not wear the drive
  cacheDir: process.env.SIMLAB_TMP ? join(process.env.SIMLAB_TMP, 'vite') : undefined,
  plugins: [react(), mockData(), licences()],
  server: { port: 8910, strictPort: true, host: '127.0.0.1', proxy, fs: { allow: ['..'] } },          // wiki/ lies beside web/
  preview: { port: 8910, strictPort: true, host: '127.0.0.1', proxy },
  build: { target: 'es2023', chunkSizeWarningLimit: 900 },
  test: { include: ['test/**/*.test.ts'], environment: 'node' },
})
