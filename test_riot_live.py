import json
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from domain import Player
from personal import history
from riot_live import Scouting, Stop
from server import create


class RiotFixture:
    offline = False
    account_calls = 0

    def get(self, host, method, path, params, guard):
        guard()
        if method == "account":
            self.account_calls += 1
            name, tag = map(unquote, path.split("/")[-2:])
            return {"puuid": name, "gameName": name, "tagLine": tag}
        if self.offline:
            raise Stop("Riot HTTP 503")
        if method == "match-list":
            return [f"LA2_{params['queue']}"]
        if method == "match-detail":
            queue = int(path.split("_")[-1])
            roles = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]
            from time import time

            return {
                "metadata": {"matchId": f"LA2_{queue}"},
                "info": {
                    "queueId": queue,
                    "gameStartTimestamp": int(time() * 1000) - 1000,
                    "gameVersion": "16.23.0",
                    "participants": [
                        {
                            "puuid": ["JugadorDemo5", "Test"][i] if i < 2 else str(i),
                            "championId": i + 1,
                            "teamId": 100 if i < 5 else 200,
                            "teamPosition": roles[i % 5],
                            "win": i < 5,
                        }
                        for i in range(10)
                    ],
                },
            }
        if method == "league":
            return [
                {
                    "queueType": "RANKED_SOLO_5x5",
                    "tier": "GOLD",
                    "rank": "I",
                    "leaguePoints": 20,
                    "private": "hidden",
                }
            ]
        return [{"championId": 1, "championLevel": 8, "championPoints": 123}]


def test_sync_reuse_resume_and_draft_guard(tmp_path):
    db = tmp_path / "local.sqlite"
    personal = tmp_path / "personal.sqlite"
    riot = RiotFixture()
    manager = Scouting(personal, db, riot)
    app = create(
        db,
        {"version": "test"},
        {"1": {"name": "C1"}},
        {"TOP": Player(name="JugadorDemo5#T005", pool={"1": "S"}).model_dump()},
        personal,
        scouting=manager,
    )
    with TestClient(app, base_url="http://localhost") as c:
        url = "/api/scouting"
        baseline = c.get("/api/state").json()
        assert (
            c.post(
                url + "/roster",
                json={"name": "Practice", "players": {"TOP": "Test#LBL"}, "hours": 12},
            ).status_code
            == 200
        )
        assert (
            c.post(
                url + "/roster", json={"name": "Other", "players": {"MID": "Otro#LBL"}}
            ).status_code
            == 200
        )
        assert [r["hours"] for r in c.get(url).json()["rosters"]] == [0, 12]
        assert (
            c.post(
                url + "/start",
                json={"players": ["JugadorDemo5#T005"]},
                headers={"Origin": "http://example.org"},
            ).status_code
            == 403
        )
        riot.offline = True
        assert (
            c.post(url + "/start", json={"players": ["JugadorDemo5#T005"]}).status_code
            == 200
        )
        manager.thread.join(3)
        assert c.get(url).json()["job"]["status"] == "paused"
        riot.offline = False
        assert c.post(url + "/resume").status_code == 200
        manager.thread.join(3)
        job = c.get(url).json()["job"]
        assert (job["new"], job["status"]) == (2, "done") and "uid" not in job
        assert history(personal, "JugadorDemo5#T005", "TOP", 420)["rows"][0]["n"] == 1
        assert history(personal, "JugadorDemo5#T005", "TOP", 440)["rows"][0]["n"] == 1
        assert (
            c.post(url + "/profile", json={"players": ["JugadorDemo5#T005"]}).json()[
                "ranks"
            ][0]["leaguePoints"]
            == 20
        )
        assert (
            "hidden"
            not in c.post(
                url + "/profile", json={"players": ["JugadorDemo5#T005"]}
            ).text
        )
        assert (
            c.post(
                url + "/start", json={"players": [], "roster": "Practice"}
            ).status_code
            == 200
        )
        manager.thread.join(3)
        job = c.get(url).json()["job"]
        assert (job["new"], job["reused"], job["status"]) == (0, 2, "done")
        assert c.get("/api/state").json() == baseline
        activated = c.post(
            "/api/state", json={"rev": baseline["rev"], "scouting_roster": "Practice"}
        )
        assert activated.json()["rival"]["TOP"]["name"] == "Test#LBL"
        with manager.connect() as con:
            assert con.execute("SELECT count(*) FROM games").fetchone()[0] == 2
        # Start a real draft action so both manual and scheduler entry points reject traffic.
        s = activated.json()
        p = c.post(
            "/api/state",
            json={"rev": s["rev"], "action": {"op": "ban", "id": "1", "ours": True}},
        )
        assert p.status_code == 200
        assert (
            c.post(url + "/start", json={"players": ["JugadorDemo5#T005"]}).status_code
            == 409
        )


def test_cancel_and_recover_cursor(tmp_path):
    db = tmp_path / "local.sqlite"
    p = tmp_path / "personal.sqlite"
    manager = Scouting(p, db, RiotFixture())
    create(db, {"version": "test"}, {}, {}, p, scouting=manager)
    manager.setup()
    with manager.connect() as con, con:
        con.execute("INSERT INTO riot_cursors VALUES('RØMA',420,100)")
        con.execute(
            "INSERT INTO riot_job VALUES(1,?)",
            (
                json.dumps(
                    {
                        "status": "running",
                        "players": ["JugadorDemo5#T005"],
                        "index": 0,
                        "offset": 17,
                        "queue": 0,
                        "roster": None,
                        "until": 200,
                        "new": 17,
                        "reused": 0,
                    }
                ),
            ),
        )
    app = create(db, {"version": "test"}, {}, {}, p, scouting=manager)
    with TestClient(app, base_url="http://localhost") as c:
        state = c.get("/api/scouting").json()["job"]
        assert state["status"] == "paused" and state["offset"] == 17
        assert (
            c.post("/api/scouting/cancel").status_code == 200
            and manager.cancel.is_set()
        )


def test_retry_after_method_and_shared_application_quota(monkeypatch):
    import httpx

    import riot_live

    tick = [0.0]
    sent = []
    responses = [
        httpx.Response(
            429, headers={"Retry-After": "2", "X-Rate-Limit-Type": "method"}
        ),
        httpx.Response(200, headers={"X-Method-Rate-Limit": "1:4"}, json={}),
        httpx.Response(200, json={}),
        httpx.Response(200, json={}),
    ]

    class Client:
        def __init__(self, **_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def get(self, url, **_):
            sent.append((url, tick[0]))
            return responses.pop(0)

    monkeypatch.setattr(riot_live, "monotonic", lambda: tick[0])
    monkeypatch.setattr(riot_live, "sleep", lambda t: tick.__setitem__(0, tick[0] + t))
    monkeypatch.setattr(riot_live.httpx, "Client", Client)
    monkeypatch.setattr(riot_live, "key_from_env", lambda: "test")
    riot = riot_live.Riot()
    riot.get(riot_live.ACCOUNT, "accounts", "/test", {}, lambda: None)
    riot.get(riot_live.ACCOUNT, "accounts", "/test", {}, lambda: None)
    assert [t for _, t in sent] == [0, 2, 6]
    riot.events[()].clear()
    riot.events[()].extend([6.0] * 100)
    riot.get(riot_live.PLATFORM, "league", "/test", {}, lambda: None)
    assert sent[-1][1] == 126.0


def test_recover_old_riot_id_spacing_and_dedupe_incremental(tmp_path):
    from domain import riot_id, riot_key

    assert riot_id("  Jugador Demo # TEST  ") == "Jugador Demo#TEST"
    assert riot_id("Otro Ejemplo#MOCK") == "Otro Ejemplo#MOCK"
    assert riot_key("De\u0301mo #TEST") == riot_key("DÉMO#TEST")
    assert riot_key("Demo#TEST") != riot_key("Demo#MOCK")
    db, p = tmp_path / "local.sqlite", tmp_path / "personal.sqlite"
    riot = RiotFixture()
    manager = Scouting(p, db, riot)
    app = create(db, {"version": "test"}, {}, {}, p, scouting=manager)
    with TestClient(app, base_url="http://localhost") as c:
        from time import time

        with manager.connect() as con, con:
            manager.save(
                con,
                {
                    "players": ["JugadorDemo5 #T005"],
                    "roster": None,
                    "until": int(time()),
                    "index": 0,
                    "queue": 0,
                    "offset": 0,
                    "new": 0,
                    "reused": 0,
                    "status": "paused",
                    "message": "Identidad Riot no confirmada",
                },
            )
        assert c.post("/api/scouting/resume").status_code == 200
        manager.thread.join(3)
        status = c.get("/api/scouting").json()["job"]
        assert status["status"] == "done" and status["players"] == ["JugadorDemo5#T005"]
        assert status["new"] == 2
        assert c.post(
            "/api/scouting/profile", json={"players": ["JugadorDemo5 #T005"]}
        ).json()["ranks"]
        assert history(p, "JugadorDemo5 #T005", "TOP", 420)["rows"][0]["n"] == 1
        assert (
            c.post(
                "/api/scouting/start",
                json={"players": ["JugadorDemo5#T005", "JugadorDemo5 #T005"]},
            ).status_code
            == 200
        )
        manager.thread.join(3)
        status = c.get("/api/scouting").json()["job"]
        assert (
            status["status"] == "done" and status["new"] == 0 and status["reused"] == 2
        )
        assert riot.account_calls == 2
        with manager.connect() as con:
            assert con.execute("SELECT count(*) FROM accounts").fetchone()[0] == 1
            assert con.execute("SELECT count(*) FROM games").fetchone()[0] == 2
            con.execute(
                "UPDATE riot_job SET data=json_set(data,'$.status','paused','$.index',0,'$.uid','other')"
            )
            con.commit()
        assert c.post("/api/scouting/resume").status_code == 200
        manager.thread.join(3)
        status = c.get("/api/scouting").json()["job"]
        assert (
            status["status"] == "paused" and "identidad guardada" in status["message"]
        )
        assert riot.account_calls == 2


@pytest.mark.parametrize(
    ("bindings", "tag", "error"),
    [
        ([("canonical#test", "known")], "TEST", None),
        ([], "TEST", "devuelto no coincide"),
        (
            [("canonical#test", "known"), ("former name#test", "other")],
            "TEST",
            "otra identidad",
        ),
        ([("canonical#test", "other")], "TEST", "otra identidad"),
        ([("canonical#mock", "known")], "MOCK", "devuelto no coincide"),
    ],
)
def test_account_alias_requires_canonical_binding(tmp_path, bindings, tag, error):
    class CanonicalRiot:
        def get(self, host, method, path, params, guard):
            assert method == "account" and path.endswith("/Former%20Name/TEST")
            return {"gameName": "Canonical", "tagLine": tag, "puuid": "known"}

    manager = Scouting(
        tmp_path / "personal.sqlite", tmp_path / "draft.sqlite", CanonicalRiot()
    )
    manager.setup()
    with manager.connect() as db, db:
        db.executemany("INSERT INTO riot_aliases VALUES (?,?)", bindings)

    if error:
        with pytest.raises(Stop, match=error):
            manager.account(" Former Name # TEST ")
        with manager.connect() as db:
            assert set(db.execute("SELECT alias,uid FROM riot_aliases")) == set(
                bindings
            )
    else:
        assert manager.account(" Former Name # TEST ") == "known"
        with manager.connect() as db:
            assert manager.bound_uids(db, "former name#test") == {"known"}
            assert manager.bound_uids(db, "CANONICAL#TEST") == {"known"}
