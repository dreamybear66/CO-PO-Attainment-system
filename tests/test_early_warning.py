"""Early warning (api/services/early_warning.py).

History: six earlier classes of the worked-example course, each with CIE 1 (Quiz 1 + Test 1) and a
SEE, computed, whose marks come from one hidden skill per student and CO, so CIE 1 says something
about the end. Target: a class of 2026-27 with only CIE 1, locked.
"""

import numpy as np
import pytest

from api.services import early_warning
from tests.conftest import add_offering, add_paper, add_students, lock, set_marks

TARGET = 200
HISTORY = [(101, "2021-22", "odd"), (102, "2021-22", "even"), (103, "2022-23", "odd"),
           (104, "2022-23", "even"), (105, "2023-24", "odd"), (106, "2023-24", "even")]
PAPERS = [("QUIZ", 1, 5), ("TEST", 1, 10), ("SEE", None, 10)]       # one question per CO, of this maximum


def add_class(db, oid, year, term, rng, students=40, see=True):
    add_offering(db, oid, year, term)
    people = add_students(db, oid, students)
    papers = []
    for kind, cie, mx in PAPERS if see else PAPERS[:2]:
        base = {"QUIZ": 0, "TEST": 3, "SEE": 6}[kind]
        aid, q = add_paper(db, oid, kind, cie, [(f"Q{base + co}", mx, co) for co in (1, 2, 3)])
        papers.append((aid, mx, [q[f"Q{base + co}"] for co in (1, 2, 3)]))
    rows = []
    for _, eid in people:
        skill = rng.normal(0.62, 0.2, 3)
        for _, mx, qids in papers:
            for co, qid in enumerate(qids):
                rows.append((eid, qid, int(np.clip(round(mx * (skill[co] + rng.normal(0, 0.08))), 0, mx))))
    set_marks(db, rows)
    for aid, _, _ in papers:
        lock(db, aid)


@pytest.fixture
def history(db):
    rng = np.random.default_rng(5)
    for oid, year, term in HISTORY:
        add_class(db, oid, year, term, rng)
        db.execute("CALL sp_compute_attainment(%s)", (oid,))
    add_class(db, TARGET, "2026-27", "odd", rng, see=False)


def test_prediction_for_every_student_and_co(db, history, as_faculty):
    result = early_warning.predict(db, TARGET)
    assert [(s["type"], s["cie_no"]) for s in result["stage"]] == [("QUIZ", 1), ("TEST", 1)]
    assert len(result["predictions"]) == 40 * 3
    assert result["model"]["training_offerings"] == 6 and result["model"]["training_auc"] > 0.7
    flagged = [p for p in result["predictions"] if p["flagged"]]
    assert flagged and all(p["reasons"] for p in flagged)
    conn = as_faculty(1)
    early_warning.save(conn, TARGET, result)
    assert conn.execute("SELECT count(*) AS n FROM early_warning WHERE offering_id = %s", (TARGET,)).fetchone()["n"] == 120


def test_flags_follow_low_marks_so_far(db, history):
    result = early_warning.predict(db, TARGET)
    so_far = {(r[0], r[1]): float(r[2]) for r in db.execute("""
        SELECT e.usn, m.co_id, sum(sm.marks_obtained) / sum(q.max_marks)
        FROM student_question_mark sm JOIN enrollment e USING (enrollment_id)
        JOIN assessment_question q USING (question_id) JOIN question_co_map m USING (question_id)
        WHERE e.offering_id = %s GROUP BY e.usn, m.co_id""", (TARGET,))}
    flagged = [so_far[(p["usn"], p["co_id"])] for p in result["predictions"] if p["flagged"]]
    calm = [so_far[(p["usn"], p["co_id"])] for p in result["predictions"] if not p["flagged"]]
    assert np.mean(flagged) < np.mean(calm)


def test_needs_a_locked_cie_and_earlier_classes(db):
    add_class(db, TARGET, "2026-27", "odd", np.random.default_rng(1), see=False)
    with pytest.raises(early_warning.EarlyWarningError, match="earlier class"):
        early_warning.predict(db, TARGET)
    with db.transaction():
        db.execute("INSERT INTO unlock_log (offering_id, assessment_id, what, reason, faculty_id) "
                   "SELECT %s, assessment_id, type::text, 'start over', 1 FROM assessment WHERE offering_id = %s",
                   (TARGET, TARGET))
        db.execute("UPDATE assessment SET locked = false WHERE offering_id = %s", (TARGET,))
    with pytest.raises(early_warning.EarlyWarningError, match="Lock a CIE"):
        early_warning.predict(db, TARGET)
