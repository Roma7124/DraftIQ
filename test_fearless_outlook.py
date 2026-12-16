from domain import Player, roles
from fearless_outlook import outlook


def fixture(best):
    return {
        "series": {"best": best, "fearless": True, "finished": False, "games": []},
        "blocked": [],
        "history": [],
        "team": {
            r: Player(
                name=r + "#test",
                status="CONFIRMED",
                pool={f"{r}{i}": "S" for i in range(best)},
            ).model_dump()
            for r in roles
        },
    }


def test_bo5_exact_horizon_and_dependencies():
    s = fixture(5)
    full = outlook(s)
    assert full["games"] == 5 and all(g["ok"] for g in full["horizons"])
    assert len(full["dependencies"]) == 25
    # Shared alternatives count once across players, even in separate games.
    s["team"]["TOP"]["pool"].pop("TOP4")
    s["team"]["TOP"]["pool"]["JG0"] = "S"
    shared = outlook(s)
    assert shared["shared"] == ["JG0"] and not shared["horizons"][-1]["ok"]
    assert shared["horizons"][-2]["ok"] and shared["blocked"] == 0


def test_bo3_real_blocks_bans_and_hypotheses():
    s = fixture(3)
    s["series"]["games"] = [{}]
    s["blocked"] = ["TOP0"]
    s["history"] = [
        {"id": "JG0", "op": "ban", "ours": True},
        {"id": "MID0", "op": "pick", "ours": False},
    ]
    full = outlook(s)
    assert full["blocked"] == 1 and full["games"] == 2
    assert list(full["roles"]["TOP"]["historical"]) == ["TOP0"]
    assert (
        "JG0" not in full["roles"]["JG"]["current"]
        and "JG0" in full["roles"]["JG"]["future"]
    )
    assert "MID0" not in full["roles"]["MID"]["future"]
    assert all(g["ok"] for g in full["horizons"])
    s["blocked"] += ["TOP1", "TOP2"]
    s["team"]["TOP"]["pool"]["train"] = "B"
    assert not outlook(s)["horizons"][0]["ok"]
    assert outlook(s, training=True)["horizons"][0]["ok"]
    assert not outlook(s, training=True)["horizons"][-1]["ok"]


def test_unclassified_manual_pick_needs_role():
    s = fixture(3)
    s["history"] = [{"id": "manual", "op": "pick", "ours": True, "role": None}]
    assert outlook(s)["unknownPicks"] == ["manual"]
    assert not outlook(s)["horizons"][0]["ok"]
    s["history"][0]["role"] = "TOP"
    assert outlook(s)["horizons"][-1]["ok"]
