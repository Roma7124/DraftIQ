"""One deterministic local training move using only public draft events."""

import sqlite3
from fractions import Fraction

from domain import roles, sequence
from position_profile import weakest_first
from recommend import Options, assignments, candidate_set, scoped


def _relation(candidates, kind):
    # Require a single plausible public role and the existing leave-one-out check.
    # A conflicting stable association on that role prevents forcing this perspective.
    best = None
    for item in candidates:
        for pair in item["context"]:
            if (
                pair["type"] != kind
                or not pair["unambiguous"]
                or not pair["stable"]
                or pair["delta_a"] <= 0
            ):
                continue
            if any(
                v["role"] == pair["role"]
                and v["stable"]
                and v["unambiguous"]
                and v["delta_a"] < 0
                for v in item["context"]
            ):
                continue
            if best is None or pair["n"] > best[1]["n"]:
                best = (item, pair)
    return best


def _select(report, catalog, positional=False):
    # Candidates already sort by meta count, name and ID. max keeps that order on ties.
    turn = report["turn"]
    pick = turn["op"] == "pick"
    options = report["candidates"]
    if not options:
        return None
    contextual = (pick and turn["pickLabel"] != "B1") or turn["phase"] == 2
    if contextual:
        for relation, reason in (
            ("direct", "Respuesta" if pick else "Protección"),
            ("synergy", "Sinergia" if pick else "Ruptura de sinergia"),
        ):
            best = _relation(options, relation)
            if best:
                item, row = best
                other = catalog[str(row["other"])]["name"]
                note = (
                    f"{row['role']} · {other} {row['other_role']} (rol inferido) · "
                    f"{row['wins']}/{row['n']} victorias · Δ {row['delta_a']:+.1f} pp frente a base N {row['base_a']['n']}"
                )
                return item, reason, note
    if pick and contextual:

        def flexibility(x):
            if not positional:
                return len(x["options"])
            distribution = report["public_roles"].get(x["id"], {})
            total = sum(distribution.values())
            possible = [distribution.get(o["role"], 0) for o in x["options"]]
            return (
                (Fraction(sum(possible) - max(possible), total), total)
                if total and possible
                else (Fraction(0), 0)
            )

        flex = max(options, key=flexibility)
        if len(flex["options"]) > 1:
            note = ", ".join(f"{o['role']} {o['sample']}" for o in flex["options"])
            return (
                flex,
                "Flexibilidad",
                f"Picks por rol · {note} en {flex['roleTotal']} partidas",
            )
    if not pick and contextual:
        supported = ((item, o) for item in options for o in item["options"])
        best = max(supported, key=lambda x: x[1]["sample"], default=None)
        if best and best[1]["sample"]:
            item, o = best
            return (
                item,
                "Denegación por posición",
                f"{o['role']} · {o['sample']}/{item['roleTotal']} picks en rol disponible",
            )
    first = options[0]
    if first["count"]:
        label = "Presencia" if pick else "Bans"
        return first, label, f"{label} {first['count']}/{first['total']} partidas"
    secondary = max(options, key=lambda x: x["secondary"])
    if secondary["secondary"]:
        label = "Bans" if pick else "Presencia"
        return (
            secondary,
            label,
            f"{label} {secondary['secondary']}/{secondary['secondaryTotal']} partidas",
        )
    return None


def preserve_positions(report, history, catalog):
    samples = report["public_roles"]
    actor = report["turn"]["ours"]
    prior = [x for x in history if x["op"] == "pick" and x["ours"] == actor]

    def available(cid):
        return [r for r in roles if samples.get(cid, {}).get(r)] or roles

    paths = assignments(prior, available)
    if not paths:
        return {**report, "candidates": []}
    quality = [weakest_first(p, samples) for p in paths]
    best_before = max(quality)
    retaining = []
    for item in report["candidates"]:
        viable = [
            (score, o, p)
            for p, score in zip(paths, quality, strict=True)
            for o in item["options"]
            if o["role"] not in p.values()
        ]
        if not viable:
            continue
        best = max(score for score, _, _ in viable)
        kept = [
            o
            for o in item["options"]
            if any(score == best and opt is o for score, opt, _ in viable)
        ]
        contexts = [
            v for v in item["context"] if any(o["role"] == v["role"] for o in kept)
        ]
        before = [
            p for p, score in zip(paths, quality, strict=True) if score == best_before
        ]
        after = [p for score, _, p in viable if score == best]
        changes = []
        for x in prior:
            cid = x["id"]
            former = {p[cid] for p in before}
            later = {p[cid] for p in after}
            if former.isdisjoint(later):
                changes.append(
                    catalog[cid]["name"]
                    + " "
                    + " / ".join(sorted(former))
                    + " → "
                    + " / ".join(sorted(later))
                )
        retaining.append(
            (
                best,
                {**item, "options": kept, "context": contexts, "role_changes": changes},
            )
        )
    best = max((q for q, _ in retaining), default=())
    return {**report, "candidates": [item for q, item in retaining if q == best]}


def decide(
    history,
    side,
    blocked,
    catalog,
    competitive_path,
    *,
    scope=None,
    policy="relative",
    role_locks=None,
):
    turns = sequence(side)
    index = len(history)
    if index >= len(turns) or turns[index]["ours"]:
        return None
    # Ignore role values in the event log. Only explicit rival locks may constrain this draft.
    public = {
        "turns": turns,
        "blocked": list(blocked),
        "history": [
            {
                **turns[i],
                "id": entry["id"],
                "role": (
                    (role_locks or {}).get(entry["id"])
                    if not turns[i]["ours"]
                    else None
                ),
            }
            for i, entry in enumerate(history)
        ],
    }
    try:
        report = candidate_set(
            public,
            catalog,
            scoped(Options(rev=0, mode="meta"), scope),
            competitive_path,
            None,
            public_roles=policy == "relative",
        )
    except (sqlite3.Error, ValueError, OSError):
        return None
    if report["turn"]["op"] == "pick" and policy == "relative":
        report = preserve_positions(report, public["history"], catalog)
    decision = _select(report, catalog, positional=policy == "relative")
    if decision is None:
        return None
    item, reason, note = decision
    if policy == "relative" and report["turn"]["op"] == "pick":
        distribution = report["public_roles"].get(item["id"], {})
        total = sum(distribution.values())
        roles_note = (
            ", ".join(
                f"{o['role']} {distribution.get(o['role'], 0)}/{total}"
                for o in item["options"]
            )
            if total
            else "sin muestra posicional"
        )
        note += " · Roles " + roles_note
        changes = item.get("role_changes", [])
        note += " · " + (
            "Reasignación prevista: " + "; ".join(changes)
            if changes
            else "Sin reasignación obligatoria detectada"
        )
    baseline = report["baseline"]
    return {
        "id": item["id"],
        "reason": reason,
        "evidence": f"OE · {', '.join(report['patches'])} · {note}",
        "baseline": baseline[0]["id"] if baseline else None,
    }
