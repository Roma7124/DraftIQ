"""Audit relative picks independently from interleaved actions. Never write back to OE."""

from collections import Counter

from .database import connect
from .oracle import TOURNAMENTS

# Verified seasons only. See CONDITIONAL_RECOMMENDATIONS.md for rules and effective dates.
PERIODS = {
    ("LCK", "Cup"): ("2026-01-14", "2026-03-01"),
    ("LCK", "Rounds 1-2"): ("2026-04-01", "2026-06-14"),
    ("LCK", "Rounds 3-4"): ("2026-07-29", "2026-09-13"),
    ("HLL", "Summer"): ("2026-07-23", "2026-09-12"),
}


def rule(game):
    if (
        game["league"] == "LCP"
        and game["season"] == 2027
        and game["split"] == ""
        and "2026-11-10" <= game["date"][:10] <= "2026-11-13"
    ):
        return "LCP Promotion §6.2.3.2"
    span = PERIODS.get((game["league"], game["split"]))
    if (
        not span
        or game["season"] != 2026
        or not span[0] <= game["date"][:10] <= span[1]
    ):
        return None
    if game["league"] == "HLL":
        return "ERL 2026 §9.7.8" if game["first_pick"] == "Blue" else None
    return "LCK 2026 §7.7.1.1"


def _order(first):
    other = "Blue" if first == "Red" else "Red"
    counters = Counter()
    for kind, pattern in (
        ("ban", "ABABAB"),
        ("pick", "ABBAAB"),
        ("ban", "BABA"),
        ("pick", "BAAB"),
    ):
        for letter in pattern:
            side = first if letter == "A" else other
            counters[side, kind] += 1
            yield side, kind, counters[side, kind]


ORDER = {s: tuple(_order(s)) for s in ("Blue", "Red")}


def provenance(game, positions):
    """positions maps side/kind/ordinal to the direct event index, if provided."""
    first = game["first_pick"]
    if first not in ORDER or game["order_status"] == "CONFLICT":
        return "UNKNOWN", "UNKNOWN"
    timeline = ORDER[first]
    if game["order_status"] == "OBSERVED":
        if (
            game["validated_order"]
            and game["picks"]
            and game["bans"]
            and len(positions) == 20
            and all(positions.get(key) == i for i, key in enumerate(timeline, 1))
        ):
            return "OBSERVED", "OBSERVED"
        return "UNKNOWN", "UNKNOWN"
    if not rule(game) or any(i is not None for i in positions.values()):
        return "UNKNOWN", "UNKNOWN"
    pick = "RECONSTRUCTED" if game["picks"] else "UNKNOWN"
    return pick, pick if game["bans"] else "UNKNOWN"


def reconstruct(db, gameid):
    game = db.execute("SELECT * FROM coverage WHERE gameid=?", (gameid,)).fetchone()
    if not game:
        return None
    slots = {}
    positions = {}
    for side, kind, i, name, idx in db.execute(
        "SELECT side,kind,ordinal,champion_raw,global_order FROM draft_actions WHERE game=?",
        (game["id"],),
    ):
        slots[side, kind, i] = name
        positions[side, kind, i] = idx
    pick, full = provenance(game, positions)
    if pick == "UNKNOWN":
        return None
    picks = []
    events = []
    for step, key in enumerate(ORDER[game["first_pick"]], 1):
        side, kind, ordinal = key
        if kind == "pick":
            picks.append((len(picks) + 1, side, ordinal, slots[key]))
        if full != "UNKNOWN":
            events.append((step, kind, side, ordinal, slots[key]))
    return {
        "pick_order_status": pick,
        "full_draft_order_status": full,
        "picks": picks,
        "events": events,
    }


if __name__ == "__main__":
    with connect() as db:
        for gid in TOURNAMENTS:
            print(gid, reconstruct(db, gid) or "Sin reconstrucción aprobada")
