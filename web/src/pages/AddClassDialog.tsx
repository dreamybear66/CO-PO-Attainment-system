import { useState, type FormEvent } from 'react'
import { api, errorText } from '../api'
import { Dialog } from '../components/Dialog'
import { Segmented, Spinner } from '../components/motion'
import { num } from '../format'
import type { Catalog, ClassItem, Term } from '../types'

/** Add a class: an existing course or a new one, then the year, term, section and EL maximum. */
export function AddClassDialog({ catalog, onClose, onCreated }: { catalog: Catalog; onClose: () => void; onCreated: (c: ClassItem) => void }) {
  const [mode, setMode] = useState<'existing' | 'new'>(catalog.courses.length ? 'existing' : 'new')
  const [courseId, setCourseId] = useState<string>('')
  const [code, setCode] = useState('')
  const [title, setTitle] = useState('')
  const [credits, setCredits] = useState('4')
  const [semester, setSemester] = useState('')
  const [year, setYear] = useState(catalog.current_term.academic_year)
  const [term, setTerm] = useState<Term>(catalog.current_term.term)
  const [section, setSection] = useState('A')
  const [elMax, setElMax] = useState('')
  const [tried, setTried] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const problems: Record<string, string | null> = {
    course: mode === 'existing' && !courseId ? 'Choose a course' : null,
    code: mode === 'new' && !/^[A-Za-z0-9]{4,12}$/.test(code.trim()) ? 'Enter a course code such as IS353IA' : null,
    title: mode === 'new' && title.trim().length < 3 ? 'Enter the course title' : null,
    credits: mode === 'new' && !(Number(credits) > 0 && Number(credits) <= 10) ? 'Credits from 0.5 to 10' : null,
    semester: mode === 'new' && !(Number.isInteger(Number(semester)) && Number(semester) >= 1 && Number(semester) <= 8) ? 'Semester 1 to 8' : null,
    year: !/^\d{4}-\d{2}$/.test(year.trim()) ? 'Write it as 2026-27' : null,
    section: !/^[A-Za-z0-9]{1,3}$/.test(section.trim()) ? 'A section such as A or B' : null,
    elMax: elMax.trim() && !(Number.isInteger(Number(elMax)) && Number(elMax) >= 1 && Number(elMax) <= 100) ? 'A whole number from 1 to 100, or leave blank' : null,
  }
  const ok = Object.values(problems).every((p) => !p)
  const show = (k: string) => (tried && problems[k] ? <span className="err" id={`err-${k}`}>{problems[k]}</span> : null)
  const aria = (k: string) => (tried && problems[k] ? { 'aria-invalid': true, 'aria-describedby': `err-${k}` } : {})

  async function submit(e: FormEvent) {
    e.preventDefault()
    setTried(true)
    if (!ok) return
    setBusy(true); setError(null)
    const course = mode === 'existing'
      ? { course_id: Number(courseId) }
      : { code: code.trim().toUpperCase(), title: title.trim(), credits: String(num(credits)), semester: Number(semester) }
    try {
      const created = await api<ClassItem>('/api/offerings', {
        body: { ...course, academic_year: year.trim(), term, section: section.trim().toUpperCase(), ...(elMax.trim() ? { el_max: Number(elMax) } : {}) },
      })
      onCreated(created)
    } catch (err) { setError(errorText(err)) } finally { setBusy(false) }
  }

  return (
    <Dialog title="Add a class" sub="A class is one section of a course that you teach in a term." onClose={onClose} busy={busy}
            footer={<>
              <button type="button" className="btn ghost" onClick={onClose} disabled={busy}>Cancel</button>
              <button type="submit" form="add-class" className="btn primary" disabled={busy}>{busy ? <><Spinner />Adding…</> : 'Add class'}</button>
            </>}>
      <form id="add-class" onSubmit={submit} noValidate style={{ display: 'grid', gap: 16 }}>
        <div className="field">
          <span className="label">Course</span>
          <Segmented<'existing' | 'new'> label="Course" value={mode} onChange={setMode}
                                          options={[{ value: 'existing', label: 'Existing course' }, { value: 'new', label: 'New course' }]} />
        </div>
        {mode === 'existing' ? (
          <div className="field">
            <label htmlFor="ac-course">Choose the course</label>
            <select id="ac-course" className="input" value={courseId} onChange={(e) => setCourseId(e.target.value)} {...aria('course')}>
              <option value="">Select…</option>
              {catalog.courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.code} · {c.title} (Sem {c.semester})</option>)}
            </select>
            {show('course')}
            <span className="hint">If the course has outcomes from an earlier term, this class uses the same ones.</span>
          </div>
        ) : (
          <div className="form-grid">
            <div className="field">
              <label htmlFor="ac-code">Course code</label>
              <input id="ac-code" className="input id" value={code} onChange={(e) => setCode(e.target.value)} placeholder="IS353IA" {...aria('code')} />
              {show('code')}
            </div>
            <div className="field">
              <label htmlFor="ac-sem">Semester</label>
              <select id="ac-sem" className="input" value={semester} onChange={(e) => setSemester(e.target.value)} {...aria('semester')}>
                <option value="">Select…</option>
                {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
              {show('semester')}
            </div>
            <div className="field full">
              <label htmlFor="ac-title">Course title</label>
              <input id="ac-title" className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Computer Networks" {...aria('title')} />
              {show('title')}
            </div>
            <div className="field">
              <label htmlFor="ac-credits">Credits</label>
              <input id="ac-credits" className="input" inputMode="decimal" value={credits} onChange={(e) => setCredits(e.target.value)} {...aria('credits')} />
              {show('credits')}
            </div>
          </div>
        )}
        <div className="form-grid">
          <div className="field">
            <label htmlFor="ac-year">Academic year</label>
            <input id="ac-year" className="input" value={year} onChange={(e) => setYear(e.target.value)} placeholder="2026-27" {...aria('year')} />
            {show('year')}
          </div>
          <div className="field">
            <label htmlFor="ac-term">Term</label>
            <select id="ac-term" className="input" value={term} onChange={(e) => setTerm(e.target.value as Term)}>
              <option value="odd">Odd term</option>
              <option value="even">Even term</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="ac-sec">Section</label>
            <input id="ac-sec" className="input" value={section} onChange={(e) => setSection(e.target.value)} {...aria('section')} />
            {show('section')}
          </div>
          <div className="field">
            <label htmlFor="ac-el">EL maximum marks</label>
            <input id="ac-el" className="input" inputMode="numeric" value={elMax} onChange={(e) => setElMax(e.target.value)} placeholder="Department default" {...aria('elMax')} />
            {show('elMax')}
            <span className="hint">Experiential learning is out of this mark. You can change it later.</span>
          </div>
        </div>
        {error && <div className="error-box" role="alert">{error}</div>}
      </form>
    </Dialog>
  )
}
