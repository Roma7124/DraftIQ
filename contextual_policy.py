"""Interactive experimental perspectives; never used by the automatic rival."""

from domain import roles
from matching import match


def relation(item, role=None, kind=None):
    rows = item.get("relations", item["context"])
    return max(
        (
            r
            for r in rows
            if r["stable"]
            and r["n"] > 2
            and r["delta_a"] > 0
            and (role is None or r["role"] == role)
            and (kind is None or r["type"] == kind)
        ),
        key=lambda r: (r["type"] != "indirect", r["n"]),
        default=None,
    )


def reserve_options(required, pool, item, role):
    """Check every single loss among the confirmed choices for an open role."""
    alternatives = {}
    for option in item["options"]:
        slot = option["role"]
        if slot == role:
            continue
        locked = {**required, item["id"]: [slot]}
        remaining = {cid: rs for cid, rs in pool.items() if cid not in locked}
        assured = [
            cid
            for cid, rs in remaining.items()
            if role in rs
            and match(
                {**locked, cid: [role]},
                {k: v for k, v in remaining.items() if k != cid},
                roles,
            )["ok"]
        ]
        if not assured:
            continue
        vulnerable = [
            cid
            for cid in assured
            if not match(
                locked, {k: v for k, v in remaining.items() if k != cid}, roles
            )["ok"]
        ]
        alternatives[slot] = {
            "role": role,
            "options": assured,
            "singleLoss": vulnerable,
        }
    return alternatives


def alternatives(baseline, cohort, candidates, state, opt, reserve):
    if not baseline or not cohort:
        return baseline
    turn = state["turns"][len(state["history"])]
    pick = turn["op"] == "pick"
    chosen = []

    def add(item, intent, reason=None, proof=None, option=None, scenario=None):
        if any(x["id"] == item["id"] for x in chosen):
            return
        chosen.append(
            {
                **item,
                "intent": intent,
                "reason": reason or item["reason"],
                "usedRelation": proof,
                "intentRole": option,
                "reserve": scenario,
            }
        )

    first = baseline[0]
    add(
        first,
        "prioridad" if first["reason"] in ("Bans", "Presencia") else first["reason"],
    )
    if pick:
        represented = {o["role"] for o in first["options"]}
        # Explore a distinct viable role, with empirical direct/synergy/indirect evidence
        # before comfort or presence. No global scoring or champion exceptions.
        possibilities = []
        for item in cohort:
            if item["id"] == first["id"]:
                continue
            for o in item["options"]:
                role = o["role"]
                if role in represented:
                    continue
                proof = relation(item, role)
                if not proof and o["source"] != "confirmed":
                    continue
                possibilities.append((item, o, proof))
        if possibilities:
            item, o, proof = max(
                possibilities,
                key=lambda p: (
                    p[2] is not None,
                    p[2]["type"] != "indirect" if p[2] else False,
                    p[2]["n"] if p[2] else 0,
                    p[1]["grade"] == "S",
                    p[0]["count"],
                ),
            )
            role = o["role"]
            add(item, "completar " + role, "Cubrir " + role, proof, role)
            if reserve:
                ranked = []
                for alt in baseline:
                    if alt["id"] == item["id"]:
                        continue
                    for slot, scenario in reserve_options(*reserve, alt, role).items():
                        ranked.append((alt, slot, scenario))
                if ranked:
                    alt, slot, scenario = max(
                        ranked,
                        key=lambda r: (
                            not r[2]["singleLoss"],
                            len(r[2]["options"]),
                            r[0]["count"],
                        ),
                    )
                    same = next((row for row in chosen if row["id"] == alt["id"]), None)
                    if same:
                        same.update(
                            intent="reservar " + role,
                            intentRole=slot,
                            reserve=scenario,
                            reason="Reservar " + role,
                        )
                    else:
                        add(
                            alt,
                            "reservar " + role,
                            "Reservar " + role,
                            option=slot,
                            scenario=scenario,
                        )
                    if scenario["singleLoss"]:
                        chosen.sort(key=lambda row: row["id"] != item["id"])
    else:
        if turn["ours"] and opt.mode != "meta":
            from recommend import pool_details

            declared = []
            for x in candidates:
                if x["id"] == first["id"]:
                    continue
                for o in x["options"]:
                    detail = pool_details(
                        state.get("rival", {}).get(o["role"]), o["role"], x["id"]
                    )
                    if detail["verified"]:
                        declared.append((x, o, detail["manual_grade"]))
            if declared:
                x, o, grade = max(
                    declared,
                    key=lambda row: (("B", "A", "S").index(row[2]), row[0]["count"]),
                )
                add(x, "pool rival", "Pool rival confirmado " + grade, option=o["role"])
        for kind, label in (
            ("direct", "Protección"),
            ("synergy", "Ruptura de sinergia"),
        ):
            options = [
                (x, r)
                for x in candidates
                if all(x["id"] != y["id"] for y in chosen)
                and (r := relation(x, kind=kind)) is not None
            ]
            if options:
                x, r = max(options, key=lambda pair: pair[1]["n"])
                add(x, label, label, r, r["role"])
    for item in baseline:
        if len(chosen) >= 3 and any(x["intent"] == item["reason"] for x in chosen):
            continue
        proof = None
        if item["reason"] in (
            "Respuesta",
            "Protección",
            "Sinergia",
            "Ruptura de sinergia",
        ):
            kind = (
                "direct" if item["reason"] in ("Respuesta", "Protección") else "synergy"
            )
            proof = max(
                (
                    r
                    for r in item["context"]
                    if r["type"] == kind
                    and r["stable"]
                    and r["delta_a"] > 0
                    and (kind != "direct" or r["known"])
                ),
                key=lambda r: r["n"],
                default=None,
            )
        add(item, item["reason"], proof=proof)
    return chosen[:5]
