"""Shop badges: 4 per world, bought with $LARPIV and shown in the profile badge case.

Art: game-icons.net (CC BY 3.0, see CREDITS.md), saved in app/static/badges/<id>.svg with the black
background removed, so CSS can use the shape as a mask and colour it per world.
"""

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from .db import BadgeOwned, CoinTx

# (id, name, blurb, price)
_BADGES = {
    "pirate": [
        ("pirate_parrot", "Parrot Pal", "A squawking shoulder companion. Knows three swear words.", 50),
        ("pirate_flag", "Jolly Roger", "Fly the black flag and strike fear into merchant ships.", 100),
        ("pirate_map", "Treasure Map", "X marks the spot. Probably.", 200),
        ("pirate_kraken", "Kraken Tamer", "Ye looked the beast in the eye and it blinked first.", 400),
    ],
    "scifi": [
        ("scifi_raygun", "Ray Gun", "Standard-issue blaster. Set to stun, mostly.", 50),
        ("scifi_robot", "Robot Buddy", "A loyal droid unit. Beeps supportively.", 100),
        ("scifi_planet", "Ringed Planet", "Claimed one gas giant, rings included.", 200),
        ("scifi_blackhole", "Black Hole Survivor", "Crossed the event horizon and came back.", 400),
    ],
    "victorian": [
        ("victorian_hat", "Top Hat", "A gentleman's essential. Doff it to the ladies.", 50),
        ("victorian_teapot", "Teapot", "Four o'clock is sacred.", 100),
        ("victorian_watch", "Pocket Watch", "Punctuality is the politeness of kings.", 200),
        ("victorian_train", "Steam Locomotive", "Shareholder in the Great Western Railway.", 400),
    ],
    "fantasy": [
        ("fantasy_potion", "Healing Potion", "Bubbles ominously. Restores 10 hit points.", 50),
        ("fantasy_sword", "Enchanted Sword", "Glows blue when orcs are near.", 100),
        ("fantasy_staff", "Wizard's Staff", "Thou shalt not pass (without this).", 200),
        ("fantasy_dragon", "Dragon Rider", "Bonded with a dragon. Fire insurance not included.", 400),
    ],
    "caveman": [
        ("caveman_club", "Big Club", "BONK. Good for hunt. Good for argue.", 50),
        ("caveman_fire", "Campfire", "Make fire! Tribe very impressed.", 100),
        ("caveman_mammoth", "Mammoth Hunter", "Bring home whole mammoth. Feed tribe for moon.", 200),
        ("caveman_chief", "Cave Chief", "Biggest rock. Best cave. Boss of tribe.", 400),
    ],
    "romcom": [
        ("romcom_letter", "Love Letter", "Sealed with a kiss and a lot of overthinking.", 50),
        ("romcom_rose", "Single Red Rose", "Handed over in the rain, obviously.", 100),
        ("romcom_ring", "Diamond Ring", "Someone's getting down on one knee 💍", 200),
        ("romcom_kiss", "True Love's Kiss", "The final scene. Cue the music.", 400),
    ],
}

BADGES: dict[str, dict] = {}
for _theme, _items in _BADGES.items():
    for _id, _name, _blurb, _price in _items:
        BADGES[_id] = {"id": _id, "theme": _theme, "name": _name, "blurb": _blurb, "price": _price,
                       "icon": f"badges/{_id}.svg"}


# Verification: a joke "pay to be official" item sold in EVERY world's shop (same item, same price).
# It's stored like a badge (BadgeOwned, id "verified") but isn't one of the 24 collectables.
VERIFIED_ID = "verified"
VERIFIED = {"id": VERIFIED_ID, "theme": None, "name": "Verified ✓",
            "blurb": "Get the blue tick next to your name everywhere. Totally official. Definitely not just paid for.",
            "price": 500}


def lookup(badge_id: str) -> dict | None:
    return VERIFIED if badge_id == VERIFIED_ID else BADGES.get(badge_id)


def is_verified(session: Session, user_id: int) -> bool:
    return session.exec(select(BadgeOwned.id).where(BadgeOwned.user_id == user_id,
                                                    BadgeOwned.badge_id == VERIFIED_ID)).first() is not None


def verified_ids(session: Session) -> set[int]:
    return set(session.exec(select(BadgeOwned.user_id).where(BadgeOwned.badge_id == VERIFIED_ID)).all())


def world_label(badge: dict) -> str:
    from .themes import THEMES
    t = THEMES[badge["theme"]]
    return f"{t['emoji']} {t['name']}"


def for_theme(theme: str) -> list[dict]:
    return [b for b in BADGES.values() if b["theme"] == theme]


def owned_ids(session: Session, user_id: int) -> set[str]:
    return set(session.exec(select(BadgeOwned.badge_id).where(BadgeOwned.user_id == user_id)).all())


def owned(session: Session, user_id: int) -> list[dict]:
    rows = session.exec(select(BadgeOwned).where(BadgeOwned.user_id == user_id).order_by(BadgeOwned.bought_at)).all()
    return [BADGES[r.badge_id] for r in rows if r.badge_id in BADGES]


class BuyError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def buy(session: Session, user, badge_id: str) -> dict:
    """Charge the price and add the badge. Only your current world's shop sells to you."""
    from . import coins
    badge = lookup(badge_id)
    if badge is None or (badge["theme"] is not None and badge["theme"] != user.theme):
        raise BuyError("shop_not_here")   # world badges only in their own world; Verified everywhere
    if badge_id in owned_ids(session, user.id):
        raise BuyError("shop_owned")
    if coins.balance(session, user.id) < badge["price"]:
        raise BuyError("shop_cant_afford")
    session.add(CoinTx(user_id=user.id, amount=-badge["price"], reason="badge", ref=f"badge:{user.id}:{badge_id}",
                       detail=badge_id))
    session.add(BadgeOwned(user_id=user.id, badge_id=badge_id, bought_at=datetime.now(timezone.utc)))
    try:
        session.commit()  # unique ref + unique (user, badge): a double-click can't charge twice
    except IntegrityError:
        session.rollback()
        raise BuyError("shop_owned")
    return badge
