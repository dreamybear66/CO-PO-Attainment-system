import { useState } from 'react'
import { api, errorText } from '../../api'
import { Spinner } from '../../components/motion'
import { Empty, Pill } from '../../components/States'
import { mark, num, one, parseMark, plural } from '../../format'
import type { MarkCorrection, RegisterRow, Sitting } from '../../types'

const key = (usn: string, q: string) => `${usn}|${q}`

/** The marks register of one sitting: one row per student with the quiz, test (or SEE) and total.
 *  "Show marks per question" opens each question; while unlocked, those cells can be corrected. */
export function Register({ sitting, editable, offeringId, onSaved }: {
  sitting: Sitting; editable: boolean; offeringId: number; onSaved: (s: Sitting, corrections: number) => void
}) {
  const [perQuestion, setPerQuestion] = useState(false)
  const [query, setQuery] = useState('')
  const [edits, setEdits] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const see = sitting.sitting === 'see'
  const quiz = sitting.papers.find((p) => p.type.toUpperCase() === 'QUIZ')
  const test = sitting.papers.find((p) => p.type.toUpperCase() === 'TEST')
  const questions = sitting.papers.flatMap((p) => p.questions.map((q) => ({ ...q, paper: p.name })))
  const maxOf = new Map(questions.map((q) => [q.q_no, num(q.max_marks)]))

  const rows = sitting.register
  const q = query.trim().toLowerCase()
  const shown = rows.filter((r) => !q || r.usn.toLowerCase().includes(q) || r.name.toLowerCase().includes(q))
  const absent = rows.filter((r) => r.absent).length
  const present = rows.filter((r) => !r.absent && num(r.total) !== null)
  const average = present.length ? present.reduce((n, r) => n + (num(r.total) ?? 0), 0) / present.length : null
  const max = rows[0]?.max ?? null

  const original = (r: RegisterRow, qn: string) => (r.absent ? 'AB' : r.marks[qn] === null || r.marks[qn] === undefined ? '' : mark(r.marks[qn]))
  const valueOf = (r: RegisterRow, qn: string) => edits[key(r.usn, qn)] ?? original(r, qn)
  const problem = (r: RegisterRow, qn: string) => {
    const k = key(r.usn, qn)
    if (!(k in edits)) return null
    const p = parseMark(edits[k])
    const m = maxOf.get(qn)
    if (!p.ok) return 'Enter a mark or AB'
    if (p.value !== null && m !== null && m !== undefined && p.value > m) return `At most ${mark(m)}`
    return null
  }
  const changed = Object.entries(edits).filter(([k, v]) => {
    const [usn, qn] = k.split('|')
    const r = rows.find((x) => x.usn === usn)
    return r && v.trim().toUpperCase() !== original(r, qn).toUpperCase()
  })
  const bad = rows.some((r) => questions.some((qq) => problem(r, qq.q_no)))

  async function save() {
    setBusy(true); setError(null)
    const body: MarkCorrection[] = changed.map(([k, v]) => {
      const [usn, q_no] = k.split('|')
      const p = parseMark(v)
      return { usn, q_no, marks: p.absent || p.value === null ? null : String(p.value), absent: p.absent }
    })
    try {
      const next = await api<Sitting>(`/api/offerings/${offeringId}/sittings/${sitting.sitting}/marks`, { method: 'PUT', body })
      setEdits({})
      onSaved(next, body.length)
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }

  return (
    <div className="panel">
      <header>
        <div className="hgroup">
          <h2>Marks register</h2>
          <p className="desc">
            {plural(rows.length, 'student')}{absent ? ` · ${absent} absent` : ''}
            {average !== null && max !== null ? ` · class average ${one(average)} of ${mark(max)}` : ''}
          </p>
        </div>
        <label className="check small"><input type="checkbox" checked={perQuestion} onChange={(e) => setPerQuestion(e.target.checked)} />
          Show marks per question{editable ? ' (to correct a mark)' : ''}</label>
      </header>
      {rows.length === 0 ? <Empty>No marks saved yet.</Empty> : (
        <>
          <div className="filters">
            <input className="input compact" type="search" placeholder="Search USN or name" aria-label="Search the register"
                   value={query} onChange={(e) => setQuery(e.target.value)} style={{ maxWidth: 280 }} />
            {perQuestion && editable && <span className="small muted">Type a new mark in any box, or AB for absent, then save the corrections.</span>}
          </div>
          {shown.length === 0 ? <Empty>No student matches “{query}”.</Empty> : (
            <div className="table-wrap scroll">
              <table>
                <thead>
                  {perQuestion && (
                    <tr>
                      <th colSpan={2} />
                      {sitting.papers.map((p) => <th key={p.assessment_id} colSpan={p.questions.length} className="group">{p.name} · of {mark(p.max_marks)}</th>)}
                      <th colSpan={see ? 2 : 3} />
                    </tr>
                  )}
                  <tr>
                    <th>USN</th><th>Name</th>
                    {perQuestion && questions.map((qq) => <th key={qq.q_no} className="n">{qq.q_no}<span className="sub">of {mark(qq.max_marks)}</span></th>)}
                    {see ? <th className="n">SEE</th> : <><th className="n">Quiz{quiz && <span className="sub">of {mark(quiz.max_marks)}</span>}</th><th className="n">Test{test && <span className="sub">of {mark(test.max_marks)}</span>}</th></>}
                    <th className="n">Total{max !== null && <span className="sub">of {mark(max)}</span>}</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((r) => (
                    <tr key={r.usn} className={r.absent ? 'absent' : undefined}>
                      <td><span className="id">{r.usn}</span></td>
                      <td style={{ whiteSpace: 'nowrap' }}>{r.name}{r.absent && <> <Pill>Absent</Pill></>}</td>
                      {perQuestion && questions.map((qq) => {
                        if (!editable) return <td key={qq.q_no} className="n num">{r.absent ? <span className="dash">AB</span> : mark(r.marks[qq.q_no])}</td>
                        const k = key(r.usn, qq.q_no)
                        const p = problem(r, qq.q_no)
                        const isChanged = k in edits && edits[k].trim().toUpperCase() !== original(r, qq.q_no).toUpperCase()
                        return (
                          <td key={qq.q_no} className="n">
                            <input className={`cell-input ${p ? 'bad' : isChanged ? 'changed' : ''}`} value={valueOf(r, qq.q_no)} inputMode="decimal"
                                   aria-label={`${r.usn} ${qq.q_no} mark`} aria-invalid={!!p} title={p ?? undefined}
                                   onChange={(e) => setEdits((all) => ({ ...all, [k]: e.target.value }))} />
                          </td>
                        )
                      })}
                      {see ? <td className="n num">{r.absent ? '—' : mark(r.see ?? r.total)}</td>
                        : <><td className="n num">{r.absent ? '—' : mark(r.quiz)}</td><td className="n num">{r.absent ? '—' : mark(r.test)}</td></>}
                      <td className="n num"><b>{r.absent ? 'AB' : mark(r.total)}</b></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {editable && (changed.length > 0 || error) && (
            <div className="panel-foot">
              {error && <div className="error-box" role="alert" style={{ width: '100%' }}>{error}</div>}
              {bad && <span className="small below">Fix the boxes outlined in red first.</span>}
              <span className="spacer" />
              <button className="btn ghost" onClick={() => { setEdits({}); setError(null) }} disabled={busy}>Undo changes</button>
              <button className="btn primary" onClick={save} disabled={busy || bad || changed.length === 0}>
                {busy ? <><Spinner />Saving…</> : `Save ${changed.length === 1 ? '1 correction' : `${changed.length} corrections`}`}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
