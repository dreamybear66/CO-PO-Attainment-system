import { useEffect, useState } from 'react'
import { api, errorText } from '../../api'
import { Icon } from '../../components/Icon'
import { Spinner } from '../../components/motion'
import { Banner, Empty, ErrorBox, Pill, SkeletonRows } from '../../components/States'
import { mark, num, plural } from '../../format'
import { useApi } from '../../hooks'
import type { El } from '../../types'
import type { StepProps } from './ClassPage'
import { ConfirmDialog, UnlockDialog } from './common'

type RowDraft = { text: string; absent: boolean }
const draftOf = (d: El) => ({
  max: d.el_max === null ? '' : mark(d.el_max),
  rows: Object.fromEntries(d.rows.map((r) => [r.usn, { text: r.marks === null ? '' : mark(r.marks), absent: r.absent }])) as Record<string, RowDraft>,
})

/** Experiential learning: one mark per student, typed in, out of the class's EL maximum. */
export function ElPanel({ cls, onChanged, notify }: StepProps) {
  const path = `/api/offerings/${cls.offering_id}/el`
  const el = useApi<El>(path)
  const [max, setMax] = useState('')
  const [rows, setRows] = useState<Record<string, RowDraft>>({})
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [locking, setLocking] = useState(false)
  const [unlocking, setUnlocking] = useState(false)

  const reset = (d: El) => { const x = draftOf(d); setMax(x.max); setRows(x.rows) }
  useEffect(() => { if (el.data) { const x = draftOf(el.data); setMax(x.max); setRows(x.rows) } }, [el.data])

  if (el.error && !el.data) return <section className="panel"><h2>Experiential learning (EL)</h2><ErrorBox message={el.error} onRetry={el.reload} /></section>
  if (!el.data) return <section className="panel"><SkeletonRows rows={5} /></section>
  const d = el.data
  const locked = d.locked
  const maxN = num(max)
  const maxBad = maxN === null || maxN <= 0 || maxN > 100
  const problem = (usn: string) => {
    const r = rows[usn]
    if (!r || r.absent || r.text.trim() === '') return null
    const v = Number(r.text)
    if (!Number.isFinite(v) || v < 0) return 'Not a mark'
    if (maxN !== null && v > maxN) return `At most ${mark(maxN)}`
    return null
  }
  const anyBad = maxBad || d.rows.some((r) => problem(r.usn))
  const dirty = mark(d.el_max) !== (maxN === null ? '—' : mark(maxN)) ||
    d.rows.some((r) => { const x = rows[r.usn]; return x && (x.absent !== r.absent || x.text.trim() !== (r.marks === null ? '' : mark(r.marks))) })
  const filled = d.rows.filter((r) => rows[r.usn]?.absent || (rows[r.usn]?.text.trim() ?? '') !== '').length
  const q = query.trim().toLowerCase()
  const shown = d.rows.filter((r) => !q || r.usn.toLowerCase().includes(q) || r.name.toLowerCase().includes(q))
  const done = (next: El, message: string) => { el.setData(next); onChanged(); notify(message) }

  async function save() {
    setBusy(true); setError(null)
    try {
      const body = {
        el_max: String(maxN),
        rows: d.rows.map((r) => {
          const x = rows[r.usn] ?? { text: '', absent: false }
          return { usn: r.usn, absent: x.absent, marks: x.absent || x.text.trim() === '' ? null : x.text.trim() }
        }),
      }
      done(await api<El>(path, { method: 'PUT', body }), 'EL marks saved.')
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }

  return (
    <section className="panel" aria-labelledby="t-el">
      <header>
        <div className="hgroup">
          <h2 id="t-el">Experiential learning (EL) {locked ? <Pill kind="accent"><Icon name="lock" size={12} />Locked</Pill> : d.rows.some((r) => r.marks !== null || r.absent) ? <Pill kind="warn">Saved, not locked</Pill> : <Pill>Not entered yet</Pill>}</h2>
          <p className="desc">One mark per student for the EL activity. Type them in, save, then lock EL.</p>
        </div>
        <span className="meta">{filled} of {plural(d.rows.length, 'student')} entered</span>
      </header>

      {locked && (
        <div style={{ marginBottom: 16 }}>
          <Banner icon="lock" title="EL is locked"
                  action={<button className="btn" onClick={() => setUnlocking(true)}><Icon name="unlock" />Unlock with a reason…</button>}>
            These marks are final. To correct one, unlock EL and give a reason.
          </Banner>
        </div>
      )}

      <div className="filters">
        <div className="field" style={{ gridAutoFlow: 'column', alignItems: 'center', gap: 8 }}>
          <label htmlFor="el-max">EL maximum</label>
          <input id="el-max" className={`cell-input ${maxBad ? 'bad' : ''}`} value={max} disabled={locked} inputMode="decimal"
                 onChange={(e) => setMax(e.target.value)} aria-invalid={maxBad} />
        </div>
        {maxBad && !locked && <span className="small below">From 1 to 100</span>}
        <span className="spacer" />
        <input className="input compact" type="search" placeholder="Search USN or name" aria-label="Search EL marks"
               value={query} onChange={(e) => setQuery(e.target.value)} style={{ maxWidth: 240 }} />
      </div>

      {d.rows.length === 0 ? <Empty>Add students in Setup first.</Empty> : shown.length === 0 ? <Empty>No student matches “{query}”.</Empty> : (
        <div className="table-wrap scroll">
          <table>
            <thead><tr><th>USN</th><th>Name</th><th className="n">Mark<span className="sub">of {maxN === null ? '?' : mark(maxN)}</span></th><th className="c">Absent</th></tr></thead>
            <tbody>
              {shown.map((r) => {
                const x = rows[r.usn] ?? { text: '', absent: false }
                const p = problem(r.usn)
                return (
                  <tr key={r.usn} className={x.absent ? 'absent' : undefined}>
                    <td><span className="id">{r.usn}</span></td>
                    <td>{r.name}</td>
                    <td className="n">
                      {locked ? <span className="num">{x.absent ? 'AB' : x.text || '—'}</span> : (
                        <input className={`cell-input ${p ? 'bad' : ''}`} inputMode="decimal" value={x.absent ? '' : x.text} disabled={x.absent}
                               placeholder={x.absent ? 'AB' : ''} title={p ?? undefined} aria-label={`EL mark of ${r.usn}`} aria-invalid={!!p}
                               onChange={(e) => setRows((all) => ({ ...all, [r.usn]: { ...x, text: e.target.value } }))} />
                      )}
                    </td>
                    <td className="c">
                      <input type="checkbox" checked={x.absent} disabled={locked} aria-label={`${r.usn} absent for EL`}
                             onChange={(e) => setRows((all) => ({ ...all, [r.usn]: { ...x, absent: e.target.checked } }))} />
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {!locked && (
        <div className="panel-foot">
          {error && <div className="error-box" role="alert" style={{ width: '100%' }}>{error}</div>}
          {anyBad && <span className="small below">Fix the boxes outlined in red first.</span>}
          <span className="spacer" />
          {dirty ? <>
            <button className="btn ghost" onClick={() => reset(d)} disabled={busy}>Undo changes</button>
            <button className="btn primary" onClick={save} disabled={busy || anyBad}>{busy ? <><Spinner />Saving…</> : 'Save EL marks'}</button>
          </> : (
            <button className="btn primary" onClick={() => setLocking(true)} disabled={d.rows.length === 0 || filled < d.rows.length}
                    title={filled < d.rows.length ? 'Enter a mark (or absent) for every student first' : undefined}>
              <Icon name="lock" />Lock EL
            </button>
          )}
        </div>
      )}
      {!locked && !dirty && filled < d.rows.length && d.rows.length > 0 && (
        <p className="small muted" style={{ marginTop: 8, textAlign: 'right' }}>Enter a mark or tick absent for every student to lock EL.</p>
      )}

      {locking && (
        <ConfirmDialog title="Lock EL?" confirm="Lock EL" onClose={() => setLocking(false)}
                       onConfirm={async () => done(await api<El>(`${path}/lock`, { method: 'POST' }), 'EL locked.')}>
          <p>Locked EL marks are final and are used for results and the course file.</p>
          <p>To correct a mark later, unlock EL with a reason, fix it and lock it again.</p>
        </ConfirmDialog>
      )}
      {unlocking && (
        <UnlockDialog what="EL" onClose={() => setUnlocking(false)}
                      onUnlock={async (reason) => done(await api<El>(`${path}/unlock`, { body: { reason } }), 'EL unlocked.')} />
      )}
    </section>
  )
}
