"""LARPiverse: FastAPI app and routes."""

import json
import logging
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile  # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse  # noqa: E402
from fastapi.exception_handlers import http_exception_handler  # noqa: E402
from starlette.exceptions import HTTPException as StarletteHTTPException  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from fastapi.templating import Jinja2Templates  # noqa: E402
from sqlalchemy import func  # noqa: E402
from sqlmodel import Session, select  # noqa: E402
from starlette.middleware.sessions import SessionMiddleware  # noqa: E402

from . import auth, avatars, badges, chain, coins, content, images, pokes, postimages, dms, friends, illion, lazy, links, llm, notify, reels, stats, wordgame  # noqa: E402
from .db import (  # noqa: E402
    DB_IS_EPHEMERAL,
    DB_KIND,
    Comment,
    CommentTranslation,
    Post,
    PostTranslation,
    User,
    PostLink,
    Wallet,
    Profile,
    ProfileTranslation,
    Vote,
    engine,
    get_session,
    init_db,
)
from .themes import DEFAULT_THEME, THEMES, fonts_url, is_valid  # noqa: E402
from .ui_strings import ui_count, ui_markup, ui_text  # noqa: E402

log = logging.getLogger("larpiverse")
BASE_DIR = Path(__file__).parent

app = FastAPI(title="LARPiverse")
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "dev-insecure-change-me"),
    same_site="lax",
    https_only=os.getenv("VERCEL") == "1",
    max_age=60 * 60 * 24 * 30,
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")
templates.env.filters["linkify"] = links.linkify  # URLs in user text -> safe external links
templates.env.globals["avatar_url"] = avatars.avatar_url  # per-request; see avatars.bind()
templates.env.globals["is_verified"] = avatars.is_verified  # shop-bought blue tick (per request)

# Cache-buster for CSS/JS links: changes on every Vercel deploy, so phones don't keep stale styles.
ASSET_VERSION = (os.getenv("VERCEL_GIT_COMMIT_SHA") or "dev")[:8]
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,32}$")
MAX_TITLE, MAX_BODY, MAX_COMMENT, MAX_BIO = 300, 5000, 2000, 300

# Create tables. If this fails (e.g. the database is unreachable), keep the app up so /healthz can
# report the reason instead of every request dying with FUNCTION_INVOCATION_FAILED.
STARTUP_ERROR: str | None = None
try:
    init_db()
except Exception as e:  # noqa: BLE001
    STARTUP_ERROR = f"{type(e).__name__}: {str(e).splitlines()[0][:300]}"
    log.exception("database initialisation failed")


# ---------------------------------------------------------------- helpers

def ui_ctx(theme: str) -> dict:
    """Themed-word helpers for templates (also used when rendering HTML fragments for JSON)."""
    return {
        "theme": theme, "themes": THEMES,
        "ui": lambda key: ui_markup(theme, key),
        "ui_text": lambda key: ui_text(theme, key),
        "ui_count": lambda n: ui_count(theme, n),
    }


def render(request: Request, name: str, session: Session, status_code: int = 200, **ctx):
    user = auth.current_user(request, session)
    theme = user.theme if user else DEFAULT_THEME
    avatars.bind(session, theme)
    avatars.bind_verified(session)
    ctx.update(ui_ctx(theme))
    coin_toast = request.session.pop("coin_toast", None) if user else None
    if user and request.session.get("daily_paid") != coins.today():
        # Daily login bonus: paid on the first page of the UTC day (the ledger ref makes it once-only)
        paid = coins.award_daily(session, user.id)
        request.session["daily_paid"] = coins.today()
        if paid:
            coin_toast = {"key": "bonus_daily", "n": paid}
    ctx.update(
        coin_toast=coin_toast,
        user=user, ephemeral_db=DB_IS_EPHEMERAL,
        unread_total=dms.unread_total(session, user.id) if user else 0,
        notify_total=notify.unread_count(session, user.id) if user else 0,
        coin_balance=coins.balance(session, user.id) if user else None,
        friends_panel=friends_panel(session, user) if user else None,
        pokes_pending=pokes.pending_count(session, user.id) if user else 0,
        # every world's daily picture allowance is spent: placeholders say so instead of "Painting…"
        paint_paused=images.configured() and not images.budget_left(session),
        # The theme picker previews every world in its own fonts, so those pages load all of them.
        fonts_url=fonts_url(THEMES if ctx.get("all_fonts") else [theme]),
        asset_v=ASSET_VERSION,
    )
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)


def friends_panel(session: Session, user: User) -> dict:
    """Data for the right-hand Friends panel (and the mobile /friends page)."""
    return {"friends": friends.friends_of(session, user.id), "requests": friends.incoming(session, user.id),
            "suggested": friends.suggestions(session, user)}


def safe_next(value: str | None, default: str = "/") -> str:
    """Only allow same-site relative paths as redirect targets (no //evil.com)."""
    return value if value and value.startswith("/") and not value.startswith("//") else default


def render_fragment(name: str, theme: str, **ctx) -> str:
    """Render a partial template to an HTML string (for JSON responses such as new chat bubbles)."""
    ctx.update(ui_ctx(theme))
    if "session" in ctx:
        s = ctx.pop("session")
        avatars.bind(s, theme)
        avatars.bind_verified(s)
    return templates.get_template(name).render(**ctx)


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    """For browsers/tools that ask for /favicon.ico directly (pages link their own world's icon)."""
    from fastapi.responses import FileResponse
    return FileResponse(Path(__file__).parent / "static" / "favicons" / f"{DEFAULT_THEME}.png", media_type="image/png")


@app.get("/healthz")
def healthz():
    """Deployment sanity check (no secrets): which DB and whether an LLM key is configured."""
    return {"db": DB_KIND, "db_ephemeral": DB_IS_EPHEMERAL, "llm_configured": bool(os.getenv("LLM_API_KEY")),
            "llm_models": llm.models(),
            "secret_key_set": bool(os.getenv("SECRET_KEY")), "reels_configured": reels.configured(),
            "startup_error": STARTUP_ERROR, "token_configured": chain.configured(),
            "images_configured": images.configured()}


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def require_user(request: Request, session: Session) -> User:
    user = auth.current_user(request, session)
    if user is None:
        raise HTTPException(status_code=401, detail="Login required")
    return user


def score_map(session: Session, target_type: str, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = session.exec(
        select(Vote.target_id, func.sum(Vote.value))
        .where(Vote.target_type == target_type, Vote.target_id.in_(ids))
        .group_by(Vote.target_id)
    ).all()
    return {tid: int(s or 0) for tid, s in rows}


def my_votes(session: Session, user: User | None, target_type: str, ids: list[int]) -> dict[int, int]:
    if user is None or not ids:
        return {}
    rows = session.exec(
        select(Vote.target_id, Vote.value).where(
            Vote.user_id == user.id, Vote.target_type == target_type, Vote.target_id.in_(ids)
        )
    ).all()
    return dict(rows)


def hot_rank(score: int, created_at: datetime) -> float:
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    age_h = (datetime.now(timezone.utc) - created_at).total_seconds() / 3600
    return (score + 1) / (age_h + 2) ** 1.5


def save_post_translations(session: Session, post: Post, data: dict[str, dict[str, str]]) -> None:
    for theme, tr in data.items():
        row = session.exec(
            select(PostTranslation).where(PostTranslation.post_id == post.id, PostTranslation.theme == theme)
        ).first() or PostTranslation(post_id=post.id, theme=theme, title="")
        row.title, row.body = tr["title"], tr["body"]
        session.add(row)


def save_comment_translations(session: Session, comment: Comment, data: dict[str, str]) -> None:
    for theme, body in data.items():
        row = session.exec(
            select(CommentTranslation).where(
                CommentTranslation.comment_id == comment.id, CommentTranslation.theme == theme
            )
        ).first() or CommentTranslation(comment_id=comment.id, theme=theme, body="")
        row.body = body
        session.add(row)


def missing_themes(existing: set[str]) -> list[str]:
    return [t for t in THEMES if t not in existing]


def run_post_translation(session: Session, post: Post) -> None:
    existing = set(session.exec(select(PostTranslation.theme).where(PostTranslation.post_id == post.id)).all())
    todo = missing_themes(existing)
    try:
        if todo:
            save_post_translations(session, post, llm.translate_post(post.original_title, post.original_body, todo))
        post.status = "done"
    except llm.TranslationError as e:
        log.warning("post %s translation failed: %s", post.id, e)
        post.status = "failed"
    session.add(post)
    session.commit()


def run_comment_translation(session: Session, comment: Comment) -> None:
    existing = set(
        session.exec(select(CommentTranslation.theme).where(CommentTranslation.comment_id == comment.id)).all()
    )
    todo = missing_themes(existing)
    try:
        if todo:
            ptr = {
                r.theme: r
                for r in session.exec(select(PostTranslation).where(PostTranslation.post_id == comment.post_id))
            }
            parent_tr = {}
            if comment.parent_id:
                parent_tr = {
                    r.theme: r.body
                    for r in session.exec(
                        select(CommentTranslation).where(CommentTranslation.comment_id == comment.parent_id)
                    )
                }
            context = {
                t: {
                    "post_title": ptr[t].title if t in ptr else "",
                    "post_body": ptr[t].body if t in ptr else "",
                    "parent": parent_tr.get(t, ""),
                }
                for t in todo
            }
            save_comment_translations(session, comment, llm.translate_comment(comment.original_body, context, todo))
        comment.status = "done"
    except llm.TranslationError as e:
        log.warning("comment %s translation failed: %s", comment.id, e)
        comment.status = "failed"
    session.add(comment)
    session.commit()


def post_view(post: Post, tr: PostTranslation | None, author: User, score: int, my_vote: int,
              url: str | None = None) -> dict:
    return {
        "url": url,
        "domain": links.domain(url) if url else None,
        "id": post.id,
        "title": tr.title if tr else post.original_title,
        "body": tr.body if tr else post.original_body,
        "translated": tr is not None,
        "original_title": post.original_title,
        "original_body": post.original_body,
        "status": post.status,
        "author": author,
        "created_at": post.created_at,
        "score": score,
        "my_vote": my_vote,
    }


# ---------------------------------------------------------------- auth routes

@app.get("/register", response_class=HTMLResponse)
def register_form(request: Request, session: Session = Depends(get_session)):
    return render(request, "register.html", session, all_fonts=True)


@app.post("/register")
def register(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    theme: str = Form(DEFAULT_THEME),
    session: Session = Depends(get_session),
):
    username = username.strip()
    error = None
    if not USERNAME_RE.match(username):
        error = "Username must be 3-32 characters: letters, numbers, underscores."
    elif len(password) < 6:
        error = "Password must be at least 6 characters."
    elif not is_valid(theme):
        error = "Pick a valid theme."
    elif session.exec(select(User).where(func.lower(User.username) == username.lower())).first():
        error = "That username is taken."
    if error:
        return render(request, "register.html", session, status_code=400, error=error, username=username,
                      all_fonts=True)

    user = User(username=username, password_hash=auth.hash_password(password), theme=theme)
    session.add(user)
    session.commit()
    session.refresh(user)
    auth.login(request, user)
    return redirect("/")


@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request, session: Session = Depends(get_session)):
    return render(request, "login.html", session)


@app.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    session: Session = Depends(get_session),
):
    user = session.exec(select(User).where(func.lower(User.username) == username.strip().lower())).first()
    if user is None or not auth.verify_password(password, user.password_hash):
        return render(request, "login.html", session, status_code=400, error="Wrong username or password.",
                      username=username)
    auth.login(request, user)
    return redirect("/")


@app.post("/logout")
def logout(request: Request):
    auth.logout(request)
    return redirect("/")


@app.get("/settings", response_class=HTMLResponse)
def settings_form(request: Request, session: Session = Depends(get_session)):
    if auth.current_user(request, session) is None:
        return redirect("/login")
    user = auth.current_user(request, session)
    profile = session.get(Profile, user.id)
    wallet = session.get(Wallet, user.id)
    return render(request, "settings.html", session, all_fonts=True, bio=profile.bio if profile else "",
                  max_bio=MAX_BIO, wallet=wallet.address if wallet else "",
                  photo_on=images.configured(), has_photo=avatars.has_photo(session, user.id),
                  photo_msg=request.query_params.get("photo"), photo_messages=PHOTO_MESSAGES)


PHOTO_MESSAGES = {
    "ok": "Photo saved! Your portrait for this world is ready. The other worlds are painted the first time someone views your profile there.",
    "pending": "Photo saved! The artists are busy right now, so your portraits will appear over the next few profile views.",
    "paused": "Photo saved! Today's painting allowance is used up, so your portraits will be painted after midnight UTC 🎨",
    "removed": "Photo removed from every world.",
    "photo_bad": "That doesn't look like a JPEG, PNG or WebP photo.",
    "photo_too_big": "That photo is too big (max 4 MB).",
    "photo_limit": f"You can change your photo {avatars.UPLOADS_PER_DAY} times a day. Try again tomorrow.",
    "photo_failed": "Couldn't save the photo just now. Please try again.",
    "photo_off": "Profile photos aren't set up on this server.",
}


@app.post("/settings/photo")
async def upload_photo(request: Request, photo: UploadFile = File(...), session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    if user is None:
        return redirect("/login")
    raw = await photo.read(images.MAX_UPLOAD + 1)
    try:
        ready = avatars.upload(session, user, raw)
    except avatars.PhotoError as e:
        return redirect(f"/settings?photo={e.code}#photo")
    if ready:
        return redirect("/settings?photo=ok#photo")
    return redirect(f"/settings?photo={'pending' if images.budget_left(session) else 'paused'}#photo")


@app.post("/settings/photo/remove")
def remove_photo(request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    avatars.remove(session, user.id)
    return redirect("/settings?photo=removed#photo")


@app.post("/settings")
def settings(request: Request, theme: str = Form(...), session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    if user is None:
        return redirect("/login")
    if is_valid(theme):
        user.theme = theme
        session.add(user)
        session.commit()
    return redirect("/")


# ---------------------------------------------------------------- profiles

def run_bio_translation(session: Session, profile: Profile) -> None:
    """Fill in any missing themed versions of a bio (synchronous: see run_post_translation)."""
    existing = set(session.exec(
        select(ProfileTranslation.theme).where(ProfileTranslation.user_id == profile.user_id)).all())
    todo = missing_themes(existing)
    try:
        if todo:
            for theme, bio in llm.translate_bio(profile.bio, todo).items():
                session.add(ProfileTranslation(user_id=profile.user_id, theme=theme, bio=bio))
        profile.status = "done"
    except llm.TranslationError as e:
        log.warning("bio for user %s translation failed: %s", profile.user_id, e)
        profile.status = "failed"
    session.add(profile)
    session.commit()


def clear_bio_translations(session: Session, user_id: int) -> None:
    for row in session.exec(select(ProfileTranslation).where(ProfileTranslation.user_id == user_id)):
        session.delete(row)


@app.post("/settings/bio")
def save_bio(request: Request, bio: str = Form(""), session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    if user is None:
        return redirect("/login")
    bio = bio.strip().replace("\r\n", "\n")
    if len(bio) > MAX_BIO:
        return render(request, "settings.html", session, status_code=400, all_fonts=True, bio=bio,
                      max_bio=MAX_BIO, bio_error=f"Max {MAX_BIO} characters.")
    profile = session.get(Profile, user.id)
    # Any edit re-translates every world from scratch, so no stale themed bios survive.
    clear_bio_translations(session, user.id)
    if not bio:
        if profile:
            session.delete(profile)
        session.commit()
        return redirect(f"/u/{user.username}")
    profile = profile or Profile(user_id=user.id)
    profile.bio, profile.status, profile.updated_at = bio, "pending", datetime.now(timezone.utc)
    session.add(profile)
    session.commit()
    run_bio_translation(session, profile)
    return redirect(f"/u/{user.username}")


def find_user(session: Session, username: str) -> User:
    owner = session.exec(select(User).where(func.lower(User.username) == username.lower())).first()
    if owner is None:
        raise HTTPException(status_code=404, detail="User not found")
    return owner


@app.get("/u/{username}", response_class=HTMLResponse)
def view_profile(username: str, request: Request, session: Session = Depends(get_session)):
    viewer = auth.current_user(request, session)
    theme = viewer.theme if viewer else DEFAULT_THEME
    owner = find_user(session, username)
    if avatars.has_photo(session, owner.id):
        avatars.heal(session, owner.id, theme)  # paint this world's portrait if it's missing
    profile = session.get(Profile, owner.id)
    bio = None
    if profile and profile.bio:
        lazy.heal_bio(session, profile, theme)
        tr = session.exec(select(ProfileTranslation).where(
            ProfileTranslation.user_id == owner.id, ProfileTranslation.theme == theme)).first()
        bio = {"text": tr.bio if tr else profile.bio, "translated": tr is not None, "original": profile.bio,
               "status": profile.status, "author": owner}

    post_ids = select(Post.id).where(Post.author_id == owner.id)
    comment_ids = select(Comment.id).where(Comment.author_id == owner.id)
    stats = {
        "posts": session.exec(select(func.count(Post.id)).where(Post.author_id == owner.id)).one(),
        "comments": session.exec(select(func.count(Comment.id)).where(Comment.author_id == owner.id)).one(),
        "rep": int(session.exec(select(func.coalesce(func.sum(Vote.value), 0)).where(
            ((Vote.target_type == "post") & Vote.target_id.in_(post_ids))
            | ((Vote.target_type == "comment") & Vote.target_id.in_(comment_ids)))).one()),
    }
    recent = session.exec(select(Post).where(Post.author_id == owner.id, Post.id.not_in(content.deleted_post_ids(session)))
                          .order_by(Post.created_at.desc()).limit(10)).all()
    return render(request, "profile.html", session, owner=owner, bio=bio, stats=stats, tab="profile",
                  owner_friends=friends.friends_of(session, owner.id),
                  relation=friends.status(session, viewer.id, owner.id) if viewer else None,
                  posts=build_post_views(session, viewer, theme, recent),
                  is_owner=viewer is not None and viewer.id == owner.id,
                  owner_badges=badges.owned(session, owner.id), badge_total=len(badges.BADGES),
                  owner_has_photo=avatars.has_photo(session, owner.id),
                  **_poke_state(session, viewer, owner))


@app.get("/u/{username}/stats", response_class=HTMLResponse)
def view_profile_stats(username: str, request: Request, world: str = "", session: Session = Depends(get_session)):
    owner = find_user(session, username)
    world = world if is_valid(world) else ""  # "" = all worlds combined
    viewer = auth.current_user(request, session)
    reel = stats.reel_stats(session, owner.id)
    is_owner = viewer is not None and viewer.id == owner.id
    wallet = session.get(Wallet, owner.id)
    return render(request, "profile_stats.html", session, owner=owner, tab="stats",
                  is_owner=is_owner,
                  treasury={"balance": coins.balance(session, owner.id), "earned": coins.total_earned(session, owner.id),
                            "recent": (recent_tx := coins.recent(session, owner.id) if is_owner else []),
                            "labels": coins.tx_labels(session, recent_tx, viewer.theme if viewer else DEFAULT_THEME),
                            "wallet": wallet.address if wallet else None,
                            "wallet_url": chain.explorer_address(wallet.address) if wallet else None,
                            "token_on": chain.configured(), "bridge_min": coins.BRIDGE_MIN,
                            "tx": request.query_params.get("tx"), "bridge_msg": request.query_params.get("bridge")},
                  reel=reel, distance=stats.format_distance(reel["metres"]),
                  world=world,
                  # a single world's tab shows that world's own game names (Piratle, Piratillion, …)
                  world_names={"words": ui_text(world, "act_words"), "illion": ui_text(world, "act_illion")} if world else None,
                  words=stats.word_stats(session, owner.id, world or None),
                  ill=stats.illion_stats(session, owner.id, world or None), all_badges=badges.BADGES)


@app.post("/settings/wallet")
def save_wallet(request: Request, address: str = Form(""), session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    if user is None:
        return redirect("/login")
    address = address.strip()
    row = session.get(Wallet, user.id)
    if not address:
        if row:
            session.delete(row)
            session.commit()
        return redirect(f"/u/{user.username}/stats")
    if not chain.is_address(address):
        return render(request, "settings.html", session, status_code=400, all_fonts=True, max_bio=MAX_BIO,
                      bio=(session.get(Profile, user.id).bio if session.get(Profile, user.id) else ""),
                      wallet=address, wallet_error=True)
    row = row or Wallet(user_id=user.id, address="")
    row.address = chain.checksum(address)
    session.add(row)
    session.commit()
    return redirect(f"/u/{user.username}/stats")


@app.post("/coins/bridge")
def bridge_coins(request: Request, amount: str = Form(""), session: Session = Depends(get_session)):
    """Mint some (the `amount` field) or all (blank) of the player's in-app coins as $LARPIV on the
    Base Sepolia TESTNET."""
    user = auth.current_user(request, session)
    if user is None:
        return redirect("/login")
    back = f"/u/{user.username}/stats"
    wallet = session.get(Wallet, user.id)
    balance = coins.balance(session, user.id)
    if not chain.configured() or wallet is None:
        return redirect(back + "?bridge=off")
    if amount.strip():
        try:
            amount = int(amount.strip())
        except ValueError:
            return redirect(back + "?bridge=low")
    else:
        amount = balance
    if amount < coins.BRIDGE_MIN:
        return redirect(back + "?bridge=low")
    if amount > balance:
        return redirect(back + "?bridge=too_much")
    now = datetime.now(timezone.utc)
    last = wallet.last_bridge_at
    if last is not None and (last if last.tzinfo else last.replace(tzinfo=timezone.utc)) > now - coins.BRIDGE_COOLDOWN:
        return redirect(back + "?bridge=wait")
    wallet.last_bridge_at = now  # claim the cooldown BEFORE minting, so a double-click can't mint twice
    session.add(wallet)
    session.commit()
    try:
        tx_hash = chain.mint(wallet.address, amount)
    except chain.ChainError as e:
        log.warning("bridge for user %s failed: %s", user.id, e)
        wallet.last_bridge_at = last
        session.add(wallet)
        session.commit()
        return redirect(back + "?bridge=error")
    session.add(coins.CoinTx(user_id=user.id, amount=-amount, reason="bridge_out", ref=f"bridge:{tx_hash}", detail=tx_hash))
    session.commit()
    return redirect(back + f"?bridge=done&tx={tx_hash}")


@app.post("/u/{username}/retry")
def retry_bio(username: str, request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    owner = find_user(session, username)
    profile = session.get(Profile, owner.id)
    if owner.id != user.id or profile is None:
        raise HTTPException(status_code=403)
    run_bio_translation(session, profile)
    return redirect(f"/u/{owner.username}")


# ---------------------------------------------------------------- posts

def build_post_views(session: Session, user: User | None, theme: str, posts: list[Post]) -> list[dict]:
    """Feed rows (themed title, author, score, my vote, comment count) for a list of posts."""
    ids = [p.id for p in posts]
    if not ids:
        return []
    scores = score_map(session, "post", ids)
    mine = my_votes(session, user, "post", ids)
    trs = {
        r.post_id: r
        for r in session.exec(
            select(PostTranslation).where(PostTranslation.post_id.in_(ids), PostTranslation.theme == theme)
        )
    }
    authors = {u.id: u for u in session.exec(select(User).where(User.id.in_({p.author_id for p in posts})))}
    comment_counts = dict(
        session.exec(
            select(Comment.post_id, func.count(Comment.id)).where(Comment.post_id.in_(ids)).group_by(Comment.post_id)
        ).all()
    )
    urls = {r.post_id: r.url for r in session.exec(select(PostLink).where(PostLink.post_id.in_(ids)))}
    gone = {i for i, st in content.states(session, "post", ids).items() if st.deleted_at}
    posts = [p for p in posts if p.id not in gone]  # deleted posts never appear in lists
    views = [post_view(p, trs.get(p.id), authors[p.author_id], scores.get(p.id, 0), mine.get(p.id, 0), urls.get(p.id))
             for p in posts]
    thumbs = postimages.thumb_map(session, [v["id"] for v in views], theme)
    for v in views:
        v["comments"] = comment_counts.get(v["id"], 0)
        v["image"] = thumbs.get(v["id"])
    return views


@app.get("/", response_class=HTMLResponse)
def index(request: Request, sort: str = "hot", session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    theme = user.theme if user else DEFAULT_THEME
    posts = session.exec(select(Post).where(Post.id.not_in(content.deleted_post_ids(session)))
                         .order_by(Post.created_at.desc()).limit(200)).all()
    views = build_post_views(session, user, theme, posts)
    if sort == "top":
        views.sort(key=lambda v: v["score"], reverse=True)
    elif sort == "hot":
        views.sort(key=lambda v: hot_rank(v["score"], v["created_at"]), reverse=True)
    return render(request, "index.html", session, posts=views[:50], sort=sort)


@app.get("/submit", response_class=HTMLResponse)
def submit_form(request: Request, session: Session = Depends(get_session)):
    if auth.current_user(request, session) is None:
        return redirect("/login")
    return render(request, "submit.html", session, images_on=images.configured())


POST_PAGE_SECONDS = 12.0  # text heal + image repaint on one post view stay inside the host time limit
IMAGE_ERRORS = {
    "img_bad": "That image doesn't look like a JPEG, PNG or WebP picture.",
    "img_too_big": "That image is too big (max 4 MB).",
    "img_limit": f"You can post {postimages.PER_USER_PER_DAY} images a day. Post without one, or try tomorrow.",
    "img_off": "Image posts aren't set up on this server.",
    "img_failed": "Couldn't store the image just now. Please try again.",
}


@app.post("/submit")
async def submit(
    request: Request,
    title: str = Form(...),
    body: str = Form(""),
    link: str = Form(""),
    image: UploadFile | None = File(None),
    session: Session = Depends(get_session),
):
    user = auth.current_user(request, session)
    if user is None:
        return redirect("/login")
    title, body, link = title.strip(), body.strip(), link.strip()
    clean_image = None
    raw_image = await image.read(images.MAX_UPLOAD + 1) if image is not None and image.filename else b""
    url = links.normalize_url(link) if link else None
    error = None
    if not title or len(title) > MAX_TITLE or len(body) > MAX_BODY:
        error = f"Title required (max {MAX_TITLE} chars); body max {MAX_BODY} chars."
    elif link and not url:
        error = "That link doesn't look like a web address (it must be an http:// or https:// link)."
    if not error and raw_image:
        try:  # validate BEFORE creating the post, so a bad image never leaves a half-made post
            clean_image = postimages.check_upload(session, user.id, raw_image)
        except postimages.ImageUploadError as e:
            error = IMAGE_ERRORS[e.code]
    if error:
        return render(request, "submit.html", session, status_code=400, error=error, title=title, body=body, link=link,
                      images_on=images.configured())
    post = Post(author_id=user.id, original_title=title, original_body=body)
    session.add(post)
    session.commit()
    session.refresh(post)
    if url:
        session.add(PostLink(post_id=post.id, url=url))
        session.commit()
    # Synchronous on purpose: serverless (Vercel) may freeze after the response is sent.
    run_post_translation(session, post)
    if clean_image is not None:
        try:
            postimages.attach(session, post, clean_image, user.theme)
        except postimages.ImageUploadError:  # the post is up; only its image couldn't be stored
            log.warning("post %s saved without its image", post.id)
    paid = coins.award_first_post(session, user.id)
    if paid:
        request.session["coin_toast"] = {"key": "bonus_post", "n": paid}
    return redirect(f"/p/{post.id}")


@app.get("/p/{post_id}", response_class=HTMLResponse)
def view_post(post_id: int, request: Request, sort: str = "top", session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    theme = user.theme if user else DEFAULT_THEME
    post = session.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    # Fill in this viewer's world if the post/comments predate it (cheap no-op when complete).
    t0 = time.monotonic()
    lazy.heal_post_page(session, post, theme)
    image_time = POST_PAGE_SECONDS - (time.monotonic() - t0)  # what's left for repainting the image
    tr = session.exec(
        select(PostTranslation).where(PostTranslation.post_id == post.id, PostTranslation.theme == theme)
    ).first()
    plink = session.get(PostLink, post.id)
    pv = post_view(post, tr, session.get(User, post.author_id),
                   score_map(session, "post", [post.id]).get(post.id, 0),
                   my_votes(session, user, "post", [post.id]).get(post.id, 0),
                   plink.url if plink else None)
    if image_time >= 3:
        postimages.heal(session, post, theme, timeout=min(7.0, image_time))  # this world's image, if missing
    pv["image"] = postimages.view(session, post.id, theme)
    pst = content.state(session, "post", post.id)
    pv["edited"] = bool(pst and pst.edited_at)
    pv["deleted"] = bool(pst and pst.deleted_at)
    pv["can_modify"] = content.can_modify(session, user, post, "post")
    if pv["deleted"]:
        pv.update(body="", url=None, domain=None)

    comments = session.exec(select(Comment).where(Comment.post_id == post.id).order_by(Comment.created_at)).all()
    cids = [c.id for c in comments]
    ctrs = {
        r.comment_id: r
        for r in session.exec(
            select(CommentTranslation).where(CommentTranslation.comment_id.in_(cids), CommentTranslation.theme == theme)
        )
    } if cids else {}
    cscores = score_map(session, "comment", cids)
    cmine = my_votes(session, user, "comment", cids)
    cst = content.states(session, "comment", cids)
    locked = content.is_locked
    authors = {u.id: u for u in session.exec(select(User).where(User.id.in_({c.author_id for c in comments})))} if comments else {}

    nodes = {}
    for c in comments:
        t = ctrs.get(c.id)
        nodes[c.id] = {
            "id": c.id,
            "body": t.body if t else c.original_body,
            "translated": t is not None,
            "original_body": c.original_body,
            "status": c.status,
            "author": authors[c.author_id],
            "created_at": c.created_at,
            "score": cscores.get(c.id, 0),
            "my_vote": cmine.get(c.id, 0),
            "children": [],
            "edited": bool(c.id in cst and cst[c.id].edited_at),
            "deleted": bool(c.id in cst and cst[c.id].deleted_at),
            "can_modify": bool(user and c.author_id == user.id and not locked(c)
                               and not (c.id in cst and cst[c.id].deleted_at)),
        }
    roots = []
    for c in comments:
        if c.parent_id and c.parent_id in nodes:
            nodes[c.parent_id]["children"].append(nodes[c.id])
        else:
            roots.append(nodes[c.id])
    def prune(items):  # a deleted comment with no (surviving) replies disappears entirely
        kept = []
        for n in items:
            n["children"] = prune(n["children"])
            if not (n["deleted"] and not n["children"]):
                kept.append(n)
        return kept
    roots = prune(roots)
    sort = sort if sort in ("top", "new") else "top"

    def order(items):  # Reddit-style: top = most votes (older first on ties), new = newest first; replies too
        if sort == "new":
            items.sort(key=lambda n: n["created_at"], reverse=True)
        else:
            items.sort(key=lambda n: (-n["score"], n["created_at"]))
        for n in items:
            order(n["children"])
    order(roots)
    return render(request, "post.html", session, post=pv, comments=roots, comment_sort=sort)


@app.post("/p/{post_id}/comment")
def add_comment(
    post_id: int,
    request: Request,
    body: str = Form(...),
    parent_id: int | None = Form(None),
    session: Session = Depends(get_session),
):
    user = auth.current_user(request, session)
    if user is None:
        return redirect("/login")
    post = session.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404)
    body = body.strip()
    if not body or len(body) > MAX_COMMENT:
        return redirect(f"/p/{post_id}")
    if parent_id is not None:
        parent = session.get(Comment, parent_id)
        if parent is None or parent.post_id != post_id:
            parent_id = None
    comment = Comment(post_id=post_id, author_id=user.id, parent_id=parent_id, original_body=body)
    session.add(comment)
    session.commit()
    session.refresh(comment)
    run_comment_translation(session, comment)
    notify.on_comment(session, comment, post)
    return redirect(f"/p/{post_id}#c{comment.id}")


# ---------------------------------------------------------------- edit / delete (app/content.py)

def _own(session: Session, request: Request, model, item_id: int, kind: str):
    user = require_user(request, session)
    item = session.get(model, item_id)
    if item is None:
        raise HTTPException(status_code=404)
    if not content.can_modify(session, user, item, kind):
        raise HTTPException(status_code=403)
    return user, item


@app.get("/p/{post_id}/edit", response_class=HTMLResponse)
def edit_post_form(post_id: int, request: Request, session: Session = Depends(get_session)):
    user, post = _own(session, request, Post, post_id, "post")
    return render(request, "edit.html", session, kind="post", item=post, action=f"/p/{post_id}/edit",
                  back=f"/p/{post_id}", maxlen=MAX_BODY)


@app.post("/p/{post_id}/edit")
def edit_post(post_id: int, request: Request, body: str = Form(""), session: Session = Depends(get_session)):
    user, post = _own(session, request, Post, post_id, "post")
    body = body.strip()
    if len(body) > MAX_BODY:
        return render(request, "edit.html", session, status_code=400, kind="post", item=post, body=body,
                      action=f"/p/{post_id}/edit", back=f"/p/{post_id}", maxlen=MAX_BODY,
                      error=f"Max {MAX_BODY} characters.")
    if body != post.original_body:
        content.edit(session, post, "post", body)
        run_post_translation(session, post)
    return redirect(f"/p/{post_id}")


@app.get("/c/{comment_id}/edit", response_class=HTMLResponse)
def edit_comment_form(comment_id: int, request: Request, session: Session = Depends(get_session)):
    user, c = _own(session, request, Comment, comment_id, "comment")
    return render(request, "edit.html", session, kind="comment", item=c, action=f"/c/{comment_id}/edit",
                  back=f"/p/{c.post_id}#c{c.id}", maxlen=MAX_COMMENT)


@app.post("/c/{comment_id}/edit")
def edit_comment(comment_id: int, request: Request, body: str = Form(""), session: Session = Depends(get_session)):
    user, c = _own(session, request, Comment, comment_id, "comment")
    body = body.strip()
    if not body or len(body) > MAX_COMMENT:
        return render(request, "edit.html", session, status_code=400, kind="comment", item=c, body=body,
                      action=f"/c/{comment_id}/edit", back=f"/p/{c.post_id}#c{c.id}", maxlen=MAX_COMMENT,
                      error=f"A comment needs 1–{MAX_COMMENT} characters.")
    if body != c.original_body:
        content.edit(session, c, "comment", body)
        run_comment_translation(session, c)
    return redirect(f"/p/{c.post_id}#c{c.id}")


@app.get("/p/{post_id}/delete", response_class=HTMLResponse)
def delete_post_confirm(post_id: int, request: Request, session: Session = Depends(get_session)):
    _own(session, request, Post, post_id, "post")
    return render(request, "confirm_delete.html", session, kind="post", action=f"/p/{post_id}/delete", back=f"/p/{post_id}")


@app.post("/p/{post_id}/delete")
def delete_post(post_id: int, request: Request, session: Session = Depends(get_session)):
    user, post = _own(session, request, Post, post_id, "post")
    content.delete(session, post, "post")
    postimages.remove(session, post.id)
    return redirect(f"/u/{user.username}")


@app.post("/p/{post_id}/image/report")
def report_post_image(post_id: int, request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    post = session.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404)
    if post.author_id != user.id:
        postimages.report(session, post_id, user.id)
    return redirect(f"/p/{post_id}")


@app.get("/p/{post_id}/image/original")
def post_image_original(post_id: int, request: Request, session: Session = Depends(get_session)):
    """The uploaded original: ONLY for the post's author (everyone else sees world repaints)."""
    from fastapi.responses import Response
    user = require_user(request, session)
    post = session.get(Post, post_id)
    if post is None or post.author_id != user.id:
        raise HTTPException(status_code=403)
    try:
        data = postimages.original(session, post_id)
    except images.ImageError:
        data = None
    if data is None:
        raise HTTPException(status_code=404)
    return Response(data, media_type="image/webp", headers={"Cache-Control": "private, max-age=3600"})


@app.get("/c/{comment_id}/delete", response_class=HTMLResponse)
def delete_comment_confirm(comment_id: int, request: Request, session: Session = Depends(get_session)):
    _, c = _own(session, request, Comment, comment_id, "comment")
    return render(request, "confirm_delete.html", session, kind="comment", action=f"/c/{comment_id}/delete",
                  back=f"/p/{c.post_id}#c{c.id}")


@app.post("/c/{comment_id}/delete")
def delete_comment(comment_id: int, request: Request, session: Session = Depends(get_session)):
    _, c = _own(session, request, Comment, comment_id, "comment")
    content.delete(session, c, "comment")
    return redirect(f"/p/{c.post_id}")


# ---------------------------------------------------------------- notifications + search

@app.get("/notifications", response_class=HTMLResponse)
def notifications_page(request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    rows = notify.recent(session, user.id)
    pids = list({n.post_id for n in rows})
    cids = list({n.comment_id for n in rows})
    users = {u.id: u for u in session.exec(select(User).where(User.id.in_({n.actor_id for n in rows})))} if rows else {}
    ptr = {r.post_id: r.title for r in session.exec(select(PostTranslation).where(
        PostTranslation.post_id.in_(pids), PostTranslation.theme == user.theme))} if pids else {}
    ctr = {r.comment_id: r.body for r in session.exec(select(CommentTranslation).where(
        CommentTranslation.comment_id.in_(cids), CommentTranslation.theme == user.theme))} if cids else {}
    posts = {p.id: p for p in session.exec(select(Post).where(Post.id.in_(pids)))} if pids else {}
    comments = {c.id: c for c in session.exec(select(Comment).where(Comment.id.in_(cids)))} if cids else {}
    gone = {i for i, st in content.states(session, "comment", cids).items() if st.deleted_at}
    items = []
    for n in rows:
        c, p = comments.get(n.comment_id), posts.get(n.post_id)
        if c is None or p is None:
            continue
        snippet = "[deleted]" if n.comment_id in gone else ctr.get(c.id, c.original_body)
        items.append({"kind": n.kind, "at": n.created_at, "actor": users.get(n.actor_id),
                      "post_title": ptr.get(p.id, p.original_title),
                      "snippet": snippet[:140] + ("…" if len(snippet) > 140 else ""),
                      "url": f"/p/{p.id}#c{c.id}", "unread": n.read_at is None})
    social = notify.recent_social(session, user.id)
    sactors = {u.id: u for u in session.exec(select(User).where(User.id.in_({s.actor_id for s in social})))} if social else {}
    for s in social:
        actor = sactors.get(s.actor_id)
        if actor is None:
            continue
        url = {"friend_request": "/friends", "poke": "/pokes"}.get(s.kind, f"/u/{actor.username}")
        items.append({"kind": s.kind, "at": s.created_at, "actor": actor, "url": url, "unread": s.read_at is None})
    aware = lambda d: d if d.tzinfo else d.replace(tzinfo=timezone.utc)  # noqa: E731 (SQLite: naive)
    items.sort(key=lambda i: aware(i["at"]), reverse=True)
    items = items[:60]
    resp = render(request, "notifications.html", session, items=items)
    notify.mark_all_read(session, user.id)  # after rendering, so this visit still highlights what's new
    return resp


SEARCH_MAX = 30


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@app.get("/search", response_class=HTMLResponse)
def search(request: Request, q: str = "", session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    theme = user.theme if user else DEFAULT_THEME
    q = q.strip()[:100]
    views = []
    if len(q) >= 2:
        pat = _like(q)
        in_world = select(PostTranslation.post_id).where(
            PostTranslation.theme == theme,
            PostTranslation.title.ilike(pat, escape="\\") | PostTranslation.body.ilike(pat, escape="\\"))
        posts = session.exec(select(Post).where(
            Post.original_title.ilike(pat, escape="\\") | Post.original_body.ilike(pat, escape="\\") | Post.id.in_(in_world),
            Post.id.not_in(content.deleted_post_ids(session)),
        ).order_by(Post.created_at.desc()).limit(SEARCH_MAX)).all()
        views = build_post_views(session, user, theme, posts)
    return render(request, "search.html", session, q=q, posts=views, searched=len(q) >= 2)


@app.post("/p/{post_id}/retry")
def retry_post(post_id: int, request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    post = session.get(Post, post_id)
    if post is None or post.author_id != user.id:
        raise HTTPException(status_code=403)
    run_post_translation(session, post)
    return redirect(f"/p/{post_id}")


@app.post("/c/{comment_id}/retry")
def retry_comment(comment_id: int, request: Request, session: Session = Depends(get_session)):
    user = require_user(request, session)
    comment = session.get(Comment, comment_id)
    if comment is None or comment.author_id != user.id:
        raise HTTPException(status_code=403)
    run_comment_translation(session, comment)
    return redirect(f"/p/{comment.post_id}#c{comment.id}")


# ---------------------------------------------------------------- votes

@app.post("/vote")
async def vote(request: Request, session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    if user is None:
        return JSONResponse({"error": "login required"}, status_code=401)
    data = await request.json()
    target_type, target_id, value = data.get("type"), data.get("id"), data.get("value")
    if target_type not in ("post", "comment") or not isinstance(target_id, int) or value not in (1, -1):
        return JSONResponse({"error": "bad request"}, status_code=400)
    model = Post if target_type == "post" else Comment
    if session.get(model, target_id) is None:
        return JSONResponse({"error": "not found"}, status_code=404)

    existing = session.exec(
        select(Vote).where(Vote.user_id == user.id, Vote.target_type == target_type, Vote.target_id == target_id)
    ).first()
    if existing and existing.value == value:
        session.delete(existing)  # clicking the same arrow again clears the vote
        my_vote = 0
    elif existing:
        existing.value = value
        session.add(existing)
        my_vote = value
    else:
        session.add(Vote(user_id=user.id, target_type=target_type, target_id=target_id, value=value))
        my_vote = value
    session.commit()
    return {"score": score_map(session, target_type, [target_id]).get(target_id, 0), "my_vote": my_vote}


# ---------------------------------------------------------------- direct messages
# Fixed paths (/messages/unread, /messages/with/…, /messages/m/…) are declared before /messages/{conv_id}.

def wants_json(request: Request) -> bool:
    return request.headers.get("x-requested-with") == "fetch"


def get_conversation_for(session: Session, conv_id: int, me: User):
    conv = session.get(dms.Conversation, conv_id)
    if conv is None or not dms.is_member(conv, me.id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


def bubbles_html(views: list[dict], me: User, prev_day=None) -> str:
    return render_fragment("_bubbles.html", me.theme, msgs=views, user=me, prev_day=prev_day,
                           today=datetime.now(timezone.utc).date())


@app.get("/messages/unread")
def messages_unread(request: Request, session: Session = Depends(get_session)):
    me = auth.current_user(request, session)
    if me is None:
        return JSONResponse({"count": 0}, status_code=401)
    return {"count": dms.unread_total(session, me.id), "notifications": notify.unread_count(session, me.id)}


@app.get("/messages", response_class=HTMLResponse)
def messages_inbox(request: Request, session: Session = Depends(get_session)):
    me = auth.current_user(request, session)
    if me is None:
        return redirect("/login")
    return render(request, "messages_inbox.html", session, rows=dms.inbox_rows(session, me, me.theme),
                  today=datetime.now(timezone.utc).date())


@app.get("/messages/with/{username}", response_class=HTMLResponse)
def messages_with(username: str, request: Request, session: Session = Depends(get_session)):
    me = auth.current_user(request, session)
    if me is None:
        return redirect("/login")
    other = find_user(session, username)
    if other.id == me.id:
        return redirect(f"/u/{me.username}")
    conv = dms.find_conversation(session, me.id, other.id)
    if conv is not None:
        return redirect(f"/messages/{conv.id}")
    # No conversation row until the first message is sent.
    return render(request, "messages_thread.html", session, other=other, conv=None, msgs=[], seen=False,
                  has_older=False, max_message=dms.MAX_MESSAGE, today=datetime.now(timezone.utc).date())


def _send_message(request: Request, session: Session, me: User, conv, body: str, last_day: str = ""):
    body = body.strip()
    if not body or len(body) > dms.MAX_MESSAGE:
        if wants_json(request):
            return JSONResponse({"error": f"Messages must be 1-{dms.MAX_MESSAGE} characters."}, status_code=400)
        return redirect(f"/messages/{conv.id}")
    try:
        msg = dms.send(session, conv, me, body)
    except dms.RateLimited:
        if wants_json(request):
            return JSONResponse({"error": ui_text(me.theme, "slow_down")}, status_code=429)
        raise HTTPException(status_code=429, detail="Slow down")
    if wants_json(request):
        views = dms.bubble_views(session, [msg], me, me.theme)
        try:
            prev_day = datetime.fromisoformat(last_day).date() if last_day else None
        except ValueError:
            prev_day = None
        return {"id": msg.id, "html": bubbles_html(views, me, prev_day=prev_day), "day": str(views[0]["day"]),
                "url": f"/messages/{conv.id}"}
    return redirect(f"/messages/{conv.id}#m{msg.id}")


@app.post("/messages/with/{username}")
def messages_with_send(username: str, request: Request, body: str = Form(""), session: Session = Depends(get_session)):
    me = auth.current_user(request, session)
    if me is None:
        return redirect("/login")
    other = find_user(session, username)
    if other.id == me.id:
        raise HTTPException(status_code=400, detail="You can't message yourself")
    conv = dms.get_or_create_conversation(session, me.id, other.id)
    return _send_message(request, session, me, conv, body)


@app.post("/messages/m/{msg_id}/retry")
def messages_retry(msg_id: int, request: Request, session: Session = Depends(get_session)):
    me = require_user(request, session)
    msg = session.get(dms.Message, msg_id)
    if msg is None or msg.sender_id != me.id:
        raise HTTPException(status_code=403)
    conv = session.get(dms.Conversation, msg.conversation_id)
    dms.translate_message(session, msg, dms.participants_themes(session, conv))
    return redirect(f"/messages/{conv.id}#m{msg.id}")


@app.get("/messages/{conv_id}", response_class=HTMLResponse)
def messages_thread(conv_id: int, request: Request, before: int | None = None, session: Session = Depends(get_session)):
    me = auth.current_user(request, session)
    if me is None:
        return redirect("/login")
    conv = get_conversation_for(session, conv_id, me)
    msgs = dms.fetch_messages(session, conv.id, before=before)
    dms.backfill(session, msgs, me.theme)  # only does work if I've switched world since
    dms.mark_read(session, conv, me.id)
    views = dms.bubble_views(session, msgs, me, me.theme)
    has_older = bool(msgs) and session.exec(select(func.count(dms.Message.id)).where(
        dms.Message.conversation_id == conv.id, dms.Message.id < msgs[0].id)).one() > 0
    if before is not None and wants_json(request):  # "load older" via fetch
        return JSONResponse({"html": bubbles_html(views, me), "has_older": has_older,
                             "first_id": msgs[0].id if msgs else None})
    other = session.get(User, dms.other_id(conv, me.id))
    return render(request, "messages_thread.html", session, other=other, conv=conv, msgs=views,
                  seen=dms.seen_by_other(session, conv, me.id), has_older=has_older, max_message=dms.MAX_MESSAGE,
                  today=datetime.now(timezone.utc).date())


@app.post("/messages/{conv_id}")
def messages_send(conv_id: int, request: Request, body: str = Form(""), last_day: str = Form(""),
                  session: Session = Depends(get_session)):
    me = auth.current_user(request, session)
    if me is None:
        return redirect("/login")
    conv = get_conversation_for(session, conv_id, me)
    return _send_message(request, session, me, conv, body, last_day)


@app.get("/messages/{conv_id}/poll")
def messages_poll(conv_id: int, request: Request, after: int = 0, last_day: str | None = None,
                  session: Session = Depends(get_session)):
    me = auth.current_user(request, session)
    if me is None:
        return JSONResponse({"error": "login required"}, status_code=401)
    conv = get_conversation_for(session, conv_id, me)
    msgs = dms.fetch_messages(session, conv.id, after=after)
    if msgs:
        dms.backfill(session, msgs, me.theme)
        dms.mark_read(session, conv, me.id)
    views = dms.bubble_views(session, msgs, me, me.theme)
    prev_day = None
    if last_day:
        try:
            prev_day = datetime.fromisoformat(last_day).date()
        except ValueError:
            prev_day = None
    return {
        "html": bubbles_html(views, me, prev_day=prev_day) if views else "",
        "last_id": msgs[-1].id if msgs else after,
        "last_day": str(views[-1]["day"]) if views else last_day,
        "seen": dms.seen_by_other(session, conv, me.id),
        "unread_total": dms.unread_total(session, me.id),
    }


# ---------------------------------------------------------------- reels (YouTube Shorts per world)

@app.get("/reels", response_class=HTMLResponse)
def reels_page(request: Request, session: Session = Depends(get_session)):
    # The page itself never waits on YouTube: reels.js fetches the first batch straight away.
    return render(request, "reels.html", session, configured=reels.configured())


@app.get("/reels/more")
def reels_more(request: Request, seen: str = "", session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    theme = user.theme if user else DEFAULT_THEME
    if not reels.configured():
        return {"html": "", "count": 0, "configured": False}
    seen_ids = set([s for s in seen.split(",") if s][-400:])
    videos = reels.next_batch(session, theme, seen_ids)
    reels.ensure_captions(session, videos, theme)
    return {"html": render_fragment("_reel_slides.html", theme, videos=videos, user=user),
            "count": len(videos), "configured": True}


@app.post("/reels/stats")
async def reels_stats(request: Request, session: Session = Depends(get_session)):
    """reels.js reports {watched, px} in small batches (also via sendBeacon when leaving the page)."""
    user = auth.current_user(request, session)
    if user is None:
        return JSONResponse({"ok": False}, status_code=401)
    try:
        data = json.loads((await request.body()) or b"{}")
        watched, px = int(data.get("watched", 0)), int(data.get("px", 0))
    except (ValueError, TypeError, AttributeError):
        return JSONResponse({"ok": False}, status_code=400)
    row = stats.record_reels(session, user.id, watched, px)
    earned = coins.award_reels(session, user.id, max(0, min(px, stats.MAX_PX_PER_REPORT)))
    return {"ok": True, "watched": row.reels_watched, "coins_earned": earned}


@app.post("/reels/{reel_id}/report")
def reels_report(reel_id: int, request: Request, session: Session = Depends(get_session)):
    require_user(request, session)
    if not reels.hide(session, reel_id):
        raise HTTPException(status_code=404)
    return {"ok": True}


# ---------------------------------------------------------------- word game

def _word_player(request: Request, session: Session):
    """(user, user_id, anon_key, theme) for whoever is playing. Logged-out players get an
    anonymous key in their signed session cookie."""
    user = auth.current_user(request, session)
    if user is not None:
        return user, user.id, None, user.theme
    return None, None, wordgame.anon_key_for(request.session), DEFAULT_THEME


@app.get("/words", response_class=HTMLResponse)
def words_page(request: Request, session: Session = Depends(get_session)):
    user, uid, anon, theme = _word_player(request, session)
    game = wordgame.current_game(session, uid, anon, theme) or wordgame.new_game(session, uid, anon, theme)
    return render(request, "words.html", session, board=wordgame.board(game))


@app.post("/words/guess")
async def words_guess(request: Request, session: Session = Depends(get_session)):
    user, uid, anon, theme = _word_player(request, session)
    try:
        data = await request.json()
    except ValueError:
        data = {}
    game = wordgame.current_game(session, uid, anon, theme)  # always YOUR current round in YOUR world
    if game is None:
        return JSONResponse({"ok": False, "error": ui_text(theme, "words_over")}, status_code=409)
    try:
        result = wordgame.play(session, game, str(data.get("guess", "")))
    except wordgame.GuessError as e:
        return JSONResponse({"ok": False, "code": e.code, "error": ui_text(theme, e.code)}, status_code=400)
    b = wordgame.board(game)
    out = {"ok": True, "result": result, "status": b["status"], "answer": b["answer"], "keys": b["keys"]}
    if b["status"] != "playing" and user is not None:
        ws = stats.word_stats(session, user.id)
        out.update(streak=ws["current_streak"], best_streak=ws["best_streak"])
        earned, capped = coins.award_word_win(session, game)
        out.update(coins_earned=earned, coins_capped=capped, balance=coins.balance(session, user.id))
    return out


@app.post("/words/new")
def words_new(request: Request, session: Session = Depends(get_session)):
    user, uid, anon, theme = _word_player(request, session)
    game = wordgame.new_game(session, uid, anon, theme)
    if wants_json(request):
        return wordgame.board(game)
    return redirect("/words")


# ---------------------------------------------------------------- -illion rarity game

@app.get("/illion", response_class=HTMLResponse)
def illion_page(request: Request, session: Session = Depends(get_session)):
    user, uid, anon, theme = _word_player(request, session)
    rnd = illion.current_round(session, uid, anon, theme) or illion.new_round(session, uid, anon, theme)
    return render(request, "illion.html", session, game=illion.state(session, rnd))


@app.post("/illion/answer")
async def illion_answer(request: Request, session: Session = Depends(get_session)):
    user, uid, anon, theme = _word_player(request, session)
    try:
        data = await request.json()
    except ValueError:
        data = {}
    rnd = illion.current_round(session, uid, anon, theme)
    if rnd is None:
        return JSONResponse({"ok": False, "error": ui_text(theme, "illion_over")}, status_code=409)
    try:
        step = int(data.get("step", -1))
    except (TypeError, ValueError):
        step = -1
    try:
        res = illion.answer(session, rnd, step, str(data.get("answer", "") or ""))
    except illion.AnswerError as e:
        return JSONResponse({"ok": False, "code": e.code, "error": ui_text(theme, e.code)}, status_code=409)
    out = {"ok": True, **res, "state": illion.state(session, rnd)}
    if rnd.status == "done" and user is not None:
        earned, capped = coins.award_illion(session, rnd)
        out.update(coins_earned=earned, coins_capped=capped, balance=coins.balance(session, user.id))
    return JSONResponse(out)


@app.post("/illion/new")
def illion_new(request: Request, session: Session = Depends(get_session)):
    user, uid, anon, theme = _word_player(request, session)
    rnd = illion.new_round(session, uid, anon, theme)
    if wants_json(request):
        return JSONResponse(illion.state(session, rnd))
    return redirect("/illion")


# ---------------------------------------------------------------- shop + badges

@app.get("/shop", response_class=HTMLResponse)
def shop_page(request: Request, session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    theme = user.theme if user else DEFAULT_THEME
    mine = badges.owned_ids(session, user.id) if user else set()
    msg = request.query_params.get("msg")
    others = [{"theme": t, "items": badges.for_theme(t)} for t in THEMES if t != theme]
    return render(request, "shop.html", session, items=badges.for_theme(theme), mine=mine, others=others,
                  total=len(badges.BADGES),
                  msg=msg if msg in ("shop_bought", "shop_cant_afford", "shop_owned", "shop_not_here") else None,
                  bought=badges.lookup(request.query_params.get("b", "")), verified=badges.VERIFIED,
                  collected=len(mine - {badges.VERIFIED_ID}))


@app.post("/shop/buy/{badge_id}")
def shop_buy(badge_id: str, request: Request, session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    if user is None:
        return redirect("/register")
    try:
        badges.buy(session, user, badge_id)
    except badges.BuyError as e:
        return redirect(f"/shop?msg={e.code}")
    return redirect(f"/shop?msg=shop_bought&b={badge_id}")


# ---------------------------------------------------------------- account search (friends panel)

@app.get("/users/search")
def users_search(request: Request, q: str = "", next: str = "/", session: Session = Depends(get_session)):
    """Top-k accounts matching q. fetch callers get {"html": ...}; plain browsers get /friends?q=."""
    me = auth.current_user(request, session)
    if me is None:
        return JSONResponse({"html": ""}, status_code=401) if wants_json(request) else redirect("/login")
    if not wants_json(request):
        return redirect(f"/friends?q={q[:32]}")
    found = friends.search_users(session, me.id, q)
    rows = [{"user": u, "relation": friends.status(session, me.id, u.id)} for u in found]
    html = render_fragment("_user_results.html", me.theme, session=session, results=rows, q=q.strip(), here=safe_next(next),
                           themes=THEMES, request=request)
    return JSONResponse({"html": html, "count": len(rows)})


# ---------------------------------------------------------------- pokes

def _poke_state(session: Session, viewer, owner) -> dict:
    if viewer is None or viewer.id == owner.id:
        return {"poke_state": None, "poke_back": False}
    r = pokes.row(session, viewer.id, owner.id)
    return {"poke_state": "can" if pokes.can_poke(r, viewer.id) else "wait",
            "poke_back": r is not None and r.last_poker_id == owner.id}


POKE_MESSAGES = {"wait": "You poked them last. Wait for them to poke you back!",
                 "not_friends": "You can only poke friends.", "self": "You can't poke yourself."}


@app.get("/pokes", response_class=HTMLResponse)
def pokes_page(request: Request, session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    if user is None:
        return redirect("/login")
    msg = request.query_params.get("msg")
    return render(request, "pokes.html", session, data=pokes.overview(session, user.id),
                  poked=request.query_params.get("poked"), msg=POKE_MESSAGES.get(msg))


@app.post("/pokes/{username}")
def poke_user(username: str, request: Request, next: str = Form("/pokes"), session: Session = Depends(get_session)):
    user = require_user(request, session)
    other = find_user(session, username)
    back = safe_next(next, "/pokes")
    sep = "&" if "?" in back else "?"
    try:
        pokes.poke(session, user.id, other.id)
    except pokes.PokeError as e:
        return redirect(f"{back}{sep}msg={e.code}")
    return redirect(f"{back}{sep}poked={other.username}")


# ---------------------------------------------------------------- friends

@app.get("/friends", response_class=HTMLResponse)
def friends_page(request: Request, q: str = "", session: Session = Depends(get_session)):
    me = auth.current_user(request, session)
    if me is None:
        return redirect("/login")
    q = q.strip()[:32]
    results = [{"user": u, "relation": friends.status(session, me.id, u.id)} for u in friends.search_users(session, me.id, q)]
    return render(request, "friends.html", session, user_search_q=q, results=results, q=q)


def _friend_action(request: Request, session: Session, username: str, action, nxt: str):
    me = auth.current_user(request, session)
    if me is None:
        return redirect("/login")
    other = find_user(session, username)
    action(session, me.id, other.id)
    return redirect(safe_next(nxt, f"/u/{other.username}"))


@app.post("/friends/request/{username}")
def friend_request(username: str, request: Request, next: str = Form(""), session: Session = Depends(get_session)):
    return _friend_action(request, session, username, friends.send, next)


@app.post("/friends/accept/{username}")
def friend_accept(username: str, request: Request, next: str = Form(""), session: Session = Depends(get_session)):
    return _friend_action(request, session, username, friends.accept, next)


@app.post("/friends/decline/{username}")
def friend_decline(username: str, request: Request, next: str = Form(""), session: Session = Depends(get_session)):
    """Decline an incoming request or cancel your own pending one."""
    def only_pending(s, me, other):
        if friends.status(s, me, other) in ("incoming", "outgoing"):
            friends.drop(s, me, other)
    return _friend_action(request, session, username, only_pending, next)


@app.get("/friends/remove/{username}", response_class=HTMLResponse)
def friend_remove_confirm(username: str, request: Request, next: str = "", session: Session = Depends(get_session)):
    me = auth.current_user(request, session)
    if me is None:
        return redirect("/login")
    other = find_user(session, username)
    if friends.status(session, me.id, other.id) != "friends":
        return redirect(f"/u/{other.username}")
    return render(request, "friend_remove.html", session, other=other, next=safe_next(next, f"/u/{other.username}"))


@app.post("/friends/remove/{username}")
def friend_remove(username: str, request: Request, next: str = Form(""), session: Session = Depends(get_session)):
    def only_friends(s, me, other):
        if friends.status(s, me, other) == "friends":
            friends.drop(s, me, other)
    return _friend_action(request, session, username, only_friends, next)


# ---------------------------------------------------------------- errors

@app.exception_handler(StarletteHTTPException)
async def themed_404(request: Request, exc: StarletteHTTPException):
    """Browsers get a themed 'lost' page for 404s; API/JSON callers keep the default response."""
    if exc.status_code == 404 and "text/html" in request.headers.get("accept", ""):
        with Session(engine) as session:
            return render(request, "404.html", session, status_code=404)
    return await http_exception_handler(request, exc)
