from fastapi.testclient import TestClient

from domain import Player, roles
from server import create


def test_rosters(tmp_path):
    initial = {r: Player(name=r + "#abc", pool={"1": "S"}).model_dump() for r in roles}
    app = create(tmp_path / "draft.db", {"version": "test"}, {"1": {}}, initial)
    c = TestClient(app)

    def update(rev, role, name, side="team", rename=False):
        return c.post(
            "/api/state",
            json={
                "rev": rev,
                "manage": {"role": role, "name": name, "side": side, "rename": rename},
            },
        )

    assert update(0, "MID", "TOP#abc").json()["team"]["TOP"]["name"] == "MID#abc"
    assert update(1, "MID", "new#xyz").json()["team"]["MID"]["pool"] == {}
    assert update(2, "MID", "TOP#abc").json()["team"]["MID"]["pool"] == {"1": "S"}
    assert update(3, "SUP", "Rival#01", "rival").status_code == 200
    assert update(4, "MID", "Rival#01").status_code == 422
    state = update(4, "MID", "renamed#01", rename=True).json()
    assert state["links"]["renamed#01"] == "top#abc"
    assert state["team"]["MID"]["pool"] == {"1": "S"}
    assert c.post("/api/personal", json={"side": "team", "slot": "MID"}).json() == {
        "available": False
    }
