import { expect, it } from 'vitest'
import { turns } from '../src/lib/turns'

it('two at a time, in order, and nobody waits for one who has left', async () => {
  const turn = turns(2), log: string[] = [], end: Record<string, () => void> = {}, off = new AbortController()
  const work = (n: string) => () => { log.push(n); return new Promise<string>(ok => { end[n] = () => ok(n) }) }
  const a = turn(work('a')), b = turn(work('b')), c = turn(work('c'), off.signal), d = turn(work('d'))
  expect(log).toEqual(['a', 'b'])
  off.abort(); end.a(); await a; await expect(c).rejects.toBeTruthy(); await Promise.resolve()
  expect(log).toEqual(['a', 'b', 'd']); end.b(); end.d(); expect(await Promise.all([b, d])).toEqual(['b', 'd'])
})
it('a failure frees the place', async () => {
  const turn = turns(1); await expect(turn(() => Promise.reject(new Error('x')))).rejects.toThrow('x'); expect(await turn(() => Promise.resolve(1))).toBe(1)
})
