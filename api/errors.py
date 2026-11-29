"""Database errors as plain answers for the faculty member.

The database rules (002_integrity.sql, 004_engine.sql) raise their own SQLSTATEs in class CP with
messages already written for a teacher; row-level security raises 42501. Both are "a rule refused
the change" and come back as 409. A few messages name internal ids, so they get a plainer text here.
"""

import re

import psycopg
from fastapi import Request
from fastapi.responses import JSONResponse

NOT_FOUND = "CP010"

# SQLSTATE -> HTTP status for errors outside the CP class.
STATUS = {
    "42501": 409,   # not allowed (row-level security, another teacher's class)
    "23505": 409,   # already exists
    "23503": 409,   # still used elsewhere / unknown reference
    "23514": 400,   # a CHECK constraint
    "22023": 409,   # e.g. unlocking something that is not locked
    "23P01": 409,   # overlapping rule versions
    "55P03": 409,   # lock not available (another computation is running)
    "57014": 409,   # statement cancelled by lock_timeout
}

# Messages that would show internal ids are replaced by these.
PLAIN = {
    "CP003": "That does not belong to this class's course or programme.",
    "CP004": "The CO weights of a question must add up to 1.",
    "42501": "This belongs to another faculty member's class.",
    "23505": "That already exists.",
    "23503": "That is still used elsewhere, so it cannot be removed or changed.",
    "23514": "A value is outside what is allowed.",
    "55P03": "Another computation for this class is running; try again in a moment.",
    "57014": "Another computation for this class is running; try again in a moment.",
}

# Trigger function -> the trigger (or procedure) name shown on "How the system works".
BY = {
    "trg_check_mark": "mark_guard",
    "trg_question_frozen": "question_frozen",
    "trg_question_co_scope": "question_co_scope",
    "trg_weight_sum": "question_weight_sum",
    "trg_co_po_scope": "co_po_scope",
    "trg_course_prerequisite_acyclic": "course_prerequisite_acyclic",
    "trg_co_dependency_check": "co_dependency_check",
    "trg_assessment_lock": "assessment_lock",
    "trg_enrollment_guard": "enrollment_guard",
    "trg_offering_guard": "offering_guard",
    "trg_unlock_log_check": "unlock_log_check",
    "sp_compute_attainment": "sp_compute_attainment",
    "sp_store_attainment": "sp_compute_attainment",
}
_FUNCTION = re.compile(r"(?:PL/pgSQL )?function (\w+)\(")


def sqlstate(exc: psycopg.Error) -> str:
    return exc.sqlstate or ""


def is_refusal(exc: psycopg.Error) -> bool:
    """A database rule refused the change (recorded on the activity feed)."""
    code = sqlstate(exc)
    return (code.startswith("CP") and code != NOT_FOUND) or code == "42501"


def status_of(exc: psycopg.Error) -> int:
    code = sqlstate(exc)
    if code == NOT_FOUND:
        return 404
    if code.startswith("CP"):
        return 409
    return STATUS.get(code, 500)


def message(exc: psycopg.Error) -> str:
    code = sqlstate(exc)
    if code in PLAIN:
        return PLAIN[code]
    diag = exc.diag.message_primary if exc.diag else None
    return diag or str(exc).splitlines()[0]


def refused_by(exc: psycopg.Error) -> str:
    """The trigger, procedure or constraint that refused the change."""
    if sqlstate(exc) == "42501" and "row-level security" in (exc.diag.message_primary or ""):
        return "row-level security"
    for name in _FUNCTION.findall(exc.diag.context or ""):
        if name in BY:
            return BY[name]
    return exc.diag.constraint_name or "check"


async def database_error(request: Request, exc: psycopg.Error) -> JSONResponse:
    """Any database error a route did not handle itself."""
    status = status_of(exc)
    detail = message(exc) if status != 500 else "Something went wrong in the database; please try again."
    return JSONResponse({"detail": detail}, status_code=status)
