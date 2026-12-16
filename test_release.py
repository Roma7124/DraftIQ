import json
import sqlite3
from contextlib import closing

from fastapi.testclient import TestClient

from domain import Player, roles
from server import create


def test_manual_boot_keeps_legacy_history_and_pool(tmp_path):
    database = tmp_path / "test.sqlite"
    initial = {r: Player(name=r + "#test").model_dump() for r in roles}
    initial["TOP"]["pool"] = {"1": "A"}
    catalog = {"1": {"name": "Uno"}, "2": {"name": "Dos"}}
    manifest = {"version": "test", "sha256": "test"}
    app = create(
        database, manifest, catalog, initial, competitive_path=tmp_path / "empty.sqlite"
    )
    with TestClient(app) as client:
        rev = client.get("/api/state").json()["rev"]
        response = client.post(
            "/api/state",
            json={"rev": rev, "action": {"op": "ban", "id": "2", "ours": True}},
        )
        assert response.status_code == 200
    with closing(sqlite3.connect(database)) as db, db:
        saved = json.loads(db.execute("SELECT state FROM session").fetchone()[0])
        saved.update(automatic=True, paused=True, pause_reason="legacy")
        db.execute("UPDATE session SET state=?", (json.dumps(saved),))
    app = create(database, manifest, catalog, initial, manual_start=True)
    with TestClient(app) as client:
        new = client.get("/api/state").json()
        assert not new["automatic"] and not new["paused"]
        assert new["history"] == saved["history"]
        assert new["team"] == saved["team"]
