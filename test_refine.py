from pools import classify
from recommend import declaration


def test_activity():
    rows = [
        ("a", "01", 0),
        ("b", "02", 1),
        ("a", "03", 1),
        ("a", "04", 0),
        ("a", "05", 0),
        ("b", "05", 1),
        ("c", "05", 1),
        ("c", "06", 1),
        ("d", "06", 1),
    ]
    data = classify(rows)
    assert {x["id"]: x["grade"] for x in data} == {
        "a": "S",
        "b": "A",
        "c": "B",
        "d": "?",
    }
    assert classify([(c, d, 1 - w) for c, d, w in rows])[0]["grade"] == "S"
    assert classify([]) == []
    assert classify([("a", "01", 1), ("a", "01", 1)])[0]["grade"] == "?"
    player = {
        "pool": {"b": "C"},
        "suggestions": {"TOP": {"a": "S", "b": "A"}},
        "use_suggestions": True,
    }
    assert declaration(player, "TOP", "a") == "S"
    assert declaration(player, "TOP", "b") == "C"
    assert declaration(player, "MID", "a") == "?"
    assert declaration(player, "TOP", "a", False) == "?"


def test_flex():
    from review_draft import project

    picks = [{"id": "1", "role": None}, {"id": "2", "role": None}]
    evidence = {"1": {"TOP": (False, 1, 4), "MID": (False, 0, 2)}, "2": {}}
    assert project(picks, evidence)["1"]["role"] == "TOP"
    evidence["2"]["TOP"] = (False, 0, 1)
    assert project(picks, evidence)["1"]["role"] == "MID"
    picks[0]["role"] = "TOP"
    assert project(picks, evidence)["2"]["role"] is None
    picks[0]["role"] = None
    evidence["2"] = evidence["1"]
    assert project(picks, evidence)["1"]["role"] is None
    assert project(picks, evidence)["1"]["options"] == ["TOP", "MID"]
    assert all(x["role"] is None for x in picks)
