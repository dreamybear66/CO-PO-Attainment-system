import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { useAuth } from '../auth'
import { useTheme, type ThemePref } from '../theme'
import { Icon } from './Icon'
import { Segmented, SPRING } from './motion'

export function Mark() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <rect width="24" height="24" rx="6" fill="var(--accent)" />
      <circle cx="7.5" cy="8" r="2.5" fill="var(--accent-ink)" /><circle cx="7.5" cy="16" r="2.5" fill="var(--accent-ink)" />
      <circle cx="16.5" cy="12" r="3" fill="none" stroke="var(--accent-ink)" strokeWidth="2" />
      <path d="M9.8 8.9 13.7 11M9.8 15.1 13.7 13" stroke="var(--accent-ink)" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  )
}

const NAV = [
  { to: '/', label: 'My classes', icon: 'classes' as const, match: (p: string) => p === '/' || p.startsWith('/classes') },
  { to: '/how-it-works', label: 'How the system works', icon: 'system' as const, match: (p: string) => p.startsWith('/how-it-works') },
]

function initials(name: string) {
  const parts = name.replace(/^(dr|prof|mr|ms|mrs)\.?\s+/i, '').split(/\s+/).filter(Boolean)
  return ((parts[0]?.[0] ?? '') + (parts.length > 1 ? parts[parts.length - 1][0] : parts[0]?.[1] ?? '')).toUpperCase()
}

function ProfileMenu() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const [theme, setTheme] = useTheme()
  const ref = useRef<HTMLDivElement>(null)
  const btn = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOpen(false); btn.current?.focus() } }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open])
  if (!user) return null
  const name = user.name || user.username
  return (
    <div className="profile" ref={ref}>
      <button ref={btn} className="profile-btn" aria-expanded={open} aria-label={`Account: ${name}`} onClick={() => setOpen((o) => !o)}>
        <span className="avatar" aria-hidden="true">{initials(name)}</span>
        <span className="name">{name}</span>
        <Icon name="chevronDown" />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div className="menu" initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }}
                      transition={{ duration: 0.16 }}>
            <div className="who">
              <b>{name}</b>
              {(user.designation || user.department) && <span>{[user.designation, user.department].filter(Boolean).join(' · ')}</span>}
              <span className="id">{user.username}</span>
            </div>
            <div className="menu-label">Appearance</div>
            <Segmented<ThemePref> label="Appearance" value={theme} onChange={setTheme}
                                  options={[{ value: 'system', label: 'Auto' }, { value: 'light', label: 'Light' }, { value: 'dark', label: 'Dark' }]} />
            <button className="menu-item" onClick={logout}><Icon name="signOut" />Sign out</button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

export function Shell({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  // close the phone drawer on navigation and on Escape
  useEffect(() => { setOpen(false) }, [loc.key])
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])
  // one entrance per screen; moving between steps of one class does not replay it
  const screen = loc.pathname.split('/').slice(0, 3).join('/')

  return (
    <div className="app">
      <AnimatePresence>
        {open && <motion.div className="scrim" onClick={() => setOpen(false)} aria-hidden="true"
                             initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }} />}
      </AnimatePresence>
      <aside className={`sidebar ${open ? 'open' : ''}`} aria-label="Main">
        <div className="brand">
          <Mark />
          <div><b>CO-PO Attainment</b><span>Dept. of ISE · RVCE</span></div>
        </div>
        <nav aria-label="Pages" style={{ display: 'grid', gap: 2 }}>
          {NAV.map((n) => {
            const on = n.match(loc.pathname)
            return (
              <NavLink key={n.to} to={n.to} className={`nav-item ${on ? 'on' : ''}`} aria-current={on ? 'page' : undefined}>
                {on && <motion.span className="nav-pill" layoutId="nav-pill" transition={SPRING} aria-hidden="true" />}
                <Icon name={n.icon} /><span>{n.label}</span>
              </NavLink>
            )
          })}
        </nav>
        <div className="foot">Course outcomes, marks and results for your classes.</div>
      </aside>
      <header className="topbar">
        <div className="left">
          <button className="btn ghost icon menu-toggle" aria-label="Open menu" aria-expanded={open} onClick={() => setOpen(true)}><Icon name="menu" /></button>
          <span className="phone-brand"><Mark />CO-PO Attainment</span>
        </div>
        <ProfileMenu />
      </header>
      <main className="sheet" id="main">
        <motion.div key={screen} className="page" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}>
          {children}
        </motion.div>
      </main>
    </div>
  )
}
