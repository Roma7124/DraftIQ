"""Confirmed champion availability for a Full Fearless series."""

from domain import roles
from matching import match


def outlook(state, *, training=False, consume=None):
    series = state["series"]
    if (
        not series
        or not series["fearless"]
        or series["best"] not in (3, 5)
        or series["finished"]
    ):
        return None
    remaining = series["best"] - len(series["games"])
    current = len(series["games"]) + 1
    used = set(state["blocked"])
    games = range(current, current + remaining)
    slots = [f"G{g} {role}" for g in games for role in roles]
    grades = ("S", "A", "B") if training else ("S", "A")
    team = state["team"]
    available = {
        r: sorted(
            cid
            for cid, grade in team[r]["pool"].items()
            if grade in grades
            and (
                team[r]["status"] == "CONFIRMED" or cid in team[r].get("confirmed", ())
            )
        )
        for r in roles
    }
    picks = [x for x in state["history"] if x["op"] == "pick"]
    selected = {x["id"] for x in picks if x["ours"]}
    rival = {x["id"] for x in picks if not x["ours"]}
    bans = {x["id"] for x in state["history"] if x["op"] == "ban"}
    required = {
        x["id"]: [
            f"G{current} {r}"
            for r in ([x["role"]] if x["role"] else roles)
            if x["role"] or x["id"] in available[r]
        ]
        for x in picks
        if x["ours"]
    }
    candidates = {}
    availability = {}
    for r, ids in available.items():
        alive = set(ids) - used - rival - selected
        availability[r] = {
            "name": team[r]["name"],
            "grades": {cid: team[r]["pool"][cid] for cid in ids},
            "historical": sorted(set(ids) & used),
            "current": sorted(alive - bans),
            "future": sorted(alive),
        }
        for cid in sorted(alive):
            for g in games:
                if g != current or cid not in bans:
                    candidates.setdefault(cid, []).append(f"G{g} {r}")
    horizons = []
    for g in games:
        subset = slots[: (g - current + 1) * len(roles)]
        allowed = set(subset)
        reduced = {
            cid: [r for r in rs if r in allowed] for cid, rs in candidates.items()
        }
        status = match(required, reduced, subset)
        feasible = status["ok"]
        # Once impossible, greater horizons cannot restore feasibility.
        horizons.append(
            {
                "game": g,
                "ok": feasible,
                "vacant": status["slots"],
                "contested": status["vertices"] if not feasible else [],
            }
        )
    first_impossible = next((h for h in horizons if not h["ok"]), None)
    feasible = [h for h in horizons if h["ok"]]
    dependencies = []
    if feasible:
        horizon = slots[: (feasible[-1]["game"] - current + 1) * len(roles)]
        scope = set(horizon)
        alternatives = {
            cid: [r for r in rs if r in scope] for cid, rs in candidates.items()
        }
        dependencies = [
            cid
            for cid in sorted(alternatives)
            if not match(
                required, {k: v for k, v in alternatives.items() if k != cid}, horizon
            )["ok"]
        ]
    impact = None
    if consume and consume in candidates:
        remaining_candidates = {k: v for k, v in candidates.items() if k != consume}
        impact = {"id": consume, "roles": []}
        for slot in candidates[consume]:
            if not slot.startswith(f"G{current} "):
                continue
            fixed = {**required, consume: [slot]}
            first_failure = None
            for g in games:
                subset = slots[: (g - current + 1) * len(roles)]
                allowed = set(subset)
                reduced = {
                    cid: [r for r in rs if r in allowed]
                    for cid, rs in remaining_candidates.items()
                }
                if not match(fixed, reduced, subset)["ok"]:
                    first_failure = g
                    break
            impact["roles"].append(
                {
                    "role": slot.split()[1],
                    "current": first_failure != current,
                    "series": first_failure is None,
                    "firstImpossible": first_failure,
                }
            )
    return {
        "games": remaining,
        "firstImpossible": first_impossible,
        "impact": impact,
        "dependencyThrough": feasible[-1]["game"] if feasible else None,
        "horizons": horizons,
        "roles": availability,
        "shared": sorted(
            cid
            for cid in candidates
            if sum(cid in ids for ids in available.values()) > 1
        ),
        "dependencies": dependencies,
        "unknownPicks": sorted(cid for cid, rs in required.items() if not rs),
        "alreadyPicked": sorted(selected),
        "blocked": len(used),
    }
