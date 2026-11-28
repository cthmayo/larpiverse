"""Reels: an endless feed of YouTube Shorts matching the viewer's world.

Why a shared pool: YouTube's free quota is 10,000 units/day and one search costs 100, so
~100 searches a day. Every viewer of a world draws from that world's pool (table ReelVideo);
the pool is topped up with ONE search + ONE videos.list (~101 units) only when it runs thin,
and a daily budget guard keeps us well under the hard limit. No key -> Reels politely shows
'not set up' and nothing else is affected.
"""

import logging
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from . import llm
from .db import ApiUsage, ReelVideo
from .themes import THEMES

log = logging.getLogger("larpiverse.reels")

YT = "https://www.googleapis.com/youtube/v3"
TIMEOUT = 6.0
POOL_TARGET = 80        # refill a world's pool when it has fewer playable videos than this
STALE_AFTER = timedelta(hours=24)  # ...or when its newest video is older than this (fresh content)
DAILY_BUDGET = 8000     # of YouTube's 10,000 free units/day
SEARCH_COST, VIDEOS_COST = 100, 1
MAX_SECONDS = 90        # 'short-form': skip anything longer
BATCH = 8               # slides per /reels/more
REFILL_COOLDOWN = 120   # seconds between refills of one world (stops quota burn if searches keep finding nothing new)


def configured() -> bool:
    return bool(os.getenv("YOUTUBE_API_KEY"))


# ---------------------------------------------------------------- quota

def _quota_key() -> str:
    # YouTube quotas reset at midnight Pacific time; a fixed UTC-8 day is close enough for a guard.
    day = (datetime.now(timezone.utc) - timedelta(hours=8)).date()
    return f"youtube:{day.isoformat()}"


def units_used(session: Session) -> int:
    row = session.get(ApiUsage, _quota_key())
    return row.units if row else 0


def _spend(session: Session, units: int) -> None:
    key = _quota_key()
    row = session.get(ApiUsage, key) or ApiUsage(key=key, units=0)
    row.units += units
    session.add(row)
    try:
        session.commit()
    except IntegrityError:  # first spend of the day raced with another request
        session.rollback()
        row = session.get(ApiUsage, key)
        row.units += units
        session.add(row)
        session.commit()


# ---------------------------------------------------------------- pool

def parse_duration(iso: str) -> int:
    """ISO-8601 duration (e.g. 'PT1M5S') -> seconds. Unknown -> a large number (filtered out)."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m or not any(m.groups()):
        return 10 ** 6
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def mostly_latin(title: str) -> bool:
    """Captions are written from the title, and the audience is English-speaking: skip titles that
    are mostly non-Latin script (relevanceLanguage only *biases* YouTube's results)."""
    letters = [c for c in title if c.isalpha()]
    if not letters:
        return True
    return sum(c.isascii() or "À" <= c <= "ɏ" for c in letters) / len(letters) >= 0.7


def playable_count(session: Session, theme: str) -> int:
    return session.exec(select(func.count(ReelVideo.id)).where(ReelVideo.theme == theme, ReelVideo.hidden == False)).one()  # noqa: E712


def needs_refill(session: Session, theme: str) -> bool:
    if playable_count(session, theme) < POOL_TARGET:
        return True
    newest = session.exec(select(func.max(ReelVideo.fetched_at)).where(ReelVideo.theme == theme)).one()
    if newest is None:
        return True
    if newest.tzinfo is None:
        newest = newest.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - newest > STALE_AFTER


def refill(session: Session, theme: str) -> int:
    """One search + one details lookup for this world. Returns how many new videos were added."""
    if not configured() or units_used(session) + SEARCH_COST + VIDEOS_COST > DAILY_BUDGET:
        return 0
    stamp = session.get(ApiUsage, f"reelrefill:{theme}")  # 'units' holds the last attempt's epoch time
    now = int(time.time())
    if stamp and now - stamp.units < REFILL_COOLDOWN:
        return 0
    stamp = stamp or ApiUsage(key=f"reelrefill:{theme}", units=0)
    stamp.units = now
    session.add(stamp)
    try:
        session.commit()
    except IntegrityError:  # another request is refilling this world right now
        session.rollback()
        return 0
    key = os.environ["YOUTUBE_API_KEY"]
    query = random.choice(THEMES[theme].get("reel_queries") or [THEMES[theme]["name"]])
    order = random.choice(["relevance", "relevance", "viewCount", "date"])
    try:
        _spend(session, SEARCH_COST)  # errors still cost quota
        r = httpx.get(f"{YT}/search", timeout=TIMEOUT, params={
            "part": "snippet", "q": f"{query} #shorts", "type": "video", "videoDuration": "short",
            "videoEmbeddable": "true", "safeSearch": "strict", "maxResults": 50, "order": order,
            "relevanceLanguage": "en", "regionCode": "GB", "key": key,
        })
        r.raise_for_status()
        known = set(session.exec(select(ReelVideo.video_id).where(ReelVideo.theme == theme)).all())
        ids = [it["id"]["videoId"] for it in r.json().get("items", [])
               if it.get("id", {}).get("videoId") and it["id"]["videoId"] not in known]
        if not ids:
            return 0
        _spend(session, VIDEOS_COST)
        r = httpx.get(f"{YT}/videos", timeout=TIMEOUT, params={
            "part": "snippet,contentDetails,status", "id": ",".join(ids[:50]), "key": key})
        r.raise_for_status()
    except (httpx.HTTPError, ValueError) as e:
        log.warning("reel refill for %s failed: %s", theme, e)
        return 0

    added = 0
    for v in r.json().get("items", []):
        status, details, snip = v.get("status", {}), v.get("contentDetails", {}), v.get("snippet", {})
        secs = parse_duration(details.get("duration", ""))
        blocked = details.get("regionRestriction", {}).get("blocked", [])
        if (not status.get("embeddable") or status.get("privacyStatus") != "public" or secs > MAX_SECONDS
                or details.get("contentRating", {}).get("ytRating") == "ytAgeRestricted" or "GB" in blocked
                or snip.get("liveBroadcastContent", "none") != "none" or not mostly_latin(snip.get("title", ""))):
            continue
        session.add(ReelVideo(video_id=v["id"], theme=theme, title=snip.get("title", "")[:300],
                              channel=snip.get("channelTitle", "")[:120], duration_s=secs, query=query))
        added += 1
    try:
        session.commit()
    except IntegrityError:  # a concurrent refill added some of the same videos
        session.rollback()
        added = 0
    log.info("reel refill %s: q=%r order=%s -> +%d", theme, query, order, added)
    return added


def next_batch(session: Session, theme: str, seen: set[str], n: int = BATCH) -> list[ReelVideo]:
    """n random playable videos this viewer hasn't seen; refills the pool if it's thin."""
    def candidates():
        q = select(ReelVideo).where(ReelVideo.theme == theme, ReelVideo.hidden == False)  # noqa: E712
        return [v for v in session.exec(q).all() if v.video_id not in seen]

    pool = candidates()
    if (len(pool) < n * 3 or needs_refill(session, theme)) and refill(session, theme):
        pool = candidates()
    if not pool:  # seen everything and no quota left: start the loop again
        pool = session.exec(select(ReelVideo).where(ReelVideo.theme == theme, ReelVideo.hidden == False)).all()  # noqa: E712
    return random.sample(pool, min(n, len(pool)))


def ensure_captions(session: Session, videos: list[ReelVideo], theme: str) -> None:
    """Give videos a short in-world caption (one batched LLM call); cached on the row."""
    todo = [v for v in videos if not v.caption]
    if not todo:
        return
    try:
        with llm.budget_cap(6):
            out = llm.reel_captions([(v.id, v.title) for v in todo], theme)
    except llm.TranslationError as e:
        log.warning("reel captions for %s failed: %s", theme, e)
        return
    for v in todo:
        if out.get(v.id):
            v.caption = out[v.id][:200]
            session.add(v)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()


def hide(session: Session, reel_id: int) -> bool:
    v = session.get(ReelVideo, reel_id)
    if v is None:
        return False
    v.hidden = True
    session.add(v)
    session.commit()
    return True
