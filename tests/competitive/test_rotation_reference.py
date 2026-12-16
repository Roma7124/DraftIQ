"""Reference SQL. No call to the reconstruction logic to select the comparison games."""

from collections import Counter

import pytest

from competitive.conditional import opportunities
from competitive.database import DB, connect
from competitive.rotation_audit import reconstruct
from domain import sequence

RAW = """
SELECT g.gameid, g.first_pick, c.league, p.champion AS opening, r.champion AS reply1,
       s.champion AS reply2, c.season, g.date
FROM games g JOIN competitions c ON c.id=g.competition
JOIN eligibility e ON e.game=g.id
JOIN draft_actions p ON p.game=g.id AND p.kind='pick' AND p.side=g.first_pick AND p.ordinal=1
JOIN draft_actions r ON r.game=g.id AND r.kind='pick' AND r.side<>g.first_pick AND r.ordinal=1
JOIN draft_actions s ON s.game=r.game AND s.kind='pick' AND s.side=r.side AND s.ordinal=2
WHERE e.picks=1 AND g.first_pick='Blue' AND g.patch IN (?,?,?)
"""


@pytest.mark.parametrize(
    "size,total,opens,kalista", [(1, 19, 1, 1), (2, 46, 2, 1), (3, 289, 20, 2)]
)
def test_syndra_windows(size, total, opens, kalista):
    if not DB.exists():
        pytest.skip("OE local opcional")
    with connect() as db:
        if (
            db.execute(
                "SELECT sha256 FROM batches ORDER BY id DESC LIMIT 1"
            ).fetchone()[0]
            != "3f72aeed1fcaf7cfa4eb1ce1da3cf363c1242d66b930b5dd9b7b42cc7783ed17"
        ):
            pytest.skip("Referencia OE de otro corte")
        patches = ["16.23", "16.22", "16.20"][:size]
        games = list(db.execute(RAW, patches + [None] * (3 - size)))
        response = [r for r in games if r["opening"] == 134]
        second = [r for r in response if r["reply1"] == 429]
        assert (len(games), len(response), len(second)) == (total, opens, kalista)
        assert all(r["reply2"] == 888 for r in second)
        turns = sequence("Azul")
        for n, subset in [(6, games), (7, response), (8, second)]:
            h = [
                {**t, "id": i}
                for t, i in zip(
                    turns, ["950", "56", "84", "254", "117", "51", "134", "429"][:n]
                )
            ]
            info, rows = opportunities(
                db, patches, None, "Blue" if n == 6 else "Red", turns, h, {}
            )
            assert info["eligible"] == total and info["matched"] == len(subset)
            if n == 6:
                assert sum(row[1][0] == "134" for row in rows) == opens
            if n == 7:
                assert Counter(row[1] for row in rows) == Counter(
                    (str(r["reply1"]), str(r["reply2"])) for r in subset
                )
            if n == 8:
                assert all(row[1] == ("888",) for row in rows)
            if n > 6:
                assert info["ordinal"] == len(subset) and not info["exactMatched"]
                assert info["exactEligible"] == (13 if size > 1 else 0)
            assert all(row[2] is None for row in rows)


def test_lcp_reconstruction_does_not_swap_sides():
    if not DB.exists():
        pytest.skip("OE local opcional")
    with connect() as db:
        for gid, opening, other, first3 in [
            (
                "LOLTMNT01_482908",
                "Blue",
                "Red",
                ["Cassiopeia", "Jarvan IV", "Seraphine"],
            ),
            ("LOLTMNT01_484190", "Red", "Blue", ["Qiyana", "Ezreal", "Orianna"]),
        ]:
            if not db.execute("SELECT id FROM games WHERE gameid=?", (gid,)).fetchone():
                pytest.skip("Partida fuera del corte")
            r = reconstruct(db, gid)
            assert r["full_draft_order_status"] == "RECONSTRUCTED"
            assert [x[1] for x in r["picks"][:3]] == [opening, other, other]
            assert [x[3] for x in r["picks"][:3]] == first3
            assert r["events"][0][2] == opening
            assert r["events"][-1][2] == other
