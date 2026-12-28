import { Copy } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import type { Code, Fn, Key } from '../../../lib/code'
import { type DiffRow, namesIn } from '../../../lib/codecheck'
import { isHelper } from '../../../lib/codegraph'
import { toast } from '../../../state/store'
import { Btn, copy, cx } from '../../../ui/base'
import { FnChip, KeyChip, to } from '../chips'
import '../maps.css'
import '../extras.css'

/** Up and down go through the rows of a list. */
export function steps(one: string) {
  return (e: React.KeyboardEvent<HTMLElement>) => {
    const d = { ArrowDown: 1, ArrowUp: -1 }[e.key], el = document.activeElement
    if (!d || !el || el.matches('input, select, textarea')) return
    const l = [...e.currentTarget.querySelectorAll<HTMLElement>(one)], at = l.findIndex(x => x.contains(el)), next = l[at < 0 ? (d > 0 ? 0 : l.length - 1) : at + d]
    if (!next) return
    e.preventDefault(); const f = next.matches('a, button') ? next : next.querySelector<HTMLElement>('a, button'); f?.focus(); next.scrollIntoView({ block: 'nearest' })
  }
}
export const CopyBtn = ({ text, children = 'Copy as text', title }: { text: () => string; children?: ReactNode; title?: string }) => <Btn small kind="ghost" icon={<Copy size={13} />} title={title ?? 'For a chat, an issue or a pull request (Markdown)'} onClick={() => void copy(text()).then(() => toast('Copied', 'ok'))}>{children}</Btn>

/** The first few, and a button for the others. */
export function Few<T>({ list, n, render, more }: { list: T[]; n: number; render: (x: T, i: number) => ReactNode; more?: (rest: number) => string }) {
  const [all, setAll] = useState(false), shown = all || list.length <= n + 1 ? list : list.slice(0, n), rest = list.length - shown.length
  return <>{shown.map(render)}{rest > 0 && <button type="button" className="cx-more" onClick={() => setAll(true)}>{more ? more(rest) : `${rest.toLocaleString('en-US')} more`}</button>}</>
}
export const Keys = ({ list, n = 3, raw = true }: { list: Key[]; n?: number; raw?: boolean }) => <Few list={list} n={n} render={k => <KeyChip key={k.i} k={k} raw={raw} />} />
export const Fns = ({ list, n = 3 }: { list: Fn[]; n?: number }) => <Few list={list} n={n} render={f => <FnChip key={f.i} f={f} />} />
export const Place = ({ f }: { f: Fn }) => <span className="cx-place"><a {...to(f.file)}>{f.file.path.split('/').pop()}</a>:{f.line}</span>

/** Text of a line in which the names of keys and functions are links. */
function Words({ s, code, names, hit }: { s: string; code: Code; names: boolean; hit?: boolean }) {
  return <>{namesIn(s).map((w, i) => {
    if (!w.name) return w.s
    const k = code.key.get(w.s), f = k ? undefined : code.fn.get(w.s)?.[0]
    return k ? names || isHelper(k) ? <a key={i} className="cx-name" {...to(k)}>{w.s}</a> : <span key={i} className={cx(hit && 'cx-hit')}><KeyChip k={k} /></span> : f ? <a key={i} className="cx-name" {...to(f)}>{w.s}</a> : w.s
  })}</>
}
const SIGN = { ' ': '', '-': '−', '+': '+', '~': '~', '…': '' }, SAYS = { ' ': '', '-': 'before: ', '+': 'now: ', '~': 'other numbers: ', '…': 'lines left out' }
export function Lines({ rows, code, names, script }: { rows: DiffRow[]; code: Code; names: boolean; script?: boolean }) {
  return (
    <div className={cx('cx-lines', script && 'script')}>
      {rows.map((r, i) => r.t === '…' ? <div key={i} className="gap" aria-label="Lines left out">⋯</div> : (
        <div key={i} className={`d-${{ ' ': 'same', '-': 'was', '+': 'now', '~': 'num' }[r.t]}`}>
          <i aria-hidden>{SIGN[r.t]}</i>
          <p style={{ paddingLeft: `${r.depth * 1.3 + 1}em` }}>{SAYS[r.t] && <span className="unseen">{SAYS[r.t]}</span>}{r.pieces.map((p, j) => p.was !== undefined ? <span key={j} className="step"><s>{p.was}</s> <b>{p.s}</b></span> : p.hit && p.s.trim() ? <mark key={j}><Words s={p.s} code={code} names={names} /></mark> : <Words key={j} s={p.s} code={code} names={names} />)}</p>
        </div>
      ))}
    </div>
  )
}
