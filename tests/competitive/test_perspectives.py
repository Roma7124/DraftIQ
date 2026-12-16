from copy import deepcopy

from test_oracle import fixture, ingest

from domain import Action, Player, apply, roles, sequence
from recommend import Options, recommend
from review_draft import inspect


def test_40_perspectives(tmp_path, monkeypatch):
    ingest(tmp_path, fixture())
    path = tmp_path / "test.db"
    cat = {str(i): {"name": f"C{i:02d}"} for i in range(1, 21)}

    def local(_, name, r):
        return {
            "rows": [
                {"id": c, "n": 7 if name.startswith("own") else 13, "wins": 3}
                for c in cat
            ]
        }

    monkeypatch.setattr("personal.history", local)
    order = [11, 12, 13, 14, 15, 16, 5, 10, 9, 4, 3, 8, 17, 18, 19, 20, 7, 2, 1, 6]
    checked = 0
    for side in ("Azul", "Rojo"):
        turns = sequence(side)
        s = {
            "turns": turns,
            "links": {},
            "history": [],
            "team": {
                r: Player(
                    name="own" + r + "#a", pool=dict.fromkeys(cat, "A")
                ).model_dump()
                for r in roles
            },
            "rival": {
                r: Player(
                    name="opp" + r + "#b", pool=dict.fromkeys(cat, "C")
                ).model_dump()
                for r in roles
            },
        }
        for i, (t, cid) in enumerate(zip(turns, order, strict=True)):
            before = deepcopy(s)
            d = recommend(s, cat, Options(rev=i), path, True)
            assert s == before and d["items"]
            focus = t["ours"] if t["op"] == "pick" else not t["ours"]
            for item in d["items"]:
                assert bool(item["risk"]) == (t["op"] == "ban" and t["ours"])
                for o in item["options"]:
                    assert o["personal"]["n"] == (7 if focus else 13)
                    assert o["grade"] == ("A" if focus else "?")
                for pair in item["context"]:
                    other = next(
                        x for x in s["history"] if int(x["id"]) == pair["other"]
                    )
                    assert (pair["type"] == "synergy") == (other["ours"] == focus)
                    assert pair["wins"] == int(int(item["id"]) > 5)
            checked += 1
            s["history"] = apply(s["history"], Action(**t, id=str(cid)), turns, cat)
        before = deepcopy(s)
        report = inspect(s, Options(rev=20), path, None)
        assert before == s
        assert len(report["matches"]) == 5
        assert all(m["pair"]["wins"] == int(side == "Rojo") for m in report["matches"])
        for team in report["duos"]:
            assert len({frozenset([x["a"], x["b"]]) for x in team}) == 10
            assert all(x["pair"]["n"] == 1 for x in team)
        missing = inspect(s, Options(rev=20, patches=["16.99"]), path, None)
        assert not any(m["pair"] for m in missing["matches"])
    assert checked == 40
