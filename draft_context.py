"""Read-only, descriptive draft evidence. Not used by either recommendation policy."""

from datetime import datetime, timedelta
from typing import Literal

import fearless_outlook
import recommend
from competitive import statistics
from competitive.database import target
from domain import roles

Window = Literal["target", "3patch", "5patch", "90d", "180d"]


def relation_window(db, patch, choice, cutoff=None):
    if not patch:
        raise ValueError("Configura un parche objetivo para consultar relaciones.")
    close = db.execute(
        "SELECT max(date) FROM games WHERE patch=? AND (? IS NULL OR date<=?)",
        (patch, cutoff, cutoff),
    ).fetchone()[0]
    since = None
    available = []
    if close:
        available = [
            row[0]
            for row in db.execute(
                """
                SELECT p.label FROM patches p
                JOIN patches objective ON objective.label=?
                WHERE (p.major,p.minor)<=(objective.major,objective.minor)
                  AND EXISTS (SELECT 1 FROM games g WHERE g.patch=p.label AND g.date<=?)
                ORDER BY p.major DESC,p.minor DESC
                """,
                (patch, close),
            )
        ]
    if choice.endswith("d") and close:
        since = (
            datetime.fromisoformat(close) - timedelta(days=int(choice[:-1]))
        ).isoformat(" ")
    if choice == "target":
        labels = [patch]
    elif choice.endswith("patch"):
        labels = available[: int(choice[0])]
    else:
        labels = available
    return labels, since, close


def describe(db, state, cid, choice, league=None, training=False, partner=None):
    scope = state.get("scope") or {}
    patch = (
        scope.get("context_target")
        if "context_target" in scope
        else (
            scope["patches"][0]
            if scope.get("target") and scope.get("patches")
            else target(db)
        )
    )
    league = scope["league"] if scope else league
    labels, since, close = relation_window(
        db, patch, choice, scope.get("context_cutoff")
    )
    picks = {x["id"]: x for x in state["history"] if x["op"] == "pick"}
    turn = next(iter(state["turns"][len(state["history"]) :]), {})
    ban = turn.get("op") == "ban"
    actor = turn.get("ours", True)
    focus = picks[cid]["ours"] if cid in picks else (not actor if ban else actor)

    def pool(team):
        return {
            role: {
                **recommend.pool_details(player, role, cid),
                "player": player["name"],
            }
            for role, player in state.get(team, {}).items()
        }

    meta = statistics.analyze(db, [patch], league)
    priority = meta["rows"].get(cid)
    ours, rival = pool("team"), pool("rival")
    # A proposed partner is an explicit co-selection query, not a draft action.
    anchors = dict(picks)
    used_ids = {action["id"] for action in state["history"]} | set(
        state.get("blocked", ())
    )
    if partner:
        if ban or not turn or partner == cid or {partner, cid} & used_ids:
            raise ValueError("La pareja no está disponible en este turno.")
        anchors[partner] = {"ours": focus, "role": None}
    occupied = {
        x["role"] for x in picks.values() if x["ours"] == focus and x["id"] != cid
    }

    rows = []
    eligible = 0
    period = (None, None)
    if labels and close:
        evidence = statistics.relationships(
            db,
            int(cid),
            labels,
            league,
            side=scope.get("side"),
            against=[int(c) for c in anchors if c != cid],
            since=since,
            until=close,
        )
        eligible = evidence["eligible"]
        period = evidence["period"]
        for row in evidence["rows"]:
            other = anchors[str(row["other"])]
            same_team = other["ours"] == focus
            if (row["type"] == "synergy") != same_team:
                continue
            if (
                row["role"] in occupied
                or other["role"]
                and other["role"] != row["other_role"]
                or cid in picks
                and picks[cid]["role"]
                and picks[cid]["role"] != row["role"]
            ):
                continue
            # Leave unresolved roles explicit. No historical role is assigned to the live board.
            rows.append(
                {
                    **row,
                    "hypothesis": not other["role"]
                    or cid not in picks
                    or not picks[cid]["role"],
                    "interval": recommend.wilson(row["wins"], row["n"]),
                }
            )
    used = next((x["op"] for x in state["history"] if x["id"] == cid), None)
    blocked = cid in state.get("blocked", ())
    pool_roles = ours if focus else rival
    position_counts = (priority or {}).get("roles", {})
    possible = [
        r
        for r in roles
        if r not in occupied
        and (
            position_counts.get(r)
            or (
                pool_roles.get(r, {}).get("verified")
                and pool_roles[r]["manual_grade"] in ("S", "A", "B")
            )
        )
    ]
    if cid in picks and picks[cid]["role"]:
        possible = [picks[cid]["role"]]
    outlook = (
        fearless_outlook.outlook(state, training=training)
        if state.get("series")
        else None
    )
    return {
        "partner": partner,
        "id": cid,
        "legal": not used and not blocked,
        "used": used,
        "blocked": blocked,
        "ban": ban,
        "focus_ours": focus,
        "priority": priority,
        "priority_n": meta["n"],
        "target": patch,
        "source": meta["source"],
        "version": meta["version"],
        "window": choice,
        "patches": labels,
        "league": league,
        "side": scope.get("side"),
        "cutoff": close,
        "since": since,
        "period": period,
        "eligible": eligible,
        "rows": rows,
        "ours": ours,
        "rival": rival,
        "positions": possible,
        "fixed_role": picks[cid]["role"] if cid in picks else None,
        "fearless_dependency": bool(outlook and cid in outlook["dependencies"]),
        "fearless_horizon": outlook["dependencyThrough"] if outlook else None,
    }
