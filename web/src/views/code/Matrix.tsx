import { useMemo, useState } from 'react'
import { type Code, type Field, isWrite, type Key } from '../../lib/code'
import { cx, Sel } from '../../ui/base'
import { to } from './chips'

type Use = 'both' | 'w' | 'r' | 'none'
const useOf = (k: Key): Use => { let w = false, r = k.texts > 0; for (const t of k.touches) if (isWrite(t.op)) w = true; else r = true; return w && r ? 'both' : w ? 'w' : r ? 'r' : 'none' }
const USE: Record<Use, string> = { both: 'written and read', w: 'only written', r: 'only read', none: 'nothing touches it' }
const fill = (p: string, sets: string[], m: string[]) => sets.reduce((s, n, i) => s.replaceAll(`<${n}>`, m[i]), p), cap = (s: string) => s.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase())
/** All keys of one field. One set makes a row, two make a table, more are chosen above it. */
export function Matrix({ field, code, now }: { field: Field; code: Code; now?: Key }) {
  const [more, setMore] = useState<Record<string, string>>({}), { sets } = field
  // several patterns of names in one field count as one more set
  const all = useMemo(() => {
    const pats = [field.key].flat(), l = field.keys.map((k, i) => { const m = field.members[i]; return { k, use: useOf(k), m: pats.length > 1 ? [...m, pats.find(p => fill(p, sets, m) === k.name) ?? k.name] : m } }), names = pats.length > 1 ? [...sets, 'name'] : sets
    return { l, dims: names.map((n, i) => ({ n, i, vals: [...new Set(l.map(x => x.m[i]))] })).filter(d => d.vals.length > 1) }
  }, [field, sets])
  if (all.l.length < 2) return null
  const text = (s: string, m: string) => (s === 'name' ? m : code.sets[s]?.[m] ?? m), cell = (x: (typeof all.l)[number] | undefined, body?: string) => x && <a {...to(x.k)} className={cx('mx', x.use, x.k === now && 'now', body && 'txt')} aria-label={x.k.label || x.k.name} aria-current={x.k === now || undefined}>{body}</a>
  const legend = <p className="mx-key">{(Object.keys(USE) as Use[]).filter(u => all.l.some(x => x.use === u)).map(u => <span key={u}><i className={cx('mx', u)} />{USE[u]}</span>)}</p>
  if (all.dims.length < 2) { const d = all.dims[0]; return <div className="matrix"><div className="mx-row">{all.l.map(x => <span key={x.k.name}>{cell(x, d ? text(d.n, x.m[d.i]) : x.k.name)}</span>)}</div>{legend}</div> }
  // the shorter set goes across; what is left over is chosen
  const [col, row, ...rest] = [...all.dims].sort((a, b) => a.vals.length - b.vals.length).slice(-2).concat([...all.dims].sort((a, b) => a.vals.length - b.vals.length).slice(0, -2)), start = all.l[Math.max(0, now ? field.keys.indexOf(now) : 0)], pick = (d: { n: string; i: number }) => more[d.n] ?? start.m[d.i]
  const find = new Map(all.l.filter(x => rest.every(d => x.m[d.i] === pick(d))).map(x => [`${x.m[row.i]}|${x.m[col.i]}`, x])), rows = row.vals.filter(r => col.vals.some(c => find.has(`${r}|${c}`)))
  return (
    <div className="matrix">
      {rest.length > 0 && <div className="mx-pick">{rest.map(d => <label key={d.n}>{cap(d.n)} <Sel label={cap(d.n)} value={pick(d)} onChange={v => setMore(m => ({ ...m, [d.n]: v }))} options={d.vals.map(v => ({ id: v, label: text(d.n, v) }))} /></label>)}</div>}
      <div className="mx-scroll"><table><thead><tr><th>{cap(row.n)}</th>{col.vals.map(c => <th key={c}><span>{text(col.n, c)}</span></th>)}</tr></thead>
        <tbody>{rows.map(r => <tr key={r}><th>{text(row.n, r)}</th>{col.vals.map(c => <td key={c}>{cell(find.get(`${r}|${c}`))}</td>)}</tr>)}</tbody></table></div>
      {legend}
    </div>
  )
}
