import os
import tempfile

# Must be set before the app is imported.
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["LLM_API_KEY"] = ""  # use the stub translator (set before .env is loaded,
os.environ["GEMINI_API_KEY"] = ""  # which never overrides existing vars)
# Never let tests reach real Cloudflare / R2 / the testnet with the developer's .env keys.
for _k in ("CF_ACCOUNT_ID", "CF_AI_TOKEN", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET_PUBLIC",
           "R2_BUCKET_PRIVATE", "R2_PUBLIC_URL", "CF_IMAGE_DAILY_BUDGET", "YOUTUBE_API_KEY",
           "TESTNET_MINTER_KEY", "LARPIV_TOKEN_ADDRESS"):
    os.environ[_k] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import llm  # noqa: E402
from app.main import app  # noqa: E402
from app.themes import THEMES  # noqa: E402


def make_client(username, theme, password="secret123"):
    c = TestClient(app)
    r = c.post("/register", data={"username": username, "password": password, "theme": theme},
               follow_redirects=False)
    assert r.status_code == 303, r.text
    return c


def test_register_login_logout():
    c = make_client("alice", "pirate")
    assert "alice" in c.get("/").text
    c.post("/logout")
    assert "Log in" in c.get("/").text
    r = c.post("/login", data={"username": "ALICE", "password": "wrong"})
    assert r.status_code == 400
    r = c.post("/login", data={"username": "alice", "password": "secret123"}, follow_redirects=False)
    assert r.status_code == 303


def test_stale_cookie_for_reused_id_is_rejected():
    from app.auth import current_user
    from app.db import Session, User, engine

    class FakeRequest:  # cookie claims user #1 but was issued for someone else
        def __init__(self, uid):
            self.session = {"user_id": uid, "username": "someone_from_old_db"}

    make_client("victim1", "pirate")
    with Session(engine) as s:
        uid = s.exec(__import__("sqlmodel").select(User.id).where(User.username == "victim1")).one()
        req = FakeRequest(uid)
        assert current_user(req, s) is None
        assert req.session == {}


def test_duplicate_username_rejected():
    make_client("dupe", "scifi")
    r = TestClient(app).post("/register", data={"username": "Dupe", "password": "secret123", "theme": "scifi"})
    assert r.status_code == 400 and "taken" in r.text


def test_post_shown_in_each_users_theme():
    pirate = make_client("pete", "pirate")
    caveman = make_client("grok", "caveman")
    r = pirate.post("/submit", data={"title": "Hello world", "body": "My first post"}, follow_redirects=False)
    url = r.headers["location"]
    assert "[Pirate] Hello world" in pirate.get(url).text
    page = caveman.get(url).text
    assert "[Caveman] Hello world" in page
    assert 'class="original"' not in page  # only the author sees the original
    author_page = pirate.get(url).text
    assert 'class="original"' in author_page and "My first post" in author_page


def test_comments_get_post_context(monkeypatch):
    seen = {}

    def fake_comment(body, context, themes=None):
        seen["context"] = context
        return {t: f"{t}:{body}" for t in (themes or THEMES)}

    monkeypatch.setattr(llm, "translate_comment", fake_comment)
    c = make_client("carol", "victorian")
    url = c.post("/submit", data={"title": "Bob ate my lunch", "body": ""}, follow_redirects=False).headers["location"]
    c.post(f"{url}/comment", data={"body": "Classic Bob"})
    assert seen["context"]["victorian"]["post_title"] == "[Victorian] Bob ate my lunch"
    assert "victorian:Classic Bob" in c.get(url).text


def test_translation_failure_marks_failed_and_retry(monkeypatch):
    def boom(*a, **k):
        raise llm.TranslationError("rate limited")

    c = make_client("dave", "fantasy")
    monkeypatch.setattr(llm, "translate_post", boom)
    url = c.post("/submit", data={"title": "Oops", "body": "x"}, follow_redirects=False).headers["location"]
    page = c.get(url).text
    assert 'action="/p/' in page and "/retry" in page and "Oops" in page
    monkeypatch.undo()
    c.post(f"{url}/retry")
    assert "[High Fantasy] Oops" in c.get(url).text


def test_voting_toggle_and_auth():
    c = make_client("erin", "scifi")
    pid = int(c.post("/submit", data={"title": "Vote me"}, follow_redirects=False).headers["location"].split("/")[-1])
    assert TestClient(app).post("/vote", json={"type": "post", "id": pid, "value": 1}).status_code == 401
    assert c.post("/vote", json={"type": "post", "id": pid, "value": 1}).json() == {"score": 1, "my_vote": 1}
    assert c.post("/vote", json={"type": "post", "id": pid, "value": -1}).json() == {"score": -1, "my_vote": -1}
    assert c.post("/vote", json={"type": "post", "id": pid, "value": -1}).json() == {"score": 0, "my_vote": 0}
    other = make_client("frank", "scifi")
    other.post("/vote", json={"type": "post", "id": pid, "value": 1})
    c.post("/vote", json={"type": "post", "id": pid, "value": 1})
    assert c.post("/vote", json={"type": "post", "id": pid, "value": 1}).json()["score"] == 1
    assert c.post("/vote", json={"type": "post", "id": 999999, "value": 1}).status_code == 404


def test_settings_switch_theme():
    c = make_client("gina", "pirate")
    url = c.post("/submit", data={"title": "Switch"}, follow_redirects=False).headers["location"]
    c.post("/settings", data={"theme": "scifi"})
    assert "[Sci-Fi] Switch" in c.get(url).text


def test_fallback_model_used_when_main_fails(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fake")
    monkeypatch.setenv("LLM_MODEL", "main-model")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "broken-json-model, good-model")
    calls = []

    def fake_call(prompt, model, timeout=25):
        calls.append(model)
        if model == "main-model":
            raise RuntimeError("429 rate limit")
        if model == "broken-json-model":
            return {"pirate": {"title": "only one theme"}}  # incomplete -> must fall through
        return {t: {"title": f"{t} title", "body": ""} for t in THEMES}

    monkeypatch.setattr(llm, "_call_json", fake_call)
    out = llm.translate_post("Hello", "")
    assert calls == ["main-model", "broken-json-model", "good-model"]
    assert out["caveman"]["title"] == "caveman title"


def test_gemini_entries_route_to_gemini_and_skip_without_key(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "groq-key")
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "openai/gpt-oss-20b,gemini:gemini-2.5-flash")
    assert llm.models() == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]  # no Gemini key -> skipped

    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")
    assert llm.models()[-1] == "gemini:gemini-2.5-flash"
    model, base_url, key = llm._resolve("gemini:gemini-2.5-flash")
    assert (model, key) == ("gemini-2.5-flash", "gem-key") and "generativelanguage" in base_url
    model, base_url, key = llm._resolve("openai/gpt-oss-20b")  # unprefixed: main provider
    assert (model, key) == ("openai/gpt-oss-20b", "groq-key") and "groq" in base_url

    monkeypatch.setenv("LLM_API_KEY", "")  # Gemini alone is enough to run
    assert llm.models() == ["gemini:gemini-2.5-flash"] and llm._llm_enabled()


def test_all_models_failing_raises(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fake")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "")

    def boom(prompt, model, timeout=25):
        raise RuntimeError("down")

    monkeypatch.setattr(llm, "_call_json", boom)
    with pytest.raises(llm.TranslationError, match="all models failed"):
        llm.translate_comment("hi", {})


def test_every_theme_has_every_ui_string():
    from app.ui_strings import UI, UI_EN
    for theme in THEMES:
        from app.ui_strings import PLAIN_KEYS
        missing = set(UI_EN) - set(UI[theme]) - PLAIN_KEYS
        assert not missing, f"{theme} missing {missing}"
        assert all(UI[theme][k].strip() for k in UI_EN if k not in PLAIN_KEYS)
        assert not PLAIN_KEYS & set(UI[theme]), f"{theme} themes a key that must stay plain English"


def test_ui_markup_escapes_and_carries_english():
    from app import ui_strings
    ui_strings.UI["pirate"]["upvote"], orig = "<b>x</b>", ui_strings.UI["pirate"]["upvote"]
    try:
        html = str(ui_strings.ui_markup("pirate", "upvote"))
        assert "<b>" not in html and "&lt;b&gt;" in html and 'data-en="Upvote"' in html
    finally:
        ui_strings.UI["pirate"]["upvote"] = orig
    one = str(ui_strings.ui_count("caveman", 1))
    assert one.startswith("<span class=\"nw\">1 ") and "grunt<" in one  # number + word kept on one line
    assert "grunts" in str(ui_strings.ui_count("caveman", 3))


def test_each_world_renders_its_own_words_and_fonts():
    from markupsafe import escape
    from app.ui_strings import UI
    for theme in THEMES:
        c = make_client(f"look_{theme}", theme)
        url = c.post("/submit", data={"title": "Look", "body": "Body text"}, follow_redirects=False).headers["location"]
        for page in (c.get("/").text, c.get(url).text):
            assert f'data-theme="{theme}"' in page
            assert ">Log out<" in page and 'data-en="Log out"' not in page   # plain English everywhere
            assert str(escape(UI[theme]["by"])) in page and 'data-en="by"' not in page   # themed, no tooltip
            assert THEMES[theme]["fonts"].split("&")[0] in page  # this world's Google Font is loaded
        feed = c.get("/").text
        assert ">Hot<" in feed and ">New<" in feed and ">Top<" in feed and 'data-en="Hot"' not in feed   # plain English
    assert all(THEMES[t]["fonts"].split("&")[0] in c.get("/settings").text for t in THEMES)  # picker previews


@pytest.mark.skipif(not os.getenv("LIVE_LLM_KEY"), reason="set LIVE_LLM_KEY to hit the real LLM")
def test_live_llm(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", os.environ["LIVE_LLM_KEY"])
    out = llm.translate_post("My cat Bob knocked my phone off the table", "")
    assert set(out) == set(THEMES)
    ctx = {t: {"post_title": out[t]["title"], "post_body": ""} for t in THEMES}
    com = llm.translate_comment("Bob is a menace lol", ctx)
    assert set(com) == set(THEMES)
    for t in THEMES:
        print(f"\n[{t}] {out[t]['title']}\n   -> {com[t]}")


# ---------------------------------------------------------------- profiles

def _bio_rows(username):
    from sqlmodel import Session, select
    from app.db import ProfileTranslation, User, engine
    with Session(engine) as s:
        uid = s.exec(select(User.id).where(User.username == username)).one()
        return {r.theme: r.bio for r in s.exec(select(ProfileTranslation).where(ProfileTranslation.user_id == uid))}


def test_bio_is_translated_for_every_world_and_shown_themed():
    owner = make_client("bio_owner", "pirate")
    r = owner.post("/settings/bio", data={"bio": "Second-year CompSci at Trinity. I like rowing."}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/u/bio_owner"
    rows = _bio_rows("bio_owner")
    assert set(rows) == set(THEMES) and rows["caveman"].startswith("[Caveman]")

    viewer = make_client("bio_viewer", "victorian")
    page = viewer.get("/u/bio_owner").text
    assert "[Victorian] Second-year CompSci" in page
    assert 'class="original"' not in page              # only the owner can reveal the original
    own = owner.get("/u/bio_owner").text
    assert "[Pirate] Second-year CompSci" in own and 'class="original"' in own
    assert 'href="/settings#bio"' in own and 'href="/settings#bio"' not in page  # edit link: owner only


def test_editing_bio_retranslates_and_empty_clears():
    c = make_client("bio_editor", "fantasy")
    c.post("/settings/bio", data={"bio": "First version"})
    c.post("/settings/bio", data={"bio": "Second version"})
    rows = _bio_rows("bio_editor")
    assert len(rows) == len(THEMES) and all("Second version" in v for v in rows.values())  # no stale rows
    assert "Second version" in c.get("/settings").text  # settings form is prefilled with the original
    c.post("/settings/bio", data={"bio": "   "})
    assert _bio_rows("bio_editor") == {}
    from app.ui_strings import UI
    assert UI["fantasy"]["no_bio"] in c.get("/u/bio_editor").text


def test_bio_length_limit():
    c = make_client("bio_long", "scifi")
    r = c.post("/settings/bio", data={"bio": "x" * 301})
    assert r.status_code == 400 and _bio_rows("bio_long") == {}


def test_bio_translation_failure_then_retry(monkeypatch):
    def boom(*a, **k):
        raise llm.TranslationError("down")

    c = make_client("bio_fail", "caveman")
    monkeypatch.setattr(llm, "translate_bio", boom)
    c.post("/settings/bio", data={"bio": "Hello there"})
    page = c.get("/u/bio_fail").text
    assert "Hello there" in page and 'action="/u/bio_fail/retry"' in page
    assert make_client("bio_fail_other", "caveman").post("/u/bio_fail/retry").status_code == 403  # owner only
    monkeypatch.undo()
    c.post("/u/bio_fail/retry")
    assert "[Caveman] Hello there" in c.get("/u/bio_fail").text


def test_profile_stats_links_and_404():
    a = make_client("stats_author", "pirate")
    b = make_client("stats_voter", "pirate")
    pid = int(a.post("/submit", data={"title": "Stats post"}, follow_redirects=False).headers["location"].split("/")[-1])
    a.post(f"/p/{pid}/comment", data={"body": "own comment"})
    b.post("/vote", json={"type": "post", "id": pid, "value": 1})
    a.post("/vote", json={"type": "post", "id": pid, "value": 1})
    b.post("/vote", json={"type": "comment", "id": _comment_id("own comment"), "value": -1})
    page = b.get("/u/STATS_AUTHOR").text  # case-insensitive lookup
    import re
    stats = re.findall(r"<strong>(-?\d+)</strong>", page)
    assert stats == ["1", "1", "1"]  # 1 post, 1 comment, rep = +2 on post -1 on comment
    assert "[Pirate] Stats post" in page
    assert 'href="/u/stats_author"' in b.get("/").text and 'href="/u/stats_author"' in b.get(f"/p/{pid}").text
    assert b.get("/u/nobody_here").status_code == 404
    lost = b.get("/u/nobody_here", headers={"accept": "text/html"})
    from app.ui_strings import UI
    assert lost.status_code == 404 and UI["pirate"]["not_found"] in lost.text
    assert b.get("/u/nobody_here").headers["content-type"].startswith("application/json")  # non-browser: JSON


def _comment_id(body):
    from sqlmodel import Session, select
    from app.db import Comment, engine
    with Session(engine) as s:
        return s.exec(select(Comment.id).where(Comment.original_body == body)).one()


# ---------------------------------------------------------------- links

def test_normalize_url_accepts_web_links_and_rejects_others():
    from app.links import normalize_url
    assert normalize_url("https://example.com/a?b=1#c") == "https://example.com/a?b=1#c"
    assert normalize_url("  http://example.com ") == "http://example.com"
    assert normalize_url("example.com/page") == "https://example.com/page"
    assert normalize_url("localhost:8000/x") is None          # no dot in host
    for bad in ("javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,hi", "mailto:a@b.com",
                "ftp://example.com", "https://", "not a url", "https://exa mple.com", "https://x." + "a" * 2000):
        assert normalize_url(bad) is None, bad


def test_linkify_escapes_and_links_safely():
    from app.links import linkify
    html = str(linkify('See https://example.com/a_(b). <script>alert(1)</script> & "quotes"'))
    assert '<a class="ext-link" href="https://example.com/a_(b)"' in html   # balanced paren kept
    assert '</a>.' in html                                                  # trailing full stop not in link
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert 'rel="noopener noreferrer nofollow ugc"' in html and 'target="_blank"' in html
    assert 'href="javascript' not in str(linkify("javascript:alert(1)"))
    evil = str(linkify('https://example.com/"onmouseover="alert(1)'))
    assert 'onmouseover="' not in evil  # quote ends the URL; the rest is escaped text


def test_urls_are_hidden_from_the_llm_and_restored(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "fake")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "")
    seen = {}

    def fake_call(prompt, model, timeout=25):
        seen["prompt"] = prompt
        out = {}
        for t in THEMES:  # model keeps token 1 but "forgets" token 2 in some themes
            body = "Look at ⟦URL1⟧ arr" + (" and ⟦URL2⟧" if t != "pirate" else "")
            out[t] = {"title": f"{t}: see ⟦URL1⟧", "body": body}
        return out

    monkeypatch.setattr(llm, "_call_json", fake_call)
    out = llm.translate_post("Check https://github.com/x/y", "Also https://example.org/z, thanks")
    assert "github.com" not in seen["prompt"] and "example.org" not in seen["prompt"]
    assert "⟦URL1⟧" in seen["prompt"] and "⟦URL2⟧" in seen["prompt"]
    assert out["scifi"]["title"] == "scifi: see https://github.com/x/y"
    assert "https://example.org/z" in out["scifi"]["body"]
    assert out["pirate"]["body"].endswith("https://example.org/z")  # dropped link re-appended, never lost


def test_link_post_flow():
    c = make_client("linker", "pirate")
    r = c.post("/submit", data={"title": "Cool repo", "link": "github.com/cthmayo/larpiverse", "body": "Thoughts?"},
               follow_redirects=False)
    assert r.status_code == 303
    feed = c.get("/").text
    assert 'href="https://github.com/cthmayo/larpiverse" target="_blank" rel="noopener noreferrer nofollow ugc"' in feed
    assert "↗ github.com" in feed
    page = c.get(r.headers["location"]).text
    assert 'class="link-box"' in page and "https://github.com/cthmayo/larpiverse" in page

    for bad in ("javascript:alert(1)", "not a link at all"):
        r = c.post("/submit", data={"title": "Bad", "link": bad})
        assert r.status_code == 400 and "web address" in r.text


def test_urls_in_comments_are_clickable_and_escaped():
    c = make_client("commenter_link", "fantasy")
    url = c.post("/submit", data={"title": "Text post"}, follow_redirects=False).headers["location"]
    c.post(f"{url}/comment", data={"body": "Source: https://example.com/doc <b>bold</b>"})
    page = c.get(url).text
    assert 'href="https://example.com/doc"' in page and "&lt;b&gt;bold&lt;/b&gt;" in page


# ---------------------------------------------------------------- direct messages

FETCH = {"X-Requested-With": "fetch"}


def _dm_db():
    from sqlmodel import Session, select
    from app.db import Conversation, Message, MessageTranslation, engine
    return Session(engine), select, Conversation, Message, MessageTranslation


def _conv_id(a, b):
    s, select, Conversation, *_ = _dm_db()
    with s:
        from app.dms import pair
        from app.db import User
        ida = s.exec(select(User.id).where(User.username == a)).one()
        idb = s.exec(select(User.id).where(User.username == b)).one()
        lo, hi = pair(ida, idb)
        c = s.exec(select(Conversation).where(Conversation.user_a_id == lo, Conversation.user_b_id == hi)).first()
        return c.id if c else None


def test_dm_start_send_receive_unread_and_seen():
    from app.ui_strings import UI
    alice = make_client("dm_alice", "pirate")
    bob = make_client("dm_bob", "caveman")
    assert UI["pirate"]["message_button"] in alice.get("/u/dm_bob").text           # Message button on profile
    assert UI["pirate"]["message_button"] not in alice.get("/u/dm_alice").text     # not on your own

    # Opening the chat creates nothing yet; the first message creates exactly one conversation.
    page = alice.get("/messages/with/dm_bob")
    assert page.status_code == 200 and _conv_id("dm_alice", "dm_bob") is None
    r = alice.post("/messages/with/dm_bob", data={"body": "Ahoy! Fancy punting on Sunday?"}, follow_redirects=False)
    cid = _conv_id("dm_alice", "dm_bob")
    assert r.status_code == 303 and r.headers["location"].startswith(f"/messages/{cid}")
    assert alice.get("/messages/with/dm_bob", follow_redirects=False).headers["location"] == f"/messages/{cid}"

    # Only the two participants' worlds are translated.
    s, select, _, Message, MessageTranslation = _dm_db()
    with s:
        mid = s.exec(select(Message.id).where(Message.conversation_id == cid)).one()
        themes = set(s.exec(select(MessageTranslation.theme).where(MessageTranslation.message_id == mid)).all())
    assert themes == {"pirate", "caveman"}

    # Bob: unread badge + inbox, then reads it in his world.
    assert bob.get("/messages/unread").json()["count"] == 1
    inbox = bob.get("/messages").text
    assert "dm_alice" in inbox and "inbox-row unread" in inbox and "[Caveman] Ahoy!" in inbox
    assert 'data-unread-badge' in bob.get("/").text
    assert alice.get(f"/messages/{cid}/poll?after=0", headers=FETCH).json()["seen"] is False
    thread = bob.get(f"/messages/{cid}").text
    assert "[Caveman] Ahoy! Fancy punting on Sunday?" in thread and "[Pirate]" not in thread
    assert bob.get("/messages/unread").json()["count"] == 0
    assert alice.get(f"/messages/{cid}/poll?after=0", headers=FETCH).json()["seen"] is True   # read receipt

    # Bob replies via fetch: JSON with the rendered bubble; Alice's poll gets only the new one.
    rep = bob.post(f"/messages/{cid}", data={"body": "Yes! https://example.com/punts <b>x</b>"}, headers=FETCH).json()
    assert 'class="msg mine' in rep["html"] and 'href="https://example.com/punts"' in rep["html"]
    assert "&lt;b&gt;x&lt;/b&gt;" in rep["html"]
    poll = alice.get(f"/messages/{cid}/poll?after={mid}", headers=FETCH).json()
    assert poll["last_id"] == rep["id"] and "[Pirate] Yes!" in poll["html"] and "Ahoy" not in poll["html"]
    assert 'class="msg theirs' in poll["html"] and poll["unread_total"] == 0


def test_dm_privacy_and_self():
    a = make_client("dm_priv_a", "scifi")
    b = make_client("dm_priv_b", "scifi")
    eve = make_client("dm_eve", "scifi")
    a.post("/messages/with/dm_priv_b", data={"body": "secret"})
    cid = _conv_id("dm_priv_a", "dm_priv_b")
    assert eve.get(f"/messages/{cid}").status_code == 404
    assert eve.get(f"/messages/{cid}/poll", headers=FETCH).status_code == 404
    assert eve.post(f"/messages/{cid}", data={"body": "hi"}).status_code == 404
    assert "secret" not in eve.get("/messages").text
    assert a.get("/messages/with/dm_priv_a", follow_redirects=False).headers["location"] == "/u/dm_priv_a"
    assert a.post("/messages/with/dm_priv_a", data={"body": "me"}).status_code == 400
    assert TestClient(app).get("/messages", follow_redirects=False).status_code == 303
    assert b.post(f"/messages/{cid}", data={"body": "x" * 1001}, headers=FETCH).status_code == 400


def test_dm_rate_limit():
    from app import dms
    a = make_client("dm_spam_a", "pirate")
    make_client("dm_spam_b", "pirate")
    a.post("/messages/with/dm_spam_b", data={"body": "1"})
    cid = _conv_id("dm_spam_a", "dm_spam_b")
    codes = [a.post(f"/messages/{cid}", data={"body": f"m{i}"}, headers=FETCH).status_code for i in range(dms.RATE_PER_MINUTE)]
    assert codes[: dms.RATE_PER_MINUTE - 1] == [200] * (dms.RATE_PER_MINUTE - 1) and codes[-1] == 429


def test_dm_backfill_after_world_switch(monkeypatch):
    a = make_client("dm_bf_a", "pirate")
    b = make_client("dm_bf_b", "victorian")
    a.post("/messages/with/dm_bf_b", data={"body": "first"})
    cid = _conv_id("dm_bf_a", "dm_bf_b")
    for i in range(3):
        b.post(f"/messages/{cid}", data={"body": f"reply {i}"}, headers=FETCH)
    calls = []
    real = llm.translate_messages_batch

    def spy(items, theme):
        calls.append((len(items), theme))
        return real(items, theme)

    monkeypatch.setattr(llm, "translate_messages_batch", spy)
    a.post("/settings", data={"theme": "fantasy"})        # a switches world
    page = a.get(f"/messages/{cid}").text
    assert calls == [(4, "fantasy")]                       # one batch call for all 4 messages
    assert "[High Fantasy] reply 2" in page
    a.get(f"/messages/{cid}")
    assert calls == [(4, "fantasy")]                       # nothing left to backfill


def test_dm_translation_failure_and_retry(monkeypatch):
    a = make_client("dm_fail_a", "caveman")
    b = make_client("dm_fail_b", "scifi")

    def boom(*a_, **k):
        raise llm.TranslationError("down")

    monkeypatch.setattr(llm, "translate_message", boom)
    a.post("/messages/with/dm_fail_b", data={"body": "hello there"})
    cid = _conv_id("dm_fail_a", "dm_fail_b")
    assert "hello there" in b.get(f"/messages/{cid}").text  # recipient sees the original
    page = a.get(f"/messages/{cid}").text
    import re
    mid = re.search(r'action="/messages/m/(\d+)/retry"', page).group(1)
    assert b.post(f"/messages/m/{mid}/retry").status_code == 403  # only the sender can retry
    monkeypatch.undo()
    a.post(f"/messages/m/{mid}/retry")
    assert "[Sci-Fi] hello there" in b.get(f"/messages/{cid}").text


def test_dm_inbox_order_and_load_older():
    from app import dms
    me = make_client("dm_order_me", "fantasy")
    make_client("dm_order_x", "fantasy")
    make_client("dm_order_y", "fantasy")
    me.post("/messages/with/dm_order_x", data={"body": "to x"})
    me.post("/messages/with/dm_order_y", data={"body": "to y"})
    inbox = me.get("/messages").text
    assert inbox.index("dm_order_y") < inbox.index("dm_order_x")     # newest chat first
    assert "to y" in inbox
    cid = _conv_id("dm_order_me", "dm_order_x")
    old_limit = dms.RATE_PER_MINUTE
    dms.RATE_PER_MINUTE = 1000
    try:
        for i in range(dms.PAGE + 5):
            me.post(f"/messages/{cid}", data={"body": f"n{i}"}, headers=FETCH)
    finally:
        dms.RATE_PER_MINUTE = old_limit
    page = me.get(f"/messages/{cid}").text
    assert 'id="load-older"' in page and "to x" not in page
    import re
    first = re.search(r'class="msg[^"]*" id="m(\d+)"', page).group(1)
    older = me.get(f"/messages/{cid}?before={first}", headers=FETCH).json()
    assert "to x" in older["html"] and older["has_older"] is False


def test_llm_chain_respects_time_budget(monkeypatch):
    """A slow/overloaded provider must not hold a request past the hosting time limit (Vercel):
    the chain shares one budget, each attempt's timeout is capped to what's left, and once the
    budget is gone the remaining models are skipped (-> status=failed, Retry offered)."""
    import time as _time
    monkeypatch.setenv("LLM_API_KEY", "fake")
    monkeypatch.setenv("LLM_MODEL", "slow-1")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "slow-2,never-called")
    monkeypatch.setenv("LLM_BUDGET_SECONDS", "3")
    calls = []

    def slow(prompt, model, timeout=25):
        calls.append((model, round(timeout, 1)))
        _time.sleep(min(timeout, 2.0))  # an overloaded provider eating most of the budget
        raise RuntimeError("503 high demand")

    monkeypatch.setattr(llm, "_call_json", slow)
    monkeypatch.setattr(llm, "MIN_ATTEMPT_SECONDS", 1.5)
    t0 = _time.monotonic()
    with pytest.raises(llm.TranslationError, match="time budget"):
        llm.translate_message("hi", ["pirate"])
    assert _time.monotonic() - t0 < 3.5
    assert [m for m, _ in calls] == ["slow-1"]                # ~1s left < MIN_ATTEMPT: the rest are skipped
    assert calls[0][1] <= 3.0                                 # per-attempt timeout capped to the budget


def test_dm_send_returns_quickly_and_saved_when_llm_fails(monkeypatch):
    """The 'Couldn't send' bug: the message is saved before translation, so a failed/slow LLM
    must still produce a normal 200 response (message shown untranslated, sender can Retry)."""
    a = make_client("dm_slow_a", "pirate")
    make_client("dm_slow_b", "victorian")
    a.post("/messages/with/dm_slow_b", data={"body": "first"})
    cid = _conv_id("dm_slow_a", "dm_slow_b")

    def boom(*a_, **k):
        raise llm.TranslationError("all models failed: skipped (time budget used up)")

    monkeypatch.setattr(llm, "translate_message", boom)
    r = a.post(f"/messages/{cid}", data={"body": "are you there?"}, headers=FETCH)
    assert r.status_code == 200
    data = r.json()
    assert "are you there?" in data["html"] and "/retry" in data["html"]
    assert 'data-original="are you there?"' in data["html"]   # lets the browser confirm a send it lost track of


def test_backfill_script_fills_a_new_world(monkeypatch):
    """Simulate content created before a world existed, then backfill that world."""
    import importlib.util, pathlib
    from sqlmodel import Session, select
    from app.db import CommentTranslation, PostTranslation, ProfileTranslation, engine
    c = make_client("bf_author", "pirate")
    pid = int(c.post("/submit", data={"title": "Old post"}, follow_redirects=False).headers["location"].split("/")[-1])
    c.post(f"/p/{pid}/comment", data={"body": "old comment"})
    c.post("/settings/bio", data={"bio": "old bio"})
    with Session(engine) as s:  # pretend romcom didn't exist yet: drop its rows for this content
        for model, col, val in ((PostTranslation, PostTranslation.post_id, pid),):
            for r in s.exec(select(model).where(col == val, model.theme == "romcom")):
                s.delete(r)
        for r in s.exec(select(CommentTranslation).where(CommentTranslation.theme == "romcom")):
            s.delete(r)
        for r in s.exec(select(ProfileTranslation).where(ProfileTranslation.theme == "romcom")):
            s.delete(r)
        s.commit()
    spec = importlib.util.spec_from_file_location("backfill", pathlib.Path(__file__).parents[1] / "scripts" / "backfill.py")
    backfill = importlib.util.module_from_spec(spec); spec.loader.exec_module(backfill)
    with Session(engine) as s:
        before = len(backfill.missing(s, "romcom"))
    assert before >= 3
    assert backfill.main(["--theme", "romcom", "--limit", "1", "--sleep", "0"])["done"] == 1      # --limit respected
    counts = backfill.main(["--theme", "romcom", "--sleep", "0"])
    assert counts["done"] == before - 1 and counts["failed"] == 0
    with Session(engine) as s:
        assert backfill.missing(s, "romcom") == []
        rows = s.exec(select(PostTranslation).where(PostTranslation.post_id == pid, PostTranslation.theme == "romcom")).all()
        assert len(rows) == 1 and rows[0].title == "[Rom-Com] Old post"                          # no duplicates
    assert backfill.main(["--theme", "romcom", "--sleep", "0"])["done"] == 0                     # idempotent


# ---------------------------------------------------------------- self-healing translations

def _strip_world(theme, post_id=None, comment_ids=(), user_id=None):
    """Pretend content predates a world by deleting its rows for that world."""
    from sqlmodel import Session, select
    from app.db import CommentTranslation, PostTranslation, ProfileTranslation, engine
    with Session(engine) as s:
        if post_id:
            for r in s.exec(select(PostTranslation).where(PostTranslation.post_id == post_id, PostTranslation.theme == theme)):
                s.delete(r)
        for cid in comment_ids:
            for r in s.exec(select(CommentTranslation).where(CommentTranslation.comment_id == cid, CommentTranslation.theme == theme)):
                s.delete(r)
        if user_id:
            for r in s.exec(select(ProfileTranslation).where(ProfileTranslation.user_id == user_id, ProfileTranslation.theme == theme)):
                s.delete(r)
        s.commit()


def _new_post_with_comments(author, n=3):
    pid = int(author.post("/submit", data={"title": "Old heal post", "body": "old body"}, follow_redirects=False)
              .headers["location"].split("/")[-1])
    for i in range(n):
        author.post(f"/p/{pid}/comment", data={"body": f"old comment {i}"})
    from sqlmodel import Session, select
    from app.db import Comment, engine
    with Session(engine) as s:
        cids = s.exec(select(Comment.id).where(Comment.post_id == pid)).all()
    return pid, cids


def test_viewing_a_post_heals_it_into_the_viewers_world(monkeypatch):
    author = make_client("heal_author", "pirate")
    reader = make_client("heal_reader", "romcom")
    pid, cids = _new_post_with_comments(author)
    _strip_world("romcom", pid, cids)
    calls = {"post": 0, "batch": []}
    real_post, real_batch = llm.translate_post, llm.translate_comments_batch
    monkeypatch.setattr(llm, "translate_post", lambda *a, **k: (calls.__setitem__("post", calls["post"] + 1), real_post(*a, **k))[1])
    monkeypatch.setattr(llm, "translate_comments_batch", lambda items, *a, **k: (calls["batch"].append(len(items)), real_batch(items, *a, **k))[1])

    page = reader.get(f"/p/{pid}").text
    assert "[Rom-Com] Old heal post" in page and "[Rom-Com] old comment 2" in page
    assert calls == {"post": 1, "batch": [3]}           # one call for the post, ONE batched call for all comments
    reader.get(f"/p/{pid}")
    assert calls == {"post": 1, "batch": [3]}           # already healed: no more LLM calls
    assert "[Rom-Com] Old heal post" in reader.get("/").text  # feed now shows it too


def test_lazy_heal_failure_shows_original_and_does_not_mark_failed(monkeypatch):
    from sqlmodel import Session
    from app.db import Post, engine
    author = make_client("heal_fail_author", "pirate")
    reader = make_client("heal_fail_reader", "romcom")
    pid, cids = _new_post_with_comments(author, 1)
    _strip_world("romcom", pid, cids)

    def boom(*a, **k):
        raise llm.TranslationError("all models down")

    monkeypatch.setattr(llm, "translate_post", boom)
    monkeypatch.setattr(llm, "translate_comments_batch", boom)
    r = reader.get(f"/p/{pid}")
    assert r.status_code == 200 and "Old heal post" in r.text and "old comment 0" in r.text
    with Session(engine) as s:
        assert s.get(Post, pid).status == "done"         # fine in other worlds: not marked failed
    monkeypatch.undo()
    assert "[Rom-Com] Old heal post" in reader.get(f"/p/{pid}").text   # heals on the next view


def test_lazy_heal_survives_two_viewers_racing(monkeypatch):
    """If another request saves the same row first, the unique-constraint clash is swallowed."""
    from sqlmodel import Session
    from app.db import PostTranslation, engine
    author = make_client("race_author", "pirate")
    reader = make_client("race_reader", "romcom")
    pid, cids = _new_post_with_comments(author, 0)
    _strip_world("romcom", pid)
    real = llm.translate_post

    def racing(title, body, themes=None):
        out = real(title, body, themes)
        with Session(engine) as other:   # the "other viewer" wins the race
            other.add(PostTranslation(post_id=pid, theme="romcom", title="saved by the other request", body=""))
            other.commit()
        return out

    monkeypatch.setattr(llm, "translate_post", racing)
    r = reader.get(f"/p/{pid}")
    assert r.status_code == 200 and "saved by the other request" in r.text


def test_lazy_heal_respects_page_budget(monkeypatch):
    """A slow post rewrite leaves no time for comments: they wait for a later view."""
    import time as _t
    from app import lazy
    author = make_client("budget_author", "pirate")
    reader = make_client("budget_reader", "romcom")
    pid, cids = _new_post_with_comments(author, 2)
    _strip_world("romcom", pid, cids)
    monkeypatch.setattr(lazy, "PAGE_BUDGET", 2.0)
    monkeypatch.setattr(lazy, "MIN_FOR_CALL", 1.5)
    real = llm.translate_post
    monkeypatch.setattr(llm, "translate_post", lambda *a, **k: (_t.sleep(1.0), real(*a, **k))[1])
    batch_calls = []
    monkeypatch.setattr(llm, "translate_comments_batch", lambda items, *a, **k: batch_calls.append(len(items)) or {})
    page = reader.get(f"/p/{pid}").text
    assert "[Rom-Com] Old heal post" in page and batch_calls == []    # comments skipped this time


def test_viewing_a_profile_heals_the_bio():
    owner = make_client("heal_bio_owner", "pirate")
    reader = make_client("heal_bio_reader", "romcom")
    owner.post("/settings/bio", data={"bio": "old bio text"})
    from sqlmodel import Session, select
    from app.db import User, engine
    with Session(engine) as s:
        uid = s.exec(select(User.id).where(User.username == "heal_bio_owner")).one()
    _strip_world("romcom", user_id=uid)
    assert "[Rom-Com] old bio text" in reader.get("/u/heal_bio_owner").text


# ---------------------------------------------------------------- reels (YouTube mocked)

class _FakeYT:
    """Stands in for httpx.get against the YouTube API; records calls."""
    def __init__(self, videos):
        self.videos = videos   # list of dicts: id, secs, embeddable, age, title
        self.calls = []

    def __call__(self, url, params=None, timeout=None):
        import httpx as _h
        self.calls.append(url.rsplit("/", 1)[-1])
        if url.endswith("/search"):
            body = {"items": [{"id": {"videoId": v["id"]}} for v in self.videos]}
        else:
            ids = params["id"].split(",")
            body = {"items": [{
                "id": v["id"],
                "snippet": {"title": v.get("title", f"Video {v['id']}"), "channelTitle": "Chan", "liveBroadcastContent": "none"},
                "contentDetails": {"duration": f"PT{v['secs']}S",
                                   **({"contentRating": {"ytRating": "ytAgeRestricted"}} if v.get("age") else {})},
                "status": {"embeddable": v.get("embeddable", True), "privacyStatus": "public"},
            } for v in self.videos if v["id"] in ids]}
        return _h.Response(200, json=body, request=_h.Request("GET", url))


def _reels_env(monkeypatch, videos, theme_unique="t"):
    from app import reels
    monkeypatch.setenv("YOUTUBE_API_KEY", "fake-key")
    fake = _FakeYT(videos)
    monkeypatch.setattr(reels.httpx, "get", fake)
    monkeypatch.setattr(reels, "REFILL_COOLDOWN", 0)
    return reels, fake


def test_reels_not_configured_is_graceful(monkeypatch):
    from app.ui_strings import UI
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    c = make_client("reels_nokey", "pirate")
    page = c.get("/reels").text
    assert UI["pirate"]["reels_unavailable"].split(".")[0] in page and "reels.js" not in page
    assert c.get("/reels/more").json() == {"html": "", "count": 0, "configured": False}
    assert TestClient(app).get("/healthz").json()["reels_configured"] is False


def test_reels_refill_filters_and_counts_quota(monkeypatch):
    from sqlmodel import Session, select
    from app.db import ReelVideo, engine
    vids = [{"id": "okShort01", "secs": 45}, {"id": "tooLong01", "secs": 300},
            {"id": "noEmbed01", "secs": 30, "embeddable": False}, {"id": "ageRestr1", "secs": 20, "age": True}]
    reels, fake = _reels_env(monkeypatch, vids)
    with Session(engine) as s:
        before = reels.units_used(s)
        assert reels.refill(s, "caveman") == 1
        assert reels.units_used(s) - before == reels.SEARCH_COST + reels.VIDEOS_COST
        ids = set(s.exec(select(ReelVideo.video_id).where(ReelVideo.theme == "caveman")).all())
    assert "okShort01" in ids and not ids & {"tooLong01", "noEmbed01", "ageRestr1"}
    assert fake.calls == ["search", "videos"]


def test_reels_budget_guard_and_cooldown(monkeypatch):
    from sqlmodel import Session
    from app.db import ApiUsage, engine
    reels, fake = _reels_env(monkeypatch, [{"id": "budget001", "secs": 30}])
    with Session(engine) as s:
        row = s.get(ApiUsage, reels._quota_key()) or ApiUsage(key=reels._quota_key(), units=0)
        saved = row.units
        row.units = reels.DAILY_BUDGET - 50          # nearly out of quota
        s.add(row); s.commit()
        assert reels.refill(s, "victorian") == 0 and fake.calls == []    # guard: no API call at all
        row = s.get(ApiUsage, reels._quota_key()); row.units = saved; s.add(row); s.commit()
        monkeypatch.setattr(reels, "REFILL_COOLDOWN", 3600)
        reels.refill(s, "victorian")
        n = len(fake.calls)
        assert reels.refill(s, "victorian") == 0 and len(fake.calls) == n  # cooldown: no second search


def test_reels_feed_serves_unseen_with_captions_and_report(monkeypatch):
    from app.ui_strings import UI
    vids = [{"id": f"rc{i:07d}", "secs": 30, "title": f"cute couple clip {i}"} for i in range(12)]
    reels, fake = _reels_env(monkeypatch, vids)
    c = make_client("reels_viewer", "romcom")
    page = c.get("/reels").text
    assert "reels.js" in page and ">Reels<" in page and 'class="act on"' in page
    first = c.get("/reels/more").json()
    import re
    got = re.findall(r'data-vid="([^"]+)"', first["html"])
    assert first["configured"] and len(got) == reels.BATCH and len(set(got)) == len(got)
    assert "[Rom-Com] cute couple clip" in first["html"]                  # in-world caption (stub LLM)
    assert "youtube.com/shorts/" in first["html"]                         # attribution link
    second = c.get("/reels/more", params={"seen": ",".join(got)}).json()
    got2 = re.findall(r'data-vid="([^"]+)"', second["html"])
    assert got2 and not set(got2) & set(got)                              # nothing seen is repeated
    rid = re.search(r'data-id="(\d+)"', first["html"]).group(1)
    assert TestClient(app).post(f"/reels/{rid}/report").status_code == 401   # login required
    assert c.post(f"/reels/{rid}/report").json() == {"ok": True}
    after = c.get("/reels/more", params={"seen": ""}).json()["html"]
    hidden_vid = re.search(rf'data-vid="([^"]+)" data-id="{rid}"', first["html"]).group(1)
    assert f'data-vid="{hidden_vid}"' not in after                         # reported video gone


def test_activities_panel_everywhere():
    """Panel order: Feed, Messages, then the activities. Feed/Reels/Messages/Log out/New post/
    Edit profile are plain English in every world; game names stay themed."""
    from markupsafe import escape
    from app.ui_strings import UI
    c = make_client("panel_user", "fantasy")
    feed = c.get("/").text
    panel = feed[feed.index('class="activities"'):feed.index("</aside>")]
    assert 'class="act on" href="/"' in panel
    order = [panel.index(x) for x in ('href="/"', 'href="/messages"', 'href="/reels"', 'href="/words"')]
    assert order == sorted(order)
    for word in (">Feed<", ">Messages<", ">Reels<"):
        assert word in panel
    assert str(escape(UI["fantasy"]["act_words"])) in panel                     # still themed: Dragonle
    assert ">+ New post<" in feed and ">Log out<" in feed


def test_reels_skip_mostly_non_latin_titles(monkeypatch):
    from sqlmodel import Session, select
    from app.db import ReelVideo, engine
    from app import reels
    assert reels.mostly_latin("Café crème brûlée in Zürich 😍 #shorts")
    assert not reels.mostly_latin("Astronaut Space से धरती पर लौटने के बाद चल क्यों नही पाते")
    vids = [{"id": "latinOk01", "secs": 30, "title": "How astronauts sleep in space"},
            {"id": "hindiNo01", "secs": 30, "title": "अंतरिक्ष में एस्ट्रोनॉट की जिंदगी कैसी होती है"}]
    reels_mod, _ = _reels_env(monkeypatch, vids)
    with Session(engine) as s:
        reels_mod.refill(s, "scifi")
        ids = set(s.exec(select(ReelVideo.video_id).where(ReelVideo.theme == "scifi")).all())
    assert "latinOk01" in ids and "hindiNo01" not in ids


def test_every_third_party_import_is_in_requirements():
    """Regression guard: app/reels.py imported httpx, which was only installed locally (dev deps),
    so production crashed on import. Every third-party module the app imports must come from
    requirements.txt (directly, or as a documented dependency of something listed there)."""
    import ast, pathlib, re, sys
    root = pathlib.Path(__file__).parents[1]
    reqs = {re.split(r"[<>=\[ ]", line.strip())[0].lower()
            for line in (root / "requirements.txt").read_text().splitlines() if line.strip() and not line.startswith("#")}
    module_to_req = {"fastapi": "fastapi", "starlette": "fastapi", "uvicorn": "uvicorn", "jinja2": "jinja2",
                     "markupsafe": "jinja2", "multipart": "python-multipart", "itsdangerous": "itsdangerous",
                     "sqlmodel": "sqlmodel", "sqlalchemy": "sqlmodel", "psycopg": "psycopg", "bcrypt": "bcrypt",
                     "openai": "openai", "httpx": "httpx", "dotenv": "python-dotenv", "pydantic": "fastapi",
                     "web3": "web3", "eth_account": "web3", "PIL": "pillow"}
    stdlib = set(sys.stdlib_module_names)
    missing = set()
    for py in (root / "app").glob("*.py"):
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module] if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 else []
            for n in names:
                top = n.split(".")[0]
                if top in stdlib or top == "app":
                    continue
                req = module_to_req.get(top)
                if req is None or req not in reqs:
                    missing.add(f"{py.name}: {top}")
    assert not missing, f"imported but not guaranteed by requirements.txt: {sorted(missing)}"


# ---------------------------------------------------------------- word game

def test_word_scoring_handles_repeated_letters():
    from app.wordgame import score
    assert score("robot", "robot") == ["hit"] * 5
    assert score("floor", "robot") == ["miss", "miss", "near", "hit", "near"]   # o: one hit + one near; r: near
    assert score("ooooo", "robot") == ["miss", "hit", "miss", "hit", "miss"]     # only two o's in the answer
    assert score("sassy", "glass") == ["near", "near", "miss", "hit", "miss"]   # 4th s is the exact match
    assert score("abcde", "fghij") == ["miss"] * 5


def test_every_answer_is_valid_and_4_to_7_letters():
    from app.themes import THEMES
    from app.wordgame import is_valid_word
    from app.wordlists import answers
    for theme in THEMES:
        words = answers(theme)
        assert len(words) >= 50, theme
        for w in words:
            assert 4 <= len(w) <= 7 and w.isascii() and w.isalpha() and w.islower(), (theme, w)
            assert is_valid_word(w, theme), (theme, w)


def _force_answer(username_or_anon_filter, answer):
    from sqlmodel import Session, select
    from app.db import User, WordGame, engine
    with Session(engine) as s:
        uid = s.exec(select(User.id).where(User.username == username_or_anon_filter)).one()
        g = s.exec(select(WordGame).where(WordGame.user_id == uid).order_by(WordGame.id.desc())).first()
        g.answer, g.guesses, g.status = answer, "", "playing"
        s.add(g); s.commit()


def test_word_game_win_flow_and_answer_secrecy():
    from app.ui_strings import UI
    c = make_client("wg_winner", "pirate")
    page = c.get("/words").text
    from markupsafe import escape
    assert str(escape(UI["pirate"]["act_words"])) in page and 'class="act on" href="/words"' in page
    _force_answer("wg_winner", "parrot")
    page = c.get("/words").text
    assert "parrot" not in page.lower().replace("parrot post", "")                 # answer not in the page
    r = c.post("/words/guess", json={"guess": "carrot"}).json()
    assert r["ok"] and r["result"] == ["miss", "hit", "hit", "hit", "hit", "hit"] and r["answer"] is None
    assert r["status"] == "playing" and r["keys"]["c"] == "miss" and r["keys"]["r"] == "hit"
    r = c.post("/words/guess", json={"guess": "PARROT"}).json()
    assert r["ok"] and r["status"] == "won" and r["answer"] == "parrot"
    r = c.post("/words/guess", json={"guess": "carrot"})
    assert r.status_code == 400 and r.json()["code"] == "words_over"
    assert c.post("/words/new", headers={"X-Requested-With": "fetch"}).json()["status"] == "playing"


def test_word_game_rejects_bad_guesses_and_loses_after_six():
    c = make_client("wg_loser", "caveman")
    c.get("/words")
    _force_answer("wg_loser", "mammoth")
    for bad, code in (("mamm", "words_wrong_length"), ("mamm0th", "words_not_word"), ("zzzzzzz", "words_not_word")):
        r = c.post("/words/guess", json={"guess": bad})
        assert r.status_code == 400 and r.json()["code"] == code, bad
    assert c.post("/words/guess", json={"guess": "chimney"}).json()["ok"]
    assert c.post("/words/guess", json={"guess": "chimney"}).json()["code"] == "words_already"
    for w in ("cabbage", "balloon", "kitchen", "pancake"):
        assert c.post("/words/guess", json={"guess": w}).json()["status"] == "playing"
    r = c.post("/words/guess", json={"guess": "teacher"}).json()
    assert r["status"] == "lost" and r["answer"] == "mammoth"


def test_word_game_themed_answers_and_unlimited_rounds():
    from app.wordlists import answers
    c = make_client("wg_many", "romcom")
    seen = set()
    for _ in range(8):
        b = c.post("/words/new", headers={"X-Requested-With": "fetch"}).json()
        assert b["status"] == "playing" and b["answer"] is None and 4 <= b["length"] <= 7
        from sqlmodel import Session, select
        from app.db import User, WordGame, engine
        with Session(engine) as s:
            uid = s.exec(select(User.id).where(User.username == "wg_many")).one()
            ans = s.exec(select(WordGame.answer).where(WordGame.user_id == uid).order_by(WordGame.id.desc())).first()
        assert ans in answers("romcom")
        seen.add(ans)
    assert len(seen) == 8                                    # recent answers aren't repeated


def test_word_game_anonymous_players_are_isolated():
    """Logged-out visitors each get their own round (via a key in their signed session), and a
    guess only ever touches the guesser's own round."""
    from sqlmodel import Session, select
    from app.db import WordGame, engine
    from app.wordgame import DICTIONARY

    def newest_anon_game():
        with Session(engine) as s:
            return s.exec(select(WordGame).where(WordGame.user_id.is_(None)).order_by(WordGame.id.desc())).first()

    a, b = TestClient(app), TestClient(app)
    assert a.get("/words").status_code == 200
    ga = newest_anon_game()
    assert b.get("/words").status_code == 200
    gb = newest_anon_game()
    assert ga.id != gb.id and ga.anon_key and gb.anon_key and ga.anon_key != gb.anon_key
    word = next(w for w in sorted(DICTIONARY) if len(w) == len(ga.answer) and w != ga.answer)
    assert a.post("/words/guess", json={"guess": word}).json()["ok"]
    with Session(engine) as s:
        assert s.get(WordGame, ga.id).guesses == word           # A's round got A's guess
        assert s.get(WordGame, gb.id).guesses == ""             # B's round untouched
    assert a.get("/words").status_code == 200 and newest_anon_game().id == gb.id   # A resumes, no new round


# ---------------------------------------------------------------- stats

def _play_round(c, username, answer, guesses):
    """Start a round, force its answer, and play the given guesses."""
    c.post("/words/new", headers={"X-Requested-With": "fetch"})
    _force_answer(username, answer)
    last = None
    for g in guesses:
        last = c.post("/words/guess", json={"guess": g}).json()
    return last


def test_word_stats_streaks_and_distribution():
    from sqlmodel import Session, select
    from app import stats
    from app.db import User, engine
    c = make_client("stats_player", "pirate")
    _play_round(c, "stats_player", "parrot", ["parrot"])                        # win in 1
    r = _play_round(c, "stats_player", "anchor", ["carrot", "anchor"])          # win in 2
    assert r["streak"] == 2 and r["best_streak"] == 2                           # shown at end of round
    _play_round(c, "stats_player", "cannon", ["carrot", "parrot", "barrel", "bottle", "button", "basket"])  # loss
    _play_round(c, "stats_player", "galleon", ["galleon"])                      # win in 1
    _play_round(c, "stats_player", "kraken", ["carrot"])                        # guessed, then...
    c.post("/words/new", headers={"X-Requested-With": "fetch"})                  # ...abandoned = loss
    c.post("/words/new", headers={"X-Requested-With": "fetch"})                  # untouched round = skipped
    _play_round(c, "stats_player", "plank", ["plank"])                          # win
    with Session(engine) as s:
        uid = s.exec(select(User.id).where(User.username == "stats_player")).one()
        ws = stats.word_stats(s, uid)
    assert ws["played"] == 6 and ws["won"] == 4 and ws["win_pct"] == 67
    assert ws["current_streak"] == 1 and ws["best_streak"] == 2
    assert {d["guesses"]: d["count"] for d in ws["distribution"]} == {1: 3, 2: 1, 3: 0, 4: 0, 5: 0, 6: 0}


def test_reels_stats_recording_and_clamps():
    from app import stats
    c = make_client("stats_scroller", "scifi")
    assert TestClient(app).post("/reels/stats", content=b'{"watched": 3, "px": 1000}').status_code == 401
    assert c.post("/reels/stats", content=b'{"watched": 3, "px": 9600}').json() == {"ok": True, "watched": 3, "coins_earned": 2}
    assert c.post("/reels/stats", content=b'{"watched": 99999, "px": -5}').json()["watched"] == 3 + stats.MAX_WATCHED_PER_REPORT
    assert c.post("/reels/stats", content=b'not json').status_code == 400
    page = c.get("/u/stats_scroller/stats").text
    assert ">103<" in page and "2.5 m" in page                                # 9600 css px = 100 in = 2.54 m


def test_stats_tab_renders_for_anyone_with_tabs():
    from app.ui_strings import UI
    from markupsafe import escape
    owner = make_client("stats_owner", "victorian")
    viewer = make_client("stats_viewer", "caveman")
    _play_round(owner, "stats_owner", "bonnet", ["bonnet"])
    page = viewer.get("/u/stats_owner/stats").text                             # shown in the VIEWER's world
    assert str(escape(UI["caveman"]["stats_tab"])) in page and str(escape(UI["caveman"]["stats_no_reels"])) in page
    assert 'class="profile-tab on" href="/u/stats_owner/stats"' in page
    assert 'href="/u/stats_owner/stats"' in viewer.get("/u/stats_owner").text
    assert viewer.get("/u/nobody_at_all/stats").status_code == 404
    assert TestClient(app).get("/u/stats_owner/stats").status_code == 200        # public, like profiles


# ---------------------------------------------------------------- $LARPIV coins

def _uid(username):
    from sqlmodel import Session, select
    from app.db import User, engine
    with Session(engine) as s:
        return s.exec(select(User.id).where(User.username == username)).one()


def test_coins_paid_for_wins_by_guess_count_and_only_once():
    from sqlmodel import Session
    from app import coins
    from app.db import engine
    c = make_client("coin_winner", "pirate")
    r = _play_round(c, "coin_winner", "parrot", ["parrot"])
    assert r["coins_earned"] == 35 and r["balance"] == 35                 # 1-guess win
    r = _play_round(c, "coin_winner", "anchor", ["carrot", "anchor"])
    assert r["coins_earned"] == 30 and r["balance"] == 65                 # 2-guess win
    r = _play_round(c, "coin_winner", "cannon", ["carrot", "parrot", "barrel", "bottle", "button", "basket"])
    assert r["status"] == "lost" and r.get("coins_earned") == 0           # losses pay nothing
    assert 'data-coin-balance>65<' in c.get("/").text                     # top-bar chip
    from sqlmodel import select
    from app.db import WordGame
    with Session(engine) as s:
        g = s.exec(select(WordGame).where(WordGame.user_id == _uid("coin_winner"), WordGame.status == "won")).first()
        assert coins.award_word_win(s, g) == (0, False)                   # idempotent: never paid twice
        assert coins.balance(s, _uid("coin_winner")) == 65


def test_coins_daily_cap_and_logged_out_earn_nothing():
    from sqlmodel import Session
    from app import coins
    from app.db import CoinTx, engine
    c = make_client("coin_capped", "scifi")
    with Session(engine) as s:
        s.add(CoinTx(user_id=_uid("coin_capped"), amount=coins.DAILY_CAP - 5, reason="word_win", ref="test:cap"))
        s.commit()
    r = _play_round(c, "coin_capped", "plasma", ["plasma"])
    assert r["coins_earned"] == 5 and r["coins_capped"] is True             # only up to the cap
    r = _play_round(c, "coin_capped", "rocket", ["rocket"])
    assert r["coins_earned"] == 0 and r["coins_capped"] is True
    anon = TestClient(app)
    anon.get("/words")
    from sqlmodel import select
    from app.db import WordGame
    with Session(engine) as s:
        g = s.exec(select(WordGame).where(WordGame.user_id.is_(None)).order_by(WordGame.id.desc())).first()
        g.answer = "dragon"; s.add(g); s.commit()
    r = anon.post("/words/guess", json={"guess": "dragon"}).json()
    assert r["status"] == "won" and "coins_earned" not in r and "balance" not in r


def test_wallet_linking_validation():
    c = make_client("coin_wallet", "victorian")
    assert c.post("/settings/wallet", data={"address": "0x123"}).status_code == 400
    good = "0x52908400098527886e0f7030069857d2e4169ee7"
    r = c.post("/settings/wallet", data={"address": good}, follow_redirects=False)
    assert r.status_code == 303
    page = c.get("/u/coin_wallet/stats").text
    assert "0x5290…9EE7" in page or "0x5290" in page                       # stored checksummed, shown shortened
    c.post("/settings/wallet", data={"address": ""})
    assert "sepolia.basescan.org/address" not in c.get("/u/coin_wallet/stats").text


def test_bridge_partial_amount(monkeypatch):
    from sqlmodel import Session
    from app import chain, coins
    from app.db import CoinTx, engine
    minted = []
    monkeypatch.setattr(chain, "configured", lambda: True)
    monkeypatch.setattr(chain, "mint", lambda to, amt: minted.append(amt) or "0xpart")
    c = make_client("coin_partial", "pirate")
    c.post("/settings/wallet", data={"address": "0x" + "ab" * 20})
    with Session(engine) as s:
        s.add(CoinTx(user_id=_uid("coin_partial"), amount=50, reason="word_win", ref="test:partial")); s.commit()
    assert "too_much" in c.post("/coins/bridge", data={"amount": "51"}, follow_redirects=False).headers["location"]
    assert "bridge=low" in c.post("/coins/bridge", data={"amount": "5"}, follow_redirects=False).headers["location"]
    assert "bridge=low" in c.post("/coins/bridge", data={"amount": "abc"}, follow_redirects=False).headers["location"]
    assert "bridge=done" in c.post("/coins/bridge", data={"amount": "20"}, follow_redirects=False).headers["location"]
    with Session(engine) as s:
        assert minted == [20] and coins.balance(s, _uid("coin_partial")) == 30
    page = c.get("/u/coin_partial/stats").text
    assert 'name="amount"' in page and 'max="30"' in page


def test_bridge_mints_debits_and_respects_limits(monkeypatch):
    from sqlmodel import Session
    from app import chain, coins
    from app.db import CoinTx, engine
    minted = []
    monkeypatch.setattr(chain, "configured", lambda: True)
    monkeypatch.setattr(chain, "mint", lambda to, amount: minted.append((to, amount)) or "0xabc123")
    c = make_client("coin_bridger", "fantasy")
    assert "bridge=off" in c.post("/coins/bridge", follow_redirects=False).headers["location"]   # no wallet yet
    c.post("/settings/wallet", data={"address": "0x52908400098527886e0f7030069857d2e4169ee7"})
    assert "bridge=low" in c.post("/coins/bridge", follow_redirects=False).headers["location"]   # balance 0
    with Session(engine) as s:
        s.add(CoinTx(user_id=_uid("coin_bridger"), amount=40, reason="word_win", ref="test:bridge"))
        s.commit()
    loc = c.post("/coins/bridge", follow_redirects=False).headers["location"]
    assert "bridge=done" in loc and "tx=0xabc123" in loc
    assert minted == [(chain.checksum("0x52908400098527886e0f7030069857d2e4169ee7"), 40)]   # whole balance, to the linked wallet
    with Session(engine) as s:
        assert coins.balance(s, _uid("coin_bridger")) == 0                   # debited
    with Session(engine) as s:
        s.add(CoinTx(user_id=_uid("coin_bridger"), amount=20, reason="word_win", ref="test:bridge2"))
        s.commit()
    assert "bridge=wait" in c.post("/coins/bridge", follow_redirects=False).headers["location"]  # cooldown
    assert len(minted) == 1
    page = c.get("/u/coin_bridger/stats").text
    assert "sepolia.basescan.org/tx/0xabc123" in page                       # tx shown in history


def test_bridge_failure_keeps_coins(monkeypatch):
    from sqlmodel import Session
    from app import chain, coins
    from app.db import CoinTx, engine
    monkeypatch.setattr(chain, "configured", lambda: True)

    def broken(to, amount):
        raise chain.ChainError("rpc down")

    monkeypatch.setattr(chain, "mint", broken)
    c = make_client("coin_bridge_fail", "caveman")
    c.post("/settings/wallet", data={"address": "0x52908400098527886e0f7030069857d2e4169ee7"})
    with Session(engine) as s:
        s.add(CoinTx(user_id=_uid("coin_bridge_fail"), amount=50, reason="word_win", ref="test:bf"))
        s.commit()
    assert "bridge=error" in c.post("/coins/bridge", follow_redirects=False).headers["location"]
    with Session(engine) as s:
        assert coins.balance(s, _uid("coin_bridge_fail")) == 50              # nothing lost
    monkeypatch.setattr(chain, "mint", lambda to, amount: "0xdef")
    assert "bridge=done" in c.post("/coins/bridge", follow_redirects=False).headers["location"]  # cooldown was released


def test_chain_guardrail_refuses_non_testnet(monkeypatch):
    """Even if BASE_SEPOLIA_RPC is pointed at a mainnet by mistake, nothing can be minted."""
    import web3 as web3mod
    from app import chain

    class FakeEth:
        chain_id = 8453  # Base MAINNET

    class FakeWeb3:
        HTTPProvider = staticmethod(lambda *a, **k: None)

        def __init__(self, provider):
            self.eth = FakeEth()

    monkeypatch.setattr(web3mod, "Web3", FakeWeb3)
    with pytest.raises(chain.ChainError, match="testnet-only"):
        chain.web3()
    monkeypatch.setenv("TESTNET_MINTER_KEY", "0x" + "11" * 32)
    monkeypatch.setenv("LARPIV_TOKEN_ADDRESS", "0x52908400098527886e0f7030069857d2e4169ee7")
    with pytest.raises(chain.ChainError, match="testnet-only"):
        chain.mint("0x52908400098527886e0f7030069857d2e4169ee7", 5)


# ---------------------------------------------------------------- friends

def test_friend_request_accept_decline_cancel_and_remove():
    a = make_client("fr_alice", "pirate")
    b = make_client("fr_bob", "caveman")
    c = make_client("fr_carol", "pirate")
    assert "+ Add friend" in a.get("/u/fr_bob").text
    a.post("/friends/request/fr_bob", data={"next": "/u/fr_bob"})
    assert "Requested" in a.get("/u/fr_bob").text
    assert "Friend requests" in b.get("/").text and "Accept" in b.get("/u/fr_alice").text   # B sees it
    b.post("/friends/accept/fr_alice")
    assert "Friends ✓" in a.get("/u/fr_bob").text and "Friends ✓" in b.get("/u/fr_alice").text
    prof = c.get("/u/fr_alice").text                                   # visible friends list on profiles
    assert 'href="/u/fr_bob"' in prof[prof.index("profile-friends"):]
    # decline + cancel
    c.post("/friends/request/fr_bob")
    b.post("/friends/decline/fr_carol")
    assert "+ Add friend" in c.get("/u/fr_bob").text
    c.post("/friends/request/fr_alice"); c.post("/friends/decline/fr_alice")      # cancel own request
    assert "+ Add friend" in c.get("/u/fr_alice").text
    # mutual requests auto-accept
    c.post("/friends/request/fr_bob"); b.post("/friends/request/fr_carol")
    assert "Friends ✓" in c.get("/u/fr_bob").text
    # remove needs the confirmation page, then a POST
    page = a.get("/friends/remove/fr_bob?next=/u/fr_bob").text
    assert "Are you sure?" in page and 'action="/friends/remove/fr_bob"' in page
    assert "Friends ✓" in a.get("/u/fr_bob").text                      # GET alone removes nothing
    r = a.post("/friends/remove/fr_bob", data={"next": "//evil.example"}, follow_redirects=False)
    assert r.headers["location"] == "/u/fr_bob"                         # no open redirect
    assert "+ Add friend" in a.get("/u/fr_bob").text
    assert a.post("/friends/request/fr_alice", follow_redirects=False).status_code == 303   # self: no-op
    assert "Friends ✓" not in a.get("/u/fr_alice").text


def test_friend_suggestions_dm_partners_then_same_world():
    from app import friends
    from sqlmodel import Session, select
    from app.db import User, engine
    me = make_client("sg_me", "victorian")
    make_client("sg_same", "victorian")
    make_client("sg_other", "scifi")
    me.post("/messages/with/sg_other", data={"body": "hello"})          # DM partner in another world
    with Session(engine) as s:
        u = s.exec(select(User).where(User.username == "sg_me")).one()
        sug = friends.suggestions(s, u)
    names = [x["user"].username for x in sug]
    assert names[0] == "sg_other" and sug[0]["why"] == "dm"            # DMs first
    assert "sg_same" in names and all(x["user"].theme == "victorian" for x in sug if x["why"] == "world")
    assert "sg_me" not in names
    page = me.get("/").text
    panel = page[page.index('class="friends-panel"'):]
    assert "Suggested Friends" in panel and "🚀 Sci-Fi" in panel and "You've messaged" in panel
    assert me.get("/friends").status_code == 200 and "Suggested Friends" in me.get("/friends").text
    me.post("/friends/request/sg_other")
    with Session(engine) as s:
        u = s.exec(select(User).where(User.username == "sg_me")).one()
        assert "sg_other" not in [x["user"].username for x in friends.suggestions(s, u)]   # pending: not suggested


def test_comments_sort_top_by_default_and_new():
    a = make_client("cs_author", "pirate"); b = make_client("cs_voter", "pirate")
    url = a.post("/submit", data={"title": "Sort me"}, follow_redirects=False).headers["location"]
    for body in ("first comment", "second comment", "third comment"):
        a.post(f"{url}/comment", data={"body": body})
    from sqlmodel import Session, select
    from app.db import Comment, engine
    with Session(engine) as s:
        ids = {c.original_body: c.id for c in s.exec(select(Comment).where(Comment.original_body.like("% comment")))}
    b.post("/vote", json={"type": "comment", "id": ids["second comment"], "value": 1})
    order = lambda page: sorted(("first", "second", "third"), key=lambda w: page.index(f"] {w} comment"))
    top = a.get(url).text
    assert order(top) == ["second", "first", "third"] and 'class="active">Top' in top.replace("\n", "")   # default: most votes, then oldest
    assert order(a.get(url + "?sort=new").text) == ["third", "second", "first"]                            # newest first
    assert order(a.get(url + "?sort=bogus").text) == ["second", "first", "third"]
