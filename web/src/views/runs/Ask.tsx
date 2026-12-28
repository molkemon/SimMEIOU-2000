import { Trash2 } from 'lucide-react'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import { Btn, covered } from '../../ui/base'

/** Asks once before something is deleted for good. The buttons sleep for a moment, so that a double click cannot be the answer. */
export function Ask({ children, yes, wait, onYes, onNo }: { children: ReactNode; yes: string; /** What is going on while it is being deleted. */ wait?: string; onYes: () => void; onNo: () => void }) {
  const [ready, setReady] = useState(false), keep = useRef<HTMLButtonElement>(null), no = useRef(onNo)
  no.current = onNo
  useEffect(() => { const t = setTimeout(() => setReady(true), 400); return () => clearTimeout(t) }, [])
  useEffect(() => { if (ready) keep.current?.focus() }, [ready])
  useEffect(() => { const f = (e: KeyboardEvent) => { if (e.key === 'Escape' && !covered()) { e.stopPropagation(); no.current() } }; addEventListener('keydown', f, true); return () => removeEventListener('keydown', f, true) }, [])
  return <div className="surely" role="alertdialog" aria-label="Delete?"><p>{children}</p><span className="row"><Btn small kind="danger" icon={<Trash2 size={14} />} disabled={!ready || !!wait} onClick={onYes}>{wait ?? yes}</Btn><Btn small ref={keep} disabled={!ready || !!wait} onClick={onNo}>Keep</Btn></span></div>
}
