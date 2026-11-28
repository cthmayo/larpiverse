"""The word-guessing game: 6 tries to find a themed 4-7 letter word.

Server-authoritative: the answer never leaves the server until the round is over, and guesses are
validated and scored here. Each round is a WordGame row (history for future stats/streaks).
"""

import random
import secrets
from datetime import datetime, timezone
from pathlib import Path

from sqlmodel import Session, select

from .db import WordGame
from .wordlists import answers

MAX_GUESSES = 6
RECENT_AVOID = 20  # don't repeat any of a player's last N answers in a world (if the list allows)

_DICT_PATH = Path(__file__).parent / "data" / "words.txt"
DICTIONARY: frozenset[str] = frozenset(_DICT_PATH.read_text(encoding="utf-8").split())


class GuessError(Exception):
    """Invalid guess. `code` is a UI-strings key for the themed message."""
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def is_valid_word(word: str, theme: str) -> bool:
    return word in DICTIONARY or word in answers(theme)


def score(guess: str, answer: str) -> list[str]:
    """Per-letter result: 'hit' (right place), 'near' (in the word elsewhere), 'miss'.
    Two passes so repeated letters are counted correctly: hits first, then nears limited by
    how many of that letter remain unmatched in the answer."""
    result = ["miss"] * len(guess)
    remaining: dict[str, int] = {}
    for i, (g, a) in enumerate(zip(guess, answer)):
        if g == a:
            result[i] = "hit"
        else:
            remaining[a] = remaining.get(a, 0) + 1
    for i, g in enumerate(guess):
        if result[i] != "hit" and remaining.get(g, 0) > 0:
            result[i] = "near"
            remaining[g] -= 1
    return result


# ---------------------------------------------------------------- who is playing

def viewer_filter(user_id: int | None, anon_key: str | None):
    if user_id is not None:
        return WordGame.user_id == user_id
    return (WordGame.user_id.is_(None)) & (WordGame.anon_key == anon_key)


def anon_key_for(session_dict: dict) -> str:
    """Logged-out players get a random key stored in their signed session cookie."""
    key = session_dict.get("wg_anon")
    if not key:
        key = secrets.token_hex(12)
        session_dict["wg_anon"] = key
    return key


# ---------------------------------------------------------------- rounds

def current_game(session: Session, user_id: int | None, anon_key: str | None, theme: str) -> WordGame | None:
    """The player's most recent round in this world (playing or just finished), if any."""
    return session.exec(select(WordGame).where(viewer_filter(user_id, anon_key), WordGame.theme == theme)
                        .order_by(WordGame.id.desc())).first()


def new_game(session: Session, user_id: int | None, anon_key: str | None, theme: str) -> WordGame:
    # Leaving a round mid-way: if you'd already guessed, it counts as given up (a loss for
    # streaks, so a hard word can't be skipped for free). An untouched round is marked 'skipped':
    # ignored by stats, but still remembered so its answer isn't served again soon.
    for old in session.exec(select(WordGame).where(viewer_filter(user_id, anon_key), WordGame.theme == theme,
                                                   WordGame.status == "playing")).all():
        old.status = "abandoned" if guess_list(old) else "skipped"
        old.finished_at = datetime.now(timezone.utc)
        session.add(old)
    session.commit()
    pool = answers(theme)
    recent = set(session.exec(select(WordGame.answer).where(viewer_filter(user_id, anon_key), WordGame.theme == theme)
                              .order_by(WordGame.id.desc()).limit(RECENT_AVOID)).all())
    fresh = [w for w in pool if w not in recent] or pool
    game = WordGame(user_id=user_id, anon_key=None if user_id is not None else anon_key, theme=theme,
                    answer=random.choice(fresh))
    session.add(game)
    session.commit()
    session.refresh(game)
    return game


def guess_list(game: WordGame) -> list[str]:
    return [g for g in game.guesses.split(",") if g]


def play(session: Session, game: WordGame, raw: str) -> list[str]:
    """Validate + record a guess, update the status, and return its scoring."""
    if game.status != "playing":
        raise GuessError("words_over")
    word = (raw or "").strip().lower()
    if len(word) != len(game.answer):
        raise GuessError("words_wrong_length")
    if not word.isascii() or not word.isalpha():
        raise GuessError("words_not_word")
    if word in guess_list(game):
        raise GuessError("words_already")
    if not is_valid_word(word, game.theme):
        raise GuessError("words_not_word")
    guesses = guess_list(game) + [word]
    game.guesses = ",".join(guesses)
    if word == game.answer:
        game.status = "won"
    elif len(guesses) >= MAX_GUESSES:
        game.status = "lost"
    if game.status != "playing":
        game.finished_at = datetime.now(timezone.utc)
    session.add(game)
    session.commit()
    return score(word, game.answer)


def board(game: WordGame) -> dict:
    """Everything the page needs. The answer is included ONLY once the round is over."""
    rows = [{"word": g, "result": score(g, game.answer)} for g in guess_list(game)]
    keys: dict[str, str] = {}  # best-known state per letter for the on-screen keyboard
    rank = {"miss": 0, "near": 1, "hit": 2}
    for r in rows:
        for ch, res in zip(r["word"], r["result"]):
            if rank[res] > rank.get(keys.get(ch, ""), -1):
                keys[ch] = res
    return {
        "id": game.id,
        "length": len(game.answer),
        "max_guesses": MAX_GUESSES,
        "rows": rows,
        "keys": keys,
        "status": game.status,
        "answer": game.answer if game.status != "playing" else None,
    }
