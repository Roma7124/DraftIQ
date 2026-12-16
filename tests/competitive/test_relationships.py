from collections import Counter
from time import perf_counter

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_oracle import fixture, ingest

from competitive.api import router
from competitive.database import DB, connect
from competitive.statistics import relationships


def test_pairs(tmp_path):
    ingest(tmp_path, fixture())
    with connect(tmp_path / "test.db") as db:
        unique = {}
        perspectives = {}
        for a in range(1, 11):
            side = "Blue" if a <= 5 else "Red"
            rows = relationships(db, a, side=side)["rows"]
            assert len(rows) == 9
            for row in rows:
                b = row["other"]
                perspectives[a, b] = row
                unique[tuple(sorted((a, b)))] = row
        assert len(perspectives) == 90 and len(unique) == 45
        assert Counter(x["type"] for x in unique.values()) == {
            "direct": 5,
            "indirect": 20,
            "synergy": 20,
        }
        assert sum(x["botlane"] for x in unique.values()) == 2
        for (a, b), x in perspectives.items():
            y = perspectives[b, a]
            assert x["base_a"] == y["base_b"]
            assert x["delta_a"] == y["delta_b"]
            assert x["wins"] == y["wins" if x["type"] == "synergy" else "losses"]
            assert x["wins"] + x["losses"] == x["n"] == 1


def test_bases(tmp_path):
    second = fixture("b")
    for r in second:
        r["result"] = 1 - r["result"]
    second[7]["champion"], second[8]["champion"] = "C9", "C10"
    bad = fixture("bad")
    bad[0]["result"] = 1
    incomplete = fixture("incomplete")
    incomplete[0]["pick1"] = ""
    ingest(tmp_path, fixture() + second + bad + incomplete)
    app = FastAPI()
    app.include_router(router(tmp_path / "test.db"))
    c = TestClient(app)
    url = "/api/competitive/relationships?champion=5"
    d = c.get(url + "&role=TOP&type=direct&side=Blue").json()
    assert d["eligible"] == 2
    x = next(r for r in d["rows"] if r["other"] == 10)
    assert x["n"] == 1 and x["wr"] == 0 and x["delta_a"] == -50
    assert x["base_a"] == {"n": 2, "wr": 50} and x["base_b"] == {"n": 1, "wr": 100}
    assert x["delta_b"] == 0
    for f in ["patch=16.22", "league=Y", "side=Red", "role=MID", "type=botlane"]:
        assert c.get(url + "&" + f).json()["rows"] == []
    assert c.get(url + "&type=bad").status_code == 422
    assert c.get(url + "&target=true&patch=16.10").status_code == 400


@pytest.mark.skipif(not DB.exists(), reason="Base privada opcional")
def test_sql_reference():
    with connect() as db:
        for patch in ["16.23", "16.22"]:
            start = perf_counter()
            out = relationships(db, 254, [patch])
            print(
                patch, len(out["rows"]), round((perf_counter() - start) * 1000, 1), "ms"
            )
            # Reference from recorded team picks and team results, without scope or coverage.
            ref = db.execute(
                """
            WITH valid AS (
              SELECT g.id,t.side FROM games g JOIN eligibility e ON e.game=g.id
              JOIN game_teams t ON t.game=g.id AND t.result_raw='1'
              WHERE patch=? AND e.picks AND e.positions AND g.winner IS NOT NULL
            ), roster AS (
              SELECT d.game,d.side,d.champion,p.role,v.side=d.side won FROM valid v
              JOIN draft_actions d ON d.game=v.id AND d.kind='pick'
              JOIN participants p ON p.game=d.game AND p.champion=d.champion
            )
            SELECT a.role,b.champion,b.role,a.side=b.side,count(distinct a.game),sum(a.won)
            FROM roster a JOIN roster b ON b.game=a.game AND b.champion<>254
            WHERE a.champion=254 GROUP BY 1,2,3,4""",
                (patch,),
            ).fetchall()
            assert {tuple(x) for x in ref} == {
                (
                    x["role"],
                    x["other"],
                    x["other_role"],
                    x["type"] == "synergy",
                    x["n"],
                    x["wins"],
                )
                for x in out["rows"]
            }

            bases = {
                (cid, role): (n, wr)
                for cid, role, n, wr in db.execute(
                    """
                SELECT p.champion,p.role,count(distinct p.game),100.0*avg(t.result_raw)
                FROM participants p JOIN games g ON g.id=p.game
                JOIN eligibility e ON e.game=g.id JOIN game_teams t ON t.game=g.id AND p.side=t.side
                WHERE g.patch=? AND e.picks AND e.positions AND g.winner IS NOT NULL
                GROUP BY 1,2""",
                    (patch,),
                )
            }
            for row in out["rows"]:
                for field, key in [
                    ("base_a", (254, row["role"])),
                    ("base_b", (row["other"], row["other_role"])),
                ]:
                    n, wr = bases[key]
                    assert row[field]["n"] == n
                    assert row[field]["wr"] == pytest.approx(wr)
