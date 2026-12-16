"""Local training sessions. All operations run inside the existing revision transaction."""

import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

import recommend
import review_draft
from domain import sequence


class Command(BaseModel):
    op: Literal[
        "create",
        "resume",
        "archive",
        "save",
        "standalone",
        "restart",
        "finish",
        "manual",
        "auto",
        "pause",
        "play",
        "step",
    ]
    name: str = Field(default="", max_length=80)
    best: Literal[1, 3, 5] = 3
    fearless: bool = False
    id: int | None = None
    winner: Literal["ours", "rival"] | None = None
    filters: recommend.Options | None = None


def setup(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS series(
      id INTEGER PRIMARY KEY, name TEXT NOT NULL, best INTEGER NOT NULL CHECK(best IN(1,3,5)),
      fearless INTEGER NOT NULL, version TEXT NOT NULL, draft TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS series_games(
      series_id INTEGER NOT NULL REFERENCES series(id), number INTEGER NOT NULL,
      winner TEXT NOT NULL CHECK(winner IN('ours','rival')), snapshot TEXT NOT NULL,
      PRIMARY KEY(series_id,number));
    """)


def overview(con, s):
    saved = []
    active = None
    for sid, name, best, fearless, archived, ours, rival in con.execute("""
        SELECT s.id,s.name,s.best,s.fearless,s.archived,
        count(CASE WHEN winner='ours' THEN 1 END),count(CASE WHEN winner='rival' THEN 1 END)
        FROM series s LEFT JOIN series_games g ON g.series_id=s.id
        GROUP BY s.id ORDER BY s.id DESC"""):
        info = {
            "id": sid,
            "name": name,
            "best": best,
            "fearless": bool(fearless),
            "archived": bool(archived),
            "score": [ours, rival],
            "finished": max(ours, rival) > best // 2,
            "games": [],
        }
        saved.append(info)
        if sid == s.get("active_id"):
            games = [
                json.loads(row[0])
                for row in con.execute(
                    "SELECT snapshot FROM series_games WHERE series_id=? ORDER BY number",
                    (sid,),
                )
            ]
            active = {**info, "games": games}
    blocked = []
    if active and active["fearless"]:
        # A closed series displays its final board, not a fictitious following game.
        previous = active["games"][:-1] if active["finished"] else active["games"]
        blocked = [
            a["id"] for game in previous for a in game["history"] if a["op"] == "pick"
        ]
    return active, saved, blocked


def snapshot(s):
    return {
        k: s.get(k)
        for k in (
            "config",
            "scope",
            "history",
            "automatic",
            "paused",
            "pool_start",
            "players_start",
            "pause_reason",
        )
    }


def persist(con, s):
    if s.get("active_id"):
        con.execute(
            "UPDATE series SET draft=? WHERE id=?",
            (json.dumps(snapshot(s)), s["active_id"]),
        )


def pool_snapshot(s, blocked):
    return {
        r: {
            c: g
            for c, g in p["pool"].items()
            if c not in blocked and g in ("S", "A", "B")
        }
        for r, p in s["team"].items()
    }


def clear_board(s):
    s.update(
        history=[],
        scope=None,
        pool_start=None,
        players_start=None,
        paused=s["automatic"],
        pause_reason=None,
    )


def handle(con, s, cmd, active, blocked, competitive_path, personal_path):
    op = cmd.op
    if op in ("save", "restart", "finish", "standalone") and not active:
        raise HTTPException(409, "No hay una serie activa")
    if op == "save":
        return
    if op == "archive":
        if (
            cmd.id == s.get("active_id")
            or not con.execute(
                "UPDATE series SET archived=1 WHERE id=?", (cmd.id,)
            ).rowcount
        ):
            raise HTTPException(409, "Elige una serie guardada no activa")
        return
    if op in ("create", "restart", "resume", "standalone"):
        if not active:
            s["individual"] = snapshot(s)
        if op == "standalone":
            s.update(s.pop("individual"))
            s.pop("active_id", None)
        elif op == "resume":
            row = con.execute(
                "SELECT version,draft FROM series WHERE id=?", (cmd.id,)
            ).fetchone()
            if not row or row[0] != s["version"]:
                raise HTTPException(409, "Serie inexistente o catálogo incompatible")
            s["scope"] = None  # pre-scope snapshots must not inherit the outgoing scope
            s.update(json.loads(row[1]), active_id=cmd.id)
            con.execute("UPDATE series SET archived=0 WHERE id=?", (cmd.id,))
        else:
            name, best, fearless = (
                cmd.name.strip() or f"Serie BO{cmd.best}",
                cmd.best,
                cmd.fearless,
            )
            if op == "restart":
                name, best, fearless = (
                    active["name"],
                    active["best"],
                    active["fearless"],
                )
            clear_board(s)
            s["active_id"] = con.execute(
                "INSERT INTO series(name,best,fearless,version,draft) VALUES(?,?,?,?,?)",
                (name, best, fearless, s["version"], "{}"),
            ).lastrowid
        if op in ("resume", "standalone"):
            s["automatic"] = False
        s["paused"] = s["automatic"]
        s["pause_reason"] = None
        return
    if active and active["finished"]:
        raise HTTPException(409, "La serie ha terminado")
    if op == "finish":
        if not cmd.winner or len(s["history"]) != len(sequence(s["config"]["side"])):
            raise HTTPException(422, "Completa el draft y registra el ganador")
        number = len(active["games"]) + 1
        grades = s.get("pool_start") or pool_snapshot(s, blocked)
        filters = cmd.filters or recommend.Options(rev=s["rev"])
        try:
            effective = recommend.scoped(filters, s.get("scope"))
        except ValueError:
            effective = filters.model_copy(update={"patches": [], "target": False})
        report = review_draft.inspect(s, effective, competitive_path, personal_path)
        game = {
            "number": number,
            "side": s["config"]["side"],
            "winner": cmd.winner,
            "history": s["history"],
            "blocked": blocked,
            "players": s.get("players_start"),
            "poolGrades": grades,
            "pools": {r: list(v) for r, v in grades.items()},
            "report": report,
            "filters": effective.model_dump(),
            "scope": s.get("scope"),
            "catalog": s["version"],
        }
        con.execute(
            "INSERT INTO series_games VALUES(?,?,?,?)",
            (active["id"], number, cmd.winner, json.dumps(game)),
        )
        if active["score"][int(cmd.winner == "rival")] + 1 <= active["best"] // 2:
            clear_board(s)
        return
    if op in ("auto", "manual"):
        s.update(automatic=op == "auto", paused=False, pause_reason=None)
    elif op in ("pause", "play"):
        if not s["automatic"]:
            raise HTTPException(409, "El rival está en modo manual")
        s.update(paused=op == "pause", pause_reason=None)
