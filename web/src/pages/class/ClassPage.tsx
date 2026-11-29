import { useCallback, useEffect, useRef } from 'react'
import { Link, Navigate, NavLink, useParams } from 'react-router-dom'
import { Icon } from '../../components/Icon'
import { ErrorBox, SkeletonRows } from '../../components/States'
import { plural, termLabel } from '../../format'
import { useApi, useToast } from '../../hooks'
import { isStep, nextStep, STEPS, stepNote, stepState, type StepKey } from '../../steps'
import type { ClassDetail } from '../../types'
import { CourseFileStep } from './CourseFileStep'
import { ElPanel } from './ElPanel'
import { ResultsStep } from './ResultsStep'
import { SetupStep } from './SetupStep'
import { SittingStep } from './SittingStep'
import { StudentsStep } from './StudentsStep'

export type StepProps = { cls: ClassDetail; onChanged: () => void; notify: (m: string) => void }

/** One class: its header, the numbered step rail and the open step. */
export function ClassPage() {
  const { id, step } = useParams()
  const cls = useApi<ClassDetail>(`/api/offerings/${id}`)
  const [toast, notify] = useToast()
  const reload = cls.reload
  const onChanged = useCallback(() => reload(), [reload])
  const rail = useRef<HTMLElement>(null)
  const loaded = Boolean(cls.data)
  // On a phone the rail scrolls sideways: keep the open step in view.
  useEffect(() => {
    const r = rail.current
    const on = r?.querySelector<HTMLElement>('[aria-current="page"]')
    if (r && on && r.scrollWidth > r.clientWidth) r.scrollLeft = on.offsetLeft - (r.clientWidth - on.offsetWidth) / 2
  }, [step, loaded])

  if (cls.error && !cls.data) {
    return <><BackLink /><ErrorBox message={cls.error} onRetry={cls.reload} /></>
  }
  if (!cls.data) return <><BackLink /><SkeletonRows rows={6} /></>
  const c = cls.data
  if (!isStep(step)) return <Navigate to={`/classes/${id}/${nextStep(c.next_step) ?? 'results'}`} replace />
  const props: StepProps = { cls: c, onChanged, notify }

  return (
    <>
      <header className="class-head">
        <div className="tile" aria-hidden="true">{c.code}</div>
        <div style={{ minWidth: 0, flex: 1 }}>
          <BackLink />
          <h1>{c.title}</h1>
          <div className="meta">
            <span className="id">{c.code}</span>
            <span>Section {c.section}</span>
            <span>{termLabel(c.academic_year, c.term)}</span>
            <span>{plural(c.students, 'student')}</span>
          </div>
        </div>
      </header>

      <div className="class-layout">
        <nav className="step-rail" aria-label="Steps for this class" ref={rail}>
          {STEPS.map((s, i) => {
            const st = stepState(s.key, c.steps)
            return (
              <NavLink key={s.key} to={`/classes/${id}/${s.key}`} className="step-link">
                <span className={`step-no ${st}`} aria-hidden="true">{st === 'done' ? <Icon name="check" /> : i + 1}</span>
                <span className="txt">
                  <b>{s.label}</b>
                  <span>{stepNote(s.key, c.steps)}</span>
                </span>
                <span className="visually-hidden">, step {i + 1} of 8, {st === 'done' ? 'done' : st === 'progress' ? 'in progress' : st === 'stale' ? 'needs attention' : 'to do'}</span>
              </NavLink>
            )
          })}
        </nav>
        <section style={{ minWidth: 0 }}>
          <StepBody step={step} {...props} />
        </section>
      </div>
      {toast && <div className="toast" role="status">{toast}</div>}
    </>
  )
}

function BackLink() {
  return <Link to="/" className="back"><Icon name="arrowLeft" />My classes</Link>
}

function StepBody({ step, ...p }: StepProps & { step: StepKey }) {
  switch (step) {
    case 'setup': return <SetupStep {...p} />
    case 'cie1': case 'cie2': case 'cie3': return <SittingStep key={step} sitting={step} {...p} />
    case 'see': return (
      <div className="stack">
        <SittingStep key="see" sitting="see" {...p} />
        <ElPanel {...p} />
      </div>
    )
    case 'results': return <ResultsStep {...p} />
    case 'students': return <StudentsStep {...p} />
    case 'course-file': return <CourseFileStep {...p} />
  }
}
