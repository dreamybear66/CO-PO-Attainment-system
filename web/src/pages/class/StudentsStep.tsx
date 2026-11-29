import { useState, type KeyboardEvent } from 'react'
import { api, errorText } from '../../api'
import { Dialog } from '../../components/Dialog'
import { Icon } from '../../components/Icon'
import { Segmented, Spinner } from '../../components/motion'
import { Empty, ErrorBox, Pill, SkeletonRows } from '../../components/States'
import { mark, num, one, pct, plural, when } from '../../format'
import { useApi } from '../../hooks'
import type { Catalog, StudentDetail, StudentRow, StudentsView } from '../../types'
import type { StepProps } from './ClassPage'
import { StepHead } from './common'

type Filter = 'all' | 'weak' | 'risk'

export function StudentsStep({ cls, notify }: StepProps) {
  const path = `/api/offerings/${cls.offering_id}/students`
  const view = useApi<StudentsView>(path)
  const catalog = useApi<Catalog>('/api/catalog')
  const [filter, setFilter] = useState<Filter>('all')
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState<StudentRow | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function runWarning() {
    setBusy(true); setError(null)
    try {
      await api(`/api/offerings/${cls.offering_id}/early-warning`, { method: 'POST' })
      view.reload()
      notify('Early warning updated.')
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }

  const v = view.data
  const rows = v?.rows ?? []
  const weak = rows.filter((r) => r.weak_cos.length > 0)
  const risk = rows.filter((r) => r.risk_cos.length > 0)
  const base = filter === 'weak' ? weak : filter === 'risk' ? risk : rows
  const q = query.trim().toLowerCase()
  const shown = base.filter((r) => !q || r.usn.toLowerCase().includes(q) || r.name.toLowerCase().includes(q))
  const ew = v?.early_warning ?? null
  const bestOf = catalog.data?.rules.cie_best_of ?? 2

  return (
    <div className="stack">
      <StepHead title="Step 7 · Students" sub="Final marks of every student, who fell below target in a CO, and who may be at risk. Click a student for details." />

      <section className="panel" aria-labelledby="t-ew">
        <header>
          <div className="hgroup">
            <h2 id="t-ew">Early warning</h2>
            <p className="desc">
              Predicts from the marks so far which students may fall below target in a CO, so you can help them before the SEE.
              It only suggests; it never changes the official results.
            </p>
          </div>
          <button className="btn" onClick={runWarning} disabled={busy}>{busy ? <><Spinner />Running…</> : <><Icon name="refresh" />Run early warning</>}</button>
        </header>
        {ew?.computed_at ? (
          <p className="small">Last run {when(ew.computed_at)}{ew.stage ? `, ${ew.stage}` : ''}: <b>{plural(ew.flagged, 'student')}</b> flagged as at risk.</p>
        ) : <p className="small muted">Not run yet for this class.</p>}
        {error && <div className="error-box" role="alert" style={{ marginTop: 12 }}>{error}</div>}
      </section>

      <section className="panel" aria-labelledby="t-marks">
        <header>
          <div className="hgroup">
            <h2 id="t-marks">Final marks</h2>
            <p className="desc">The lowest CIE (shown crossed out) is not counted; the best {bestOf} count.</p>
          </div>
        </header>
        {view.error && !v ? <ErrorBox message={view.error} onRetry={view.reload} /> : !v ? <SkeletonRows rows={8} /> : rows.length === 0 ? (
          <Empty>No students in this class yet. Add them in Setup.</Empty>
        ) : (
          <>
            <div className="filters">
              <Segmented<Filter> label="Show" value={filter} onChange={setFilter}
                                 options={[{ value: 'all', label: `All · ${rows.length}` }, { value: 'weak', label: `Weak in a CO · ${weak.length}` },
                                           { value: 'risk', label: `At risk · ${risk.length}` }]} />
              <span className="spacer" />
              <input className="input compact" type="search" placeholder="Search USN or name" aria-label="Search students"
                     value={query} onChange={(e) => setQuery(e.target.value)} style={{ maxWidth: 240 }} />
            </div>
            {shown.length === 0 ? (
              <Empty>{q ? `No student matches “${query}”.` : filter === 'weak' ? 'No student is below target in any CO.' : filter === 'risk' ? 'No student is flagged by the early warning.' : 'No students.'}</Empty>
            ) : (
              <div className="table-wrap scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Student</th><th className="n">CIE 1</th><th className="n">CIE 2</th><th className="n">CIE 3</th>
                      <th className="n">EL</th><th className="n">SEE</th><th className="n">Total</th><th>Needs attention</th>
                    </tr>
                  </thead>
                  <tbody>
                    {shown.map((r) => (
                      <tr key={r.usn} className="clickable" tabIndex={0} aria-label={`${r.usn} ${r.name}, open details`}
                          onClick={() => setOpen(r)} onKeyDown={(e: KeyboardEvent) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(r) } }}>
                        <td><span className="id">{r.usn}</span><span className="sub">{r.name}</span></td>
                        {[1, 2, 3].map((n) => {
                          const val = r.cie[String(n)]
                          const dropped = r.dropped_cies.includes(n)
                          return (
                            <td key={n} className={`n num ${dropped ? 'dropped' : ''}`} title={dropped ? 'Not counted (lowest CIE)' : undefined}>
                              {!val ? <span className="dash">—</span> : (
                                <>{dropped ? <s>{mark(val.got)}</s> : mark(val.got)}<span className="sub">of {mark(val.max)}</span></>
                              )}
                            </td>
                          )
                        })}
                        <td className="n num">{num(r.el) === null ? <span className="dash">—</span> : <>{mark(r.el)}<span className="sub">of {mark(r.el_max)}</span></>}</td>
                        <td className="n num">{num(r.see) === null ? <span className="dash">—</span> : <>{mark(r.see)}<span className="sub">of {mark(r.see_max)}</span></>}</td>
                        <td className="n num"><b>{num(r.total) === null ? '—' : one(r.total)}</b><span className="sub">of {mark(r.out_of)}</span></td>
                        <td>
                          <div className="pill-list">
                            {r.weak_cos.map((c) => <Pill key={`w${c}`} kind="neg" title="Below target in this CO">CO{c} below</Pill>)}
                            {r.risk_cos.map((c) => <Pill key={`r${c.co_number}`} kind="warn" title="Early warning">CO{c.co_number} at risk · {pct((num(c.probability) ?? 0) * 100)}</Pill>)}
                            {r.weak_cos.length === 0 && r.risk_cos.length === 0 && <span className="dash">—</span>}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>

      {open && <StudentPanel offeringId={cls.offering_id} row={open} onClose={() => setOpen(null)} />}
    </div>
  )
}

/** Side panel for one student: each CO, the questions that cost most marks, weak earlier COs. */
function StudentPanel({ offeringId, row, onClose }: { offeringId: number; row: StudentRow; onClose: () => void }) {
  const d = useApi<StudentDetail>(`/api/offerings/${offeringId}/students/${encodeURIComponent(row.usn)}`)
  const missed = d.data?.cos.filter((c) => !c.met) ?? []
  const met = d.data?.cos.filter((c) => c.met) ?? []
  return (
    <Dialog variant="drawer" title={row.name} sub={<span className="id">{row.usn}</span>} onClose={onClose}>
      <div className="kpis" style={{ gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gridAutoFlow: 'row' }}>
        <div className="kpi"><div className="kpi-label">Total</div><div className="kpi-value">{num(row.total) === null ? '—' : one(row.total)}<small>of {mark(row.out_of)}</small></div></div>
        <div className="kpi"><div className="kpi-label">COs below target</div><div className="kpi-value">{row.weak_cos.length}</div></div>
      </div>
      {d.error ? <ErrorBox message={d.error} onRetry={d.reload} /> : !d.data ? <SkeletonRows rows={5} /> : (
        <>
          {d.data.risk.length > 0 && (
            <div className="note">
              <b>Early warning:</b>{' '}
              {d.data.risk.map((r, i) => (
                <span key={i}>{i > 0 ? '; ' : ''}{r.co_number ? `CO${r.co_number}` : 'a CO'}{r.probability != null ? ` (${pct((num(r.probability) ?? 0) * 100)} chance of falling below target)` : ''}</span>
              ))}.
              {' '}This is a prediction to act on early, not a result.
            </div>
          )}
          <div>
            <h3 style={{ marginBottom: 8 }}>{missed.length ? 'COs below target' : 'Every CO at target'}</h3>
            {missed.length === 0 && <p className="small muted">This student reached the target score in every course outcome.</p>}
            {missed.map((c) => {
              const lost = [...c.missed_questions].sort((a, b) => ((num(b.max) ?? 0) - (num(b.got) ?? 0)) - ((num(a.max) ?? 0) - (num(a.got) ?? 0)))
              const weakPre = c.weak_prerequisites.filter((p) => p.below)
              return (
                <div className="co-block" key={c.co_number}>
                  <div className="head"><b className="id">CO{c.co_number}</b><Pill kind="neg">{pct(c.pct)} scored</Pill></div>
                  {lost.length > 0 && (
                    <>
                      <p className="small" style={{ marginTop: 8 }}>Questions that lost the most marks:</p>
                      <ul>{lost.slice(0, 5).map((q, i) => <li key={i}>{q.paper} {q.q_no}: {mark(q.got)} of {mark(q.max)}</li>)}</ul>
                    </>
                  )}
                  {weakPre.length > 0 && (
                    <>
                      <p className="small" style={{ marginTop: 8 }}>Also weak earlier in:</p>
                      <ul>{weakPre.map((p) => <li key={`${p.course_code}${p.co_number}`}><span className="id">{p.course_code} CO{p.co_number}</span> · {pct(p.earlier_pct)}</li>)}</ul>
                    </>
                  )}
                </div>
              )
            })}
          </div>
          {met.length > 0 && (
            <div>
              <h3 style={{ marginBottom: 8 }}>COs at target</h3>
              <div className="pill-list">{met.map((c) => <Pill key={c.co_number} kind="pos">CO{c.co_number} · {pct(c.pct)}</Pill>)}</div>
            </div>
          )}
        </>
      )}
    </Dialog>
  )
}
