"""Game-based descriptive counts. Role filters never change bans or presence."""

from collections import Counter, defaultdict

from .database import target, window

SIDES = ("Blue", "Red")
ROLES = ("TOP", "JG", "MID", "ADC", "SUP")


def rate(value, n):
    return 100 * value / n if n else None


def metadata(db):
    batch = db.execute(
        "SELECT id,imported_utc,sha256,importer FROM batches ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return {
        "source": "Oracle’s Elixir · Tim Sevenhuysen",
        "cutoff": db.execute("SELECT max(date) FROM games").fetchone()[0],
        "version": f"{batch[3]}-{batch[0]}-{batch[2][:12]}" if batch else None,
        "updated": batch[1] if batch else None,
        "target": target(db),
    }


def options(db):
    return {
        "patches": [
            dict(r)
            for r in db.execute(
                """SELECT patch,count(*) games FROM games JOIN patches ON patch=label GROUP BY patch ORDER BY major DESC,minor DESC"""
            )
        ],
        "leagues": [
            r[0]
            for r in db.execute(
                "SELECT DISTINCT league FROM competitions WHERE league!='' ORDER BY league"
            )
        ],
    }


def _scope(db, patches, league, use_target, since=None, until=None):
    labels = window(db, patches, use_target=use_target)
    params = list(labels)
    where = "patch IN (" + ",".join("?" for _ in labels) + ")"
    if league:
        where += " AND league=?"
        params.append(league)
    if since is not None:
        where += " AND date>?"
        params.append(since)
    if until is not None:
        where += " AND date<=?"
        params.append(until)
    # Compact, connection-local scope shared by all three queries.
    db.execute("PRAGMA temp_store=MEMORY")
    db.execute(
        "CREATE TEMP TABLE scope(id INTEGER PRIMARY KEY,p,b,positions,winner,league,patch,date)"
    )
    db.execute(
        "INSERT INTO scope SELECT id,picks,bans,positions,winner,league,patch,date FROM coverage WHERE "
        + where,
        params,
    )
    return labels


def analyze(db, patches=None, league=None, role=None, side=None, use_target=False):
    labels = _scope(db, patches, league, use_target)
    total, pn, bn, an, rn, end = db.execute(
        "SELECT count(*),total(p),total(b),total(p AND b),total(p AND positions),max(date) FROM scope"
    ).fetchone()
    n = {
        "games": total,
        "picks": int(rn if role else pn),
        "bans": int(bn),
        "presence": int(an),
        "role_games": int(rn),
    }
    counts = defaultdict(lambda: {s: Counter() for s in SIDES})
    for cid, s, r, pos, common, num, results, wins in db.execute("""
        SELECT a.champion,a.side,a.role,g.positions,g.b,count(*),count(g.winner),sum(g.winner=a.side)
        FROM scope g CROSS JOIN participants a ON a.game=g.id WHERE g.p
        GROUP BY a.champion,a.side,a.role,g.positions,g.b"""):
        c = counts[cid][s]
        if common:
            c["presence"] += num
        if pos:
            c[r] += num
        if not role or (pos and r == role):
            c.update(picks=num, results=results, wins=wins or 0)
    for cid, s, num, common in db.execute("""
        SELECT a.champion,a.side,count(*),sum(g.p)
        FROM scope g CROSS JOIN draft_actions a ON a.game=g.id WHERE g.b AND a.kind='ban'
        GROUP BY a.champion,a.side"""):
        counts[cid][s].update(bans=num, presence=common)

    def metrics(c):
        return {
            "picks": c["picks"],
            "pick_rate": rate(c["picks"], n["picks"]),
            "bans": c["bans"],
            "ban_rate": rate(c["bans"], n["bans"]),
            "presence_count": c["presence"],
            "presence": rate(c["presence"], n["presence"]),
            "wins": c["wins"],
            "losses": c["results"] - c["wins"],
            "results": c["results"],
            "win_rate": rate(c["wins"], c["results"]),
        }

    rows = {}
    for cid, name in db.execute("SELECT id,oe_name FROM champions"):
        sides = counts[cid]
        c = sides[side] if side else sides["Blue"] + sides["Red"]
        role_sample = sum(c[r] for r in ROLES)
        rows[str(cid)] = {
            "role_sample": role_sample,
            "role_rates": {r: rate(c[r], role_sample) for r in ROLES},
            "name": name,
            **metrics(c),
            "roles": {r: c[r] for r in ROLES},
            "sides": {s: metrics(v) for s, v in sides.items()},
        }
    leagues = dict(db.execute("SELECT league,count(*) FROM scope GROUP BY league"))
    available = dict(db.execute("SELECT patch,count(*) FROM scope GROUP BY patch"))
    warnings = []
    if not total:
        warnings.append("NO_GAMES")
    if len(leagues) == 1:
        warnings.append("SINGLE_LEAGUE")
    if total and min(n.values()) < total:
        warnings.append("EXCLUSIONS")
    if any(v not in available for v in labels):
        warnings.append("MISSING_PATCH")
    db.execute("DROP TABLE scope")
    return {
        **metadata(db),
        "filters": {"patches": labels, "role": role, "league": league, "side": side},
        "n": n,
        "leagues": leagues,
        "patch_counts": available,
        "last_game": end,
        "role_independent": ["bans", "presence"],
        "warnings": warnings,
        "rows": rows,
    }


def relationships(
    db,
    champion,
    patches=None,
    league=None,
    role=None,
    side=None,
    use_target=False,
    kind=None,
    other_role=None,
    *,
    against=None,
    since=None,
    until=None,
):
    labels = _scope(db, patches, league, use_target, since, until)
    db.execute("DELETE FROM scope WHERE NOT p OR NOT positions OR winner IS NULL")
    eligible = db.execute("SELECT count(*) FROM scope").fetchone()[0]
    bases = defaultdict(Counter)
    focus = (
        list(dict.fromkeys([champion, *against]))
        if champion is not None and against is not None
        else []
    )
    base_filter = (
        "WHERE a.champion IN (" + ",".join("?" for _ in focus) + ")" if focus else ""
    )
    for cid, r, team, n, w in db.execute(
        f"""
        SELECT a.champion,a.role,a.side,count(*),sum(a.side=g.winner)
        FROM scope g CROSS JOIN participants a ON a.game=g.id
        {base_filter}
        GROUP BY a.champion,a.role,a.side""",
        focus,
    ):
        for key in (team, None):
            bases[cid, r, key].update(n=n, w=w)

    def base(cid, r, team):
        c = bases[cid, r, team]
        return {"n": c["n"], "wr": rate(c["w"], c["n"])}

    rows = []
    # Single anchor for profiles, all candidates against drafted champions for advice.
    targets = [champion] if against is None else list(against)
    column = "a.champion" if against is None else "b.champion"
    marks = ",".join("?" for _ in targets)
    anchor_filter = "AND a.champion=?" if focus else ""
    anchor_params = [champion] if focus else []
    for anchor, ar, b, br, ally, n, w in db.execute(
        f"""
        SELECT a.champion,a.role,b.champion,b.role,a.side=b.side,count(*),sum(a.side=g.winner)
        FROM participants a JOIN scope g ON g.id=a.game
        JOIN participants b ON b.game=a.game AND b.slot!=a.slot
        WHERE {column} IN ({marks}) {anchor_filter} AND (? IS NULL OR a.side=?)
          AND (? IS NULL OR a.role=?) AND (? IS NULL OR b.role=?)
        GROUP BY a.champion,a.role,b.champion,b.role,a.side=b.side""",
        (*targets, *anchor_params, side, side, role, role, other_role, other_role),
    ):
        relation = "synergy" if ally else "direct" if ar == br else "indirect"
        bot = bool(ally and {ar, br} == {"ADC", "SUP"})
        if kind and kind != relation and not (kind == "botlane" and bot):
            continue
        ba = base(anchor, ar, side)
        bb = base(
            b, br, side if ally or not side else ("Red" if side == "Blue" else "Blue")
        )
        wr = rate(w, n)
        rows.append(
            {
                "anchor": anchor,
                "role": ar,
                "other": b,
                "other_role": br,
                "type": relation,
                "botlane": bot,
                "n": n,
                "wins": w,
                "losses": n - w,
                "wr": wr,
                "base_a": ba,
                "base_b": bb,
                "delta_a": wr - ba["wr"],
                "delta_b": rate(w if ally else n - w, n) - bb["wr"],
            }
        )
    period = tuple(db.execute("SELECT min(date),max(date) FROM scope").fetchone())
    db.execute("DROP TABLE scope")
    rows.sort(key=lambda row: -row["n"])
    return {
        **metadata(db),
        "champion": champion,
        "eligible": eligible,
        "period": period,
        "rows": rows,
        "filters": {
            "patches": labels,
            "league": league,
            "role": role,
            "side": side,
            "type": kind,
            "other_role": other_role,
        },
        "warnings": [] if rows else ["Sin observaciones para estos filtros"],
    }
