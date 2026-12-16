from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_oracle import fixture, ingest

from competitive.api import router


def test_routes(tmp_path):
    app = FastAPI()
    db = tmp_path / "test.db"
    app.include_router(router(db))
    c = TestClient(app)

    def get(path):
        return c.get("/api/competitive/" + path)

    assert get("meta").status_code == 503
    ingest(tmp_path, fixture())
    assert get("filters").json()["patches"][0]["patch"] == "16.10"
    assert get("meta?role=MID&side=Blue").status_code == 200
    assert get("meta?role=invalid").status_code == 422
    assert get("meta?patch=wrong").status_code == 422
    assert get("meta?patch=16.10&target=true").status_code == 400
    assert get("meta?patch=16.99").json()["rows"]["1"]["presence"] is None
    assert get("meta?patch=16.10&patch=16.09").json()["n"]["games"] == 1
    assert get("coverage").json()["n"] == get("meta").json()["n"]
    assert get("champions/1").json()["champion"] == get("meta").json()["rows"]["1"]
    assert get("champions/222").status_code == 404
    headers = {"x-draftiq": "local"}
    assert (
        c.put(
            "/api/competitive/target-patch", json={"patch": "16.12"}, headers=headers
        ).status_code
        == 200
    )
    assert get("meta?target=true").json()["n"]["games"] == 0
    assert get("status").json()["target"] == "16.12"
    url = "/api/competitive/import?year=2026"
    assert c.post(url).status_code == 403
    assert c.post(url, headers=headers).status_code == 415
    headers["Content-Type"] = "text/csv"
    assert c.post(url, content=b"bad", headers=headers).status_code == 422
    assert get("meta").json()["n"]["games"] == 1


def test_manual_ingestion(tmp_path, monkeypatch):
    from test_oracle import CAT

    monkeypatch.setattr("competitive.oracle.catalog_names", lambda: CAT)
    ingest(tmp_path, fixture())
    app = FastAPI()
    app.include_router(router(tmp_path / "upload.db"))
    c = TestClient(app)
    headers = {"x-draftiq": "local", "Content-Type": "text/csv"}
    path = "/api/competitive/import?year=2026"
    body = (tmp_path / "fixture.csv").read_bytes()
    assert c.post(path, headers=headers, content=body).json()["changed"] == 1
    assert c.post(path, headers=headers, content=body).json()["changed"] == 0
    assert c.get("/api/competitive/meta").json()["n"]["games"] == 1
