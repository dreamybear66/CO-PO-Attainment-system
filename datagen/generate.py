"""Demo data generator: one department, four faculty logins, three cohorts of students, the
5th-semester courses of this term and the two years before, their prerequisite courses, question
papers and question-wise marks, plus sample scanned PDFs for the live OCR demo.

    python -m datagen.generate --reset [--seed 2026] [--database copo] [--no-samples]

--reset empties every table first (the load uses fixed ids, so it needs an empty database).
Everything is synthetic and deterministic for a given --seed; see datagen/catalog.py for the
courses, the demo state of each class and the planted root-cause case.

How marks are made: each student has a general ability; their skill on each CO of each course is
mostly that ability plus a CO-specific part. A question's mark follows a logistic curve of the
skill of the CO it tests, the paper's ease, the student's form on the day and a little noise, and
is rounded to a whole mark. A few students miss a sitting (AB).

Order of the load (one transaction): fixed data and marks by COPY, then the papers of finished
classes are locked and their EL locked, `CALL sp_compute_all()` computes them, and only then are
the CIEs of classes part-way through the term locked. sp_compute_all computes every class whose
papers are all locked, so a part-way class must not be locked before it runs (its later COs are
not tested yet and the whole batch would fail with CP013).
"""

import argparse
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from datagen import catalog as cat

SEED = 2026
SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"

# ---------------------------------------------------------------- the marks model

ABILITY = 0.8                 # share of a CO skill that is general ability (latent r between COs 0.64)
UNIQUE = float(np.sqrt(1 - ABILITY ** 2))
SLOPE = 1.1                   # logit per sd of skill
QUESTION_NOISE = 0.55         # logit sd of one answer around the student's skill
DAY_SD = 0.35                 # a student's good or bad day in one sitting
PAPER_SD = 0.2                # one paper easier or harder than usual
CLASS_SD = 0.12               # one class a little stronger or weaker than another
STRUGGLER_SHARE, STRUGGLER_DROP = 0.06, 1.0
COMPONENT_EASE = {"QUIZ": 1.45, "TEST": 1.05, "SEE": 0.95}
COHORT_EASE = {2022: 0.1, 2023: 0.0, 2024: 0.0}
ABSENT_CIE, ABSENT_SEE, ABSENT_EL = 0.03, 0.012, 0.01

TABLES = [
    ("department", "dept_id, name"),
    ("program", "program_id, dept_id, name, degree"),
    ("faculty", "faculty_id, dept_id, name, designation, email"),
    ("app_user", "user_id, username, password_hash, faculty_id"),
    ("student", "usn, name, admission_year"),
    ("course", "course_id, code, title, credits, semester, program_id"),
    ("course_prerequisite", "course_id, prereq_course_id"),
    ("program_outcome", "po_id, program_id, code, type, statement"),
    ("course_outcome", "co_id, course_id, co_number, statement, bloom_level"),
    ("co_po_map", "co_id, po_id, strength"),
    ("co_dependency", "co_id, prereq_co_id, strength"),
    ("attainment_config", "config_id, program_id, target_pct, l3_pct, l2_pct, l1_pct, co_target_level, "
                          "po_target_level, cie_best_of, total_cie_weight, total_el_weight, total_see_weight, "
                          "rc_min_n, rc_min_r, valid_from, valid_to"),
    ("config_component_weight", "config_id, component, weight_pct"),
    ("course_offering", "offering_id, course_id, academic_year, term, faculty_id, section, el_max"),
    ("enrollment", "enrollment_id, offering_id, usn, el_marks, el_absent"),
    ("assessment", "assessment_id, offering_id, type, cie_no, name, max_marks"),
    ("assessment_question", "question_id, assessment_id, q_no, max_marks, bloom_level"),
    ("question_co_map", "question_id, co_id, weight"),
    ("student_question_mark", "enrollment_id, question_id, marks_obtained, is_absent"),
]
SERIALS = {"department": "dept_id", "program": "program_id", "faculty": "faculty_id", "app_user": "user_id",
           "course": "course_id", "program_outcome": "po_id", "course_outcome": "co_id",
           "attainment_config": "config_id", "course_offering": "offering_id", "enrollment": "enrollment_id",
           "assessment": "assessment_id", "assessment_question": "question_id"}


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def academic_year(start: int) -> str:
    return f"{start}-{(start + 1) % 100:02d}"


# ---------------------------------------------------------------- question papers

@dataclass(frozen=True)
class PaperQuestion:
    part: str | None              # "A" (quiz) or "B" (test) on a CIE paper; None on the SEE
    q_no: int                     # number on the paper (Q1..Qn across both parts)
    max_marks: int
    co: int                       # CO number
    bloom: int


def cie_cos(k: int) -> dict[int, list[int]]:
    """Which COs each CIE tests, for a course with k COs (one unit per CO)."""
    return {4: {1: [1, 2], 2: [2, 3], 3: [3, 4]},
            5: {1: [1, 2], 2: [2, 3, 4], 3: [4, 5]},
            6: {1: [1, 2], 2: [3, 4], 3: [5, 6]}}[k]


def paper(code: str, sitting: str) -> list[PaperQuestion]:
    """The question paper of one sitting of a course: CIE n = Part A quiz + Part B test, numbered
    on across the parts; the SEE is ten short and five long questions, out of 100."""
    _, _, _, test_maxima, cos = cat.COURSES[code]
    k = len(cos)
    bloom = {n: cos[n - 1][1] for n in range(1, k + 1)}
    out: list[PaperQuestion] = []
    if sitting == "SEE":
        for i, m in enumerate(cat.SEE_SHORT):
            co = i % k + 1
            out.append(PaperQuestion(None, len(out) + 1, m, co, min(bloom[co], 1 + i % 2)))
        long_cos = [j % k + 1 for j in range(5)] if k <= 5 else list(range(k - 4, k + 1))
        for co, m in zip(long_cos, cat.SEE_LONG):
            out.append(PaperQuestion(None, len(out) + 1, m, co, bloom[co]))
        return out
    tested = cie_cos(k)[int(sitting[-1])]
    for i, m in enumerate(cat.QUIZ_MAXIMA):
        co = tested[i % len(tested)]
        out.append(PaperQuestion("A", len(out) + 1, m, co, min(bloom[co], 1 + i % 2)))
    for j, m in enumerate(test_maxima):
        co = tested[j % len(tested)]
        top = j == len(test_maxima) - 1 and len(test_maxima) >= 5
        out.append(PaperQuestion("B", len(out) + 1, m, co, min(6, bloom[co] + top)))
    return out


def assessments_of(sitting: str) -> list[tuple[str, str, int | None]]:
    """(part, type, cie_no) of the assessments one sitting fills, with their names in name_of()."""
    if sitting == "SEE":
        return [(None, "SEE", None)]
    n = int(sitting[-1])
    return [("A", "QUIZ", n), ("B", "TEST", n)]


def name_of(kind: str, cie: int | None) -> str:
    return {"QUIZ": cat.QUIZ_NAME, "TEST": cat.TEST_NAME}.get(kind, cat.SEE_NAME).format(n=cie)


# ---------------------------------------------------------------- the dataset

@dataclass
class ClassPlan:
    offering_id: int
    code: str
    start: int                    # academic year start: 2026 for 2026-27
    term: str
    section: str
    faculty: str
    cohort: int
    state: str                    # catalog.CURRENT_CLASSES states; past classes are "done"

    @property
    def current(self) -> bool:
        return (self.start, self.term) == cat.CURRENT

    @property
    def label(self) -> str:
        return f"{self.code} {academic_year(self.start)} {self.term} {self.section}"


@dataclass
class Builder:
    seed: int = SEED
    rows: dict[str, list[tuple]] = field(default_factory=lambda: {t: [] for t, _ in TABLES})
    classes: list[ClassPlan] = field(default_factory=list)
    course_id: dict[str, int] = field(default_factory=dict)
    co_id: dict[tuple[str, int], int] = field(default_factory=dict)
    faculty_id: dict[str, int] = field(default_factory=dict)
    usns: dict[tuple[int, str], list[str]] = field(default_factory=dict)       # (cohort, section) -> USNs
    lock_first: list[int] = field(default_factory=list)       # assessments locked before computing
    lock_after: list[int] = field(default_factory=list)       # part-way classes, locked after computing
    el_locked: list[int] = field(default_factory=list)        # offerings whose EL is locked
    samples: list[tuple[str, object]] = field(default_factory=list)   # (file stem, ocr_samples.Key)

    def __post_init__(self):
        self.rng = np.random.default_rng(self.seed)

    def build(self, password_hash: str = "") -> "Builder":
        self.master(password_hash)
        self.students()
        self.plan_classes()
        self.marks()
        return self

    # ------------------------------------------------------------ fixed data

    def master(self, password_hash: str) -> None:
        r = self.rows
        r["department"].append((1, cat.DEPARTMENT))
        r["program"].append((1, 1, cat.PROGRAM["name"], cat.PROGRAM["degree"]))
        for fid, (key, name, designation, email, username) in enumerate(cat.FACULTY, start=1):
            self.faculty_id[key] = fid
            r["faculty"].append((fid, 1, name, designation, email))
            r["app_user"].append((fid, username, password_hash, fid))
        po_id = {}
        for pid, (code, kind, statement) in enumerate(cat.PROGRAM_OUTCOMES, start=1):
            po_id[code] = pid
            r["program_outcome"].append((pid, 1, code, kind, statement))
        for cid, (code, (title, credits, sem, _, cos)) in enumerate(sorted(cat.COURSES.items()), start=1):
            self.course_id[code] = cid
            r["course"].append((cid, code, title, credits, sem, 1))
            for n, (statement, bloom, pos, _) in enumerate(cos, start=1):
                co = len(self.co_id) + 1
                self.co_id[(code, n)] = co
                r["course_outcome"].append((co, cid, n, statement, bloom))
                for po, strength in pos.items():
                    r["co_po_map"].append((co, po_id[po], strength))
        for code, prereqs in cat.PREREQUISITES.items():
            for p in prereqs:
                r["course_prerequisite"].append((self.course_id[code], self.course_id[p]))
        for dep, pre, strength in cat.CO_DEPENDENCIES:
            r["co_dependency"].append((self.co_id[dep], self.co_id[pre], strength))
        c = cat.CONFIG_COMMON
        for cfg_id, cfg in enumerate(cat.CONFIGS, start=1):
            r["attainment_config"].append((
                cfg_id, 1, cfg["target_pct"], c["l3_pct"], c["l2_pct"], c["l1_pct"], c["co_target_level"],
                c["po_target_level"], c["cie_best_of"], c["total_cie_weight"], c["total_el_weight"],
                c["total_see_weight"], c["rc_min_n"], c["rc_min_r"], cfg["valid_from"], cfg["valid_to"]))
            for comp, w in cat.COMPONENT_WEIGHTS.items():
                r["config_component_weight"].append((cfg_id, comp, w))

    # ------------------------------------------------------------ students and their skills

    def students(self) -> None:
        from faker import Faker
        fake = Faker("en_IN")
        fake.seed_instance(self.seed)
        self.ability: dict[str, float] = {}
        self.skill: dict[tuple[int, str], np.ndarray] = {}        # (cohort, course) -> students x COs
        self.row: dict[str, int] = {}                             # USN -> row within its cohort
        names = set()
        for cohort in cat.COHORTS:
            usns = []
            roll = 0
            for section, size in cat.SECTIONS.items():
                self.usns[(cohort, section)] = []
                for _ in range(size):
                    roll += 1
                    usn = f"{cat.USN_PREFIX}{cohort % 100:02d}{cat.BRANCH}{roll:03d}"
                    name = f"{fake.first_name()} {fake.last_name()}"
                    while name in names:
                        name = f"{fake.first_name()} {fake.last_name()}"
                    names.add(name)
                    self.rows["student"].append((usn, name, cohort))
                    self.usns[(cohort, section)].append(usn)
                    self.row[usn] = len(usns)
                    usns.append(usn)
            theta = self.rng.normal(size=len(usns))
            theta[self.rng.random(len(usns)) < STRUGGLER_SHARE] -= STRUGGLER_DROP
            for usn, t in zip(usns, theta):
                self.ability[usn] = float(t)
            for code in sorted(cat.COURSES):
                k = len(cat.COURSES[code][4])
                self.skill[(cohort, code)] = (ABILITY * theta[:, None]
                                              + UNIQUE * self.rng.normal(size=(len(usns), k)))
            if cohort == cat.PLANT["cohort"]:
                self.plant(cohort, len(usns))

    def plant(self, cohort: int, n: int) -> None:
        """The planted root-cause case (catalog.PLANT)."""
        p = cat.PLANT
        (cc, cn), (wc, wn), (dc, dn) = p["cause"], p["weak"], p["decoy"]
        gap = self.rng.random(n) < p["gap_share"]
        cause = self.skill[(cohort, cc)]
        cause[:, cn - 1] -= p["gap"] * gap
        self.skill[(cohort, wc)][:, wn - 1] = (p["link"] * cause[:, cn - 1]
                                               + np.sqrt(1 - p["link"] ** 2) * self.rng.normal(size=n))
        self.skill[(cohort, dc)][:, dn - 1] = self.rng.normal(size=n)       # no real link to the weak CO

    # ------------------------------------------------------------ classes

    def plan_classes(self) -> None:
        plans = []
        for cohort in cat.COHORTS:
            for code, (_, _, sem, _, _) in cat.COURSES.items():
                start, term = cohort + (sem - 1) // 2, "odd" if sem % 2 else "even"
                for section in cat.SECTIONS:
                    if sem == 5 and (start, term) == cat.CURRENT:
                        faculty, state = cat.CURRENT_CLASSES[(code, section)]
                    elif sem == 5:
                        swap = (cat.CURRENT[0] - start) % 2 == 1
                        other = "B" if section == "A" else "A"
                        faculty, state = cat.CURRENT_CLASSES[(code, other if swap else section)][0], "done"
                    else:
                        faculty, state = cat.PREREQ_TEACHER[code], "done"
                    plans.append((start, term == "even", code, section, faculty, cohort, state, term))
        for i, (start, _, code, section, faculty, cohort, state, term) in enumerate(sorted(plans), start=1):
            self.classes.append(ClassPlan(i, code, start, term, section, faculty, cohort, state))
            self.rows["course_offering"].append((i, self.course_id[code], academic_year(start), term,
                                                 self.faculty_id[faculty], section, cat.EL_MAX))

    # ------------------------------------------------------------ marks

    def sitting_marks(self, cp: ClassPlan, sitting: str, questions: list[PaperQuestion]):
        """(marks: students x questions, absent: students) for one sitting of one class. Each sitting
        has its own random stream, so a sitting's marks do not depend on what else is loaded."""
        rng = np.random.default_rng([self.seed, cp.offering_id, cat.SITTINGS.index(sitting)])
        usns = self.usns[(cp.cohort, cp.section)]
        rows = [self.row[u] for u in usns]
        theta = np.array([self.ability[u] for u in usns])
        skill = self.skill[(cp.cohort, cp.code)][rows]
        cos = cat.COURSES[cp.code][4]
        class_ease = np.random.default_rng([self.seed, cp.offering_id, 99]).normal(0, CLASS_SD)
        base = COHORT_EASE[cp.cohort] + class_ease + rng.normal(0, PAPER_SD) + rng.normal(0, DAY_SD, len(usns))
        p_absent = (ABSENT_SEE if sitting == "SEE" else ABSENT_CIE) * np.where(theta < -1.3, 3.0, 1.0)
        absent = rng.random(len(usns)) < p_absent
        marks = np.empty((len(usns), len(questions)))
        for j, q in enumerate(questions):
            kind = "SEE" if q.part is None else ("QUIZ" if q.part == "A" else "TEST")
            logit = (base + COMPONENT_EASE[kind] + cos[q.co - 1][3] + SLOPE * skill[:, q.co - 1]
                     + rng.normal(0, QUESTION_NOISE, len(usns)))
            marks[:, j] = np.clip(np.rint(sigmoid(logit) * q.max_marks), 0, q.max_marks)
        return marks, absent

    def el_marks(self, cp: ClassPlan) -> tuple[np.ndarray, np.ndarray]:
        rng = np.random.default_rng([self.seed, cp.offering_id, 9])
        usns = self.usns[(cp.cohort, cp.section)]
        theta = np.array([self.ability[u] for u in usns])
        el = np.clip(np.rint(cat.EL_MAX * sigmoid(1.0 + 0.7 * theta + rng.normal(0, 0.45, len(usns)))), 0, cat.EL_MAX)
        return el, rng.random(len(usns)) < ABSENT_EL

    def marks(self) -> None:
        r = self.rows
        ids = {"enrollment": 0, "assessment": 0, "question": 0}
        for cp in self.classes:
            usns = self.usns[(cp.cohort, cp.section)]
            done = cp.state == "done"
            el, el_absent = self.el_marks(cp) if done else (None, None)
            eids = []
            for i, usn in enumerate(usns):
                ids["enrollment"] += 1
                eids.append(ids["enrollment"])
                if done:
                    r["enrollment"].append((ids["enrollment"], cp.offering_id, usn,
                                            None if el_absent[i] else float(el[i]), bool(el_absent[i])))
                else:
                    r["enrollment"].append((ids["enrollment"], cp.offering_id, usn, None, False))
            if done:
                self.el_locked.append(cp.offering_id)
            written, locked = cat.STATE_SITTINGS[cp.state], cat.STATE_LOCKED[cp.state]
            for sitting in cat.SITTINGS:
                questions = paper(cp.code, sitting)
                marks, absent = self.sitting_marks(cp, sitting, questions)
                if sitting not in written:
                    if cp.current and cp.faculty == cat.PRESENTER:
                        self.samples.append((f"{cp.code}-{cp.section}-{sitting}",
                                             self.sample_key(cp, sitting, questions, marks, absent)))
                    continue
                for part, kind, cie in assessments_of(sitting):
                    mine = [(j, q) for j, q in enumerate(questions) if q.part == part]
                    ids["assessment"] += 1
                    aid = ids["assessment"]
                    r["assessment"].append((aid, cp.offering_id, kind, cie, name_of(kind, cie),
                                            sum(q.max_marks for _, q in mine)))
                    if sitting in locked:
                        (self.lock_first if done else self.lock_after).append(aid)
                    for j, q in mine:
                        ids["question"] += 1
                        qid = ids["question"]
                        r["assessment_question"].append((qid, aid, f"Q{q.q_no}", q.max_marks, q.bloom))   # numbered on across parts
                        r["question_co_map"].append((qid, self.co_id[(cp.code, q.co)], 1))
                        for eid, m, a in zip(eids, marks[:, j], absent):
                            r["student_question_mark"].append((eid, qid, None, True) if a else (eid, qid, float(m), False))

    def sample_key(self, cp: ClassPlan, sitting: str, questions, marks, absent):
        """The scanned sheets of a sitting that has no marks yet, for the live OCR demo."""
        from datagen import ocr_samples as ocr
        title = cat.COURSES[cp.code][0]
        used: dict[int, int] = {}
        qs = [ocr.Question(q_no=f"Q{q.q_no}", max_marks=q.max_marks, cos=[q.co], bloom=q.bloom,
                           text=ocr.stem(cp.code, [q.co], used, i), part=q.part)
              for i, q in enumerate(questions)]
        heading = "SEE" if sitting == "SEE" else f"CIE {sitting[-1]}"
        key = ocr.Key(paper=ocr.Paper(cp.code, title, heading, sum(q.max_marks for q in questions), qs),
                      meta={"course": cp.code, "academic_year": academic_year(cp.start), "term": cp.term,
                            "section": cp.section, "offering_id": cp.offering_id, "sitting": sitting})
        usns = self.usns[(cp.cohort, cp.section)]
        for i, usn in enumerate(usns):
            if absent[i]:
                key.absent.append(usn)
            else:
                key.sheets.append(ocr.Sheet(usn=usn, marks={q.q_no: int(m) for q, m in zip(qs, marks[i])}))
        np.random.default_rng([self.seed, cp.offering_id, 7]).shuffle(key.sheets)   # scanned in any order
        return key


# ---------------------------------------------------------------- loading

def load(b: Builder, conn) -> dict:
    """Load into an empty, migrated database on an owner connection, in the caller's transaction."""
    from psycopg.rows import tuple_row
    with conn.cursor(row_factory=tuple_row) as cur:
        # Loaded demo data is not an audited change: keep the audit triggers from copying every
        # row into audit_outbox. The per-row mark check (mark_guard) and the mark-register sync
        # (evaluation_sync_insert) are replaced by one set-based pass each below, which is about
        # five times faster. DISABLE TRIGGER is transactional, so a failed load leaves them on.
        paused = cur.execute(
            "SELECT quote_ident(c.relname), quote_ident(t.tgname) FROM pg_trigger t "
            "JOIN pg_class c ON c.oid = t.tgrelid "
            "WHERE c.relnamespace = 'public'::regnamespace AND NOT t.tgisinternal AND t.tgenabled <> 'D' "
            "AND (t.tgname LIKE 'audit%' OR (c.relname = 'student_question_mark' "
            "     AND t.tgname IN ('mark_guard', 'evaluation_sync_insert')))").fetchall()
        for table, trigger in paused:
            cur.execute(f"ALTER TABLE {table} DISABLE TRIGGER {trigger}")
        for table, columns in TABLES:
            with cur.copy(f"COPY {table} ({columns}) FROM STDIN") as copy:
                for row in b.rows[table]:
                    copy.write_row(row)
        for table, col in SERIALS.items():
            cur.execute(f"SELECT setval(pg_get_serial_sequence('{table}', '{col}'), "
                        f"(SELECT max({col}) FROM {table}))")
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")      # weight sums, rule-version overlap
        # The lock trigger counts each paper's marks; statistics on the fresh rows keep that fast.
        cur.execute("ANALYZE")
        # mark_guard's rules, for every loaded mark at once: within the maximum, same class.
        bad = cur.execute("""
            SELECT count(*) FROM student_question_mark m
            JOIN assessment_question q USING (question_id) JOIN assessment a USING (assessment_id)
            JOIN enrollment e USING (enrollment_id)
            WHERE m.marks_obtained > q.max_marks OR e.offering_id <> a.offering_id""").fetchone()[0]
        if bad:
            raise RuntimeError(f"{bad} generated marks break the mark rules")
        # evaluation_sync's work for every student at once: the EVALUATION register and SEE totals.
        cur.execute("SELECT fn_sync_evaluation(ARRAY(SELECT enrollment_id FROM enrollment))")
        cur.execute("UPDATE assessment SET locked = true WHERE assessment_id = ANY(%s)", (b.lock_first,))
        cur.execute("UPDATE course_offering SET el_locked_at = now() WHERE offering_id = ANY(%s)", (b.el_locked,))
        cur.execute("CALL sp_compute_all()")
        cur.execute("UPDATE assessment SET locked = true WHERE assessment_id = ANY(%s)", (b.lock_after,))
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        for table, trigger in paused:
            cur.execute(f"ALTER TABLE {table} ENABLE TRIGGER {trigger}")
        counts = {t: cur.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                  for t in ("student", "course", "course_offering", "enrollment", "assessment",
                            "student_question_mark", "co_attainment", "po_attainment")}
    return counts


def _build_pdf(args) -> str:
    from datagen.ocr_samples import build_pdf
    key, out, seed = args
    return str(build_pdf(key, Path(out), seed=seed))


def write_samples(b: Builder, out_dir: Path) -> list[Path]:
    """The sample scans of the presenter's unscanned sittings, built in parallel. Older sample
    files in out_dir (PDF and JSON, not subfolders) that this dataset does not produce are removed."""
    out_dir.mkdir(parents=True, exist_ok=True)
    wanted = {out_dir / f"{stem}.pdf" for stem, _ in b.samples}
    for f in [*out_dir.glob("*.pdf"), *out_dir.glob("*.json")]:
        if f.with_suffix(".pdf") not in wanted:
            f.unlink()
    jobs = [(key, str(out_dir / f"{stem}.pdf"), b.seed + i) for i, (stem, key) in enumerate(b.samples)]
    if not jobs:
        return []
    workers = max(1, min(len(jobs), os.cpu_count() or 1))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return [Path(p) for p in pool.map(_build_pdf, jobs)]


def clear_mongo(dbname: str) -> str:
    """A new dataset starts a new audit chain: empty the MongoDB audit log of this database (and
    drop the survey collection of the old design)."""
    from api import config
    try:
        from pymongo import MongoClient
        client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=3000)
        client.admin.command("ping")
        mdb = client[dbname]
        mdb.audit_log.delete_many({})
        mdb.drop_collection("survey_responses")
        return "MongoDB audit log cleared"
    except Exception as e:  # noqa: BLE001 - the PostgreSQL data is still usable without MongoDB
        return f"MongoDB not cleared ({e.__class__.__name__}); the audit chain may describe old data"


def planted_result(conn, b: Builder) -> dict:
    """fn_root_cause on the planted class and CO: the top candidate and its evidence."""
    cp = next(c for c in b.classes if c.current and (c.code, c.section) == cat.PLANT_CLASS)
    weak = b.co_id[cat.PLANT["weak"]]
    rows = conn.execute("SELECT up_course_code, up_co_number, correlation, n, likely_cause_rank, passes "
                        "FROM fn_root_cause(%s, %s)", (cp.offering_id, weak)).fetchall()
    level = conn.execute("SELECT level, pct_attained FROM co_attainment WHERE offering_id = %s AND co_id = %s",
                         (cp.offering_id, weak)).fetchone()
    top = rows[0] if rows else None
    return {"offering_id": cp.offering_id, "class": cp.label, "co": f"CO{cat.PLANT['weak'][1]}",
            "level": level[0] if level else None, "pct_attained": float(level[1]) if level else None,
            "top_cause": f"{top[0]} CO{top[1]}" if top else None,
            "r": float(top[2]) if top and top[2] is not None else None,
            "n": top[3] if top else None, "rank": top[4] if top else None,
            "candidates": [(f"{x[0]} CO{x[1]}", None if x[2] is None else float(x[2]), x[3], x[5]) for x in rows]}


def run(dbname: str | None = None, *, reset: bool = True, seed: int = SEED, password: str | None = None,
        samples_dir: Path | None = SAMPLES_DIR, mongo: bool = True) -> dict:
    """Generate and load the demo data; returns a summary. samples_dir=None skips the sample PDFs."""
    import bcrypt
    import psycopg

    from api import config
    from scripts.migrate import truncate_all

    started = time.perf_counter()
    dbname = dbname or config.PG_DATABASE
    password = password if password is not None else config._env("DEMO_PASSWORD")
    with psycopg.connect(config.owner_dsn(dbname)) as conn:        # commits on exit, rolls back on error
        if conn.execute("SELECT to_regclass('public.student_question_mark')").fetchone()[0] is None:
            raise SystemExit(f"Database {dbname} has no schema; run `python -m scripts.migrate` first")
        if reset:
            truncate_all(conn)
        elif conn.execute("SELECT EXISTS (SELECT 1 FROM course)").fetchone()[0]:
            raise SystemExit(f"Database {dbname} already has data; run with --reset to replace it")
        b = Builder(seed).build(bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode())
        counts = load(b, conn)
        plant = planted_result(conn, b)
    loaded = time.perf_counter() - started
    mongo_note = clear_mongo(dbname) if (mongo and reset) else None
    pdfs = write_samples(b, Path(samples_dir)) if samples_dir is not None else []
    return {"builder": b, "counts": counts, "plant": plant, "samples": pdfs, "mongo": mongo_note,
            "load_seconds": round(loaded, 1), "seconds": round(time.perf_counter() - started, 1)}


def describe(summary: dict) -> str:
    b: Builder = summary["builder"]
    c = summary["counts"]
    names = {key: (name, username) for key, name, _, _, username in cat.FACULTY}
    lines = [f"Loaded {c['student']} students, {c['course']} courses, {c['course_offering']} classes, "
             f"{c['enrollment']} enrolments, {c['assessment']} papers, {c['student_question_mark']:,} marks; "
             f"{c['co_attainment']} CO and {c['po_attainment']} PO results computed.",
             "", "Logins (password: DEMO_PASSWORD from .env):"]
    for key, _, designation, email, username in cat.FACULTY:
        mine = [cp for cp in b.classes if cp.current and cp.faculty == key]
        lines.append(f"  {username:<8} {names[key][0]} ({designation}, {email})")
        for cp in mine:
            lines.append(f"           {cp.code} {cat.COURSES[cp.code][0]}, section {cp.section}: {cp.state}")
    p = summary["plant"]
    pc, ps = cat.PRESENTER_CLASS
    lines += ["", f"Presenter: {names[cat.PRESENTER][1]} ({names[cat.PRESENTER][0]}); live scan class "
                  f"{pc} {cat.COURSES[pc][0]} section {ps}, 2026-27 odd.",
              f"Planted root cause: {p['class']} {p['co']} level {p['level']} ({p['pct_attained']} % of the class "
              f"at target); top cause {p['top_cause']} r = {p['r']}, n = {p['n']}, rank {p['rank']}."]
    if summary["samples"]:
        lines.append("Sample scans:")
        lines += [f"  {path}" for path in summary["samples"]]
    if summary["mongo"]:
        lines.append(summary["mongo"])
    lines.append(f"Done in {summary['seconds']} s (database load {summary['load_seconds']} s).")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--reset", action="store_true", help="empty every table first")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--database", help="PostgreSQL (and MongoDB) database; default from .env")
    parser.add_argument("--no-samples", action="store_true", help="skip the sample scanned PDFs")
    parser.add_argument("--samples-dir", type=Path, default=SAMPLES_DIR)
    args = parser.parse_args()
    summary = run(args.database, reset=args.reset, seed=args.seed,
                  samples_dir=None if args.no_samples else args.samples_dir)
    print(describe(summary))


if __name__ == "__main__":
    main()
