"""Pokes, Facebook-style, between friends only.

One Poke row per pair. You may poke if nobody has poked yet or if the OTHER person poked last
("poke back"); after you poke, it's their turn. `count` is the running total both ways.
"""

from datetime import datetime, timezone

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from . import friends
from .db import Poke, User


class PokeError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _pair(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


def row(session: Session, a: int, b: int) -> Poke | None:
    x, y = _pair(a, b)
    return session.exec(select(Poke).where(Poke.user_a_id == x, Poke.user_b_id == y)).first()


def can_poke(r: Poke | None, me: int) -> bool:
    return r is None or r.last_poker_id != me


def poke(session: Session, me: int, other: int) -> Poke:
    if me == other:
        raise PokeError("self")
    if friends.status(session, me, other) != "friends":
        raise PokeError("not_friends")
    r = row(session, me, other)
    if not can_poke(r, me):
        raise PokeError("wait")   # you poked last: they have to poke back first
    if r is None:
        x, y = _pair(me, other)
        r = Poke(user_a_id=x, user_b_id=y, last_poker_id=me, count=0)
    r.last_poker_id, r.count, r.updated_at = me, r.count + 1, datetime.now(timezone.utc)
    session.add(r)
    try:
        session.commit()
    except IntegrityError:  # both poked at the same instant: retry on the row that won
        session.rollback()
        return poke(session, me, other)
    from . import notify
    notify.social(session, other, "poke", me)
    return r


def pending_count(session: Session, me: int) -> int:
    """Pokes waiting for YOU to poke back (the sidebar badge)."""
    return session.exec(select(func.count()).select_from(Poke).where(
        or_(Poke.user_a_id == me, Poke.user_b_id == me), Poke.last_poker_id != me)).one()


def overview(session: Session, me: int) -> dict:
    """Friends split into: poked_you (poke back), waiting (you poked, not reciprocated yet), never."""
    pals = friends.friends_of(session, me)
    rows = {(r.user_b_id if r.user_a_id == me else r.user_a_id): r for r in session.exec(
        select(Poke).where(or_(Poke.user_a_id == me, Poke.user_b_id == me)))}
    out = {"poked_you": [], "waiting": [], "never": []}
    for u in pals:
        r = rows.get(u.id)
        item = {"user": u, "count": r.count if r else 0, "at": r.updated_at if r else None}
        if r is None:
            out["never"].append(item)
        elif r.last_poker_id == me:
            out["waiting"].append(item)
        else:
            out["poked_you"].append(item)
    for k in ("poked_you", "waiting"):
        out[k].sort(key=lambda i: i["at"], reverse=True)
    out["never"].sort(key=lambda i: i["user"].username.lower())
    return out
