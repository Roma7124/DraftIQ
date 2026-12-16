"""Role-specific proposals, separate from manual declarations."""

import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime

from personal import DAY
from recommend import wilson


def classify(rows):
    # Last third of active dates, not of elapsed time.
    days = sorted({day for _, day, _ in rows})
    if not days:
        return []
    recent = days[2 * len(days) // 3 :]
    samples = defaultdict(set)
    wins = Counter()
    counts = Counter()
    for cid, day, won in rows:
        samples[cid].add(day)
        wins[cid] += won
        counts[cid] += 1
    result = []
    for cid, n in counts.most_common():
        active = samples[cid]
        current = active.intersection(recent)
        previous = active.difference(recent)
        lead = n - 1 > max((v for k, v in counts.items() if k != cid), default=0)
        if len(active) < 2 or not current:
            grade = "?"
        elif not previous:
            grade = "B"
        elif lead:
            grade = "S"
        else:
            grade = "A"
        result.append(
            {
                "id": cid,
                "grade": grade,
                "n": n,
                "total": len(rows),
                "wins": wins[cid],
                "days": len(active),
                "active": len(days),
                "recent": len(current),
                "start": recent[0],
                "last": max(active),
                "interval": wilson(wins[cid], n),
            }
        )
    return result


def proposals(path, alias, role, now=None):
    if not path or not path.exists():
        return []
    now = now if now is not None else int(datetime.now(UTC).timestamp() * 1000)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            """SELECT champ,date(started/1000,'unixepoch','-4 hours'),won
          FROM appearances JOIN games ON game=id JOIN accounts USING(uid)
          WHERE alias=? AND role=? AND excluded IS NULL AND queue=420 AND started BETWEEN ? AND ?
          ORDER BY started,game""",
            (alias, role, now - 90 * DAY, now),
        ).fetchall()
    result = classify(rows)
    # Recompute the player's active dates too, since dropping a game may move the boundary.
    fragile = set()
    for i in range(len(rows)):
        reduced = {x["id"]: x["grade"] for x in classify(rows[:i] + rows[i + 1 :])}
        fragile.update(
            x["id"] for x in result if reduced.get(x["id"], "?") != x["grade"]
        )
    for x in result:
        x["stable"] = x["id"] not in fragile
    return result
