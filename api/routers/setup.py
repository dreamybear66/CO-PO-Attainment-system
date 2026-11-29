"""Step 1: the course's outcomes, the CO-PO map and the class list."""

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from api import db
from api.auth import current_user, database
from api.db import User
from api.reply import reply
from api.services import offerings
from api.services import setup as svc

router = APIRouter(prefix="/api/offerings/{offering_id}")


class CourseOutcomeIn(BaseModel):
    co_number: int = Field(ge=1, le=9)
    statement: str = Field(min_length=3, max_length=500)
    bloom_level: int = Field(ge=1, le=6)
    map: dict[int, int] = Field(default_factory=dict)       # po_id -> strength 1-3


class ClassListIn(BaseModel):
    text: str = Field(max_length=200_000)


def _setup(conn, user: User, dbname, offering: dict) -> dict:
    with db.owner(dbname) as own:
        editable = svc.editable(own, offering["course_id"])
    return svc.view(conn, offering, editable)


@router.get("/setup")
def get_setup(offering_id: int, user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        return reply(_setup(conn, user, dbname, offerings.own(conn, offering_id)))


@router.put("/cos")
def save_cos(offering_id: int, body: list[CourseOutcomeIn], user: User = Depends(current_user),
             dbname=Depends(database)):
    cos = [svc.CourseOutcome(c.co_number, c.statement, c.bloom_level, c.map) for c in body]
    for c in cos:
        if any(not 1 <= s <= 3 for s in c.map.values()):
            raise HTTPException(400, f"CO{c.co_number}: a CO-PO strength is 1, 2 or 3.")
    with db.session(user, dbname) as conn:
        offering = offerings.own(conn, offering_id)
        po_ids = {r["po_id"] for r in conn.execute("SELECT po_id FROM program_outcome WHERE program_id = %s",
                                                    (offering["program_id"],))}
    svc.check_outcomes(cos, po_ids)
    with db.owner(dbname) as own:
        if not svc.editable(own, offering["course_id"]):
            raise HTTPException(409, "Marks of this course are locked, so its course outcomes can no longer change.")
    with db.change(user, dbname, "Saved course outcomes and the CO-PO map", table="course_outcome",
                   key={"course_id": offering["course_id"]}) as conn:
        svc.save_outcomes(conn, offering["course_id"], cos)
        return reply(svc.view(conn, offering, True))


@router.post("/students")
def add_students(offering_id: int, body: ClassListIn, user: User = Depends(current_user), dbname=Depends(database)):
    students, errors = svc.parse_class_list(body.text)
    with db.change(user, dbname, f"Added students to the class ({len(students)} in the list)", table="enrollment",
                   key={"offering_id": offering_id}) as conn:
        offerings.own(conn, offering_id)
        added = svc.add_students(conn, offering_id, students)
    return reply({"added": added, "already_there": len(students) - added, "errors": errors})


@router.delete("/students/{usn}", status_code=204)
def remove_student(offering_id: int, usn: str, user: User = Depends(current_user), dbname=Depends(database)):
    usn = usn.strip().upper()
    with db.change(user, dbname, f"Removed {usn} from the class", table="enrollment",
                   key={"offering_id": offering_id, "usn": usn}) as conn:
        offerings.own(conn, offering_id)
        svc.remove_student(conn, offering_id, usn)
    return Response(status_code=204)
