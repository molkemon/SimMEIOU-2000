import { Star } from 'lucide-react'
import type { KeyInfo } from '../../api/types'
import type { GeoScope } from '../../api/types'
import { type Agg, AGGS, TEXT_FIELDS, type Topic, TOPICS } from '../../lib/keys'
import { SCOPES } from '../../state/data'
import { ui } from '../../state/store'
import { Btn, cx, Sel } from '../../ui/base'
import { Menu, MenuItem, MenuRow } from '../code/ui'

type Shown = { short: string; label: string; expr: string }
const cap = (f: string) => f.replace('_', ' ').replace(/^./, c => c.toUpperCase()), political: Shown[] = TEXT_FIELDS.filter(f => f !== 'name').map(f => ({ expr: f, short: cap(f), label: cap(f) }))
const kept = (v: string) => ui.get().presets.some(p => p.expr === v), /** The value last looked at in a topic: coming back shows it again. */ last = new Map<string, string>()
/** The topics this source has values for. One's own formulas are a topic too. */
function useTopics(keys: Map<string, KeyInfo>): { id: string; name: string; values: Shown[] }[] {
  const own = ui.use(s => s.presets), have = (t: Topic) => t.values.filter(v => v.needs.every(k => keys.has(k)))
  return [...TOPICS.map(t => ({ id: t.id, name: t.name, values: have(t) as Shown[] })), { id: 'political', name: 'Political', values: political }, { id: 'own', name: 'Your formulas', values: own.map(p => ({ ...p, short: p.label })) }].filter(t => t.values.length)
}
const topicOf = (topics: ReturnType<typeof useTopics>, expr: string) => topics.find(t => t.values.some(v => v.expr === expr))

/** The topic of what the map shows. Another one shows the value last seen there, or its first. */
export function Values({ expr, title, keys, onShow }: { expr: string; title: string; keys: Map<string, KeyInfo>; onShow: (v: string) => void }) {
  const topics = useTopics(keys), now = topicOf(topics, expr), name = now?.name ?? (title !== expr || /^\w+$/.test(expr) ? title : 'Own formula')
  if (now) last.set(now.id, expr)
  return (
    <Menu className="mapvalues" width={340} align="start" title="Choose a topic" label={name.length > 36 ? `${name.slice(0, 35)}…` : name}>
      <div className="mapvals">{topics.map(t => <MenuItem key={t.id} on={t === now} onClick={() => { const v = last.get(t.id); onShow(v && t.values.some(x => x.expr === v) ? v : t.values[0].expr) }}>{t.name}</MenuItem>)}</div>
    </Menu>
  )
}
/** The values of the topic. */
export function Quick({ expr, keys, star, onShow }: { expr: string; keys: Map<string, KeyInfo>; /** The formula can be kept as one of one's own. */ star: boolean; onShow: (v: string) => void }) {
  const topics = useTopics(keys), l = topicOf(topics, expr)?.values ?? [], mine = ui.use(s => s.presets).some(p => p.expr === expr)
  const keep = () => { if (kept(expr)) return ui.set(s => ({ presets: s.presets.filter(p => p.expr !== expr) })); const label = prompt('Name of this formula', expr); if (label) ui.set(s => ({ presets: [...s.presets, { label, expr }] })) }
  if (!l.length && !star) return null
  return (
    <div className="chips" role="group" aria-label="Values of this topic">{l.map(p => <button type="button" key={p.expr} className={cx(p.expr === expr && 'on')} aria-pressed={p.expr === expr} title={p.label === p.short ? p.expr : p.label} onClick={() => onShow(p.expr)}>{p.short}</button>)}
      {star && <Btn small kind="ghost" on={mine} icon={<Star size={13} />} title={mine ? 'Remove from your formulas' : 'Keep as one of your formulas'} onClick={keep}>{mine ? 'Remove' : 'Keep it'}</Btn>}</div>
  )
}
/** What one colour stands for: a province, or a group of them and how they are combined. */
export function By({ scope, agg, plain, onScope, onAgg }: { scope: GeoScope; agg: Agg | 'auto'; /** Names have nothing to combine. */ plain: boolean; onScope: (s: GeoScope) => void; onAgg: (a: Agg | 'auto') => void }) {
  const one = SCOPES.find(s => s.id === scope)!.one.toLowerCase(), how = AGGS.find(a => a.id === agg)
  return (
    <Menu label={`By ${one}${how && scope !== 'province' ? `, ${how.label.toLowerCase()}` : ''}`} align="start" width={240} title="What one colour stands for">
      {SCOPES.map(s => <MenuItem key={s.id} on={s.id === scope} stay={!plain && s.id !== 'province'} onClick={() => onScope(s.id)}>{s.one}</MenuItem>)}
      {scope !== 'province' && !plain && <MenuRow label="Provinces as" title={how?.hint ?? 'As the measure wants it: amounts are added up, a price is averaged by people, a fulfilment by the people it is about'}><Sel label="Combine provinces" value={agg} onChange={onAgg} options={[{ id: 'auto', label: 'Automatic' }, ...AGGS.map(a => ({ id: a.id, label: a.label }))]} /></MenuRow>}
    </Menu>
  )
}
