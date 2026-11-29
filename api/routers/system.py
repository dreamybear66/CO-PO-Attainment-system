"""How the system works (the evaluator page): schema, the caller's activity, the audit chain and
the database's rules."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import PyMongoError

from api import db
from api.auth import current_user, database, mongo_name
from api.db import User
from api.mongo import get_db
from api.reply import reply
from api.services import system

router = APIRouter(prefix="/api/system")


@router.get("/schema")
def schema(user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        return reply(system.schema(conn))


@router.get("/activity")
def activity(limit: int = Query(20, ge=1, le=100), user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        return reply(system.activity(conn, limit))


@router.get("/audit")
def audit(user: User = Depends(current_user), dbname=Depends(database), mongo=Depends(mongo_name)):
    try:
        with db.owner(dbname) as own:
            return reply(system.audit_check(own, get_db(mongo)))
    except PyMongoError:
        raise HTTPException(503, "The audit store (MongoDB) cannot be reached right now.") from None


@router.get("/triggers")
def triggers(user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        return reply(system.triggers(conn))
