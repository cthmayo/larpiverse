"""Reply notifications: someone commented on your post, or replied to your comment."""

from datetime import datetime, timezone

from sqlalchemy import func
from sqlmodel import Session, select

from . import content
from .db import Comment, Notification, Post, SocialNotification

SOCIAL_KINDS = ("friend_request", "friend_accept", "poke")


def on_comment(session: Session, comment: Comment, post: Post) -> None:
    """Notify whoever was replied to (never yourself, never the author of something deleted)."""
    if comment.parent_id:
        parent = session.get(Comment, comment.parent_id)
        target, kind, ttype, tid = (parent.author_id if parent else None), "comment_reply", "comment", comment.parent_id
    else:
        target, kind, ttype, tid = post.author_id, "post_reply", "post", post.id
    if target is None or target == comment.author_id:
        return
    st = content.state(session, ttype, tid)
    if st and st.deleted_at:
        return
    session.add(Notification(user_id=target, kind=kind, actor_id=comment.author_id, post_id=post.id,
                             comment_id=comment.id))
    session.commit()


def social(session: Session, user_id: int, kind: str, actor_id: int) -> None:
    """Friend request / accepted / poke. An unread notification of the same kind from the same
    person is bumped to the top instead of duplicated."""
    if user_id == actor_id or kind not in SOCIAL_KINDS:
        return
    now = datetime.now(timezone.utc)
    row = session.exec(select(SocialNotification).where(
        SocialNotification.user_id == user_id, SocialNotification.kind == kind,
        SocialNotification.actor_id == actor_id, SocialNotification.read_at.is_(None))).first()
    if row:
        row.created_at = now
    else:
        row = SocialNotification(user_id=user_id, kind=kind, actor_id=actor_id, created_at=now)
    session.add(row)
    session.commit()


def withdraw_request(session: Session, user_id: int, actor_id: int) -> None:
    """A friend request was cancelled/declined: drop its unread notification."""
    for row in session.exec(select(SocialNotification).where(
            SocialNotification.user_id == user_id, SocialNotification.actor_id == actor_id,
            SocialNotification.kind == "friend_request", SocialNotification.read_at.is_(None))).all():
        session.delete(row)
    session.commit()


def recent_social(session: Session, user_id: int, n: int = 50) -> list[SocialNotification]:
    return session.exec(select(SocialNotification).where(SocialNotification.user_id == user_id)
                        .order_by(SocialNotification.created_at.desc()).limit(n)).all()


def unread_count(session: Session, user_id: int) -> int:
    replies = session.exec(select(func.count()).select_from(Notification).where(
        Notification.user_id == user_id, Notification.read_at.is_(None))).one()
    others = session.exec(select(func.count()).select_from(SocialNotification).where(
        SocialNotification.user_id == user_id, SocialNotification.read_at.is_(None))).one()
    return replies + others


def recent(session: Session, user_id: int, n: int = 50) -> list[Notification]:
    return session.exec(select(Notification).where(Notification.user_id == user_id)
                        .order_by(Notification.id.desc()).limit(n)).all()


def mark_all_read(session: Session, user_id: int) -> None:
    now = datetime.now(timezone.utc)
    for row in session.exec(select(Notification).where(Notification.user_id == user_id,
                                                       Notification.read_at.is_(None))).all():
        row.read_at = now
        session.add(row)
    for row in session.exec(select(SocialNotification).where(SocialNotification.user_id == user_id,
                                                             SocialNotification.read_at.is_(None))).all():
        row.read_at = now
        session.add(row)
    session.commit()
