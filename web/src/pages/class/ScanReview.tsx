import { useEffect, useMemo, useRef, useState } from 'react'
import { api, errorText } from '../../api'
import { Spinner } from '../../components/motion'
import { ErrorBox, Pill, SkeletonRows } from '../../components/States'
import { BLOOM, mark, num, plural } from '../../format'
import { useApi } from '../../hooks'
import type { Num, ScanResult, Setup, Sitting, SittingKey } from '../../types'

const PART_NAME: Record<string, string> = { QUIZ: 'Quiz', TEST: 'Test', SEE: 'SEE' }
const partName = (t: string) => PART_NAME[t.toUpperCase()] ?? t

type Q = { q_no: string; max: string; co_number: number | null; bloom_level: number | null; confidence: Num }
type Cell = { text: string; conf: number }
type Sheet = { page: number; usn: string; usnConf: number; absent: boolean; skip: boolean; marks: Record<string, Cell> }

/** The teacher checks what the scan suggested: the question paper, then every student's marks.
 *  Low-confidence values are highlighted. Nothing is saved until "Save marks". */
export function ScanReview({ scan, label, sitting, offeringId, threshold, onSaved, onDiscard }: {
  scan: ScanResult; label: string; sitting: SittingKey; offeringId: number; threshold: Num
  onSaved: (s: Sitting) => void; onDiscard: () => void
}) {
  const setup = useApi<Setup>(`/api/offerings/${offeringId}/setup`)
  const t = num(threshold) ?? 0.9
  const conf = (v: Num) => num(v) ?? 1
  const [parts, setParts] = useState(() => scan.paper.parts.map((p) => ({
    type: p.type,
    questions: p.questions.map<Q>((q) => ({ q_no: q.q_no, max: q.max_marks === null ? '' : mark(q.max_marks), co_number: q.co_number, bloom_level: q.bloom_level, confidence: q.confidence })),
  })))
  const [sheets, setSheets] = useState<Sheet[]>(() => scan.sheets.map((s) => ({
    page: s.page, usn: (s.usn ?? '').toUpperCase(), usnConf: conf(s.usn_confidence), absent: s.absent, skip: false,
    marks: Object.fromEntries(Object.entries(s.marks).map(([q, m]) => [q, { text: m.value === null ? '' : mark(m.value), conf: conf(m.confidence) }])),
  })))
  const [onlyCheck, setOnlyCheck] = useState(false)
  const [markMissing, setMarkMissing] = useState(true)
  const [checked, setChecked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const top = useRef<HTMLElement>(null)
  useEffect(() => { top.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [])

  const cos = setup.data?.cos ?? []
  const coNumbers = new Set(cos.map((c) => c.co_number))
  const roster = useMemo(() => setup.data?.students ?? [], [setup.data])
  const inClass = useMemo(() => new Set(roster.map((s) => s.usn)), [roster])
  const nameOf = useMemo(() => new Map(roster.map((s) => [s.usn, s.name])), [roster])
  const columns = parts.flatMap((p, pi) => p.questions.map((q, qi) => ({ ...q, pi, qi, part: p.type })))
  const maxOf = new Map(columns.map((c) => [c.q_no, num(c.max)]))

  // ---- what needs fixing before saving
  const qProblem = (q: Q) => {
    const m = num(q.max)
    if (m === null || m <= 0 || m > 100) return 'Max marks must be between 1 and 100'
    if (q.co_number === null || (cos.length > 0 && !coNumbers.has(q.co_number))) return 'Choose the CO this question tests'
    if (!q.bloom_level) return 'Choose a Bloom level'
    return null
  }
  const counts = new Map<string, number>()
  sheets.forEach((s) => { if (!s.skip && s.usn) counts.set(s.usn, (counts.get(s.usn) ?? 0) + 1) })
  const usnProblem = (s: Sheet) => {
    if (s.skip) return null
    if (!s.usn) return 'Choose the USN'
    if (roster.length && !inClass.has(s.usn)) return 'Not in this class'
    if ((counts.get(s.usn) ?? 0) > 1) return 'On more than one sheet'
    return null
  }
  const markProblem = (s: Sheet, q: string) => {
    if (s.skip || s.absent) return null
    const text = s.marks[q]?.text.trim() ?? ''
    if (text === '') return null
    const v = Number(text)
    const max = maxOf.get(q)
    if (!Number.isFinite(v) || v < 0) return 'Not a mark'
    if (max !== null && max !== undefined && v > max) return `More than ${mark(max)}`
    return null
  }
  const blocking: string[] = []
  columns.forEach((c) => { const p = qProblem(c); if (p) blocking.push(`${partName(c.part)} ${c.q_no}: ${p}`) })
  sheets.forEach((s) => {
    const u = usnProblem(s)
    if (u) blocking.push(`Page ${s.page}: ${u === 'Choose the USN' ? 'choose the USN (or skip the page)' : `${s.usn} is ${u.toLowerCase()}`}`)
    columns.forEach((c) => { const m = markProblem(s, c.q_no); if (m) blocking.push(`Page ${s.page} ${c.q_no}: ${m.toLowerCase()}`) })
  })

  // ---- low confidence: what the teacher should look at
  const lowQ = (q: Q) => conf(q.confidence) < t
  const lowUsn = (s: Sheet) => s.usnConf < t || !!usnProblem(s)
  const lowCell = (s: Sheet, q: string) => !s.absent && ((s.marks[q]?.conf ?? 1) < t || !!markProblem(s, q))
  const needsCheck = (s: Sheet) => !s.skip && (lowUsn(s) || columns.some((c) => lowCell(s, c.q_no)))
  const toCheck = sheets.filter(needsCheck).length + parts.flatMap((p) => p.questions).filter(lowQ).length
  const lowValues = sheets.reduce((n, s) => n + (s.skip ? 0 : (s.usnConf < t ? 1 : 0) + columns.filter((c) => !s.absent && (s.marks[c.q_no]?.conf ?? 1) < t).length), 0)
  const shown = onlyCheck ? sheets.filter(needsCheck) : sheets
  const scanned = new Set(sheets.filter((s) => !s.skip && s.usn).map((s) => s.usn))
  const missing = roster.filter((s) => !scanned.has(s.usn))

  const setQ = (pi: number, qi: number, p: Partial<Q>) =>
    setParts((all) => all.map((x, i) => i !== pi ? x : { ...x, questions: x.questions.map((q, j) => (j === qi ? { ...q, ...p } : q)) }))
  const setSheet = (page: number, p: Partial<Sheet>) => setSheets((all) => all.map((s) => (s.page === page ? { ...s, ...p } : s)))
  const setCell = (page: number, q: string, text: string) =>
    setSheets((all) => all.map((s) => s.page !== page ? s : { ...s, marks: { ...s.marks, [q]: { text, conf: 1 } } }))
  const total = (s: Sheet) => columns.reduce((n, c) => n + (Number(s.marks[c.q_no]?.text) || 0), 0)

  async function save() {
    setBusy(true); setError(null)
    const body = {
      paper: {
        parts: parts.map((p) => ({
          type: p.type,
          questions: p.questions.map((q) => ({ q_no: q.q_no, max_marks: String(num(q.max)), co_number: q.co_number, bloom_level: q.bloom_level, confidence: q.confidence })),
        })),
      },
      sheets: [
        ...sheets.filter((s) => !s.skip).map((s) => ({
          usn: s.usn, absent: s.absent,
          marks: s.absent ? {} : Object.fromEntries(Object.entries(s.marks).filter(([, c]) => c.text.trim() !== '').map(([q, c]) => [q, c.text.trim()])),
        })),
        ...(markMissing ? missing.map((m) => ({ usn: m.usn, absent: true, marks: {} })) : []),
      ],
    }
    try {
      onSaved(await api<Sitting>(`/api/offerings/${offeringId}/sittings/${sitting}/save`, { body }))
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }

  if (setup.error) return <ErrorBox message={setup.error} onRetry={setup.reload} />
  if (!setup.data) return <SkeletonRows rows={6} />

  return (
    <section ref={top} className="panel" aria-labelledby="t-review" style={{ scrollMarginTop: 12 }}>
      <header>
        <div className="hgroup">
          <h2 id="t-review">Check the scanned {label} sheets</h2>
          <p className="desc">
            {plural(sheets.length, 'cover page')} read. Values highlighted in yellow were hard to read: compare them with the paper sheets and correct them if needed.
          </p>
        </div>
        {lowValues > 0 ? <Pill kind="warn">{plural(lowValues, 'value')} to check</Pill> : <Pill kind="pos">Everything read clearly</Pill>}
      </header>
      {scan.warnings.length > 0 && <div style={{ marginBottom: 16 }}>{scan.warnings.map((w) => <div key={w} className="note">{w}</div>)}</div>}

      <h3 style={{ marginBottom: 8 }}>Question paper (page 1)</h3>
      <div className="table-wrap" style={{ marginBottom: 24 }}>
        <table>
          <thead><tr><th>Q no</th><th>Part</th><th className="n">Max marks</th><th>CO</th><th>Bloom level</th></tr></thead>
          <tbody>
            {parts.flatMap((p, pi) => p.questions.map((q, qi) => {
              const low = lowQ(q)
              const problem = qProblem(q)
              return (
                <tr key={`${pi}-${q.q_no}`} className={low || problem ? 'row-flag' : undefined}>
                  <td><span className="id">{q.q_no}</span>{low && <span className="sub">Check this row</span>}</td>
                  <td>{partName(p.type)}</td>
                  <td className={`n ${low ? 'flag-cell' : ''}`}>
                    <input className={`cell-input ${num(q.max) === null || (num(q.max) ?? 0) <= 0 ? 'bad' : ''}`} inputMode="decimal" value={q.max}
                           aria-label={`${partName(p.type)} ${q.q_no} maximum marks`} onChange={(e) => setQ(pi, qi, { max: e.target.value, confidence: 1 })} />
                  </td>
                  <td className={low ? 'flag-cell' : undefined}>
                    <select className="input compact" style={{ width: 'auto', minWidth: 90 }} value={q.co_number ?? ''} aria-label={`${q.q_no} course outcome`}
                            onChange={(e) => setQ(pi, qi, { co_number: e.target.value ? Number(e.target.value) : null, confidence: 1 })}>
                      <option value="">Choose…</option>
                      {cos.map((c) => <option key={c.co_number} value={c.co_number}>CO{c.co_number}</option>)}
                    </select>
                  </td>
                  <td className={low ? 'flag-cell' : undefined}>
                    <select className="input compact" style={{ width: 'auto', minWidth: 140 }} value={q.bloom_level ?? ''} aria-label={`${q.q_no} Bloom level`}
                            onChange={(e) => setQ(pi, qi, { bloom_level: e.target.value ? Number(e.target.value) : null, confidence: 1 })}>
                      <option value="">Choose…</option>
                      {Object.entries(BLOOM).map(([n, name]) => <option key={n} value={n}>L{n} · {name}</option>)}
                    </select>
                  </td>
                </tr>
              )
            }))}
          </tbody>
        </table>
      </div>

      <div className="filters">
        <h3>Marks from the cover pages</h3>
        <span className="spacer" />
        <label className="check small"><input type="checkbox" checked={onlyCheck} onChange={(e) => setOnlyCheck(e.target.checked)} />Only rows to check ({sheets.filter(needsCheck).length})</label>
      </div>
      {shown.length === 0 ? <p className="small muted">No rows need checking. Untick the box to see every sheet.</p> : (
        <div className="table-wrap scroll">
          <table>
            <thead>
              {parts.length > 1 && (
                <tr>
                  <th colSpan={3} />
                  {parts.map((p, i) => <th key={i} colSpan={p.questions.length} className="group">{partName(p.type)}</th>)}
                  <th />
                </tr>
              )}
              <tr>
                <th className="n">Page</th><th>USN</th><th className="c">Absent</th>
                {columns.map((c) => <th key={`${c.pi}-${c.q_no}`} className="n">{c.q_no}<span className="sub">of {c.max || '?'}</span></th>)}
                <th className="n">Total</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((s) => {
                const up = usnProblem(s)
                const options = roster.some((r) => r.usn === s.usn) || !s.usn ? roster : [{ usn: s.usn, name: 'read from the sheet' }, ...roster]
                return (
                  <tr key={s.page} className={needsCheck(s) ? 'row-flag' : undefined} style={s.skip ? { opacity: 0.5 } : undefined}>
                    <td className="n num">
                      {s.page}
                      <label className="sub check" style={{ justifyContent: 'flex-end', fontSize: 12 }}>
                        <input type="checkbox" checked={s.skip} onChange={(e) => setSheet(s.page, { skip: e.target.checked })} aria-label={`Skip page ${s.page}`} />skip
                      </label>
                    </td>
                    <td className={!s.skip && lowUsn(s) ? 'flag-cell' : undefined} style={{ minWidth: 170 }}>
                      <select className="input compact id" value={s.usn} disabled={s.skip} aria-label={`USN on page ${s.page}`} aria-invalid={!!up}
                              onChange={(e) => setSheet(s.page, { usn: e.target.value, usnConf: 1 })}>
                        <option value="">Choose…</option>
                        {options.map((r) => <option key={r.usn} value={r.usn}>{r.usn}</option>)}
                      </select>
                      <span className="sub">{up ? <span className="below">{up}</span> : nameOf.get(s.usn) ?? ''}</span>
                    </td>
                    <td className="c">
                      <input type="checkbox" className="check" checked={s.absent} disabled={s.skip} aria-label={`Page ${s.page}: student absent`}
                             onChange={(e) => setSheet(s.page, { absent: e.target.checked })} />
                    </td>
                    {columns.map((c) => {
                      const cell = s.marks[c.q_no]
                      const low = !s.skip && lowCell(s, c.q_no)
                      const bad = !!markProblem(s, c.q_no)
                      return (
                        <td key={`${c.pi}-${c.q_no}`} className={`n ${low ? 'flag-cell' : ''}`}>
                          <input className={`cell-input ${bad ? 'bad' : low ? 'flag' : ''}`} inputMode="decimal" value={s.absent ? '' : cell?.text ?? ''}
                                 disabled={s.skip || s.absent} placeholder={s.absent ? 'AB' : ''} title={low && !bad ? `Read with ${Math.round((cell?.conf ?? 0) * 100)}% certainty` : markProblem(s, c.q_no) ?? undefined}
                                 aria-label={`Page ${s.page} ${c.q_no} mark${low ? ', please check' : ''}`} aria-invalid={bad}
                                 onChange={(e) => setCell(s.page, c.q_no, e.target.value)} />
                        </td>
                      )
                    })}
                    <td className="n num"><b>{s.absent ? 'AB' : mark(total(s))}</b></td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {missing.length > 0 && (
        <div className="note info" style={{ marginTop: 16 }}>
          <b>{plural(missing.length, 'student')} in the class list had no sheet in this scan:</b>{' '}
          {missing.slice(0, 12).map((m) => m.usn).join(', ')}{missing.length > 12 ? ` and ${missing.length - 12} more` : ''}.
          <label className="check" style={{ display: 'flex', marginTop: 8 }}>
            <input type="checkbox" checked={markMissing} onChange={(e) => setMarkMissing(e.target.checked)} />
            Record them as absent for {label}
          </label>
        </div>
      )}

      <div className="save-bar" role="region" aria-label="Save the checked marks">
        {blocking.length > 0 && (
          <div className="note" role="status">
            <b>Fix {blocking.length === 1 ? 'this' : `these ${blocking.length}`} before saving:</b>
            {blocking.slice(0, 5).map((b) => <div key={b}>{b}</div>)}
            {blocking.length > 5 && <div>…and {blocking.length - 5} more</div>}
          </div>
        )}
        {error && <div className="error-box" role="alert">{error}</div>}
        <div className="row-actions">
          <label className="check small">
            <input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
            I have checked the highlighted values{toCheck ? ` (${toCheck})` : ''} against the sheets
          </label>
          <span className="spacer" />
          <button className="btn ghost" disabled={busy} onClick={onDiscard}>Discard scan</button>
          <button className="btn primary" disabled={busy || !checked || blocking.length > 0} onClick={save}>
            {busy ? <><Spinner />Saving…</> : 'Save marks'}
          </button>
        </div>
      </div>
    </section>
  )
}
