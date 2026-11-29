"""World-restyled profile photos.

Flow: the user uploads a photo -> images.clean_upload (validate, strip EXIF, 512px WebP) -> saved
to the PRIVATE bucket -> the uploader's current world is restyled at once; every other world is
restyled lazily the first time someone views the profile in that world (heal()). Each world
image costs one Workers AI call, counted against images.daily_budget().

Displaying never generates: url_for_user() only returns an image that already exists.
"""

import datetime as dt
import logging
from contextvars import ContextVar

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from . import images
from .db import ApiUsage, AvatarImage, AvatarSource
from .themes import THEMES

log = logging.getLogger("larpiverse.avatars")

UPLOADS_PER_DAY = 3


class PhotoError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def prompt_for(theme: str) -> str:
    return (f"Restyle the person in image 0 as {THEMES[theme]['portrait_style']}. Keep their face, likeness, "
            "expression, hair colour and skin tone recognisable. Head-and-shoulders portrait, centred, "
            "looking at the viewer. Safe for work, fully clothed, no text, no watermark.")


def _orig_key(uid: int, version: int) -> str:
    return f"orig/{uid}/{version}.webp"


def _world_key(uid: int, version: int, theme: str) -> str:
    return f"w/{uid}/{version}/{theme}.webp"


# ---------------------------------------------------------------- per-user upload limit

def _upload_key(uid: int) -> str:
    return f"photo:{uid}:{dt.datetime.now(dt.timezone.utc).date().isoformat()}"


def uploads_today(session: Session, uid: int) -> int:
    row = session.get(ApiUsage, _upload_key(uid))
    return row.units if row else 0


def _count_upload(session: Session, uid: int) -> None:
    row = session.get(ApiUsage, _upload_key(uid)) or ApiUsage(key=_upload_key(uid), units=0)
    row.units += 1
    session.add(row)
    session.commit()


# ---------------------------------------------------------------- generate one world

def generate(session: Session, uid: int, theme: str, original: bytes | None = None, timeout: float = 18.0) -> bool:
    """Restyle the user's photo into `theme` and store it. False (logged) if it couldn't be done now."""
    src = session.get(AvatarSource, uid)
    if src is None or not images.configured():
        return False
    if session.exec(select(AvatarImage).where(AvatarImage.user_id == uid, AvatarImage.theme == theme,
                                              AvatarImage.version == src.version)).first():
        return True
    if not images.budget_left(session):
        log.info("image budget used up; %s/%s waits for tomorrow", uid, theme)
        return False
    try:
        original = original or images.get(images.bucket_private(), src.orig_key)
        images.spend(session)  # count the attempt (a failed call still costs neurons)
        styled = images.restyle(original, prompt_for(theme), timeout=timeout)
        key = _world_key(uid, src.version, theme)
        images.put(images.bucket_public(), key, styled)
    except images.ImageError as e:
        log.warning("avatar %s/%s failed: %s", uid, theme, e)
        return False
    old = session.exec(select(AvatarImage).where(AvatarImage.user_id == uid, AvatarImage.theme == theme)).first()
    if old:
        old.version, old.key, old.created_at = src.version, key, dt.datetime.now(dt.timezone.utc)
        session.add(old)
    else:
        session.add(AvatarImage(user_id=uid, theme=theme, version=src.version, key=key))
    try:
        session.commit()
    except IntegrityError:  # generated concurrently by another view
        session.rollback()
    return True


def heal(session: Session, uid: int, theme: str) -> None:
    """Profile page view: make this world's version if it's missing (never raises)."""
    try:
        generate(session, uid, theme, timeout=8.0)
    except Exception as e:  # noqa: BLE001 - a page view must never fail because of an avatar
        log.warning("avatar heal %s/%s: %s", uid, theme, e)
        session.rollback()


# ---------------------------------------------------------------- upload / remove

def upload(session: Session, user, raw: bytes) -> bool:
    """Store a new photo and restyle the uploader's current world. Returns whether that world's
    image is ready (False = it will be made on a later view)."""
    if not images.configured():
        raise PhotoError("photo_off")
    if uploads_today(session, user.id) >= UPLOADS_PER_DAY:
        raise PhotoError("photo_limit")
    try:
        clean = images.clean_upload(raw)
    except images.ImageError as e:
        raise PhotoError("photo_too_big" if str(e) == "too_big" else "photo_bad")
    src = session.get(AvatarSource, user.id)
    old_version = src.version if src else None
    version = (old_version or 0) + 1
    key = _orig_key(user.id, version)
    try:
        images.put(images.bucket_private(), key, clean)
    except images.ImageError as e:
        log.warning("photo upload for %s failed: %s", user.id, e)
        raise PhotoError("photo_failed")
    _count_upload(session, user.id)
    _delete_objects(session, user.id, old_version)
    if src is None:
        src = AvatarSource(user_id=user.id, version=version, orig_key=key)
    else:
        src.version, src.orig_key, src.uploaded_at = version, key, dt.datetime.now(dt.timezone.utc)
    session.add(src)
    session.commit()
    return generate(session, user.id, user.theme, original=clean)


def _delete_objects(session: Session, uid: int, version: int | None) -> None:
    """Remove a version's original and every world image (rows + R2 objects)."""
    if version is not None:
        images.delete(images.bucket_private(), _orig_key(uid, version))
    for row in session.exec(select(AvatarImage).where(AvatarImage.user_id == uid)).all():
        images.delete(images.bucket_public(), row.key)
        session.delete(row)
    session.commit()


def remove(session: Session, uid: int) -> None:
    src = session.get(AvatarSource, uid)
    if src is None:
        return
    if images.configured():
        _delete_objects(session, uid, src.version)
    else:
        for row in session.exec(select(AvatarImage).where(AvatarImage.user_id == uid)).all():
            session.delete(row)
    session.delete(src)
    session.commit()


# ---------------------------------------------------------------- display

def url_map(session: Session, theme: str) -> dict[int, str]:
    """{user_id: public URL} for every user with a ready image in `theme` (one query; fine at
    hackathon scale: one row per user with a photo)."""
    rows = session.exec(select(AvatarImage.user_id, AvatarImage.key).where(AvatarImage.theme == theme)).all()
    return {uid: images.public_url(key) for uid, key in rows}


# Templates (including macros imported without context) call avatar_url(user) through a Jinja
# global; render() fills this per request, so it costs at most one query per page.
_current: ContextVar[tuple | None] = ContextVar("avatar_ctx", default=None)


def bind(session: Session, theme: str) -> None:
    _current.set((session, theme, None))


def avatar_url(user) -> str | None:
    ctx = _current.get()
    if ctx is None or user is None:
        return None
    session, theme, cache = ctx
    if cache is None:
        cache = url_map(session, theme)
        _current.set((session, theme, cache))
    return cache.get(user.id)


_verified: ContextVar[tuple | None] = ContextVar("verified_ctx", default=None)


def bind_verified(session: Session) -> None:
    _verified.set((session, None))


def is_verified(user) -> bool:
    """Jinja global: does this user have the (shop-bought) blue tick? One query per page."""
    ctx = _verified.get()
    if ctx is None or user is None:
        return False
    session, ids = ctx
    if ids is None:
        from .badges import verified_ids
        ids = verified_ids(session)
        _verified.set((session, ids))
    return user.id in ids


def has_photo(session: Session, uid: int) -> bool:
    return session.get(AvatarSource, uid) is not None
