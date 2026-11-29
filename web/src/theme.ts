import { useCallback, useState } from 'react'

// Light/dark: follow the system unless the person picks one in the profile menu.
export type ThemePref = 'system' | 'light' | 'dark'
const KEY = 'copo.theme'

function read(): ThemePref {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : 'system'
  } catch { return 'system' }
}

export function applyTheme(pref: ThemePref = read()) {
  const root = document.documentElement
  if (pref === 'system') root.removeAttribute('data-theme')
  else root.setAttribute('data-theme', pref)
}

export function useTheme(): [ThemePref, (p: ThemePref) => void] {
  const [pref, setPref] = useState<ThemePref>(read)
  const set = useCallback((p: ThemePref) => {
    setPref(p)
    try {
      if (p === 'system') localStorage.removeItem(KEY)
      else localStorage.setItem(KEY, p)
    } catch { /* storage unavailable: the choice lasts until reload */ }
    applyTheme(p)
  }, [])
  return [pref, set]
}
