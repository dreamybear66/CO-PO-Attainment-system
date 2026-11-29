"""The acceptance example worked by hand (db/seed/worked_example.sql): CO levels 3/2/0 at
80.00/65.00/45.00 %, PO1 2.17, PO2 1.20."""

from decimal import Decimal

from tests.conftest import raises_sqlstate


def compute(conn):
    conn.execute("CALL sp_compute_attainment(1)")


def test_co_levels_and_percentages(db):
    compute(db)
    rows = db.execute("SELECT co_id, students, pct_attained, level FROM co_attainment "
                      "WHERE offering_id = 1 ORDER BY co_id").fetchall()
    assert rows == [(1, 60, Decimal("80.00"), 3), (2, 60, Decimal("65.00"), 2), (3, 60, Decimal("45.00"), 0)]


def test_po_values(db):
    compute(db)
    rows = db.execute("SELECT po_id, attainment FROM po_attainment WHERE offering_id = 1 ORDER BY po_id").fetchall()
    assert rows == [(1, Decimal("2.17")), (2, Decimal("1.20"))]


def test_exactly_the_target_counts_as_attained(db):
    # CO3: 6/10 is exactly 60 %, so those 27 students attain it (>= boundary).
    n = db.execute("SELECT count(*) FROM student_co_score WHERE offering_id = 1 AND co_id = 3 AND pct >= 60").fetchone()[0]
    assert n == 27


def test_the_teacher_computes_the_same_as_the_owner(db, as_faculty):
    compute(as_faculty(1))
    assert db.execute("SELECT array_agg(level::int ORDER BY co_id) FROM co_attainment WHERE offering_id = 1").fetchone()[0] == [3, 2, 0]


def test_compute_needs_every_paper_locked(db):
    db.execute("INSERT INTO assessment (offering_id, type, cie_no, name, max_marks) VALUES (1, 'QUIZ', 1, 'Quiz 1', 10)")
    with raises_sqlstate("CP012"):
        compute(db)


def test_compute_needs_every_co_tested(db):
    db.execute("INSERT INTO course_outcome (course_id, co_number, statement, bloom_level) VALUES (1, 4, 'Untested CO', 2)")
    with raises_sqlstate("CP013"):
        compute(db)
