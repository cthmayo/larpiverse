"""Direct messages: conversations, unread counts, read receipts, sending and translation.

Translation model (see CLAUDE.md "DMs"): a message is rewritten only into the sender's and
recipient's current worlds. If a viewer later switches world, the newest untranslated
messages in that chat are backfilled in ONE batch call when they open it.
"""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_
from sqlmodel import Session, select

from . import llm
from .db import Conversation, Message, MessageTranslation, User

log = logging.getLogger("larpiverse.dms")

MAX_MESSAGE = 1000
PAGE = 40            # messages per thread page
HISTORY = 4          # recent messages passed to the LLM for consistency
BACKFILL_MAX = 20    # max messages rewritten in one backfill call
RATE_PER_MINUTE = 8  # per-user send limit (protects the shared free LLM quota)


class RateLimited(Exception):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- conversations

def pair(u1: int, u2: int) -> tuple[int, int]:
    return (u1, u2) if u1 < u2 else (u2, u1)


def find_conversation(session: Session, u1: int, u2: int) -> Conversation | None:
    a, b = pair(u1, u2)
    return session.exec(select(Conversation).where(Conversation.user_a_id == a, Conversation.user_b_id == b)).first()


def get_or_create_conversation(session: Session, u1: int, u2: int) -> Conversation:
    conv = find_conversation(session, u1, u2)
    if conv is None:
        a, b = pair(u1, u2)
        conv = Conversation(user_a_id=a, user_b_id=b)
        session.add(conv)
        session.commit()
        session.refresh(conv)
    return conv


def is_member(conv: Conversation, user_id: int) -> bool:
    return user_id in (conv.user_a_id, conv.user_b_id)


def other_id(conv: Conversation, me_id: int) -> int:
    return conv.user_b_id if conv.user_a_id == me_id else conv.user_a_id


def my_last_read(conv: Conversation, me_id: int) -> int:
    return conv.a_last_read_id if conv.user_a_id == me_id else conv.b_last_read_id


def their_last_read(conv: Conversation, me_id: int) -> int:
    return conv.b_last_read_id if conv.user_a_id == me_id else conv.a_last_read_id


def latest_message_id(session: Session, conv_id: int) -> int:
    return session.exec(select(func.coalesce(func.max(Message.id), 0)).where(Message.conversation_id == conv_id)).one()


def mark_read(session: Session, conv: Conversation, me_id: int) -> None:
    latest = latest_message_id(session, conv.id)
    if conv.user_a_id == me_id and conv.a_last_read_id < latest:
        conv.a_last_read_id = latest
    elif conv.user_b_id == me_id and conv.b_last_read_id < latest:
        conv.b_last_read_id = latest
    else:
        return
    session.add(conv)
    session.commit()


def _unread_condition(me_id: int):
    return and_(
        Message.sender_id != me_id,
        or_(
            and_(Conversation.user_a_id == me_id, Message.id > Conversation.a_last_read_id),
            and_(Conversation.user_b_id == me_id, Message.id > Conversation.b_last_read_id),
        ),
    )


def unread_total(session: Session, me_id: int) -> int:
    return session.exec(
        select(func.count(Message.id)).join(Conversation, Conversation.id == Message.conversation_id)
        .where(_unread_condition(me_id))
    ).one()


def unread_by_conversation(session: Session, me_id: int) -> dict[int, int]:
    rows = session.exec(
        select(Message.conversation_id, func.count(Message.id))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(_unread_condition(me_id)).group_by(Message.conversation_id)
    ).all()
    return dict(rows)


def seen_by_other(session: Session, conv: Conversation, me_id: int) -> bool:
    """True if the other person has opened the chat since my newest message."""
    my_latest = session.exec(select(func.coalesce(func.max(Message.id), 0)).where(
        Message.conversation_id == conv.id, Message.sender_id == me_id)).one()
    return bool(my_latest) and their_last_read(conv, me_id) >= my_latest


# ---------------------------------------------------------------- translation

def _translations(session: Session, msg_ids: list[int], theme: str) -> dict[int, str]:
    if not msg_ids:
        return {}
    return {r.message_id: r.body for r in session.exec(select(MessageTranslation).where(
        MessageTranslation.message_id.in_(msg_ids), MessageTranslation.theme == theme))}


def _history(session: Session, conv_id: int, before_id: int, sender_id: int, themes: list[str]) -> dict:
    recent = session.exec(select(Message).where(Message.conversation_id == conv_id, Message.id < before_id)
                          .order_by(Message.id.desc()).limit(HISTORY)).all()[::-1]
    out = {}
    for t in themes:
        trs = _translations(session, [m.id for m in recent], t)
        out[t] = [("sender" if m.sender_id == sender_id else "recipient", trs.get(m.id, m.original_body)) for m in recent]
    return out


def translate_message(session: Session, msg: Message, themes: list[str]) -> None:
    """Fill in the given worlds for one message (skipping ones that already exist)."""
    have = set(session.exec(select(MessageTranslation.theme).where(MessageTranslation.message_id == msg.id)).all())
    todo = [t for t in dict.fromkeys(themes) if t not in have]
    try:
        if todo:
            history = _history(session, msg.conversation_id, msg.id, msg.sender_id, todo)
            for theme, text in llm.translate_message(msg.original_body, todo, history).items():
                session.add(MessageTranslation(message_id=msg.id, theme=theme, body=text))
        msg.status = "done"
    except llm.TranslationError as e:
        log.warning("message %s translation failed: %s", msg.id, e)
        msg.status = "failed"
    session.add(msg)
    session.commit()


def participants_themes(session: Session, conv: Conversation) -> list[str]:
    a, b = session.get(User, conv.user_a_id), session.get(User, conv.user_b_id)
    return list(dict.fromkeys([a.theme, b.theme]))


def check_rate_limit(session: Session, sender_id: int) -> None:
    since = _utcnow() - timedelta(minutes=1)
    n = session.exec(select(func.count(Message.id)).where(Message.sender_id == sender_id, Message.created_at >= since)).one()
    if n >= RATE_PER_MINUTE:
        raise RateLimited()


def send(session: Session, conv: Conversation, sender: User, body: str) -> Message:
    check_rate_limit(session, sender.id)
    msg = Message(conversation_id=conv.id, sender_id=sender.id, original_body=body)
    session.add(msg)
    conv.last_message_at = _utcnow()
    session.add(conv)
    session.commit()
    session.refresh(msg)
    # Sending counts as having read everything up to and including your own message.
    mark_read(session, conv, sender.id)
    translate_message(session, msg, participants_themes(session, conv))
    return msg


def backfill(session: Session, msgs: list[Message], theme: str) -> None:
    """Viewer's world has no version of some messages (they switched world): rewrite the newest
    BACKFILL_MAX of them in one call. Failures are logged and the original is shown instead."""
    have = _translations(session, [m.id for m in msgs], theme)
    missing = [m for m in msgs if m.id not in have][-BACKFILL_MAX:]
    if not missing:
        return
    try:
        for mid, text in llm.translate_messages_batch([(m.id, m.original_body) for m in missing], theme).items():
            session.add(MessageTranslation(message_id=mid, theme=theme, body=text))
        session.commit()
    except llm.TranslationError as e:
        log.warning("backfill of %d messages into %s failed: %s", len(missing), theme, e)
        session.rollback()


INBOX_BUDGET = 6.0  # seconds: the inbox page must stay well inside the host time limit


def backfill_previews(session: Session, msgs: list[Message], theme: str) -> None:
    """Inbox: give each conversation's newest message a version in the viewer's world (they may
    have switched world since it arrived). One batched call; on failure the original is shown."""
    have = _translations(session, [m.id for m in msgs], theme)
    missing = [m for m in msgs if m.id not in have][:BACKFILL_MAX]
    if not missing:
        return
    try:
        with llm.budget_cap(INBOX_BUDGET):
            out = llm.translate_previews_batch([(m.id, m.original_body) for m in missing], theme)
        for mid, text in out.items():
            session.add(MessageTranslation(message_id=mid, theme=theme, body=text))
        session.commit()
    except Exception as e:  # noqa: BLE001 - translation failure or a concurrent insert: show originals
        log.warning("inbox backfill of %d previews into %s failed: %s", len(missing), theme, e)
        session.rollback()


# ---------------------------------------------------------------- views

def fetch_messages(session: Session, conv_id: int, before: int | None = None, after: int | None = None,
                   limit: int = PAGE) -> list[Message]:
    q = select(Message).where(Message.conversation_id == conv_id)
    if after is not None:
        return session.exec(q.where(Message.id > after).order_by(Message.id)).all()
    if before is not None:
        q = q.where(Message.id < before)
    return session.exec(q.order_by(Message.id.desc()).limit(limit)).all()[::-1]


def bubble_views(session: Session, msgs: list[Message], me: User, theme: str) -> list[dict]:
    trs = _translations(session, [m.id for m in msgs], theme)
    senders = {u.id: u for u in session.exec(select(User).where(User.id.in_({m.sender_id for m in msgs})))} if msgs else {}
    views = []
    for m in msgs:
        created = m.created_at if m.created_at.tzinfo else m.created_at.replace(tzinfo=timezone.utc)
        views.append({
            "id": m.id,
            "mine": m.sender_id == me.id,
            "author": senders.get(m.sender_id),
            "text": trs.get(m.id, m.original_body),
            "original": m.original_body,
            "translated": m.id in trs,
            "status": m.status,
            "created_at": created,
            "day": created.date(),
        })
    return views


def inbox_rows(session: Session, me: User, theme: str) -> list[dict]:
    convs = session.exec(select(Conversation).where(
        or_(Conversation.user_a_id == me.id, Conversation.user_b_id == me.id)
    ).order_by(Conversation.last_message_at.desc())).all()
    if not convs:
        return []
    unread = unread_by_conversation(session, me.id)
    others = {u.id: u for u in session.exec(select(User).where(User.id.in_({other_id(c, me.id) for c in convs})))}
    # newest message per conversation
    last_ids = dict(session.exec(select(Message.conversation_id, func.max(Message.id))
                                 .where(Message.conversation_id.in_([c.id for c in convs]))
                                 .group_by(Message.conversation_id)).all())
    last_msgs = {m.id: m for m in session.exec(select(Message).where(Message.id.in_(list(last_ids.values()))))} if last_ids else {}
    backfill_previews(session, sorted(last_msgs.values(), key=lambda m: -m.id), theme)
    trs = _translations(session, list(last_msgs), theme)
    rows = []
    for c in convs:
        m = last_msgs.get(last_ids.get(c.id))
        if m is None:
            continue  # conversation with no messages: don't list it
        created = m.created_at if m.created_at.tzinfo else m.created_at.replace(tzinfo=timezone.utc)
        rows.append({
            "id": c.id,
            "other": others[other_id(c, me.id)],
            "preview": trs.get(m.id, m.original_body),
            "mine": m.sender_id == me.id,
            "unread": unread.get(c.id, 0),
            "at": created,
        })
    return rows
