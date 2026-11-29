"""Facebook-style pokes between friends."""
from tests.test_basic import make_client


def _friends(a, b, a_name, b_name):
    a.post(f"/friends/request/{b_name}"); b.post(f"/friends/accept/{a_name}")


def test_poke_rules_back_and_forth_and_counts():
    a, b = make_client("poker_a", "pirate"), make_client("poker_b", "romcom")
    stranger = make_client("poker_x", "scifi")
    assert "msg=not_friends" in a.post("/pokes/poker_x", follow_redirects=False).headers["location"]
    _friends(a, b, "poker_a", "poker_b")
    page = a.get("/pokes").text
    assert "Not poked yet" in page and 'action="/pokes/poker_b"' in page
    assert "poked=poker_b" in a.post("/pokes/poker_b", follow_redirects=False).headers["location"]
    assert "msg=wait" in a.post("/pokes/poker_b", follow_redirects=False).headers["location"]   # must wait
    pa = a.get("/pokes").text.split("Waiting for them to poke back")[1].split("Not poked yet")[0]
    assert "poker_b" in pa and "👉 1" in pa
    # b sees it pending (sidebar badge + "Poked you"), pokes back
    home = b.get("/").text
    assert 'href="/pokes"' in home and 'Pokes</span><span class="badge">1<' in home
    pb = b.get("/pokes").text.split("Poked you")[1].split("Waiting for them")[0]
    assert "poker_b" not in pb and "poker_a" in pb and "Poke back" in pb
    b.post("/pokes/poker_a")
    assert "msg=wait" in b.post("/pokes/poker_a", follow_redirects=False).headers["location"]
    assert 'Pokes</span><span class="badge">' not in b.get("/").text                            # nothing pending now
    pa = a.get("/pokes").text.split("Poked you")[1].split("Waiting for them")[0]
    assert "poker_b" in pa and "👉 2" in pa                                                       # count both ways
    a.post("/pokes/poker_b")
    assert "👉 3" in b.get("/pokes").text
    assert "msg=self" in a.post("/pokes/poker_a", follow_redirects=False).headers["location"]


def test_poke_from_profile_and_logged_out():
    a, b = make_client("prof_poke_a", "caveman"), make_client("prof_poke_b", "fantasy")
    _friends(a, b, "prof_poke_a", "prof_poke_b")
    assert "👉 Poke" in a.get("/u/prof_poke_b").text
    r = a.post("/pokes/prof_poke_b", data={"next": "/u/prof_poke_b"}, follow_redirects=False)
    assert r.headers["location"].startswith("/u/prof_poke_b?poked=")
    assert "Poked · waiting" in a.get("/u/prof_poke_b").text
    assert "Poke back" in b.get("/u/prof_poke_a").text
    from fastapi.testclient import TestClient
    from app.main import app
    anon = TestClient(app)
    assert anon.get("/pokes", follow_redirects=False).headers["location"] == "/login"
    assert 'href="/pokes"' not in anon.get("/").text


def _bell(c):
    return c.get("/messages/unread").json()["notifications"]


def test_friend_request_and_accept_notifications():
    a, b = make_client("ntf_alice", "pirate"), make_client("ntf_bob", "scifi")
    a.post("/friends/request/ntf_bob")
    a.post("/friends/request/ntf_bob")                                   # repeat: no duplicate
    assert _bell(b) == 1 and _bell(a) == 0
    page = b.get("/notifications").text
    assert "ntf_alice" in page and "sent you a friend request" in page and 'href="/friends"' in page
    assert _bell(b) == 0                                                 # opening the page marks read
    b.post("/friends/accept/ntf_alice")
    assert _bell(a) == 1
    assert "accepted your friend request" in a.get("/notifications").text


def test_cancelled_request_unnotifies_and_mutual_request_counts_as_accept():
    a, b = make_client("ntf_carl", "fantasy"), make_client("ntf_dina", "caveman")
    a.post("/friends/request/ntf_dina")
    assert _bell(b) == 1
    a.post("/friends/decline/ntf_dina")                                  # a cancels the outgoing request
    assert _bell(b) == 0
    b.post("/friends/request/ntf_carl")
    a.post("/friends/request/ntf_carl".replace("ntf_carl", "ntf_dina"))  # a asks back = auto-accept
    assert "accepted your friend request" in b.get("/notifications").text


def test_poke_notifications_link_to_pokes():
    a, b = make_client("ntf_poker", "romcom"), make_client("ntf_pokee", "victorian")
    a.post("/friends/request/ntf_pokee"); b.post("/friends/accept/ntf_poker")
    b.get("/notifications")                                              # clear the friend notifications
    a.get("/notifications")
    a.post("/pokes/ntf_pokee")
    assert _bell(b) == 1
    page = b.get("/notifications").text
    assert "poked you" in page and 'href="/pokes"' in page
    b.post("/pokes/ntf_poker")
    assert _bell(a) == 1 and "poked you" in a.get("/notifications").text
