from test_oracle import fixture, ingest

from domain import Player, roles, sequence
from recommend import Options, candidate_set, recommend


def test_explorer_has_every_eligible_candidate_at_every_rotation(tmp_path):
    ingest(tmp_path, fixture(first="Blue"))
    db = tmp_path / "test.db"
    catalog = {str(i): {"name": f"C{i:02}"} for i in range(1, 23)}
    initial = {r: Player(name=r + "#test").model_dump() for r in roles}
    order = (11, 16, 12, 17, 13, 18, 1, 6, 7, 2, 3, 8, 19, 14, 20, 15, 9, 4, 5, 10)
    for side in ("Azul", "Rojo"):
        turns = sequence(side)
        history = []
        for index, turn in enumerate(turns):
            state = {
                "turns": turns,
                "history": history,
                "team": initial,
                "blocked": ["22"],
            }
            options = Options(mode="meta", rev=0)
            raw = candidate_set(state, catalog, options, db, None)
            report = recommend(state, catalog, options, db, None)
            entries = report["explorer"]["entries"]
            assert {k for k, x in entries.items() if x["eligible"]} == {
                x["id"] for x in raw["candidates"]
            }
            assert {k for k, x in entries.items() if x["outcome"] == "VISIBLE"} == {
                x["id"] for x in report["items"]
            }
            assert not entries["22"]["legal"] and entries["22"]["blockers"] == [
                "FEARLESS"
            ]
            assert all(not entries[x["id"]]["legal"] for x in history)
            assert not entries["21"]["eligible"] or turn["op"] == "ban"
            if turn.get("pickLabel") == "R5":
                assert entries["10"]["eligible"] and len(entries["10"]["options"]) == 1
                assert set(entries["10"]["options"]) == {"TOP"}
            if turn.get("pickLabel") in ("R1", "B2", "B4"):
                for pair in report["conditional"]["pairs"]:
                    assert pair["hits"] == pair["ordered"] + pair["reverse"]
            history.append({**turn, "id": str(order[index]), "role": None})


def test_explorer_role_filter_and_mode_are_explained(tmp_path):
    ingest(tmp_path, fixture(first="Blue"))
    db = tmp_path / "test.db"
    turns = sequence("Azul")
    team = {r: Player(name=r + "#test").model_dump() for r in roles}
    team["SUP"]["pool"]["1"] = "C"
    state = {
        "turns": turns,
        "history": [
            {**t, "id": str(i), "role": None}
            for t, i in zip(turns, (11, 16, 12, 17, 13, 18))
        ],
        "team": team,
    }
    result = recommend(
        state,
        {"1": {"name": "C01"}},
        Options(mode="personal", role="SUP", rev=0),
        db,
        None,
    )
    x = result["explorer"]["entries"]["1"]
    assert x["legal"] and not x["eligible"]
    assert x["roles"]["SUP"]["blockedBy"] == ["POOL_C"]
    assert "ROLE_FILTER" in x["roles"]["TOP"]["blockedBy"]


def test_personal_groups_keep_meta_in_exploration(tmp_path):
    ingest(tmp_path, fixture(first="Blue"))
    db = tmp_path / "test.db"
    turns = sequence("Azul")
    team = {r: Player(name=r + "#test").model_dump() for r in roles}
    state = {
        "turns": turns,
        "history": [
            {**t, "id": str(i), "role": None}
            for t, i in zip(turns, (11, 16, 12, 17, 13, 18))
        ],
        "team": team,
    }
    cat = {str(i): {"name": f"C{i}"} for i in range(1, 21)}

    def run(**kw):
        return recommend(state, cat, Options(rev=0, **kw), db, None)

    out = run()
    assert out["personalization"] == "explore" and not out["items"]
    assert out["explorer"]["entries"]["1"]["eligible"]
    team["TOP"].update(use_suggestions=True, suggestions={"TOP": {"5": "S"}})
    out = run()
    assert out["personalization"] == "support"
    assert out["items"][0]["id"] == "5"
    assert out["explorer"]["entries"]["5"]["roles"]["TOP"]["source"] == "provisional"
    assert all(x["reason"] != "Confort confirmado" for x in out["items"])
    # A legacy globally confirmed pool cannot promote a proposal that has no manual grade.
    team["TOP"]["status"] = "CONFIRMED"
    out = run()
    assert out["personalization"] == "support"
    assert out["explorer"]["entries"]["5"]["roles"]["TOP"]["source"] == "provisional"

    team["JG"].update(pool={"4": "B"}, confirmed=["4"])
    assert not run()["explorer"]["entries"]["4"]["eligible"]
    assert run(training=True)["personalization"] == "training"
    assert run(mode="meta")["items"][0]["id"] == "1"


def test_primary_candidate_can_strand_future_role(tmp_path):
    from competitive.database import connect, set_target

    ingest(tmp_path, fixture(first="Blue"))
    db = tmp_path / "test.db"
    with connect(db, write=True) as conn:
        set_target(conn, "16.10")
    turns = sequence("Azul")
    team = {
        r: Player(
            name=r + "#x", status="CONFIRMED", pool={str(5 - i): "S"}
        ).model_dump()
        for i, r in enumerate(roles)
    }
    team["TOP"]["pool"]["1"] = "A"
    s = {
        "turns": turns,
        "team": team,
        "history": [
            {**t, "id": str(i), "role": None}
            for t, i in zip(turns, (11, 16, 12, 17, 13, 18))
        ],
    }
    cat = {str(i): {"name": f"C{i}"} for i in range(1, 21)}
    opt = Options(rev=0, mode="tournament", role="TOP")
    before = recommend(s, cat, opt, db, None, check_completion=False)
    out = recommend(s, cat, opt, db, None)
    x = out["explorer"]["entries"]["1"]
    assert before["explorer"]["entries"]["1"]["eligible"]
    assert x["legal"] and not x["eligible"]
    assert "NO_COMPLETION" in x["roles"]["TOP"]["blockedBy"]
    assert x["roles"]["TOP"]["completion"]["slots"] == ["SUP"]
    assert out["items"][0]["id"] == "5"
