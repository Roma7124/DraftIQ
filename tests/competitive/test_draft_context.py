import sqlite3

from test_series import Session

from competitive.database import connect, set_target
from draft_context import relation_window


def test_five_window_boundaries_are_explicit():
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
          CREATE TABLE patches(label TEXT,major INT,minor INT);
          CREATE TABLE games(patch TEXT,date TEXT);
          INSERT INTO patches VALUES ('16.15',16,15),('16.16',16,16),('16.17',16,17),
             ('16.18',16,18),('16.20',16,20),('16.23',16,23);
          INSERT INTO games VALUES ('16.15','2026-06-01 12:00:00'),('16.16','2026-08-01 12:00:00'),
            ('16.17','2026-09-01 12:00:00'),('16.18','2026-09-28 12:00:00'),
            ('16.20','2026-10-19 12:00:00'),('16.20','2026-11-20 12:00:00'),
            ('16.20','2026-11-22 12:00:00'),('16.23','2026-11-10 12:00:00');
        """)
        end = "2026-11-20 12:00:00"
        assert relation_window(db, "16.20", "target", end) == (["16.20"], None, end)
        assert relation_window(db, "16.20", "3patch", end)[0] == [
            "16.20",
            "16.18",
            "16.17",
        ]
        for key, lower in [
            ("5patch", None),
            ("90d", "2026-08-22 12:00:00"),
            ("180d", "2026-05-24 12:00:00"),
        ]:
            assert relation_window(db, "16.20", key, end) == (
                ["16.20", "16.18", "16.17", "16.16", "16.15"],
                lower,
                end,
            )


def test_context_does_not_write_or_reorder(tmp_path):
    a = Session(tmp_path)
    with connect(tmp_path / "test.db", write=True) as db:
        set_target(db, "16.10")
    a.command("create", best=3, fearless=True)
    for cid in [11, 12, 13, 14, 15, 16, 5]:
        a.act(cid)
    before = a.s
    rev = before["rev"]
    req = {"rev": rev, "mode": "meta"}
    baseline = a.client.post("/api/recommendations", json=req).json()
    for window in ("target", "3patch", "5patch", "90d", "180d"):
        res = a.client.get(
            "/api/draft-context/4", params={"rev": rev, "window": window}
        )
        assert res.status_code == 200, res.text
        assert res.json()["legal"] and res.json()["target"] == "16.10"
        assert res.json()["used"] is None
    pair = a.client.get("/api/draft-context/4", params={"rev": rev, "partner": "6"})
    assert pair.status_code == 200 and pair.json()["partner"] == "6"
    used = a.client.get("/api/draft-context/5", params={"rev": rev}).json()
    assert used["used"] == "pick" and not used["legal"]
    assert (
        a.client.get("/api/draft-context/4", params={"rev": rev - 1}).status_code == 409
    )
    assert a.client.get("/api/state").json() == before
    assert a.client.post("/api/recommendations", json=req).json() == baseline
    a.command("auto")
    a.command("step")
    decision = a.s["history"][-1]["decision"]
    a.update(action={"op": "undo"})
    a.client.get("/api/draft-context/4", params={"rev": a.s["rev"], "window": "180d"})
    a.command("play")
    assert a.command("step")["history"][-1]["decision"] == decision
