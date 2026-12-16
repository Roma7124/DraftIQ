"""Series transitions use isolated local databases and the real revision API."""

import pytest
from fastapi.testclient import TestClient
from test_oracle import fixture, ingest

from competitive.database import connect, set_target
from domain import Player, roles
from server import create


class Session:
    def __init__(self, path):
        db = path / "test.db"
        if not db.exists():
            ingest(path, fixture())
        self.path = path
        self.client = TestClient(
            create(
                path / "session.sqlite",
                {"version": "test"},
                {str(i): {"name": f"C{i:02d}"} for i in range(1, 101)},
                {
                    r: Player(
                        name=r + "#test", pool={"1": "A", "2": "B", "3": "C", "4": "?"}
                    ).model_dump()
                    for r in roles
                },
                competitive_path=db,
            )
        )
        self.s = self.client.get("/api/state").json()

    def update(self, expected=200, **payload):
        res = self.client.post("/api/state", json={"rev": self.s["rev"], **payload})
        assert res.status_code == expected, res.text[:200]
        if expected == 200:
            self.s = res.json()
        else:
            assert self.s == self.client.get("/api/state").json()
        return self.s

    def command(self, op, expected=200, **kw):
        return self.update(expected, training={"op": op, **kw})

    def act(self, cid, expected=200):
        return self.update(
            expected, action={**self.s["turns"][len(self.s["history"])], "id": str(cid)}
        )

    def complete(self):
        seen = {x["id"] for x in self.s["history"]} | set(self.s["blocked"])
        for t in self.s["turns"][len(self.s["history"]) :]:
            # Use the same standard bans every game, then choose distinct legal picks.
            start = 11 if t["op"] == "ban" else 1
            c = next(str(i) for i in range(start, 101) if str(i) not in seen)
            seen.add(c)
            self.act(c)


@pytest.mark.parametrize(
    ("best", "outcomes"),
    [(1, "R"), (3, "WW"), (3, "RWR"), (5, "WWW"), (5, "RWWW"), (5, "WRWRW")],
)
def test_score_and_locks(tmp_path, best, outcomes):
    a = Session(tmp_path)
    a.command("create", best=best, fearless=True)
    a.command("finish", 422, winner="ours")
    for i, result in enumerate(outcomes):
        s = a.update(config={"side": "Rojo" if i % 2 else "Azul"})
        assert len(set(s["blocked"])) == 10 * i
        assert s["turns"][0]["ours"] == (i % 2 == 0)
        assert s["turns"][6]["pickLabel"] == "B1"
        if i:
            a.act(1, 422)
            for cid in range(11, 17):
                a.act(cid)
            a.act(1, 422)
            out = a.client.post("/api/recommendations", json={"rev": a.s["rev"]}).json()
            assert all(
                x["id"] not in s["blocked"]
                for group in ("items", "baseline")
                for x in out[group]
            )
            a.update(action={"op": "reset"})
            assert a.s["blocked"] == s["blocked"]
        a.complete()
        a.command("finish", 422)
        old = a.s["rev"]
        a.command("finish", winner="ours" if result == "W" else "rival")
        a.update(409, rev=old, training={"op": "finish", "winner": "ours"})
        game = a.s["series"]["games"][-1]
        assert game["number"] == i + 1 and game["blocked"] == s["blocked"]
        assert game["players"]["TOP"] == "TOP#test"
        assert game["pools"]["TOP"] == ([] if i else ["1", "2"])
        assert len(game["report"]["matches"]) == 5
        assert a.s["series"]["finished"] == (i == len(outcomes) - 1)
        if i == 0:
            snap = a.s
            a = Session(tmp_path)
            assert snap == a.s
    assert a.s["series"]["score"] == [outcomes.count("W"), outcomes.count("R")]
    a.command("finish", 409, winner="rival")
    a.update(409, action={"op": "undo"})
    a.update(409, action={"op": "reset"})


def test_preserve_switch_and_recover(tmp_path):
    a = Session(tmp_path)
    original = a.act(3)
    first = a.command("create", best=3, name="practice")["series"]["id"]
    a.complete()
    a.command("finish", winner="rival")
    assert not a.s["blocked"]
    a.act(1)
    a.command("save")
    a = Session(tmp_path)
    saved = a.s
    a.command("restart")
    assert a.s["series"]["id"] != first and not a.s["history"]
    a.command("archive", id=first)
    a.command("standalone")
    assert a.s["history"] == original["history"] and a.s["team"] == original["team"]
    a.command("resume", id=first)
    assert a.s["history"] == saved["history"] and a.s["series"] == saved["series"]
    a.command("archive", 409, id=first)
    a.command("resume", 409, id=-1)


def test_auto_one_step(tmp_path):
    a = Session(tmp_path)
    a.update(config={"side": "Rojo"})
    a.command("auto")
    rev = a.s["rev"]
    a.act(11, 409)
    a.command("step")
    first = a.s["history"][0]
    assert first["id"] == first["decision"]["id"] and first["decision"]["evidence"]
    a.update(409, rev=rev, training={"op": "step"})
    a.command("step", 409)
    a.update(action={"op": "undo"})
    assert a.s["paused"]
    a.command("step", 409)
    a.command("play")
    a.command("step")
    assert a.s["history"] == [first]
    a.command("pause")
    a.command("manual")
    assert not a.s["automatic"]
    a.update(action={"op": "reset"})
    a.command("auto")
    # Remove the isolated data source from the test app by using an empty DB path.
    (tmp_path / "test.db").rename(tmp_path / "offline.db")
    a.command("step")
    assert a.s["paused"] and not a.s["history"] and a.s["pause_reason"]
    a.act(11)


def test_private_changes_cannot_alter_opponent_or_rewrite_starting_pools(tmp_path):
    a = Session(tmp_path)
    a.command("create", best=3, fearless=True)
    for cid in [11, 12, 13, 14, 15, 16, 5]:
        a.act(cid)
    a.command("auto")
    first = a.command("step")["history"][-1]
    a.update(action={"op": "undo"})
    a.update(action={"op": "role", "id": "5", "role": "SUP"})
    team = dict(a.s["team"])
    team["TOP"] = {"name": "New#test", "pool": {first["id"]: "S"}}
    a.update(team=team)
    a.command("play")
    assert a.command("step")["history"][-1] == first
    a.command("manual")
    a.complete()
    game = a.command("finish", winner="rival")["series"]["games"][0]
    assert game["players"]["TOP"] == "TOP#test"
    assert game["poolGrades"]["TOP"] == {"1": "A", "2": "B"}
    assert a.s["team"]["TOP"]["name"] == "New#test"
    assert first["id"] in a.s["blocked"]
    a.update(action={"op": "role", "id": first["id"], "role": "JG"}, expected=422)
    a.complete()
    result = a.client.post("/api/projection", json={"rev": a.s["rev"]})
    assert result.status_code == 200
    ids = {x["id"] for side in result.json()["teams"] for x in side}
    assert len(ids) == 10 and ids.isdisjoint(a.s["blocked"])
    assert a.s["series"]["games"][0] == game


def test_turn_audit_survives_archival(tmp_path):
    a = Session(tmp_path)
    a.command("create", best=3, fearless=True)
    with connect(tmp_path / "test.db", write=True) as db:
        set_target(db, "16.10")
    start = a.s["rev"]
    a.update(
        action={"op": "ban", "ours": True, "id": "11"},
        scope_options={"rev": start, "mode": "tournament", "training": True},
    )
    audit = a.s["history"][0]["audit"]
    assert audit["mode"] == "tournament" and audit["training"]
    assert audit["revision"] == start and len(audit["pools_sha256"]) == 64
    assert audit["scope"] == a.s["scope"] and audit["diagnosis"]["codes"] == []
    a.complete()
    a.command("finish", winner="ours")
    assert Session(tmp_path).s["series"]["games"][0]["history"][0]["audit"] == audit
