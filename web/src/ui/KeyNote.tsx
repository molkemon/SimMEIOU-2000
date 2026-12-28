import type { KeyInfo } from '../api/types'
import type { Code } from '../lib/code'
import { client, useKeys } from '../state/data'
import { go } from '../state/router'
import './keynote.css'

/** Opens a key on the page Code: what it means, who writes and who reads it. */
export const openKey = (key: string) => go('code', '', { see: `k:${key}`, tab: null })
/** A key in words, for titles. */
export const said = (k: KeyInfo | undefined) => (k?.label ? `${k.label} (${k.key})${k.unit ? `, ${k.unit}` : ''}${k.description ? `\n${k.description}` : ''}` : '')
/** What a key is, small, where its values are shown. */
export function KeyNote({ info }: { info: KeyInfo | undefined }) {
  if (!info?.label) return null
  return <p className="keynote"><b>{info.label}</b>{info.unit && <small> ({info.unit})</small>} {info.description} <button type="button" className="lnk" onClick={() => openKey(info.key)}>Open in Code</button></p>
}
/** Which function a number belongs to and what it is for. The sentence is there when the code of the version has been read. */
export function FnNote({ source, name, keyName }: { source: string; name: string; keyName?: string | null }) {
  const key = useKeys(source).data?.find(k => k.key === keyName && !/Tmp/.test(k.key)), code = client.getQueryData<Code>(['code', source]), fn = code?.fn.get(name)?.[0]
  return <p className="keynote"><b>{name}</b> {fn?.title || fn?.text}{key?.label && <> The number belongs to “{key.label}”.</>} <button type="button" className="lnk" onClick={() => go('code', '', { cref: source, see: `f:${fn?.kind ?? 'effect'}:${name}`, tab: null })}>Open in Code</button></p>
}
