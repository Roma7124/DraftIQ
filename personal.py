"""Private offline Riot history. No credentials or network access."""

import json
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from competitive.statistics import rate
from domain import riot_key

DB = Path("data/personal.sqlite")
SOURCE = Path("data")
ROLES = {
    "TOP": "TOP",
    "JUNGLE": "JG",
    "MIDDLE": "MID",
    "BOTTOM": "ADC",
    "UTILITY": "SUP",
}
DAY = 86400000


def reason(info):
    ps = info["participants"]
    if info["queueId"] not in (420, 440):
        return "queue"
    if (
        len(ps) != 10
        or len({p["puuid"] for p in ps}) != 10
        or len({p["championId"] for p in ps}) != 10
    ):
        return "lineup"
    if any(p.get("gameEndedInEarlySurrender") for p in ps):
        return "early"
    for team in (100, 200):
        group = [p for p in ps if p["teamId"] == team]
        if len(group) != 5 or {p["teamPosition"] for p in group} != set(ROLES):
            return "roles"
        if len({p["win"] for p in group}) != 1:
            return "result"
    if sum(p["win"] for p in ps) != 5:
        return "result"
    return None


def ingest(source=SOURCE, path=DB):
    original = source / "draftiq.sqlite3"
    if Path(str(original) + "-wal").exists():
        raise ValueError("Cierra la base original antes de importar")
    with closing(
        sqlite3.connect(original.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as src:
        ids = dict(
            src.execute(
                "SELECT puuid,riot_id FROM players JOIN team_members USING(player_id)"
            )
        )
        roster = json.loads(Path("data/team.json").read_bytes())
        if len(ids) != 5 or set(ids.values()) != {p["name"] for p in roster.values()}:
            raise ValueError("Revisar identidades")
        expected = {
            (m, u): (champ, role, w, q)
            for m, u, champ, role, w, q in src.execute("""
        SELECT match_id,puuid,champion_name,observed_position,win,queue_id
        FROM participants JOIN matches USING(match_id) JOIN players USING(puuid) JOIN team_members USING(player_id)""")
        }
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS accounts(uid TEXT PRIMARY KEY, alias TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS games(id TEXT PRIMARY KEY,queue INTEGER,started INTEGER,patch TEXT,excluded TEXT);
        CREATE TABLE IF NOT EXISTS appearances(game TEXT,uid TEXT,champ TEXT,role TEXT,won INTEGER,PRIMARY KEY(game,uid));
        """)
        for uid, name in ids.items():
            db.execute(
                "INSERT OR IGNORE INTO accounts VALUES(?,?)", (uid, name.casefold())
            )
            if not db.execute(
                "SELECT 1 FROM accounts WHERE uid=? AND alias=?", (uid, name.casefold())
            ).fetchone():
                raise ValueError("Conflicto de cuenta")
        counts = Counter()
        seen = set()
        for file in (source / "matches").glob("*.json"):
            a = json.loads(file.read_bytes())
            mid = a["metadata"]["matchId"]
            if mid in seen:
                raise ValueError("Partida duplicada")
            seen.add(mid)
            info = a["info"]
            excluded = reason(info)
            patch = ".".join(info["gameVersion"].split(".")[:2])
            db.execute(
                "INSERT OR REPLACE INTO games VALUES(?,?,?,?,?)",
                (mid, info["queueId"], info["gameStartTimestamp"], patch, excluded),
            )
            counts[excluded or "valid"] += 1
            for p in info["participants"]:
                uid = p["puuid"]
                if uid not in ids:
                    continue
                if (p["riotIdGameName"] + "#" + p["riotIdTagline"]).casefold() != ids[
                    uid
                ].casefold() or expected.pop((mid, uid), None) != (
                    p["championName"],
                    p["teamPosition"],
                    p["win"],
                    info["queueId"],
                ):
                    raise ValueError("Discrepancia con SQLite")
                db.execute(
                    "INSERT OR REPLACE INTO appearances VALUES(?,?,?,?,?)",
                    (
                        mid,
                        uid,
                        str(p["championId"]),
                        ROLES.get(p["teamPosition"]),
                        p["win"],
                    ),
                )
                counts["rows_" + (excluded or "valid")] += 1
        if expected:
            raise ValueError("Faltan archivos")
        return counts


def history(path, name, role, queue=420, days=90, patch="", now=None):
    now = now if now is not None else int(datetime.now(UTC).timestamp() * 1000)
    if not path.exists():
        return {"available": False}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        uid = db.execute(
            "SELECT uid FROM accounts WHERE alias=?", (name.casefold(),)
        ).fetchone()
        if (
            not uid
            and db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='riot_aliases'"
            ).fetchone()
        ):
            uid = db.execute(
                "SELECT uid FROM riot_aliases WHERE alias=?", (riot_key(name),)
            ).fetchone()
        if not uid:
            return {"available": False}
        data = db.execute(
            """SELECT champ,role,won,started,patch FROM appearances JOIN games ON games.id=game
            WHERE uid=? AND excluded IS NULL AND started<=? AND (?=0 OR queue=?) ORDER BY started DESC""",
            (uid[0], now, queue, queue),
        ).fetchall()
    rows = {}
    for cid, r, w, t, v in data:
        if (
            (role and role != r)
            or (days and t < now - days * DAY)
            or (patch and v != patch)
        ):
            continue
        x = rows.setdefault(
            (cid, r),
            {"id": cid, "role": r, "n": 0, "wins": 0, "last": t, "activity": [0, 0, 0]},
        )
        x["n"] += 1
        x["wins"] += w
        x["wr"] = rate(x["wins"], x["n"])
        for i, d in enumerate((7, 30, 90)):
            x["activity"][i] += int(t >= now - d * DAY)
    return {
        "available": True,
        "rows": sorted(rows.values(), key=lambda x: -x["n"]),
        "patches": list(dict.fromkeys(x[4] for x in data)),
        "cutoff": data[0][3] if data else None,
        "now": now,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Importa un respaldo local de scouting."
    )
    parser.add_argument("source", type=Path, help="Carpeta explícita de origen")
    print(ingest(parser.parse_args().source))
