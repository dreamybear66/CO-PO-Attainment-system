import { useState, type ReactNode } from 'react'
import { errorText } from '../../api'
import { Dialog } from '../../components/Dialog'
import { Icon } from '../../components/Icon'
import { Spinner } from '../../components/motion'
import { Pill } from '../../components/States'
import type { PaperStatus } from '../../types'

export function StepHead({ title, sub, status, actions }: { title: ReactNode; sub?: ReactNode; status?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="step-head">
      <div style={{ minWidth: 0 }}>
        <h2>{title} {status}</h2>
        {sub && <p className="sub">{sub}</p>}
      </div>
      {actions && <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>{actions}</div>}
    </div>
  )
}

export function StatusPill({ status }: { status: PaperStatus }) {
  if (status === 'locked') return <Pill kind="accent"><Icon name="lock" size={12} />Locked</Pill>
  if (status === 'saved') return <Pill kind="warn">Saved, not locked</Pill>
  return <Pill>Not scanned yet</Pill>
}

/** "Are you sure?" with the consequence spelled out; shows the server's refusal in place. */
export function ConfirmDialog({ title, children, confirm, danger, onConfirm, onClose }: {
  title: string; children: ReactNode; confirm: string; danger?: boolean
  onConfirm: () => Promise<void>; onClose: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  async function go() {
    setBusy(true); setError(null)
    try { await onConfirm(); onClose() } catch (e) { setError(errorText(e)); setBusy(false) }
  }
  return (
    <Dialog title={title} onClose={onClose} busy={busy}
            footer={<>
              <button className="btn ghost" onClick={onClose} disabled={busy}>Cancel</button>
              <button className={`btn ${danger ? 'danger solid' : 'primary'}`} onClick={go} disabled={busy} autoFocus>
                {busy ? <><Spinner />Please wait…</> : confirm}
              </button>
            </>}>
      <div style={{ display: 'grid', gap: 10, lineHeight: '20px' }}>{children}</div>
      {error && <div className="error-box" role="alert">{error}</div>}
    </Dialog>
  )
}

/** Unlock needs a reason of 5 or more characters; it is kept with the class's history. */
export function UnlockDialog({ what, onUnlock, onClose }: { what: string; onUnlock: (reason: string) => Promise<void>; onClose: () => void }) {
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const ok = reason.trim().length >= 5
  async function go() {
    if (!ok) return
    setBusy(true); setError(null)
    try { await onUnlock(reason.trim()); onClose() } catch (e) { setError(errorText(e)); setBusy(false) }
  }
  return (
    <Dialog title={`Unlock ${what}`} onClose={onClose} busy={busy}
            footer={<>
              <button className="btn ghost" onClick={onClose} disabled={busy}>Cancel</button>
              <button className="btn primary" onClick={go} disabled={busy || !ok}>{busy ? <><Spinner />Unlocking…</> : `Unlock ${what}`}</button>
            </>}>
      <p>Unlock only to correct a mistake. Once you have fixed the marks, lock {what} again.</p>
      <div className="note" role="note">
        The results computed for this class will be cleared. Compute attainment again after you lock {what} again.
      </div>
      <div className="field">
        <label htmlFor="unlock-reason">Reason for unlocking</label>
        <textarea id="unlock-reason" className="input" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} autoFocus
                  placeholder="e.g. Wrong mark entered for 1RV24IS017 in Q3" aria-describedby="unlock-hint" />
        <span className="hint" id="unlock-hint">At least 5 characters. The reason is kept with the class's records.</span>
      </div>
      {error && <div className="error-box" role="alert">{error}</div>}
    </Dialog>
  )
}

