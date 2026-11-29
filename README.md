# CO-PO Attainment Management System

DBMS (CD252IA) project, Dept. of ISE, RV College of Engineering — Team 2.

A PostgreSQL + MongoDB web app for **faculty members**. A teacher sets up a class (course outcomes,
CO-PO map, class list), scans each sitting's answer sheets, checks and locks the marks, and gets the
class's Course Outcome (CO) and Program Outcome (PO) attainment, the students who need help and a
course file to print. It saves teachers time; it is not an accreditation tool.

Three features go beyond automation: **answer-sheet OCR**, **early-warning prediction** and
**prerequisite-aware root-cause analysis**. The calculation rules live in the database, versioned,
and every change goes into a tamper-evident audit log.

**Status (29 Nov 2026):** the faculty-only design is on `main`; 111 tests
pass ([docs/test-report.md](docs/test-report.md)).

- Build history and decisions: [implementation.md](implementation.md)
- API contract: [docs/api.md](docs/api.md) · Schema: [docs/er-diagram.md](docs/er-diagram.md)

**Contents:** [Screenshots](#screenshots) · [Features](#features) ·
[How attainment is calculated](#how-attainment-is-calculated) · [Architecture](#architecture) ·
[Run it on your own computer](#run-it-on-your-own-computer) · [Logins](#logins) ·
[Demo walkthrough](#demo-walkthrough-presenter-kavitha) · [Tests](#tests)

## Screenshots

| | |
| --- | --- |
| ![Landing page for signed-out visitors](docs/screenshots/landing.jpeg) | ![My classes: one card per class with its 8-step progress](docs/screenshots/my-classes.jpeg) |
| **Landing page** (signed out) | **My classes**: each class's progress through the 8 steps |
| ![Results: CO and PO attainment with the likely reason for a CO below target](docs/screenshots/results.jpeg) | ![How the system works: live ER diagram, activity feed and audit-log check](docs/screenshots/how-it-works.jpeg) |
| **Results**: CO levels, likely reason for a missed CO, PO attainment | **How the system works**: live ER diagram, activity feed, audit check |

## Features

- **Landing page.** Signed-out visitors at `/` see a public page in plain teacher language: the eight
  steps, the three new ideas, a final-marks calculator (best 2 of 3 CIEs → 30, EL → 20, SEE → 50) and
  the team; **Sign in** goes to `/login`. It loads as its own chunk, so the signed-in app is unchanged.
- **Faculty sign-in.** One login per faculty member. Each teacher sees only their own classes
  (PostgreSQL row-level security). There are no student, HOD, coordinator or admin logins.
- **My classes.** One card per class with an 8-step progress strip and the next step to do. A
  teacher can add a class (an existing course or a new one) and remove a class that has no papers.
- **Step 1 · Setup.** Course outcomes (statement and Bloom level), the CO-PO map (strength 1-3) and
  the class list, pasted from a spreadsheet (`USN, Name` per line; bad lines are listed). The COs
  and map freeze once any marks of the course are locked.
- **Steps 2-4 · CIE 1, CIE 2, CIE 3.** Each CIE is one sitting with one question paper: Part A is the
  quiz, Part B the test. The teacher uploads one scanned PDF (page 1 the question paper, then one
  cover page per student), reviews what the OCR read, ticks that the highlighted values were
  checked, saves and locks. Small corrections can be typed in the register. Nothing the OCR reads
  is saved until the teacher confirms it.
- **Step 5 · SEE + EL.** The SEE is scanned like a CIE. Experiential learning (EL) is one mark per
  student, typed in, out of the class's EL maximum (20 in the demo).
- **Locking and unlocking.** Marks must be complete to lock. A teacher unlocks their own marks by
  giving a reason; the unlock is recorded in `unlock_log` and the audit log, and it clears the
  class's results until they are computed again.
- **Step 6 · Results.** CO attainment (share of the class at target and the level), PO attainment
  and the CO-PO matrix. For every CO below target, the likely reasons: prerequisite COs from
  earlier courses where the same students were weak (root cause). A what-if panel tries other
  thresholds without touching the official results.
- **Step 7 · Students.** Final marks (best 2 of 3 CIEs → 30, EL → 20, SEE → 50), filters for students
  weak in a CO and students at risk, a search, and a detail view per student: COs missed, the
  questions that cost the most marks, and weak prerequisite COs.
- **Early warning (novelty).** After a CIE is locked (or on **Run early warning**), a logistic
  regression trained on earlier classes of the same course predicts each student's chance of ending
  below target in each CO. Students at or above 0.35 are flagged with the reason. Advice only; it
  never changes official results.
- **Step 8 · Course file.** One PDF per class: how the levels are worked out, the course outcomes
  and CO-PO map, CO and PO attainment against target, COs below target with how many students fell
  short and the likely reasons, and a summary of the final marks (students per band). Every figure
  comes from the database.
- **How the system works** (a separate page, for evaluators). A live ER diagram of the 31 tables and
  an activity feed: for each action the signed-in teacher took, the tables touched, the triggers and
  procedures that ran, the rows changed and the audit-log entry, with a replay on the diagram. Also
  a check of the audit log's hash chain. Faculty screens themselves show no tables or triggers.

## How attainment is calculated

The rules are fixed for faculty (read-only) and stored as a versioned row in `attainment_config`;
each class uses the version in force for its term, so old results stay reproducible.

1. **Best two CIEs.** CIE n = Quiz n + Test n. For each student, rank their CIEs by
   (quiz + test marks) / (quiz + test maximum) and keep the best two (ties go to the earlier CIE).
   The dropped CIE's marks leave that student's CO scores. Absent (AB) counts as 0.
2. **Student CO score.** For each part (quiz, test, SEE): marks on the questions that test the CO ÷
   the maximum of those questions. Combine the parts that test the CO with weights quiz 20, test 30,
   SEE 50. EL is not part of any CO score.
3. **CO level.** Share of the class whose CO score reaches the target (60 %): level 3 if ≥ 70 % of
   the class, 2 if ≥ 60 %, 1 if ≥ 50 %, else 0. A CO meets its target at level 2.0. CO levels come
   from marks only (there are no surveys).
4. **PO attainment** = Σ(CO-PO strength × CO level) / Σ strength over the CO-PO map; target 2.0.
5. **Final marks** out of 100 = average % of the best two CIEs × 30 + EL % × 20 + SEE % × 50. While
   the term runs, the total counts only the parts with marks and says what it is out of.

The demo data has two rule versions: target 55 % until Aug 2024, then 60 %.

## Architecture

```mermaid
flowchart LR
    UI[React web app] -->|JWT| API[FastAPI]
    API -->|SET LOCAL ROLE copo_faculty + RLS| PG[(PostgreSQL 16)]
    PG -->|audit_outbox, same transaction| W[audit writer]
    W -->|SHA-256 hash chain| MG[(MongoDB audit_log)]
```

Each request runs in one transaction as the database role `copo_faculty`, with the teacher's id
set for row-level security. Business rules (mark ranges, locking, unlock reasons, weight sums,
prerequisite cycles, the mark register) are triggers and CHECK constraints, so the API cannot bypass
them. Errors use SQLSTATE class `CP` and reach the teacher as plain sentences.

## Tech stack

| Layer | Choice |
| --- | --- |
| Relational DB | PostgreSQL 16: PL/pgSQL triggers and procedures, row-level security, views, recursive CTEs, `corr()` |
| Document DB | MongoDB 8: hash-chained audit log |
| Backend | Python 3.11, FastAPI, psycopg 3, pymongo, bcrypt, PyJWT, APScheduler |
| OCR and prediction | Tesseract 5 (pytesseract), OpenCV, PyMuPDF, scikit-learn (digit model, early warning) |
| Frontend | React 18 + TypeScript (Vite), Motion, GSAP |
| Test data | NumPy generator with a fixed seed |
| Tests | pytest against a separate `copo_test` database |

## Repository layout

```
db/migrations/   001_structure … 007_security: tables, rules as triggers, scores, engine,
                 root cause, audit, row-level security and indexes
db/seed/         worked_example.sql (the hand-worked acceptance example used by the tests)
datagen/         demo data (catalog.py: faculty, courses, COs, class states, planted root cause)
                 and synthetic answer-sheet scans (ocr_samples.py)
api/             FastAPI app: routers/, services/, ocr/, jobs/ (audit writer)
web/             React + TypeScript app (Vite)
scripts/         setup_db, migrate, demo, train_digits, evaluate_*, explain_report
models/          handwritten-digit model (made by scripts.train_digits, not committed)
samples/         demo scan PDFs (made by the generator, not committed)
tests/           pytest suites
docs/            API contract, ER diagram, test report, evaluations
```

## Run it on your own computer

Written for Windows 10/11 (PowerShell). macOS/Linux notes are at the end of this section. The first
setup takes about 30-40 minutes, most of it installing software; after that, starting the app is
one command.

### 1. Install the software (once)

| Software | Why it is needed | Windows install |
| --- | --- | --- |
| Git | to download the project | `winget install Git.Git` |
| Python 3.11 | runs the backend | `winget install Python.Python.3.11` |
| Node.js 20 LTS | builds the web pages | `winget install OpenJS.NodeJS.LTS` |
| PostgreSQL 16 | the main database | `winget install PostgreSQL.PostgreSQL.16` |
| MongoDB Community 8 | stores the tamper-evident audit log | `winget install MongoDB.Server` |
| Tesseract OCR 5 | reads the scanned answer sheets | `winget install UB-Mannheim.TesseractOCR` |

- **PostgreSQL:** the installer asks for a password for the `postgres` user. Write it down; you
  need it in step 3. Keep the default port 5432.
- **MongoDB:** install it as a Windows service (the default), so it runs on `localhost:27017`.
- Close and reopen PowerShell after installing, so the new programs are on the PATH.
- Check: `python --version` (3.11.x), `node --version` (v20+), `git --version`.

Both databases run as Windows services. If a step later says it cannot connect, open
**Services** (Win + R, `services.msc`) and start `postgresql-x64-16` and `MongoDB`.

### 2. Download the project and its libraries

```powershell
git clone https://github.com/dreamybear66/CO-PO-Attainment-system.git
cd CO-PO-Attainment-system
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd web; npm install; npm run build; cd ..
```

If PowerShell refuses to run scripts, run once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### 3. Fill in the settings file `.env`

```powershell
copy .env.example .env
notepad .env
```

| Setting | What to put |
| --- | --- |
| `PG_SUPERUSER_PASSWORD` | the `postgres` password you chose while installing PostgreSQL |
| `PG_OWNER_PASSWORD`, `PG_API_PASSWORD` | any two new passwords (the setup creates these database users) |
| `JWT_SECRET` | a long random text; make one with `.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"` |
| `DEMO_PASSWORD` | the password the four demo faculty logins will use, e.g. `demo1234` |
| `TESSERACT_CMD` | leave as is if Tesseract is in `C:\Program Files\Tesseract-OCR\` |

Leave the other lines as they are. Never share or commit `.env`.

### 4. Create the database and the demo data (once)

```powershell
.\.venv\Scripts\python.exe -m scripts.setup_db       # database users + the copo database
.\.venv\Scripts\python.exe -m scripts.train_digits   # handwriting model for the OCR (needs internet, ~5 min)
.\.venv\Scripts\python.exe -m scripts.demo           # tables, demo classes, marks, results, sample scans (~1 min)
```

`train_digits` downloads the MNIST handwritten digits once and trains the model the OCR uses; the
demo step then also uses those digits to write the sample scanned PDFs into `samples/`.

### 5. Start the app (every time)

```powershell
.\.venv\Scripts\uvicorn.exe api.main:app --port 8000
```

Open **http://localhost:8000** and sign in with one of the logins below and your `DEMO_PASSWORD`.
Stop the app with Ctrl + C. To start again next time, open PowerShell in the project folder and run
only this step.

To put the demo data back as it was (for example after practising a demo), stop the app and run
`.\.venv\Scripts\python.exe -m datagen.generate --reset`.

### Troubleshooting

| Message or symptom | Fix |
| --- | --- |
| `password authentication failed for user "postgres"` | `PG_SUPERUSER_PASSWORD` in `.env` is not the password set while installing PostgreSQL |
| `connection refused` / port 5432 or 27017 | start the `postgresql-x64-16` or `MongoDB` service (`services.msc`) |
| `TesseractNotFoundError` when scanning | set `TESSERACT_CMD` in `.env` to the full path of `tesseract.exe` |
| The page shows "Not Found" at http://localhost:8000 | the web pages were not built: run `cd web; npm install; npm run build; cd ..` |
| `address already in use` | another program uses port 8000: add `--port 8001` and open http://localhost:8001 |
| Sign-in says the password is wrong | use the `DEMO_PASSWORD` from `.env` that was set before running `scripts.demo` |
| "This question paper is for …" when scanning | the PDF belongs to another course; upload the file whose name starts with the class's course code |

**macOS / Linux:** install the same software with Homebrew or your package manager
(`brew install python@3.11 node@20 postgresql@16 mongodb-community tesseract`), use
`python3 -m venv .venv`, `.venv/bin/python` instead of `.\.venv\Scripts\python.exe`,
`.venv/bin/uvicorn` instead of `.\.venv\Scripts\uvicorn.exe`, `cp` instead of `copy`, and set
`TESSERACT_CMD=tesseract` in `.env`.

### Logins

Sign in with `DEMO_PASSWORD` from `.env`:

| Login | Faculty member | Classes this term (2026-27 odd) |
| --- | --- | --- |
| `kavitha` | Dr. Kavitha Srinivasan (presenter) | IS352IA DBMS A (finished) and B (CIE 1-2 locked), IS354TA Software Engineering A (no marks yet) |
| `rahul` | Dr. Rahul Menon | IS353IA Computer Networks A and B, IS354TA Software Engineering B |
| `sneha` | Prof. Sneha Kulkarni | IS355IA AI and ML A and B, IS356IA Operating Systems A |
| `arjun` | Prof. Arjun Hegde | IS351TA Theory of Computation A and B, IS356IA Operating Systems B |

Each also teaches earlier years' classes and a prerequisite course. API docs are at
http://localhost:8000/docs. For UI development, run `npm run dev` in `web/` (Vite on :5173, `/api`
proxied to :8000).

## Demo walkthrough (presenter: `kavitha`)

1. **My classes.** Three classes this term, each at a different step.
2. **IS352IA DBMS, section A** (finished): **Results** shows CO3 at level 0, below target. Its likely
   reason is MA231TC Discrete Mathematics CO2 (relations and functions), r = 0.75 over 60 students;
   the declared but unrelated CO1 does not pass. **Students** lists who is weak in CO3, with each
   student's earlier score on the prerequisite CO. **Course file** downloads the PDF.
3. **IS352IA DBMS, section B** (CIE 1 and 2 locked): on **CIE 3**, upload
   `samples/IS352IA-B-CIE3.pdf`, review the highlighted values, tick, save and lock. **Students** then
   shows the early warning. **SEE + EL** takes `samples/IS352IA-B-SEE.pdf`.
4. **IS354TA Software Engineering, section A** (set up, no marks): scan from CIE 1
   (`samples/IS354TA-A-CIE1.pdf` … `CIE3.pdf`, `SEE.pdf`).
5. **Unlock** any locked sitting with a reason: the results are cleared until computed again.
6. **How the system works**: replay the last actions on the ER diagram and check the audit log.

Each sample PDF belongs to one class: upload it only to the class whose course code starts its file
name (`IS352IA-…` to DBMS, `IS354TA-…` to Software Engineering). A paper of another course is
refused with a message saying so.

## Step by step

### Database

```powershell
.\.venv\Scripts\python.exe -m scripts.migrate              # apply db/migrations in order
.\.venv\Scripts\python.exe -m scripts.migrate --reset      # drop and recreate the schema
.\.venv\Scripts\python.exe -m scripts.migrate --until 004  # stop after a given migration
```

### Demo data

```powershell
.\.venv\Scripts\python.exe -m datagen.generate --reset     # [--seed 2026] [--database copo] [--no-samples]
```

`scripts.demo` runs this for you. All data is synthetic (`datagen/catalog.py`):

- One department and B.E. programme, 4 faculty, 357 students in three cohorts (admitted 2022-2024,
  sections A and B), 10 courses (six 5th-semester courses and four prerequisites).
- 60 classes from 2023-24 to 2026-27, about 140,000 question-wise marks; the 51 finished classes
  are locked and computed.
- The 12 classes of the current term (2026-27 odd) are at different steps: finished, CIE 1-2 locked,
  CIE 2 saved but not locked, CIE 1 locked, or set up with no marks.
- A planted root cause: the 2024 cohort carries a gap in Discrete Mathematics CO2, so DBMS CO3
  (section A) ends at level 0; Discrete Mathematics CO1 is a declared decoy with no real link.
- Scan PDFs for the presenter's sittings that have no marks yet go to `samples/` (with a JSON answer
  key each). One more for any class and sitting:
  `python -m datagen.ocr_samples --offering-id N --sitting CIE1` (or `CIE2`, `CIE3`, `SEE`).

The scans are synthetic: a printed RVCE-style question paper (Part A - Quiz, Part B - Test, numbered
on across parts) and a cover page with 20 mark rows per student, marks handwritten with MNIST digits
the model never trained on (`api/ocr/layout.py`).

### Computing attainment

The app computes from **Step 6 · Results**. In SQL:

```sql
CALL sp_compute_attainment(42);   -- one class (every paper must be locked)
CALL sp_compute_all();            -- every class whose papers are all locked
SELECT * FROM fn_root_cause(42, 196);   -- ranked prerequisite COs for one CO of the class
```

Root cause walks `co_dependency` upstream up to 3 levels and scores each upstream CO by path
strength × Pearson r of the same students' scores; a candidate needs n ≥ 20 and r ≥ 0.40. It is
correlational evidence, not proof.

### Audit jobs

```powershell
.\.venv\Scripts\python.exe -m api.jobs audit      # audit_outbox -> hash-chained MongoDB audit_log
.\.venv\Scripts\python.exe -m api.jobs anchor     # copy the chain head into audit_anchor
.\.venv\Scripts\python.exe -m api.jobs verify     # recompute the chain; reports the first broken seq
.\.venv\Scripts\python.exe -m api.jobs schedule   # all of the above on their schedules
```

Changes are written to `audit_outbox` in the same transaction as the change, so the MongoDB chain
can lag but never miss one. Password hashes are never copied. The audit check on **How the system
works** moves pending changes into the chain first, then verifies it.

### Error codes

| Code | Meaning | Code | Meaning |
| --- | --- | --- | --- |
| CP001 | Marks are locked | CP010 | Class not found |
| CP002 | Mark out of range | CP011 | No rule version for the term |
| CP003 | Reference outside its class, course or programme | CP012 | Papers missing or unlocked |
| CP004 | Weights do not add up | CP013 | A CO is not tested |
| CP005 | Cycle, or CO outside the prerequisite graph | CP014 | Invalid what-if scenario |
| CP006 | Marks incomplete at lock | | |
| CP007 | Unlock without a reason | | |

## Tests

```powershell
.\.venv\Scripts\python.exe -m scripts.setup_db --database copo_test   # once
.\.venv\Scripts\python.exe -m pytest
```

111 tests pass in a few minutes. They rebuild `copo_test` (never `copo`) and re-seed the worked
example: CO levels 3 / 2 / 0 at 80.00 / 65.00 / 45.00 %, PO1 2.17, PO2 1.20. The real-scan OCR test
needs Tesseract and the digit model and is skipped without them. Per-file results:
[docs/test-report.md](docs/test-report.md).

| Report | Command |
| --- | --- |
| [docs/early-warning-evaluation.md](docs/early-warning-evaluation.md): early warning replayed on 2025-26 | `python -m scripts.evaluate_early_warning` |
| [docs/root-cause-evaluation.md](docs/root-cause-evaluation.md): detection and false positives | `python -m scripts.evaluate_root_cause` |
| [docs/ocr-evaluation.md](docs/ocr-evaluation.md): OCR accuracy on synthetic scans | `python -m scripts.evaluate_ocr` |
| [docs/explain/report.md](docs/explain/report.md): index EXPLAIN ANALYZE (measured before the 29 Nov redesign) | `python -m scripts.explain_report --offering N` |

## Contributing

See [CLAUDE.md](CLAUDE.md): one branch per feature, small Conventional Commits, changes land on
`main` through PRs, and never commit `.env` or real student data.

## License

[MIT](LICENSE)
