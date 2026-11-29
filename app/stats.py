"""Activity stats shown on the profile 'Stats' tab: Reels watched/scrolled and word-game results.

Word-game stats are computed from WordGame history (nothing extra stored):
- completed = won + lost (+ abandoned: a round given up after at least one guess counts as a loss,
  so you can't protect a streak by skipping a hard word)
- current streak = wins since the most recent loss; best = longest run of wins
"""

from datetime import datetime, timezone

from sqlmodel import Session, select

from sqlalchemy import func

from .db import IllionPick, IllionRound, ReelStats, WordGame

PX_TO_METRES = 0.0254 / 96     # a CSS pixel is 1/96 inch
MAX_WATCHED_PER_REPORT = 100   # clamps so a tampered client can't inflate stats wildly
MAX_PX_PER_REPORT = 250_000


def record_reels(session: Session, user_id: int, watched: int, px: int) -> ReelStats:
    watched = max(0, min(int(watched), MAX_WATCHED_PER_REPORT))
    px = max(0, min(int(px), MAX_PX_PER_REPORT))
    row = session.get(ReelStats, user_id) or ReelStats(user_id=user_id)
    row.reels_watched += watched
    row.scroll_px += px
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    return row


def reel_stats(session: Session, user_id: int) -> dict:
    row = session.get(ReelStats, user_id)
    watched, px = (row.reels_watched, row.scroll_px) if row else (0, 0)
    return {"watched": watched, "metres": px * PX_TO_METRES}


def format_distance(metres: float) -> str:
    if metres >= 1000:
        return f"{metres / 1000:.2f} km"
    if metres >= 10:
        return f"{metres:.0f} m"
    return f"{metres:.1f} m"


def word_stats(session: Session, user_id: int, theme: str | None = None) -> dict:
    """theme=None: every world combined; otherwise only rounds played in that world."""
    q = select(WordGame).where(WordGame.user_id == user_id, WordGame.status.in_(["won", "lost", "abandoned"]))
    if theme:
        q = q.where(WordGame.theme == theme)
    games = session.exec(q.order_by(WordGame.finished_at, WordGame.id)).all()
    played = len(games)
    won = sum(g.status == "won" for g in games)
    distribution = {n: 0 for n in range(1, 7)}
    best = run = 0
    for g in games:
        if g.status == "won":
            run += 1
            best = max(best, run)
            n = len([x for x in g.guesses.split(",") if x])
            if 1 <= n <= 6:
                distribution[n] += 1
        else:
            run = 0
    top = max(distribution.values()) or 1
    return {
        "played": played,
        "won": won,
        "win_pct": round(100 * won / played) if played else 0,
        "current_streak": run,
        "best_streak": best,
        "distribution": [{"guesses": n, "count": c, "pct": round(100 * c / top)} for n, c in distribution.items()],
    }


def illion_stats(session: Session, user_id: int, theme: str | None = None) -> dict:
    """-illion game: finished rounds (done + abandoned mid-way), best/average score, rarest finds.
    theme=None: every world combined; otherwise only that world's rounds."""
    q = select(IllionRound).where(IllionRound.user_id == user_id, IllionRound.status.in_(["done", "abandoned"]))
    if theme:
        q = q.where(IllionRound.theme == theme)
    rounds = session.exec(q).all()
    done = [r.score for r in rounds if r.status == "done"]
    ids = [r.id for r in rounds]
    oneins = 0
    if ids:
        oneins = session.exec(select(func.count()).select_from(IllionPick).where(
            IllionPick.round_id.in_(ids), IllionPick.tier == "o")).one()
    return {
        "played": len(rounds),
        "best": max(done, default=0),
        "average": round(sum(done) / len(done)) if done else 0,
        "oneins": oneins,
    }
