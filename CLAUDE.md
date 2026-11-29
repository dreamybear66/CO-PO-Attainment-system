# CO-PO Attainment Management System

DBMS (CD252IA) project, Dept. of ISE, RVCE — Team 2. PostgreSQL + MongoDB system for faculty
members only: a faculty member sets up a course's COs, CO-PO map and class list, scans each
sitting's answer sheets (OCR suggests, the teacher confirms), locks the marks, computes Course
Outcome (CO) and Program Outcome (PO) attainment from question-wise marks, sees weak and at-risk
students and downloads the course file. It is not an NBA/NAAC accreditation tool.

- Design of 29 Nov 2026 (from the guide-signed synopsis, SRS and ER diagram): faculty-only logins,
  no surveys or indirect attainment, EVALUATION register (quiz/test per CIE), fixed versioned rules,
  self-unlock with a reason, and a "How the system works" page for evaluators.
- Product requirements: PRD (Claude Doc) — https://claude.ai/artifact/G8HdvxVTjQ47XZ6AeEhard
  (written before the 29 Nov redesign; where they differ, this file and `docs/api.md` win)
- API contract: [docs/api.md](docs/api.md) · Build plan: [implementation.md](implementation.md)

## Git workflow

- Commit early and often: one small, logical change per commit, so the history explains how the
  project was built. Prefer many small commits over one large one.
- One branch per feature, not per PR. Keep working on (and opening follow-up PRs from) the existing
  branch for that feature; create a new branch only when starting a different feature.
- Never commit directly to `main`; changes land through a PR.
- Branch names: `<type>/<feature>` (e.g. `docs/project-planning`, `feat/attainment-engine`).
- Commit messages: Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`).
- Keep the docs in step: every commit that changes behaviour, scope, tests or status also updates
  the md files it affects (README.md, implementation.md, docs/*.md, nlp.md) in that same commit.
- No AI attribution in commits or PRs (no `Co-Authored-By` trailer, no "Generated with" footer).
- Identity: commit as the `dreamybear66` GitHub account — repo-local git config
  `user.name = krrish97`, `user.email = krrishagarwal.is24@rvce.edu.in` — and keep `gh` switched
  to `dreamybear66` (`gh auth switch -u dreamybear66`) before pushing or opening PRs.

## Scope guardrails

- Goal: less manual work for teachers. Accreditation reports (NBA SAR / NAAC SSR) are not a goal.
- Novelties: answer-sheet OCR, early-warning prediction and root-cause analysis. The what-if
  simulator, versioned rules and audit log are supporting features.
- Users: faculty members only. No student, HOD, coordinator or admin logins.
- Faculty screens show only what a teacher needs; how the software is built (tables, triggers,
  hashes, tech stack) appears only on the "How the system works" page.
- Free tools only: local OCR. No paid API (cloud OCR or vision) without asking first.
- OCR and prediction only suggest: no OCR-read value is saved until the teacher confirms it, and
  early-warning output never changes official attainment.
- No surveys, no CSV marks upload, no trends or improvement-action screens (removed 29 Nov 2026).
- Calculation rules are fixed for faculty (read-only), versioned in `attainment_config`.
- SAP / ERP export is deferred — do not build it unless asked.
- Synthetic data only; never commit real student marks or real answer-sheet scans.
- Thresholds, targets and weights are data in `attainment_config`, never hard-coded.
