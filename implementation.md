# Implementation Plan

How the CO-PO Attainment Management System gets built. Requirement IDs (FR-x, NFR-x) and suggested
changes (S1–S13) refer to the [PRD](https://claude.ai/artifact/G8HdvxVTjQ47XZ6AeEhard).

## Progress (29 Nov 2026)

On 29 Nov 2026 the system was redesigned for faculty members only, from the guide-signed synopsis,
SRS and ER diagram (decisions R-F1 to R-F12 below): the schema was rebuilt as 7 migrations
(31 tables), the API and web app were rewritten around an 8-step class page, and 111 tests pass.
Several features of the earlier phases were removed then (surveys and Google Forms, indirect
attainment, improvement actions, trends and heatmaps, programme analytics, the landing page, the
HOD, coordinator and student logins, unlock approvals); the phase sections below keep their history
and say what was removed. Before that: on 28 Nov the flow was simplified (F1-F11); on 23 Nov the
project was rescoped from accreditation support to automating teachers' CO-PO work (R1-R8), which
added phases 7-10.

| Phase | Status | Branch · PR | Output |
| --- | --- | --- | --- |
| Planning | Merged | `docs/project-planning` · #1 | PRD, this plan, CLAUDE.md |
| 1 — Schema and constraints | Merged; schema rebuilt 29 Nov | `feat/schema` · #2 | 29 tables, ER diagram, CHECK/EXCLUDE constraints |
| 2 — Synthetic data | Merged; regenerated 29 Nov | `feat/datagen` · #3 | 556,800 marks, 1,440 students, 280 offerings, worked-example fixture |
| 3 — Attainment engine | Merged | `feat/attainment-engine` · #4 | Triggers, `sp_compute_attainment`, matches the worked example exactly |
| 4 — MongoDB, ETL, audit | Merged; surveys and ETL removed 29 Nov | `feat/mongo-audit` · #5 | 11,965 surveys, ETL, 573,223 audit records chained and verified |
| 5 — Innovation features | Merged | `feat/innovation` · #6 | Root cause (planted cause ranks 1st, decoy excluded), what-if, versioned rules |
| 6 — API, UI, security | Merged; rewritten 29 Nov | `feat/web-app` · #7 | RLS on 17 tables, FastAPI, React app, demo script, test report |
| NLP plan | Merged; not applicable since 29 Nov | `docs/nlp-plan` · #8 | [nlp.md](nlp.md), a proposal only (built on survey comments, now removed) |
| Rescope | Merged | `docs/rescope` · #9 | PRD, CLAUDE.md, README and this plan updated for teacher automation |
| UI motion | Merged | `feat/ui-motion` · #10 | Motion/GSAP animation layer, animated sign-in |
| Landing page | Merged; removed 29 Nov | `feat/landing-page` · #11, `feat/landing-polish` · #16 | Product page at `/` for signed-out visitors |
| 7 — Answer-sheet OCR | Merged | `feat/answer-sheet-ocr` · #12 | See [Phase 7](#phase-7--answer-sheet-ocr-novelty) |
| 8 — Google Forms surveys | Merged; removed 29 Nov | `feat/google-forms-surveys` · #13 | See [Phase 8](#phase-8--google-forms-surveys-and-whatsapp-sharing) |
| 9 — Weak students, early warning | Merged | `feat/early-warning` · #14 | See [Phase 9](#phase-9--weak-student-lists-and-early-warning-novelty) |
| 10 — Course-file PDF | Merged | `feat/course-file` · #15 | See [Phase 10](#phase-10--course-file-pdf) |
| Combined paper, no CSV | Merged | `feat/ocr-combined-paper` · #17 | One scanned PDF per sitting (Part A quiz + Part B test), 20-row cover page, typed EL marks, CSV upload removed; decisions M1-M6 |
| Scan review fixes | Merged | `fix/scan-review-save` · #18 | Save bar kept in view on the scan review; Bloom field re-read so no question line is dropped |
| Simple flow | PR open | `feat/simple-flow` · #19 | CIE 3, best 2 of 3 CIEs per student (CO scores and final total), single-mark EL outside CO attainment, weights 30/20/50, final marks, root cause per student, semester picker; what-if, trends, actions and rule versions hidden; Root cause tab removed, simpler Attainment and Students tabs without calculation notes, class-like demo data and samples. Decisions F1-F11 |
| Faculty redesign (29 Nov 2026) | Merged into `main` (pushed directly, 29 Nov 2026) | `feat/faculty-redesign` (on top of `feat/simple-flow`) | Faculty-only logins; 7 migrations, 31 tables (EVALUATION register, `unlock_log`); 8-step class page; How the system works page (live ER diagram, activity feed with replay, audit check); new demo data; 111 tests. Decisions R-F1 to R-F12 |

## Pending

**Needs action**
- [x] Merge `feat/simple-flow` (#19) and `feat/faculty-redesign` into `main`: done 29 Nov 2026 by a direct merge and push to `main`, as the user asked (PR #19 is closed by it).
- [ ] Re-measure [docs/explain/report.md](docs/explain/report.md) on the new schema: it was measured
  on the old dataset (offering 200, which the new demo data does not have; run
  `python -m scripts.explain_report --offering N`).

**Decided** (former open questions, 29 Nov 2026)
- [x] Early-warning goal: at least 60 % recall and 60 % precision. Cut-off `ew_flag_prob` = 0.35:
  after CIE 1, recall 66.3 % and precision 66.4 %; after CIE 2, 75.8 % and 71.1 %
  ([docs/early-warning-evaluation.md](docs/early-warning-evaluation.md)).
- [x] Question paper and cover-page layout: no real answer-sheet layout exists, so the synthetic
  RVCE-style paper (Part A - Quiz, Part B - Test) and the 20-row cover page are used.
- [x] Course-file PDF: the college has no template; a presentable layout was designed
  (`api/services/course_file.py`).
- [x] OCR accuracy target: the current accuracy is accepted
  ([docs/ocr-evaluation.md](docs/ocr-evaluation.md)).
- [x] Who owns the Google Cloud project (decided 23 Nov 2026). Superseded: Google Forms surveys were
  removed on 29 Nov 2026, so no Google Cloud project is needed.
- [x] ~~Create the Google Cloud project and its OAuth client~~: superseded, surveys removed (R-F4).

**Still open**
- [ ] Final report: format and template from the course.

**Later (deferred on purpose)**
- [x] ~~NLP on survey comments ([nlp.md](nlp.md))~~: superseded, there are no surveys (R-F4).
- [ ] Per-course component weights: add a nullable `course_id` to `config_component_weight`. This is
  a data and lookup change only; every course uses one scheme.
- [ ] Real course catalogue (course titles, CO statements, CO-PO mappings). The demo values are
  invented; real student marks must never be committed.
- [ ] SAP / ERP export of results: out of scope.

## Stack (as built, 29 Nov 2026)

| Layer | Choice |
| --- | --- |
| Relational DB | PostgreSQL 16 (PL/pgSQL triggers and procedures, RLS, views, recursive CTEs, `corr()`) |
| NoSQL DB | MongoDB 8 (hash-chained audit log) |
| Backend | Python 3.11, FastAPI, psycopg 3 + pool, pymongo, bcrypt, PyJWT |
| OCR and prediction | Tesseract 5, OpenCV, PyMuPDF, scikit-learn (digit model, early warning) |
| Frontend | React 18 + TypeScript (Vite), Motion, GSAP |
| Jobs | APScheduler (audit writer, verifier, daily anchor) |
| Test data | Python generator (NumPy), fixed seed |
| Tests | pytest (API + SQL) against `copo_test`, SQL fixture for the worked example |

## Repository layout (as built, 29 Nov 2026)

```
db/
  migrations/        001_structure … 007_security (tables, integrity triggers, scores, engine,
                     root cause, audit and activity feed, RLS and indexes)
  seed/              worked-example fixture
api/                 FastAPI app (routers, services, ocr, jobs)
web/                 React + TypeScript app
datagen/             demo data generator, OCR sample scans, root-cause scenario
scripts/             setup_db, migrate, demo, train_digits, evaluate_*, explain_report
tests/               pytest suites
docs/                API contract, ER diagram, test report, evaluations, EXPLAIN ANALYZE report
```

## Decisions (2 Nov 2026)

Settled in PRD Section 10; the phases below already apply them.

| # | Decision |
| --- | --- |
| S1 | Weights stored as percentages: `direct_weight + indirect_weight = 100`; final = `(dw × direct + iw × indirect) / 100` |
| S5 | CIE/SEE by weighted marks, one direct level per CO. Final mark = (CIE 100 + SEE 100) / 2, so component weights are CIE theory 20, CIE quiz 10, EL 20, SEE 50 |
| S5 | Same scheme for every course in v1; per-course schemes later (keep the weights in data so this is a data change, not a code change) |
| S6 | Absent student scores 0 |
| S10 | Programme-level PO = plain average of offering-level PO values |
| S11 | Student role included, limited to own rows by RLS |
| RC | Root-cause depth penalty: path strength × 0.8 for each level beyond the first (`rc_depth_decay`); see [docs/root-cause-evaluation.md](docs/root-cause-evaluation.md) |

Later superseded: S1 (no indirect attainment since R-F4), S5's weights (F3, R-F8), S10 (programme
analytics removed, R-F5) and S11 (no student logins, R-F1).

## Decisions (23 Nov 2026) — rescope

Recorded in PRD Section 10 as R1–R8; phases 7–10 below apply them.

| # | Decision |
| --- | --- |
| R1 | Purpose: automate teachers' CO-PO work. It is not an accreditation tool; accreditation reports are not a goal |
| R2 | Novelties: answer-sheet OCR, early-warning prediction, root-cause analysis. What-if, versioned rules and the audit log stay as supporting features |
| R3 | The coordinator role is called Programme coordinator; same rights (`copo_coordinator`) |
| R4 | Surveys are real Google Forms created through the Forms API, shared with a WhatsApp share button (no paid sending) |
| R5 | The form asks college email, USN, name and phone; these match the student, then only a hashed USN is stored |
| R6 | OCR: one PDF per assessment (page 1 question paper, then each student's cover-page marks table); free local OCR; the teacher confirms every value. Superseded by M2: one PDF per sitting |
| R7 | Early warning: logistic regression trained on earlier offerings, re-run after each locked CIE |
| R8 | Course file is generated as a PDF |

Later superseded: R3 (no coordinator login, R-F1), R4 and R5 (no surveys, R-F4).

## Decisions (23 Nov 2026) — marks entry and the combined question paper

| # | Decision |
| --- | --- |
| M1 | The CSV marks upload (upload endpoint, template endpoint, buttons) is removed. CIE tests, quizzes and the SEE are entered by scanning; experiential learning is typed in the app. One validated save path (`api/services/marks.py`) serves both |
| M2 | One scanned PDF per sitting, picked by the teacher: CIE 1, CIE 2 or SEE. A CIE paper has "Part A - Quiz" and "Part B - Test" headings, numbered on across parts; an SEE paper has no Part A |
| M3 | The cover page has 20 mark rows (two columns of ten); every sheet carries the marks of both parts, each in the row of its paper number |
| M4 | CIE n fills `Quiz n` (Part A, CIE_QUIZ) and `CIE Test n` (Part B, CIE_THEORY); the SEE fills `SEE`. A missing assessment is created from the paper with max marks = the part's sum. Within each assessment the questions are renumbered from Q1 in paper order (chosen over keeping the paper numbers, so every assessment reads Q1.. as the demo data and typed marks do) |
| M5 | EL marks are typed into a per-student table (`PUT /api/assessments/{id}/marks`, all or nothing, row errors returned); an EL assessment is added on the Marks tab with its questions |
| M6 | Confirming scanned marks only saves them; locking and computing stay separate, manual steps |

## Decisions (28 Nov 2026) — the simple flow

Made by the user to keep the app simple for the demo; `feat/simple-flow` builds them.

| # | Decision |
| --- | --- |
| F1 | Experiential learning (EL) is one final mark per student: the teacher types its maximum, then each student's mark (AB = 0). It is not part of CO or PO attainment, only of the final total. Stored as an EL assessment with one question Q1 = its maximum and no CO tag (CP017 refuses one) |
| F2 | CIE 3 is scanned like CIE 1 and 2: Part A fills `Quiz 3`, Part B `CIE Test 3`. Each quiz and test carries `assessment.cie_no` (migration 013) |
| F3 | CO score weights: CIE test 30, quiz 20, SEE 50, no EL (data in `config_component_weight`) |
| F4 | Best 2 of 3 CIEs per student, by (quiz n + test n) percentage, ties to the earlier CIE. The dropped CIE's marks leave that student's CO scores (in `student_component_co_pct`, so attainment, root cause, weak-student lists, early-warning labels and the course file all follow) and the final total. Final total out of 100 = best-two CIE average × 30 + EL × 20 + SEE × 50; the count and the split are rules in `attainment_config` |
| F5 | Hidden from the screens, not deleted: the What-if tab, the Trends page, the Improvement actions page and the rule-versions section of Settings |
| F6 | The Offerings list has a semester picker (1-8, over the course catalogue), defaulting to a semester with current-year offerings for the login |
| F7 | The Students tab adds each student's final marks and a root cause per weak student: missed COs, the questions that cost the most marks, and weak prerequisite COs (`fn_student_root_cause`) |
| F8 | (follow-up) The Root cause tab is removed; root cause per student stays on the Students tab. The Attainment tab keeps COs met, CO attainment, a plain PO attainment list and improvement actions; the Rules used card, the CO-PO matrix and the direct/survey table are gone |
| F9 | (follow-up) The Students tab has three views: Final marks, Weak students (filter by CO) and Early warning |
| F10 | (follow-up) No text on any tab explains how a figure is calculated or how a step works; status and error messages stay |
| F11 | (follow-up) Demo data looks like a real class: a section at about levels 3, 3, 3, 2, 2 with about 20 weak students (strong students strong in most COs, units 4-5 harder); the scan samples use Computer Networks questions and differ per CIE |

F5's hidden screens (trends, actions) were removed outright on 29 Nov (R-F5); the what-if came back
as a panel on Results.

## Decisions (29 Nov 2026) — faculty redesign

Decided with the user from the guide-signed synopsis, SRS and ER diagram; `feat/faculty-redesign`
builds them. Where they differ from earlier decisions, these win.

| # | Decision |
| --- | --- |
| R-F1 | Faculty-only: one login per faculty member (demo: `kavitha`, `rahul`, `sneha`, `arjun`, password `DEMO_PASSWORD`). No HOD/admin, coordinator or student logins. Supersedes S11 and R3 |
| R-F2 | No unlock approvals: a faculty member unlocks their own marks with a reason (5+ characters), recorded in `unlock_log` and the audit log; unlocking clears the class's results |
| R-F3 | Schema rebuilt as 7 migrations (`001_structure` … `007_security`), 31 tables. Guide's ER changes: PROGRAM–ADMITS–STUDENT removed (students reach courses only through `enrollment`); SCORES replaced by an EVALUATION register (per student and CIE: quiz and test totals, kept by a trigger) while question-wise marks stay for CO attainment; the single EL mark and the SEE total sit on `enrollment` |
| R-F4 | No surveys, Google Forms or indirect attainment: a CO's level comes from marks only (supersedes S1, R4, R5 and phase 8) |
| R-F5 | No CSV upload (OCR only, as M1), no trends or heatmap views, no improvement actions, no programme analytics, no landing page |
| R-F6 | UI: Sign in → My classes (cards with an 8-step progress strip) → class page with numbered steps: 1 Setup (COs, CO-PO map, pasted class list), 2-4 CIE 1-3 (scan PDF → review → save → lock, unlock with a reason), 5 SEE + EL, 6 Results (CO/PO attainment, likely reasons for COs below target, what-if), 7 Students (final marks, weak in a CO, at risk, per-student detail), 8 Course file (PDF) |
| R-F7 | A separate "How the system works" page for evaluators: live ER diagram and an activity feed showing, for each faculty action, the tables touched, triggers and procedures run, rows changed and the audit-log entry, with replay; plus an audit-log check. Faculty screens show no tables or triggers |
| R-F8 | Rules are fixed for faculty (read-only), versioned in `attainment_config`: target 60 %, levels 70 / 60 / 50 % of the class, CO and PO target 2.0, CO weights quiz 20 / test 30 / SEE 50, final marks best 2 of 3 CIEs 30 + EL 20 + SEE 50 |
| R-F9 | Early-warning goal: at least 60 % recall and 60 % precision; cut-off `ew_flag_prob` = 0.35 (after CIE 1: 66.3 % / 66.4 %; after CIE 2: 75.8 % / 71.1 %) |
| R-F10 | No real answer-sheet layout exists: the synthetic RVCE-style question paper and the 20-row cover page are used; the current OCR accuracy is accepted |
| R-F11 | The course file has no college template; a presentable layout was designed |
| R-F12 | Demo data: one department, 4 faculty, 357 students, 10 courses, 60 classes (2023-24 to 2026-27). Presenter `kavitha`; planted root cause IS352IA DBMS 2026-27 section A CO3 (level 0) → MA231TC Discrete Mathematics CO2 (r = 0.75, n = 60); live scan PDFs in `samples/` (git-ignored, rebuilt by the generator): IS352IA-B CIE 3 and SEE, IS354TA-A CIE 1-3 and SEE |

## Phase 1 — Schema and constraints (week 1) · Member A · ✅ done

Output: approved ER diagram and DDL. Rebuilt on 29 Nov 2026 (R-F3) as 31 tables: student logins,
`unlock_request`, `indirect_attainment`, `improvement_action` and the dashboard views are gone;
`evaluation` and `unlock_log` are new. Current schema: [docs/er-diagram.md](docs/er-diagram.md).

1. ER diagram in `docs/` covering the 25 PRD tables plus the additions below.
2. `db/migrations/001_schema.sql` — all tables with PKs and FKs (FR-1.x, FR-2.x, FR-3.1, FR-4.1).
3. Single-table CHECKs in `001_schema.sql`: CO-PO and dependency strength 1–3; marks ≥ 0;
   `direct_weight + indirect_weight = 100` (NFR-1, S1); range domains for percentages and levels.
   Rules that need another table — marks ≤ the question maximum and the component-weight sum —
   are triggers and ship with Phase 3 (`002_integrity.sql`).
4. Schema additions from the PRD:
   - `attainment_config`: `co_target_level`, `po_target_level` (S2).
   - `config_component_weight (config_id FK, component, weight_pct)`; the deferred trigger that the
     weights of one config sum to 100 ships in Phase 3. v1 seed: `CIE_THEORY` 20, `CIE_QUIZ` 10,
     `EL` 20, `SEE` 50 (S5).
     A nullable `course_id` can be added later for per-course schemes.
   - `assessment.type` restricted to those four components; several assessments of one type (e.g. two
     CIE theory tests) are pooled within the component.
   - `student_question_mark`: `is_absent` flag, `marks_obtained` nullable when absent; scored as 0 (S6).
   - `app_user`: nullable `usn` FK for student logins; CHECK that faculty users have `faculty_id` and
     student users have `usn` (S11).
   - `whatif_scenario`: split `direct_weight` / `indirect_weight`, add `co_target_level` (S4).
   - `whatif_po_result (scenario_id, po_id, attainment)` (S3).
   - `unlock_request (request_id, assessment_id, requested_by, approved_by, reason, ts)` (S7).
   - `audit_outbox` (S8).
5. Unique constraints: `enrollment (offering_id, usn)`; `co_po_map (co_id, po_id)`.

## Phase 2 — Synthetic data (week 2) · Member B · ✅ done

Output: database with 500k+ mark rows. Regenerated on 29 Nov 2026 (R-F12) at demo size: 357
students, 60 classes, about 140,000 question-wise marks, no surveys (`datagen/catalog.py`).

1. `datagen/` produces departments → programmes → courses (with prerequisites) → offerings over
   3+ academic years → students, enrolments, assessments, questions, marks. Each offering gets CIE
   theory tests, quizzes, an EL assessment and a SEE; a small share of absences.
2. Planted weakness: one upstream CO lowered for a cohort, the dependent CO lowered for the same
   students, plus an unrelated decoy CO (for the FR-6.2 tests).
3. Survey documents into MongoDB with `respondent_hash`, one per (respondent, offering, survey_type) (S12).
4. Deterministic seed so test runs are reproducible.
5. `db/seed/worked_example.sql` — the exact 60-student, 3-CO case from PRD Section 5.

## Phase 3 — Attainment engine (weeks 3–4) · Member A · ✅ done

Output: engine that matches the worked example to two decimals. Since 29 Nov 2026 the engine has
no indirect level and creates no improvement actions (steps 5.4, 5.5 and 5.8 below are history); the
worked example now gives CO levels 3 / 2 / 0 at 80 / 65 / 45 %, PO1 2.17, PO2 1.20.

1. Trigger `mark_guard` (`trg_check_mark`): reject marks outside 0..max and any write to a locked
   assessment; emit an audit row (FR-3.3, FR-3.5).
2. Deferred constraint trigger: per-question CO weights sum to 1 (FR-3.2).
3. Trigger on `co_dependency`: reject cycles and prereq COs outside the course-prerequisite graph (FR-2.3, S9).
4. Views for the student CO score (PRD Section 5, steps 1–2):
   - `student_component_co_pct` — per (usn, offering, CO, component): weighted marks ÷ weighted max
     × 100, absent marks counted as 0.
   - `student_co_score` — Σ(weight_pct × component %) ÷ Σ weight_pct over the components that test the
     CO, weights from `config_component_weight`.
5. `sp_compute_attainment(p_offering_id, p_config_id, p_persist)`:
   1. `SELECT ... FOR UPDATE` on the offering (NFR-3).
   2. Raise if any assessment is unlocked (FR-4.3).
   3. Direct level per CO from config thresholds.
   4. Indirect level from `indirect_attainment.pct_favourable` with the same thresholds (0 if no
      survey), so a what-if scenario's thresholds apply to it too.
   5. Final level = `(direct_weight × direct + indirect_weight × indirect) / 100`.
   6. PO per offering from `co_po_map` strengths.
   7. `p_persist` → write `co_attainment` / `po_attainment` and refresh views; else write
      `whatif_result` / `whatif_po_result` only (NFR-8).
   8. Insert `improvement_action` for each CO below `co_target_level` (FR-4.4).
6. Programme-level PO = plain average of offering-level PO values (FR-4.5).
7. Indexes: `student_question_mark(question_id)`, `question_co_map(co_id)` and FK-join indexes;
   `enrollment(offering_id)` is already covered by the UNIQUE `(offering_id, usn)` index. Record
   EXPLAIN ANALYZE before/after in `docs/explain/report.md` (NFR-7).
8. Tests: worked example → CO 3.00 / 2.20 / 0.40, PO1 2.30, PO2 1.48; component weighting → a student
   at 70 / 80 / 90 / 60 % (theory / quiz / EL / SEE) scores 70.0%, and 68.9% when no quiz question
   tests the CO.

## Phase 4 — MongoDB, ETL and audit chain (week 5) · Member B · ✅ done

Output: integrated NoSQL layer. Since 29 Nov 2026 (R-F4) the surveys, the ETL and
`indirect_attainment` are removed; MongoDB holds only the audit chain (steps 4-5).

1. Collections `survey_responses` (unique index per S12) and `audit_log`.
2. API reference checks: `offering_id`, `co_id` must exist in PostgreSQL before a survey insert (FR-5.1).
3. Nightly ETL: % rating ≥ the rule version's `favourable_rating` (default 4) per (offering, CO) →
   upsert `indirect_attainment`; the engine derives the level from that % (FR-5.2). Groups without
   responses are removed, and offerings with official results whose survey input changed are
   recomputed.
4. Audit: DB triggers write to `audit_outbox` in the same transaction; a worker moves rows to
   `audit_log` with `hash = SHA256(prev_hash + canonical JSON)` and marks them sent (S8).
5. Daily job copies the chain head into `audit_anchor`; verifier recomputes the chain and reports the
   first broken `seq` (FR-7.2, NFR-6).

## Phase 5 — Innovation features (week 6) · Member A (SQL), Member B (API) · ✅ done

Output: root-cause report, what-if simulator, versioned rules. Since 29 Nov 2026 root cause shows as
"likely reasons" on Results and per student on Students; the pre-filled improvement action (step 2)
is gone with the actions (R-F5).

1. Root-cause query: recursive CTE over `co_dependency` to depth 3, `corr()` on `student_co_score`
   for the same students, rank by `path_strength × r`; `n` and `r` thresholds from config (FR-6.2).
2. Pre-fill an `improvement_action` from the top-ranked cause; UI labels output as correlational.
3. What-if API: create `whatif_scenario`, call the procedure with `p_persist = false`, return CO and
   PO baseline vs scenario (FR-6.3).
4. Versioned rules: lookup of the config valid for an offering's academic year; re-run test (NFR-4).

## Phase 6 — API, UI, security, demo (week 7) · Member B (UI), both (tests) · ✅ done except step 5's final report

Output: demo-ready system. Rewritten on 29 Nov 2026 (R-F1, R-F6, R-F7): one role, `copo_faculty`,
with RLS limiting each teacher to their own classes; the admin, coordinator and student roles, unlock
requests, the heatmap and trend screens are gone. Current API: [docs/api.md](docs/api.md).

1. Auth: bcrypt hashes in `app_user`; each request sets `app.faculty_id` (faculty) or `app.usn`
   (student) (FR-7.1).
2. PostgreSQL roles (admin, faculty, coordinator, student) with GRANTs; RLS policies on marks,
   attainment and survey-derived tables (NFR-5). Student policy: own `enrollment` rows only, read-only;
   student screen shows own CO-wise scores.
3. Screens: marks entry with row errors (CSV upload until 23 Nov 2026; now scanned sheets and typed
   EL marks, see Phase 7), lock/unlock request, compute, CO-PO heatmap, CO trend,
   weakest-CO ranking, root-cause report, what-if side-by-side, audit verification.
4. Run the full PRD Section 8 test suite; record results in `docs/test-report.md`. ✅
5. Demo script (`scripts/demo.py`) ✅ and final report (pending, see [Pending](#pending)).

## Phase 7 — Answer-sheet OCR (novelty)

Status: built on `feat/answer-sheet-ocr` (merged, #12); reworked on `feat/ocr-combined-paper` for
one PDF per sitting with both parts (decisions M1-M6 above). Accuracy in
[docs/ocr-evaluation.md](docs/ocr-evaluation.md), accepted on 29 Nov 2026 (R-F10). Since the faculty
redesign the endpoints are `POST /api/offerings/{id}/sittings/{cie1|cie2|cie3|see}/scan` and
`.../save` ([docs/api.md](docs/api.md)), the parts are `Quiz n` and `Test n`, and questions keep the
numbers printed on the paper; the step-by-step text below describes the build of 23 Nov.

Output: a teacher uploads one PDF and gets the question paper and every student's marks, ready to
confirm. FR-3.7–3.9, NFR-10.

1. Upload endpoint for one PDF per sitting (CIE 1, CIE 2 or SEE, picked by the teacher); split it
   into page images (local, no outside service).
2. Page 1 (question paper, printed): OCR with Tesseract, parse each question's number, max marks,
   CO and Bloom level into draft `assessment_question` and `question_co_map` rows
   (`api/ocr/paper.py`). The page is enlarged and binarised first, and the short codes at the end
   of each line are taken by position and repaired for OCR confusions (i/l/I for 1, O for 0).
   A question line whose Bloom field does not parse (Tesseract can read a clear "L1" as "14"
   inside the line) has that one word read again on its own, so the question is not dropped.
   A CIE paper holds both parts: questions under a "Part A - Quiz" heading and under a "Part B -
   Test" heading (numbered on across parts) are tagged with their part; the heading is matched
   loosely ("PartA", "Part A: Quiz", "Part 8").
3. Pages 2+ (answer-sheet cover pages): locate the printed marks table, read the USN and each
   handwritten per-question mark with a handwritten-digit model; keep a confidence per value.
   The model is an MLP trained on MNIST's first 60,000 digits (`scripts/train_digits.py`,
   98.2 % on the 10,000 held-out digits); the cover-page layout is in `api/ocr/layout.py`:
   20 mark rows (Q1-Q10 and Q11-Q20 in two columns), one per question number on the paper, and
   only the rows of the paper's questions are read.
   The corner squares straighten each scan (`api/ocr/sheet.py`). Values are not read digit by
   digit but chosen (`api/ocr/reader.py`): each mark is the value 0..its maximum that best explains
   the digit probabilities, and USNs are paired with enrolled students so that the whole PDF has the
   highest likelihood and no student gets two sheets (Hungarian algorithm). A value's confidence is
   its share of the probability; the total written on the sheet is checked against the sum.
4. Review screen: every value side by side with its image crop, low-confidence values highlighted;
   it scrolls into view when the scan finishes, and its Save bar (with the "I have checked" box
   and the reason Save is disabled) stays at the bottom of the screen however long the review is;
   nothing is written to the official tables until the teacher confirms. Confirmed marks go through
   the existing validation, triggers and locking. API (`api/routers/ocr.py`): `POST
   /api/offerings/{id}/scan?sitting=CIE1|CIE2|SEE` reads the PDF and returns suggestions only: the
   questions with their part and number within their assessment, both parts' marks per sheet, the
   students without a sheet and which assessments will be created or filled. `POST
   /api/offerings/{id}/scan/confirm` saves in one transaction: it creates a missing `Quiz n`, `CIE
   Test n` or `SEE` (max marks = its part's sum), saves each part's questions renumbered from Q1
   (replaced while no marks exist, only retagged after; equal CO weights; `api/services/questions.py`),
   then the marks through `api/services/marks.py`, with AB for students without a sheet who have
   no marks yet (or all of them, if the teacher opts in). Saving does not lock or compute. The PDF
   and page images are not stored. Experiential-learning marks are typed instead (`PUT
   /api/assessments/{id}/marks`, EL only); the CSV upload was removed.
5. Synthetic test PDFs (typed question paper, handwritten-style marks) generated with known values
   by `datagen/ocr_samples.py`, using MNIST's 10,000 held-out digits as handwriting; accuracy is
   reported against the target still to be agreed. `scripts/evaluate_ocr.py` writes
   [docs/ocr-evaluation.md](docs/ocr-evaluation.md): on 240 synthetic sheets of a CIE sitting (quiz Q1-Q5 and test Q6-Q11 on one
   paper), question papers and parts read exactly, 99.1 % of marks and 100 % of USNs right, and no
   wrong value left unflagged.

## Phase 8 — Google Forms surveys and WhatsApp sharing

**Removed on 29 Nov 2026 (R-F4):** no surveys, Google Forms or indirect attainment; the code, tables
and tests below are gone. Kept here as history.

Status then: built on `feat/google-forms-surveys` (merged, #13); 7 tests with Google faked.
Decided 23 Nov 2026: the Google Cloud project is on Krrish's personal account (OAuth consent
screen in Testing), each teacher connects their own Google account, responses come in by a
Fetch button and a nightly job.

Output: a teacher clicks once to create the course-exit survey and once to share it. FR-5.1, 5.3–5.5.

1. Google Cloud project + OAuth consent screen (README: Google Forms setup); each teacher connects
   their own account (`/api/google/*`); the refresh token is stored encrypted (Fernet) in
   `google_account`, visible only to its owner (migration 011).
2. Create a form per offering: college email, USN, name, phone, then one 1–5 rating per CO.
3. WhatsApp share button: a `wa.me` link with the form link and a prefilled message.
4. Pull responses through the Forms API; accept only enrolled USNs with a college email, one per
   student; store a hashed USN only (name and phone dropped) in `survey_responses`; the existing
   ETL turns them into indirect attainment.
5. Dashboard: response rate, rating distribution per CO, count yet to respond.
6. Nightly `forms` job at 01:15 (before the 01:30 ETL) fetches every form with its owner's
   connection. Code: `api/google/client.py`, `api/services/survey_forms.py`,
   `api/routers/survey_forms.py`; tests: `tests/test_survey_forms.py` (Google faked).

## Phase 9 — Weak-student lists and early warning (novelty)

Status: built on `feat/early-warning` (merged, #14); replayed on 2025-26 in
[docs/early-warning-evaluation.md](docs/early-warning-evaluation.md). Since 29 Nov 2026 the stages
are "after CIE 1" and "after CIE 2", the goal is 60 % recall and 60 % precision and the cut-off is
0.35 (R-F9); the figures in step 4 below are from the earlier dataset.

Output: teachers see which students need help, during the term. FR-6.4, FR-6.5.

1. Weak-student list per CO: students whose CO score is below `target_pct`, from `student_co_score`
   (`GET /api/offerings/{id}/students`, which also returns the latest early warning).
2. Early warning: logistic regression on the CIE components available so far, trained on
   earlier offerings of the synthetic data; re-run after each locked CIE.
   As built (`api/services/early_warning.py`): the "stage" is the locked CIE, quiz and EL
   assessments (by type and order); training uses earlier finished offerings of the same course
   with the same assessments, labelled by whether the student missed the CO's target at the end.
   Features: CO marks so far, and the student's final scores on prerequisite COs (the root-cause
   links). The whole-stage score was dropped as a feature: it overlaps the CO score and took the
   wrong sign. The flag cut-off is `attainment_config.ew_flag_prob` (default 0.5). Training runs on
   the owner connection (it reads other teachers' finished offerings); only the model leaves it.
   About 0.5 s per run on the demo data. Locking a CIE, quiz or EL re-runs it (best effort).
3. Show each flagged student with the CO, the predicted chance and the marks that drove the flag.
   Advisory only; it never changes official attainment.
4. Evaluate on held-out offerings after CIE-1 and CIE-2 against the recall/precision target still
   to be agreed. `scripts/evaluate_early_warning.py` replays the 64 finished 2025-26 offerings
   ([docs/early-warning-evaluation.md](docs/early-warning-evaluation.md)): AUC 0.79 after CIE Test 1
   and 0.94 after both tests and quizzes; at the 0.5 cut-off, 78 % of flags are right but 35 % of
   the students who end below target are flagged after CIE Test 1 (69 % at a 0.3 cut-off).

## Phase 10 — Course-file PDF

Status: built on `feat/course-file` (merged, #15). The college has no template (R-F11); since
29 Nov 2026 the sections are: how the levels are worked out, course outcomes, CO-PO map, CO and PO
attainment, COs below target with likely reasons, and a summary of the final marks (no survey or
improvement actions).

Output: a PDF course file per offering. FR-6.6.

1. Sections (to confirm, or a college template): CO and PO attainment tables, charts, weak COs,
   root-cause findings, improvement actions. As built (`api/services/course_file.py`, drawn with
   PyMuPDF, no new dependency): rules used, assessments, CO attainment table and chart, course-exit
   survey, PO attainment table and chart, COs below target with students below target and likely
   upstream causes, improvement actions; page numbers, headers repeat across pages.
   `GET /api/offerings/{id}/course-file.pdf` (any staff role that can see the offering).
2. Every number comes from the database; a test checks the worked-example offering's PDF against it
   (`tests/test_course_file.py`).

## As built vs plan (2 Nov 2026)

Where the build differs from the plan above. History: the survey and Google sign-in rows describe
features removed on 29 Nov 2026 (R-F4), and the migration numbers are those of the old schema
(now `001_structure` … `007_security`, R-F3).

| Area | Plan | As built | Why |
| --- | --- | --- | --- |
| Migration files | `002_constraints.sql`, separate `functions/` and `views/` folders | CHECKs in `001_schema.sql`; triggers in `002_integrity.sql`; views, procedures and RLS in numbered migrations 003–009 | one ordered list to apply, reset and test against |
| Rule-version lookup | join configs by date range | `LATERAL … LIMIT 1` in `v_offering_config` | the planner misestimated the range join and chose nested loops (root-cause query 855 ms → 26 ms) |
| Indexes | include `enrollment(offering_id)` | dropped | already covered by UNIQUE `(offering_id, usn)`; see `docs/explain/report.md` |
| RLS policies | per-row ownership functions | `col IN (SELECT fn_my_x())` set-returning helpers | evaluated once per query; student surveys 7.5 s → 0.05 s |
| Audit capture | `pg_notify` listener | transactional outbox (S8) + `pg_notify` wake-up | no change is lost when MongoDB or the writer is down |
| Course prerequisites | — | acyclic-graph trigger | keeps the CO-dependency check meaningful |
| UI | React + charting library | React + taste-skill `charts.js`, style `framed-sheet` | follows the taste-skill app-screen rules |
| OCR drafts | tables for OCR uploads and draft values | no new tables: the read PDF returns suggestions, the browser holds them until the teacher confirms | scans are never stored on the server; confirmed values reuse the question and marks paths and their audit |
| Marks entry | CSV upload per assessment | scanned sheets per sitting (CIE, SEE) and a typed table for EL; no CSV (M1) | teachers scan anyway; a second hand-made path only added work and errors |
| OCR unit of upload | one PDF per assessment | one PDF per sitting: the quiz and the test of a CIE share a paper and a cover page (M2-M4) | the quiz and the test are sat together; one scan instead of two |
| Assessment max marks | set when the assessment is created | follows the sum of its questions while no marks exist | lock needs them equal; the paper is the source of the maxima |
| OCR question data | question number, max marks, CO, Bloom level | adds `assessment_question.bloom_level` (migration 010) | the Bloom level was stored only per CO |
| OCR USN on the cover page | read the USN | boxes for the year and roll digits only; matched to enrolled USNs | reading handwritten branch letters needs a letter model; the digits identify a student within one offering |
| Course-file fonts | built-in PDF fonts | FiraGO (pymupdf-fonts, open licence) embedded and subset; characters it lacks shown as `?` | base-14 fonts garble symbols and non-Latin text (review of #15) |
| Early-warning features | CIE components so far | CO marks so far and prerequisite-CO scores; one model per course and stage, trained on the owner connection | the whole-stage score overlapped the CO score and took the wrong sign, which made reasons contradictory |
| Early-warning trigger | after each locked CIE | after each lock that changed a CIE, quiz or EL, as a background task once the response is sent; saves of one offering serialised by an advisory lock; also a Run button | a failed prediction must never undo a lock; re-locking must not retrain; concurrent runs must not collide (review of #14) |
| Survey sharing | WhatsApp share button | a `wa.me` link with the form link and a message filled in | free and needs no WhatsApp API; the teacher picks the group |
| Survey responses | Forms API reference checks | the form collects Google-verified emails; every response must come from the email on record for its USN (`student.email`), then goes through the in-app survey checks; only counts are kept about a fetch | a typed email let anyone answer as a classmate (review of #13); email, name and phone never stored |
| Google sign-in | signed state | signed state plus a nonce cookie of the browser that started it; creation under a per-offering lock, a half-made form deleted (`drive.file`) | OAuth login CSRF and orphan forms (review of #13) |
| OCR review threshold | setting | `attainment_config.ocr_review_confidence` (default 0.90, migration 010) | thresholds are data in the rules, not `.env` (review of #12) |
| OCR pairing and saving | rows by position; every student without a sheet saved as AB | rows by question number; unreadable pages typed in or skipped; AB only for students with no marks yet unless the teacher opts in | a missing question line shifted marks; a second PDF of the same class overwrote the first (review of #12) |
| OCR value choice | read digit by digit | marks chosen within 0..max, USNs paired across the PDF (Hungarian algorithm) | uses what is known about the paper and the class; on 240 synthetic sheets no wrong value went unflagged |

## Test map

Results of the last run: [docs/test-report.md](docs/test-report.md). The suite was rebuilt for the
faculty-only schema on 29 Nov 2026 (111 tests); the survey, improvement-action, versioned-rule,
concurrency and simple-flow test files of the old schema were removed with their features or folded
into the files below.

| Area | Location |
| --- | --- |
| Correctness | `tests/test_worked_example.py`, `tests/test_scores.py` |
| Constraints | `tests/test_constraints.py` |
| Access control | `tests/test_rls.py` (faculty A vs B), `tests/test_api.py` |
| Audit tamper | `tests/test_audit_chain.py` |
| Performance | `docs/explain/report.md` (old schema, to re-measure) |
| Root cause | `tests/test_root_cause.py`; evaluation in `docs/root-cause-evaluation.md` |
| What-if isolation | `tests/test_whatif.py` |
| Answer-sheet OCR | `tests/test_ocr.py`; accuracy in `docs/ocr-evaluation.md` |
| Early warning | `tests/test_early_warning.py`; replay in `docs/early-warning-evaluation.md` |
| Course file | `tests/test_api.py` |
| How the system works | `tests/test_system.py` |
| Demo data | `tests/test_datagen.py` |
