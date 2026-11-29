"""Sign in, who am I, and the read-only reference data (programme, POs, courses, rules)."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api import db
from api.auth import authenticate, current_user, database, issue_token
from api.db import User
from api.reply import reply
from api.services import offerings, results

router = APIRouter(prefix="/api")


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


@router.post("/login")
def login(body: LoginIn, dbname=Depends(database)):
    user = authenticate(body.username, body.password, dbname)
    if not user:
        raise HTTPException(401, "Wrong username or password.")
    return reply({"token": issue_token(user), "user": user.public()})


@router.get("/me")
def me(user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        row = conn.execute("""
            SELECT f.designation, d.name AS department FROM faculty f JOIN department d USING (dept_id)
            WHERE f.faculty_id = %s""", (user.faculty_id,)).fetchone()
    return reply({**user.public(), **(row or {"designation": None, "department": None})})


def current_term(today: date | None = None) -> dict:
    """August-December is the odd term of YYYY-(YY+1); January-July the even term of the year before."""
    today = today or date.today()
    start = today.year if today.month >= 8 else today.year - 1
    return {"academic_year": f"{start}-{(start + 1) % 100:02d}", "term": "odd" if today.month >= 8 else "even"}


@router.get("/catalog")
def catalog(user: User = Depends(current_user), dbname=Depends(database)):
    term = current_term()
    with db.session(user, dbname) as conn:
        program = offerings.my_program(conn, user.faculty_id)
        pos = conn.execute("SELECT po_id, code, type, statement FROM program_outcome WHERE program_id = %s "
                           "ORDER BY type, po_id", (program["program_id"],)).fetchall()
        courses = conn.execute("SELECT course_id, code, title, credits, semester FROM course WHERE program_id = %s "
                               "ORDER BY semester, code", (program["program_id"],)).fetchall()
        current = conn.execute("""
            SELECT config_id FROM attainment_config
            WHERE program_id = %s AND daterange(valid_from, valid_to) @> fn_term_start(%s, %s)""",
                               (program["program_id"], term["academic_year"], term["term"])).fetchone()
        rule = results.rules_of(conn, current["config_id"] if current else None)
    return reply({"program": program, "pos": pos, "courses": courses, "rules": rule, "current_term": term})
