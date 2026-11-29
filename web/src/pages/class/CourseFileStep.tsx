import { useState } from 'react'
import { download, errorText } from '../../api'
import { Icon } from '../../components/Icon'
import { Spinner } from '../../components/motion'
import { Banner } from '../../components/States'
import type { StepProps } from './ClassPage'
import { StepHead } from './common'

const CONTENTS = [
  'Course details: code, title, section, term and faculty',
  'The calculation rules used (target score and level thresholds)',
  'The assessments: CIE 1-3 (quiz and test), SEE and EL',
  'CO attainment table and chart, against the target level',
  'PO attainment table and chart',
  'COs below target, how many students fell short, and the likely reasons',
  "Each student's final marks",
]

export function CourseFileStep({ cls }: StepProps) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const ready = cls.steps.results === 'done'

  async function get() {
    setBusy(true); setError(null)
    try {
      await download(`/api/offerings/${cls.offering_id}/course-file.pdf`,
        `${cls.code}-${cls.section}-${cls.academic_year}-${cls.term}-course-file.pdf`)
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }

  return (
    <div className="stack">
      <StepHead title="Step 8 · Course file" sub="One PDF with everything for this class, ready to print or file." />
      {!ready && (
        <Banner icon="info" kind="warn" title="The course file is ready once results are computed">
          {cls.steps.results === 'stale' ? 'Marks changed after the last computation. Compute attainment again in Results.' : 'Lock every paper, then compute attainment in Results.'}
        </Banner>
      )}
      <section className="panel">
        <div className="file-card">
          <div className="doc" aria-hidden="true"><Icon name="file" /></div>
          <div>
            <h2>Course file · {cls.code} {cls.title}, section {cls.section}</h2>
            <p className="desc">The PDF is made fresh each time you download it, from the latest saved data.</p>
            <ul className="contents">
              {CONTENTS.map((c) => <li key={c}><Icon name="check" /><span>{c}</span></li>)}
            </ul>
            <button className="btn primary big" onClick={get} disabled={busy || !ready}>
              {busy ? <><Spinner />Preparing the PDF…</> : <><Icon name="download" />Download course file (PDF)</>}
            </button>
            {error && <div className="error-box" role="alert" style={{ marginTop: 12 }}>{error}</div>}
          </div>
        </div>
      </section>
    </div>
  )
}
