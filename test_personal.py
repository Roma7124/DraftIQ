import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from personal import DAY, DB, ROLES, history, reason


def test_rules():
    ps = [
        {
            "teamId": 100 + 100 * (i // 5),
            "teamPosition": r,
            "puuid": i,
            "championId": i,
            "win": i < 5,
        }
        for i, r in enumerate(list(ROLES) * 2)
    ]
    g = {"participants": ps, "queueId": 420}
    assert reason(g) is None
    ps[0]["gameEndedInEarlySurrender"] = True
    assert reason(g) == "early"
    ps[0]["gameEndedInEarlySurrender"] = False
    ps[1]["win"] = False
    assert reason(g) == "result"


def test_dates(tmp_path):
    path = tmp_path / "test.sqlite"
    assert not history(path, "x", "TOP")["available"]
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""CREATE TABLE accounts(uid,alias); INSERT INTO accounts VALUES(1,'x');
        CREATE TABLE games(id,queue,started,patch,excluded); CREATE TABLE appearances(game,uid,champ,role,won);""")
        for i, d in enumerate([7, 30, 90, 91]):
            db.execute(
                "INSERT INTO games VALUES(?,420,?,'16.20',NULL)", (i, (100 - d) * DAY)
            )
            db.execute("INSERT INTO appearances VALUES(?,1,'2','TOP',0)", (i,))
    x = history(path, "X", "TOP", now=100 * DAY)["rows"][0]
    assert x["wr"] == 0 and x["activity"] == [1, 2, 3]
    assert history(path, "x", "TOP", days=0, now=100 * DAY)["rows"][0]["n"] == 4
    assert history(path, "x", "TOP", 440)["rows"] == []
    assert history(path, "x", "TOP", days=0, patch="16.21")["rows"] == []


def test_reference():
    requested = os.environ.get("DRAFTIQ_PERSONAL_REFERENCE")
    if not requested:
        pytest.skip("Requiere el snapshot privado original de la comparación")
    source = Path(requested).resolve()
    if not DB.is_file() or not (source / "draftiq.sqlite3").is_file():
        pytest.skip("Instantánea privada no disponible")
    excluded = set()
    mapping = {}
    for f in (source / "matches").glob("*.json"):
        raw = json.loads(f.read_bytes())
        for p in raw["info"]["participants"]:
            mapping[p["championName"]] = str(p["championId"])
            if p.get("gameEndedInEarlySurrender"):
                excluded.add(raw["metadata"]["matchId"])
    with closing(
        sqlite3.connect(
            (source / "draftiq.sqlite3").as_uri() + "?mode=ro&immutable=1", uri=True
        )
    ) as db:
        now = int(datetime(2026, 12, 13, tzinfo=UTC).timestamp() * 1000)
        total = 0
        for name, assigned in db.execute(
            "select riot_id,assigned_role from players join team_members using(player_id)"
        ):
            for queue, days, r in [(420, 0, ""), (440, 0, ""), (420, 90, assigned)]:
                rows = history(DB, name, ROLES.get(r, ""), queue, days, now=now)["rows"]
                ref = db.execute(
                    """SELECT champion_name,observed_position,count(distinct match_id),sum(win),100.0*avg(win)
                FROM participants JOIN players USING(puuid) JOIN matches USING(match_id)
                WHERE riot_id=? AND queue_id=? AND (?='' OR observed_position=?)
                AND (?=0 OR julianday(started_at)>=julianday('2026-12-13')-?)
                AND match_id NOT IN (SELECT match_id FROM participants GROUP BY match_id HAVING sum(win)<>5)
                AND match_id NOT IN ("""
                    + ",".join("?" for _ in excluded)
                    + ") GROUP BY 1,2",
                    (name, queue, r, r, days, days, *excluded),
                ).fetchall()
                assert len(rows) == len(ref)
                lookup = {(x["id"], x["role"]): x for x in rows}
                for champ, role, n, w, wr in ref:
                    x = lookup[mapping[champ], ROLES[role]]
                    assert (x["n"], x["wins"]) == (n, w)
                    assert x["wr"] == pytest.approx(wr)
                    if not days:
                        total += n
        assert total == 796


def test_simulation():
    from riot_sim import Simulation

    times = [0]

    def sleep(d):
        times.append(times[-1] + d)

    replies = iter(
        [
            (429, {"Retry-After": "4"}, None),
            (503, {}, None),
            (200, {}, {"puuid": "u"}),
            (200, {}, ["known"] * 100),
            (200, {}, ["a", "a"]),
            (
                200,
                {},
                {
                    "metadata": {"matchId": "a", "participants": ["u"]},
                    "info": {"queueId": 420},
                },
            ),
        ]
    )
    sim = Simulation(lambda *_: next(replies), lambda: times[-1], sleep)
    batch, end = sim.batch("a#b", "u", 420, 90000, 100000, {"known"})
    assert list(batch) == ["a"] and end == 100000 and times == [0, 4, 6]
    for status in (401, 403):
        sim.reply = lambda *_, status=status: (status, {}, None)
        with pytest.raises(RuntimeError):
            sim.batch("a#b", "u", 420, 1, 2, set())
    sim.reply = lambda *_: (200, {}, None)
    for _ in range(101):
        sim.request("", {})
    assert times[-1] >= 120
