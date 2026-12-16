"""Conditional frequencies at a public draft prefix. One opportunity per game."""

from collections import Counter
from itertools import groupby

from .rotation_audit import ORDER, provenance, rule


def games(db, patches, league):
    """Read one filtered stream. Never join participants (would multiply draft events)."""
    sql = (
        """
        SELECT g.id,g.gameid,g.date,g.first_pick,g.order_status,c.league,c.season,c.split,
               e.picks,e.bans,e.validated_order,a.side,a.kind,a.ordinal,a.champion,a.global_order
        FROM games g JOIN competitions c ON g.competition=c.id
        JOIN eligibility e ON e.game=g.id JOIN draft_actions a ON a.game=g.id
        WHERE g.patch IN ("""
        + ",".join("?" for _ in patches)
        + ")"
    )
    params = list(patches)
    if league:
        sql += " AND c.league=?"
        params.append(league)
    for _, rows in groupby(
        db.execute(sql + " ORDER BY g.id", params), key=lambda g: g["id"]
    ):
        slots = {}
        positions = {}
        for row in rows:
            key = row["side"], row["kind"], row["ordinal"]
            slots[key] = str(row["champion"]) if row["champion"] is not None else None
            positions[key] = row["global_order"]
        yield row, slots, positions


def opportunities(
    db, patches, league, side, turns, history, catalog, *, availability=None
):
    """availability, when independently verified, maps gameid to the eligible roster
    BEFORE the first ban (after historical restrictions and previous Fearless games).
    OE alone has no such field. Never infer it from future selections.
    """
    n = len(history)
    turn = turns[n]
    label = turn.get("pickLabel")
    block = {"R1": "R1 + R2", "B2": "B2 + B3", "B4": "B4 + B5"}.get(label)
    # The first picker is A. Keep physical side for filtering, including red-first games.
    opener = turns[6]["ours"]
    prefix = [(a["ours"] == opener, a["id"]) for a in history if a["op"] == "pick"]
    prior = set(prefix)

    def name(cid):
        return catalog.get(cid, {}).get("name", cid)

    context = (
        " · ".join(
            ("Abre" if first else "Responde")
            + " con "
            + ", ".join(name(cid) for a, cid in prefix if a == first)
            for first in (True, False)
            if any(a == first for a, _ in prefix)
        )
        or "Sin picks previos"
    )
    total = eligible = relative_eligible = 0
    exact = []
    relative = []
    for g, slots, positions in games(db, patches, league):
        total += 1
        if len(slots) != 20:
            continue
        first = g["first_pick"]
        if first not in ORDER or g["order_status"] == "CONFLICT":
            continue
        order = ORDER[first]
        actor = order[n][0]
        if side and side != actor:
            continue
        pick_status, full_status = provenance(g, positions)
        status = pick_status if label else full_status
        if label and not g["picks"]:
            continue
        if not label and not g["bans"]:
            continue
        ids = (slots[order[n]], slots[order[n + 1]]) if block else (slots[order[n]],)
        if not all(ids):
            continue
        # The opening and the respondent's own first two ordinals are identifiable
        # without asserting any intervening opponent turns or ban order.
        if label in ("R1", "R2"):
            relative_eligible += 1
            if slots[first, "pick", 1] == prefix[0][1] and (
                label == "R1" or slots[actor, "pick", 1] == prefix[1][1]
            ):
                relative.append(("ordinal", ids, None, None))
        if status == "UNKNOWN":
            if label != "B1":
                continue
            status = "OPENING"
        eligible += 1
        previous = {
            (s == first, slots[s, k, i]) for s, k, i in order[:n] if k == "pick"
        }
        if previous != prior:
            continue
        roster = (availability or {}).get(g["gameid"])
        available = None
        if roster is not None and full_status != "UNKNOWN":
            available = set(roster).difference(slots[key] for key in order[:n])
            if not available.issuperset(ids):
                available = (
                    None  # Contradictory roster cannot certify this opportunity.
                )
        exact.append(
            (
                status.lower(),
                ids,
                available,
                rule(g) if status == "RECONSTRUCTED" else None,
            )
        )

    # Do not pool ordinal-only responses with certified rotation sequences.
    use_relative = not exact and label in ("R1", "R2")
    rows = relative if use_relative else exact
    origins = Counter(r[0] for r in rows)
    rules = sorted({r[3] for r in rows if r[3]})
    if use_relative:
        context += " · " + (
            "Primer y segundo pick propios del respondedor"
            if block
            else "Segundo pick propio del respondedor"
        )
    side_label = "Azul" if side == "Blue" else "Rojo" if side else "Ambos lados"
    note = f"{side_label} según el equipo que actúa. Se compara por prioridad de apertura. "
    if rules:
        note += "Reglas aplicadas · " + ", ".join(rules) + ". "
    if use_relative:
        note += "Sin coincidencias de orden exacto. Solo se comparan ordinales del respondedor. "
    elif not rows:
        note += "Sin coincidencias verificables para este turno y composición. "
    if not any(row[2] is not None for row in rows):
        note += "OE no certifica todos los bloqueos de serie ni las inhabilitaciones. Solo frecuencia bruta."
    actor, _, index = ORDER["Blue"][n]
    info = {
        "turn": label or f"Ban {'azul' if actor == 'Blue' else 'rojo'} {index}",
        "block": block,
        "total": total,
        "eligible": relative_eligible if use_relative else eligible,
        "matched": len(rows),
        "context": context,
        "note": note,
        "observed": origins["observed"],
        "reconstructed": origins["reconstructed"],
        "opening": origins["opening"],
        "ordinal": origins["ordinal"],
        "exactEligible": eligible,
        "exactMatched": len(exact),
    }
    return info, rows


def adjusted(rows, ids):
    valid = [
        choices
        for _, choices, available, _ in rows
        if available is not None and available.issuperset(ids)
    ]
    if not valid:
        return None
    hits = sum(
        (choices[0] == ids[0] if len(ids) == 1 else set(choices) == set(ids))
        for choices in valid
    )
    return {"hits": hits, "total": len(valid)}


def summarize(sample, candidates, pair_roles, partners):
    info, rows = sample
    counts = Counter(ids[0] for _, ids, _, _ in rows)
    singles = [
        {"id": x["id"], "hits": counts[x["id"]], "adjusted": adjusted(rows, (x["id"],))}
        for x in sorted(candidates, key=lambda x: -counts[x["id"]])
    ]
    pairs = []
    if info["block"]:
        ordered = Counter(ids for _, ids, _, _ in rows)
        seen = set()

        def add(a, b):
            key = frozenset((a, b))
            if key in seen:
                return
            fits = pair_roles(a, b)
            if not fits:
                return
            seen.add(key)
            pairs.append(
                {
                    "ids": [a, b],
                    "roles": fits,
                    "hits": ordered[a, b] + ordered[b, a],
                    "ordered": ordered[a, b],
                    "reverse": ordered[b, a],
                    "adjusted": adjusted(rows, (a, b)),
                }
            )

        for a, b in sorted(
            ordered, key=lambda p: (-ordered[p] - ordered[p[::-1]], -ordered[p], p)
        ):
            add(a, b)
            add(b, a)
            if len(pairs) >= 5:
                break
        # Compatible fallbacks are not observations. Give each anchor a chance
        # before repeating an anchor, preferring pairs without already shown names.
        if not pairs:
            covered = set()
            anchors = [x["id"] for x in candidates]
            for distinct in (True, False):
                for cid in anchors:
                    if distinct and cid in covered:
                        continue
                    for partner in partners:
                        if cid == partner or distinct and partner in covered:
                            continue
                        before = len(pairs)
                        add(cid, partner)
                        if len(pairs) > before:
                            covered.update((cid, partner))
                            break
                    if len(pairs) >= 5:
                        break
                if len(pairs) >= 5:
                    break
    return {**info, "singles": singles, "pairs": pairs}
