"""Question-wise marks: the one validated path into `student_question_mark`.

Marks arrive from a confirmed scan (a whole sitting) or as small corrections typed in the register.
Both are checked here first, row by row, so the teacher sees every problem at once and nothing is
written while any remains; the database triggers (mark_guard, the lock) check again on write, and
every change reaches the audit chain.

A cell is a number of marks, or AB for an absent student (stored as is_absent, counted as 0).
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

ABSENT = {"AB", "A", "ABSENT"}


@dataclass(frozen=True)
class Question:
    question_id: int
    max_marks: Decimal


class MarkProblems(Exception):
    """Some rows cannot be saved; `problems` lists each as {row, usn, q_no, message}."""

    def __init__(self, problems: list[dict]):
        super().__init__(f"{len(problems)} problem(s); nothing was saved")
        self.problems = problems


def parse(cell) -> tuple[Decimal | None, bool, str | None]:
    """(marks, absent, problem) of one cell."""
    if cell is None or (isinstance(cell, str) and not cell.strip()):
        return None, False, "No mark given"
    if isinstance(cell, bool):
        return None, False, f"'{cell}' is not a mark or AB"
    text = cell.strip() if isinstance(cell, str) else str(cell)    # str() keeps 2.5 as 2.5
    if text.upper() in ABSENT:
        return None, True, None
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None, False, f"'{cell}' is not a mark or AB"
    if not value.is_finite():
        return None, False, f"'{cell}' is not a mark or AB"
    return value, False, None


def _limit(value: Decimal) -> str:
    return f"{value.normalize():f}"


def cell_row(enrollment_id: int, q: Question, cell, absent: bool = False) -> tuple[tuple | None, str | None]:
    """The row to save for one cell, or the problem with it."""
    if absent:
        return (enrollment_id, q.question_id, None, True), None
    value, is_absent, problem = parse(cell)
    if problem:
        return None, problem
    if is_absent:
        return (enrollment_id, q.question_id, None, True), None
    if not 0 <= value <= q.max_marks:
        return None, f"{_limit(value)} is outside 0 to {_limit(q.max_marks)}"
    return (enrollment_id, q.question_id, value, False), None


def students(conn, offering_id: int) -> dict[str, int]:
    """USN -> enrollment_id of the class."""
    return {r["usn"]: r["enrollment_id"] for r in conn.execute(
        "SELECT usn, enrollment_id FROM enrollment WHERE offering_id = %s", (offering_id,))}


def save(conn, rows: list[tuple]) -> int:
    """Insert or replace (enrollment_id, question_id, marks, absent) rows in one statement, so the
    register (evaluation) is brought up to date in one pass."""
    if not rows:
        return 0
    cols = list(zip(*rows))
    conn.execute("""
        INSERT INTO student_question_mark (enrollment_id, question_id, marks_obtained, is_absent)
        SELECT * FROM unnest(%s::int[], %s::int[], %s::numeric[], %s::boolean[])
        ON CONFLICT (enrollment_id, question_id)
        DO UPDATE SET marks_obtained = EXCLUDED.marks_obtained, is_absent = EXCLUDED.is_absent
        WHERE (student_question_mark.marks_obtained, student_question_mark.is_absent)
              IS DISTINCT FROM (EXCLUDED.marks_obtained, EXCLUDED.is_absent)
    """, (list(cols[0]), list(cols[1]), list(cols[2]), list(cols[3])))
    return len(rows)
