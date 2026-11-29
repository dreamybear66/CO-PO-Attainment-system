# ER diagram (faculty-only design, 29 Nov 2026)

31 PostgreSQL tables in six groups, plus the MongoDB collection `audit_log`. DDL:
`db/migrations/001_structure.sql`; rules as triggers in `002_integrity.sql`. The app draws the same
diagram live on the **How the system works** page (`/api/system/schema`), lighting up the tables
each faculty action touches.

Changes from the signed ER diagram (guide's notes of 2 Nov 2026 and the 29 Nov decisions):

- **PROGRAM - ADMITS - STUDENT removed.** A student reaches courses only through `enrollment`.
- **SCORES replaced by EVALUATION.** Question-wise marks (`student_question_mark`, read by OCR) stay
  for CO attainment; the new `evaluation` table is the faculty member's mark register, one row per
  student and CIE with the quiz (Q) and test (T) totals, kept in step by a trigger. The single EL
  mark and the SEE total sit on `enrollment` (`el_marks`, `see_marks`).
- **Faculty-only.** `app_user` is one login per faculty member; no student, HOD, coordinator or
  admin roles.
- **No surveys.** `indirect_attainment` and the survey collection are gone; a CO's level comes from
  marks only, so `co_attainment` has one `level` (no direct/indirect/final split).
- **No improvement actions or trend views.** `improvement_action` and the dashboard views are gone.
- **Added:** `unlock_log` (a faculty member unlocks their own marks with a reason),
  `early_warning_run` / `early_warning` (at-risk prediction), `config_component_weight`,
  `whatif_po_result`, `audit_outbox` and `db_activity` (feed for the How it works page).

| Group | Tables |
| --- | --- |
| Academic structure | department, program, faculty, app_user, student, course, course_prerequisite, course_offering, enrollment |
| Outcomes | program_outcome, course_outcome, co_po_map, co_dependency |
| Assessment and marks | assessment, assessment_question, question_co_map, student_question_mark, evaluation, unlock_log |
| Rules and results | attainment_config, config_component_weight, co_attainment, po_attainment |
| Innovation | whatif_scenario, whatif_result, whatif_po_result, early_warning_run, early_warning |
| Integrity | audit_outbox, audit_anchor, db_activity (+ MongoDB audit_log) |

```mermaid
erDiagram
    department ||--o{ program : has
    department ||--o{ faculty : employs
    faculty ||--|| app_user : "signs in as"
    program ||--o{ course : offers
    program ||--o{ program_outcome : defines
    program ||--o{ attainment_config : "is governed by"
    course ||--o{ course_prerequisite : requires
    course ||--o{ course_outcome : defines
    course ||--o{ course_offering : "offered as"
    faculty ||--o{ course_offering : teaches
    student ||--o{ enrollment : "enrols in"
    course_offering ||--o{ enrollment : has
    course_outcome ||--o{ co_po_map : "maps to"
    program_outcome ||--o{ co_po_map : "is mapped by"
    course_outcome ||--o{ co_dependency : "depends on"
    course_offering ||--o{ assessment : conducts
    assessment ||--o{ assessment_question : contains
    assessment_question ||--o{ question_co_map : tests
    course_outcome ||--o{ question_co_map : "is tested by"
    enrollment ||--o{ student_question_mark : scores
    assessment_question ||--o{ student_question_mark : "is scored in"
    enrollment ||--o{ evaluation : "is evaluated in"
    course_offering ||--o{ unlock_log : "is unlocked by"
    assessment |o--o{ unlock_log : "unlocked with reason"
    attainment_config ||--o{ config_component_weight : weights
    course_offering ||--o{ co_attainment : attains
    course_outcome ||--o{ co_attainment : "is attained"
    attainment_config ||--o{ co_attainment : "applied in"
    course_offering ||--o{ po_attainment : attains
    program_outcome ||--o{ po_attainment : "is attained"
    course_offering ||--o{ whatif_scenario : "is tried in"
    whatif_scenario ||--o{ whatif_result : produces
    whatif_scenario ||--o{ whatif_po_result : produces
    course_offering ||--o| early_warning_run : "is predicted by"
    early_warning_run ||--o{ early_warning : flags

    student {
        varchar usn PK
        text name
        int admission_year
    }
    enrollment {
        int enrollment_id PK
        int offering_id FK
        varchar usn FK
        numeric el_marks
        boolean el_absent
        numeric see_marks "kept by trigger"
    }
    assessment {
        int assessment_id PK
        int offering_id FK
        enum type "QUIZ, TEST, SEE"
        smallint cie_no
        numeric max_marks
        boolean locked
    }
    evaluation {
        int enrollment_id PK
        smallint cie_no PK
        numeric quiz_marks "Q"
        numeric test_marks "T"
    }
    unlock_log {
        int unlock_id PK
        int offering_id FK
        int assessment_id FK
        text what
        text reason
        int faculty_id FK
    }
    co_attainment {
        int offering_id PK
        int co_id PK
        int config_id FK
        numeric pct_attained
        smallint level
    }
```

## Relational schema (primary keys in bold)

- DEPARTMENT (**dept_id**, name)
- PROGRAM (**program_id**, dept_id, name, degree)
- FACULTY (**faculty_id**, dept_id, name, designation, email)
- APP_USER (**user_id**, username, password_hash, faculty_id)
- STUDENT (**usn**, name, admission_year)
- COURSE (**course_id**, code, title, credits, semester, program_id)
- COURSE_PREREQUISITE (**course_id, prereq_course_id**)
- COURSE_OFFERING (**offering_id**, course_id, academic_year, term, faculty_id, section, el_max, el_locked_at)
- ENROLLMENT (**enrollment_id**, offering_id, usn, el_marks, el_absent, see_marks)
- PROGRAM_OUTCOME (**po_id**, program_id, code, type, statement)
- COURSE_OUTCOME (**co_id**, course_id, co_number, statement, bloom_level)
- CO_PO_MAP (**co_id, po_id**, strength)
- CO_DEPENDENCY (**co_id, prereq_co_id**, strength)
- ASSESSMENT (**assessment_id**, offering_id, type, cie_no, name, max_marks, locked, locked_at)
- ASSESSMENT_QUESTION (**question_id**, assessment_id, q_no, max_marks, bloom_level)
- QUESTION_CO_MAP (**question_id, co_id**, weight)
- STUDENT_QUESTION_MARK (**enrollment_id, question_id**, marks_obtained, is_absent)
- EVALUATION (**enrollment_id, cie_no**, quiz_marks, test_marks, updated_at)
- UNLOCK_LOG (**unlock_id**, offering_id, assessment_id, what, reason, faculty_id, txid, unlocked_at)
- ATTAINMENT_CONFIG (**config_id**, program_id, target_pct, l3_pct, l2_pct, l1_pct, co_target_level, po_target_level, cie_best_of, total_cie_weight, total_el_weight, total_see_weight, rc_min_n, rc_min_r, rc_max_depth, rc_depth_decay, ew_flag_prob, ocr_review_confidence, valid_from, valid_to)
- CONFIG_COMPONENT_WEIGHT (**config_id, component**, weight_pct)
- CO_ATTAINMENT (**offering_id, co_id**, config_id, students, pct_attained, level, computed_at)
- PO_ATTAINMENT (**offering_id, po_id**, config_id, attainment, computed_at)
- WHATIF_SCENARIO (**scenario_id**, offering_id, base_config_id, created_by, name, target_pct, l3_pct, l2_pct, l1_pct, co_target_level, po_target_level, created_at)
- WHATIF_RESULT (**scenario_id, co_id**, pct_attained, level)
- WHATIF_PO_RESULT (**scenario_id, po_id**, attainment)
- EARLY_WARNING_RUN (**offering_id**, config_id, stage, model, flag_prob, computed_at)
- EARLY_WARNING (**offering_id, usn, co_id**, probability, flagged, reasons)
- AUDIT_OUTBOX (**outbox_id**, txid, ts, app_user, table_name, op, key, before, after, chain_seq, chain_hash, sent_at)
- AUDIT_ANCHOR (**anchor_id**, seq, head_hash, anchored_at)
- DB_ACTIVITY (**activity_id**, txid, ts, app_user, kind, name, table_name, detail, runs)
- MongoDB `audit_log` { seq, ts, user, table, op, key, before, after, prev_hash, hash }
