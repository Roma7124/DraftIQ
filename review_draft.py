"""Read-only role projections and final composition evidence."""

import sqlite3
from fractions import Fraction
from itertools import combinations

from competitive.database import connect
from competitive.statistics import analyze, relationships
from domain import roles
from personal import history
from recommend import assignments, declaration, pool_details


def project(picks, evidence):
    # Private placeholder permits unresolved collisions without inventing a role.
    paths = assignments(picks, lambda c: [*evidence[c], "unknown-" + c])

    def quality(path):
        support = [evidence[c][r] for c, r in path.items() if r in evidence[c]]
        return len(support), sorted(support, reverse=True)

    best = max(map(quality, paths))
    viable = [p for p in paths if quality(p)[0] == best[0]]
    preferred = [p for p in viable if quality(p) == best]
    out = {}
    for x in picks:
        c = x["id"]
        options = [r for r in roles if any(p[c] == r for p in viable)]
        top = {p[c] for p in preferred}
        auto = next(iter(top)) if len(top) == 1 else None
        out[c] = {
            "role": x["role"] or (auto if auto in roles else None),
            "manual": bool(x["role"]),
            "options": options,
        }
    return out


def inspect(state, q, db_path, personal_path):
    picks = [
        x
        for x in state["history"]
        if x["op"] == "pick" and x["id"] not in state.get("blocked", ())
    ]
    final = len(picks) == 10
    meta = None
    pairs = {}
    try:
        with connect(db_path) as db:
            db.execute("BEGIN")
            meta = analyze(db, q.patches, q.league, None, q.side, q.target)
            if final:
                # Use the same frozen historical-side filter as the recommender.
                ids = {int(x["id"]) for x in picks}
                for row in relationships(
                    db, None, q.patches, q.league, None, q.side, q.target, against=ids
                )["rows"]:
                    if row["anchor"] in ids:
                        pairs[
                            str(row["anchor"]),
                            str(row["other"]),
                            row["role"],
                            row["other_role"],
                            row["type"],
                        ] = row
    except (sqlite3.Error, ValueError, OSError):
        meta = None
    stats = meta["rows"] if meta else {}
    teams = []
    for ours, key in [(True, "team"), (False, "rival")]:
        roster = state[key]
        team = [x for x in picks if x["ours"] == ours]
        observed = {}
        for r, p in roster.items():
            if not personal_path or not team:
                continue
            name = p["name"].casefold()
            try:
                data = history(personal_path, state["links"].get(name, name), r)
            except (sqlite3.Error, OSError):
                continue
            for row in data.get("rows", []):
                observed[r, row["id"]] = row
        scores = {}
        samples = {}
        for x in team:
            cid = x["id"]
            scores[cid] = {}
            for r in roles:
                player = roster.get(r)
                count = stats.get(cid, {}).get("roles", {}).get(r, 0)
                n = observed.get((r, cid), {}).get("n", 0)
                g = declaration(player, r, cid, q.mode == "personal") if player else "?"
                if count or n or g in ("S", "A", "B"):
                    scores[cid][r] = (g in ("S", "A", "B"), n, count)
            public = stats.get(cid, {}).get("roles", {})
            total = sum(public.values())
            samples[cid] = {
                r: (pool, n, Fraction(count, total) if total else Fraction(0), count)
                for r, (pool, n, count) in scores[cid].items()
            }
        projection = project(team, samples)
        group = []
        for x in team:
            c = x["id"]
            choice = projection[c]
            r = choice["role"]
            p = roster.get(r)
            v = stats.get(c, {})
            group.append(
                {
                    **choice,
                    "id": c,
                    "label": x["pickLabel"],
                    "player": p["name"] if p else None,
                    "pool": p["pool"].get(c, "?") if p else "?",
                    **pool_details(p, r, c, q.mode == "personal"),
                    "personal": observed.get((r, c)),
                    "priority": [
                        v.get("presence_count", 0),
                        v.get("picks", 0),
                        v.get("bans", 0),
                    ],
                    "evidence": scores[c],
                }
            )
        teams.append(group)

    def compare(a, b, kind):
        pair = pairs.get((a["id"], b["id"], a["role"], b["role"], kind))
        return {"a": a["id"], "b": b["id"], "pair": pair}

    matches = []
    duos = []
    if final:
        for r in roles:
            a, b = (next((x for x in team if x["role"] == r), None) for team in teams)
            matches.append(
                {
                    "role": r,
                    **(
                        compare(a, b, "direct")
                        if a and b
                        else {"a": a and a["id"], "b": b and b["id"], "pair": None}
                    ),
                }
            )
        duos = [
            [compare(a, b, "synergy") for a, b in combinations(team, 2)]
            for team in teams
        ]
    return {
        "teams": teams,
        "matches": matches,
        "duos": duos,
        "coverage": {
            k: meta[k] for k in ("n", "cutoff", "version", "filters", "warnings")
        }
        if meta
        else None,
    }
