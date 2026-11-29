"""Images attached to posts, re-imagined into every world (same R2 buckets, model and daily budget
as profile photos; see app/images.py).

- The cleaned original (metadata stripped, aspect kept, longest side 512px) goes to the PRIVATE
  bucket. Only the post's author can view it (proxied through /p/{id}/image/original).
- The author's current world is repainted when the post is made; each other world on the first
  view of the post page in that world (heal()). Feed rows only show repaints that already exist.
- Reporting an image hides it for everyone straight away (hackathon-grade moderation).
"""

import datetime as dt
import logging

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from . import images
from .db import ApiUsage, PostImage, PostImageWorld
from .themes import THEMES

log = logging.getLogger("larpiverse.postimages")

PER_USER_PER_DAY = 5


class ImageUploadError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def prompt_for(theme: str, title: str) -> str:
    return (f"Re-imagine image 0 as if it existed in {THEMES[theme]['scene_style']}. Keep the same composition, "
            "main subject, layout and what is happening, but turn people, clothes, objects, buildings, vehicles "
            "and technology into in-world equivalents. "
            f'It illustrates a post titled: "{title[:150]}". '
            "Safe for work, no text, no letters, no watermark.")


def _orig_key(pid: int) -> str:
    return f"post/{pid}/orig.webp"


def _world_key(pid: int, theme: str) -> str:
    return f"post/{pid}/{theme}.webp"


def _limit_key(uid: int) -> str:
    return f"postimg:{uid}:{dt.datetime.now(dt.timezone.utc).date().isoformat()}"


def uploads_today(session: Session, uid: int) -> int:
    row = session.get(ApiUsage, _limit_key(uid))
    return row.units if row else 0


def check_upload(session: Session, uid: int, raw: bytes) -> bytes:
    """Validate before the post is created, so a bad image never leaves a half-made post."""
    if not images.configured():
        raise ImageUploadError("img_off")
    if uploads_today(session, uid) >= PER_USER_PER_DAY:
        raise ImageUploadError("img_limit")
    try:
        return images.clean_upload(raw, square=False)
    except images.ImageError as e:
        raise ImageUploadError("img_too_big" if str(e) == "too_big" else "img_bad")


def attach(session: Session, post, clean: bytes, theme: str) -> bool:
    """Store the original for `post` and repaint `theme` now. True if that world is ready."""
    key = _orig_key(post.id)
    try:
        images.put(images.bucket_private(), key, clean)
    except images.ImageError as e:
        log.warning("post image upload for %s failed: %s", post.id, e)
        raise ImageUploadError("img_failed")
    w, h = images.dimensions(clean)
    session.add(PostImage(post_id=post.id, orig_key=key, width=w, height=h))
    row = session.get(ApiUsage, _limit_key(post.author_id)) or ApiUsage(key=_limit_key(post.author_id), units=0)
    row.units += 1
    session.add(row)
    session.commit()
    return generate(session, post, theme, original=clean)


def generate(session: Session, post, theme: str, original: bytes | None = None, timeout: float = 8.0) -> bool:
    img = session.get(PostImage, post.id)
    if img is None or img.reported_at or not images.configured():
        return False
    if session.exec(select(PostImageWorld).where(PostImageWorld.post_id == post.id,
                                                PostImageWorld.theme == theme)).first():
        return True
    if not images.budget_left(session):
        return False
    try:
        original = original or images.get(images.bucket_private(), img.orig_key)
        images.spend(session)
        styled = images.restyle(original, prompt_for(theme, post.original_title), timeout=timeout)
        key = _world_key(post.id, theme)
        images.put(images.bucket_public(), key, styled)
    except images.ImageError as e:
        log.warning("post image %s/%s failed: %s", post.id, theme, e)
        return False
    session.add(PostImageWorld(post_id=post.id, theme=theme, key=key))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
    return True


def heal(session: Session, post, theme: str, timeout: float = 7.0) -> None:
    try:
        generate(session, post, theme, timeout=timeout)
    except Exception as e:  # noqa: BLE001 - a page view must never fail because of an image
        log.warning("post image heal %s/%s: %s", post.id, theme, e)
        session.rollback()


def view(session: Session, post_id: int, theme: str) -> dict | None:
    """What the post page shows: None (no image), or {url|None, w, h, reported}."""
    img = session.get(PostImage, post_id)
    if img is None:
        return None
    world = session.exec(select(PostImageWorld).where(PostImageWorld.post_id == post_id,
                                                      PostImageWorld.theme == theme)).first()
    return {"url": images.public_url(world.key) if world and not img.reported_at else None,
            "w": img.width, "h": img.height, "reported": img.reported_at is not None}


def thumb_map(session: Session, post_ids: list[int], theme: str) -> dict[int, dict]:
    """Feed rows: {post_id: {url, w, h}} for images that are ready in `theme` and not reported."""
    if not post_ids:
        return {}
    imgs = {i.post_id: i for i in session.exec(select(PostImage).where(PostImage.post_id.in_(post_ids)))}
    out = {}
    for w in session.exec(select(PostImageWorld).where(PostImageWorld.post_id.in_(list(imgs)),
                                                       PostImageWorld.theme == theme)) if imgs else []:
        i = imgs[w.post_id]
        if not i.reported_at:
            out[w.post_id] = {"url": images.public_url(w.key), "w": i.width, "h": i.height}
    return out


def report(session: Session, post_id: int, reporter_id: int) -> bool:
    img = session.get(PostImage, post_id)
    if img is None or img.reported_at:
        return False
    img.reported_at, img.reported_by = dt.datetime.now(dt.timezone.utc), reporter_id
    session.add(img)
    session.commit()
    return True


def original(session: Session, post_id: int) -> bytes | None:
    img = session.get(PostImage, post_id)
    return images.get(images.bucket_private(), img.orig_key) if img else None


def remove(session: Session, post_id: int) -> None:
    """Delete the original and every repaint (post deleted)."""
    img = session.get(PostImage, post_id)
    if img is None:
        return
    for w in session.exec(select(PostImageWorld).where(PostImageWorld.post_id == post_id)).all():
        if images.configured():
            images.delete(images.bucket_public(), w.key)
        session.delete(w)
    if images.configured():
        images.delete(images.bucket_private(), img.orig_key)
    session.delete(img)
    session.commit()
