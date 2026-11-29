"""Step 7: students' final marks, weak COs, early warning and one student's detail."""

from fastapi import APIRouter, Depends, HTTPException

from api import db
from api.auth import current_user, database
from api.db import User
from api.reply import reply
from api.services import early_warning, offerings
from api.services import students as svc

router = APIRouter(prefix="/api/offerings/{offering_id}")


@router.get("/students")
def list_students(offering_id: int, user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        offerings.own(conn, offering_id)
        return reply(svc.overview(conn, offering_id))


@router.get("/students/{usn}")
def student_detail(offering_id: int, usn: str, user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        offerings.own(conn, offering_id)
        return reply(svc.detail(conn, offering_id, usn.strip().upper()))


@router.post("/early-warning")
def run_early_warning(offering_id: int, user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        offerings.own(conn, offering_id)        # another teacher's class is invisible (404)
    try:
        return reply(svc.run_early_warning(user, dbname, offering_id))
    except early_warning.EarlyWarningError as exc:
        raise HTTPException(409, str(exc)) from None
