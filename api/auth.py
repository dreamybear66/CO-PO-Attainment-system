"""Password login and bearer tokens. Every login is a faculty member; there are no roles."""

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api import config, db
from api.db import User

TOKEN_HOURS = 8
_bearer = HTTPBearer(auto_error=False)


def _lookup(conn, username: str) -> dict | None:
    return conn.execute("SELECT * FROM fn_login_lookup(%s)", (username,)).fetchone()


def authenticate(username: str, password: str, dbname: str | None = None) -> User | None:
    """The user, or None. Usernames are matched as typed, then in lower case."""
    row = None
    with db.anonymous(dbname) as conn:
        for name in dict.fromkeys((username.strip(), username.strip().lower())):
            row = _lookup(conn, name)
            if row:
                break
    if not row or not bcrypt.checkpw(password.encode(), row["password_hash"].encode()):
        return None
    return User(row["user_id"], name, row["faculty_id"], row["name"])


def issue_token(user: User) -> str:
    claims = {"sub": str(user.user_id), "username": user.username, "faculty_id": user.faculty_id,
              "name": user.name, "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)}
    return jwt.encode(claims, config.jwt_secret(), algorithm="HS256")


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in first.")
    try:
        c = jwt.decode(creds.credentials, config.jwt_secret(), algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your session has ended; please sign in again.") from None
    return User(int(c["sub"]), c["username"], int(c["faculty_id"]), c["name"])


def database(request: Request) -> str | None:
    """Tests point the app at another database through app.state."""
    return getattr(request.app.state, "dbname", None)


def mongo_name(request: Request) -> str | None:
    return getattr(request.app.state, "mongo_name", None)
