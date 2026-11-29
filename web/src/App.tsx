import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import { Shell } from './components/Shell'
import { SkeletonRows } from './components/States'
import { ClassPage } from './pages/class/ClassPage'
import { Login } from './pages/Login'
import { MyClasses } from './pages/MyClasses'

// The evaluator page (ER diagram, live activity) loads only when opened.
const HowItWorks = lazy(() => import('./pages/how/HowItWorks').then((m) => ({ default: m.HowItWorks })))
// The public landing page is its own chunk, so the signed-in app does not carry it.
const Landing = lazy(() => import('./pages/landing/Landing'))

export default function App() {
  const { user, ready } = useAuth()
  if (!ready) return <div style={{ padding: 24 }}><SkeletonRows rows={3} /></div>
  if (!user) {
    // Signed out: "/" is the landing page and "/login" the sign-in screen. Every other address also
    // shows sign-in, so a deep link still asks to sign in and opens the page once signed in.
    return (
      <Routes>
        <Route path="/" element={<Suspense fallback={null}><Landing /></Suspense>} />
        <Route path="*" element={<Login />} />
      </Routes>
    )
  }
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<MyClasses />} />
        <Route path="/classes/:id" element={<ClassPage />} />
        <Route path="/classes/:id/:step" element={<ClassPage />} />
        <Route path="/how-it-works" element={<Suspense fallback={<SkeletonRows rows={6} />}><HowItWorks /></Suspense>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Shell>
  )
}
