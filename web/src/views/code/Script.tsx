import { memo, useMemo } from 'react'
import type { Code } from '../../lib/code'
import { tokens } from '../../lib/told'
import { cx } from '../../ui/base'
import { to } from './chips'

/** A word of the script as a link, when it is a key or a function. $arguments$ are filled in to look it up. */
function Word({ s, code, args }: { s: string; code: Code; args: Record<string, string> }) {
  const n = s.replace(/\$(\w+)\$/g, (m, a) => args[a] ?? m), x = code.key.get(n) ?? code.fn.get(n)?.[0]
  return x ? <a className={code.key.has(n) ? 's-k' : 's-f'} {...to(x)}>{s}</a> : <>{s}</>
}
const Line = memo(function Line({ l, n, code, args }: { l: string; n: number; code: Code; args: Record<string, string> }) {
  return <div data-line={n}><i>{n}</i><span>{tokens(l.replace(/\t/g, '  ').replace(/\r$/, '')).map((t, i) => (t.t === 'text' ? t.s : t.t === 'name' || t.t === 'hole' ? <span key={i} className={`s-${t.t}`}><Word s={t.s} code={code} args={args} /></span> : <span key={i} className={`s-${t.t}`}>{t.s}</span>))}{'\n'}</span></div>
})
/** The original text with line numbers; keys and functions in it are links. */
export function Script({ text, from, code, args, className }: { text: string; from: number; code: Code; args: Record<string, string>; className?: string }) {
  const lines = useMemo(() => text.split('\n'), [text])
  return <pre className={cx('scr', className)}>{lines.map((l, i) => <Line key={i} l={l} n={from + i} code={code} args={args} />)}</pre>
}
