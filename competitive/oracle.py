"""Local Oracle's Elixir reader. Never infers global chronology from side."""

import csv
import hashlib
import itertools
import json
from datetime import UTC, datetime
from pathlib import Path

from .database import connect, patch_label

VERSION = "oe-2"
FIELDS = [
    "gameid",
    "datacompleteness",
    "url",
    "league",
    "year",
    "split",
    "playoffs",
    "date",
    "game",
    "patch",
    "participantid",
    "side",
    "position",
    "playername",
    "playerid",
    "teamname",
    "teamid",
    "firstPick",
    "champion",
    "ban1",
    "ban2",
    "ban3",
    "ban4",
    "ban5",
    "pick1",
    "pick2",
    "pick3",
    "pick4",
    "pick5",
    "gamelength",
    "result",
]
ROLES = {"top": "TOP", "jng": "JG", "mid": "MID", "bot": "ADC", "sup": "SUP"}
SIDES = ("Blue", "Red")
# Only externally identified games. League + season alone is not a tournament.
TOURNAMENTS = {
    "LOLTMNT05_90307": "Worlds 2024",
    "LOLTMNT01_306141": "Worlds 2025",
    "LOLTMNT03_337058": "LCK Cup 2026",
    "LOLTMNT03_337069": "LCK Cup 2026",
    "LOLTMNT03_337081": "LCK Cup 2026",
}


def catalog_names():
    from catalog import load

    manifest, champions = load()
    aliases = {
        "Bardo": "Bard",
        "Maestro Yi": "Master Yi",
        "Nunu y Willump": "Nunu & Willump",
    }
    names = {
        aliases.get(c["name"], c["name"]): int(key) for key, c in champions.items()
    }
    if len(names) != len(champions):
        raise ValueError("Alias de campeón ambiguo")
    return manifest["version"], names


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_games(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        data = csv.reader(f, strict=True)
        header = next(data, [])
        if len(set(header)) != len(header) or set(FIELDS) - set(header):
            raise ValueError(f"{path.name}: esquema OE no reconocido")
        indexes = [header.index(k) for k in FIELDS]

        def records():
            for row in data:
                if len(row) != len(header):
                    raise ValueError(f"Fila truncada {data.line_num}")
                yield {k: row[i] for k, i in zip(FIELDS, indexes)}

        seen = set()
        for gid, group in itertools.groupby(records(), key=lambda r: r["gameid"]):
            rows = list(group)
            if not gid or gid in seen or len(rows) != 12:
                raise ValueError(f"Partida no contigua, repetida o incompleta: {gid}")
            seen.add(gid)
            yield gid, rows
        if not seen:
            raise ValueError("Archivo sin partidas")


def save_game(db, batch, gid, rows, champions, fingerprint, existing):
    g = rows[0]
    teams = {r["side"]: r for r in rows if r["position"] == "team"}
    players = [r for r in rows if r["position"] != "team"]
    if (
        set(teams) != set(SIDES)
        or len(players) != 10
        or any(r["side"] not in teams for r in players)
    ):
        raise ValueError(f"{gid}: lados o participantes inválidos")
    for k in (
        "league",
        "date",
        "year",
        "split",
        "playoffs",
        "patch",
        "game",
        "gamelength",
    ):
        if any(r[k] != g[k] for r in rows):
            raise ValueError(f"{gid}: {k} contradictorio")
    datetime.fromisoformat(g["date"])
    issues = set()
    try:
        patch = patch_label(g["patch"])
    except ValueError:
        patch = None
        issues.add("unknown_patch")
    if patch:
        db.execute(
            "INSERT OR IGNORE INTO patches VALUES (?,?,?)",
            (patch, *map(int, patch.split("."))),
        )
    competition = g["league"], int(g["year"]), g["split"]
    db.execute(
        "INSERT OR IGNORE INTO competitions(league,season,split) VALUES (?,?,?)",
        competition,
    )
    comp_id = db.execute(
        "SELECT id FROM competitions WHERE league=? AND season=? AND split=?",
        competition,
    ).fetchone()[0]

    def positive(field):
        if {r[field] for r in teams.values()} == {"0", "1"} and all(
            not r[field] or r[field] == teams[r["side"]][field] for r in players
        ):
            return next(s for s, r in teams.items() if r[field] == "1")
        return None

    first, winner = positive("firstPick"), positive("result")
    if not first:
        issues.add("unknown_first_pick")
    if not winner:
        issues.add("invalid_result")

    def complete(values, n):
        return None not in values and "" not in values and len(set(values)) == n

    if not complete([r["teamid"] for r in teams.values()], 2):
        issues.add("team_id")
    if not complete([r["playerid"] for r in players], 10):
        issues.add("player_id")

    positions = all(
        {r["position"] for r in players if r["side"] == side} == set(ROLES)
        for side in SIDES
    )
    if not positions:
        issues.add("role")
    participants = []
    lineup = {s: set() for s in SIDES}

    def resolve(name):
        if name and name not in champions:
            issues.add("unmapped_champion")
        return champions.get(name)

    for r in players:
        cid = resolve(r["champion"])
        lineup[r["side"]].add(cid)
        participants.append(
            (
                r["side"],
                int(r["participantid"]),
                r["playerid"] or None,
                r["playername"],
                r["position"],
                ROLES.get(r["position"]),
                r["champion"],
                cid,
                r["result"],
            )
        )
    composition = complete(lineup["Blue"] | lineup["Red"], 10) and all(
        len(v) == 5 for v in lineup.values()
    )
    if not composition:
        issues.add("invalid_lineup")
    actions = []
    picked = {s: set() for s in SIDES}
    banned = []
    for side, r in teams.items():
        for kind in ("ban", "pick"):
            for i in range(1, 6):
                raw = r[f"{kind}{i}"]
                cid = resolve(raw)
                actions.append((side, kind, i, raw, cid))
                if kind == "pick":
                    picked[side].add(cid)
                else:
                    banned.append(cid)
    pickset = picked["Blue"] | picked["Red"]
    full_picks = complete(pickset, 10)
    full_bans = complete(banned, 10)
    if not full_picks:
        issues.add("incomplete_or_duplicate_pick")
    if not full_bans:
        issues.add("incomplete_or_duplicate_ban")
    conflict = bool(((pickset | lineup["Blue"] | lineup["Red"]) & set(banned)) - {None})
    mismatch = any(
        (picked[s] - {None}) - lineup[s] for s in SIDES if None not in lineup[s]
    )
    if conflict:
        issues.add("pick_ban_overlap")
    if mismatch:
        issues.add("pick_lineup_conflict")
    picks = full_picks and composition and picked == lineup and not conflict
    bans = full_bans and not conflict
    synergies = composition and not mismatch and not conflict
    status = (
        "CONFLICT"
        if conflict or mismatch
        else "TEAM_ORDER_ONLY"
        if picks and bans
        else "INCOMPLETE"
    )
    # No timestamps, observed global order or authenticated rules in this CSV.
    if existing:
        db.execute("DELETE FROM games WHERE id=?", (existing,))
    game = db.execute(
        """INSERT INTO games
        (id,gameid,batch,fingerprint,competition,tournament,playoffs,date,game_number,
        patch_raw,patch,first_pick,winner,seconds,completeness,source_url,order_status)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            existing,
            gid,
            batch,
            fingerprint,
            comp_id,
            TOURNAMENTS.get(gid),
            g["playoffs"] or None,
            g["date"],
            g["game"] or None,
            g["patch"],
            patch,
            first,
            winner,
            g["gamelength"] or None,
            g["datacompleteness"],
            g["url"],
            status,
        ),
    ).lastrowid
    db.execute("INSERT INTO revisions VALUES (?,?,?)", (batch, gid, fingerprint))
    db.executemany(
        "INSERT INTO game_teams VALUES (?,?,?,?,?,?)",
        [
            (game, s, r["teamid"] or None, r["teamname"], r["firstPick"], r["result"])
            for s, r in teams.items()
        ],
    )
    db.executemany(
        "INSERT INTO participants VALUES (?,?,?,?,?,?,?,?,?,?)",
        [(game, *p) for p in participants],
    )
    db.executemany(
        "INSERT INTO draft_actions VALUES (?,?,?,?,?,?,NULL)",
        [(game, *a) for a in actions],
    )
    db.executemany(
        "INSERT INTO issues VALUES (?,?)", [(game, k) for k in sorted(issues)]
    )
    db.execute(
        "INSERT INTO eligibility VALUES (?,?,?,?,?,?,?,?)",
        (
            game,
            picks,
            bans,
            False,
            synergies and positions,
            synergies,
            positions,
            False,
        ),
    )


def import_files(paths, db_path, *, catalog=None):
    version, champions = catalog if catalog is not None else catalog_names()
    stats = []
    with connect(db_path, write=True) as db:
        db.executemany(
            "INSERT OR IGNORE INTO champions VALUES (?,?)",
            [(v, k) for k, v in champions.items()],
        )
        if any(
            champions.get(r["oe_name"], r["id"]) != r["id"]
            for r in db.execute("SELECT * FROM champions")
        ):
            raise ValueError("Conflicto en el catálogo de campeones")
        for path in map(Path, paths):
            digest = checksum(path)
            previous = db.execute(
                "SELECT sha256,importer,catalog_version FROM batches WHERE source_file=? ORDER BY id DESC LIMIT 1",
                (path.name,),
            ).fetchone()
            if previous and tuple(previous) == (digest, VERSION, version):
                stats.append((path.name, "unchanged", 0))
                continue
            batch = db.execute(
                """INSERT INTO batches(source_file,sha256,imported_utc,importer,catalog_version)
                 VALUES (?,?,?,?,?)""",
                (
                    path.name,
                    digest,
                    datetime.now(UTC).isoformat(),
                    VERSION,
                    version,
                ),
            ).lastrowid
            changed = 0
            for count, (gid, rows) in enumerate(read_games(path), 1):
                fingerprint = hashlib.sha256(
                    json.dumps([VERSION, version, rows], ensure_ascii=False).encode()
                ).hexdigest()
                old = db.execute(
                    "SELECT id,fingerprint FROM games WHERE gameid=?", (gid,)
                ).fetchone()
                if old and old["fingerprint"] == fingerprint:
                    continue
                save_game(
                    db,
                    batch,
                    gid,
                    rows,
                    champions,
                    fingerprint,
                    old["id"] if old else None,
                )
                changed += 1
            if checksum(path) != digest:
                raise ValueError("CSV cambiado durante la lectura")
            db.execute(
                "UPDATE batches SET rows_read=?,games_seen=?,changed=? WHERE id=?",
                (count * 12, count, changed, batch),
            )
            stats.append((path.name, count, changed))
    return stats
