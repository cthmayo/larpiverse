"""Friends: requests, accept/decline/cancel, remove, and suggestions (DM partners first, then
people in the same world)."""

from sqlalchemy import func, or_
from sqlmodel import Session, select

from .db import Conversation, Friendship, Message, User


def _pair(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


def row(session: Session, a: int, b: int) -> Friendship | None:
    lo, hi = _pair(a, b)
    return session.exec(select(Friendship).where(Friendship.user_a_id == lo, Friendship.user_b_id == hi)).first()


def status(session: Session, me: int, other: int) -> str:
    """none | friends | outgoing (I asked) | incoming (they asked)."""
    r = row(session, me, other)
    if r is None:
        return "none"
    if r.status == "accepted":
        return "friends"
    return "outgoing" if r.requester_id == me else "incoming"


def send(session: Session, me: int, other: int) -> str:
    if me == other:
        return "none"
    from . import notify
    r = row(session, me, other)
    if r is None:
        lo, hi = _pair(me, other)
        session.add(Friendship(user_a_id=lo, user_b_id=hi, requester_id=me))
        session.commit()
        notify.social(session, other, "friend_request", me)
    elif r.status == "pending" and r.requester_id != me:  # they'd already asked me: that's a yes
        r.status = "accepted"
        session.add(r)
        session.commit()
        notify.social(session, other, "friend_accept", me)
    return status(session, me, other)


def accept(session: Session, me: int, other: int) -> bool:
    r = row(session, me, other)
    if r is None or r.status != "pending" or r.requester_id == me:
        return False
    r.status = "accepted"
    session.add(r)
    session.commit()
    from . import notify
    notify.social(session, other, "friend_accept", me)
    return True


def drop(session: Session, me: int, other: int) -> bool:
    """Decline an incoming request, cancel my outgoing one, or remove a friend."""
    r = row(session, me, other)
    if r is None:
        return False
    pending_from = r.requester_id if r.status == "pending" else None
    session.delete(r)
    session.commit()
    if pending_from is not None:  # a request that was cancelled or declined: un-notify it
        from . import notify
        notify.withdraw_request(session, other if pending_from == me else me, pending_from)
    return True


def _others(session: Session, me: int, rows) -> list[User]:
    ids = [r.user_b_id if r.user_a_id == me else r.user_a_id for r in rows]
    if not ids:
        return []
    users = {u.id: u for u in session.exec(select(User).where(User.id.in_(ids)))}
    return sorted((users[i] for i in ids if i in users), key=lambda u: u.username.lower())


def friends_of(session: Session, uid: int) -> list[User]:
    rows = session.exec(select(Friendship).where(or_(Friendship.user_a_id == uid, Friendship.user_b_id == uid),
                                                 Friendship.status == "accepted")).all()
    return _others(session, uid, rows)


def incoming(session: Session, me: int) -> list[User]:
    rows = session.exec(select(Friendship).where(or_(Friendship.user_a_id == me, Friendship.user_b_id == me),
                                                 Friendship.status == "pending", Friendship.requester_id != me)).all()
    return _others(session, me, rows)


SEARCH_K = 8  # results shown for an account search


def search_users(session: Session, me_id: int | None, q: str, k: int = SEARCH_K) -> list[User]:
    """Accounts whose username contains q (case-insensitive): exact match first, then names that
    start with q, then the rest, shortest first. Excludes you."""
    q = q.strip().lower()[:32]
    if not q:
        return []
    pat = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    rows = session.exec(select(User).where(func.lower(User.username).like(pat, escape="\\"))
                        .limit(200)).all()
    rows = [u for u in rows if u.id != me_id]
    rows.sort(key=lambda u: (u.username.lower() != q, not u.username.lower().startswith(q), len(u.username), u.username.lower()))
    return rows[:k]


def suggestions(session: Session, me: User, limit: int = 6) -> list[dict]:
    """People you've DMed (most recent first), then people in your world (newest first).
    Excludes you and anyone you're already friends with or have a pending request with."""
    taken = {me.id}
    for r in session.exec(select(Friendship).where(or_(Friendship.user_a_id == me.id, Friendship.user_b_id == me.id))):
        taken.update((r.user_a_id, r.user_b_id))
    out: list[dict] = []
    convs = session.exec(select(Conversation).where(or_(Conversation.user_a_id == me.id, Conversation.user_b_id == me.id))
                         .order_by(Conversation.last_message_at.desc())).all()
    for c in convs:
        other = c.user_b_id if c.user_a_id == me.id else c.user_a_id
        if other in taken or not session.exec(select(Message.id).where(Message.conversation_id == c.id)).first():
            continue
        u = session.get(User, other)
        if u:
            out.append({"user": u, "why": "dm"})
            taken.add(other)
        if len(out) >= limit:
            return out
    for u in session.exec(select(User).where(User.theme == me.theme, User.id.not_in(taken))
                          .order_by(User.id.desc()).limit(limit)):
        out.append({"user": u, "why": "world"})
        if len(out) >= limit:
            break
    return out
