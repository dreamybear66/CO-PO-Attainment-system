# API contract (faculty-only design, 29 Nov 2026)

Every endpoint except `POST /api/login` needs `Authorization: Bearer <token>`. Every caller is a
faculty member; each request runs as the PostgreSQL role `copo_faculty` with `app.faculty_id`, so
row-level security limits it to the caller's own classes. Errors are `{"detail": "<plain sentence>"}`
with 400 (bad input), 403, 404 or 409 (a database rule refused it: locked, incomplete marks, ...).
Bad input in the request body or path (wrong type, a sitting that is not `cie1`-`see`) is 400 with
`detail` naming the field. Marks that cannot be saved (sitting save, mark corrections, EL) are 400
with every problem listed and nothing saved:
`{"detail": "3 problem(s) in the marks; nothing was saved.", "errors": [{"row", "usn", "q_no", "message"}]}`.

Numbers from PostgreSQL `numeric` come back as JSON strings (e.g. `"72.50"`); integers as numbers.
`sitting` is one of `cie1`, `cie2`, `cie3`, `see`.

**Activity tracing.** Every request that changes data runs with `app.trace = on` and first calls
`fn_trace('action', <label>, '', <detail>)` with a plain label such as `"Saved CIE 2 marks (Quiz 2 +
Test 2)"`, `"Locked CIE 1"`, `"Unlocked SEE: wrong mark for 1RV24IS017"`, `"Computed attainment"`.
When a database rule refuses the change (SQLSTATE class CP or 42501), the API calls
`fn_record_rejected(<label>, <table>, <key>, {"by": <trigger or check name>, "message": ..., "sqlstate": ...})`
in a second transaction, then returns 409. `GET /api/system/activity` shows both.

## Sign in

| Method | Path | Body / query | Returns |
| --- | --- | --- | --- |
| POST | `/api/login` | `{username, password}` | `{token, user: {user_id, username, faculty_id, name}}` |
| GET | `/api/me` | | `{user_id, username, faculty_id, name, designation, department}` |

## Reference data (read-only)

`GET /api/catalog` →
```json
{ "program": {"program_id": 1, "name": "Information Science and Engineering", "degree": "B.E."},
  "pos": [{"po_id": 1, "code": "PO1", "type": "PO", "statement": "..."}],
  "courses": [{"course_id": 3, "code": "IS353IA", "title": "Computer Networks", "credits": "4.0", "semester": 5}],
  "rules": {"config_id": 2, "valid_from": "2024-08-01", "target_pct": "60.00", "l3_pct": "70.00", "l2_pct": "60.00",
            "l1_pct": "50.00", "co_target_level": "2.00", "po_target_level": "2.00", "cie_best_of": 2,
            "total_cie_weight": "30.00", "total_el_weight": "20.00", "total_see_weight": "50.00",
            "component_weights": {"QUIZ": 20, "TEST": 30, "SEE": 50}},
  "current_term": {"academic_year": "2026-27", "term": "odd"} }
```

## My classes

`GET /api/offerings?academic_year=&term=` (default: every term, newest first) → list of
```json
{ "offering_id": 41, "course_id": 3, "code": "IS353IA", "title": "Computer Networks", "academic_year": "2026-27",
  "term": "odd", "section": "A", "students": 60,
  "steps": {"setup": "done|todo", "cie1": "locked|saved|todo", "cie2": "...", "cie3": "...",
            "see": "locked|saved|todo", "el": "locked|saved|todo", "results": "done|todo|stale"},
  "below_target": 1, "next_step": "cie2" }
```
`steps.setup` is `done` when the course has COs, every CO maps to at least one PO and the class has
students. `saved` = marks saved but not locked. `results` is `stale` when official results are
missing although every paper and EL is locked. `next_step` is the first step that is not done.

| Method | Path | Body | Returns |
| --- | --- | --- | --- |
| POST | `/api/offerings` | `{course_id}` or `{code, title, credits, semester}`, plus `{academic_year, term, section, el_max?}` | the list item (201) |
| DELETE | `/api/offerings/{id}` | | 204; 409 if the class already has papers |
| GET | `/api/offerings/{id}` | | the list item plus `{faculty, credits, semester, el_max, el_locked_at, last_computed_at}` |

## Step 1: Setup (course outcomes, CO-PO map, class list)

`GET /api/offerings/{id}/setup` →
```json
{ "cos": [{"co_id": 11, "co_number": 1, "statement": "...", "bloom_level": 3, "map": {"1": 3, "2": 2}}],
  "pos": [{"po_id": 1, "code": "PO1", "type": "PO", "statement": "..."}],
  "students": [{"usn": "1RV24IS001", "name": "Aarav Sharma"}],
  "editable": true }
```
`map` is PO id → strength 1-3. `editable` is false once any paper of the course's classes is locked.

| Method | Path | Body | Returns |
| --- | --- | --- | --- |
| PUT | `/api/offerings/{id}/cos` | `[{co_number, statement, bloom_level, map: {po_id: strength}}]` (the full list) | the setup |
| POST | `/api/offerings/{id}/students` | `{text}`: one student per line, `USN, Name` (comma or tab, pasted from a sheet) | `{added, already_there, errors: [{line, message}]}` |
| DELETE | `/api/offerings/{id}/students/{usn}` | | 204 |

## Steps 2-5: CIE 1, CIE 2, CIE 3, SEE (scan, review, save, lock)

`GET /api/offerings/{id}/sittings/{sitting}` →
```json
{ "sitting": "cie2", "label": "CIE 2", "status": "todo|saved|locked",
  "papers": [{"assessment_id": 77, "type": "QUIZ", "name": "Quiz 2", "max_marks": "10.00", "locked": false,
              "questions": [{"question_id": 501, "q_no": "Q1", "max_marks": "2.00", "bloom_level": 2,
                             "cos": [{"co_id": 11, "co_number": 1, "weight": "1.000"}]}]}],
  "register": [{"usn": "1RV24IS001", "name": "...", "quiz": "8.00", "test": "31.00", "total": "39.00",
                "max": "50.00", "marks": {"Q1": "2.00", "Q2": null}, "absent": false}],
  "scan_review_confidence": "0.90" }
```
For `see`, papers has one SEE paper and register rows have `see` instead of `quiz`/`test`.
Questions keep the numbers printed on the paper across both parts (Quiz 1 is Q1-Q5, Test 1 Q6-Q11), so
`marks` has one key per question of the sitting. A cell is the mark, `"AB"` (absent, counts 0) or
null (not entered); `absent` is true when every entered cell is AB. `quiz`, `test` and `see` are the
database's own register (`evaluation`, `enrollment.see_marks`). A CO `weight` is a string ("0.500").

| Method | Path | Body | Returns |
| --- | --- | --- | --- |
| POST | `/api/offerings/{id}/sittings/{sitting}/scan` | multipart `file` (PDF: page 1 question paper, then one cover page per student) | OCR suggestion: `{paper: {parts: [{type, questions: [{q_no, max_marks, co_number, bloom_level, confidence}]}]}, sheets: [{page, usn, usn_confidence, marks: {"Q1": {"value", "confidence"}}, absent}], warnings: [..]}` |
| POST | `/api/offerings/{id}/sittings/{sitting}/save` | `{paper: <as above, corrected>, sheets: [{usn, marks: {"Q1": "2"}, absent}]}` | the sitting (creates Quiz n / Test n or SEE and its questions if missing; replaces unlocked marks) |
| POST | `/api/offerings/{id}/sittings/{sitting}/lock` | | the sitting |
| POST | `/api/offerings/{id}/sittings/{sitting}/unlock` | `{reason}` (5+ characters) | the sitting; official results are cleared |
| PUT | `/api/offerings/{id}/sittings/{sitting}/marks` | `[{usn, q_no, marks, absent}]` (small corrections in the table) | the sitting |

Scan details (additive): each suggested question also has `cos` (every CO number read, `co_number`
is the first) and `problems` (e.g. a CO the course does not have); `confidence` is 0.95 for a cleanly
read line and 0.5 for one with a problem. Each sheet also has `check` (something on it needs a
look), `problems`, `usn_image` and per mark `check` and `image` (PNG data URLs of the boxes read).
The suggestion also carries `absent` (enrolled USNs with no sheet), `threshold` (the review
confidence) and `paper.paper_max`. A sitting that is fully locked is 409; a file that is not a
readable PDF, or a page 1 with no question lines, is 400.

Save details: a question may give `cos: [1, 2]` instead of `co_number` (equal weights). Parts are
QUIZ and/or TEST for a CIE, SEE for the SEE. A paper whose question numbers and maxima are unchanged
is only re-tagged (its marks stay); a reshaped paper gets new questions. Every enrolled student with
no sheet and no saved marks on a paper is saved as absent (AB) for it; students with saved marks and
no new sheet keep them. Locking a CIE also re-runs the early warning in the background (best effort).

## EL (experiential learning): one mark per student

| Method | Path | Body | Returns |
| --- | --- | --- | --- |
| GET | `/api/offerings/{id}/el` | | `{el_max, locked, locked_at, rows: [{usn, name, marks, absent}]}` |
| PUT | `/api/offerings/{id}/el` | `{el_max?, rows: [{usn, marks, absent}]}` (`marks: null` clears a mark) | the EL view |
| POST | `/api/offerings/{id}/el/lock` | | the EL view |
| POST | `/api/offerings/{id}/el/unlock` | `{reason}` | the EL view |

## Step 6: Results (CO / PO attainment, what-if)

| Method | Path | Body | Returns |
| --- | --- | --- | --- |
| POST | `/api/offerings/{id}/compute` | | the results |
| GET | `/api/offerings/{id}/results` | | see below (`computed: false` and empty lists before the first compute) |
| POST | `/api/offerings/{id}/whatif` | `{target_pct, l3_pct, l2_pct, l1_pct}` | `{cos: [{co_number, official_level, whatif_level, official_pct, whatif_pct}], pos: [{code, official, whatif}]}` |

```json
{ "computed": true, "computed_at": "...", "rules": {"target_pct": "60.00", "l3_pct": "70.00", "...": "..."},
  "cos": [{"co_id": 11, "co_number": 1, "statement": "...", "bloom_level": 3, "students": 60,
           "pct_attained": "71.67", "level": 3, "target": "2.00", "met": true,
           "likely_causes": [{"course_code": "IS233AI", "co_number": 2, "statement": "...", "correlation": "0.62",
                              "n": 54, "rank": 1}]}],
  "pos": [{"po_id": 1, "code": "PO1", "type": "PO", "attainment": "2.40", "target": "2.00", "met": true}],
  "map": [{"co_number": 1, "code": "PO1", "strength": 3}] }
```
`likely_causes` is filled only for COs below target (top 3 passing candidates of `fn_root_cause`).

## Step 7: Students (final marks, weak students, early warning)

`GET /api/offerings/{id}/students` →
```json
{ "rows": [{"usn": "1RV24IS001", "name": "...", "cie": {"1": {"got": "47.00", "max": "60.00", "pct": "78.33"}, "2": {"got": "38.50", "max": "60.00", "pct": "64.17"}, "3": null},
            "dropped_cies": [2], "el": "16.00", "el_max": "20.00", "see": "61.00", "see_max": "100.00",
            "total": "71.20", "out_of": "100", "weak_cos": [3], "risk_cos": [{"co_number": 3, "probability": "0.72"}]}],
  "early_warning": {"computed_at": "...", "stage": "after CIE 2", "flagged": 9} }
```
`weak_cos`: COs whose official score for the student is below the target %. `risk_cos`: early
warning flags (before results exist). `early_warning` is null until it has run.

| Method | Path | Returns |
| --- | --- | --- |
| GET | `/api/offerings/{id}/students/{usn}` | `{usn, name, cos: [{co_number, pct, met, missed_questions: [{paper, q_no, got, max}], weak_prerequisites: [{course_code, co_number, earlier_pct, below}]}], risk: [{co_number, probability, flagged, reasons}]}` (up to 5 missed questions per CO, most marks lost first, outside any dropped CIE; `met` is null before results) |
| POST | `/api/offerings/{id}/early-warning` | re-runs the prediction; returns the `early_warning` block |

## Step 8: Course file

`GET /api/offerings/{id}/course-file.pdf` → `application/pdf`.

## How the system works (evaluator page)

| Method | Path | Returns |
| --- | --- | --- |
| GET | `/api/system/schema` | `{tables: [{name, group, columns: [{name, type, pk, fk: "table.column"|null, nullable}], rows}], relationships: [{from, to, label, cardinality}]}`, group is one of `structure`, `outcomes`, `marks`, `results`, `innovation`, `integrity` |
| GET | `/api/system/activity?limit=20` | `[{txid, ts, action, detail, steps: [{kind, name, table, runs, detail}], changes: [{table, op, rows, sample: {key, before, after}, chain_seq, chain_hash}]}]` (from `fn_my_activity`) |
| GET | `/api/system/audit` | `{ok, checked, head: {seq, hash}, anchors: [{seq, head_hash, anchored_at}], pending, first_bad_seq}` |
| GET | `/api/system/triggers` | `[{name, table, timing, events, purpose}]`, the integrity triggers and procedures with a one-line purpose each |

`timing` is e.g. `"BEFORE ROW"`, `events` e.g. `"INSERT OR UPDATE OR DELETE"`. The audit triggers sit on
many tables and are listed once each with `table: "19 tables"`. Procedures and functions come last
with `table: ""`, `timing: "on call"` and `events` `"CALL"` or `"SELECT"`. `GET /api/system/audit`
first moves pending changes into the MongoDB chain, then verifies it; it also returns `reason`
(why the chain is broken, or null) and is 503 when MongoDB cannot be reached. In `schema`,
`relationships[].from`/`to` are `"table.column"` and `label` is the foreign-key column.
