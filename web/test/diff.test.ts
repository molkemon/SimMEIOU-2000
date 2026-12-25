import { describe, expect, it } from 'vitest'
import { parseDiff, pieces } from '../src/lib/diff'

const DIFF = `diff --git a/x b/x
--- a/x
+++ b/x
@@ -10,4 +10,4 @@
 \tif = {
-\t\tset = { a = 1 b = 2.5 }\r
-\t\tset = { c = 1 }
+\t\tset = { a = 1 b = 3 }\r
+\t\tset = { c = 9 }
 }
@@ -40,2 +40,2 @@
-last = 7
\\ No newline at end of file
+last = 8
\\ No newline at end of file
`
describe('diffs', () => {
  it('numbers the lines and marks what differs in a line', () => {
    const l = parseDiff(DIFF)
    expect(l.map(x => x.kind).join('')).toBe('@ --++ @-+')
    expect(l.filter(x => x.kind === '+').map(x => [x.line, x.parts])).toEqual([[11, ['    set = { a = 1 b = ', '3', ' }']], [12, ['    set = { c = ', '9', ' }']], [40, ['last = ', '8']]])
    expect(l.filter(x => x.kind === '-').map(x => x.parts!.join(''))).toEqual(['    set = { a = 1 b = 2.5 }', '    set = { c = 1 }', 'last = 7'])
  })
  it('gives up when more than words changed', () => {
    expect(pieces('a = 1', 'a = 1 b')).toBeNull()
    expect(parseDiff('')).toEqual([])
    expect(parseDiff(DIFF.replace('c = 9 }', 'c = 9 } # new')).at(4)!.parts).toEqual(['    set = { a = 1 b = ', '3', ' }'])
  })
})
