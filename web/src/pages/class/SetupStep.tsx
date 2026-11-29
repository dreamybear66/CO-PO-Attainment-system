import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, errorText } from '../../api'
import { Icon } from '../../components/Icon'
import { Spinner } from '../../components/motion'
import { Banner, Empty, ErrorBox, Pill, SkeletonRows } from '../../components/States'
import { BLOOM, plural } from '../../format'
import { useApi } from '../../hooks'
import type { AddStudentsResult, Po, Setup, Student } from '../../types'
import type { StepProps } from './ClassPage'
import { ConfirmDialog, StepHead } from './common'

type Draft = { key: number; statement: string; bloom_level: number; map: Record<string, number> }
let keySeq = 1
const toDraft = (s: Setup): Draft[] =>
  [...s.cos].sort((a, b) => a.co_number - b.co_number).map((c) => ({ key: keySeq++, statement: c.statement, bloom_level: c.bloom_level, map: { ...c.map } }))
const same = (a: Draft[], b: Draft[]) =>
  JSON.stringify(a.map(({ statement, bloom_level, map }) => [statement, bloom_level, map])) ===
  JSON.stringify(b.map(({ statement, bloom_level, map }) => [statement, bloom_level, map]))

export function SetupStep({ cls, onChanged, notify }: StepProps) {
  const setup = useApi<Setup>(`/api/offerings/${cls.offering_id}/setup`)
  const [removing, setRemoving] = useState(false)
  const navigate = useNavigate()
  const untouched = (['cie1', 'cie2', 'cie3', 'see', 'el'] as const).every((k) => cls.steps[k] === 'todo')

  if (setup.error && !setup.data) return <ErrorBox message={setup.error} onRetry={setup.reload} />
  if (!setup.data) return <SkeletonRows rows={8} />
  const s = setup.data

  return (
    <div className="stack">
      <StepHead title="Step 1 · Setup"
                sub="Write the course outcomes (COs), link each one to the program outcomes (POs) it supports, and add the students of this class." />
      {!s.editable && (
        <Banner icon="lock" title="Setup is read-only now">
          Marks of this course are locked, so its outcomes, CO-PO map and class list can no longer change.
          If something here is wrong, unlock the marks first (in the CIE or SEE step), then come back.
        </Banner>
      )}
      <OutcomesEditor key={JSON.stringify(s.cos)} setup={s} offeringId={cls.offering_id} code={cls.code}
                      onSaved={(next) => { setup.setData(next); onChanged(); notify('Course outcomes and CO-PO map saved.') }} />
      <ClassList setup={s} offeringId={cls.offering_id}
                 onChanged={(m) => { setup.reload(); onChanged(); notify(m) }} />
      {untouched && s.editable && (
        <section className="panel">
          <header>
            <div className="hgroup">
              <h2>Remove this class</h2>
              <p className="desc">Only possible before any marks are scanned. The course and its outcomes stay.</p>
            </div>
            <button className="btn danger" onClick={() => setRemoving(true)}><Icon name="trash" />Remove class</button>
          </header>
        </section>
      )}
      {removing && (
        <ConfirmDialog title="Remove this class?" confirm="Remove class" danger onClose={() => setRemoving(false)}
                       onConfirm={async () => { await api(`/api/offerings/${cls.offering_id}`, { method: 'DELETE' }); navigate('/') }}>
          <p>{cls.code} {cls.title}, section {cls.section}, and its class list will be removed. This cannot be undone.</p>
        </ConfirmDialog>
      )}
    </div>
  )
}

// ---------------------------------------------------------------- outcomes and the CO-PO map

function OutcomesEditor({ setup, offeringId, code, onSaved }: { setup: Setup; offeringId: number; code: string; onSaved: (s: Setup) => void }) {
  const original = useMemo(() => toDraft(setup), [setup])
  const [rows, setRows] = useState<Draft[]>(original)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [tried, setTried] = useState(false)
  const edit = setup.editable
  const dirty = !same(rows, original)

  const problems = rows.map((r) => (r.statement.trim().length < 5 ? 'Write the outcome (at least a few words)' : null))
  const unmapped = rows.map((r, i) => (Object.values(r.map).some(Boolean) ? null : `CO${i + 1}`)).filter(Boolean) as string[]
  const blocking = rows.length === 0 ? ['Add at least one course outcome'] : problems.filter(Boolean) as string[]

  const patch = (i: number, p: Partial<Draft>) => setRows((all) => all.map((r, j) => (j === i ? { ...r, ...p } : r)))
  const cycle = (i: number, po: Po) => {
    const cur = rows[i].map[String(po.po_id)] ?? 0
    const nxt = (cur + 1) % 4
    const map = { ...rows[i].map }
    if (nxt === 0) delete map[String(po.po_id)]
    else map[String(po.po_id)] = nxt
    patch(i, { map })
  }

  async function save() {
    setTried(true)
    if (blocking.length) return
    setBusy(true); setError(null)
    try {
      const body = rows.map((r, i) => ({
        co_number: i + 1, statement: r.statement.trim(), bloom_level: r.bloom_level,
        map: Object.fromEntries(Object.entries(r.map).filter(([, v]) => v > 0)),
      }))
      onSaved(await api<Setup>(`/api/offerings/${offeringId}/cos`, { method: 'PUT', body }))
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }

  return (
    <>
      <section className="panel" aria-labelledby="t-cos">
        <header>
          <div className="hgroup">
            <h2 id="t-cos">Course outcomes</h2>
            <p className="desc">What a student should be able to do after the course. These belong to {code}, so every section of the course shares them.</p>
          </div>
          <span className="meta">{plural(rows.length, 'outcome')}</span>
        </header>
        {rows.length === 0 && !edit ? <Empty>No course outcomes yet.</Empty> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th style={{ width: 56 }}>CO</th><th>Statement</th><th style={{ width: 170 }}>Bloom level</th>{edit && <th style={{ width: 44 }}><span className="visually-hidden">Remove</span></th>}</tr></thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={r.key}>
                    <td><span className="id">CO{i + 1}</span></td>
                    <td>
                      {edit ? (
                        <>
                          <textarea className="input" rows={2} value={r.statement} aria-label={`Statement of CO${i + 1}`}
                                    aria-invalid={tried && !!problems[i]} placeholder="e.g. Apply routing algorithms to compute shortest paths in a network"
                                    onChange={(e) => patch(i, { statement: e.target.value })} />
                          {tried && problems[i] && <span className="sub below">{problems[i]}</span>}
                        </>
                      ) : r.statement}
                    </td>
                    <td>
                      {edit ? (
                        <select className="input compact" value={r.bloom_level} aria-label={`Bloom level of CO${i + 1}`}
                                onChange={(e) => patch(i, { bloom_level: Number(e.target.value) })}>
                          {Object.entries(BLOOM).map(([n, name]) => <option key={n} value={n}>L{n} · {name}</option>)}
                        </select>
                      ) : <span>L{r.bloom_level} · {BLOOM[r.bloom_level]}</span>}
                    </td>
                    {edit && (
                      <td className="n">
                        <button className="btn ghost icon" aria-label={`Remove CO${i + 1}`} title="Remove this outcome"
                                onClick={() => setRows((all) => all.filter((_, j) => j !== i))}><Icon name="trash" /></button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {edit && (
          <div className="panel-foot">
            <button className="btn" onClick={() => setRows((all) => [...all, { key: keySeq++, statement: '', bloom_level: 3, map: {} }])}>
              <Icon name="plus" />Add an outcome
            </button>
          </div>
        )}
      </section>

      <section className="panel" aria-labelledby="t-map">
        <header>
          <div className="hgroup">
            <h2 id="t-map">CO-PO map</h2>
            <p className="desc">{edit ? 'Click a box to set how strongly a CO supports a PO: 1 low, 2 medium, 3 high. Click again to change it; after 3 it clears.' : 'How strongly each CO supports each PO: 1 low, 2 medium, 3 high.'}</p>
          </div>
        </header>
        {rows.length === 0 ? <Empty>Add course outcomes above to map them.</Empty> : (
          <div className="table-wrap">
            <table className="map-grid">
              <thead>
                <tr><th>CO</th>{setup.pos.map((p) => <th key={p.po_id} title={p.statement}><span className="id">{p.code}</span></th>)}</tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={r.key}>
                    <td><span className="id">CO{i + 1}</span></td>
                    {setup.pos.map((p) => {
                      const v = r.map[String(p.po_id)] ?? 0
                      return (
                        <td key={p.po_id}>
                          <button type="button" className={`map-cell ${v ? `s${v}` : ''}`} disabled={!edit} onClick={() => cycle(i, p)}
                                  aria-label={`CO${i + 1} and ${p.code}: ${v ? `strength ${v}` : 'not linked'}${edit ? '. Press to change.' : ''}`}>
                            {v || ''}
                          </button>
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="small muted" style={{ marginTop: 12 }}>
          <span className="key"><i className="map-cell s1" style={{ width: 14, height: 14 }} />1 low</span>
          <span className="key"><i className="map-cell s2" style={{ width: 14, height: 14 }} />2 medium</span>
          <span className="key"><i className="map-cell s3" style={{ width: 14, height: 14 }} />3 high</span>
          Hover a PO code to read it.
        </p>
        {unmapped.length > 0 && rows.length > 0 && (
          <div className="note" style={{ marginTop: 12 }}>
            {unmapped.join(', ')} {unmapped.length === 1 ? 'is' : 'are'} not linked to any PO yet. Every CO needs at least one PO before results can be computed.
          </div>
        )}
        {edit && (
          <div className="panel-foot">
            {tried && blocking.length > 0 && <span className="small below">{blocking[0]}</span>}
            {error && <div className="error-box" role="alert" style={{ width: '100%' }}>{error}</div>}
            <span className="spacer" />
            {dirty && <span className="small muted">Unsaved changes</span>}
            <button className="btn ghost" disabled={!dirty || busy} onClick={() => { setRows(original); setTried(false) }}>Undo changes</button>
            <button className="btn primary" disabled={!dirty || busy} onClick={save}>{busy ? <><Spinner />Saving…</> : 'Save outcomes and map'}</button>
          </div>
        )}
      </section>
    </>
  )
}

// ---------------------------------------------------------------- class list

const USN = /^\d[A-Z]{2}\d{2}[A-Z]{2}\d{3}$/
type Line = { line: number; usn: string; name: string; problem: string | null; existing: boolean }

function parseLines(text: string, have: Set<string>): Line[] {
  const seen = new Set<string>()
  return text.split(/\r?\n/).map((raw, i) => ({ raw: raw.trim(), line: i + 1 })).filter((l) => l.raw).map(({ raw, line }) => {
    const m = raw.match(/^([^,\t;]+)[,\t;]+(.*)$/)
    const usn = (m ? m[1] : raw).trim().toUpperCase()
    const name = (m ? m[2] : '').replace(/[,\t;]+$/, '').trim()
    let problem: string | null = null
    if (/^usn$/i.test(usn)) problem = 'Heading row, skipped'
    else if (!USN.test(usn)) problem = 'USN should look like 1RV24IS001'
    else if (!name) problem = 'Name is missing'
    else if (seen.has(usn)) problem = 'Listed twice'
    seen.add(usn)
    return { line, usn, name, problem, existing: have.has(usn) }
  })
}

function ClassList({ setup, offeringId, onChanged }: { setup: Setup; offeringId: number; onChanged: (message: string) => void }) {
  const [query, setQuery] = useState('')
  const [text, setText] = useState('')
  const [adding, setAdding] = useState(setup.students.length === 0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<AddStudentsResult | null>(null)
  const [removing, setRemoving] = useState<Student | null>(null)
  const edit = setup.editable
  const have = useMemo(() => new Set(setup.students.map((s) => s.usn)), [setup.students])
  const lines = useMemo(() => parseLines(text, have), [text, have])
  const fresh = lines.filter((l) => !l.problem && !l.existing)
  useEffect(() => { if (setup.students.length === 0) setAdding(true) }, [setup.students.length])

  const q = query.trim().toLowerCase()
  const shown = setup.students.filter((s) => !q || s.usn.toLowerCase().includes(q) || s.name.toLowerCase().includes(q))

  async function add() {
    setBusy(true); setError(null); setResult(null)
    try {
      const r = await api<AddStudentsResult>(`/api/offerings/${offeringId}/students`, { body: { text } })
      setResult(r)
      if (r.errors.length === 0) { setText(''); setAdding(false) }
      onChanged(`${plural(r.added, 'student')} added${r.already_there ? `; ${r.already_there} already in the class` : ''}.`)
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }

  return (
    <section className="panel" aria-labelledby="t-list">
      <header>
        <div className="hgroup">
          <h2 id="t-list">Class list</h2>
          <p className="desc">The students of this class. Their USNs are matched to the scanned answer sheets.</p>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <span className="meta">{plural(setup.students.length, 'student')}</span>
          {edit && !adding && <button className="btn" onClick={() => setAdding(true)}><Icon name="plus" />Add students</button>}
        </div>
      </header>

      {edit && adding && (
        <div className="stack" style={{ gap: 12, marginBottom: 20, padding: 16, border: '1px solid var(--border)', borderRadius: 8, background: 'var(--raised)' }}>
          <div className="field">
            <label htmlFor="paste">Paste students from a spreadsheet</label>
            <textarea id="paste" className="input id" rows={6} value={text} onChange={(e) => { setText(e.target.value); setResult(null) }}
                      placeholder={'1RV24IS001, Aarav Sharma\n1RV24IS002, Diya Patel'} aria-describedby="paste-hint" />
            <span className="hint" id="paste-hint">One student per line: USN, then name. Copy the two columns from Excel or Google Sheets and paste them here.</span>
          </div>
          {lines.length > 0 && (
            <>
              <div className="small">
                <b>Preview:</b> {plural(fresh.length, 'new student')}
                {lines.some((l) => l.existing) && <> · {lines.filter((l) => l.existing).length} already in the class</>}
                {lines.some((l) => l.problem) && <> · <span className="below">{lines.filter((l) => l.problem).length} with a problem</span></>}
              </div>
              <div className="table-wrap scroll" style={{ maxHeight: 260, background: 'var(--surface)' }}>
                <table>
                  <thead><tr><th className="n">Line</th><th>USN</th><th>Name</th><th>Check</th></tr></thead>
                  <tbody>
                    {lines.map((l) => (
                      <tr key={l.line}>
                        <td className="n num muted">{l.line}</td>
                        <td><span className="id">{l.usn}</span></td>
                        <td>{l.name || <span className="dash">—</span>}</td>
                        <td>{l.problem ? <Pill kind={l.problem.startsWith('Heading') ? 'neutral' : 'neg'}>{l.problem}</Pill>
                          : l.existing ? <Pill>Already in class</Pill> : <Pill kind="pos">OK</Pill>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
          {result && result.errors.length > 0 && (
            <div className="note">
              {plural(result.added, 'student')} added. These lines were not added:
              <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>{result.errors.map((e) => <li key={e.line}>Line {e.line}: {e.message}</li>)}</ul>
            </div>
          )}
          {error && <div className="error-box" role="alert">{error}</div>}
          <div className="panel-foot" style={{ marginTop: 0 }}>
            <span className="spacer" />
            {setup.students.length > 0 && <button className="btn ghost" onClick={() => { setAdding(false); setText(''); setResult(null) }} disabled={busy}>Cancel</button>}
            <button className="btn primary" disabled={busy || fresh.length === 0} onClick={add}>
              {busy ? <><Spinner />Adding…</> : fresh.length ? `Add ${plural(fresh.length, 'student')}` : 'Add students'}
            </button>
          </div>
        </div>
      )}

      {setup.students.length === 0 ? (!adding || !edit) && <Empty>No students in this class yet.</Empty> : (
        <>
          <div className="filters">
            <input className="input compact" type="search" placeholder="Search USN or name" aria-label="Search the class list"
                   value={query} onChange={(e) => setQuery(e.target.value)} style={{ maxWidth: 280 }} />
          </div>
          {shown.length === 0 ? <Empty>No student matches “{query}”.</Empty> : (
            <div className="table-wrap scroll">
              <table>
                <thead><tr><th className="n" style={{ width: 48 }}>#</th><th>USN</th><th>Name</th>{edit && <th className="n"><span className="visually-hidden">Remove</span></th>}</tr></thead>
                <tbody>
                  {shown.map((s, i) => (
                    <tr key={s.usn}>
                      <td className="n num muted">{i + 1}</td>
                      <td><span className="id">{s.usn}</span></td>
                      <td>{s.name}</td>
                      {edit && <td className="n"><button className="btn ghost small" onClick={() => setRemoving(s)} aria-label={`Remove ${s.usn} ${s.name}`}>Remove</button></td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {removing && (
        <ConfirmDialog title="Remove this student?" confirm="Remove student" danger onClose={() => setRemoving(null)}
                       onConfirm={async () => {
                         await api(`/api/offerings/${offeringId}/students/${encodeURIComponent(removing.usn)}`, { method: 'DELETE' })
                         onChanged(`${removing.usn} removed from the class.`)
                       }}>
          <p><span className="id">{removing.usn}</span> {removing.name} will be taken off this class list.</p>
        </ConfirmDialog>
      )}
    </section>
  )
}
