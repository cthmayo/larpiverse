"""$LARPIV: the LARPiverse in-app coin. A ledger in the database with no cash value.

Earned by winning word-game rounds (fewer guesses = more), capped per day so unlimited rounds
can't be farmed. Each world shows it in its own currency (doubloons, credits, …). Coins can be
'bridged' to a real ERC-20 on the Base Sepolia TESTNET (app/chain.py), purely for fun.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from .db import CoinTx, IllionRound, WordGame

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


def recent(session: Session, user_id: int, n: int = 8) -> list[CoinTx]:
    return session.exec(select(CoinTx).where(CoinTx.user_id == user_id).order_by(CoinTx.id.desc()).limit(n)).all()
