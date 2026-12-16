"""Private LAS scouting. One resumable worker with a shared Riot quota."""

import json
import sqlite3
from collections import defaultdict, deque
from contextlib import asynccontextmanager, closing
from threading import Event, Lock, Thread
from time import monotonic, sleep, time
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from domain import Role, riot_id, riot_key
from personal import ROLES, reason
from riot_pilot import key_from_env
from riot_preflight import ACCOUNT, MATCH, PLATFORM

WINDOW = 90 * 86400


class Stop(Exception):
    pass


class Riot:
    def __init__(self):
        self.events = defaultdict(deque)
        self.limits = {}
        self.cooldown = {}

    def get(self, host, method, path, params, guard):
        for attempt in range(4):
            keys = ((host,), (host, method))
            while True:
                guard()
                now = monotonic()
                # Cap total traffic across both hosts as well as honoring Riot's buckets.
                wait = max(self.cooldown.get(k, 0) - now for k in keys)
                for k in (*keys, ()):
                    events = self.events[k]
                    limits = self.limits.get(
                        k, [(20, 1), (100, 120)] if len(k) < 2 else []
                    )
                    max_age = max((s for _, s in limits), default=600)
                    while events and now - events[0] >= max_age:
                        events.popleft()
                    for n, seconds in limits:
                        if len(events) >= n:
                            wait = max(wait, seconds - now + events[-n])
                if wait <= 0:
                    break
                sleep(min(wait, 0.25))
            key = key_from_env()
            for k in (*keys, ()):
                self.events[k].append(monotonic())
            try:
                with httpx.Client(
                    timeout=12, follow_redirects=False, trust_env=False
                ) as client:
                    res = client.get(
                        "https://" + host + path,
                        params=params,
                        headers={"X-Riot-Token": key},
                    )
            except httpx.RequestError:
                res = None
            if res is not None:
                for k, header in zip(keys, ("X-App-Rate-Limit", "X-Method-Rate-Limit")):
                    try:
                        limits = [
                            tuple(map(int, pair.split(":")))
                            for pair in res.headers.get(header, "").split(",")
                        ]
                        if limits and all(
                            n > 0 and seconds > 0 for n, seconds in limits
                        ):
                            self.limits[k] = limits
                    except ValueError:
                        pass
                if res.status_code == 200:
                    guard()
                    return res.json()
                if res.status_code == 429:
                    kind = res.headers.get("X-Rate-Limit-Type")
                    bucket = keys[1] if kind == "method" else keys[0]
                    raw = res.headers.get("Retry-After", "")
                    delay = (
                        int(raw)
                        if raw.isascii() and raw.isdecimal() and len(raw) <= 9
                        else 120
                    )
                    self.cooldown[bucket] = monotonic() + max(1, delay)
                    if attempt == 3:
                        raise Stop(
                            "Límite de solicitudes de Riot (HTTP 429). Reanuda tras la espera indicada por Riot"
                        )
                    continue
                if res.status_code < 500:
                    message = {
                        401: "Riot rechazó la autenticación. Revisa la credencial del backend",
                        403: "Riot denegó el acceso. Revisa el permiso del método y la credencial",
                        404: "Riot ID no encontrado. Revisa nombre, tag y región"
                        if method == "account"
                        else "Riot no encontró ese recurso en LAS",
                    }.get(res.status_code, "Solicitud rechazada por Riot")
                    raise Stop(f"{message} (HTTP {res.status_code})")
            self.cooldown[keys[0]] = monotonic() + 2**attempt
        raise Stop("Riot temporalmente no disponible")


class Roster(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    players: dict[Role, str]
    hours: int = 0


class Target(BaseModel):
    players: list[str] = Field(max_length=5)
    roster: str | None = None


def identity(name):
    return riot_id(name)


class Scouting:
    def __init__(self, path, draft, riot=None):
        self.path, self.draft = path, draft
        self.riot = riot or Riot()
        self.lock, self.shutdown, self.cancel = Lock(), Event(), Event()
        self.thread = None

    def connect(self):
        return closing(sqlite3.connect(self.path))

    def setup(self):
        with self.connect() as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS accounts(uid TEXT PRIMARY KEY, alias TEXT UNIQUE NOT NULL);
                CREATE TABLE IF NOT EXISTS games(id TEXT PRIMARY KEY,queue INTEGER,started INTEGER,patch TEXT,excluded TEXT);
                CREATE TABLE IF NOT EXISTS appearances(game TEXT,uid TEXT,champ TEXT,role TEXT,won INTEGER,PRIMARY KEY(game,uid));
                CREATE TABLE IF NOT EXISTS riot_rosters(name TEXT PRIMARY KEY,players TEXT NOT NULL,hours INTEGER NOT NULL,last INTEGER);
                CREATE TABLE IF NOT EXISTS riot_aliases(alias TEXT PRIMARY KEY,uid TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS riot_profiles(uid TEXT PRIMARY KEY,ranks TEXT,masteries TEXT,checked INTEGER);
                CREATE TABLE IF NOT EXISTS riot_cursors(uid TEXT,queue INTEGER,cutoff INTEGER,PRIMARY KEY(uid,queue));
                CREATE TABLE IF NOT EXISTS riot_matches(id TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS riot_job(id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL);
            """)

    def current(self, db):
        row = db.execute("SELECT data FROM riot_job WHERE id=1").fetchone()
        return json.loads(row[0]) if row else None

    def save(self, db, job):
        db.execute("INSERT OR REPLACE INTO riot_job VALUES(1,?)", (json.dumps(job),))

    def draft_open(self):
        with closing(
            sqlite3.connect(self.draft.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            row = db.execute("SELECT state FROM session WHERE id=1").fetchone()
            return bool(row and 0 < len(json.loads(row[0])["history"]) < 20)

    def guard(self):
        if self.cancel.is_set() or self.shutdown.is_set():
            raise Stop("Cancelada. Se puede reanudar")
        if self.draft_open():
            raise Stop("Pausada durante un draft")

    def start(self, players=None, roster=None):
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise Stop("Ya hay una sincronización")
            if self.draft_open():
                raise Stop("Hay un draft activo")
            with self.connect() as db, db:
                job = self.current(db)
                if players is None:
                    if not job or job["status"] == "done":
                        raise Stop("No hay sincronización para reanudar")
                    job["players"] = [identity(n) for n in job["players"]]
                    job.update(status="running", message="")
                else:
                    if roster:
                        row = db.execute(
                            "SELECT players FROM riot_rosters WHERE name=?", (roster,)
                        ).fetchone()
                        if not row:
                            raise Stop("Plantilla desconocida")
                        players = list(json.loads(row[0]).values())
                    names = list({riot_key(n): identity(n) for n in players}.values())
                    if not names:
                        raise Stop("Selecciona al menos un jugador")
                    job = {
                        "players": names,
                        "roster": roster,
                        "until": int(time()),
                        "index": 0,
                        "queue": 0,
                        "offset": 0,
                        "new": 0,
                        "reused": 0,
                        "status": "running",
                        "message": "",
                    }
                self.save(db, job)
            self.cancel.clear()
            self.thread = Thread(target=self.run, args=(job,), daemon=True)
            self.thread.start()
            return job.copy()

    def get(self, method, host, path, params=None):
        return self.riot.get(host, method, path, params or {}, self.guard)

    @staticmethod
    def bound_uids(db, name):
        key = riot_key(name)
        return {
            uid
            for alias, uid in db.execute(
                "SELECT alias,uid FROM accounts UNION SELECT alias,uid FROM riot_aliases"
            )
            if riot_key(alias) == key
        }

    def account(self, name):
        name = identity(name)
        game, tag = name.split("#")
        path = (
            "/riot/account/v1/accounts/by-riot-id/"
            + quote(game, safe="")
            + "/"
            + quote(tag, safe="")
        )
        data = self.get("account", ACCOUNT, path)
        try:
            uid = data["puuid"]
            alias = riot_key(data["gameName"] + "#" + data["tagLine"])
        except (TypeError, KeyError, ValueError):
            raise Stop("Riot no devolvió una identidad válida") from None
        if not isinstance(uid, str) or not uid.strip():
            raise Stop("Riot no devolvió una identidad válida")

        requested = riot_key(name)
        with self.connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            canonical_uids = self.bound_uids(db, alias)
            if self.bound_uids(db, requested) - {uid} or canonical_uids - {uid}:
                raise Stop("Riot ID asociado a otra identidad local")
            # An existing canonical binding corroborates an alias returned by
            # Account-V1. Do not trust mismatches for an unknown account.
            if requested != alias and (
                canonical_uids != {uid}
                or requested.rsplit("#", 1)[1] != alias.rsplit("#", 1)[1]
            ):
                raise Stop("El Riot ID devuelto no coincide con el solicitado")
            db.execute("INSERT OR IGNORE INTO accounts VALUES(?,?)", (uid, alias))
            db.executemany(
                "INSERT OR IGNORE INTO riot_aliases VALUES(?,?)",
                ((key, uid) for key in {alias, requested}),
            )
        return uid

    def matches(self, db, job, uid, queue, until):
        row = db.execute(
            "SELECT cutoff FROM riot_cursors WHERE uid=? AND queue=?", (uid, queue)
        ).fetchone()
        since = max(until - WINDOW, row[0] - 86400 if row and row[0] <= until else 0)
        encoded = quote(uid, safe="")
        ids = self.get(
            "match-list",
            ACCOUNT,
            MATCH + "by-puuid/" + encoded + "/ids",
            {
                "queue": queue,
                "startTime": since,
                "endTime": until,
                "start": job["offset"],
                "count": 100,
            },
        )
        if not isinstance(ids, list) or len(ids) > 100 or len(set(ids)) != len(ids):
            raise Stop("Página de partidas inválida")
        for mid in ids:
            self.guard()
            if not isinstance(mid, str) or not mid.startswith("LA2_"):
                raise Stop("Partida fuera de LAS")
            cached = db.execute(
                """SELECT 1 FROM games g WHERE g.id=? AND g.queue=? AND
                (EXISTS (SELECT 1 FROM appearances WHERE game=g.id AND uid=?) OR
                 EXISTS (SELECT 1 FROM riot_matches WHERE id=g.id))""",
                (mid, queue, uid),
            ).fetchone()
            if not cached:
                match = self.get("match-detail", ACCOUNT, MATCH + quote(mid, safe=""))
                info, meta = match["info"], match["metadata"]
                ps = info["participants"]
                if (
                    meta["matchId"] != mid
                    or info["queueId"] != queue
                    or not any(p["puuid"] == uid for p in ps)
                ):
                    raise Stop("Detalle de partida inválido")
                excluded = reason(info)
                db.execute(
                    "INSERT OR IGNORE INTO games VALUES(?,?,?,?,?)",
                    (
                        mid,
                        queue,
                        info["gameStartTimestamp"],
                        ".".join(info["gameVersion"].split(".")[:2]),
                        excluded,
                    ),
                )
                db.executemany(
                    "INSERT OR IGNORE INTO appearances VALUES(?,?,?,?,?)",
                    [
                        (
                            mid,
                            p["puuid"],
                            str(p["championId"]),
                            ROLES.get(p["teamPosition"]),
                            p["win"],
                        )
                        for p in ps
                    ],
                )
                db.execute("INSERT OR IGNORE INTO riot_matches VALUES(?)", (mid,))
            job["reused" if cached else "new"] += 1
            job["offset"] += 1
            self.save(db, job)
            db.commit()
        if len(ids) < 100:
            db.execute(
                "INSERT OR REPLACE INTO riot_cursors VALUES(?,?,?)", (uid, queue, until)
            )
            job.update(queue=job["queue"] + 1, offset=0)
            self.save(db, job)
            db.commit()

    def run(self, job):
        try:
            while job["index"] < len(job["players"]):
                self.guard()
                uid = job.get("uid")
                if uid:
                    with self.connect() as db:
                        # Old jobs may contain an alias with edge whitespace.
                        prior = self.bound_uids(db, job["players"][job["index"]])
                    if prior != {uid}:
                        raise Stop(
                            "La identidad guardada no coincide. Inicia una nueva actualización"
                        )
                else:
                    uid = self.account(job["players"][job["index"]])
                    job["uid"] = uid
                while job["queue"] < 2:
                    with self.connect() as db, db:
                        self.matches(
                            db, job, uid, (420, 440)[job["queue"]], job["until"]
                        )
                encoded = quote(uid, safe="")
                ranks = self.get(
                    "league", PLATFORM, "/lol/league/v4/entries/by-puuid/" + encoded
                )
                mastery = self.get(
                    "mastery",
                    PLATFORM,
                    "/lol/champion-mastery/v4/champion-masteries/by-puuid/" + encoded,
                )
                with self.connect() as db, db:
                    db.execute(
                        "INSERT OR REPLACE INTO riot_profiles VALUES(?,?,?,?)",
                        (
                            uid,
                            json.dumps(
                                [
                                    {
                                        k: r.get(k)
                                        for k in (
                                            "queueType",
                                            "tier",
                                            "rank",
                                            "leaguePoints",
                                        )
                                    }
                                    for r in ranks
                                ]
                            ),
                            json.dumps(
                                [
                                    {
                                        k: r.get(k)
                                        for k in (
                                            "championId",
                                            "championLevel",
                                            "championPoints",
                                        )
                                    }
                                    for r in mastery
                                ]
                            ),
                            int(time()),
                        ),
                    )
                    job.pop("uid", None)
                    job.update(index=job["index"] + 1, queue=0, offset=0)
                    self.save(db, job)
            job.update(status="done", message="", finished=int(time()))
        except Stop as exc:
            job.update(status="paused", message=str(exc))
        except (
            ValueError,
            OSError,
            RuntimeError,
            sqlite3.Error,
            KeyError,
            TypeError,
            AttributeError,
        ):
            job.update(
                status="paused",
                message="Error local o respuesta inválida. Se conserva el progreso",
            )
        with self.connect() as db, db:
            if job["roster"]:
                db.execute(
                    "UPDATE riot_rosters SET last=? WHERE name=?",
                    (int(time()), job["roster"]),
                )
            self.save(db, job)

    def roster_players(self, name):
        with self.connect() as db:
            row = db.execute(
                "SELECT players FROM riot_rosters WHERE name=?", (name,)
            ).fetchone()
            return json.loads(row[0]) if row else None

    def schedule(self):
        while not self.shutdown.wait(30):
            with self.connect() as db:
                job = self.current(db)
                row = db.execute(
                    """SELECT name FROM riot_rosters WHERE hours IN (6,12,24)
                    AND coalesce(last,0)+hours*3600<=? ORDER BY coalesce(last,0),name LIMIT 1""",
                    (int(time()),),
                ).fetchone()
            if row and (not job or job["status"] == "done"):
                try:
                    self.start([], row[0])
                except Stop:
                    pass

    @asynccontextmanager
    async def lifespan(self, app):
        self.setup()
        with self.connect() as db, db:
            job = self.current(db)
            if job and job["status"] == "running":
                job.update(
                    status="paused", message="Reanuda la sincronización interrumpida"
                )
                self.save(db, job)
        scheduler = Thread(target=self.schedule, daemon=True)
        scheduler.start()
        try:
            yield
        finally:
            self.shutdown.set()
            scheduler.join(timeout=2)
            if self.thread:
                self.thread.join(timeout=13)

    def router(self):
        def local(request: Request):
            origin = request.headers.get("origin")
            if request.url.hostname not in ("127.0.0.1", "localhost", "::1") or (
                origin and origin != str(request.base_url).rstrip("/")
            ):
                raise HTTPException(403, "Scouting solo está disponible localmente")

        router = APIRouter(prefix="/api/scouting", dependencies=[Depends(local)])

        @router.get("")
        def status():
            with self.connect() as db:
                job = self.current(db)
                if job:
                    job.pop("uid", None)
                return {
                    "job": job,
                    "rosters": [
                        {
                            "name": name,
                            "players": json.loads(players),
                            "hours": hours,
                            "last": last,
                        }
                        for name, players, hours, last in db.execute(
                            "SELECT * FROM riot_rosters ORDER BY name"
                        )
                    ],
                }

        @router.post("/profile")
        def profile(q: Target):
            if len(q.players) != 1:
                raise HTTPException(422, "Selecciona un jugador")
            try:
                key = riot_key(q.players[0])
            except ValueError:
                raise HTTPException(422, "Usa Riot ID nombre#tag") from None
            with self.connect() as db:
                row = db.execute(
                    """SELECT ranks,masteries,checked FROM riot_profiles
                    WHERE uid IN (SELECT uid FROM accounts WHERE alias=? UNION SELECT uid FROM riot_aliases WHERE alias=?)""",
                    (key, key),
                ).fetchone()
            return (
                {
                    "ranks": json.loads(row[0]),
                    "masteries": json.loads(row[1]),
                    "checked": row[2],
                }
                if row
                else None
            )

        @router.post("/roster")
        def roster(q: Roster):
            try:
                players = {r: identity(n) for r, n in q.players.items() if n.strip()}
                if (
                    not players
                    or not q.name.strip()
                    or q.hours not in (0, 6, 12, 24)
                    or len({riot_key(n) for n in players.values()}) != len(players)
                ):
                    raise ValueError()
            except ValueError:
                raise HTTPException(
                    422, "Revisa nombre, jugadores y frecuencia"
                ) from None
            with self.connect() as db, db:
                db.execute(
                    """INSERT INTO riot_rosters VALUES(?,?,?,?)
                    ON CONFLICT(name) DO UPDATE SET players=excluded.players,hours=excluded.hours""",
                    (q.name.strip(), json.dumps(players), q.hours, int(time())),
                )
            return {"ok": True}

        @router.post("/start")
        def start(q: Target):
            try:
                self.start(q.players, q.roster)
            except (Stop, ValueError) as exc:
                raise HTTPException(
                    409, str(exc) if isinstance(exc, Stop) else "Usa Riot ID nombre#tag"
                ) from None
            return status()

        @router.post("/cancel")
        def cancel():
            self.cancel.set()
            return status()

        @router.post("/resume")
        def resume():
            try:
                self.start()
            except Stop as exc:
                raise HTTPException(409, str(exc)) from None
            return status()

        return router
