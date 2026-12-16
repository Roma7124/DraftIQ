"""Exact G1 action history, replayed without identities or real session writes."""

import json
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from test_oracle import fixture, ingest

from catalog import load
from competitive.database import DB, connect, set_target
from domain import Player, roles, sequence
from opponent import decide
from server import create

G1 = (
    "Nocturne",
    "Qiyana",
    "Vi",
    "Aurelion Sol",
    "Locke",
    "Olaf",
    "Aurora",
    "Cassiopeia",
    "Trundle",
    "Lee Sin",
    "Ezreal",
    "Syndra",
    "Seraphine",
    "Rumble",
    "Gnar",
    "Alistar",
    "Jarvan IV",
    "Gragas",
    "Braum",
    "Lulu",
)


def test_scope_freezes_target_and_changes_only_on_new_board(tmp_path):
    a, b = fixture("a"), fixture("b")
    for row in b:
        row["patch"] = "16.11"
    ingest(tmp_path, a + b)
    competitive = tmp_path / "test.db"
    with connect(competitive, write=True) as db:
        set_target(db, "16.10")
    initial = {r: Player(name=r + "#test").model_dump() for r in roles}
    app = create(
        tmp_path / "session",
        {"version": "test"},
        {str(i): {"name": f"C{i}"} for i in range(1, 21)},
        initial,
        competitive_path=competitive,
    )
    c = TestClient(app)
    s = c.get("/api/state").json()

    def post(**body):
        nonlocal s
        r = c.post("/api/state", json={"rev": s["rev"], **body})
        r.raise_for_status()
        s = r.json()

    post(config={"side": "Rojo"})
    post(training={"op": "auto"})
    post(
        training={
            "op": "step",
            "filters": {
                "rev": s["rev"],
                "mode": "tournament",
                "league": "X",
                "role": "JG",
            },
        }
    )
    assert (
        s["scope"]["patches"] == ["16.10"]
        and "16.10" in s["history"][0]["decision"]["evidence"]
    )
    with connect(competitive, write=True) as db:
        set_target(db, "16.11")
    post(
        action={"op": "ban", "id": "12", "ours": True},
        scope_options={"rev": s["rev"], "patches": ["16.11"]},
    )
    assert s["scope"]["patches"] == ["16.10"]
    rec = c.post(
        "/api/recommendations",
        json={"rev": s["rev"], "mode": "tournament", "league": "unseen"},
    ).json()
    final = c.post(
        "/api/projection", json={"rev": s["rev"], "patches": ["16.11"]}
    ).json()
    assert rec["patches"] == final["coverage"]["filters"]["patches"] == ["16.10"]
    assert final["coverage"]["filters"]["league"] == "X"
    post(action={"op": "reset"})
    assert s.get("scope") is None


@pytest.mark.skipif(
    not DB.exists(), reason="Requiere instantánea competitiva privada local"
)
def test_saved_g1_replay_and_fearless_g2(tmp_path):
    manifest, catalog = load()
    names = {x["name"]: cid for cid, x in catalog.items()}
    if any(name not in names for name in G1):
        pytest.skip("Requiere catálogo G1")
    source = tmp_path / "competitive.sqlite"
    with connect() as src, closing(sqlite3.connect(source)) as dest:
        src.backup(dest)
    with connect(source, write=True) as db:
        set_target(db, "16.20")
    draft = tmp_path / "session"
    initial = {
        r: Player(
            name=r + "#test",
            status="CONFIRMED",
            pool={names[n]: "A", names["Rumble"]: "A"},
        ).model_dump()
        for r, n in zip(
            roles, ("Gragas", "Lee Sin", "Aurora", "Ezreal", "Braum"), strict=True
        )
    }
    # Match the saved distinction: accepted proposal, no manual Braum grade.
    initial["SUP"]["pool"].pop(names["Braum"])
    initial["SUP"]["pool"][names["Nautilus"]] = "A"
    initial["SUP"]["suggestions"] = {"SUP": {names["Braum"]: "A"}}
    app = create(draft, manifest, catalog, initial, competitive_path=source)
    c = TestClient(app)
    s = c.get("/api/state").json()

    def post(**body):
        nonlocal s
        r = c.post("/api/state", json={"rev": s["rev"], **body})
        r.raise_for_status()
        s = r.json()

    post(training={"op": "create", "best": 5, "fearless": True})
    for j, (turn, name) in enumerate(zip(sequence("Azul"), G1, strict=True)):
        if j in (9, 17):
            report = c.post(
                "/api/recommendations", json={"rev": s["rev"], "mode": "tournament"}
            ).json()
            pairs = report["conditional"]["pairs"]
            assert pairs and all(len(p["ids"]) == 2 and p["roles"] for p in pairs)
            assert all(p["hits"] == 0 for p in pairs)
        if j == 18:
            opts = {"rev": s["rev"], "mode": "tournament"}
            r = c.post("/api/recommendations", json=opts).json()["explorer"]["entries"][
                names["Braum"]
            ]
            assert r["legal"] and not r["eligible"]
            assert "POOL_UNCONFIRMED" in r["roles"]["SUP"]["blockedBy"]
        post(
            action={**turn, "id": names[name]},
            scope_options={"rev": s["rev"], "mode": "tournament"},
        )
    assert [catalog[a["id"]]["name"] for a in s["history"]] == list(G1)
    final = c.post(
        "/api/projection", json={"rev": s["rev"], "mode": "tournament"}
    ).json()
    braum = next(row for row in final["teams"][0] if row["id"] == names["Braum"])
    assert (
        braum["pool"] == "?"
        and braum["provisional"] == "A"
        and not braum["provisional_active"]
    )
    assert s["series"]["score"] == [0, 0]
    comparison = []
    for turn in (7, 8, 11, 16, 19):
        prefix = s["history"][:turn]
        old = decide(
            prefix, "Azul", [], catalog, source, policy="legacy", scope=s["scope"]
        )
        new = decide(prefix, "Azul", [], catalog, source, scope=s["scope"])
        assert old and new and "16.20" in old["evidence"] and "16.20" in new["evidence"]
        assert "Roles" in new["evidence"]
        comparison.append((old["id"], new["id"]))
    print(
        "G1 comparable",
        [(catalog[a]["name"], catalog[b]["name"]) for a, b in comparison],
    )
    # Seed historical decisions in the isolated fixture, never through the real session.
    with closing(sqlite3.connect(draft)) as db, db:
        saved = json.loads(
            db.execute("SELECT state FROM session WHERE id=1").fetchone()[0]
        )
        for i, a in enumerate(saved["history"]):
            if not a["ours"]:
                old = decide(
                    saved["history"][:i],
                    "Azul",
                    [],
                    catalog,
                    source,
                    policy="legacy",
                    scope={**s["scope"], "patches": ["16.23"]},
                )
                assert old and old["id"] == a["id"]
                a["decision"] = old
        db.execute("UPDATE session SET state=? WHERE id=1", (json.dumps(saved),))
    s = c.get("/api/state").json()
    archived_actions = s["history"]
    picks = {a["id"] for a in s["history"] if a["op"] == "pick"}
    bans = {a["id"] for a in s["history"] if a["op"] == "ban"}
    post(training={"op": "finish", "winner": "ours"})  # Only in the isolated fixture.
    assert (
        set(s["blocked"]) == picks and len(picks) == 10 and not set(s["blocked"]) & bans
    )
    assert s["history"] == [] and s["scope"] is None
    assert s["series"]["games"][0]["history"] == archived_actions
    post(config={"side": "Rojo"})
    c = TestClient(create(draft, manifest, catalog, initial, competitive_path=source))
    assert c.get("/api/state").json() == s
    post(action={**s["turns"][0], "id": names["Rumble"]})
    assert s["history"][0]["id"] == names["Rumble"] and not s["history"][0]["ours"]
    assert s["team"] == initial
    amended = json.loads(json.dumps(initial))
    amended["SUP"]["pool"][names["Braum"]] = "A"
    post(team=amended)
    saved = c.get("/api/state").json()
    assert saved["team"]["SUP"]["pool"][names["Braum"]] == "A"
    assert saved["series"]["games"][0]["report"]["teams"][0][-1]["provisional"] == "A"
    assert saved["series"]["score"] == [1, 0]  # Still only the isolated fixture.
