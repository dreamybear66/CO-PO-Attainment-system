// Shapes of the API responses, as written in docs/api.md (the contract).
// PostgreSQL numeric values arrive as strings (e.g. "72.50"); integers as numbers.

export type Num = string | number | null
export type Term = 'odd' | 'even'
export type SittingKey = 'cie1' | 'cie2' | 'cie3' | 'see'
export type PaperStatus = 'locked' | 'saved' | 'todo'

// ---------- sign in ----------
export type User = { user_id: number; username: string; faculty_id: number; name: string }
export type Me = User & { designation?: string | null; department?: string | null }

// ---------- reference data ----------
export type Po = { po_id: number; code: string; type: string; statement: string }
export type Course = { course_id: number; code: string; title: string; credits: Num; semester: number }
export type Rules = {
  config_id?: number; valid_from?: string
  target_pct: Num; l3_pct: Num; l2_pct: Num; l1_pct: Num
  co_target_level?: Num; po_target_level?: Num; cie_best_of?: number
  total_cie_weight?: Num; total_el_weight?: Num; total_see_weight?: Num
  component_weights?: Record<string, number>
}
export type Catalog = {
  program: { program_id: number; name: string; degree: string }
  pos: Po[]
  courses: Course[]
  rules: Rules
  current_term: { academic_year: string; term: Term }
}

// ---------- my classes ----------
export type Steps = {
  setup: 'done' | 'todo'
  cie1: PaperStatus; cie2: PaperStatus; cie3: PaperStatus; see: PaperStatus; el: PaperStatus
  results: 'done' | 'todo' | 'stale'
}
export type ClassItem = {
  offering_id: number; course_id: number; code: string; title: string
  academic_year: string; term: Term; section: string; students: number
  steps: Steps; below_target: number; next_step: string | null
}
export type ClassDetail = ClassItem & {
  faculty?: unknown; credits: Num; semester: number; el_max: Num
  el_locked_at: string | null; last_computed_at: string | null
}

// ---------- step 1: setup ----------
export type SetupCo = { co_id: number; co_number: number; statement: string; bloom_level: number; map: Record<string, number> }
export type Student = { usn: string; name: string }
export type Setup = { cos: SetupCo[]; pos: Po[]; students: Student[]; editable: boolean }
export type AddStudentsResult = { added: number; already_there: number; errors: { line: number; message: string }[] }

// ---------- steps 2-5: sittings ----------
export type QuestionCo = { co_id: number; co_number: number; weight: Num }
export type Question = { question_id: number; q_no: string; max_marks: Num; bloom_level: number | null; cos: QuestionCo[] }
export type Paper = { assessment_id: number; type: string; name: string; max_marks: Num; locked: boolean; questions: Question[] }
export type RegisterRow = {
  usn: string; name: string; quiz?: Num; test?: Num; see?: Num; total: Num; max: Num
  marks: Record<string, Num>; absent: boolean
}
export type Sitting = {
  sitting: SittingKey; label: string; status: PaperStatus
  papers: Paper[]; register: RegisterRow[]; scan_review_confidence: Num
}
export type ScanQuestion = { q_no: string; max_marks: Num; co_number: number | null; bloom_level: number | null; confidence: Num }
export type ScanPart = { type: string; questions: ScanQuestion[] }
export type ScanSheet = {
  page: number; usn: string | null; usn_confidence: Num
  marks: Record<string, { value: Num; confidence: Num }>; absent: boolean
}
export type ScanResult = { paper: { parts: ScanPart[] }; sheets: ScanSheet[]; warnings: string[] }
export type MarkCorrection = { usn: string; q_no: string; marks: string | null; absent: boolean }

// ---------- EL ----------
export type ElRow = { usn: string; name: string; marks: Num; absent: boolean }
export type El = { el_max: Num; locked: boolean; locked_at: string | null; rows: ElRow[] }

// ---------- step 6: results ----------
export type LikelyCause = { course_code: string; co_number: number; statement: string; correlation: Num; n: number; rank: number }
export type ResultCo = {
  co_id: number; co_number: number; statement: string; bloom_level: number; students: number
  pct_attained: Num; level: number; target: Num; met: boolean; likely_causes: LikelyCause[]
}
export type ResultPo = { po_id: number; code: string; type: string; attainment: Num; target: Num; met: boolean; statement?: string }
export type MapEntry = { co_number: number; code: string; strength: number }
export type Results = { computed: boolean; computed_at: string | null; rules: Rules; cos: ResultCo[]; pos: ResultPo[]; map: MapEntry[] }
export type WhatIf = {
  cos: { co_number: number; official_level: Num; whatif_level: Num; official_pct: Num; whatif_pct: Num }[]
  pos: { code: string; official: Num; whatif: Num }[]
}

// ---------- step 7: students ----------
export type EarlyWarning = { computed_at: string | null; stage: string | null; flagged: number }
export type StudentRow = {
  /** Each CIE as marks out of its maximum (quiz + test, e.g. 47 of 60); null when not written yet. */
  usn: string; name: string; cie: Record<string, { got: Num; max: Num; pct: Num } | null>; dropped_cies: number[]
  el: Num; el_max: Num; see: Num; see_max: Num; total: Num; out_of: Num
  weak_cos: number[]; risk_cos: { co_number: number; probability: Num }[]
}
export type StudentsView = { rows: StudentRow[]; early_warning: EarlyWarning | null }
export type StudentDetail = {
  usn: string; name: string
  cos: {
    co_number: number; pct: Num; met: boolean
    missed_questions: { paper: string; q_no: string; got: Num; max: Num }[]
    weak_prerequisites: { course_code: string; co_number: number; earlier_pct: Num; below: boolean }[]
  }[]
  // The contract leaves the early-warning entries open; read defensively.
  risk: { co_number?: number; probability?: Num; reasons?: unknown }[]
}

// ---------- how the system works ----------
export type SchemaGroup = 'structure' | 'outcomes' | 'marks' | 'results' | 'innovation' | 'integrity'
export type SchemaColumn = { name: string; type: string; pk: boolean; fk: string | null; nullable: boolean }
export type SchemaTable = { name: string; group: SchemaGroup | string; columns: SchemaColumn[]; rows: number }
export type SchemaRel = { from: string; to: string; label: string; cardinality: string }
export type Schema = { tables: SchemaTable[]; relationships: SchemaRel[] }
export type ActivityStep = { kind: string; name: string; table: string; runs: number; detail: unknown }
export type ActivityChange = {
  table: string; op: string; rows: number
  sample: { key: unknown; before: Record<string, unknown> | null; after: Record<string, unknown> | null } | null
  chain_seq: number | null; chain_hash: string | null
}
export type Activity = { txid: number; ts: string; action: string; detail: unknown; steps: ActivityStep[]; changes: ActivityChange[] }
export type AuditCheck = {
  ok: boolean; checked: number; head: { seq: number; hash: string } | null
  anchors: { seq: number; head_hash: string; anchored_at: string }[]; pending: number; first_bad_seq: number | null
}
export type TriggerInfo = { name: string; table: string; timing: string; events: string | string[]; purpose: string }
