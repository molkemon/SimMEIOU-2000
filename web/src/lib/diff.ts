/** Unified diffs for the screen: lines with their numbers, and in a changed line the parts that differ. */
export interface DiffLine { kind: ' ' | '-' | '+' | '@'; text: string; line?: number; /** the text cut into pieces, every second one differs from the other side */ parts?: string[] }

const words = (l: string) => l.match(/\s+|[{}=]|[^\s{}=]+/g) ?? []

/** Pieces of a and b, alternating same and different, when only words were exchanged. */
export function pieces(a: string, b: string): [string[], string[]] | null {
  const x = words(a), y = words(b)
  if (x.length !== y.length) return null
  const p = [''], q = ['']
  let same = true
  x.forEach((w, i) => { const s = w === y[i]; if (s !== same) { p.push(''); q.push(''); same = s } p[p.length - 1] += w; q[q.length - 1] += y[i] })
  return [p, q]
}

export function parseDiff(diff: string): DiffLine[] {
  const out: DiffLine[] = []
  let n = 0, removed: DiffLine[] = [], head = true
  for (const raw of diff.replace(/\n$/, '').split('\n')) {
    const at = /^@@ -\d+(?:,\d+)? \+(\d+)/.exec(raw)
    if (at) { n = +at[1]; head = false; removed = []; out.push({ kind: '@', text: '' }); continue }
    if (head || raw[0] === '\\') continue
    const kind = raw[0] as ' ' | '-' | '+', l: DiffLine = { kind, text: raw.slice(1).replace(/\r$/, '').replace(/\t/g, '  ') }
    if (kind === '-') { removed.push(l); out.push(l); continue }
    l.line = n++
    if (kind === '+' && removed.length) {                                             // the lines of a block belong together in order
      const old = removed.shift()!, p = pieces(old.text, l.text)
      old.line = l.line
      if (p) [old.parts, l.parts] = p
    } else removed = []
    out.push(l)
  }
  return out
}
