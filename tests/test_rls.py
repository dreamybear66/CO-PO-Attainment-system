"""Row-level security (007_security.sql): a faculty member sees and changes only their own classes."""

import pytest

from tests.conftest import add_faculty, add_offering, add_students, raises_sqlstate


@pytest.fixture
def two_teachers(db):
    """Faculty 1 teaches offering 1 (the worked example); faculty 2 teaches offering 2 of the same course."""
    add_faculty(db, 2, "fac_b")
    add_offering(db, 2, faculty_id=2)
    add_students(db, 2, 2)
    db.execute("CALL sp_compute_attainment(1)")


def count(conn, table):
    return conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]       # fixed table names


def test_each_teacher_sees_only_their_own_classes(two_teachers, as_faculty):
    a, b = as_faculty(1), as_faculty(2)
    assert [r["offering_id"] for r in a.execute("SELECT offering_id FROM course_offering")] == [1]
    assert [r["offering_id"] for r in b.execute("SELECT offering_id FROM course_offering")] == [2]
    assert count(a, "enrollment") == 60 and count(b, "enrollment") == 2
    assert count(b, "student_question_mark") == 0 and count(b, "evaluation") == 0
    assert count(b, "co_attainment") == 0 and count(b, "po_attainment") == 0
    assert count(b, "student_final_marks") == 2 and count(b, "student_co_score") == 0
    assert count(b, "student") == 2                                          # only their own students
    assert count(b, "course_outcome") == 3                                   # the catalogue is shared


def test_another_teachers_marks_cannot_be_changed(two_teachers, as_faculty):
    b = as_faculty(2)
    assert b.execute("UPDATE student_question_mark SET marks_obtained = 0").rowcount == 0
    assert b.execute("DELETE FROM enrollment WHERE offering_id = 1").rowcount == 0
    assert b.execute("UPDATE course_offering SET el_max = 30 WHERE offering_id = 1").rowcount == 0
    with raises_sqlstate("42501"):
        b.execute("INSERT INTO student_question_mark VALUES (1, 1, 5, false)")
    with raises_sqlstate("42501"):
        b.execute("INSERT INTO course_offering (course_id, academic_year, term, faculty_id, section) "
                  "VALUES (1, '2026-27', 'odd', 1, 'B')")                    # a class for someone else


def test_teacher_cannot_insert_derived_or_lock_columns(two_teachers, as_faculty):
    b = as_faculty(2)
    with raises_sqlstate("42501"):                                           # SEE total comes only from scans
        b.execute("INSERT INTO enrollment (offering_id, usn, see_marks) VALUES (2, '1RV25WX001', 90)")
    with raises_sqlstate("42501"):                                           # a class cannot start EL-locked
        b.execute("INSERT INTO course_offering (course_id, academic_year, term, faculty_id, section, el_locked_at) "
                  "VALUES (1, '2026-27', 'odd', 2, 'C', now())")
    b.execute("INSERT INTO enrollment (offering_id, usn) VALUES (2, '1RV25WX001')")   # the allowed columns work


def test_another_teacher_cannot_compute_or_analyse(two_teachers, as_faculty):
    b = as_faculty(2)
    with raises_sqlstate("42501"):
        b.execute("CALL sp_compute_attainment(1)")
    with raises_sqlstate("42501"):
        b.execute("SELECT * FROM fn_root_cause(1, 3)")
    with raises_sqlstate("42501"):
        b.execute("SELECT * FROM fn_student_root_cause(1)")


def test_unlock_reasons_and_scenarios_are_signed_by_the_caller(two_teachers, as_faculty):
    a = as_faculty(1)
    with raises_sqlstate("42501"):
        a.execute("INSERT INTO unlock_log (offering_id, assessment_id, what, reason, faculty_id) "
                  "VALUES (1, 1, 'SEE', 'Signed as somebody else', 2)")
    with raises_sqlstate("42501"):
        a.execute("INSERT INTO whatif_scenario (offering_id, base_config_id, created_by, name, target_pct, l3_pct, "
                  "l2_pct, l1_pct, co_target_level, po_target_level) VALUES (1, 1, 2, 'x', 60, 70, 60, 50, 2, 2)")


def test_faculty_id_is_trusted_only_under_the_faculty_role(migrated, db):
    import psycopg

    from api import config
    from tests.conftest import TEST_DB
    with psycopg.connect(config.api_dsn(TEST_DB), autocommit=True) as conn:
        conn.execute("SELECT set_config('app.faculty_id', '1', false)")
        with raises_sqlstate("42501"):                                       # the bare API login reads nothing
            conn.execute("SELECT * FROM course_offering")
