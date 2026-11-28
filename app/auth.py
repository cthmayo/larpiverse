"""Password hashing and current-user helpers (signed-cookie sessions)."""

import bcrypt
from fastapi import Request
from sqlmodel import Session

from .db import User


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def current_user(request: Request, session: Session) -> User | None:
    user_id = request.session.get("user_id")
    if user_id is None:
        return None
    user = session.get(User, user_id)
    # Also check the username, so a stale cookie (e.g. from a wiped/reset database where
    # IDs were reused) can never log someone in as a different person.
    if user is None or request.session.get("username") != user.username:
        request.session.clear()
        return None
    return user


def login(request: Request, user: User) -> None:
    request.session["user_id"] = user.id
    request.session["username"] = user.username


def logout(request: Request) -> None:
    request.session.clear()
