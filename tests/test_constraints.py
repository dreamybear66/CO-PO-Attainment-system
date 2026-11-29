"""The rules the database enforces (002_integrity.sql): mark range, lock completeness, locked marks,
unlock with a reason, EL lock, the class list while locked, the mark register, scopes and cycles."""

from decimal import Decimal

import pytest

from tests.conftest import add_offering, add_paper, add_students, lock, raises_sqlstate, set_marks


@pytest.fixture
def cie(db):
    """Offering 2 of course 1 (faculty 1, 2026-27 odd) with 3 students and an unlocked Quiz 1
    (Q1 CO1 5 marks, Q2 CO2 5 marks) and Test 1 (Q3 CO1 20, Q4 CO3 20)."""
    add_offering(db, 2)
    students = add_students(db, 2, 3)
    quiz, qq = add_paper(db, 2, "QUIZ", 1, [("Q1", 5, 1), ("Q2", 5, 2)])
    test, tq = add_paper(db, 2, "TEST", 1, [("Q3", 20, 1), ("Q4", 20, 3)])
    return {"students": students, "quiz": quiz, "test": test, "q": {**qq, **tq}}


def fill(db, cie, marks=(4, 3, 15, 12)):
    set_marks(db, [(eid, cie["q"][q], m) for _, eid in cie["students"] for q, m in zip(("Q1", "Q2", "Q3", "Q4"), marks)])


# ---------------------------------------------------------------- marks

def test_mark_above_the_question_maximum_is_refused(db, cie):
    with raises_sqlstate("CP002"):
        set_marks(db, [(cie["students"][0][1], cie["q"]["Q1"], 6)])


def test_mark_for_a_student_outside_the_class_is_refused(db, cie):
    with raises_sqlstate("CP003"):
        set_marks(db, [(1, cie["q"]["Q1"], 3)])          # enrollment 1 is in offering 1


def test_locked_marks_cannot_change(db):
    with raises_sqlstate("CP001"):
        db.execute("UPDATE student_question_mark SET marks_obtained = 10 WHERE enrollment_id = 1 AND question_id = 1")
    with raises_sqlstate("CP001"):
        db.execute("DELETE FROM student_question_mark WHERE enrollment_id = 1")
    with raises_sqlstate("CP001"):
        db.execute("UPDATE assessment_question SET max_marks = 20 WHERE question_id = 1")
    with raises_sqlstate("CP001"):
        db.execute("UPDATE question_co_map SET co_id = 2 WHERE question_id = 1")


# ---------------------------------------------------------------- lock and unlock

def test_lock_needs_every_mark(db, cie):
    set_marks(db, [(cie["students"][0][1], cie["q"]["Q1"], 4)])
    with raises_sqlstate("CP006"):
        lock(db, cie["quiz"])
    fill(db, {**cie, "students": cie["students"][1:]})
    set_marks(db, [(cie["students"][0][1], cie["q"][q], None) for q in ("Q2", "Q3", "Q4")])   # AB counts as entered
    lock(db, cie["quiz"])
    lock(db, cie["test"])
    assert db.execute("SELECT bool_and(locked AND locked_at IS NOT NULL) FROM assessment WHERE offering_id = 2").fetchone()[0]


def test_lock_needs_question_maxima_to_add_up(db, cie):
    fill(db, cie)
    db.execute("UPDATE assessment SET max_marks = 11 WHERE assessment_id = %s", (cie["quiz"],))
    with raises_sqlstate("CP006"):
        lock(db, cie["quiz"])


def test_unlock_without_a_reason_is_refused(db):
    with raises_sqlstate("CP007"):
        db.execute("UPDATE assessment SET locked = false, locked_at = NULL WHERE assessment_id = 1")


def test_unlock_with_a_reason_clears_the_results(db):
    db.execute("CALL sp_compute_attainment(1)")
    assert db.execute("SELECT count(*) FROM co_attainment WHERE offering_id = 1").fetchone()[0] == 3
    with db.transaction():
        db.execute("INSERT INTO unlock_log (offering_id, assessment_id, what, reason, faculty_id) "
                   "VALUES (1, 1, 'SEE', 'Wrong mark entered for one student', 1)")
        db.execute("UPDATE assessment SET locked = false, locked_at = NULL WHERE assessment_id = 1")
    assert db.execute("SELECT locked FROM assessment WHERE assessment_id = 1").fetchone()[0] is False
    assert db.execute("SELECT count(*) FROM co_attainment WHERE offering_id = 1").fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM po_attainment WHERE offering_id = 1").fetchone()[0] == 0


def test_a_reason_from_another_transaction_does_not_unlock(db):
    db.execute("INSERT INTO unlock_log (offering_id, assessment_id, what, reason, faculty_id) "
               "VALUES (1, 1, 'SEE', 'Written in its own transaction', 1)")
    with raises_sqlstate("CP007"):
        db.execute("UPDATE assessment SET locked = false WHERE assessment_id = 1")


def test_a_short_reason_or_an_unlocked_paper_is_refused(db, cie):
    with raises_sqlstate("23514"):
        db.execute("INSERT INTO unlock_log (offering_id, assessment_id, what, reason, faculty_id) "
                   "VALUES (1, 1, 'SEE', 'oops', 1)")
    with raises_sqlstate("22023"):
        db.execute("INSERT INTO unlock_log (offering_id, assessment_id, what, reason, faculty_id) "
                   "VALUES (2, %s, 'QUIZ', 'Not locked at all', 1)", (cie["quiz"],))


def test_nobody_joins_a_class_with_locked_marks(db):
    db.execute("INSERT INTO student (usn, name, admission_year) VALUES ('1RV25WX999', 'Late Joiner', 2025)")
    with raises_sqlstate("CP001"):
        db.execute("INSERT INTO enrollment (offering_id, usn) VALUES (1, '1RV25WX999')")


# ---------------------------------------------------------------- EL

def test_el_lock_and_unlock(db, cie):
    (u1, e1), (u2, e2), (u3, e3) = cie["students"]
    db.execute("UPDATE enrollment SET el_marks = 15 WHERE enrollment_id IN (%s, %s)", (e1, e2))
    with raises_sqlstate("CP006"):                                   # one student has no EL mark
        db.execute("UPDATE course_offering SET el_locked_at = now() WHERE offering_id = 2")
    with raises_sqlstate("CP002"):
        db.execute("UPDATE enrollment SET el_marks = 25 WHERE enrollment_id = %s", (e3,))
    db.execute("UPDATE enrollment SET el_absent = true WHERE enrollment_id = %s", (e3,))
    db.execute("UPDATE course_offering SET el_locked_at = now() WHERE offering_id = 2")
    with raises_sqlstate("CP001"):
        db.execute("UPDATE enrollment SET el_marks = 16 WHERE enrollment_id = %s", (e1,))
    with raises_sqlstate("CP001"):
        db.execute("UPDATE course_offering SET el_max = 25 WHERE offering_id = 2")
    with raises_sqlstate("CP007"):
        db.execute("UPDATE course_offering SET el_locked_at = NULL WHERE offering_id = 2")
    with db.transaction():
        db.execute("INSERT INTO unlock_log (offering_id, what, reason, faculty_id) VALUES (2, 'EL', 'Re-marked a project', 1)")
        db.execute("UPDATE course_offering SET el_locked_at = NULL WHERE offering_id = 2")
    db.execute("UPDATE enrollment SET el_marks = 16 WHERE enrollment_id = %s", (e1,))


# ---------------------------------------------------------------- the mark register

def test_register_equals_the_question_marks(db, cie):
    fill(db, cie, (4, 3, 15, 12))
    rows = db.execute("SELECT cie_no, quiz_marks, test_marks FROM evaluation WHERE enrollment_id = %s",
                      (cie["students"][0][1],)).fetchall()
    assert rows == [(1, Decimal("7.00"), Decimal("27.00"))]
    db.execute("UPDATE student_question_mark SET marks_obtained = NULL, is_absent = true "
               "WHERE enrollment_id = %s AND question_id = %s", (cie["students"][0][1], cie["q"]["Q3"]))
    assert db.execute("SELECT test_marks FROM evaluation WHERE enrollment_id = %s",
                      (cie["students"][0][1],)).fetchone()[0] == Decimal("12.00")     # AB counts 0
    db.execute("DELETE FROM student_question_mark WHERE question_id IN (%s, %s)", (cie["q"]["Q1"], cie["q"]["Q2"]))
    assert db.execute("SELECT quiz_marks FROM evaluation WHERE enrollment_id = %s",
                      (cie["students"][0][1],)).fetchone()[0] is None


def test_see_total_follows_the_see_marks(db):
    assert db.execute("SELECT see_marks FROM enrollment WHERE enrollment_id = 1").fetchone()[0] == Decimal("21.00")  # 8+7+6
    assert db.execute("SELECT see_marks FROM enrollment WHERE enrollment_id = 60").fetchone()[0] == Decimal("12.00")  # 4+3+5
    total = db.execute("SELECT sum(see_marks) FROM enrollment WHERE offering_id = 1").fetchone()[0]
    marks = db.execute("SELECT sum(marks_obtained) FROM student_question_mark").fetchone()[0]
    assert total == marks


def test_the_register_cannot_be_written_by_a_teacher(db, as_faculty, cie):
    fill(db, cie)
    with raises_sqlstate("42501"):
        as_faculty(1).execute("UPDATE evaluation SET quiz_marks = 10")


# ---------------------------------------------------------------- scopes and cycles

def test_co_maps_only_to_its_programme(db):
    db.execute("INSERT INTO department (dept_id, name) VALUES (2, 'Other')")
    db.execute("INSERT INTO program (program_id, dept_id, name, degree) VALUES (2, 2, 'Other', 'B.E.')")
    db.execute("INSERT INTO program_outcome (po_id, program_id, code, type, statement) VALUES (9, 2, 'PO1', 'PO', 'x')")
    with raises_sqlstate("CP003"):
        db.execute("INSERT INTO co_po_map (co_id, po_id, strength) VALUES (1, 9, 2)")


def test_question_tagged_only_with_its_own_course(db, cie):
    db.execute("INSERT INTO course (course_id, code, title, credits, semester, program_id) VALUES (2, 'UP101', 'Up', 3, 3, 1)")
    db.execute("INSERT INTO course_outcome (co_id, course_id, co_number, statement, bloom_level) VALUES (20, 2, 1, 'up', 2)")
    with raises_sqlstate("CP003"):
        db.execute("INSERT INTO question_co_map (question_id, co_id, weight) VALUES (%s, 20, 1)", (cie["q"]["Q1"],))


def test_question_weights_add_up_to_one(db, cie):
    with raises_sqlstate("CP004"):
        with db.transaction():
            db.execute("UPDATE question_co_map SET weight = 0.5 WHERE question_id = %s", (cie["q"]["Q1"],))


def test_prerequisite_and_dependency_cycles_are_refused(db):
    db.execute("INSERT INTO course (course_id, code, title, credits, semester, program_id) VALUES "
               "(2, 'UP101', 'Up', 3, 3, 1), (3, 'UP201', 'Up two', 3, 2, 1)")
    db.execute("INSERT INTO course_outcome (co_id, course_id, co_number, statement, bloom_level) VALUES "
               "(20, 2, 1, 'up', 2), (30, 3, 1, 'up two', 2)")
    db.execute("INSERT INTO course_prerequisite VALUES (1, 2), (2, 3)")
    with raises_sqlstate("CP005"):
        db.execute("INSERT INTO course_prerequisite VALUES (3, 1)")
    db.execute("INSERT INTO co_dependency (co_id, prereq_co_id, strength) VALUES (1, 20, 3), (20, 30, 2)")
    with raises_sqlstate("CP005"):                       # CO30's course does not build on course 1
        db.execute("INSERT INTO co_dependency (co_id, prereq_co_id, strength) VALUES (30, 1, 2)")
    with raises_sqlstate("CP005"):                       # course 1 is not a prerequisite of course 2
        db.execute("INSERT INTO co_dependency (co_id, prereq_co_id, strength) VALUES (20, 2, 2)")
