"""Fill in missing world translations for existing content, e.g. after adding a new world.

    python scripts/backfill.py --theme romcom            # posts, comments, bios missing that world
    python scripts/backfill.py --theme romcom --limit 20 --sleep 10

Runs against whatever DATABASE_URL points at (local SQLite by default). To backfill the live
site, set DATABASE_URL to the Neon connection string first. It uses the normal LLM chain, so
keep --sleep high enough for the free-tier rate limit (Groq: ~8k tokens/minute).
DMs don't need this: they backfill themselves when a chat is opened.
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

from sqlmodel import Session, select  # noqa: E402

from app.db import (  # noqa: E402
    Comment,
    CommentTranslation,
    Post,
    PostTranslation,
    Profile,
    ProfileTranslation,
    engine,
)
from app.main import run_bio_translation, run_comment_translation, run_post_translation  # noqa: E402
from app.themes import THEMES  # noqa: E402


def missing(session: Session, theme: str):
    """(kind, object) pairs lacking `theme`, oldest first; posts before comments so comment
    rewrites get their post's themed text as context."""
    have_p = select(PostTranslation.post_id).where(PostTranslation.theme == theme)
    have_c = select(CommentTranslation.comment_id).where(CommentTranslation.theme == theme)
    have_b = select(ProfileTranslation.user_id).where(ProfileTranslation.theme == theme)
    posts = session.exec(select(Post).where(Post.id.not_in(have_p)).order_by(Post.id)).all()
    comments = session.exec(select(Comment).where(Comment.id.not_in(have_c)).order_by(Comment.id)).all()
    bios = session.exec(select(Profile).where(Profile.user_id.not_in(have_b), Profile.bio != "")).all()
    return [("post", p) for p in posts] + [("comment", c) for c in comments] + [("bio", b) for b in bios]


RUNNERS = {"post": run_post_translation, "comment": run_comment_translation, "bio": run_bio_translation}


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--theme", required=True, choices=list(THEMES))
    ap.add_argument("--limit", type=int, default=0, help="max items to process (0 = all)")
    ap.add_argument("--sleep", type=float, default=8.0, help="seconds between LLM calls (rate limit)")
    args = ap.parse_args(argv)

    counts = {"done": 0, "failed": 0}
    with Session(engine) as session:
        todo = missing(session, args.theme)
        if args.limit:
            todo = todo[: args.limit]
        print(f"{len(todo)} item(s) missing the '{args.theme}' world")
        for i, (kind, obj) in enumerate(todo, 1):
            RUNNERS[kind](session, obj)  # translates every world this item is missing
            ok = obj.status == "done"
            counts["done" if ok else "failed"] += 1
            ident = obj.user_id if kind == "bio" else obj.id
            print(f"[{i}/{len(todo)}] {kind} {ident}: {'ok' if ok else 'FAILED (left for retry)'}", flush=True)
            if i < len(todo) and args.sleep:
                time.sleep(args.sleep)
    print(f"finished: {counts['done']} ok, {counts['failed']} failed")
    return counts


if __name__ == "__main__":
    main()
