from domain import Player, roles
from fearless_outlook import outlook


def test_first_impossible_and_shared_mid_at_g4():
    team = {
        role: Player(
            name=f"{role}#test",
            status="CONFIRMED",
            pool={str(i * 10 + 1): "A", str(i * 10 + 2): "A"},
        ).model_dump()
        for i, role in enumerate(roles)
    }
    team["MID"]["pool"] = {"711": "B", "21": "A"}
    s = {
        "series": {
            "best": 5,
            "finished": False,
            "games": [{}, {}, {}],
            "fearless": True,
        },
        "team": team,
        "blocked": ["21"],
        "history": [{"id": "1", "op": "ban"}, {"id": "2", "op": "ban"}],
    }
    assert outlook(s)["firstImpossible"]["game"] == 4
    assert outlook(s, training=True)["firstImpossible"]["game"] == 4

    s["history"] = []
    actual = outlook(s, training=True, consume="711")
    assert actual["firstImpossible"]["game"] == 5
    assert actual["dependencyThrough"] == 4 and "711" in actual["dependencies"]
    assert actual["roles"]["MID"]["grades"] == {"711": "B", "21": "A"}
    assert actual["impact"] == {
        "id": "711",
        "roles": [
            {"role": "MID", "current": True, "series": False, "firstImpossible": 5}
        ],
    }
