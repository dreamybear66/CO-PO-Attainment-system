import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Icon } from '../components/Icon'
import { Empty, ErrorBox, Pill, SkeletonRows } from '../components/States'
import { plural, termLabel } from '../format'
import { useApi } from '../hooks'
import { nextStep, STEPS, stepLabel, stepState } from '../steps'
import type { Catalog, ClassItem } from '../types'
import { AddClassDialog } from './AddClassDialog'

const termKey = (year: string, term: string) => `${year}|${term}`
// newest first: later academic year, and within a year the even term comes after the odd one
const termOrder = (k: string) => { const [y, t] = k.split('|'); return `${y}${t === 'even' ? 2 : 1}` }

export function MyClasses() {
  const catalog = useApi<Catalog>('/api/catalog')
  const classes = useApi<ClassItem[]>('/api/offerings')
  const [picked, setPicked] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const navigate = useNavigate()

  const current = catalog.data ? termKey(catalog.data.current_term.academic_year, catalog.data.current_term.term) : null
  const filter = picked ?? current ?? 'all'
  const terms = useMemo(() => {
    const keys = new Set<string>(classes.data?.map((c) => termKey(c.academic_year, c.term)) ?? [])
    if (current) keys.add(current)
    return [...keys].sort((a, b) => termOrder(b).localeCompare(termOrder(a)))
  }, [classes.data, current])
  const shown = (classes.data ?? []).filter((c) => filter === 'all' || termKey(c.academic_year, c.term) === filter)
  const label = (k: string) => { const [y, t] = k.split('|'); return termLabel(y, t) }

  return (
    <>
      <div className="title-row">
        <div>
          <h1>My classes</h1>
          <p className="sub">Each class goes through eight steps, from setting up its outcomes to downloading the course file.</p>
        </div>
        <div className="actions">
          <button className="btn primary" onClick={() => setAdding(true)} disabled={!catalog.data}><Icon name="plus" />Add a class</button>
        </div>
      </div>

      <div className="filters">
        <label htmlFor="term" className="small muted">Term</label>
        <select id="term" className="input compact" style={{ width: 'auto' }} value={filter} onChange={(e) => setPicked(e.target.value)}>
          {terms.map((k) => <option key={k} value={k}>{label(k)}{k === current ? ' (current)' : ''}</option>)}
          <option value="all">All terms</option>
        </select>
        <span className="spacer" />
        {classes.data && <span className="small muted">{plural(shown.length, 'class', 'classes')}</span>}
      </div>

      {classes.error ? <ErrorBox message={classes.error} onRetry={classes.reload} />
        : !classes.data ? <div className="class-grid">{[0, 1, 2].map((i) => <div key={i} className="class-card"><SkeletonRows rows={3} /></div>)}</div>
        : shown.length === 0 ? (
          <Empty>
            <b>{filter === 'all' ? 'You have no classes yet.' : `No classes in ${label(filter)}.`}</b>
            <span>Add a class to set up its course outcomes and class list.</span>
            <button className="btn primary" onClick={() => setAdding(true)} disabled={!catalog.data}><Icon name="plus" />Add a class</button>
          </Empty>
        ) : (
          <div className="class-grid">
            {shown.map((c) => <ClassCard key={c.offering_id} c={c} showTerm={filter === 'all'} />)}
          </div>
        )}

      {adding && catalog.data && (
        <AddClassDialog catalog={catalog.data} onClose={() => setAdding(false)}
                        onCreated={(c) => { setAdding(false); classes.reload(); navigate(`/classes/${c.offering_id}/setup`) }} />
      )}
    </>
  )
}

function ClassCard({ c, showTerm }: { c: ClassItem; showTerm: boolean }) {
  const states = STEPS.map((s) => ({ ...s, state: stepState(s.key, c.steps) }))
  const done = states.filter((s) => s.state === 'done').length
  const next = nextStep(c.next_step)
  const to = `/classes/${c.offering_id}/${next ?? 'results'}`
  const summary = states.map((s) => `${s.label}: ${s.state === 'done' ? 'done' : s.state === 'progress' ? 'in progress' : s.state === 'stale' ? 'needs computing again' : 'to do'}`).join(', ')
  return (
    <article className="class-card">
      <div className="top">
        <div style={{ minWidth: 0 }}>
          <span className="code">{c.code}</span>
          <h2><Link to={to}>{c.title}</Link></h2>
          <div className="meta">Section {c.section} · {plural(c.students, 'student')}{showTerm ? ` · ${termLabel(c.academic_year, c.term)}` : ''}</div>
        </div>
        {c.below_target > 0 && <Pill kind="neg">{plural(c.below_target, 'CO')} below target</Pill>}
        {c.below_target === 0 && c.steps.results === 'done' && <Pill kind="pos">All COs met</Pill>}
      </div>
      <div>
        <div className="strip" role="img" aria-label={`Progress, ${done} of 8 steps done. ${summary}`}>
          {states.map((s) => <i key={s.key} className={s.state} title={`${s.label}: ${s.state === 'done' ? 'done' : s.state === 'progress' ? 'in progress' : s.state === 'stale' ? 'compute again' : 'to do'}`} />)}
        </div>
        <div className="strip-legend"><span>{done} of 8 steps done</span>{c.steps.results === 'stale' && <span className="below">Results need computing again</span>}</div>
      </div>
      <div className="go">
        <Link className="btn primary" to={to}>{next ? `Continue: ${stepLabel(next)}` : 'Open class'}<Icon name="chevronRight" /></Link>
      </div>
    </article>
  )
}
