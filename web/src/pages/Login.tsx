import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth'
import { Spinner } from '../components/motion'
import { Mark } from '../components/Shell'

export function Login() {
  const { login } = useAuth()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try { await login(username.trim(), password) } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }

  return (
    <main className="login">
      <div>
        <Link className="login-back link" to="/">← About the app</Link>
        <form className="login-card" onSubmit={submit} aria-describedby={error ? 'login-error' : undefined}>
          <div className="brand">
            <Mark />
            <div><b>CO-PO Attainment</b><span>Dept. of ISE · RVCE</span></div>
          </div>
          <div>
            <h1>Sign in</h1>
            <p className="lead">Set up your course, scan the answer sheets, and get CO and PO attainment and the course file for each class.</p>
          </div>
          <div className="field">
            <label htmlFor="u">Staff ID</label>
            <input id="u" className="input" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required autoFocus />
          </div>
          <div className="field">
            <label htmlFor="p">Password</label>
            <input id="p" className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </div>
          {error && <div id="login-error" className="error-box" role="alert">{error}</div>}
          <button className="btn primary big" type="submit" disabled={busy}>
            {busy ? <><Spinner />Signing in…</> : 'Sign in'}
          </button>
        </form>
        <p className="login-foot">For faculty of the Department of Information Science and Engineering</p>
      </div>
    </main>
  )
}
