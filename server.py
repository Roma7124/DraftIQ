import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import decision_trace
import draft_context
import fearless_outlook
import personal
import pools
import recommend
import review_draft
import series
from catalog import load, root
from competitive.api import router
from competitive.database import DB, connect
from competitive.database import target as competitive_target
from competitive.statistics import analyze, relationships
from domain import (
    Action,
    Config,
    Player,
    Role,
    apply,
    riot_id,
    riot_key,
    roles,
    sequence,
)


class Manage(BaseModel):
    side: Literal["team", "rival"]
    role: Role
    name: str
    rename: bool = False


class PersonalQuery(BaseModel):
    side: Literal["team", "rival"]
    slot: Role
    role: Role | None = None
    queue: Literal[0, 420, 440] = 420
    days: Literal[0, 7, 30, 90] = 90
    patch: str = ""


def manage(s, u):
    group = s[u.side]
    current = group.get(u.role)
    try:
        candidate = Player(name=riot_id(u.name)).model_dump()
    except ValueError as e:
        raise HTTPException(422, "Usa nombre#tag") from e
    key = riot_key(candidate["name"])
    for side in ("team", "rival"):
        for slot, other in s[side].items():
            if riot_key(other["name"]) != key:
                continue
            if side != u.side or u.rename and slot != u.role:
                raise HTTPException(422, "Jugador ya registrado")
            if current:
                group[slot] = current
            else:
                del group[slot]
            group[u.role] = other
            if u.rename:
                other["name"] = candidate["name"]
            return
    opposite = "team" if u.side == "rival" else "rival"
    if any(riot_key(p["name"]) == key for p in s["bench"][opposite].values()):
        raise HTTPException(422, "Jugador en reserva de otra plantilla")
    if key in s["links"].values() and not (
        u.rename and current and s["links"].get(current["name"].casefold()) == key
    ):
        raise HTTPException(422, "Identidad ya vinculada")
    bench = s["bench"][u.side]
    bench_key = next((k for k, p in bench.items() if riot_key(p["name"]) == key), key)
    if u.rename:
        if not current or bench_key in bench:
            raise HTTPException(422, "Usa sustituir")
        old = current["name"].casefold()
        s["links"][key] = s["links"].pop(old, old)
        if s["links"][key] == key:
            del s["links"][key]
        current["name"] = candidate["name"]
    else:
        if current:
            bench[current["name"].casefold()] = current
        group[u.role] = bench.pop(bench_key, candidate)


class Update(BaseModel):
    training: series.Command | None = None
    manage: Manage | None = None
    scouting_roster: str | None = Field(None, max_length=80)
    rev: int
    action: Action | None = None
    scope_options: recommend.Options | None = None
    advice_receipt: str | None = Field(None, max_length=32)
    accept_advice: bool = False
    team: dict[str, Player] | None = None
    name: str | None = Field(None, min_length=1, max_length=60)
    config: Config | None = None


def create(
    db,
    manifest,
    champions,
    initial,
    personal_path=None,
    competitive_path=DB,
    scouting=None,
    *,
    manual_start=False,
):
    receipts = decision_trace.Receipts()
    app = FastAPI(lifespan=scouting.lifespan if scouting else None)
    if scouting:
        app.include_router(scouting.router())
    version = manifest["version"]
    with closing(sqlite3.connect(db)) as con:
        con.execute(
            "CREATE TABLE IF NOT EXISTS session(id INTEGER PRIMARY KEY, state TEXT NOT NULL)"
        )
        series.setup(con)
        state = {
            "rev": 0,
            "name": "Nuestro equipo",
            "config": Config().model_dump(),
            "team": initial,
            "history": [],
            "version": version,
        }
        con.execute("INSERT OR IGNORE INTO session VALUES(1,?)", (json.dumps(state),))
        if manual_start:
            saved = json.loads(
                con.execute("SELECT state FROM session WHERE id=1").fetchone()[0]
            )
            if saved.get("automatic") or saved.get("paused"):
                saved.update(
                    automatic=False,
                    paused=False,
                    pause_reason=None,
                    rev=saved["rev"] + 1,
                )
                con.execute(
                    "UPDATE session SET state=? WHERE id=1", (json.dumps(saved),)
                )
        con.commit()

    @app.get("/api/catalog")
    def catalog():
        return {
            "champions": champions,
            "version": version,
            "sha256": manifest["sha256"],
        }

    @app.get("/api/state")
    def read():
        return transact(None)

    @app.post("/api/state")
    def update(u: Update):
        return transact(u)

    def transact(u):
        with closing(sqlite3.connect(db)) as con, con:
            con.execute("BEGIN IMMEDIATE")
            s = json.loads(
                con.execute("SELECT state FROM session WHERE id=1").fetchone()[0]
            )
            s.setdefault("automatic", False)
            s.setdefault("paused", False)
            s.setdefault("pause_reason", None)
            s.setdefault("rival", {})
            s.setdefault("bench", {"team": {}, "rival": {}})
            s.setdefault("links", {})
            if s["version"] != version:
                raise HTTPException(409, "Restaura el catálogo " + s["version"])
            # An old red-first draft keeps its owners and action order.
            if s["config"].pop("first", None) is not None and s["history"]:
                s["config"]["side"] = "Azul" if s["history"][0]["ours"] else "Rojo"
            active, saved, blocked = series.overview(con, s)
            if u:
                if u.rev != s["rev"]:
                    raise HTTPException(
                        409, "Estado desactualizado. Recarga la página."
                    )
                if u.training and u.model_fields_set - {"training", "rev"}:
                    raise HTTPException(422, "Envía un comando por revisión")
                if active and active["finished"] and (u.action or u.config):
                    raise HTTPException(409, "Partida cerrada")
                if u.training:
                    series.handle(
                        con,
                        s,
                        u.training,
                        active,
                        blocked,
                        competitive_path,
                        personal_path,
                    )
                if u.scouting_roster:
                    if not scouting:
                        raise HTTPException(404, "Scouting Riot no disponible")
                    if 0 < len(s["history"]) < 20:
                        raise HTTPException(
                            409, "Cierra el draft para cambiar de plantilla"
                        )
                    players = scouting.roster_players(u.scouting_roster)
                    if not players:
                        raise HTTPException(404, "Plantilla desconocida")
                    team_ids = {
                        riot_key(p["name"])
                        for p in (*s["team"].values(), *s["bench"]["team"].values())
                    }
                    if any(riot_key(n) in team_ids for n in players.values()):
                        raise HTTPException(
                            422, "La plantilla incluye un jugador propio"
                        )
                    reserves = s["bench"]["rival"]
                    reserves.update(
                        {p["name"].casefold(): p for p in s["rival"].values()}
                    )
                    keys = {riot_key(p["name"]): k for k, p in reserves.items()}
                    s["rival"] = {
                        r: reserves.pop(keys.get(riot_key(n)), None)
                        or Player(name=n).model_dump()
                        for r, n in players.items()
                    }
                if u.manage:
                    manage(s, u.manage)
                if u.team is not None:
                    if set(u.team) != set(roles) or any(
                        p.pool.keys() - champions.keys() for p in u.team.values()
                    ):
                        raise HTTPException(422, "Plantilla inválida")
                    updated = u.model_dump()["team"]
                    names = [
                        p["name"].casefold()
                        for p in [*updated.values(), *s["rival"].values()]
                    ]
                    if len(set(names)) != len(names):
                        raise HTTPException(422, "Riot ID duplicado")
                    for r, p in s["team"].items():
                        if p["name"].casefold() != updated[r]["name"].casefold():
                            old = p["name"].casefold()
                            key = updated[r]["name"].casefold()
                            if (
                                key in s["bench"]["team"]
                                or key in s["bench"]["rival"]
                                or key in s["links"].values()
                                or any(
                                    x["name"].casefold() == key
                                    for x in s["team"].values()
                                )
                            ):
                                raise HTTPException(
                                    422,
                                    "Cambia de posición o recupera jugadores desde Scouting",
                                )
                            s["bench"]["team"][old] = p
                    s["team"] = updated
                if u.name:
                    s["name"] = u.name
                if u.config:
                    if s["history"] and s["config"]["side"] != u.config.side:
                        raise HTTPException(409, "Reinicia antes de cambiar el orden")
                    s["config"] = u.config.model_dump()
            turns = sequence(s["config"]["side"])
            if u:
                step = u.training and u.training.op == "step"
                decision = None
                action = u.action
                if not s.get("scope") and (
                    step or action and action.op in ("ban", "pick")
                ):
                    options = u.training.filters if step else u.scope_options
                    try:
                        s["scope"] = recommend.freeze_scope(
                            options or recommend.Options(rev=s["rev"]), competitive_path
                        )
                    except ValueError as exc:
                        # Invalid or missing target can't force a silent fallback.
                        raise HTTPException(422, str(exc)) from exc
                    # Freeze the diagnostic cutoff independently from the policy's filters.
                    try:
                        with connect(competitive_path) as competitive_db:
                            analysis_target = (
                                s["scope"]["patches"][0]
                                if s["scope"]["target"] and s["scope"]["patches"]
                                else competitive_target(competitive_db)
                            )
                            s["scope"]["context_target"] = analysis_target
                            s["scope"]["context_cutoff"] = (
                                draft_context.relation_window(
                                    competitive_db, analysis_target, "target"
                                )[2]
                                if analysis_target
                                else None
                            )
                    except (sqlite3.Error, OSError):
                        pass
                if step:
                    from opponent import decide

                    n = len(s["history"])
                    if (
                        not s["automatic"]
                        or s["paused"]
                        or n >= len(turns)
                        or turns[n]["ours"]
                    ):
                        raise HTTPException(409, "No hay turno automático pendiente")
                    public = [
                        {"op": a["op"], "ours": a["ours"], "id": a["id"]}
                        for a in s["history"]
                    ]
                    decision = decide(
                        public,
                        s["config"]["side"],
                        blocked,
                        champions,
                        competitive_path,
                        scope=s.get("scope"),
                        role_locks={
                            a["id"]: a["role"]
                            for a in s["history"]
                            if a["op"] == "pick" and not a["ours"] and a["role"]
                        },
                    )
                    if decision is None:
                        s.update(
                            paused=True,
                            pause_reason="Sin evidencia suficiente. Intervén manualmente o reanuda.",
                        )
                    else:
                        action = Action(
                            op=turns[n]["op"], ours=False, id=decision["id"]
                        )
                if action:
                    if (
                        action.op in ("pick", "ban")
                        and not action.ours
                        and s["automatic"]
                        and not s["paused"]
                        and not step
                    ):
                        raise HTTPException(409, "Pausa al rival antes de intervenir")
                    if action.op == "role" and action.role:
                        target = next(
                            (x for x in s["history"] if x["id"] == action.id), None
                        )
                        if target and any(
                            x["id"] != target["id"]
                            and x["ours"] == target["ours"]
                            and x["role"] == action.role
                            for x in s["history"]
                        ):
                            raise HTTPException(
                                422, "Desbloquea primero la posición manual"
                            )
                    try:
                        if not s["history"] and active:
                            s["pool_start"] = series.pool_snapshot(s, blocked)
                            s["players_start"] = {
                                r: player["name"] for r, player in s["team"].items()
                            }
                        history = apply(s["history"], action, turns, champions, blocked)
                        trace = None
                        if action.op in ("pick", "ban"):
                            options = (
                                u.training.filters if step else u.scope_options
                            ) or recommend.Options(rev=s["rev"])
                            trace = {
                                "mode": "meta" if step else options.mode,
                                "training": False if step else options.training,
                                "scope": s.get("scope"),
                            }
                            if not step:
                                trace.update(
                                    revision=s["rev"],
                                    pools_sha256=hashlib.sha256(
                                        json.dumps(
                                            {
                                                k: s[k]
                                                for k in ("team", "rival", "links")
                                            },
                                            sort_keys=True,
                                        ).encode()
                                    ).hexdigest(),
                                )
                                shown = receipts.find(u.advice_receipt, s["rev"])
                                if shown:
                                    ids = [x["id"] for x in shown["choices"]]
                                    trace.update(
                                        mode=shown["options"]["mode"],
                                        training=shown["options"]["training"],
                                        selected=ids,
                                        warnings=shown["warnings"],
                                        shown=shown,
                                        final={
                                            "id": action.id,
                                            "op": action.op,
                                            "origin": (
                                                "accepted"
                                                if u.accept_advice and action.id in ids
                                                else "manual_match"
                                                if action.id in ids
                                                else "manual_other"
                                            ),
                                        },
                                    )
                                elif not u.advice_receipt:
                                    try:
                                        audit = recommend.recommend(
                                            {**s, "turns": turns, "blocked": blocked},
                                            champions,
                                            recommend.scoped(options, s.get("scope")),
                                            competitive_path,
                                            personal_path,
                                        )
                                        trace.update(
                                            warnings=audit["warnings"],
                                            diagnosis=audit["diagnosis"],
                                            selected=[x["id"] for x in audit["items"]],
                                            candidate=audit["explorer"]["entries"].get(
                                                action.id
                                            ),
                                        )
                                    except (ValueError, sqlite3.Error, OSError):
                                        trace["warnings"] = ["DATA_UNAVAILABLE"]
                                else:
                                    trace["warnings"] = ["DISPLAY_RECEIPT_UNAVAILABLE"]
                        s["history"] = history
                        if trace:
                            s["history"][-1]["audit"] = trace
                        if decision:
                            s["history"][-1]["decision"] = decision
                        if action.op in ("undo", "reset"):
                            if not s["history"]:
                                s.pop("scope", None)
                            s.update(paused=s["automatic"], pause_reason=None)
                        elif action.op in ("pick", "ban"):
                            s["pause_reason"] = None
                    except ValueError as e:
                        raise HTTPException(422, str(e))
                series.persist(con, s)
                if u.training:
                    active, saved, blocked = series.overview(con, s)
                    turns = sequence(s["config"]["side"])
                s["rev"] += 1
                con.execute("UPDATE session SET state=? WHERE id=1", (json.dumps(s),))
            return {
                **{
                    k: v
                    for k, v in s.items()
                    if k
                    not in ("pool_start", "players_start", "individual", "active_id")
                },
                "turns": turns,
                "series": active,
                "saved": saved,
                "blocked": blocked,
            }

    @app.get("/api/fearless-outlook")
    def fearless_plan(rev: int, training: bool = False, consume: str | None = None):
        state = transact(None)
        if state["rev"] != rev:
            raise HTTPException(409, "Serie desactualizada")
        return fearless_outlook.outlook(state, training=training, consume=consume)

    @app.post("/api/projection")
    def projection(q: recommend.Options):
        state = transact(None)
        if state["rev"] != q.rev:
            raise HTTPException(409, "Draft desactualizado")
        try:
            q = recommend.scoped(q, state.get("scope"))
        except ValueError:
            # Empty frozen window never falls back to latest.
            q = q.model_copy(update={"patches": [], "target": False})
        return review_draft.inspect(state, q, competitive_path, personal_path)

    @app.post("/api/recommendations")
    def recommendations(q: recommend.Options):
        state = transact(None)
        if state["rev"] != q.rev:
            raise HTTPException(409, "Draft desactualizado")
        try:
            result = recommend.recommend(
                state,
                champions,
                recommend.scoped(q, state.get("scope")),
                competitive_path,
                personal_path,
            )
            if q.capture and not result.get("finished"):
                result["receipt"] = receipts.remember(
                    decision_trace.snapshot(state, q, result)
                )
            return result
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except (sqlite3.Error, OSError) as exc:
            raise HTTPException(503, "Datos no disponibles") from exc

    @app.get("/api/draft-context/{cid}")
    def draft_evidence(
        cid: str,
        rev: int,
        window: draft_context.Window = "target",
        league: str | None = None,
        training: bool = False,
        partner: str | None = None,
    ):
        state = transact(None)
        if state["rev"] != rev:
            raise HTTPException(409, "Draft desactualizado")
        if cid not in champions or partner is not None and partner not in champions:
            raise HTTPException(404, "Campeón desconocido")
        try:
            with connect(competitive_path) as competitive_db:
                competitive_db.execute("BEGIN")
                return draft_context.describe(
                    competitive_db, state, cid, window, league, training, partner
                )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except (sqlite3.Error, OSError) as exc:
            raise HTTPException(503, "Datos no disponibles") from exc

    @app.get("/api/draft-lab")
    def draft_lab(
        a: str,
        b: str,
        role: Role,
        other_role: Role,
        patch: str | None = None,
        window: draft_context.Window = "target",
        league: str | None = None,
    ):
        if a == b or a not in champions or b not in champions:
            raise HTTPException(422, "Selecciona dos campeones distintos del catálogo")
        state = transact(None)
        try:
            with connect(competitive_path) as competitive_db:
                competitive_db.execute("BEGIN")
                objective = patch or competitive_target(competitive_db)
                labels, since, end = draft_context.relation_window(
                    competitive_db, objective, window
                )
                meta = analyze(competitive_db, [objective], league)
                pools = [
                    recommend.pool_details(state["team"].get(slot, {}), slot, cid)
                    for slot, cid in ((role, a), (other_role, b))
                ]
                fits = role != other_role and all(p["verified"] for p in pools)
                data = (
                    relationships(
                        competitive_db,
                        int(a),
                        labels,
                        league,
                        role,
                        other_role=other_role,
                        against=[int(b)],
                        since=since,
                        until=end,
                    )
                    if labels and end
                    else {"rows": [], "eligible": 0, "period": [None, None]}
                )
                return {
                    "patch": objective,
                    "patches": labels,
                    "since": since,
                    "cutoff": end,
                    "source": meta["source"],
                    "version": meta["version"],
                    "n": meta["n"],
                    "champions": [meta["rows"].get(cid) for cid in (a, b)],
                    "pools": pools,
                    "fits": fits,
                    "rows": data["rows"],
                    "eligible": data["eligible"],
                    "period": data["period"],
                }
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except (sqlite3.Error, OSError) as exc:
            raise HTTPException(503, "Datos no disponibles") from exc

    @app.get("/api/proposals/{role}")
    def pool_proposals(role: Role, rev: int):
        state = transact(None)
        if state["rev"] != rev:
            raise HTTPException(409, "Plantilla desactualizada")
        name = state["team"][role]["name"].casefold()
        try:
            return pools.proposals(personal_path, state["links"].get(name, name), role)
        except sqlite3.Error as exc:
            raise HTTPException(503, "Historial no disponible") from exc

    @app.post("/api/personal")
    def personal_stats(q: PersonalQuery):
        s = transact(None)
        player = s[q.side].get(q.slot)
        if not player or not personal_path:
            return {"available": False}
        name = player["name"].casefold()
        try:
            result = personal.history(
                personal_path,
                s["links"].get(name, name),
                q.role,
                q.queue,
                q.days,
                q.patch,
            )
        except sqlite3.Error as e:
            raise HTTPException(503, "Historial no disponible") from e
        return {**result, "name": player["name"]}

    return app


def production():
    m, c = load()
    team_path = root / "team.json"
    initial = (
        json.loads(team_path.read_bytes())
        if team_path.exists()
        else {r: Player(name=f"{r}#local").model_dump() for r in roles}
    )
    if not DB.exists():
        with connect(DB, write=True):
            pass
    from riot_live import Scouting

    draft = root / "local.sqlite"
    app = create(
        draft,
        m,
        c,
        initial,
        personal.DB,
        scouting=Scouting(personal.DB, draft),
        manual_start=True,
    )
    app.include_router(router())
    app.mount("/icons", StaticFiles(directory=root / m["version"]))
    app.mount("/", StaticFiles(directory=Path("dist"), html=True))
    return app
