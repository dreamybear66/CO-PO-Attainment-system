import { useRef, useState, type DragEvent } from 'react'
import { api, errorText } from '../../api'
import { Icon } from '../../components/Icon'
import { Spinner } from '../../components/motion'
import { Banner, ErrorBox, SkeletonRows } from '../../components/States'
import { useApi } from '../../hooks'
import type { ScanResult, Sitting, SittingKey } from '../../types'
import type { StepProps } from './ClassPage'
import { ConfirmDialog, StatusPill, StepHead, UnlockDialog } from './common'
import { Register } from './Register'
import { ScanReview } from './ScanReview'

const STEP_NO: Record<SittingKey, number> = { cie1: 2, cie2: 3, cie3: 4, see: 5 }
const fallbackLabel = (k: SittingKey) => (k === 'see' ? 'SEE' : `CIE ${k.slice(3)}`)

/** One sitting (CIE 1-3 or SEE): upload the scanned PDF, check what was read, save, lock. */
export function SittingStep({ sitting, cls, onChanged, notify }: StepProps & { sitting: SittingKey }) {
  const path = `/api/offerings/${cls.offering_id}/sittings/${sitting}`
  const s = useApi<Sitting>(path)
  const [scan, setScan] = useState<ScanResult | null>(null)
  const [rescan, setRescan] = useState(false)
  const [locking, setLocking] = useState(false)
  const [unlocking, setUnlocking] = useState(false)
  const label = s.data?.label ?? fallbackLabel(sitting)
  const see = sitting === 'see'
  const title = `Step ${STEP_NO[sitting]} · ${see ? 'SEE (semester end exam)' : label}`
  const parts = s.data?.papers.map((p) => p.name).join(' + ')

  if (s.error && !s.data) return <section><StepHead title={title} /><ErrorBox message={s.error} onRetry={s.reload} /></section>
  if (!s.data) return <section><StepHead title={title} /><SkeletonRows rows={6} /></section>
  const data = s.data
  const updated = (next: Sitting, message: string) => { s.setData(next); onChanged(); notify(message) }

  const sub = see
    ? 'Scan the SEE answer sheets, check the marks that were read, save them, then lock SEE.'
    : `${parts ? `${parts}. ` : ''}Each CIE is one scanned paper with a quiz part and a test part. Scan it, check the marks that were read, save them, then lock ${label}.`

  let body
  if (scan) {
    body = (
      <ScanReview scan={scan} label={label} sitting={sitting} offeringId={cls.offering_id} threshold={data.scan_review_confidence}
                  onDiscard={() => setScan(null)}
                  onSaved={(next) => { setScan(null); setRescan(false); updated(next, `${label} marks saved. Check the register, then lock ${label}.`) }} />
    )
  } else if (data.status === 'todo' || rescan) {
    body = (
      <Upload label={label} offeringId={cls.offering_id} sitting={sitting} replacing={rescan}
              onScanned={setScan} onCancel={rescan ? () => setRescan(false) : undefined} />
    )
  } else {
    const locked = data.status === 'locked'
    body = (
      <div className="stack">
        {locked ? (
          <Banner icon="lock" title={`${label} is locked`}
                  action={<button className="btn" onClick={() => setUnlocking(true)}><Icon name="unlock" />Unlock with a reason…</button>}>
            These marks are final and are used for results. To correct a mark, unlock {label} and give a reason.
          </Banner>
        ) : (
          <Banner icon="info" kind="warn" title={`${label} marks are saved but not locked`}
                  action={<>
                    <button className="btn" onClick={() => setRescan(true)}><Icon name="scan" />Scan again</button>
                    <button className="btn primary" onClick={() => setLocking(true)}><Icon name="lock" />Lock {label}</button>
                  </>}>
            Check the register below and correct any mark. Lock {label} when the marks are final.
          </Banner>
        )}
        <Register sitting={data} editable={!locked} offeringId={cls.offering_id}
                  onSaved={(next, n) => updated(next, `${n === 1 ? '1 correction' : `${n} corrections`} saved.`)} />
      </div>
    )
  }

  return (
    <section className="stack" aria-label={label}>
      <StepHead title={title} status={<StatusPill status={data.status} />} sub={sub} />
      {body}
      {locking && (
        <ConfirmDialog title={`Lock ${label}?`} confirm={`Lock ${label}`} onClose={() => setLocking(false)}
                       onConfirm={async () => updated(await api<Sitting>(`${path}/lock`, { method: 'POST' }), `${label} locked.`)}>
          <p>Locked marks are final: they are used to compute the results and the course file.</p>
          <p>If a mark turns out to be wrong later, you can unlock {label} with a reason, correct it, and lock it again.</p>
        </ConfirmDialog>
      )}
      {unlocking && (
        <UnlockDialog what={label} onClose={() => setUnlocking(false)}
                      onUnlock={async (reason) => updated(await api<Sitting>(`${path}/unlock`, { body: { reason } }), `${label} unlocked. Lock it again when the marks are right.`)} />
      )}
    </section>
  )
}

function Upload({ label, offeringId, sitting, replacing, onScanned, onCancel }: {
  label: string; offeringId: number; sitting: SittingKey; replacing: boolean
  onScanned: (r: ScanResult) => void; onCancel?: () => void
}) {
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [over, setOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  async function send(file: File | undefined) {
    if (!file) return
    if (file.type !== 'application/pdf' && !file.name.toLowerCase().endsWith('.pdf')) { setError('Please choose a PDF file.'); return }
    setBusy(file.name); setError(null)
    const form = new FormData()
    form.append('file', file)
    try {
      onScanned(await api<ScanResult>(`/api/offerings/${offeringId}/sittings/${sitting}/scan`, { form }))
    } catch (e) { setError(errorText(e)) } finally {
      setBusy(null)
      if (input.current) input.current.value = ''
    }
  }
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); if (!busy) send(e.dataTransfer.files[0]) }

  return (
    <div className="panel">
      {replacing && (
        <div className="note" style={{ marginBottom: 16 }}>
          Scanning again replaces the saved {label} marks with the new sheets once you save them. Nothing changes until then.
        </div>
      )}
      {busy ? (
        <div className="dropzone" aria-live="polite" style={{ cursor: 'default' }}>
          <Spinner />
          <b>Reading the answer sheets…</b>
          <span className="muted small">{busy}. This can take a minute for a full class. Nothing is saved until you check and confirm.</span>
        </div>
      ) : (
        <label className={`dropzone ${over ? 'over' : ''}`} onDragOver={(e) => { e.preventDefault(); setOver(true) }}
               onDragLeave={() => setOver(false)} onDrop={drop}>
          <Icon name="upload" />
          <b>Upload the scanned PDF for {label}</b>
          <span className="muted">Page 1 the question paper, then one cover page per student</span>
          <span className="btn primary" aria-hidden="true">Choose PDF</span>
          <span className="small muted">or drop the file here</span>
          <input ref={input} type="file" accept="application/pdf,.pdf" onChange={(e) => send(e.target.files?.[0])}
                 aria-label={`Upload the scanned PDF for ${label}`} />
        </label>
      )}
      <div className="howto">
        <div><span className="step-no" aria-hidden="true">1</span><span>Scan the question paper first, then each student's cover page with the marks table.</span></div>
        <div><span className="step-no" aria-hidden="true">2</span><span>The system reads the USNs and marks. Values it is unsure of are highlighted for you to check.</span></div>
        <div><span className="step-no" aria-hidden="true">3</span><span>You confirm every value before anything is saved.</span></div>
      </div>
      {error && <div className="error-box" role="alert" style={{ marginTop: 16 }}>{error}</div>}
      {onCancel && <div className="panel-foot"><span className="spacer" /><button className="btn ghost" onClick={onCancel} disabled={!!busy}>Keep the saved marks</button></div>}
    </div>
  )
}
