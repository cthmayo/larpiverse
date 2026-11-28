"""$LARPIV: the LARPiverse in-app coin. A ledger in the database with no cash value.

Earned by winning word-game rounds (fewer guesses = more), capped per day so unlimited rounds
can't be farmed. Each world shows it in its own currency (doubloons, credits, …). Coins can be
'bridged' to a real ERC-20 on the Base Sepolia TESTNET (app/chain.py), purely for fun.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from .db import CoinTx, IllionRound, ReelBonus, WordGame

BASE_WIN = 10
PER_SPARE_GUESS = 5      # 6-guess win = 10, 1-guess win = 35
DAILY_CAP = 150          # max coins earned per user per UTC day (anti-farming)
BRIDGE_MIN = 10
BRIDGE_COOLDOWN = timedelta(minutes=10)


def balance(session: Session, user_id: int) -> int:
    return int(session.exec(select(func.coalesce(func.sum(CoinTx.amount), 0)).where(CoinTx.user_id == user_id)).one())


def earned_today(session: Session, user_id: int) -> int:
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(session.exec(select(func.coalesce(func.sum(CoinTx.amount), 0)).where(
        CoinTx.user_id == user_id, CoinTx.amount > 0, CoinTx.created_at >= start)).one())


def total_earned(session: Session, user_id: int) -> int:
    return int(session.exec(select(func.coalesce(func.sum(CoinTx.amount), 0)).where(
        CoinTx.user_id == user_id, CoinTx.amount > 0)).one())


def win_reward(guesses: int) -> int:
    return BASE_WIN + PER_SPARE_GUESS * max(0, 6 - guesses)


def award_word_win(session: Session, game: WordGame) -> tuple[int, bool]:
    """Pay for a won round. Returns (coins paid, capped?). Idempotent per round."""
    if game.user_id is None or game.status != "won":
        return 0, False
    ref = f"word:{game.id}"
    if session.exec(select(CoinTx).where(CoinTx.ref == ref)).first():
        return 0, False
    guesses = len([g for g in game.guesses.split(",") if g])
    room = max(0, DAILY_CAP - earned_today(session, game.user_id))
    amount = min(win_reward(guesses), room)
    if amount <= 0:
        return 0, True
    session.add(CoinTx(user_id=game.user_id, amount=amount, reason="word_win", ref=ref))
    try:
        session.commit()
    except IntegrityError:  # paid concurrently
        session.rollback()
        return 0, False
    return amount, amount < win_reward(guesses)


ILLION_PER_COIN = 20     # 1 coin per 20 points
ILLION_MAX = 35


def illion_reward(score: int) -> int:
    return min(ILLION_MAX, max(0, score) // ILLION_PER_COIN)


def award_illion(session: Session, rnd: IllionRound) -> tuple[int, bool]:
    """Pay for a finished -illion round (shares the daily cap). Idempotent per round."""
    if rnd.user_id is None or rnd.status != "done":
        return 0, False
    full = illion_reward(rnd.score)
    ref = f"illion:{rnd.id}"
    if full <= 0 or session.exec(select(CoinTx).where(CoinTx.ref == ref)).first():
        return 0, False
    amount = min(full, max(0, DAILY_CAP - earned_today(session, rnd.user_id)))
    if amount <= 0:
        return 0, True
    session.add(CoinTx(user_id=rnd.user_id, amount=amount, reason="illion", ref=ref))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return 0, False
    return amount, amount < full


# ---------------------------------------------------------------- bonuses (own limits, not the game cap)
DAILY_BONUS = 10
FIRST_POST_BONUS = 15
REELS_PX_PER_COIN = round(96 / 0.0254)  # 1 coin per metre scrolled (a CSS px is 1/96 inch)
REELS_DAILY_MAX = 30


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _pay_once(session: Session, user_id: int, amount: int, reason: str, ref: str) -> int:
    if amount <= 0 or session.exec(select(CoinTx.id).where(CoinTx.ref == ref)).first():
        return 0
    session.add(CoinTx(user_id=user_id, amount=amount, reason=reason, ref=ref))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return 0
    return amount


def award_daily(session: Session, user_id: int) -> int:
    return _pay_once(session, user_id, DAILY_BONUS, "daily", f"daily:{user_id}:{today()}")


def award_first_post(session: Session, user_id: int) -> int:
    return _pay_once(session, user_id, FIRST_POST_BONUS, "post", f"post:{user_id}:{today()}")


def award_reels(session: Session, user_id: int, px: int) -> int:
    """Add today's (already clamped) scroll distance and pay 1 coin per whole metre, max 30/day."""
    day = today()
    row = session.exec(select(ReelBonus).where(ReelBonus.user_id == user_id, ReelBonus.day == day)).first()
    if row is None:
        row = ReelBonus(user_id=user_id, day=day)
    row.px += max(0, int(px))
    due = min(REELS_DAILY_MAX, row.px // REELS_PX_PER_COIN)
    pay = due - row.paid
    session.add(row)
    if pay > 0:
        row.paid = due
        session.add(CoinTx(user_id=user_id, amount=pay, reason="reels", ref=f"reels:{user_id}:{day}:{due}"))
    try:
        session.commit()
    except IntegrityError:  # a concurrent report paid this step already
        session.rollback()
        return 0
    return max(0, pay)


def recent(session: Session, user_id: int, n: int = 8) -> list[CoinTx]:
    return session.exec(select(CoinTx).where(CoinTx.user_id == user_id).order_by(CoinTx.id.desc()).limit(n)).all()
