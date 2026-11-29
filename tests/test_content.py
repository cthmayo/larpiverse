"""Editing/deleting posts and comments, reply notifications, and search."""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from tests.test_basic import make_client
from app.db import Comment, CommentTranslation, Notification, Post, PostTranslation, engine
from app.main import app


def _post(c, title, body=""):
    r = c.post("/submit", data={"title": title, "body": body}, follow_redirects=False)
    return int(r.headers["location"].split("/p/")[1])


def _comment(c, pid, body, parent=None):
    data = {"body": body}
    if parent:
        data["parent_id"] = str(parent)
    r = c.post(f"/p/{pid}/comment", data=data, follow_redirects=False)
    return int(r.headers["location"].split("#c")[1])


def _age(model, item_id, **delta):
    with Session(engine) as s:
        row = s.get(model, item_id)
        row.created_at = datetime.now(timezone.utc) - timedelta(**delta)
        s.add(row); s.commit()


def test_edit_post_rules_and_retranslation():
    a, b = make_client("ed_author", "pirate"), make_client("ed_other", "scifi")
    pid = _post(a, "Fixed title", "first text")
    assert b.get(f"/p/{pid}/edit").status_code == 403
    assert b.post(f"/p/{pid}/edit", data={"body": "hacked"}).status_code == 403
    a.post(f"/p/{pid}/edit", data={"body": "second text", "title": "New title?"})
    page = a.get(f"/p/{pid}").text
    assert "second text" in page and ">edited<" not in page                # within the 3-minute grace
    with Session(engine) as s:
        p = s.get(Post, pid)
        assert p.original_title == "Fixed title"                            # titles can't change
        trs = s.exec(select(PostTranslation).where(PostTranslation.post_id == pid)).all()
        assert trs and all("second text" in t.body for t in trs)           # every world rewritten
    _age(Post, pid, minutes=10)
    a.post(f"/p/{pid}/edit", data={"body": "third text"})
    assert ">edited<" in b.get(f"/p/{pid}").text
    _age(Post, pid, days=181)                                              # archived, like Reddit
    assert a.get(f"/p/{pid}/edit").status_code == 403
    assert a.post(f"/p/{pid}/delete").status_code == 403
    assert f"/p/{pid}/edit" not in a.get(f"/p/{pid}").text               # links hidden once locked


def test_edit_comment():
    a = make_client("ced_a", "romcom")
    pid = _post(a, "A post")
    cid = _comment(a, pid, "old comment")
    assert make_client("ced_b", "pirate").post(f"/c/{cid}/edit", data={"body": "x"}).status_code == 403
    assert a.post(f"/c/{cid}/edit", data={"body": ""}).status_code == 400
    a.post(f"/c/{cid}/edit", data={"body": "new comment"})
    with Session(engine) as s:
        assert s.get(Comment, cid).original_body == "new comment"
        assert all("new comment" in t.body for t in s.exec(select(CommentTranslation).where(CommentTranslation.comment_id == cid)))


def test_delete_post_keeps_comments_and_leaves_feed_and_search():
    a, b = make_client("del_a", "caveman"), make_client("del_b", "caveman")
    pid = _post(a, "Zebrafinch announcement", "secret body words")
    _comment(b, pid, "still here comment")
    assert "Are you sure?" in a.get(f"/p/{pid}/delete").text           # GET only confirms
    assert "Zebrafinch" in b.get("/search?q=zebrafinch").text
    a.post(f"/p/{pid}/delete")
    page = b.get(f"/p/{pid}").text
    assert "Zebrafinch" in page and "secret body words" not in page and "[deleted]" in page
    assert "still here comment" in page and "del_a" not in page.split("comments")[0].split("<article")[1]
    assert f"/p/{pid}\"" not in b.get("/").text
    assert "Zebrafinch" not in b.get("/search?q=zebrafinch").text
    assert "Zebrafinch" not in b.get("/u/del_a").text


def test_delete_comment_with_and_without_replies():
    a, b = make_client("dc_a", "fantasy"), make_client("dc_b", "fantasy")
    pid = _post(a, "Thread")
    parent = _comment(a, pid, "parent words")
    _comment(b, pid, "child words", parent=parent)
    lone = _comment(a, pid, "lonely words")
    a.post(f"/c/{parent}/delete"); a.post(f"/c/{lone}/delete")
    page = b.get(f"/p/{pid}").text
    assert "parent words" not in page and "[deleted]" in page and "child words" in page
    assert "lonely words" not in page and f'id="c{lone}"' not in page


def test_reply_notifications():
    a, b = make_client("nt_a", "pirate"), make_client("nt_b", "scifi")
    pid = _post(a, "Notify me")
    _comment(a, pid, "my own comment")                                   # self: no notification
    assert a.get("/messages/unread").json()["notifications"] == 0
    cid = _comment(b, pid, "hello there")                                 # reply to post -> a
    assert a.get("/messages/unread").json()["notifications"] == 1
    _comment(a, pid, "thanks!", parent=cid)                               # reply to comment -> b
    with Session(engine) as s:
        kinds = {(n.kind, n.user_id) for n in s.exec(select(Notification))}
    assert any(k == "comment_reply" for k, _ in kinds)
    page = a.get("/notifications").text
    assert "nt_b" in page and "replied to your post" in page and f"/p/{pid}#c{cid}" in page
    assert a.get("/messages/unread").json()["notifications"] == 0        # opening marks them read
    assert "replied to your comment" in b.get("/notifications").text


def test_search_edge_cases():
    c = make_client("srch", "victorian")
    _post(c, "100% genuine teapot_collection", "")
    assert "teapot" in c.get("/search?q=100%25").text
    assert "1 result" in c.get("/search?q=teapot_").text
    assert "0 results" in c.get("/search?q=%25%25%25%25zz").text
    assert "results for" not in c.get("/search?q=").text
    # matches the viewer's world version too (stub tags titles with [Victorian])
    assert "teapot" in c.get("/search?q=%5BVictorian%5D").text
    assert TestClient(app).get("/search?q=teapot").status_code == 200    # logged-out works


def test_each_world_has_its_own_tab_icon():
    from pathlib import Path
    from app.themes import THEMES
    root = Path(__file__).parents[1] / "app" / "static" / "favicons"
    for t in THEMES:
        assert (root / f"{t}.png").exists() and (root / f"{t}-180.png").exists()
    page = make_client("fav_pirate", "pirate").get("/").text
    assert "favicons/pirate.png" in page and "favicons/pirate-180.png" in page
    r = TestClient(app).get("/favicon.ico")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"


FETCH = {"X-Requested-With": "fetch"}


def test_account_search_top_k_ordering_and_buttons():
    me = make_client("finder", "pirate")
    for n in ("qzannabel", "qzanna", "joqzanna", "bob_qzanna"):
        make_client(n, "scifi")
    for i in range(10):
        make_client(f"qzanna_fan{i}", "romcom")
    r = me.get("/users/search?q=QZANNA&next=/", headers=FETCH).json()
    html = r["html"]
    assert r["count"] == 8                                                      # top k
    names = [chunk.split('"')[0] for chunk in html.split('class="friend-name" title="')[1:]]
    assert names[0] == "qzanna" and names[1] == "qzannabel"                    # exact, then prefix (shortest first)
    assert "+ Add friend" in html
    assert me.get("/users/search?q=finder", headers=FETCH).json()["count"] == 0  # never yourself
    assert me.get("/users/search?q=%25", headers=FETCH).json()["count"] == 0     # % is literal
    assert "qzannabel" in me.get("/friends?q=qzanna").text                     # no-JS fallback
    assert 'data-user-search' in me.get("/").text                              # box in the panel


def test_inbox_preview_backfilled_after_switching_world(monkeypatch):
    from app import llm
    alice, bob = make_client("pv_alice", "pirate"), make_client("pv_bobby", "scifi")
    alice.post("/messages/with/pv_bobby", data={"body": "Fancy a coffee?"})
    bob.post("/settings", data={"theme": "romcom"})                           # bob switches world
    calls = []
    real = llm.translate_previews_batch
    def spy(items, theme):
        calls.append((theme, [t for _, t in items]))
        return real(items, theme)
    monkeypatch.setattr(llm, "translate_previews_batch", spy)
    inbox = bob.get("/messages").text
    assert calls == [("romcom", ["Fancy a coffee?"])]
    assert "[Rom-Com] Fancy a coffee?" in inbox                                # stub tags the new world
    bob.get("/messages")
    assert len(calls) == 1                                                     # cached, no second call


def test_thread_shows_new_world_after_switch():
    a, b = make_client("pv_ann", "pirate"), make_client("pv_ben", "scifi")
    a.post("/messages/with/pv_ben", data={"body": "See you at the docks"})
    b.post("/settings", data={"theme": "victorian"})
    conv = b.get("/messages").text.split('href="/messages/')[1].split('"')[0]
    assert "[Victorian] See you at the docks" in b.get(f"/messages/{conv}").text


def test_stats_world_filter():
    from sqlmodel import Session as S
    from app.db import IllionRound, User, WordGame
    c = make_client("statfilter", "pirate")
    with S(engine) as s:
        uid = s.exec(select(User.id).where(User.username == "statfilter")).one()
        s.add(WordGame(user_id=uid, theme="pirate", answer="kraken", guesses="kraken", status="won"))
        s.add(WordGame(user_id=uid, theme="romcom", answer="kisses", guesses="hearts,kisses", status="won"))
        s.add(WordGame(user_id=uid, theme="romcom", answer="flirty", guesses="a,b,c,d,e,f", status="lost"))
        s.add(IllionRound(user_id=uid, theme="scifi", prompts="s_planet", status="done", score=420))
        s.commit()
    def tiles(page):  # first number in each game card's tile row
        return [chunk.split("<strong>")[1].split("<")[0] for chunk in page.split('<ul class="stat-tiles">')[1:]]
    allw = c.get("/u/statfilter/stats").text
    assert "🌍 All worlds" in allw and 'aria-current="true">🌍 All worlds' in allw
    assert tiles(allw)[-2:] == ["3", "1"]                                     # 3 word rounds, 1 illion round
    rom = c.get("/u/statfilter/stats?world=romcom").text
    assert tiles(rom)[-1] == "2" and "No rarity rounds yet." in rom and "💘 Rom-Com" in rom
    sci = c.get("/u/statfilter/stats?world=scifi").text
    games = sci.split('id="games"')[1]                                          # just the two game cards
    assert "1 / 1" not in games and tiles(games) == ["1"] and "420" in games  # no word rounds there; 1 illion round
    assert "Crushle" in rom.split('id="games"')[1] and "Crushillion" in rom.split('id="games"')[1]   # that world's names
    assert "____le" not in rom.split('id="games"')[1]
    games_all = allw.split('id="games"')[1]
    assert "____le" in games_all and "____illion" in games_all and "Piratle" not in games_all
    assert c.get("/u/statfilter/stats?world=nonsense").status_code == 200      # unknown -> all worlds



def test_treasury_labels_keep_the_world_they_were_earned_in():
    from app.db import CoinTx, IllionRound, User, WordGame
    c = make_client("tithe_tester", "pirate")
    with Session(engine) as s:
        uid = s.exec(select(User.id).where(User.username == "tithe_tester")).one()
        g = WordGame(user_id=uid, theme="fantasy", answer="dragon", guesses="dragon", status="won")
        r = IllionRound(user_id=uid, theme="fantasy", prompts="f_creature", status="done", score=300)
        s.add(g); s.add(r); s.commit(); s.refresh(g); s.refresh(r)
        s.add(CoinTx(user_id=uid, amount=35, reason="word_win", ref=f"word:{g.id}"))
        s.add(CoinTx(user_id=uid, amount=15, reason="illion", ref=f"illion:{r.id}"))
        s.add(CoinTx(user_id=uid, amount=-50, reason="badge", ref=f"badge:{uid}:romcom_letter", detail="romcom_letter"))
        s.add(CoinTx(user_id=uid, amount=10, reason="daily", ref=f"daily:{uid}:test"))
        s.commit()
    page = c.get("/u/tithe_tester/stats").text                               # viewer is in the PIRATE world
    assert "Dragonillion flight" in page and "Dragonle: Solved a rune riddle" in page
    assert "Treated yourself: Love Letter" in page                            # badge: its own world (rom-com)
    assert "Daily plunder" in page                                            # bonus: viewer's world
    assert "Piratillion dive" not in page
