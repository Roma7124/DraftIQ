from math import isclose

from fastapi.testclient import TestClient
from test_oracle import fixture, ingest

from competitive.database import connect, set_target
from domain import Action, Player, apply, roles
from recommend import Options, recommend, stable, wilson
from server import create


def test_stability():
    assert wilson(0, 0) is None
    assert isclose(wilson(5, 10)[0], 23.6593, abs_tol=0.001)
    assert isclose(wilson(1, 1)[0], 20.6549, abs_tol=0.001)

    def check(n, w):
        return stable({"n": n, "wins": w, "base_a": {"n": 10, "wr": 50}})

    assert (
        not check(1, 1)
        and check(3, 2)
        and not check(2, 1)
        and check(4, 4)
        and check(4, 0)
    )


def test_comparison(tmp_path):
    data = []
    for i in range(8):
        game = fixture(str(i))
        if i < 4:
            for row in game:
                row["result"] = 1 - row["result"]
        else:
            game[7]["champion"], game[8]["champion"] = "C9", "C10"
            game[4]["champion"], game[5]["champion"] = "C1", "C2"
        data += game
    ingest(tmp_path, data)
    db = tmp_path / "test.db"
    with connect(db, write=True) as conn:
        set_target(conn, "16.10")
        conn.commit()
    team = {r: Player(name=r + "#a", status="CONFIRMED").model_dump() for r in roles}
    cat = {str(i): {"name": f"C{i:02d}"} for i in range(1, 21)}
    client = TestClient(
        create(
            tmp_path / "session", {"version": "test"}, cat, team, competitive_path=db
        )
    )
    state = client.get("/api/state").json()
    assert client.post("/api/recommendations", json={"rev": 1}).status_code == 409
    bans = client.post("/api/recommendations", json={"rev": 0}).json()
    assert bans["items"][0]["count"] == 8 and bans["baseline"][0]["id"] == "11"
    assert len(bans["items"]) < 5

    def run(**kw):
        out = recommend(
            state, cat, Options(rev=0, **kw), db, None, check_completion=False
        )
        for key in ["items", "baseline"]:
            ids = [x["id"] for x in out[key]]
            assert len(ids) == len(set(ids)) <= 5
            for cid in ids:
                t = state["turns"][len(state["history"])]
                apply(state["history"], Action(**t, id=cid), state["turns"], cat)
        return out

    def move(cid, role=None):
        h = state["history"]
        state["history"] = apply(
            h, Action(**state["turns"][len(h)], id=str(cid)), state["turns"], cat
        )
        state["history"][-1]["role"] = role

    for i in range(11, 17):
        move(i)
    state["team"]["SUP"]["pool"]["1"] = "C"
    state["team"]["ADC"]["pool"]["1"] = "C"
    state["team"]["TOP"]["pool"]["5"] = "S"
    out = run()
    assert out["baseline"][0]["id"] == "1"
    assert "1" not in {x["id"] for x in out["items"]}
    assert run(mode="meta")["items"][0]["id"] == "1"
    assert [x["id"] for x in run(mode="tournament")["items"]] == ["5"]
    state["team"]["JG"]["pool"]["4"] = "B"
    assert len(run(mode="tournament", training=True)["items"]) == 2
    assert not run(mode="meta", patches=["16.11"])["items"]
    state["team"]["TOP"]["pool"].clear()
    state["team"]["JG"]["pool"].clear()
    move(1, "SUP")  # C remains manually legal
    assert run()["consecutive"]
    move(10, "TOP")
    move(8, "MID")
    out = run(mode="meta")
    assert out == run(mode="meta")
    assert any(x["reason"] == "Respuesta" and x["id"] == "5" for x in out["items"])
    state["team"]["TOP"]["pool"]["5"] = "A"
    state["team"]["JG"]["pool"]["4"] = "S"
    primary = run()
    assert (primary["items"][0]["id"], primary["items"][0]["reason"]) == (
        "5",
        "Respuesta",
    )
    assert primary["explorer"]["entries"]["5"]["group"] == "confirmed"
    assert primary["explorer"]["entries"]["5"]["roles"]["TOP"]["source"] == "confirmed"
    state["team"]["TOP"]["pool"].clear()
    state["team"]["JG"]["pool"].clear()
    move(5, "TOP")
    assert all(
        o["role"] not in ["TOP", "SUP"] for x in run()["items"] for o in x["options"]
    )
    out = run(mode="meta")
    assert any(x["reason"] == "Sinergia" for x in out["items"])

    move(3, "MID")
    move(6, "SUP")
    for cid in (17, 18, 19, 20):
        ban = run()
        assert ban["metric"] == "bans"
        move(cid)
    for cid in (7, 2, 4, 9):
        run()
        move(cid)
    assert run()["finished"]


def test_both_sides_and_flex(tmp_path):
    from domain import sequence
    from recommend import assignments

    paths = assignments(
        [{"id": "a", "role": None}, {"id": "b", "role": None}], lambda _: ["TOP", "JG"]
    )
    assert paths == [{"a": "TOP", "b": "JG"}, {"a": "JG", "b": "TOP"}]
    ingest(tmp_path, fixture())
    cat = {str(i): {"name": f"C{i:02d}"} for i in range(1, 21)}
    for side in ("Azul", "Rojo"):
        turns = sequence(side)
        h = []
        state = {
            "turns": turns,
            "history": h,
            "team": {r: Player(name=r + "#a").model_dump() for r in roles},
        }
        for i, t in enumerate(turns):
            out = recommend(state, cat, Options(rev=i), tmp_path / "test.db", None)
            assert out["turn"] == t
            assert out["consecutive"] == (t.get("pickLabel") in ("R1", "B2", "B4"))
            for group in ("items", "baseline"):
                for x in out[group]:
                    apply(h, Action(**t, id=x["id"]), turns, cat)
            if t["op"] == "pick":
                assert all(
                    x["reason"] not in ("Respuesta", "Sinergia") for x in out["items"]
                )
            h = apply(h, Action(**t, id=str(i + 1)), turns, cat)
            state["history"] = h
