/** The one place that knows where the explanations are. The pages come from wiki/ of this repository: they are built into the app, and mirrored to the wiki on GitHub. */
export const REPO = 'https://github.com/molkemon/SimMEIOU-2000'
/** The wiki page of every view of the app. */
export const PAGE_OF: Record<string, string> = {
  map: 'Reading-the-map', build: 'Changing-numbers', runs: 'Runs-and-the-queue', charts: 'Charts-and-graphs', tables: 'Tables-and-filters', compare: 'Comparing-runs', history: 'Real-history', output: 'Health-checks', code: 'The-code-page',
}
export const wiki = (page = 'Home') => `${REPO}/wiki/${page}`
const PAGES = import.meta.glob<string>('../../../wiki/*.md', { query: '?raw', import: 'default' })
/** Pictures of the pages, by file name. Only loaded when a page shows them. */
export const PICTURES: Record<string, string> = Object.fromEntries(Object.entries(import.meta.glob<string>('../../../wiki/images/*.webp', { query: '?url', import: 'default', eager: true })).map(([k, v]) => [k.split('/').at(-1)!, v]))
/** Names of the pages, for the search. */
export const PAGE_NAMES = Object.keys(PAGES).map(k => k.split('/').at(-1)!.slice(0, -3)).filter(p => p[0] !== '_')
export const loadPage = (page: string): Promise<string> => PAGES[`../../../wiki/${page}.md`]?.() ?? Promise.reject(new Error('no such page'))
