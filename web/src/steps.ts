// The eight steps of a class, in the order a teacher works through them, and how far each has got
// (from the `steps` block of GET /api/offerings).
import type { PaperStatus, SittingKey, Steps } from './types'

export type StepKey = 'setup' | SittingKey | 'results' | 'students' | 'course-file'
export type StepState = 'done' | 'progress' | 'todo' | 'stale'

export const STEPS: { key: StepKey; label: string; short: string }[] = [
  { key: 'setup', label: 'Setup', short: 'Setup' },
  { key: 'cie1', label: 'CIE 1', short: 'CIE 1' },
  { key: 'cie2', label: 'CIE 2', short: 'CIE 2' },
  { key: 'cie3', label: 'CIE 3', short: 'CIE 3' },
  { key: 'see', label: 'SEE + EL', short: 'SEE' },
  { key: 'results', label: 'Results', short: 'Results' },
  { key: 'students', label: 'Students', short: 'Students' },
  { key: 'course-file', label: 'Course file', short: 'File' },
]
export const isStep = (s: string | undefined): s is StepKey => STEPS.some((x) => x.key === s)
export const stepLabel = (k: StepKey) => STEPS.find((s) => s.key === k)?.label ?? k

const paper = (s: PaperStatus): StepState => (s === 'locked' ? 'done' : s === 'saved' ? 'progress' : 'todo')

export function stepState(key: StepKey, s: Steps): StepState {
  switch (key) {
    case 'setup': return s.setup === 'done' ? 'done' : 'todo'
    case 'cie1': case 'cie2': case 'cie3': return paper(s[key])
    case 'see': {
      if (s.see === 'locked' && s.el === 'locked') return 'done'
      return s.see !== 'todo' || s.el !== 'todo' ? 'progress' : 'todo'
    }
    case 'results': return s.results === 'done' ? 'done' : s.results === 'stale' ? 'stale' : 'todo'
    case 'students': case 'course-file': return s.results === 'done' ? 'done' : 'todo'
  }
}

/** A plain status line under each step in the rail. */
export function stepNote(key: StepKey, s: Steps): string {
  const st = stepState(key, s)
  switch (key) {
    case 'setup': return st === 'done' ? 'Ready' : 'Outcomes, map, class list'
    case 'cie1': case 'cie2': case 'cie3': return { done: 'Locked', progress: 'Saved, not locked', todo: 'Not scanned yet', stale: '' }[st]
    case 'see':
      if (st === 'done') return 'Both locked'
      return `SEE ${s.see === 'locked' ? 'locked' : s.see === 'saved' ? 'saved' : 'to do'} · EL ${s.el === 'locked' ? 'locked' : s.el === 'saved' ? 'saved' : 'to do'}`
    case 'results': return st === 'done' ? 'Computed' : st === 'stale' ? 'Compute again' : 'Not computed'
    case 'students': return st === 'done' ? 'Final marks ready' : 'Early warning'
    case 'course-file': return st === 'done' ? 'Ready to download' : 'After results'
  }
}

/** The API's next_step (setup, cie1..3, see, el, results) as a page of the class. */
export function nextStep(next: string | null): StepKey | null {
  if (!next) return null
  if (next === 'el') return 'see'
  return isStep(next) ? next : null
}
