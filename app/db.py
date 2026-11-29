"""Database engine and models. SQLite locally, Postgres (e.g. Neon) in production via DATABASE_URL."""

import os
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, Session, SQLModel, create_engine


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _database_url() -> str:
    # On Vercel without a DATABASE_URL, fall back to /tmp (writable but EPHEMERAL: data is lost).
    default = "sqlite:////tmp/larpiverse.db" if os.getenv("VERCEL") else "sqlite:///larpiverse.db"
    url = os.getenv("DATABASE_URL", default)
    # Vercel/Neon often hand out postgres:// URLs; SQLAlchemy needs a driver name.
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


DATABASE_URL = _database_url()
DB_KIND = "postgres" if DATABASE_URL.startswith("postgresql") else "sqlite"
# On Vercel, SQLite lives in /tmp per serverless instance: data vanishes and differs between instances.
DB_IS_EPHEMERAL = DB_KIND == "sqlite" and bool(os.getenv("VERCEL"))
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_connect_args, pool_pre_ping=True)


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True, max_length=32)
    password_hash: str
    theme: str
    created_at: datetime = Field(default_factory=_utcnow)


class Post(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    author_id: int = Field(foreign_key="user.id", index=True)
    original_title: str = Field(max_length=300)
    original_body: str = ""
    status: str = "pending"  # pending | done | failed
    created_at: datetime = Field(default_factory=_utcnow, index=True)


class PostTranslation(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("post_id", "theme"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    post_id: int = Field(foreign_key="post.id", index=True)
    theme: str
    title: str
    body: str = ""


class PostLink(SQLModel, table=True):
    """The URL of a link post (Reddit-style). A separate table so it deploys via create_all
    without migrating the existing post table. URLs are never sent to the LLM."""
    post_id: int = Field(foreign_key="post.id", primary_key=True)
    url: str = Field(max_length=2000)


class Comment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    post_id: int = Field(foreign_key="post.id", index=True)
    author_id: int = Field(foreign_key="user.id")
    parent_id: Optional[int] = Field(default=None, foreign_key="comment.id")
    original_body: str
    status: str = "pending"
    created_at: datetime = Field(default_factory=_utcnow)


class CommentTranslation(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("comment_id", "theme"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    comment_id: int = Field(foreign_key="comment.id", index=True)
    theme: str
    body: str


class Profile(SQLModel, table=True):
    """Per-user profile. A separate table (not columns on User) so it deploys via create_all
    without a migration: production Postgres already has the user table."""
    user_id: int = Field(foreign_key="user.id", primary_key=True)
    bio: str = Field(default="", max_length=300)
    status: str = "done"  # pending | done | failed
    updated_at: datetime = Field(default_factory=_utcnow)


class ProfileTranslation(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("user_id", "theme"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    theme: str
    bio: str


class Conversation(SQLModel, table=True):
    """A one-to-one DM thread. user_a_id < user_b_id, so each pair has exactly one row.
    a_/b_last_read_id drive unread counts and read receipts ('Seen')."""
    __table_args__ = (UniqueConstraint("user_a_id", "user_b_id"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_a_id: int = Field(foreign_key="user.id", index=True)
    user_b_id: int = Field(foreign_key="user.id", index=True)
    created_at: datetime = Field(default_factory=_utcnow)
    last_message_at: datetime = Field(default_factory=_utcnow, index=True)
    a_last_read_id: int = 0
    b_last_read_id: int = 0


class Message(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    conversation_id: int = Field(foreign_key="conversation.id", index=True)
    sender_id: int = Field(foreign_key="user.id", index=True)
    original_body: str = Field(max_length=1000)
    status: str = "pending"  # pending | done | failed
    created_at: datetime = Field(default_factory=_utcnow, index=True)


class MessageTranslation(SQLModel, table=True):
    """Only the participants' worlds are stored (plus backfills when someone switches world)."""
    __table_args__ = (UniqueConstraint("message_id", "theme"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    message_id: int = Field(foreign_key="message.id", index=True)
    theme: str
    body: str


class ReelVideo(SQLModel, table=True):
    """A YouTube Short in a world's shared reel pool (one row per video per world).
    The pool is shared by every viewer, so YouTube's ~100 searches/day quota goes a long way."""
    __table_args__ = (UniqueConstraint("video_id", "theme"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    video_id: str = Field(max_length=32, index=True)
    theme: str = Field(index=True)
    title: str = ""
    channel: str = ""
    duration_s: int = 0
    query: str = ""
    caption: str = ""  # short in-world caption written by the LLM (cached)
    hidden: bool = False  # reported, or found to be unplayable
    fetched_at: datetime = Field(default_factory=_utcnow)


class WordGame(SQLModel, table=True):
    """One round of the word-guessing game. Kept after it ends, which is the history that future
    stats/streaks will be built from. Logged-out players are identified by anon_key (in their
    signed session cookie)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    anon_key: Optional[str] = Field(default=None, max_length=32, index=True)
    theme: str
    answer: str = Field(max_length=16)
    guesses: str = ""  # comma-separated, in order
    status: str = "playing"  # playing | won | lost | abandoned (left after guessing) | skipped (left untouched)
    created_at: datetime = Field(default_factory=_utcnow)
    finished_at: Optional[datetime] = None


class ReelStats(SQLModel, table=True):
    """Per-user Reels activity: how many reels they've watched and how far they've scrolled (CSS px)."""
    user_id: int = Field(foreign_key="user.id", primary_key=True)
    reels_watched: int = 0
    scroll_px: int = 0
    updated_at: datetime = Field(default_factory=_utcnow)


class CoinTx(SQLModel, table=True):
    """$LARPIV in-app coin ledger. Balance = SUM(amount). `ref` is unique, so a reward (e.g.
    'word:123') can never be paid twice. No cash value; see app/coins.py."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    amount: int
    reason: str = Field(max_length=32)  # word_win | bridge_out | …
    ref: str = Field(max_length=96, unique=True)
    detail: str = ""  # e.g. a testnet tx hash for bridge_out
    created_at: datetime = Field(default_factory=_utcnow, index=True)


class Wallet(SQLModel, table=True):
    """A player's linked EVM address (for minting $LARPIV on the Base Sepolia testnet)."""
    user_id: int = Field(foreign_key="user.id", primary_key=True)
    address: str = Field(max_length=42)
    last_bridge_at: Optional[datetime] = None


class Friendship(SQLModel, table=True):
    """One row per pair (user_a_id < user_b_id). status: pending (requester_id asked) | accepted."""
    __table_args__ = (UniqueConstraint("user_a_id", "user_b_id"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_a_id: int = Field(foreign_key="user.id", index=True)
    user_b_id: int = Field(foreign_key="user.id", index=True)
    requester_id: int = Field(foreign_key="user.id")
    status: str = "pending"
    created_at: datetime = Field(default_factory=_utcnow)


class ApiUsage(SQLModel, table=True):
    """Daily external-API quota spent (e.g. YouTube units), keyed like 'youtube:2026-11-28' (Pacific day)."""
    key: str = Field(primary_key=True, max_length=64)
    units: int = 0


class IllionRound(SQLModel, table=True):
    """One round (7 prompts) of the -illion rarity game. prompts = comma-separated prompt ids."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    anon_key: Optional[str] = Field(default=None, max_length=32, index=True)
    theme: str
    prompts: str
    step: int = 0                       # index of the prompt being answered
    prompt_started_at: datetime = Field(default_factory=_utcnow)
    score: int = 0
    status: str = "playing"             # playing | done | abandoned (left mid-round) | skipped (left untouched)
    created_at: datetime = Field(default_factory=_utcnow)
    finished_at: Optional[datetime] = None


class IllionPick(SQLModel, table=True):
    """One answer in a round. answer_key (normalised canonical) feeds crowd rarity per prompt."""
    __table_args__ = (UniqueConstraint("round_id", "step"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    round_id: int = Field(foreign_key="illionround.id", index=True)
    step: int
    prompt_id: str = Field(max_length=32, index=True)
    raw: str = Field(default="", max_length=64)
    answer_key: str = Field(default="", max_length=64, index=True)
    tier: str = Field(default="", max_length=1)
    points: int = 0
    outcome: str = Field(default="invalid", max_length=12)  # ok | invalid | skipped | timeout | unchecked
    created_at: datetime = Field(default_factory=_utcnow)


class IllionAnswer(SQLModel, table=True):
    """An answer the AI judged (not in the curated list). tier 'x' = judged wrong (cached too)."""
    __table_args__ = (UniqueConstraint("prompt_id", "key"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    theme: str
    prompt_id: str = Field(max_length=32, index=True)
    key: str = Field(max_length=64)
    canonical: str = Field(max_length=64)
    tier: str = Field(max_length=1)
    source: str = "ai"
    created_at: datetime = Field(default_factory=_utcnow)


class BadgeOwned(SQLModel, table=True):
    """A shop badge a user bought (see app/badges.py)."""
    __table_args__ = (UniqueConstraint("user_id", "badge_id"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    badge_id: str = Field(max_length=32)
    bought_at: datetime = Field(default_factory=_utcnow)


class ReelBonus(SQLModel, table=True):
    """Reels scrolled per user per UTC day (CSS px) and the coins already paid for it."""
    __table_args__ = (UniqueConstraint("user_id", "day"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    day: str = Field(max_length=10)
    px: int = 0
    paid: int = 0


class ContentState(SQLModel, table=True):
    """Edit/delete state for a post or comment (a separate table: create_all can't add columns
    to the existing post/comment tables). No row = never edited, not deleted."""
    __table_args__ = (UniqueConstraint("target_type", "target_id"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    target_type: str = Field(max_length=8)  # post | comment
    target_id: int = Field(index=True)
    edited_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None


class Notification(SQLModel, table=True):
    """Someone replied to your post (post_reply) or to your comment (comment_reply)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    kind: str = Field(max_length=16)
    actor_id: int = Field(foreign_key="user.id")
    post_id: int = Field(foreign_key="post.id")
    comment_id: int = Field(foreign_key="comment.id")
    created_at: datetime = Field(default_factory=_utcnow)
    read_at: Optional[datetime] = Field(default=None, index=True)


class AvatarSource(SQLModel, table=True):
    """A user's uploaded profile photo (cleaned, 512px WebP in the PRIVATE R2 bucket)."""
    user_id: int = Field(foreign_key="user.id", primary_key=True)
    version: int = 1
    orig_key: str = Field(max_length=128)
    uploaded_at: datetime = Field(default_factory=_utcnow)


class AvatarImage(SQLModel, table=True):
    """One world's restyled version of a user's photo (PUBLIC R2 bucket, key includes the version)."""
    __table_args__ = (UniqueConstraint("user_id", "theme"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    theme: str = Field(max_length=16, index=True)
    version: int
    key: str = Field(max_length=128)
    created_at: datetime = Field(default_factory=_utcnow)


class PostImage(SQLModel, table=True):
    """An image attached to a post. The uploaded original is in the PRIVATE R2 bucket (only its
    author can see it); everyone else sees per-world repaints (PostImageWorld). A report hides it."""
    post_id: int = Field(foreign_key="post.id", primary_key=True)
    orig_key: str = Field(max_length=128)
    width: int
    height: int
    reported_at: Optional[datetime] = None
    reported_by: Optional[int] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=_utcnow)


class PostImageWorld(SQLModel, table=True):
    """One world's repaint of a post image (PUBLIC R2 bucket)."""
    __table_args__ = (UniqueConstraint("post_id", "theme"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    post_id: int = Field(foreign_key="post.id", index=True)
    theme: str = Field(max_length=16)
    key: str = Field(max_length=128)
    created_at: datetime = Field(default_factory=_utcnow)


class Poke(SQLModel, table=True):
    """Facebook-style pokes between two friends: one row per pair (user_a_id < user_b_id).
    last_poker_id poked most recently; the other person must poke back before they can poke again."""
    __table_args__ = (UniqueConstraint("user_a_id", "user_b_id"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_a_id: int = Field(foreign_key="user.id", index=True)
    user_b_id: int = Field(foreign_key="user.id", index=True)
    last_poker_id: int = Field(foreign_key="user.id", index=True)
    count: int = 0                      # total pokes exchanged, both directions
    updated_at: datetime = Field(default_factory=_utcnow)


class SocialNotification(SQLModel, table=True):
    """Friend request / accepted / poke notifications. A separate table because Notification's
    post_id/comment_id columns are required (and create_all can't change existing tables)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    kind: str = Field(max_length=16)          # friend_request | friend_accept | poke
    actor_id: int = Field(foreign_key="user.id")
    created_at: datetime = Field(default_factory=_utcnow)
    read_at: Optional[datetime] = Field(default=None, index=True)


class Vote(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("user_id", "target_type", "target_id"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    target_type: str  # "post" | "comment"
    target_id: int = Field(index=True)
    value: int  # +1 / -1


def init_db() -> None:
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
