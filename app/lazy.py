"""Self-healing translations: when someone views a post or profile and it has no version in
THEIR world (a world added later, or a rewrite that failed), fill it in on the spot.

Rules:
- Only the viewer's world is filled (one LLM call for the post, ONE batched call for all its
  missing comments, one for a bio), within a shared page budget so the request always returns
  well inside the host's time limit. Anything left over is filled on a later view.
- A lazy failure never marks the item `failed`: it was fine in other worlds. We just log it,
  show the original, and try again next time.
- Two viewers may heal the same item at once; the loser's insert hits the unique constraint,
  which is caught and ignored (the other request already saved it).
"""

import logging
import time

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from . import llm
from .db import Comment, CommentTranslation, Post, PostTranslation, Profile, ProfileTranslation
from .themes import THEMES

log = logging.getLogger("larpiverse.lazy")

PAGE_BUDGET = 9.0       # total LLM seconds one page view may spend healing
MIN_FOR_CALL = 3.0      # don't start another call with less time than this left
MAX_COMMENTS = 25       # comments healed per view (one batched call)


def _commit(session: Session) -> bool:
    try:
        session.commit()
        return True
    except IntegrityError:  # someone else healed it first
        session.rollback()
        return False


def _all_themes_present(session: Session, model, fk, item_id: int) -> bool:
    have = set(session.exec(select(model.theme).where(fk == item_id)).all())
    return set(THEMES) <= have


def heal_post(session: Session, post: Post, theme: str) -> PostTranslation | None:
    """Make sure `post` has a version in `theme`. Returns it, or None if it couldn't be made now."""
    existing = session.exec(select(PostTranslation).where(
        PostTranslation.post_id == post.id, PostTranslation.theme == theme)).first()
    if existing:
        return existing
    try:
        tr = llm.translate_post(post.original_title, post.original_body, [theme])[theme]
    except llm.TranslationError as e:
        log.warning("lazy heal of post %s into %s failed: %s", post.id, theme, e)
        return None
    session.add(PostTranslation(post_id=post.id, theme=theme, title=tr["title"], body=tr["body"]))
    if not _commit(session):
        return session.exec(select(PostTranslation).where(
            PostTranslation.post_id == post.id, PostTranslation.theme == theme)).first()
    if post.status == "failed" and _all_themes_present(session, PostTranslation, PostTranslation.post_id, post.id):
        post.status = "done"
        session.add(post)
        _commit(session)
    return session.exec(select(PostTranslation).where(
        PostTranslation.post_id == post.id, PostTranslation.theme == theme)).first()


def heal_comments(session: Session, post: Post, theme: str, post_tr: PostTranslation | None) -> int:
    """Rewrite up to MAX_COMMENTS comments on `post` that lack `theme`, in one batched call."""
    have = select(CommentTranslation.comment_id).where(CommentTranslation.theme == theme)
    missing = session.exec(select(Comment).where(Comment.post_id == post.id, Comment.id.not_in(have))
                           .order_by(Comment.id).limit(MAX_COMMENTS)).all()
    if not missing:
        return 0
    try:
        out = llm.translate_comments_batch(
            [(c.id, c.original_body) for c in missing], theme,
            post_tr.title if post_tr else post.original_title, post_tr.body if post_tr else post.original_body)
    except llm.TranslationError as e:
        log.warning("lazy heal of %d comments on post %s into %s failed: %s", len(missing), post.id, theme, e)
        return 0
    for cid, body in out.items():
        session.add(CommentTranslation(comment_id=cid, theme=theme, body=body))
    if not _commit(session):
        # A concurrent view saved some of them: retry row by row, skipping existing ones.
        saved = 0
        for cid, body in out.items():
            session.add(CommentTranslation(comment_id=cid, theme=theme, body=body))
            saved += _commit(session)
        return saved
    for c in missing:  # comments whose earlier rewrite failed may now be complete
        if c.status == "failed" and _all_themes_present(session, CommentTranslation, CommentTranslation.comment_id, c.id):
            c.status = "done"
            session.add(c)
    _commit(session)
    return len(out)


def heal_post_page(session: Session, post: Post, theme: str) -> None:
    """Called when a post page is viewed: heal the post, then (time permitting) its comments."""
    deadline = time.monotonic() + PAGE_BUDGET
    with llm.budget_cap(deadline - time.monotonic() - 1):
        post_tr = heal_post(session, post, theme)
    remaining = deadline - time.monotonic()
    if remaining >= MIN_FOR_CALL:
        with llm.budget_cap(remaining - 1):
            heal_comments(session, post, theme, post_tr)


def heal_bio(session: Session, profile: Profile, theme: str) -> None:
    if not profile.bio:
        return
    exists = session.exec(select(ProfileTranslation).where(
        ProfileTranslation.user_id == profile.user_id, ProfileTranslation.theme == theme)).first()
    if exists:
        return
    try:
        with llm.budget_cap(PAGE_BUDGET - 1):
            bio = llm.translate_bio(profile.bio, [theme])[theme]
    except llm.TranslationError as e:
        log.warning("lazy heal of bio %s into %s failed: %s", profile.user_id, theme, e)
        return
    session.add(ProfileTranslation(user_id=profile.user_id, theme=theme, bio=bio))
    _commit(session)
