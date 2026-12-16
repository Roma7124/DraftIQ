import pytest

from competitive.database import (
    connect,
    patch_label,
    select_games,
    set_target,
    target,
    window,
)


def test_windows(tmp_path):
    path = tmp_path / "test.db"
    with connect(path, write=True) as db:
        assert window(db) == []
        db.execute("INSERT INTO competitions VALUES (1,'L',2026,'')")
        db.execute("INSERT INTO batches VALUES (1,'file','hash','date','v','v',0,0,0)")
        for i, patch in enumerate(["16.09", "16.10", None], 1):
            if patch:
                db.execute(
                    "INSERT INTO patches VALUES (?,16,?)", (patch, int(patch[-2:]))
                )
            db.execute(
                """INSERT INTO games(id,gameid,batch,fingerprint,competition,date,patch,order_status)
              VALUES (?,?,1,'hash',1,'2026',?,'INCOMPLETE')""",
                (i, str(i), patch),
            )
            db.execute("INSERT INTO eligibility VALUES (?,0,0,0,0,0,0,0)", (i,))
        set_target(db, "16.24")
    with connect(path) as db:
        assert [r["patch"] for r in select_games(db)] == ["16.10"]
        assert len(list(select_games(db, ["16.9", "16.10", "16.09"]))) == 2
        assert target(db) == "16.24"
        assert list(select_games(db, use_target=True)) == []
        assert not list(select_games(db, league="missing"))
        assert not list(select_games(db, tournament="unknown"))
        with pytest.raises(ValueError):
            patch_label("16.24.1")
        with pytest.raises(ValueError):
            window(db, [])
    with pytest.raises(ValueError), connect(path, write=True) as db:
        set_target(db, "16.10")
        raise ValueError("abort")
    with connect(path) as db:
        assert target(db) == "16.24"
