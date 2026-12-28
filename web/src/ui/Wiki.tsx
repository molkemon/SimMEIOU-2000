import { ArrowLeft, ExternalLink } from 'lucide-react'
import { Fragment, type ReactNode, useEffect, useRef, useState } from 'react'
import { type Block, type Inline, markdown } from '../lib/markdown'
import { loadPage, PICTURES, wiki } from '../lib/wiki'
import { store, ui } from '../state/store'
import { Btn, Busy, Empty, Modal } from './base'

/** The page that is open in the reader, and the ones before it. */
export const reader = store({ page: '', /** The heading to begin at. */ at: '', back: [] as string[] })
export const explain = (page: string, at = '') => { reader.set({ page, at, back: [] }); ui.set({ panel: 'wiki' }) }
const turn = (page: string, at = '') => reader.set(s => ({ page, at, back: page === s.page ? s.back : [...s.back, s.page] }))

function Text({ of }: { of: Inline[] }): ReactNode {
  return of.map((x, i) => {
    if (typeof x === 'string') return <Fragment key={i}>{x}</Fragment>
    if (x.t === 'img') { const src = PICTURES[x.src.split('/').at(-1)!]; return src ? <img key={i} src={src} alt={x.alt} loading="lazy" /> : <em key={i}>{x.alt}</em> }
    if (x.t === 'a') {
      const m = x.to.match(/^(?:([\w-]+)\.md)?(?:#(.+))?$/), page = m && (m[1] ?? reader.get().page)
      return page ? <button key={i} type="button" className="lnk" onClick={() => turn(page, m[2])}><Text of={x.of} /></button> : <a key={i} href={/^https?:/.test(x.to) ? x.to : wiki(reader.get().page)} target="_blank" rel="noreferrer"><Text of={x.of} /></a>
    }
    const T = x.t
    return <T key={i}><Text of={x.of} /></T>
  })
}
const H = ['h2', 'h2', 'h3', 'h4'] as const
function Blocks({ of }: { of: Block[] }): ReactNode {
  return of.map((b, i) => {
    if (b.t === 'h') { const T = H[Math.min(b.level, 3)]; return <T key={i} id={b.id}><Text of={b.of} /></T> }
    if (b.t === 'pre') return <pre key={i}>{b.text}</pre>
    if (b.t === 'table') return <table key={i}>{b.head.length > 0 && <thead><tr>{b.head.map((c, k) => <th key={k}><Text of={c} /></th>)}</tr></thead>}<tbody>{b.rows.map((r, k) => <tr key={k}>{r.map((c, n) => <td key={n}><Text of={c} /></td>)}</tr>)}</tbody></table>
    if (b.t === 'ul' || b.t === 'ol') { const T = b.t; return <T key={i}>{b.items.map((x, k) => <li key={k}><Text of={x.of} /><Blocks of={x.sub} /></li>)}</T> }
    return b.t === 'quote' ? <blockquote key={i}><Text of={b.of} /></blockquote> : <p key={i}><Text of={(b as { of: Inline[] }).of} /></p>
  })
}

/** The explanations, inside the app: they are part of it, so they always fit this version and need no internet. */
export function WikiReader() {
  const { page, back, at } = reader.use(), [text, setText] = useState<string | null>(null), [bad, setBad] = useState(false), box = useRef<HTMLDivElement>(null)
  useEffect(() => { let on = true; setBad(false); loadPage(page).then(t => { if (on) { setText(t); box.current?.scrollTo(0, 0) } }, () => { if (on) setBad(true) }); return () => { on = false } }, [page])
  useEffect(() => { if (text != null && at) box.current?.querySelector(`#${CSS.escape(at)}`)?.scrollIntoView({ block: 'start' }) }, [text, at])
  return (
    <Modal label="Explanation" className="drawer reader" onClose={() => ui.set({ panel: 'none' })}>
      <header>{back.length > 0 && <Btn small kind="ghost" icon={<ArrowLeft size={14} />} onClick={() => reader.set(s => ({ page: s.back.at(-1)!, at: '', back: s.back.slice(0, -1) }))}>Back</Btn>}<span className="gapfill" /><Btn small kind="ghost" onClick={() => turn('_Sidebar')}>All pages</Btn><a className="btn small ghost" href={wiki(page[0] === '_' ? 'Home' : page)} target="_blank" rel="noreferrer"><ExternalLink size={13} aria-hidden />On GitHub</a></header>
      <div className="page" ref={box}>{bad ? <Empty title="This page is not part of the app">It may be on GitHub.</Empty> : text == null ? <Busy>Opening the page</Busy> : <Blocks of={markdown(text)} />}</div>
    </Modal>
  )
}
