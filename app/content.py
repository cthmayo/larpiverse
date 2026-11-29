"""Editing and deleting your own posts and comments, Reddit-style.

- Titles can't be edited (like Reddit); post bodies (text and link posts) and comments can.
- Edits within EDIT_GRACE of posting aren't marked; later ones show "edited".
- After EDIT_LOCK (Reddit archives at 6 months) an item can no longer be edited or deleted.
- A deleted post keeps its title but loses its body and author, leaves the feed and search, and keeps
  its comments. A deleted comment shows "[deleted]" if it has replies, otherwise it disappears.
State lives in ContentState (new table; see db.py).
"""

from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select

from .db import Comment, CommentTranslation, ContentState, Post, PostTranslation

EDIT_GRACE = timedelta(minutes=3)
EDIT_LOCK = timedelta(days=180)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def states(session: Session, target_type: str, ids: list[int]) -> dict[int, ContentState]:
    if not ids:
        return {}
    return {s.target_id: s for s in session.exec(select(ContentState).where(
        ContentState.target_type == target_type, ContentState.target_id.in_(ids)))}


def state(session: Session, target_type: str, target_id: int) -> ContentState | None:
    return states(session, target_type, [target_id]).get(target_id)


def deleted_post_ids(session: Session):
    """Subquery of deleted post ids, for excluding them from feeds and search."""
    return select(ContentState.target_id).where(ContentState.target_type == "post", ContentState.deleted_at.is_not(None))


def is_locked(item) -> bool:
    return datetime.now(timezone.utc) - _aware(item.created_at) > EDIT_LOCK


def can_modify(session: Session, user, item, target_type: str) -> bool:
    if user is None or item is None or item.author_id != user.id or is_locked(item):
        return False
    st = state(session, target_type, item.id)
    return not (st and st.deleted_at)


def _touch(session: Session, target_type: str, target_id: int) -> ContentState:
    return state(session, target_type, target_id) or ContentState(target_type=target_type, target_id=target_id)


def edit(session: Session, item, target_type: str, new_body: str) -> None:
    """Store the new text and drop old translations (the caller re-runs translation)."""
    item.original_body = new_body
    session.add(item)
    if datetime.now(timezone.utc) - _aware(item.created_at) > EDIT_GRACE:
        st = _touch(session, target_type, item.id)
        st.edited_at = datetime.now(timezone.utc)
        session.add(st)
    model = PostTranslation if target_type == "post" else CommentTranslation
    col = PostTranslation.post_id if target_type == "post" else CommentTranslation.comment_id
    for tr in session.exec(select(model).where(col == item.id)).all():
        session.delete(tr)
    item.status = "pending"
    session.commit()


def delete(session: Session, item, target_type: str) -> None:
    st = _touch(session, target_type, item.id)
    st.deleted_at = datetime.now(timezone.utc)
    session.add(st)
    session.commit()
