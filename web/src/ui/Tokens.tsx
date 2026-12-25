import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Copy, KeyRound, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api'
import type { Token } from '../api/types'
import { ago, day } from '../lib/format'
import { fail, toast, ui } from '../state/store'
import { Badge, Btn, Busy, copy, Empty, Modal, Seg, Sel } from './base'

/** Personal keys for scripts and agents. The key itself is shown once and never again. */
export function TokensDialog() {
  const c = useQueryClient(), { data, error } = useQuery({ queryKey: ['tokens'], queryFn: () => api.tokens() }), [name, setName] = useState(''), [scope, setScope] = useState<'read' | 'run'>('read'), [days, setDays] = useState('90'), [fresh, setFresh] = useState<(Token & { token: string }) | null>(null), [sure, setSure] = useState(''), [wait, setWait] = useState(false)
  const close = () => ui.set({ panel: 'none' }), again = () => c.invalidateQueries({ queryKey: ['tokens'] })
  const make = (e: React.FormEvent) => { e.preventDefault(); setWait(true); api.createToken({ name: name.trim(), scopes: scope === 'run' ? ['read', 'run'] : ['read'], expires_days: +days || null }).then(t => { setFresh(t); setName(''); return again() }, fail).finally(() => setWait(false)) }
  return (
    <Modal label="API tokens" className="tokens" onClose={close}>
      <header><h2>API tokens</h2><Btn small onClick={close}>Done</Btn></header>
      <p className="lead">A token lets a script or an agent use SimMEIOU 2000 in your name, with <code>Authorization: Bearer …</code>. It sees what you see and shares your place in the queue. It never has admin rights.</p>
      {fresh && <div className="fresh" role="status"><p><b>{fresh.name}</b>: copy the token now. It is not shown again.</p><div className="row"><code>{fresh.token}</code><Btn small kind="primary" icon={<Copy size={14} />} onClick={() => void copy(fresh.token).then(() => toast('Token copied', 'ok'))}>Copy</Btn><Btn small kind="ghost" onClick={() => setFresh(null)}>I have it</Btn></div></div>}
      {data === null ? <Empty title="Not available">This server does not offer tokens.</Empty> : <>
        <form onSubmit={make}>
          <label className="f">What is it for?<input type="text" required maxLength={60} data-first value={name} placeholder="tuning script" onChange={e => setName(e.target.value)} /></label>
          <div className="f"><span>It may</span><Seg label="Rights" value={scope} onChange={setScope} options={[{ id: 'read', label: 'Read' }, { id: 'run', label: 'Read and run sims' }]} /></div>
          <label className="f">Valid for<Sel label="Valid for" value={days} onChange={setDays} options={[{ id: '7', label: '7 days' }, { id: '30', label: '30 days' }, { id: '90', label: '90 days' }, { id: '365', label: 'One year' }, { id: '0', label: 'Until revoked' }]} /></label>
          <Btn kind="primary" type="submit" icon={<KeyRound size={15} />} disabled={wait || !name.trim()}>Create</Btn>
        </form>
        {error && <p className="note bad">{error.message}</p>}{!data && !error && <Busy>Loading</Busy>}
        <ul className="places">{data?.map(t => <li key={t.id}><KeyRound size={16} /><span><b>{t.name}</b><small>Created {day(t.created)}, {t.last_used ? `last used ${ago(t.last_used)}` : 'never used'}, {t.expires ? `valid until ${day(t.expires)}` : 'valid until revoked'}</small></span><Badge>{t.scopes.includes('run') ? 'Read and run' : 'Read'}</Badge>
          <Btn small kind="danger" icon={<Trash2 size={14} />} onBlur={() => setSure('')} onClick={() => { if (sure !== t.id) return setSure(t.id); api.revokeToken(t.id).then(again, fail) }}>{sure === t.id ? 'Really revoke?' : 'Revoke'}</Btn></li>)}{data?.length === 0 && <li className="hintline">No tokens yet.</li>}</ul>
      </>}
    </Modal>
  )
}
