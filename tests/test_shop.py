"""Shop, badge case, and the daily / first-post / reels bonuses."""
from pathlib import Path

import pytest
from sqlmodel import Session, select

from tests.test_basic import make_client
from app import badges, coins
from app.db import BadgeOwned, CoinTx, User, engine
from app.themes import THEMES


def _uid(name):
    with Session(engine) as s:
        return s.exec(select(User.id).where(User.username == name)).one()


def _give(name, n, ref):
    with Session(engine) as s:
        s.add(CoinTx(user_id=_uid(name), amount=n, reason="word_win", ref=ref)); s.commit()


def _bal(name):
    with Session(engine) as s:
        return coins.balance(s, _uid(name))


def test_every_world_has_badges_with_art():
    root = Path(__file__).parents[1] / "app" / "static"
    for t in THEMES:
        items = badges.for_theme(t)
        assert 3 <= len(items) <= 4
        for b in items:
            svg = (root / b["icon"]).read_text(encoding="utf-8")
            assert "<svg" in svg and "M0 0h512v512H0z" not in svg  # background removed for the mask


def test_buy_badge_debits_once_and_shows_in_case():
    c = make_client("shopper", "pirate")
    _give("shopper", 120, "test:shop1")
    page = c.get("/shop").text
    assert "Ye Olde Trading Post" in page and "Parrot Pal" in page
    assert "one of a kind" in page and "/ 24" in page
    own, other = page.split("Sold in other worlds")
    assert "Cave Chief" not in own and "Cave Chief" in other and "/shop/buy/caveman_chief" not in page
    r = c.post("/shop/buy/pirate_parrot", follow_redirects=False)
    assert "shop_bought" in r.headers["location"]
    assert _bal("shopper") == 70
    assert "shop_owned" in c.post("/shop/buy/pirate_parrot", follow_redirects=False).headers["location"]
    assert _bal("shopper") == 70                                                    # no double charge
    assert "shop_cant_afford" in c.post("/shop/buy/pirate_kraken", follow_redirects=False).headers["location"]
    assert "shop_not_here" in c.post("/shop/buy/romcom_kiss", follow_redirects=False).headers["location"]
    assert "shop_not_here" in c.post("/shop/buy/nope", follow_redirects=False).headers["location"]
    assert _bal("shopper") == 70
    viewer = make_client("shop_viewer", "romcom")
    prof = viewer.get("/u/shopper").text
    assert "Parrot Pal" in prof and "badges/pirate_parrot.svg" in prof
    assert 'data-en="Parrot Pal · 🏴‍☠️ Pirate"' in prof                          # hover / long-press name
    stats_page = c.get("/u/shopper/stats").text
    assert "Bought a trinket: Parrot Pal" in stats_page
    assert "basescan.org/tx/pirate_parrot" not in stats_page                     # no dead explorer link
    with Session(engine) as s:
        assert len(s.exec(select(BadgeOwned).where(BadgeOwned.user_id == _uid("shopper"))).all()) == 1


def test_logged_out_shop_and_buy_redirect():
    from fastapi.testclient import TestClient
    from app.main import app
    anon = TestClient(app)
    assert "Bazaar of Wonders" in anon.get("/shop").text
    assert anon.post("/shop/buy/fantasy_potion", follow_redirects=False).headers["location"] == "/register"


@pytest.mark.daily_bonus
def test_daily_bonus_once_per_day(monkeypatch):
    c = make_client("daily_dan", "caveman")
    page = c.get("/").text
    assert _bal("daily_dan") == 10 and "NEW SUN GIFT" in page
    c.get("/"); c.get("/shop")
    assert _bal("daily_dan") == 10
    monkeypatch.setattr(coins, "today", lambda: "2099-01-01")                       # next day
    c.get("/")
    assert _bal("daily_dan") == 20


def test_first_post_bonus_once_per_day():
    c = make_client("poster_pat", "romcom")
    c.post("/submit", data={"title": "Hello", "body": "one"})
    assert _bal("poster_pat") == 15
    c.post("/submit", data={"title": "Again", "body": "two"})
    assert _bal("poster_pat") == 15


def test_reels_bonus_per_metre_with_carry_and_cap():
    c = make_client("scroller", "scifi")
    m = coins.REELS_PX_PER_COIN
    assert c.post("/reels/stats", json={"watched": 1, "px": m // 2}).json()["coins_earned"] == 0
    assert c.post("/reels/stats", json={"watched": 1, "px": m // 2 + 5}).json()["coins_earned"] == 1  # carry-over
    for _ in range(40):
        c.post("/reels/stats", json={"watched": 1, "px": 10 ** 9})                 # tampered (clamped) reports
    assert _bal("scroller") == coins.REELS_DAILY_MAX


def test_verified_sold_in_every_shop_and_tick_shows_everywhere():
    a = make_client("verify_me", "caveman")
    other = make_client("verify_viewer", "romcom")
    for theme_client in (a, other):
        page = theme_client.get("/shop").text
        assert "Get Verified" in page and 'action="/shop/buy/verified"' in page        # every world's shop
    pid = int(a.post("/submit", data={"title": "Am I official yet?"}, follow_redirects=False).headers["location"].split("/p/")[1])
    assert "verified-tick" not in other.get(f"/p/{pid}").text
    assert "shop_cant_afford" in a.post("/shop/buy/verified", follow_redirects=False).headers["location"]
    _give("verify_me", 600, "test:verify")
    assert "shop_bought" in a.post("/shop/buy/verified", follow_redirects=False).headers["location"]
    assert _bal("verify_me") == 600 + 15 - 500                                         # +15 first-post bonus
    assert "shop_owned" in a.post("/shop/buy/verified", follow_redirects=False).headers["location"]
    assert _bal("verify_me") == 115                                                     # no double charge
    # the tick follows the name around, for every viewer
    assert "verified-tick" in other.get(f"/p/{pid}").text                              # byline
    prof = other.get("/u/verify_me").text
    assert 'class="profile-name">verify_me<span class="verified-tick"' in prof
    assert "Verified ✓" not in prof.split("badge-case")[1].split("</section>")[0]     # not in the badge case
    assert "0 / 24" in a.get("/shop").text                                              # not one of the 24
    assert "Verified ✓" in a.get("/u/verify_me/stats").text                             # treasury line names it
    # switching world keeps it, and it's still sold (already owned) there
    a.post("/settings", data={"theme": "pirate"})
    assert "Verified ✓" in a.get("/shop").text
