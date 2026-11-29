"""My classes: list, add, open and delete course offerings."""

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, model_validator

from api import db
from api.auth import current_user, database
from api.db import User
from api.reply import reply
from api.services import offerings

router = APIRouter(prefix="/api/offerings")


class OfferingIn(BaseModel):
    course_id: int | None = None
    code: str | None = Field(default=None, pattern=r"^[A-Za-z0-9]{4,10}$")
    title: str | None = Field(default=None, min_length=2, max_length=120)
    credits: Decimal | None = Field(default=None, gt=0, le=20)
    semester: int | None = Field(default=None, ge=1, le=8)
    academic_year: str = Field(pattern=r"^\d{4}-\d{2}$")
    term: Literal["odd", "even"]
    section: str = Field(pattern=r"^[A-Za-z]$")
    el_max: Decimal | None = Field(default=None, gt=0, le=1000)

    @model_validator(mode="after")
    def course_given(self):
        new_course = (self.code, self.title, self.credits, self.semester)
        if self.course_id is None and any(v is None for v in new_course):
            raise ValueError("choose a course, or give a new course's code, title, credits and semester")
        return self


@router.get("")
def list_offerings(academic_year: str | None = None, term: Literal["odd", "even"] | None = None,
                   user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        return reply(offerings.list_mine(conn, academic_year, term))


@router.post("", status_code=201)
def create_offering(body: OfferingIn, user: User = Depends(current_user), dbname=Depends(database)):
    label = f"Added a class: {body.academic_year} {body.term} term, section {body.section.upper()}"
    with db.change(user, dbname, label, table="course_offering",
                   key={"academic_year": body.academic_year, "term": body.term}) as conn:
        course_id = body.course_id
        if course_id is None:
            program = offerings.my_program(conn, user.faculty_id)
            course_id = offerings.create_course(conn, program["program_id"], body.code.upper(), body.title.strip(),
                                                body.credits, body.semester)
        offering_id = offerings.create(conn, user.faculty_id, course_id, body.academic_year, body.term,
                                       body.section.upper(), body.el_max)
        return reply(offerings.one(conn, offering_id), status_code=201)


@router.get("/{offering_id}")
def get_offering(offering_id: int, user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        return reply(offerings.one(conn, offering_id, detail=True))


@router.delete("/{offering_id}", status_code=204)
def delete_offering(offering_id: int, user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        offerings.own(conn, offering_id)
    with db.change(user, dbname, "Deleted a class", table="course_offering", key={"offering_id": offering_id}) as conn:
        offerings.delete(conn, offering_id)
    return Response(status_code=204)

