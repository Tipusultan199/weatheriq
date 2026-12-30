import { createContext, useContext, useLayoutEffect, useMemo, useState, type ReactNode } from 'react'

/** One palette for pages and charts. Series colors were checked for color-blind separation and contrast in both modes. */
const light = {
  page: '#ffffff',
  card: '#ffffff',
  soft: '#f4f7f9',
  line: '#e1e7ed',
  grid: '#e9edf2',
  axis: '#b8c2cd',
  ink: '#10213a',
  ink2: '#4c5b72',
  ink3: '#647289',
  brand: '#00726d',
  brandSoft: '#e2f3f1',
  onBrand: '#ffffff',
  navy: '#0b1f3a',
  navy2: '#17365f',
  onNavy: '#ffffff',
  onNavy2: '#a9bad0',
  s1: '#00a19b',
  s2: '#27559c',
  s3: '#e0891b',
  s4: '#8c5cc0',
  s5: '#cf4d5e',
  muted: '#b3becb',
  good: '#0b6b1b',
  goodSoft: '#e4f4e7',
  bad: '#b0242d',
  badSoft: '#fbe8e9',
  warn: '#855300',
  warnSoft: '#fdf1d7',
}
const dark: typeof light = {
  page: '#0a1322',
  card: '#101c2e',
  soft: '#16243a',
  line: '#24344d',
  grid: '#1f2d43',
  axis: '#4a5b75',
  ink: '#e9eff7',
  ink2: '#adbacd',
  ink3: '#8c9bb1',
  brand: '#3cc0b8',
  brandSoft: '#12373e',
  onBrand: '#06201f',
  navy: '#081020',
  navy2: '#17294a',
  onNavy: '#ffffff',
  onNavy2: '#9fb0c8',
  s1: '#14a79d',
  s2: '#4b83d6',
  s3: '#cf8322',
  s4: '#9d74d3',
  s5: '#db6070',
  muted: '#51627c',
  good: '#5fca70',
  goodSoft: '#12332a',
  bad: '#f0888e',
  badSoft: '#3b1e2a',
  warn: '#e9b44c',
  warnSoft: '#38301c',
}
const ramps = {
  light: {
    seq: ['#e0f2f0', '#9ad5d1', '#46aca6', '#0b827d', '#034744'],
    div: ['#b0601a', '#e8bd92', '#eceff2', '#8fd0cc', '#0b7a75'],
  },
  dark: {
    seq: ['#18323d', '#1d5a5c', '#229a95', '#74d5cf', '#cdf5f2'],
    div: ['#e59c50', '#87592c', '#33425a', '#217a78', '#62d2cb'],
  },
}
export type Tokens = typeof light & { seq: string[]; div: string[]; series: string[]; dark: boolean }

const Context = createContext<{ tokens: Tokens; toggle: () => void }>(null!)

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<'light' | 'dark'>(() =>
    localStorage.getItem('theme') === 'dark' ? 'dark' : 'light',
  )
  const tokens = useMemo<Tokens>(() => {
    const c = mode === 'dark' ? dark : light
    return { ...c, ...ramps[mode], series: [c.s1, c.s2, c.s3, c.s4, c.s5], dark: mode === 'dark' }
  }, [mode])
  useLayoutEffect(() => {
    const root = document.documentElement
    for (const [k, v] of Object.entries(tokens)) if (typeof v === 'string') root.style.setProperty(`--${k}`, v)
    root.style.colorScheme = mode
    root.dataset.theme = mode
    localStorage.setItem('theme', mode)
  }, [tokens, mode])
  const value = useMemo(() => ({ tokens, toggle: () => setMode((m) => (m === 'dark' ? 'light' : 'dark')) }), [tokens])
  return <Context.Provider value={value}>{children}</Context.Provider>
}
export const useTheme = () => useContext(Context)
