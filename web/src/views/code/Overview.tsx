import { useMemo } from 'react'
import type { Code } from '../../lib/code'
import { type Index, ms, perYear } from '../../lib/codesearch'
import { cx } from '../../ui/base'
import { open, to } from './chips'
import { FUNCTION, MAKER, only, PLACES, PLAYER, put, type Question } from './state'

const num = (n: number) => n.toLocaleString('en-US')
/** Questions as plain links. A question about time needs the times of this version. */
export const Ask = ({ title, l, costs }: { title: string; l: Question[]; costs: boolean }) => <section><h3>{title}</h3><ul>{l.map(x => <li key={x.label}><button type="button" className="lnk" disabled={x.cost && !costs} title={x.cost && !costs ? `${x.hint}. Nobody has measured this version yet` : x.hint} onClick={() => put(x)}>{x.label}</button></li>)}</ul></section>
/** What the search shows before anybody has searched: the parts of the mod, and good questions. */
export function Overview({ code, ix }: { code: Code; ix: Index }) {
  const l = useMemo(() => {
    const m = new Map(code.systems.map(s => [s.id, { s, keys: 0, own: 0, sure: true }]))
    for (const r of ix.rows) { const y = m.get(r.system.id); if (!y) continue; if (r.t === 'key') y.keys++; else { const v = perYear(r.cost, true) || 0; y.own += v; if (v && r.cost!.how !== 'measured') y.sure = false } }
    return [...m.values()].filter(x => x.keys || x.s.fns.length)
  }, [code, ix]), costs = l.some(x => x.own > 0)
  const go = (e: React.MouseEvent, f: () => void) => { e.stopPropagation(); f() }
  return (
    <div className="cs-over">
      <section className="cs-sys">
        <h2>The mod in {code.systems.length} parts</h2>
        <p className="cs-lead">This page explains what the numbers of MEIOU and Taxes mean, what changes them and how long that takes. A key is a number the script remembers for a province or a country: there are {num(code.keys.length)} keys, and {num(code.fns.length)} functions and texts that work with them.</p>
        <table><thead><tr><th>Part</th><th>What it does</th><th className="n">Keys</th><th className="n" title={`${FUNCTION}. Texts and windows are counted too`}>Functions</th>{costs && <th className="n" title="The work of its own functions in one game year">Time a year</th>}</tr></thead>
          <tbody>{l.map(({ s, keys, own, sure }) => <tr key={s.id} onClick={() => open(s)}>
            <th><a {...to(s)}>{s.name}</a></th><td className="t">{s.text}</td>
            <td className="n">{keys > 0 && <button type="button" title={`List the keys of ${s.name}`} onClick={e => go(e, () => only({ kind: 'key', system: s.id }))}>{num(keys)}</button>}</td>
            <td className="n">{s.fns.length > 0 && <button type="button" title={`List the functions of ${s.name}`} onClick={e => go(e, () => only({ kind: 'fn', system: s.id }))}>{num(s.fns.length)}</button>}</td>
            {costs && <td className="n">{own > 0 && <button type="button" title={`List them by the time they take${sure ? '' : '. Some of it is counted or estimated'}`} onClick={e => go(e, () => only({ kind: 'fn', system: s.id, sort: '-own' }))}>{sure ? '' : '≈ '}{ms(own)}</button>}</td>}
          </tr>)}</tbody></table>
      </section>
      <aside className={cx('cs-ask')}><h2>Good questions</h2><Ask title="About the game" l={PLAYER} costs={costs} /><Ask title="About the script" l={MAKER} costs={costs} /><Ask title="Places to start" l={PLACES} costs={costs} /></aside>
    </div>
  )
}
