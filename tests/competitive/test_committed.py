from test_oracle import fixture, ingest

from domain import Player, roles, sequence
from recommend import Options, recommend


def test_manual_unconfirmed_pick_keeps_role_and_next_pick(tmp_path):
    ingest(tmp_path, fixture(first="Blue"))
    team = {
        r: Player(
            name=r + "#test", status="CONFIRMED", pool={str(5 - i): "A"}
        ).model_dump()
        for i, r in enumerate(roles)
    }
    team["TOP"]["pool"].clear()
    cat = {str(i): {"name": str(i)} for i in range(1, 21)}
    turns = sequence("Azul")
    picks = [11, 16, 12, 17, 13, 18, 5, 10, 9, 4, 3, 8, 19, 14, 20, 15, 7, 2]
    history = [{**t, "id": str(cid), "role": None} for t, cid in zip(turns, picks)]
    scope = {"patches": ["16.10"]}
    s = {"team": team, "history": history, "turns": turns, "scope": scope}
    out = recommend(
        s,
        cat,
        Options(rev=1, mode="tournament", patches=["16.10"]),
        tmp_path / "test.db",
        None,
    )
    assert out["turn"]["pickLabel"] == "B5"
    assert out["diagnosis"]["committed"] == ["5"]
    assert [x["id"] for x in out["items"]] == ["1"]
