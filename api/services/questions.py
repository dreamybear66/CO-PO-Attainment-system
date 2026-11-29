"""A paper's questions: number, maximum, CO tags (equal weights) and Bloom level.

Questions keep the numbers printed on the paper (a CIE's quiz is Q1-Q5 and its test Q6-Q11), which
are also the rows of the answer-sheet cover page, so one sitting never has two questions with the
same number. Saving a paper whose question numbers and maxima are unchanged only re-tags them and
keeps the marks; a paper whose shape changed gets new questions (its old marks go with the old ones).
"""

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal


@dataclass(frozen=True)
class Question:
    q_no: str
    max_marks: Decimal
    cos: tuple[int, ...]            # CO numbers
    bloom: int | None


def number(q_no: str) -> int:
    """Q7 -> 7, Q10a -> 10: the order questions are listed in."""
    digits = "".join(ch for ch in q_no if ch.isdigit())
    return int(digits) if digits else 0


def weights(n: int) -> list[Decimal]:
    """Equal CO weights that add up to exactly 1 at three decimals (0.333, 0.333, 0.334)."""
    base = (Decimal(1) / n).quantize(Decimal("0.001"), rounding=ROUND_DOWN)
    return [base] * (n - 1) + [Decimal(1) - base * (n - 1)]


def saved(conn, assessment_id: int) -> list[Question]:
    rows = conn.execute("""
        SELECT q.q_no, q.max_marks, q.bloom_level,
               coalesce(array_agg(co.co_number ORDER BY co.co_number)
                        FILTER (WHERE co.co_number IS NOT NULL), '{}') AS cos
        FROM assessment_question q
        LEFT JOIN question_co_map m USING (question_id)
        LEFT JOIN course_outcome co ON co.co_id = m.co_id
        WHERE q.assessment_id = %s GROUP BY q.question_id""", (assessment_id,)).fetchall()
    out = [Question(r["q_no"], Decimal(r["max_marks"]), tuple(r["cos"]), r["bloom_level"]) for r in rows]
    return sorted(out, key=lambda q: (number(q.q_no), q.q_no))


def _shape(qs: list[Question]) -> set[tuple[str, Decimal]]:
    return {(q.q_no, Decimal(q.max_marks).normalize()) for q in qs}


def _tag(conn, question_id: int, q: Question, co_ids: dict[int, int]) -> None:
    for co, w in zip(q.cos, weights(len(q.cos))):
        conn.execute("INSERT INTO question_co_map (question_id, co_id, weight) VALUES (%s, %s, %s)",
                     (question_id, co_ids[co], w))


def replace(conn, assessment_id: int, qs: list[Question], co_ids: dict[int, int]) -> bool:
    """Save `qs` as the paper's questions; co_ids maps CO number -> co_id. Returns False when
    nothing changed. The paper's maximum follows its questions (the lock checks they agree)."""
    old = saved(conn, assessment_id)
    norm = sorted((Question(q.q_no, Decimal(q.max_marks), tuple(sorted(q.cos)), q.bloom) for q in qs),
                  key=lambda q: (number(q.q_no), q.q_no))
    if [(q.q_no, q.max_marks.normalize(), q.cos, q.bloom) for q in old] == \
            [(q.q_no, q.max_marks.normalize(), q.cos, q.bloom) for q in norm]:
        return False
    ids = {r["q_no"]: r["question_id"] for r in conn.execute(
        "SELECT q_no, question_id FROM assessment_question WHERE assessment_id = %s", (assessment_id,))}
    if _shape(old) == _shape(norm):
        conn.execute("DELETE FROM question_co_map WHERE question_id = ANY(%s)", (list(ids.values()),))
        for q in norm:
            conn.execute("UPDATE assessment_question SET bloom_level = %s WHERE question_id = %s",
                         (q.bloom, ids[q.q_no]))
            _tag(conn, ids[q.q_no], q, co_ids)
        return True
    if ids:
        conn.execute("DELETE FROM assessment_question WHERE assessment_id = %s", (assessment_id,))
    for q in norm:
        qid = conn.execute("INSERT INTO assessment_question (assessment_id, q_no, max_marks, bloom_level) "
                           "VALUES (%s, %s, %s, %s) RETURNING question_id",
                           (assessment_id, q.q_no, q.max_marks, q.bloom)).fetchone()["question_id"]
        _tag(conn, qid, q, co_ids)
    total = sum(q.max_marks for q in norm)
    conn.execute("UPDATE assessment SET max_marks = %s WHERE assessment_id = %s AND max_marks <> %s",
                 (total, assessment_id, total))
    return True
