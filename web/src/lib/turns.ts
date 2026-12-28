/** Lets only a few at a time do their work, in the order they came. Who has given up meanwhile (signal) is passed over. */
export function turns(most: number) {
  let busy = 0
  const line: (() => void)[] = [], next = () => { while (busy < most && line.length) line.shift()!() }
  return <T>(work: () => Promise<T>, signal?: AbortSignal): Promise<T> => new Promise<T>((ok, no) => {
    line.push(() => {
      if (signal?.aborted) return no(signal.reason)
      busy++
      work().then(ok, no).finally(() => { busy--; next() })
    })
    next()
  })
}
