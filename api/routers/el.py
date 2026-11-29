"""Experiential learning (EL): one typed mark per student, locked like a paper."""

from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from api import db
from api.auth import current_user, database
from api.db import User
from api.reply import reply
from api.routers.sittings import Cell, UnlockIn, problems_reply, reason_of
from api.services import el as svc
from api.services import marks as mk
from api.services import offerings

router = APIRouter(prefix="/api/offerings/{offering_id}/el")


class ElRowIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    usn: str = Field(max_length=20)
    marks: Cell = None
    absent: bool = False


class ElIn(BaseModel):
    el_max: Decimal | None = Field(default=None, gt=0, le=1000)
    rows: list[ElRowIn] = Field(default_factory=list, max_length=2000)


@router.get("")
def get_el(offering_id: int, user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        offerings.own(conn, offering_id)
        return reply(svc.view(conn, offering_id))


@router.put("")
def save_el(offering_id: int, body: ElIn, user: User = Depends(current_user), dbname=Depends(database)):
    try:
        with db.change(user, dbname, f"Saved EL marks ({len(body.rows)} students)", table="enrollment",
                       key={"offering_id": offering_id}) as conn:
            offerings.own(conn, offering_id)
            svc.save(conn, offering_id, body.el_max, [r.model_dump() for r in body.rows])
            return reply(svc.view(conn, offering_id))
    except mk.MarkProblems as exc:
        return problems_reply(exc)


@router.post("/lock")
def lock_el(offering_id: int, user: User = Depends(current_user), dbname=Depends(database)):
    with db.change(user, dbname, "Locked EL", table="course_offering", key={"offering_id": offering_id}) as conn:
        offerings.own(conn, offering_id)
        svc.lock(conn, offering_id)
        return reply(svc.view(conn, offering_id))


@router.post("/unlock")
def unlock_el(offering_id: int, body: UnlockIn, user: User = Depends(current_user), dbname=Depends(database)):
    reason = reason_of(body)
    with db.change(user, dbname, f"Unlocked EL: {reason}", table="course_offering",
                   key={"offering_id": offering_id}) as conn:
        offerings.own(conn, offering_id)
        svc.unlock(conn, offering_id, reason, user.faculty_id)
        return reply(svc.view(conn, offering_id))
