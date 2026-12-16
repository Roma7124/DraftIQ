"""Synthetic drafts have no bearing on professional frequencies."""

import pytest
from test_oracle import fixture, ingest

from competitive.conditional import adjusted, opportunities
from competitive.database import connect, set_target
from competitive.rotation_audit import reconstruct
from domain import Player, roles, sequence
from recommend import Options, recommend

CAT = {str(i): {"name": f"C{i:02}"} for i in range(1, 21)}
BLUE = [11, 16, 12, 17, 13, 18, 1, 6, 7, 2, 3, 8, 19, 14, 20, 15, 9, 4, 5, 10]
RED = [16, 11, 17, 12, 18, 13, 6, 1, 2, 7, 8, 3, 14, 19, 15, 20, 4, 9, 10, 5]


def game(gid="a", first="Blue"):
    rows = fixture(gid, first)
    for r in rows:
        r.update(league="LCK", split="Cup", date="2026-02-01 00:00:00")
    return rows


def state(ids, side="Azul", blocked=()):
    turns = sequence(side)
    return {
        "history": [{**t, "id": str(i), "role": None} for t, i in zip(turns, ids)],
        "turns": turns,
        "blocked": list(blocked),
        "team": {
            r: Player(name=r + "#A", status="CONFIRMED").model_dump() for r in roles
        },
    }


def query(db, ids, side="Azul", filter_side=None, availability=None):
    s = state(ids, side)
    return opportunities(
        db,
        ["16.10"],
        None,
        filter_side,
        s["turns"],
        s["history"],
        CAT,
        availability=availability,
    )


@pytest.mark.parametrize("opening,order", [("Blue", BLUE), ("Red", RED)])
def test_all_turns_both_perspectives(tmp_path, opening, order):
    ingest(tmp_path, game(first=opening))
    with connect(tmp_path / "test.db") as db:
        events = reconstruct(db, "a")["events"]
        assert [int(x[-1][1:]) for x in events] == order
        for side in ("Azul", "Rojo"):
            for n, c in enumerate(order):
                actor = events[n][2]
                info, rows = query(db, order[:n], side, actor)
                assert info["reconstructed"] == info["matched"] == 1
                assert rows[0][1][0] == str(c)
                if info["block"]:
                    assert n in (7, 9, 17) and rows[0][1][1] == str(order[n + 1])
                other = "Blue" if actor == "Red" else "Red"
                assert not query(db, order[:n], side, other)[1]
        # Previous composition matters for bans and final pick.
        for n in (12, 13, 14, 15, 19):
            wrong = order[:n]
            wrong[6] = order[19]
            assert not query(db, wrong)[1]


def test_ordinal_only_and_missing_evidence(tmp_path):
    rows = fixture("other", "Blue")
    incomplete = game("missing-ban")
    incomplete[0]["ban4"] = ""
    bad = game("conflict")
    bad[0]["ban1"] = "C1"
    unknown = game("unknown")
    unknown[0]["firstPick"] = ""
    prior = game("old-rule")
    for row in prior:
        row["date"] = "2026-01-13 11:00:00"
    ingest(tmp_path, rows + incomplete + bad + unknown + prior)
    with connect(tmp_path / "test.db") as db:
        assert reconstruct(db, "other") is None
        assert reconstruct(db, "old-rule") is None
        info, _ = query(db, BLUE[:6])
        assert (info["total"], info["opening"], info["reconstructed"]) == (5, 2, 1)
        r = reconstruct(db, "missing-ban")
        assert (
            r["full_draft_order_status"] == "UNKNOWN"
            and len(r["picks"]) == 10
            and not r["events"]
        )
        assert not query(db, BLUE[:13])[1]
        assert query(db, BLUE[:7])[0]["matched"] == 1
        for n in (7, 8, 9, 19):
            s = state(BLUE[:n])
            stats, choices = opportunities(
                db, ["16.10"], "X", None, s["turns"], s["history"], CAT
            )
            assert stats["exactEligible"] == 0 and stats["ordinal"] == int(n in (7, 8))
            assert bool(choices) == (n in (7, 8))


def test_verified_trace_and_malformed_trace(tmp_path):
    ingest(tmp_path, fixture("observed", "Blue"))
    with connect(tmp_path / "test.db", write=True) as db:
        db.execute("UPDATE games SET order_status='OBSERVED'")
        db.execute("UPDATE eligibility SET validated_order=1")
        assert not reconstruct(db, "observed")
        db.executemany(
            "UPDATE draft_actions SET global_order=? WHERE champion=?",
            enumerate(BLUE, 1),
        )
        assert query(db, BLUE[:7])[0]["observed"] == 1
        db.execute("UPDATE draft_actions SET global_order=NULL WHERE global_order=7")
        assert not query(db, BLUE[:17])[1]


def test_denominators_order_and_r2(tmp_path):
    normal = game()
    reverse = game("b")
    reverse[6].update(pick1="C7", pick2="C6")
    changed = game("c")
    changed[6].update(pick1="C8", pick3="C6")
    # Game c bans C6 early and moves C20 into its lineup.
    changed[6].update(pick3="C20", ban5="C16", ban1="C6")
    changed[11]["champion"] = "C20"
    ingest(tmp_path, normal + reverse + changed)
    path = tmp_path / "test.db"
    with connect(path) as db:
        info, rows = query(db, BLUE[:7])
        assert info["matched"] == 3 and adjusted(rows, ("6",)) is None
        allowed = {k: set(CAT) for k in ("a", "b", "c")}
        _, rows = query(db, BLUE[:7], availability=allowed)
        assert adjusted(rows, ("6", "7")) == {"hits": 2, "total": 2}
        # Independent SQL for this fixture with a known initial roster, all blue-first.
        # The first three bans per team and B1 are unavailable at R1.
        sql = """
            SELECT sum(x.champion=6),sum(x.champion IN (6,7) AND y.champion IN (6,7)),count(*)
            FROM draft_actions x JOIN draft_actions y ON y.game=x.game AND y.side=x.side
            WHERE x.kind='pick' AND x.ordinal=1 AND x.side='Red'
              AND y.kind='pick' AND y.ordinal=2
              AND NOT EXISTS (
                SELECT 1 FROM draft_actions z WHERE z.game=x.game AND z.champion IN (6,7)
                AND ((z.kind='ban' AND z.ordinal<=3) OR (z.kind='pick' AND z.side='Blue' AND z.ordinal=1))
              )
            """
        assert tuple(db.execute(sql).fetchone()) == (1, 2, 2)
        assert adjusted(rows, ("6",)) == {"hits": 1, "total": 2}
        assert adjusted(rows, ("11",)) is None
        assert adjusted(rows, ("4",)) == {"hits": 0, "total": 3}
        assert query(db, BLUE[:8])[0]["matched"] == 1
        assert query(db, BLUE[:7] + [9])[0]["matched"] == 0
        assert query(db, BLUE[:6] + [5, 6])[0]["matched"] == 0
    opt = Options(mode="meta", rev=0)
    out = recommend(state(BLUE[:7]), CAT, opt, path, None)
    p = out["conditional"]["pairs"][0]
    assert (p["hits"], p["ordered"], p["reverse"]) == (2, 1, 1)
    assert len({frozenset(r["ids"]) for r in out["conditional"]["pairs"]}) == 2
    assert "6" not in {
        c
        for row in recommend(state(BLUE[:7], blocked=["6"]), CAT, opt, path, None)[
            "conditional"
        ]["pairs"]
        for c in row["ids"]
    }


def test_tournament_double_pick_and_no_leakage(tmp_path):
    ingest(tmp_path, game())
    path = tmp_path / "test.db"
    with connect(path, write=True) as db:
        set_target(db, "16.10")
    s = state(BLUE[:7], "Rojo")
    s["team"]["TOP"]["pool"] = {"6": "S", "7": "A"}
    s["team"]["JG"]["pool"] = {"7": "C"}
    for r, c in (("MID", "8"), ("ADC", "9"), ("SUP", "10")):
        s["team"][r]["pool"] = {c: "A"}

    def duos(**kw):
        return recommend(s, CAT, Options(mode="tournament", rev=0, **kw), path, None)[
            "conditional"
        ]["pairs"]

    assert not duos()
    s["team"]["JG"]["pool"]["7"] = "B"
    assert not duos()
    pair = duos(role="TOP", training=True)[0]
    assert pair["ids"] == ["6", "7"]
    assert [[o["role"] for o in r] for r in pair["roles"]] == [["TOP", "JG"]]
    s["team"]["JG"]["status"] = "PENDING"
    assert not duos(training=True)
    empty = recommend(s, CAT, Options(rev=0, patches=["16.11"]), path, None)
    assert empty["conditional"]["matched"] == 0 and not empty["conditional"]["singles"]
    assert all(
        p["hits"] == 0 and p["adjusted"] is None for p in empty["conditional"]["pairs"]
    )
    assert not recommend(
        s, CAT, Options(rev=0, mode="meta", patches=["16.11"]), path, None
    )["conditional"]["pairs"]
