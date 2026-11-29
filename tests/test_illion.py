"""The -illion rarity game. Shares the app/DB set up by test_basic (imported first for env vars)."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import Session, select

from tests.test_basic import FETCH, make_client  # noqa: F401  (sets env + DB before app import)
from app import illion, llm
from app.db import CoinTx, IllionAnswer, IllionPick, IllionRound, User, engine
from app.illion_data import PROMPTS
from app.themes import THEMES


def _round(username):
    with Session(engine) as s:
        uid = s.exec(select(User.id).where(User.username == username)).one()
        return s.exec(select(IllionRound).where(IllionRound.user_id == uid).order_by(IllionRound.id.desc())).first()


def _set_prompts(username, pids):
    with Session(engine) as s:
        r = s.get(IllionRound, _round(username).id)
        r.prompts = ",".join(pids)
        s.add(r); s.commit()


def _ans(c, step, answer):
    return c.post("/illion/answer", json={"step": step, "answer": answer}, headers=FETCH).json()


def test_data_is_well_formed():
    assert set(PROMPTS) == set(THEMES)
    ids = [p[0] for ps in PROMPTS.values() for p in ps]
    assert len(ids) == len(set(ids))
    for theme, ps in PROMPTS.items():
        assert len(ps) >= illion.ROUND_LEN
        for pid, text, _ in ps:
            ans = illion.CATALOG[pid]["answers"]
            assert len(ans) >= 8, pid
            assert all(a["tier"] in illion.POINTS for a in ans), pid
            keys = [k for a in ans for k in a["keys"]]
            assert len(keys) == len(set(keys)), f"duplicate answer in {pid}"


def test_normalisation_and_matching():
    assert illion.norm("The Black Pearl!") == "black pearl"
    assert illion.norm("Roses") == "rose" and illion.norm("Atlas") == "atla" and illion.norm("glass") == "glass"
    with Session(engine) as s:
        assert illion.match(s, "p_ship", "the black pearl")["tier"] == "c"
        assert illion.match(s, "p_ship", "Whydah Gally")["canonical"] == "Whydah"   # alias
        assert illion.match(s, "p_pirate", "blackbaerd")["canonical"] == "Blackbeard"  # typo
        assert illion.match(s, "p_ship", "titanic") is None


def test_round_flow_scoring_and_secrecy(monkeypatch):
    monkeypatch.setattr(llm, "judge_answer", lambda p, a: {"valid": False, "tier": "c", "canonical": a})
    c = make_client("ill_one", "pirate")
    page = c.get("/illion").text
    assert "Piratillion" in page and "Black Pearl" not in page  # answers never sent up front
    _set_prompts("ill_one", ["p_ship", "p_sea", "p_knot", "p_island", "p_creature", "p_port", "p_weapon"])
    r = _ans(c, 0, "Black Pearl")
    assert r["outcome"] == "ok" and r["points"] == 10 and r["state"]["step"] == 1
    assert "examples" not in r                                    # no example answers handed out
    assert _ans(c, 0, "Revenge")["code"] == "illion_stale"        # double submit is rejected
    assert _ans(c, 1, "Weddell Sea")["points"] == 100
    assert _ans(c, 2, "")["outcome"] == "skipped"
    wrong = _ans(c, 3, "Narnia")                                   # AI said no: try again, same prompt
    assert wrong["outcome"] == "invalid" and wrong["retry"] and _round("ill_one").step == 3
    assert _ans(c, 3, "")["outcome"] == "skipped"
    for step, a in ((4, "Shark"), (5, "Nassau"), (6, "Cutlass")):
        last = _ans(c, step, a)
    st = last["state"]
    assert st["status"] == "done" and st["score"] == 10 + 100 + 0 + 0 + 10 + 30 + 10
    assert len(st["history"]) == 7
    assert last["coins_earned"] == 160 // 20
    assert "8" in c.get("/u/ill_one/stats").text
    # paying again is a no-op
    with Session(engine) as s:
        from app import coins
        assert coins.award_illion(s, s.get(IllionRound, st["id"])) == (0, False)
        assert len(s.exec(select(CoinTx).where(CoinTx.ref == f"illion:{st['id']}")).all()) == 1


def test_ai_judge_caches_verdicts(monkeypatch):
    calls = []
    def judge(prompt, answer):
        calls.append(answer)
        return {"valid": True, "tier": "d", "canonical": "Mary Celeste"}
    monkeypatch.setattr(llm, "judge_answer", judge)
    a, b = make_client("ill_ai1", "pirate"), make_client("ill_ai2", "pirate")
    for c, u in ((a, "ill_ai1"), (b, "ill_ai2")):
        c.get("/illion"); _set_prompts(u, ["p_ship"] + [p[0] for p in PROMPTS["pirate"][1:7]])
        r = _ans(c, 0, "mary celeste")
        assert r["outcome"] == "ok" and r["points"] == 85 and r["canonical"] == "Mary Celeste"
    assert calls == ["mary celeste"]  # second player matched the cached row
    with Session(engine) as s:
        assert s.exec(select(IllionAnswer).where(IllionAnswer.prompt_id == "p_ship")).first().source == "ai"


def test_ai_unavailable_scores_zero_without_crash(monkeypatch):
    def boom(p, a): raise llm.TranslationError("down")
    monkeypatch.setattr(llm, "judge_answer", boom)
    c = make_client("ill_down", "scifi")
    c.get("/illion"); _set_prompts("ill_down", [p[0] for p in PROMPTS["scifi"][:7]])
    r = _ans(c, 0, "Vulcan")
    assert r["outcome"] == "unchecked" and r["points"] == 0
    with Session(engine) as s:
        assert not s.exec(select(IllionAnswer).where(IllionAnswer.key == "vulcan")).first()


def test_timer_is_enforced():
    c = make_client("ill_slow", "fantasy")
    c.get("/illion"); _set_prompts("ill_slow", [p[0] for p in PROMPTS["fantasy"][:7]])
    with Session(engine) as s:
        r = s.get(IllionRound, _round("ill_slow").id)
        r.prompt_started_at = datetime.now(timezone.utc) - timedelta(seconds=40)
        s.add(r); s.commit()
    assert _ans(c, 0, "Dragon")["outcome"] == "timeout"


def test_crowd_frequency_overrides_curated_tier():
    with Session(engine) as s:
        rnd = IllionRound(theme="caveman", prompts="c_rock")
        s.add(rnd); s.commit(); s.refresh(rnd)
        # 40 fake past picks: 'gabbro' (curated one-in-an-illion) is actually very popular
        for i in range(40):
            key = "gabbro" if i < 20 else f"other{i}"
            s.add(IllionPick(round_id=rnd.id, step=i, prompt_id="c_rock", answer_key=key, tier="c", points=10, outcome="ok"))
        s.commit()
        assert illion.crowd_tier(s, "c_rock", "gabbro") == "c"
        assert illion.crowd_tier(s, "c_rock", "never_said") == "o"
        assert illion.crowd_tier(s, "c_knot_nope", "x") is None  # not enough data


def test_anon_play_and_rounds_unique_prompts():
    c = make_client("ill_unique", "romcom")
    st = c.post("/illion/new", headers=FETCH).json()
    pids = _round("ill_unique").prompts.split(",")
    assert len(pids) == 7 == len(set(pids)) and all(p.startswith("r_") for p in pids)
    assert st["step"] == 0 and st["prompt"]
    from fastapi.testclient import TestClient
    from app.main import app
    anon = TestClient(app)
    assert anon.get("/illion").status_code == 200
    assert anon.post("/illion/answer", json={"step": 0, "answer": ""}, headers=FETCH).json()["outcome"] == "skipped"
    # leaving mid-round counts as abandoned
    anon.post("/illion/new")
    with Session(engine) as s:
        assert s.exec(select(IllionRound).where(IllionRound.user_id.is_(None), IllionRound.status == "abandoned")).first()


def test_illion_in_nav_and_stats_empty():
    c = make_client("ill_nav", "caveman")
    home = c.get("/").text
    assert 'href="/illion"' in home and "Rockillion" in home
    stats_page = c.get("/u/ill_nav/stats").text
    assert "____illion" in stats_page and "____le" in stats_page and "all worlds" in stats_page   # same in every world
    assert "<h2>🌟 Rockillion" not in stats_page


def test_game_names_and_by_have_no_tooltip():
    from app.ui_strings import ui_markup
    for key in ("by", "act_words", "act_illion"):
        html = str(ui_markup("pirate", key))
        assert "data-en" not in html and html
    assert "data-en" in str(ui_markup("pirate", "illion_submit"))
