"""Student scores (003_scores.sql): the best 2 of 3 CIEs, the CO score from quiz, test and SEE,
and the final total out of 100 with EL."""

from decimal import Decimal

import pytest

from tests.conftest import add_offering, add_paper, add_students, set_marks

# (quiz out of 10 on CO1, test out of 40 on CO2) per CIE, and SEE (CO1 out of 50, CO2 out of 50).
A = {"cie": [(8, 32), (2, 18), (6, 24)], "see": (30, 30), "el": 16}      # CIE % 80, 40, 60
B = {"cie": [(5, 20), (5, 20), (5, 20)], "see": (25, 25), "el": None}    # a three-way tie


@pytest.fixture
def term(db):
    add_offering(db, 2)
    students = dict(add_students(db, 2, 2))
    usn_a, usn_b = sorted(students)
    papers = {}
    for n in (1, 2, 3):
        papers[("QUIZ", n)] = add_paper(db, 2, "QUIZ", n, [("Q1", 10, 1)])[1]["Q1"]
        papers[("TEST", n)] = add_paper(db, 2, "TEST", n, [("Q2", 40, 2)])[1]["Q2"]
    see = add_paper(db, 2, "SEE", None, [("Q1", 50, 1), ("Q2", 50, 2)])[1]
    rows = []
    for usn, s in ((usn_a, A), (usn_b, B)):
        e = students[usn]
        for n, (quiz, test) in enumerate(s["cie"], start=1):
            rows += [(e, papers[("QUIZ", n)], quiz), (e, papers[("TEST", n)], test)]
        rows += [(e, see["Q1"], s["see"][0]), (e, see["Q2"], s["see"][1])]
        if s["el"] is not None:
            db.execute("UPDATE enrollment SET el_marks = %s WHERE enrollment_id = %s", (s["el"], e))
    set_marks(db, rows)
    return usn_a, usn_b


def test_best_two_cies_are_kept_ties_to_the_earlier(db, term):
    usn_a, usn_b = term
    rows = dict(((r[0], r[1]), (r[2], r[3])) for r in db.execute(
        "SELECT usn, cie_no, pct, kept FROM student_cie_result WHERE offering_id = 2"))
    assert rows[(usn_a, 1)] == (Decimal("80.00"), True)
    assert rows[(usn_a, 2)] == (Decimal("40.00"), False)
    assert rows[(usn_a, 3)] == (Decimal("60.00"), True)
    assert [rows[(usn_b, n)][1] for n in (1, 2, 3)] == [True, True, False]


def test_co_score_leaves_out_the_dropped_cie(db, term):
    usn_a, _ = term
    scores = dict(db.execute("SELECT co_id, round(pct, 2) FROM student_co_score WHERE offering_id = 2 AND usn = %s",
                             (usn_a,)).fetchall())
    # CO1: quiz (8+6)/20 = 70 % weight 20, SEE 30/50 = 60 % weight 50 -> 62.86
    # CO2: test (32+24)/80 = 70 % weight 30, SEE 60 % weight 50 -> 63.75
    assert scores == {1: Decimal("62.86"), 2: Decimal("63.75")}


def test_final_total_out_of_100(db, term):
    usn_a, usn_b = term
    rows = {r[0]: r[1:] for r in db.execute(
        "SELECT usn, dropped_cies, cie_pct, el_got, see_got, total, out_of FROM student_final_marks WHERE offering_id = 2")}
    dropped, cie_pct, el, see, total, out_of = rows[usn_a]
    # CIE (80+60)/2 = 70 % of 30 = 21; EL 16/20 of 20 = 16; SEE 60/100 of 50 = 30.
    assert (dropped, cie_pct, el, see, total, out_of) == ([2], Decimal("70"), Decimal("16.00"), Decimal("60.00"),
                                                         Decimal("67.00"), Decimal("100"))
    # No EL mark yet: the total so far is out of 80 (CIE 30 + SEE 50).
    assert rows[usn_b][0] == [3] and rows[usn_b][5] == Decimal("80")
