/** The small part of Markdown that the pages of wiki/ use, as a tree. No HTML: what looks like a tag stays text. */
export type Inline = string | { t: 'b' | 'i' | 'code'; of: Inline[] } | { t: 'a'; to: string; of: Inline[] } | { t: 'img'; src: string; alt: string }
export type Block = { t: 'h'; level: number; of: Inline[]; id: string } | { t: 'p' | 'quote'; of: Inline[] } | { t: 'pre'; text: string } | { t: 'ul' | 'ol'; items: { of: Inline[]; sub: Block[] }[] } | { t: 'table'; head: Inline[][]; rows: Inline[][][] }

const TOKEN = /`([^`]+)`|!\[([^\]]*)\]\(([^)\s]+)\)|\[((?:[^\][]|\[[^\]]*\])+)\]\(([^)\s]+)\)|\*\*([^*]+(?:\*(?!\*)[^*]+)*)\*\*|\*([^*\s](?:[^*]*[^*\s])?)\*/
export function inline(s: string): Inline[] {
  const out: Inline[] = []
  for (let m = TOKEN.exec(s); m; m = TOKEN.exec(s)) {
    if (m.index) out.push(s.slice(0, m.index))
    out.push(m[1] != null ? { t: 'code', of: [m[1]] } : m[3] != null ? { t: 'img', alt: m[2], src: m[3] } : m[5] != null ? { t: 'a', to: m[5], of: inline(m[4]) } : m[6] != null ? { t: 'b', of: inline(m[6]) } : { t: 'i', of: inline(m[7]) })
    s = s.slice(m.index + m[0].length)
  }
  if (s) out.push(s)
  return out
}
const ITEM = /^(\s*)([-*]|\d+\.)\s+(.*)$/, cells = (l: string) => l.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => inline(c.trim().replace(/\\\|/g, '|')))
export function markdown(text: string): Block[] {
  const l = text.replace(/\r/g, '').split('\n'), out: Block[] = []
  let i = 0
  const para = () => { const p: string[] = []; while (i < l.length && l[i].trim() && !/^(#{1,6} |```|\||> )/.test(l[i]) && !(p.length && ITEM.test(l[i]))) p.push(l[i++].trim()); return p.join(' ') }
  while (i < l.length) {
    const s = l[i], h = s.match(/^(#{1,6}) (.*)$/), item = s.match(ITEM)
    if (!s.trim()) i++
    else if (h) { out.push({ t: 'h', level: h[1].length, of: inline(h[2]), id: h[2].toLowerCase().replace(/[^\w\s-]/g, '').trim().replace(/\s+/g, '-') }); i++ }
    else if (/^\s*```/.test(s)) { const t: string[] = [], pad = s.length - s.trimStart().length; i++; while (i < l.length && !/^\s*```/.test(l[i])) t.push(l[i++].slice(pad)); i++; out.push({ t: 'pre', text: t.join('\n') }) }
    else if (s.startsWith('|')) { const r: string[] = []; while (l[i]?.startsWith('|')) r.push(l[i++]); out.push({ t: 'table', head: cells(r[0]).some(c => c.length && c[0] !== '') ? cells(r[0]) : [], rows: r.slice(2).map(cells) }) }
    else if (s.startsWith('> ')) { const q: string[] = []; while (l[i]?.startsWith('>')) q.push(l[i++].replace(/^>\s?/, '')); out.push({ t: 'quote', of: inline(q.join(' ')) }) }
    else if (item) {
      const items: { of: Inline[]; sub: Block[] }[] = [], ind = item[1].length
      while (i < l.length) {
        const m = l[i].match(ITEM)
        if (m && m[1].length === ind) {
          const first = [m[3]], inner: string[] = []; i++
          // what is indented belongs to this point: the rest of its text, then lists and code of its own
          while (i < l.length && (!l[i].trim() ? !!l[i + 1]?.match(/^\s+\S/) && l[i + 1].length - l[i + 1].trimStart().length > ind : l[i].length - l[i].trimStart().length > ind)) { if (!inner.length && !ITEM.test(l[i]) && !/^\s*```/.test(l[i]) && l[i].trim()) first.push(l[i].trim()); else inner.push(l[i].slice(ind + 2)); i++ }
          items.push({ of: inline(first.join(' ')), sub: markdown(inner.join('\n')) })
        } else if (!l[i].trim() && l[i + 1]?.match(ITEM)?.[1].length === ind) i++
        else break
      }
      out.push({ t: /\d/.test(item[2]) ? 'ol' : 'ul', items })
    } else { const p = para(); if (p) out.push({ t: 'p', of: inline(p) }); else i++ }
  }
  return out
}
