import csv

import pytest

from competitive.database import connect
from competitive.oracle import FIELDS, ROLES, import_files

CAT = ("test", {f"C{i}": i for i in range(1, 21)})


def fixture(gid="example", first="Red"):
    rows = []
    for n, side in enumerate(["Blue", "Red"]):
        shared = {
            "gameid": gid,
            "league": "X",
            "year": "2026",
            "date": "2026-01-01 11:00:00",
            "game": "1",
            "patch": "16.10",
            "side": side,
            "teamid": side,
            "teamname": side,
            "firstPick": int(side == first),
            "result": n,
        }
        for i in range(1, 6):
            shared[f"ban{i}"] = f"C{10 + n * 5 + i}"
        rows.append(
            {
                **shared,
                "position": "team",
                **{f"pick{i}": f"C{n * 5 + i}" for i in range(1, 6)},
            }
        )
        for i, role in enumerate(ROLES, 1):
            slot = n * 5 + i
            rows.append(
                {
                    **shared,
                    "participantid": slot,
                    "position": role,
                    "champion": f"C{n * 5 + 6 - i}",
                    "playerid": slot,
                }
            )
    return rows


def ingest(tmp_path, rows):
    f = tmp_path / "fixture.csv"
    with f.open("w", newline="") as stream:
        w = csv.DictWriter(stream, FIELDS)
        w.writeheader()
        w.writerows(rows)
    return import_files([f], tmp_path / "test.db", catalog=CAT)[0]


def test_reimport_and_rollback(tmp_path):
    data = fixture() + fixture("second", "Blue")
    assert ingest(tmp_path, data)[2] == 2
    assert ingest(tmp_path, data)[1] == "unchanged"
    for r in data[:12]:
        r["patch"] = "16.11"
    assert ingest(tmp_path, data)[2] == 1
    for r in data[:12]:
        r["patch"] = "16.12"
    with pytest.raises(ValueError):
        ingest(tmp_path, data[:-1])
    with connect(tmp_path / "test.db") as db:
        assert db.execute("SELECT count(*) FROM batches").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM revisions").fetchone()[0] == 3
        assert db.execute("SELECT count(*) FROM draft_actions").fetchone()[0] == 40
        assert (
            db.execute("SELECT count(global_order) FROM draft_actions").fetchone()[0]
            == 0
        )
        row = db.execute("SELECT * FROM coverage WHERE gameid='example'").fetchone()
        assert (
            row["patch"] == "16.11"
            and row["first_pick"] == "Red"
            and row["winner"] == "Red"
        )
        assert row["picks"] == row["bans"] == row["matchups"] == 1
        assert row["rotations"] == row["validated_order"] == 0
        assert row["order_status"] == "TEAM_ORDER_ONLY"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    assert ingest(tmp_path, fixture("third"))[2] == 1
    with connect(tmp_path / "test.db") as db:
        assert db.execute("SELECT count(*) FROM games").fetchone()[0] == 3


@pytest.mark.parametrize(
    "change,issue,picks,bans,matchups",
    [
        ({"ban1": ""}, "incomplete_or_duplicate_ban", 1, 0, 1),
        ({"ban1": "C1"}, "pick_ban_overlap", 0, 0, 0),
        ({"pick1": "C6"}, "pick_lineup_conflict", 0, 1, 0),
        ({"pick1": "unmapped"}, "unmapped_champion", 0, 1, 1),
        ({"result": 1}, "invalid_result", 1, 1, 1),
        ({"teamid": ""}, "team_id", 1, 1, 1),
        ({"firstPick": ""}, "unknown_first_pick", 1, 1, 1),
    ],
)
def test_quality(tmp_path, change, issue, picks, bans, matchups):
    data = fixture()
    data[0].update(change)
    ingest(tmp_path, data)
    with connect(tmp_path / "test.db") as db:
        assert db.execute("SELECT 1 FROM issues WHERE reason=?", (issue,)).fetchone()
        assert tuple(
            db.execute("SELECT picks,bans,matchups FROM eligibility").fetchone()
        ) == (picks, bans, matchups)


def test_missing_patch_and_roles(tmp_path):
    data = fixture()
    for r in data:
        r["patch"] = ""
    data[1]["position"] = "unknown"
    ingest(tmp_path, data)
    with connect(tmp_path / "test.db") as db:
        assert tuple(
            db.execute(
                "SELECT patch,positions,synergies,matchups FROM coverage"
            ).fetchone()
        ) == (None, 0, 1, 0)


def test_order_uses_team_columns_not_participant_order(tmp_path):
    ingest(tmp_path, fixture())
    with connect(tmp_path / "test.db") as db:
        assert (
            db.execute("SELECT champion_raw FROM participants WHERE slot=1").fetchone()[
                0
            ]
            == "C5"
        )
        assert (
            db.execute(
                "SELECT champion_raw FROM draft_actions WHERE side='Blue' AND ordinal=1 AND kind='pick'"
            ).fetchone()[0]
            == "C1"
        )
        assert (
            db.execute(
                "SELECT count(*) FROM draft_actions WHERE kind='ban'"
            ).fetchone()[0]
            == 10
        )
        assert db.execute("SELECT first_ban FROM games").fetchone()[0] is None


def test_duplicate_action_and_player_id(tmp_path):
    data = fixture()
    data[0]["ban2"] = "C11"
    data[2]["playerid"] = 1
    ingest(tmp_path, data)
    with connect(tmp_path / "test.db") as db:
        assert {r[0] for r in db.execute("SELECT reason FROM issues")} == {
            "player_id",
            "incomplete_or_duplicate_ban",
        }
        assert tuple(db.execute("SELECT picks,bans FROM eligibility").fetchone()) == (
            1,
            0,
        )


def test_invalid_updates_keep_previously_committed_data(tmp_path):
    ingest(tmp_path, fixture())
    path = tmp_path / "test.db"
    broken = tmp_path / "bad.csv"
    broken.write_text("gameid,side\n1,Blue\n")
    with pytest.raises(ValueError):
        import_files([broken], path, catalog=CAT)
    with pytest.raises(ValueError):
        ingest(tmp_path, fixture("same") + fixture("other") + fixture("same"))
    with connect(path) as db:
        assert [r[0] for r in db.execute("SELECT gameid FROM games")] == ["example"]
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_final_champion_banned_without_corresponding_pick(tmp_path):
    rows = fixture()
    rows[0].update(pick1="C11", ban1="C1")
    ingest(tmp_path, rows)
    with connect(tmp_path / "test.db") as db:
        assert tuple(
            db.execute(
                "SELECT picks,bans,synergies,matchups FROM eligibility"
            ).fetchone()
        ) == (0, 0, 0, 0)
