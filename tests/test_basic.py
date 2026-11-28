import os
import tempfile

# Must be set before the app is imported.
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["LLM_API_KEY"] = ""  # use the stub translator (set before .env is loaded,
os.environ["GEMINI_API_KEY"] = ""  # which never overrides existing vars)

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

    def fake_call(prompt, model):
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

    def boom(prompt, model):
        raise RuntimeError("down")

    monkeypatch.setattr(llm, "_call_json", boom)
    with pytest.raises(llm.TranslationError, match="all models failed"):
        llm.translate_comment("hi", {})


def test_every_theme_has_every_ui_string():
    from app.ui_strings import UI, UI_EN
    for theme in THEMES:
        missing = set(UI_EN) - set(UI[theme])
        assert not missing, f"{theme} missing {missing}"
        assert all(UI[theme][k].strip() for k in UI_EN)


def test_ui_markup_escapes_and_carries_english():
    from app import ui_strings
    ui_strings.UI["pirate"]["hot"], orig = "<b>x</b>", ui_strings.UI["pirate"]["hot"]
    try:
        html = str(ui_strings.ui_markup("pirate", "hot"))
        assert "<b>" not in html and "&lt;b&gt;" in html and 'data-en="Hot"' in html
    finally:
        ui_strings.UI["pirate"]["hot"] = orig
    one = str(ui_strings.ui_count("caveman", 1))
    assert one.startswith("<span class=\"nw\">1 ") and "grunt<" in one  # number + word kept on one line
    assert "grunts" in str(ui_strings.ui_count("caveman", 3))


def test_each_world_renders_its_own_words_and_fonts():
    from app.ui_strings import UI
    for theme in THEMES:
        c = make_client(f"look_{theme}", theme)
        url = c.post("/submit", data={"title": "Look", "body": "Body text"}, follow_redirects=False).headers["location"]
        for page in (c.get("/").text, c.get(url).text):
            assert f'data-theme="{theme}"' in page
            assert UI[theme]["log_out"] in page and 'data-en="Log out"' in page
            assert THEMES[theme]["fonts"].split("&")[0] in page  # this world's Google Font is loaded
        assert UI[theme]["hot"] in c.get("/").text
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
