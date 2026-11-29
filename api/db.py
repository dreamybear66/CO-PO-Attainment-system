"""Request-scoped database sessions.

Every caller is a faculty member. A request runs in one transaction on the API login (copo_api)
with `SET LOCAL ROLE copo_faculty` and the settings row-level security and the triggers read:
app.faculty_id (whose classes), app.user (who, for the audit trail) and app.trace (record what the
database did, for "How the system works").

  session(user)                     a read
  change(user, label, table=...)    a write: traced under `label`; when a database rule refuses it
                                    the attempt is recorded in a second transaction and the caller
                                    gets 409 with the rule's plain message
"""

import json
from contextlib import contextmanager
from dataclasses import asdict, dataclass

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from api import config, errors

ROLE = "copo_faculty"


@dataclass(frozen=True)
class User:
    user_id: int
    username: str
    faculty_id: int
    name: str

    def public(self) -> dict:
        return asdict(self)


_pools: dict[str, ConnectionPool] = {}


def pool(dbname: str | None = None) -> ConnectionPool:
    key = dbname or config.PG_DATABASE
    if key not in _pools:
        _pools[key] = ConnectionPool(config.api_dsn(key), min_size=1, max_size=10,
                                     kwargs={"row_factory": dict_row}, open=True)
    return _pools[key]


def close_pools() -> None:
    for p in _pools.values():
        p.close()
    _pools.clear()


def _act_as(conn, user: User, trace: bool) -> None:
    conn.execute(f"SET LOCAL ROLE {ROLE}")
    conn.execute("SELECT set_config('app.faculty_id', %s, true), set_config('app.user', %s, true), "
                 "set_config('app.trace', %s, true)",
                 (str(user.faculty_id), user.username, "on" if trace else "off"))


@contextmanager
def session(user: User, dbname: str | None = None, *, action: str | None = None, detail: dict | None = None):
    """A connection inside one transaction, acting as `user`. Commits on success. With `action`,
    the transaction is traced and labelled (db_activity) for the activity feed."""
    with pool(dbname).connection() as conn:
        with conn.transaction():
            _act_as(conn, user, trace=action is not None)
            if action:
                conn.execute("SELECT fn_trace('action', %s, '', %s::jsonb)", (action, json.dumps(detail or {})))
            yield conn


def record_rejected(user: User, dbname: str | None, action: str, table: str, key: dict,
                    exc: psycopg.Error) -> None:
    """The refused write rolled back with its transaction, so the attempt is recorded in one of its
    own: a DENIED audit entry plus the action and the rule that refused it."""
    detail = {"by": errors.refused_by(exc), "message": errors.message(exc), "sqlstate": errors.sqlstate(exc)}
    with pool(dbname).connection() as conn:
        with conn.transaction():
            _act_as(conn, user, trace=True)
            conn.execute("SELECT fn_record_rejected(%s, %s, %s::jsonb, %s::jsonb)",
                         (action, table, json.dumps(key, default=str), json.dumps(detail)))


@contextmanager
def change(user: User, dbname: str | None, action: str, *, table: str, key: dict | None = None,
           detail: dict | None = None):
    """A write request. `table` and `key` say what a refusal is recorded against (an audited table)."""
    try:
        with session(user, dbname, action=action, detail=detail) as conn:
            yield conn
    except psycopg.Error as exc:
        if not errors.is_refusal(exc):
            raise
        record_rejected(user, dbname, action, table, key or {}, exc)
        raise HTTPException(409, errors.message(exc)) from None


@contextmanager
def anonymous(dbname: str | None = None):
    """The bare API login, for the login lookup only."""
    with pool(dbname).connection() as conn:
        yield conn


@contextmanager
def owner(dbname: str | None = None):
    """The schema owner, for reads across every class that only return aggregates or a model
    (early-warning training, whether a course's COs are still editable, the audit check)."""
    with psycopg.connect(config.owner_dsn(dbname), row_factory=dict_row, autocommit=True) as conn:
        yield conn
