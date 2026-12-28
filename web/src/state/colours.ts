import { useLayoutEffect, useMemo } from 'react'
import type { Verdict } from '../api/types'
import { hex, type RGB } from '../lib/colour'
import { graphStyles, LINES, palette, seriesStyle } from '../lib/palettes'
import { type Choice, cleanChoice, cssOf, tones, USUAL, VISIONS, type Vision } from '../lib/scheme'
import { isDark, store, ui } from './store'

const KEY = 'simmeiou-colours'
/** The colours of this browser. Nothing here goes to the server. */
export const colours = store<Choice>(USUAL, { key: KEY, pick: s => s })
colours.set(cleanChoice(colours.get()))
/** Another tab has changed something: this one follows, and does not write old things over it. */
export function follow(key: string, set: (x: unknown) => void) { if (typeof addEventListener === 'function') addEventListener('storage', e => { if (e.key === key) try { set(JSON.parse(e.newValue ?? 'null')) } catch { /* unreadable: what is here stays */ } }) }
follow(KEY, x => colours.set(cleanChoice(x)))

export const setVision = (vision: Vision) => colours.set({ vision, swap: false, ...VISIONS[vision].set })
/** The palette of differences, for things that are drawn outside of React too. */
export const diffPalette = (dark: boolean, c: Choice = colours.get()) => palette(c.diff, dark, c.swap)
export function useDiffPalette() { const c = colours.use(), dark = isDark(); return diffPalette(dark, c) }
export function useTones() { const c = colours.use(), dark = isDark(); return tones(c, dark) }
/** Colours of the verdicts of history on the map. The same as --h-... in styles.css. */
export function useVerdictRgb(): Record<Verdict, RGB> { const x = useTones(), dark = isDark(); return useMemo(() => ({ inside: hex(x.inside), near: hex(x.near), low: hex(x.low), high: hex(x.high), not_comparable: dark ? [118, 130, 135] : [150, 162, 166] }), [x, dark]) }
/** Colours and patterns of lines, for this theme and the chosen set. */
export function useLines() {
  const id = colours.use(s => s.lines), dark = isDark()
  return useMemo(() => { const { set } = LINES[id]; return { style: (i: number, b = false) => seriesStyle(i, dark, b, set), color: (i: number) => seriesStyle(i, dark, false, set).color, graph: (s: Parameters<typeof graphStyles>[0], b = false) => graphStyles(s, dark, b, set) } }, [id, dark])
}
/** Puts the choice into the variables of the stylesheet. */
export function useApply() {
  const c = colours.use(), dark = ui.use(s => s.theme) === 'dark'
  useLayoutEffect(() => {
    const css = cssOf(c, dark), e = document.documentElement.style
    for (const k in css) e.setProperty(k, css[k])
    return () => { for (const k in css) e.removeProperty(k) }
  }, [c, dark])
}
