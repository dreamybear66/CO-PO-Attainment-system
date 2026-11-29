# Test report

Run on 29 Nov 2026 on `feat/faculty-redesign` (faculty-only design, 7 migrations, 31 tables):

```
.venv\Scripts\python.exe -m pytest -q -rA -p no:cacheprovider
```

**112 passed, 0 failed, 0 skipped, 0 errors** (`112 passed in 183.66s (0:03:03)`, rerun on 29 Nov 2026 after the register, form-limit and enrolment-permission fixes).
The suite runs against the separate test database
`copo_test`, which it migrates once and re-seeds with the worked example
(`db/seed/worked_example.sql`) before every test; the demo database `copo` is not touched.

Environment: Windows 11, Python 3.11.0, PostgreSQL 16.15, MongoDB 8.0.6, Tesseract 5.4.0, pytest
8.3.4, FastAPI 0.115.6, scikit-learn 1.6.0, PyMuPDF 1.25.1. The trained digit model
(`models/digits.joblib`) was present, so the real-scan OCR test ran.

## Results by file

| File | Tests | Result | What it covers |
| --- | ---: | --- | --- |
| `test_worked_example.py` | 6 | pass | The hand-worked example gives CO levels 3 / 2 / 0 at 80.00 / 65.00 / 45.00 % and PO1 2.17, PO2 1.20; a score exactly at the target counts as attained; the teacher's own compute equals the owner's; computing needs every paper locked and every CO tested. |
| `test_scores.py` | 3 | pass | Best 2 of 3 CIEs per student (ties to the earlier CIE); the dropped CIE leaves the CO score; final total out of 100 = best-two CIE average × 30 + EL × 20 + SEE × 50. |
| `test_constraints.py` | 18 | pass | Marks above the question maximum or for a student outside the class, edits to locked marks, a lock with missing marks or maxima that do not add up, an unlock without a reason (or with a short reason, a reason from another transaction, or of an unlocked paper): all refused. An unlock with a reason clears the results. EL lock and unlock; nobody joins a class with locked marks; the EVALUATION register equals the question marks, the SEE total follows the SEE marks and a teacher cannot write the register; CO-PO and question tags stay within the programme and course; question weights add up to 1; prerequisite and dependency cycles refused. |
| `test_rls.py` | 6 | pass | A teacher cannot insert derived or lock columns (SEE total, EL lock); each teacher sees only their own classes, cannot change another teacher's marks, compute or analyse their classes; unlock reasons and what-if scenarios are signed by the caller; `app.faculty_id` is trusted only under the faculty role. |
| `test_api.py` | 14 | pass | Through the HTTP API: sign in, `/api/me` and the catalogue; add a class, set it up and follow its steps; class-list paste reports bad lines; COs freeze once marks are locked; bad input is a plain 400; saving a sitting creates Quiz n and Test n with the register; every bad mark is listed and nothing saved; lock → compute → results → students → unlock; locked marks refused with a plain message; EL save, lock and unlock; the course-file PDF; results name a likely cause for a CO below target; another teacher gets nothing; only an empty class can be deleted. |
| `test_ocr.py` | 17 | pass | A question paper of another course is refused; Question lines read through OCR confusions (including a Bloom field read as "Lt"); Part A / Part B headings tag each question; unreadable lines reported, not dropped; the 20-row cover page fits on A4; each mark chosen within its question's maximum, blank boxes handled, USNs chosen among enrolled students; marks follow question numbers, not list position; an unreadable page gets one empty input per question; the suggestion splits the paper into quiz and test; saving creates Quiz n and Test n and a second save keeps marks of students without a new sheet; unreadable or locked scans refused; questions beyond the cover page and missing headings reported; a real synthetic scan is read and saved end to end. |
| `test_early_warning.py` | 3 | pass | A prediction for every student and CO; flags follow low marks so far; it needs a locked CIE and earlier classes of the course. |
| `test_root_cause.py` | 3 | pass | A planted upstream CO ranks first; each weak student sees their own earlier score on it; no upstream link means no cause. |
| `test_whatif.py` | 3 | pass | Lower thresholds change only the scenario, never the official results; a what-if before official results has no official side; thresholds must stay in order. |
| `test_system.py` | 7 | pass | How the system works: a mark correction shows its triggers and row changes; a refused edit of a locked mark is recorded; unlock and compute are labelled; each teacher sees only their own activity; the schema lists every table with its group; every trigger has a purpose; the audit check moves pending changes into the chain and verifies it. |
| `test_audit_chain.py` | 16 | pass | Changes reach the MongoDB chain with before and after images; compute results are audited; an edited, deleted or rewritten document is reported (rewritten history caught by the anchor); the writer recovers without duplicates and stops when the newest documents are deleted; refused attempts are recorded and cannot be forged; the chain goes on after a PostgreSQL reset; `app.user` is trusted only from the API login; password hashes never reach the outbox; unlock reasons and emptied tables are audited. |
| `test_datagen.py` | 16 | pass | Same seed gives the same data, another seed other marks; planned counts; one login per faculty member with the demo password; classes are one cohort and section; current courses have COs mapped to POs; prerequisites and CO dependencies; papers are quiz, test and SEE with one CO per question; marks look like a real class; register and SEE totals in step; load triggers back on; current classes in their demo states; finished classes computed; the planted root cause ranks first; sample scans are the presenter's unscanned sittings and their answer keys match the database. |
| **Total** | **112** | **pass** | |

## Evaluations (not part of the pass/fail run)

- Early warning replayed on 2025-26: [early-warning-evaluation.md](early-warning-evaluation.md)
  (cut-off 0.35 meets the 60 % recall and precision goal after CIE 1 and CIE 2).
- Root cause: [root-cause-evaluation.md](root-cause-evaluation.md) (planted cause MA231TC CO2 ranks
  first for DBMS CO3, r = 0.75, n = 60; the decoy does not pass).
- Answer-sheet OCR on synthetic scans: [ocr-evaluation.md](ocr-evaluation.md).
- Index performance: [explain/report.md](explain/report.md) was measured on the old schema and has
  not been re-run since the redesign.
