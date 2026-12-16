import pytest
from test_oracle import fixture, ingest

from competitive.database import DB, connect
from competitive.statistics import analyze, rate


def test_common_population_and_sides(tmp_path):
    a, b, c = fixture(), fixture("b"), fixture("c")
    b[0]["ban1"] = ""
    c[0]["pick1"] = ""
    a[0]["result"] = 1
    ingest(tmp_path, a + b + c)
    with connect(tmp_path / "test.db") as db:
        out = analyze(db)
        assert out["n"] == {
            "games": 3,
            "picks": 2,
            "bans": 2,
            "presence": 1,
            "role_games": 2,
        }
        x = out["rows"]["1"]
        assert (x["picks"], x["wins"], x["losses"], x["presence_count"]) == (2, 0, 1, 1)
        assert x["presence"] == 100 and x["win_rate"] == 0
        assert x["roles"]["SUP"] == 2
        assert x["role_rates"]["SUP"] == 100 and x["role_sample"] == 2
        assert out["rows"]["11"]["role_rates"]["TOP"] is None
        assert out["rows"]["11"]["win_rate"] is None
        for s in ["Blue", "Red", None]:
            rows = analyze(db, side=s)["rows"].values()
            for k, amount in [("picks", 2), ("bans", 2), ("presence_count", 2)]:
                assert sum(row[k] for row in rows) == amount * (5 if s else 10)
            for row in rows:
                assert row["wins"] + row["losses"] <= row["picks"]
                assert all(
                    row[k] is None or 0 <= row[k] <= 100
                    for k in ("win_rate", "presence", "pick_rate", "ban_rate")
                )
        mid = analyze(db, role="MID")["rows"]
        assert mid["1"]["pick_rate"] == 0 and mid["1"]["presence"] == 100
        assert mid["11"]["ban_rate"] == 100
        assert analyze(db, side="Red")["rows"]["1"]["picks"] == 0
        assert analyze(db, league="other")["rows"]["1"]["pick_rate"] is None
        assert analyze(db, ["16.22"])["n"]["games"] == 0
        assert rate(1, 3) == 100 / 3


def test_patch_pooling(tmp_path):
    rows = fixture() + fixture("b") + fixture("c")
    for r in rows[:12]:
        r["patch"] = "16.09"
    rows[0]["pick1"] = "C6"
    ingest(tmp_path, rows)
    with connect(tmp_path / "test.db") as db:
        data = analyze(db, ["16.09", "16.10"])
        assert data["n"]["picks"] == 2
        assert data["rows"]["1"]["pick_rate"] == 100


def test_reference_snapshot():
    if not DB.exists():
        pytest.skip("Base privada opcional")
    with connect() as db:
        digest = "3f72aeed1fcaf7cfa4eb1ce1da3cf363c1242d66b930b5dd9b7b42cc7783ed17"
        if (
            db.execute(
                "SELECT sha256 FROM batches ORDER BY id DESC LIMIT 1"
            ).fetchone()[0]
            != digest
        ):
            pytest.skip("Otra versión OE")
        data = analyze(db, ["16.23"])
        vi = data["rows"]["254"]
        assert data["n"]["games"] == 19
        assert [
            vi[k] for k in ("picks", "bans", "presence_count", "wins", "losses")
        ] == [5, 6, 11, 3, 2]
        assert vi["roles"]["JG"] == 5 and vi["win_rate"] == 60
        assert vi["sides"]["Red"]["win_rate"] is None
        assert data["leagues"] == {"HLL": 19}
        assert tuple(
            db.execute(
                "SELECT sum(picks),sum(bans),sum(picks AND bans) FROM eligibility"
            ).fetchone()
        ) == (29214, 28885, 28551)


def test_bounded_rotation():
    from competitive.rotation_audit import reconstruct

    if not DB.exists():
        pytest.skip("Sin base local")
    with connect() as db:
        assert reconstruct(db, "LOLTMNT05_90307") is None
        for gid, champion in zip(
            ["LOLTMNT03_337058", "LOLTMNT03_337069", "LOLTMNT03_337081"],
            ["Malphite", "Ryze", "Ambessa"],
        ):
            result = reconstruct(db, gid)
            if (
                result is None
                and not db.execute(
                    "SELECT 1 FROM games WHERE gameid=?", (gid,)
                ).fetchone()
            ):
                pytest.skip("Sin muestra LCK")
            assert result["picks"][0] == (1, "Red", 1, champion)
            assert len(result["events"]) == 20
            assert result["events"][0][2] == "Red"
            assert result["picks"][-1][1] == "Blue"
            assert result["full_draft_order_status"] == "RECONSTRUCTED"
