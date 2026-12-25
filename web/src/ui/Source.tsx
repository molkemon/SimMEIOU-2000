import { useQuery } from '@tanstack/react-query'
import { Fragment } from 'react'
import { api } from '../api'
import { Busy, cx } from './base'

/** Colours of Paradox script: comments, numbers, the word before "=". */
function paint(l: string) {
  const i = l.indexOf('#'), code = i < 0 ? l : l.slice(0, i), out = [] as React.ReactNode[]
  let at = 0
  for (const m of code.matchAll(/(-?\b\d+(?:\.\d+)?\b)|([\w.$]+)(?=\s*=)|("[^"]*")/g)) {
    if (m.index > at) out.push(code.slice(at, m.index))
    out.push(<span key={m.index} className={m[1] ? 'n' : m[2] ? 'k' : 's'}>{m[0]}</span>); at = m.index + m[0].length
  }
  out.push(code.slice(at))
  return <Fragment>{out}{i >= 0 && <span className="c">{l.slice(i)}</span>}</Fragment>
}
const tabs = (l: string) => l.replace(/\t/g, '  ').replace(/\r$/, '')
/** A few lines of script around a place, the line itself marked. */
export function Snippet({ source, file, line, around = 7, mark, col, text }: { source: string; file: string; line: number; around?: number; mark?: string; /** The number itself, marked in its line. */ col?: number; text?: string }) {
  const { data, error } = useQuery({ queryKey: ['source', source, file, line, around], queryFn: () => api.source(source, file, Math.max(1, line - around), line + around), staleTime: Infinity })
  return (
    <div className="code">
      <p><code>{file}:{line}</code>{mark && <b>{mark}</b>}</p>
      {error ? <p className="note bad">{error.message}</p> : !data ? <Busy>Loading the script</Busy> : <pre>{data.lines.map((l, i) => <div key={i} className={cx(data.from + i === line && 'at')}><i>{data.from + i}</i><span>{data.from + i === line && col && text && l.startsWith(text, col - 1) ? <>{paint(tabs(l.slice(0, col - 1)))}<mark>{text}</mark>{paint(tabs(l.slice(col - 1 + text.length)))}</> : paint(tabs(l))}{'\n'}</span></div>)}</pre>}
    </div>
  )
}
