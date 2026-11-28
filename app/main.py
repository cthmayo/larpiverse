"""LARPiverse: FastAPI app and routes."""

import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from fastapi import Depends, FastAPI, Form, HTTPException, Request  # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from fastapi.templating import Jinja2Templates  # noqa: E402
from sqlalchemy import func  # noqa: E402
from sqlmodel import Session, select  # noqa: E402
from starlette.middleware.sessions import SessionMiddleware  # noqa: E402

from . import auth, llm  # noqa: E402
from .db import (  # noqa: E402
    DB_IS_EPHEMERAL,
    DB_KIND,
    Comment,
    CommentTranslation,
    Post,
    PostTranslation,
    User,
    Vote,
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

# Cache-buster for CSS/JS links: changes on every Vercel deploy, so phones don't keep stale styles.
ASSET_VERSION = (os.getenv("VERCEL_GIT_COMMIT_SHA") or "dev")[:8]
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,32}$")
MAX_TITLE, MAX_BODY, MAX_COMMENT = 300, 5000, 2000

init_db()


# ---------------------------------------------------------------- helpers

def render(request: Request, name: str, session: Session, status_code: int = 200, **ctx):
    user = auth.current_user(request, session)
    theme = user.theme if user else DEFAULT_THEME
    ctx.update(
        user=user, themes=THEMES, theme=theme, ephemeral_db=DB_IS_EPHEMERAL,
        ui=lambda key: ui_markup(theme, key),
        ui_text=lambda key: ui_text(theme, key),
        ui_count=lambda n: ui_count(theme, n),
        # The theme picker previews every world in its own fonts, so those pages load all of them.
        fonts_url=fonts_url(THEMES if ctx.get("all_fonts") else [theme]),
        asset_v=ASSET_VERSION,
    )
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)


@app.get("/healthz")
def healthz():
    """Deployment sanity check (no secrets): which DB and whether an LLM key is configured."""
    return {"db": DB_KIND, "db_ephemeral": DB_IS_EPHEMERAL, "llm_configured": bool(os.getenv("LLM_API_KEY")),
            "llm_models": llm.models(),
            "secret_key_set": bool(os.getenv("SECRET_KEY"))}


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


def post_view(post: Post, tr: PostTranslation | None, author: User, score: int, my_vote: int) -> dict:
    return {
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
    return render(request, "settings.html", session, all_fonts=True)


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


# ---------------------------------------------------------------- posts

@app.get("/", response_class=HTMLResponse)
def index(request: Request, sort: str = "hot", session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    theme = user.theme if user else DEFAULT_THEME
    posts = session.exec(select(Post).order_by(Post.created_at.desc()).limit(200)).all()
    ids = [p.id for p in posts]
    scores = score_map(session, "post", ids)
    mine = my_votes(session, user, "post", ids)
    trs = {
        r.post_id: r
        for r in session.exec(
            select(PostTranslation).where(PostTranslation.post_id.in_(ids), PostTranslation.theme == theme)
        )
    } if ids else {}
    authors = {u.id: u for u in session.exec(select(User).where(User.id.in_({p.author_id for p in posts})))} if posts else {}
    comment_counts = dict(
        session.exec(
            select(Comment.post_id, func.count(Comment.id)).where(Comment.post_id.in_(ids)).group_by(Comment.post_id)
        ).all()
    ) if ids else {}

    views = [post_view(p, trs.get(p.id), authors[p.author_id], scores.get(p.id, 0), mine.get(p.id, 0)) for p in posts]
    for v in views:
        v["comments"] = comment_counts.get(v["id"], 0)
    if sort == "top":
        views.sort(key=lambda v: v["score"], reverse=True)
    elif sort == "hot":
        views.sort(key=lambda v: hot_rank(v["score"], v["created_at"]), reverse=True)
    return render(request, "index.html", session, posts=views[:50], sort=sort)


@app.get("/submit", response_class=HTMLResponse)
def submit_form(request: Request, session: Session = Depends(get_session)):
    if auth.current_user(request, session) is None:
        return redirect("/login")
    return render(request, "submit.html", session)


@app.post("/submit")
def submit(
    request: Request,
    title: str = Form(...),
    body: str = Form(""),
    session: Session = Depends(get_session),
):
    user = auth.current_user(request, session)
    if user is None:
        return redirect("/login")
    title, body = title.strip(), body.strip()
    if not title or len(title) > MAX_TITLE or len(body) > MAX_BODY:
        return render(request, "submit.html", session, status_code=400,
                      error=f"Title required (max {MAX_TITLE} chars); body max {MAX_BODY} chars.",
                      title=title, body=body)
    post = Post(author_id=user.id, original_title=title, original_body=body)
    session.add(post)
    session.commit()
    session.refresh(post)
    # Synchronous on purpose: serverless (Vercel) may freeze after the response is sent.
    run_post_translation(session, post)
    return redirect(f"/p/{post.id}")


@app.get("/p/{post_id}", response_class=HTMLResponse)
def view_post(post_id: int, request: Request, session: Session = Depends(get_session)):
    user = auth.current_user(request, session)
    theme = user.theme if user else DEFAULT_THEME
    post = session.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    tr = session.exec(
        select(PostTranslation).where(PostTranslation.post_id == post.id, PostTranslation.theme == theme)
    ).first()
    pv = post_view(post, tr, session.get(User, post.author_id),
                   score_map(session, "post", [post.id]).get(post.id, 0),
                   my_votes(session, user, "post", [post.id]).get(post.id, 0))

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
        }
    roots = []
    for c in comments:
        if c.parent_id and c.parent_id in nodes:
            nodes[c.parent_id]["children"].append(nodes[c.id])
        else:
            roots.append(nodes[c.id])
    return render(request, "post.html", session, post=pv, comments=roots)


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
    return redirect(f"/p/{post_id}#c{comment.id}")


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
