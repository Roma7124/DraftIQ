from copy import deepcopy

from test_oracle import fixture, ingest

from domain import sequence
from opponent import decide
from recommend import Options, candidate_set, recommend

CAT = {str(i): {"name": f"C{i:02d}"} for i in range(1, 21)}
ORDER = [11, 12, 13, 14, 15, 16, 5, 10, 9, 4, 3, 8, 17, 18, 19, 20, 7, 2, 1, 6]


def test_public_only_40_turns(tmp_path, monkeypatch):
    ingest(tmp_path, fixture())
    db = tmp_path / "test.db"

    def fail(*args, **kwargs):
        raise AssertionError("Only public competitive evidence may be used")

    monkeypatch.setattr("personal.history", fail)
    checked = moves = matches = 0
    for side in ("Azul", "Rojo"):
        h = []
        for t, cid in zip(sequence(side), ORDER, strict=True):
            before = deepcopy(h)
            move = decide(h, side, [], CAT, db)
            assert before == h
            # Only IDs may be read. Roles, pools, notes and cached private evidence are untrusted.
            altered = [
                {
                    "id": x["id"],
                    "role": "JG",
                    "ours": not x["ours"],
                    "pool": {"1": "S"},
                    "note": "PROTECTED",
                    "personal": 777,
                }
                for x in h
            ]
            assert move == decide(altered, side, [], CAT, db)
            checked += 1
            if t["ours"]:
                assert move is None
            else:
                moves += 1
                assert move is not None and "PROTECTED" not in str(move)
                assert "16.10" in move["evidence"]
                assert move["reason"] not in (
                    "Respuesta",
                    "Protección",
                    "Sinergia",
                    "Ruptura de sinergia",
                )
                unused = {
                    str(i)
                    for i in (range(1, 11) if t["op"] == "pick" else range(11, 21))
                } - {x["id"] for x in h}
                assert move["baseline"] == min(unused, key=int)
                matches += move["id"] == move["baseline"]
                assert move["id"] not in {x["id"] for x in h}
            h.append({**t, "id": str(cid), "role": None})
        assert decide(h, side, [], CAT, db) is None
    assert (checked, moves, matches) == (40, 20, 16)
    print("Synthetic 20 opponent decisions, equal to baseline:", matches)


def test_fearless_precedes_priority_and_follow(tmp_path):
    ingest(tmp_path, fixture())
    db = tmp_path / "test.db"
    blocked = [str(i) for i in range(11, 19)]
    assert decide([], "Rojo", blocked, CAT, db)["id"] == "19"
    assert decide([], "Rojo", list(CAT), CAT, db) is None
    assert decide([], "Rojo", [], CAT, tmp_path / "missing") is None
    turns = sequence("Azul")
    h = [{**turns[i], "id": str(cid), "role": None} for i, cid in enumerate(ORDER[:7])]
    state = {"turns": turns, "history": h, "blocked": [str(i) for i in range(1, 10)]}
    options = Options(rev=0, mode="meta")
    report = candidate_set(state, CAT, options, db, None)
    assert report["consecutive"] and "NO_FOLLOW" in report["warnings"]
    assert [x["id"] for x in report["candidates"]] == ["10"]
    out = recommend(state, CAT, options, db, None)
    # Presence also includes ban-only entries even though there is no role evidence to pick them.
    assert [x["id"] for x in out["baseline"]] == ["10", "17", "18", "19", "20"]
    assert [x["id"] for x in out["items"]] == ["10"]


def test_direct_context_and_fearless(tmp_path):
    games = []
    for i in range(8):
        rows = fixture(str(i))
        if i < 4:
            for row in rows:
                row["result"] = 1 - row["result"]
        else:
            rows[6]["pick5"] = "C20"
            rows[7]["champion"] = "C20"
            rows[6]["ban5"] = "C10"
        games.extend(rows)
    ingest(tmp_path, games)
    h = [{"id": str(cid)} for cid in [11, 12, 13, 14, 15, 16, 10]]
    move = decide(h, "Azul", [], CAT, tmp_path / "test.db")
    assert move["reason"] == "Respuesta"
    assert move["id"] == "5" and move["baseline"] == "1"
    assert "4/4" in move["evidence"]
    other = decide(h, "Azul", ["5"], CAT, tmp_path / "test.db")
    assert other["id"] != "5" and other["reason"] != "Respuesta"


def test_position_preservation_compares_consequences_not_only_role_count():
    from opponent import preserve_positions

    public = {
        "turn": {"ours": False},
        "public_roles": {
            "cass": {"MID": 54, "ADC": 3, "TOP": 1},
            "syndra": {"MID": 85},
            "carry": {"ADC": 22},
        },
        "candidates": [
            {"id": "syndra", "options": [{"role": "MID"}], "context": []},
            {"id": "carry", "options": [{"role": "ADC"}], "context": []},
        ],
    }
    catalog = {c: {"name": c} for c in public["public_roles"]}
    prior = [{"op": "pick", "ours": False, "id": "cass", "role": None}]
    assert [
        x["id"] for x in preserve_positions(public, prior, catalog)["candidates"]
    ] == ["carry"]
    # When the player deliberately locks an off-meta ADC, preserve that choice.
    prior[0]["role"] = "ADC"
    assert [
        x["id"] for x in preserve_positions(public, prior, catalog)["candidates"]
    ] == ["syndra"]
