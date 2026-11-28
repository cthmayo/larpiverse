"""The -illion game (Rockillion, Piratillion, …): name the RAREST correct answer you can.

A round is 7 themed prompts, 25 s each. A correct answer scores by rarity tier:
  c common 10 · u uncommon 30 · r rare 60 · d deep cut 85 · o one in an -illion 100
Wrong, skipped or timed-out = 0. Max 700.

Rarity comes from three sources, in this order of authority:
1. Crowd: once a prompt has CROWD_MIN valid answers recorded, an answer's tier is its share of picks.
2. Curated: app/illion_data.py gives every listed answer a starting tier.
3. AI: an answer that isn't listed is judged once by the LLM (valid? how obscure?) and cached as an
   IllionAnswer row, so the next player who says it is matched instantly (invalid ones are cached too).

Server-authoritative: answers for a prompt are only revealed after you've answered it, and the timer
is enforced from the server-side timestamp of when the prompt was served.
"""

import difflib
import logging
import random
import re
import unicodedata
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from . import llm
from .db import IllionAnswer, IllionPick, IllionRound
from .illion_data import PROMPTS

log = logging.getLogger("larpiverse.illion")

ROUND_LEN = 7
TIME_LIMIT = 25          # seconds shown to the player
GRACE = 5                # network latency allowance on top
POINTS = {"c": 10, "u": 30, "r": 60, "d": 85, "o": 100}
TIERS = list(POINTS)     # least -> most rare
CROWD_MIN = 30           # valid picks on a prompt before crowd frequency decides tiers
FUZZY = 0.88             # difflib ratio for typo tolerance
MAX_ANSWER = 60
JUDGE_BUDGET = 6.0       # seconds for the AI judge
RECENT_AVOID = 14        # prompts from the player's last 2 rounds aren't repeated if possible


# ---------------------------------------------------------------- text matching

def norm(text: str) -> str:
    """Comparable key: lowercase, no accents/punctuation, no leading article, simple singular."""
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    t = t.replace("&", " and ")
    t = re.sub(r"['’`.]", "", t)
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    t = re.sub(r"^(the|a|an) ", "", t)
    words = t.split()
    if words and len(words[-1]) > 3 and words[-1].endswith("s") and not words[-1].endswith("ss"):
        words[-1] = words[-1][:-1]
    return " ".join(words)


def _parse(answers: str) -> list[dict]:
    out = []
    for item in answers.split(","):
        item = item.strip()
        if not item:
            continue
        names, _, tier = item.rpartition("#")
        parts = [p.strip() for p in names.split("=") if p.strip()]
        out.append({"canonical": parts[0], "keys": {norm(p) for p in parts}, "tier": tier.strip()})
    return out


# prompt_id -> {"theme", "text", "answers": [ {canonical, keys, tier} ]}
CATALOG: dict[str, dict] = {}
for _theme, _prompts in PROMPTS.items():
    for _pid, _text, _answers in _prompts:
        CATALOG[_pid] = {"theme": _theme, "text": _text, "answers": _parse(_answers)}


def prompt_ids(theme: str) -> list[str]:
    return [pid for pid, p in CATALOG.items() if p["theme"] == theme]


def _candidates(session: Session, pid: str) -> list[dict]:
    """Curated answers plus AI-judged ones stored in the DB (tier 'x' = judged invalid)."""
    cands = list(CATALOG[pid]["answers"])
    for row in session.exec(select(IllionAnswer).where(IllionAnswer.prompt_id == pid)).all():
        cands.append({"canonical": row.canonical, "keys": {row.key}, "tier": row.tier, "ai": True})
    return cands


def match(session: Session, pid: str, raw: str) -> dict | None:
    key = norm(raw)
    if not key:
        return None
    cands = _candidates(session, pid)
    for c in cands:
        if key in c["keys"]:
            return {**c, "key": norm(c["canonical"])}
    if len(key) >= 5:  # typo tolerance (never fuzzy-match onto a known-invalid answer)
        best, best_c = 0.0, None
        for c in cands:
            if c["tier"] == "x":
                continue
            for k in c["keys"]:
                r = difflib.SequenceMatcher(None, key, k).ratio()
                if r > best:
                    best, best_c = r, c
        if best_c and best >= FUZZY:
            return {**best_c, "key": norm(best_c["canonical"])}
    return None


def judge(session: Session, pid: str, raw: str) -> dict | None:
    """Ask the AI about an unlisted answer and cache the verdict. None = couldn't check."""
    raw = raw.strip()[:MAX_ANSWER]
    try:
        with llm.budget_cap(JUDGE_BUDGET):
            verdict = llm.judge_answer(CATALOG[pid]["text"], raw)
    except Exception as e:  # noqa: BLE001 - any provider failure means "couldn't check"
        log.warning("illion judge failed for %s/%r: %s", pid, raw, e)
        return None
    if verdict is None:
        return None
    tier = verdict["tier"] if verdict["valid"] else "x"
    canonical = (verdict.get("canonical") or raw).strip()[:MAX_ANSWER] or raw
    key = norm(raw)
    row = IllionAnswer(theme=CATALOG[pid]["theme"], prompt_id=pid, key=key, canonical=canonical, tier=tier)
    session.add(row)
    try:
        session.commit()
    except IntegrityError:  # someone judged the same answer at the same moment
        session.rollback()
    return {"canonical": canonical, "keys": {key}, "tier": tier, "ai": True, "key": key}


def crowd_tier(session: Session, pid: str, key: str) -> str | None:
    """Tier from how often players give this answer, once there's enough data."""
    total = session.exec(select(func.count()).select_from(IllionPick).where(
        IllionPick.prompt_id == pid, IllionPick.points > 0)).one()
    if total < CROWD_MIN:
        return None
    mine = session.exec(select(func.count()).select_from(IllionPick).where(
        IllionPick.prompt_id == pid, IllionPick.points > 0, IllionPick.answer_key == key)).one()
    share = mine / total
    if share > 0.20:
        return "c"
    if share > 0.08:
        return "u"
    if share > 0.03:
        return "r"
    if share > 0.01:
        return "d"
    return "o"


def examples(pid: str, exclude: str = "", n: int = 4) -> list[dict]:
    """A few curated answers to show after answering: one per tier, favouring the rare ones."""
    by_tier: dict[str, list] = {}
    for a in CATALOG[pid]["answers"]:
        if norm(a["canonical"]) != exclude:
            by_tier.setdefault(a["tier"], []).append(a["canonical"])
    out = []
    for t in ("c", "r", "d", "o", "u"):
        if by_tier.get(t) and len(out) < n:
            out.append({"answer": random.choice(by_tier[t]), "tier": t})
    return sorted(out, key=lambda e: TIERS.index(e["tier"]))


# ---------------------------------------------------------------- who is playing / rounds

def viewer_filter(user_id: int | None, anon_key: str | None):
    if user_id is not None:
        return IllionRound.user_id == user_id
    return (IllionRound.user_id.is_(None)) & (IllionRound.anon_key == anon_key)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)  # SQLite returns naive datetimes


def current_round(session: Session, user_id, anon_key, theme: str) -> IllionRound | None:
    return session.exec(select(IllionRound).where(viewer_filter(user_id, anon_key), IllionRound.theme == theme)
                        .order_by(IllionRound.id.desc())).first()


def new_round(session: Session, user_id, anon_key, theme: str) -> IllionRound:
    for old in session.exec(select(IllionRound).where(viewer_filter(user_id, anon_key), IllionRound.theme == theme,
                                                      IllionRound.status == "playing")).all():
        old.status = "abandoned" if old.step > 0 else "skipped"
        old.finished_at = _now()
        session.add(old)
    session.commit()
    recent: set[str] = set()
    for r in session.exec(select(IllionRound.prompts).where(viewer_filter(user_id, anon_key), IllionRound.theme == theme)
                          .order_by(IllionRound.id.desc()).limit(2)).all():
        recent.update(r.split(","))
    pool = prompt_ids(theme)
    fresh = [p for p in pool if p not in recent]
    if len(fresh) < ROUND_LEN:
        fresh += random.sample([p for p in pool if p not in fresh], ROUND_LEN - len(fresh))
    chosen = random.sample(fresh, ROUND_LEN)
    rnd = IllionRound(user_id=user_id, anon_key=None if user_id is not None else anon_key, theme=theme,
                      prompts=",".join(chosen), prompt_started_at=_now())
    session.add(rnd)
    session.commit()
    session.refresh(rnd)
    return rnd


def picks(session: Session, rnd: IllionRound) -> list[IllionPick]:
    return session.exec(select(IllionPick).where(IllionPick.round_id == rnd.id).order_by(IllionPick.step)).all()


class AnswerError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def answer(session: Session, rnd: IllionRound, step: int, raw: str) -> dict:
    """Score the answer to the current prompt and advance the round."""
    if rnd.status != "playing":
        raise AnswerError("illion_over")
    if step != rnd.step:
        raise AnswerError("illion_stale")  # double submit / an old tab
    pid = rnd.prompts.split(",")[rnd.step]
    raw = (raw or "").strip()[:MAX_ANSWER]
    elapsed = (_now() - _aware(rnd.prompt_started_at)).total_seconds()
    outcome, found = "invalid", None
    if not raw:
        outcome = "skipped"
    elif elapsed > TIME_LIMIT + GRACE:
        outcome = "timeout"
    else:
        found = match(session, pid, raw)
        if found is None:
            found = judge(session, pid, raw)
            if found is None:
                outcome = "unchecked"
        if found is not None and found["tier"] != "x":
            outcome = "ok"
    if outcome == "invalid":
        # Wrong (but in time): nothing recorded, same prompt, clock keeps running. Try again.
        return {"outcome": "invalid", "retry": True, "tier": "", "points": 0, "canonical": "", "examples": []}
    tier, points, key = "", 0, ""
    if outcome == "ok":
        key = found["key"]
        # record first, so this answer counts towards its own crowd share
        tier = found["tier"]
        points = POINTS[tier]
    pick = IllionPick(round_id=rnd.id, step=rnd.step, prompt_id=pid, raw=raw, answer_key=key,
                      tier=tier, points=points, outcome=outcome)
    session.add(pick)
    session.flush()
    if outcome == "ok":
        crowd = crowd_tier(session, pid, key)
        if crowd:
            pick.tier, pick.points = crowd, POINTS[crowd]
            session.add(pick)
    rnd.score += pick.points
    rnd.step += 1
    if rnd.step >= ROUND_LEN:
        rnd.status, rnd.finished_at = "done", _now()
    else:
        rnd.prompt_started_at = _now()
    session.add(rnd)
    session.commit()
    return {
        "outcome": outcome, "tier": pick.tier, "points": pick.points,
        "canonical": found["canonical"] if outcome == "ok" else "",
        "examples": examples(pid, exclude=key),
    }


def state(session: Session, rnd: IllionRound) -> dict:
    """What the page needs. Only the CURRENT prompt's text is sent, never its answers."""
    ids = rnd.prompts.split(",")
    history = [{"prompt": CATALOG[p.prompt_id]["text"], "answer": p.raw, "tier": p.tier, "points": p.points,
                "outcome": p.outcome} for p in picks(session, rnd)]
    out = {"id": rnd.id, "step": rnd.step, "total": ROUND_LEN, "score": rnd.score, "max": ROUND_LEN * POINTS["o"],
           "status": rnd.status, "history": history, "time_limit": TIME_LIMIT, "prompt": None, "seconds_left": 0}
    if rnd.status == "playing":
        elapsed = (_now() - _aware(rnd.prompt_started_at)).total_seconds()
        out["prompt"] = CATALOG[ids[rnd.step]]["text"]
        out["seconds_left"] = max(0, round(TIME_LIMIT - elapsed))
    return out
