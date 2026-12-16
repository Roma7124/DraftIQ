import json
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from domain import Player, roles
from server import create


@pytest.mark.parametrize("side", ["Azul", "Rojo"])
def test_api(tmp_path, side):
    def client():
        return TestClient(
            create(
                tmp_path / "test.db",
                {"version": "test", "sha256": "fixture"},
                {str(i): {} for i in range(20)},
                {},
            )
        )

    api = client()
    team = {
        r: Player(name=r + "Ø#test", pool={"0": "S", "1": "C"}).model_dump()
        for r in roles
    }

    def post(**kw):
        return api.post("/api/state", json=kw)

    # A stale UI sending a red-first preference cannot override the standard.
    s = post(rev=0, team=team, config={"first": side == "Rojo", "side": side}).json()
    assert "first" not in s["config"]
    blue = side == "Azul"
    assert s["turns"][0] == {"op": "ban", "phase": 1, "ours": blue}
    assert s["turns"][6]["ours"] == blue
    assert s["turns"][-1]["ours"] != blue
    assert (
        post(rev=1, action={"op": "ban", "ours": not blue, "id": "0"}).status_code
        == 422
    )
    assert post(rev=0).status_code == 409
    assert post(rev=1, action={"op": "pick"}).status_code == 422
    for i, t in enumerate(s["turns"]):
        s = post(rev=i + 1, action=dict(t, id=str(i))).json()
    assert s["history"][6]["pickLabel"] == "B1"
    assert s["history"][-1]["pickLabel"] == "R5"
    assert client().get("/api/state").json() == s and s["team"] == team
    assert len(post(rev=21, action={"op": "undo"}).json()["history"]) == 19
    assert not post(rev=22, action={"op": "reset"}).json()["history"]


@pytest.mark.parametrize("started", [False, True])
def test_legacy_red_first(tmp_path, started):
    db = tmp_path / "legacy.db"
    api = TestClient(create(db, {"version": "test"}, {"0": {}, "1": {}}, {}))
    state = api.get("/api/state").json()
    del state["turns"]
    state["config"].update(side="Rojo", first=True)
    if started:
        state["history"].append(
            {"op": "ban", "phase": 1, "ours": True, "id": "0", "role": None}
        )
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("UPDATE session SET state=?", (json.dumps(state),))
    restored = api.get("/api/state").json()
    assert restored["config"]["side"] == ("Azul" if started else "Rojo")
    assert "first" not in restored["config"]
    assert restored["history"] == state["history"]
    assert restored["turns"][0]["ours"] == started
    action = {"op": "ban", "ours": False, "id": "1"}
    assert api.post("/api/state", json={"rev": 0, "action": action}).status_code == 200
