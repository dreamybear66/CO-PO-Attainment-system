"""Demo data generator (datagen/generate.py): shape, demo states, the planted root-cause case and
the sample scans.

Self-contained: loads the demo data into copo_test inside one transaction, checks it there and
rolls back, so other tests sharing copo_test neither see it nor disturb it. The sample-scan checks
build the PDFs into a temporary folder and need the MNIST cache (models/mnist.npz).
"""

import json
from collections import Counter, defaultdict

import bcrypt
import fitz
import psycopg
import pytest
from psycopg.rows import dict_row

from api import config
from datagen import catalog as cat
from datagen import generate as g
from scripts import migrate
from scripts.migrate import truncate_all

TEST_DB = "copo_test"
PASSWORD = "demo-test-password"


@pytest.fixture(scope="module")
def built():
    return g.Builder(g.SEED).build(bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(4)).decode())


@pytest.fixture(scope="module")
def db(built):
    """Owner connection with the demo data loaded in an open transaction (rolled back at the end)."""
    migrate.apply(TEST_DB)                    # pending migrations only; normally none
    conn = psycopg.connect(config.owner_dsn(TEST_DB), row_factory=dict_row)
    truncate_all(conn)
    g.load(built, conn)
    yield conn
    conn.rollback()
    conn.close()


def q(db, sql, *args):
    return db.execute(sql, args).fetchall()


def current_classes(db):
    return q(db, """SELECT o.*, c.code FROM course_offering o JOIN course c USING (course_id)
                    WHERE (o.academic_year, o.term) = ('2026-27', 'odd') ORDER BY c.code, o.section""")


# ---------------------------------------------------------------- determinism (no database)

def test_same_seed_gives_the_same_data(built):
    again = g.Builder(g.SEED).build(built.rows["app_user"][0][2])
    assert again.rows == built.rows
    assert [k for k, _ in again.samples] == [k for k, _ in built.samples]


def test_another_seed_gives_other_marks(built):
    other = g.Builder(g.SEED + 1).build("x")
    assert other.rows["student_question_mark"] != built.rows["student_question_mark"]


# ---------------------------------------------------------------- shape

def test_counts(db):
    count = lambda t: q(db, f"SELECT count(*) AS n FROM {t}")[0]["n"]
    assert count("department") == 1 and count("program") == 1
    assert count("faculty") == count("app_user") == 4
    assert count("student") == 3 * sum(cat.SECTIONS.values())
    assert count("course") == 10
    assert count("course_offering") == 60                       # 6 x 2 x 3 years + 4 x 2 x 3 cohorts
    assert len(current_classes(db)) == 12
    assert count("program_outcome") == 15


def test_one_login_per_faculty_member_with_the_demo_password(db):
    rows = q(db, "SELECT u.username, u.password_hash, f.name, f.email FROM app_user u JOIN faculty f USING (faculty_id)")
    assert sorted(r["username"] for r in rows) == sorted(f[4] for f in cat.FACULTY)
    for r in rows:
        assert bcrypt.checkpw(PASSWORD.encode(), r["password_hash"].encode())
        assert r["email"].endswith("@rvce.edu.in")


def test_no_student_enrolled_twice_and_classes_are_one_cohort_section(db):
    assert not q(db, "SELECT offering_id, usn FROM enrollment GROUP BY 1, 2 HAVING count(*) > 1")
    for r in q(db, """SELECT o.offering_id, o.section, count(*) AS n, count(DISTINCT s.admission_year) AS cohorts
                      FROM enrollment e JOIN course_offering o USING (offering_id) JOIN student s USING (usn)
                      GROUP BY 1, 2"""):
        assert r["cohorts"] == 1 and r["n"] == cat.SECTIONS[r["section"]]
    # every student takes each course once
    assert not q(db, """SELECT e.usn, o.course_id FROM enrollment e JOIN course_offering o USING (offering_id)
                        GROUP BY 1, 2 HAVING count(*) > 1""")


def test_every_current_course_has_cos_mapped_to_pos(db):
    for c in current_classes(db):
        cos = q(db, """SELECT co.co_number, co.bloom_level, count(m.po_id) AS pos
                       FROM course_outcome co LEFT JOIN co_po_map m USING (co_id)
                       WHERE co.course_id = %s GROUP BY 1, 2""", c["course_id"])
        assert 4 <= len(cos) <= 6, c["code"]
        assert all(r["pos"] >= 1 and 1 <= r["bloom_level"] <= 6 for r in cos), c["code"]
    # every programme outcome is used somewhere
    assert q(db, "SELECT count(DISTINCT po_id) AS n FROM co_po_map")[0]["n"] == 15


def test_prerequisites_and_co_dependencies(db):
    assert q(db, "SELECT count(*) AS n FROM course_prerequisite")[0]["n"] == sum(map(len, cat.PREREQUISITES.values()))
    assert q(db, "SELECT count(*) AS n FROM co_dependency")[0]["n"] == len(cat.CO_DEPENDENCIES)


# ---------------------------------------------------------------- papers and marks

def test_papers_are_quiz_test_and_see_with_one_co_per_question(db):
    papers = q(db, """SELECT a.type::text AS type, a.cie_no, a.name, a.max_marks, count(aq.*) AS questions,
                             bool_and(m.weight = 1) AS single_co, count(DISTINCT m.question_id) AS tagged
                      FROM assessment a JOIN assessment_question aq USING (assessment_id)
                      JOIN question_co_map m USING (question_id) GROUP BY a.assessment_id""")
    for p in papers:
        assert p["single_co"] and p["tagged"] == p["questions"]
        if p["type"] == "QUIZ":
            assert (p["name"], p["max_marks"], p["questions"]) == (f"Quiz {p['cie_no']}", 10, 5)
        elif p["type"] == "TEST":
            assert p["name"] == f"Test {p['cie_no']}" and p["max_marks"] in (40, 50)
        else:
            assert (p["name"], p["cie_no"], p["max_marks"], p["questions"]) == ("SEE", None, 100, 15)
    # within a class, papers are created in sitting order (early warning ranks them that way)
    for r in q(db, """SELECT offering_id, array_agg(coalesce(cie_no, 4) ORDER BY assessment_id) AS order_
                      FROM assessment GROUP BY 1"""):
        assert r["order_"] == sorted(r["order_"])


def test_marks_look_like_a_real_class(db):
    finished = q(db, """SELECT f.offering_id, avg(f.total) AS mean, stddev(f.total) AS sd, min(f.total) AS lo,
                               max(f.total) AS hi
                        FROM student_final_marks f JOIN course_offering o USING (offering_id)
                        WHERE o.el_locked_at IS NOT NULL GROUP BY 1""")
    assert len(finished) == 51
    for r in finished:
        assert 50 < r["mean"] < 85 and r["sd"] > 8 and r["lo"] < 45 and r["hi"] > 85
    absent = q(db, "SELECT count(*) FILTER (WHERE is_absent) AS ab, count(*) AS n FROM student_question_mark")[0]
    assert 0.01 < absent["ab"] / absent["n"] < 0.05
    # best two of three CIEs matters: each CIE is the dropped one for some students
    dropped = Counter(r["cie_no"] for r in q(db, "SELECT cie_no FROM student_cie_result WHERE NOT kept"))
    assert all(dropped[n] > 300 for n in (1, 2, 3))
    assert q(db, "SELECT count(*) AS n FROM enrollment WHERE el_absent")[0]["n"] > 0


def test_mark_register_and_see_totals_are_in_step(db):
    missing = q(db, """SELECT count(*) AS n FROM (
                           SELECT DISTINCT m.enrollment_id, a.cie_no FROM student_question_mark m
                           JOIN assessment_question aq USING (question_id) JOIN assessment a USING (assessment_id)
                           WHERE a.type <> 'SEE') x
                       LEFT JOIN evaluation e USING (enrollment_id, cie_no) WHERE e.enrollment_id IS NULL""")
    assert missing[0]["n"] == 0
    wrong = q(db, """SELECT count(*) AS n FROM enrollment e
                     JOIN (SELECT m.enrollment_id, sum(coalesce(m.marks_obtained, 0)) AS see
                           FROM student_question_mark m JOIN assessment_question aq USING (question_id)
                           JOIN assessment a USING (assessment_id) WHERE a.type = 'SEE' GROUP BY 1) s
                     USING (enrollment_id) WHERE e.see_marks IS DISTINCT FROM s.see""")
    assert wrong[0]["n"] == 0


def test_triggers_paused_for_the_load_are_on_again(db):
    off = q(db, """SELECT t.tgname FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
                   WHERE c.relnamespace = 'public'::regnamespace AND NOT t.tgisinternal AND t.tgenabled = 'D'""")
    assert off == []


# ---------------------------------------------------------------- demo states

def test_current_classes_have_their_demo_states(db):
    by_faculty = defaultdict(set)
    for c in current_classes(db):
        fac, state = cat.CURRENT_CLASSES[(c["code"], c["section"])]
        by_faculty[fac].add(state)
        papers = q(db, "SELECT type::text AS type, cie_no, locked FROM assessment WHERE offering_id = %s", c["offering_id"])
        sittings = {"SEE" if p["type"] == "SEE" else f"CIE{p['cie_no']}" for p in papers}
        locked = {"SEE" if p["type"] == "SEE" else f"CIE{p['cie_no']}" for p in papers if p["locked"]}
        assert sittings == set(cat.STATE_SITTINGS[state]), (c["code"], c["section"])
        assert locked == set(cat.STATE_LOCKED[state]), (c["code"], c["section"])
        assert (c["el_locked_at"] is not None) == (state == "done")
        results = q(db, "SELECT count(*) AS n FROM co_attainment WHERE offering_id = %s", c["offering_id"])[0]["n"]
        assert (results > 0) == (state == "done"), (c["code"], c["section"])
    states = Counter(s for fac in by_faculty.values() for s in fac)
    assert {"done", "cie2", "cie2_saved", "setup"} <= set(states)
    assert all(len(s) >= 2 for s in by_faculty.values())          # every login has a mix
    assert len(by_faculty) == 4


def test_past_and_finished_classes_are_computed(db):
    rows = q(db, """SELECT o.offering_id, o.academic_year, o.el_locked_at,
                           (SELECT count(*) FROM course_outcome co WHERE co.course_id = o.course_id) AS cos,
                           (SELECT count(*) FROM co_attainment ca WHERE ca.offering_id = o.offering_id) AS co_rows,
                           (SELECT count(*) FROM po_attainment pa WHERE pa.offering_id = o.offering_id) AS po_rows,
                           (SELECT bool_and(locked) FROM assessment a WHERE a.offering_id = o.offering_id) AS locked
                    FROM course_offering o WHERE o.academic_year <> '2026-27'""")
    assert len(rows) == 48
    for r in rows:
        assert r["locked"] and r["el_locked_at"] is not None
        assert r["co_rows"] == r["cos"] and r["po_rows"] > 0
    # each class is judged by the rule version of its term
    assert {r["config_id"] for r in q(db, """SELECT DISTINCT ca.config_id FROM co_attainment ca
                                             JOIN course_offering o USING (offering_id)
                                             WHERE o.academic_year = '2023-24'""")} == {1}


def test_planted_root_cause_ranks_first(db, built):
    cp = next(c for c in built.classes if c.current and (c.code, c.section) == cat.PLANT_CLASS)
    weak, cause, decoy = (built.co_id[cat.PLANT[k]] for k in ("weak", "cause", "decoy"))
    level = q(db, "SELECT level FROM co_attainment WHERE offering_id = %s AND co_id = %s", cp.offering_id, weak)
    assert level[0]["level"] < cat.CONFIG_COMMON["co_target_level"]
    others = q(db, "SELECT level FROM co_attainment WHERE offering_id = %s AND co_id <> %s", cp.offering_id, weak)
    assert all(r["level"] >= cat.CONFIG_COMMON["co_target_level"] for r in others)   # one CO below target
    result = {r["up_co_id"]: r for r in q(db, "SELECT * FROM fn_root_cause(%s, %s)", cp.offering_id, weak)}
    top = min((r for r in result.values() if r["passes"]), key=lambda r: r["likely_cause_rank"])
    assert top["up_co_id"] == cause and top["likely_cause_rank"] == 1
    assert top["correlation"] >= 0.6 and top["n"] >= 20
    assert top["up_final_level"] < cat.CONFIG_COMMON["co_target_level"]          # genuinely weak upstream
    assert not result[decoy]["passes"]


# ---------------------------------------------------------------- sample scans

@pytest.fixture(scope="module")
def samples(built, tmp_path_factory):
    from api.ocr.digits import MNIST_CACHE
    if not MNIST_CACHE.exists():
        pytest.skip("models/mnist.npz is missing (python -m scripts.train_digits)")
    return g.write_samples(built, tmp_path_factory.mktemp("samples"))


def test_sample_scans_are_the_presenters_unscanned_sittings(built, samples):
    expected = {f"{code}-{section}-{s}.pdf"
                for (code, section), (fac, state) in cat.CURRENT_CLASSES.items() if fac == cat.PRESENTER
                for s in cat.SITTINGS if s not in cat.STATE_SITTINGS[state]}
    assert {p.name for p in samples} == expected
    assert f"{cat.PRESENTER_CLASS[0]}-{cat.PRESENTER_CLASS[1]}-CIE3.pdf" in expected


def test_sample_ground_truth_matches_the_database(db, samples):
    for pdf in samples:
        key = json.loads(pdf.with_suffix(".json").read_text())
        meta, paper = key["meta"], key["paper"]
        o = q(db, """SELECT o.offering_id, c.code, c.title, o.academic_year, o.term, o.section, c.course_id
                     FROM course_offering o JOIN course c USING (course_id) WHERE o.offering_id = %s""",
              meta["offering_id"])[0]
        assert (o["code"], o["academic_year"], o["term"], o["section"]) == (
            meta["course"], meta["academic_year"], meta["term"], meta["section"]) == (
            paper["code"], "2026-27", "odd", pdf.stem.split("-")[1])
        enrolled = {r["usn"] for r in q(db, "SELECT usn FROM enrollment WHERE offering_id = %s", o["offering_id"])}
        written = [s["usn"] for s in key["sheets"]]
        assert len(written) == len(set(written)) and set(written) | set(key["absent"]) == enrolled
        assert not set(written) & set(key["absent"])
        cos = {r["co_number"] for r in q(db, "SELECT co_number FROM course_outcome WHERE course_id = %s", o["course_id"])}
        questions = paper["questions"]
        assert [x["q_no"] for x in questions] == [f"Q{i}" for i in range(1, len(questions) + 1)] and len(questions) <= 20
        assert all(len(x["cos"]) == 1 and x["cos"][0] in cos for x in questions)
        assert paper["max_marks"] == sum(x["max_marks"] for x in questions)
        for s in key["sheets"]:
            assert all(0 <= s["marks"][x["q_no"]] <= x["max_marks"] for x in questions)
            assert s["total"] == sum(s["marks"].values())
        if meta["sitting"] == "SEE":
            assert paper["max_marks"] == 100 and {x["part"] for x in questions} == {None}
            sitting_papers = q(db, "SELECT 1 FROM assessment WHERE offering_id = %s AND type = 'SEE'", o["offering_id"])
        else:
            n = int(meta["sitting"][-1])
            assert sum(x["max_marks"] for x in questions if x["part"] == "A") == 10
            assert sum(x["max_marks"] for x in questions if x["part"] == "B") in (40, 50)
            sitting_papers = q(db, "SELECT 1 FROM assessment WHERE offering_id = %s AND cie_no = %s",
                               o["offering_id"], n)
        assert sitting_papers == []                       # not scanned yet: nothing in the database
        with fitz.open(pdf) as doc:
            assert doc.page_count == len(key["sheets"]) + 1
