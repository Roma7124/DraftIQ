"""Deterministic perspectives. Never mutate the draft or predict its result."""

import sqlite3
from collections import defaultdict
from functools import cache
from math import sqrt
from statistics import NormalDist
from typing import Literal

from pydantic import BaseModel

import personal
from competitive import conditional
from competitive.database import connect, window
from competitive.statistics import analyze, relationships
from domain import Role, roles
from matching import match


class Options(BaseModel):
    rev: int
    policy: Literal["baseline", "A", "B"] = "baseline"
    relation_window: Literal["target", "3patch", "5patch", "90d", "180d"] = "target"
    capture: bool = False
    mode: Literal["meta", "personal", "tournament"] = "personal"
    training: bool = False
    patches: list[str] | None = None
    target: bool = False
    league: str | None = None
    role: Role | None = None
    side: Literal["Blue", "Red"] | None = None


def freeze_scope(q, db_path):
    use_target = q.target or q.mode == "tournament"
    try:
        with connect(db_path) as db:
            patches = window(
                db, None if use_target else q.patches, use_target=use_target
            )
    except (sqlite3.Error, ValueError, OSError):
        # Offline manual drafting remains usable and must not drift to latest on recovery.
        patches = []
    return {
        "patches": patches,
        "league": q.league,
        "side": q.side,
        "role": q.role,
        "target": use_target,
    }


def scoped(q, scope):
    if scope is None:
        return q
    if not scope["patches"]:
        raise ValueError("Ámbito competitivo sin datos al iniciar la partida")
    return q.model_copy(update={**scope, "target": False})


def wilson(w, n):
    if not n:
        return None
    z = NormalDist().inv_cdf(0.975)
    p = w / n
    mid = p + z * z / (2 * n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [100 * max(0, min(1, v / (1 + z * z / n))) for v in (mid - half, mid + half)]


def stable(row):
    # Removing either possible outcome also changes the inclusive champion base.
    n, w = row["n"], row["wins"]
    base = row["base_a"]
    total = base["n"]
    wins = round(base["wr"] * total / 100)
    if n <= 1 or n >= total:
        return False
    sign = w * total - wins * n
    return all(
        sign * ((w - i) * (total - 1) - (wins - i) * (n - 1)) > 0
        for i, count in [(1, w), (0, n - w)]
        if count
    )


def assignments(picks, allowed):
    paths = [{}]
    for x in picks:
        options = [x["role"]] if x["role"] else allowed(x["id"])
        paths = [
            {**path, x["id"]: r}
            for path in paths
            for r in options
            if r not in path.values()
        ]
    return paths


def pool_details(player, role, cid, allow=True):
    if not player:
        return {
            "manual_grade": None,
            "verified": False,
            "provisional": None,
            "provisional_active": False,
        }
    manual = player.get("pool", {}).get(cid)
    proposal = player.get("suggestions", {}).get(role, {}).get(cid)
    return {
        "manual_grade": manual,
        "verified": manual in ("S", "A", "B")
        and (player.get("status") == "CONFIRMED" or cid in player.get("confirmed", [])),
        "provisional": proposal
        if manual is None and proposal in ("S", "A", "B")
        else None,
        "provisional_active": bool(
            allow
            and manual is None
            and player.get("use_suggestions")
            and proposal in ("S", "A", "B")
        ),
    }


def declaration(player, role, cid, allow=True):
    return (
        player.get("pool", {}).get(cid)
        or (
            player.get("suggestions", {}).get(role, {}).get(cid)
            if allow
            and player.get("use_suggestions")
            and player.get("suggestions", {}).get(role, {}).get(cid) in ("S", "A", "B")
            else None
        )
        or "?"
    )


def candidate_set(
    state,
    catalog,
    opt,
    db_path,
    personal_path,
    *,
    history_stats=False,
    check_completion=True,
    public_roles=False,
):
    turns = state["turns"]
    h = state["history"]
    if len(h) >= len(turns):
        return {"items": [], "baseline": [], "finished": True}
    turn = turns[len(h)]
    actor = turn["ours"]
    pick = turn["op"] == "pick"
    focus = actor if pick else not actor
    consecutive = (
        pick
        and len(h) + 1 < len(turns)
        and turns[len(h) + 1]["op"] == "pick"
        and turns[len(h) + 1]["ours"] == actor
    )
    selected = {x["id"]: x for x in h if x["op"] == "pick"}
    used = {x["id"] for x in h}.union(state.get("blocked", ()))
    target = opt.target or opt.mode == "tournament" and state.get("scope") is None
    patches = None if target else opt.patches
    pairs = defaultdict(list)
    relation_scope = None
    with connect(db_path) as db:
        db.execute("BEGIN")
        meta = analyze(db, patches, opt.league, None, opt.side, target)
        if history_stats:
            sample = conditional.opportunities(
                db, meta["filters"]["patches"], opt.league, opt.side, turns, h, catalog
            )
        if selected:
            for row in relationships(
                db, None, patches, opt.league, None, opt.side, target, against=selected
            )["rows"]:
                pairs[str(row["anchor"])].append(row)
        if history_stats and opt.policy != "baseline" and selected:
            from competitive.database import target as competition_target
            from draft_context import relation_window

            scope = state.get("scope") or {}
            objective = scope.get("context_target") or (
                scope["patches"][0]
                if scope.get("target") and scope.get("patches")
                else competition_target(db)
            )
            if objective:
                labels, since, end = relation_window(
                    db, objective, opt.relation_window, scope.get("context_cutoff")
                )
                if labels and end:
                    empirical = relationships(
                        db,
                        None,
                        labels,
                        opt.league,
                        None,
                        opt.side,
                        against=selected,
                        since=since,
                        until=end,
                    )
                    relation_scope = {
                        "window": opt.relation_window,
                        "patches": labels,
                        "since": since,
                        "cutoff": end,
                        "league": opt.league,
                        "side": opt.side,
                        "eligible": empirical["eligible"],
                    }
                    for row in empirical["rows"]:
                        pairs[str(row["anchor"])].append({**row, "experimental": True})
    observed = {}
    warnings = list(meta["warnings"])
    if opt.mode != "meta" and personal_path:
        for ours, key in [(True, "team"), (False, "rival")]:
            for slot, player in state[key].items():
                name = player["name"].casefold()
                try:
                    data = personal.history(
                        personal_path, state["links"].get(name, name), slot
                    )
                except sqlite3.Error:
                    warnings.append("PERSONAL_OFFLINE")
                    continue
                for row in data.get("rows", []):
                    observed[ours, slot, row["id"]] = row

    def grade(ours, r, c):
        if not ours or opt.mode == "meta":
            return "?"
        return declaration(
            state.get("team", {}).get(r, {}), r, c, opt.mode == "personal"
        )

    def evidence(ours, c):
        counts = meta["rows"].get(c, {}).get("roles", {})
        return [
            r
            for r in roles
            if counts.get(r)
            or (ours, r, c) in observed
            or grade(ours, r, c) in ("S", "A", "B")
        ]

    def allowed(ours, c):
        options = evidence(ours, c) or roles
        return [r for r in options if grade(ours, r, c) != "C"]

    def current_options(ours, c):
        # A legal committed pick remains mandatory. New-pick policy is applied below.
        return evidence(ours, c) or roles

    def confirmed(r, c):
        details = pool_details(state.get("team", {}).get(r, {}), r, c, False)
        return details["verified"] and details["manual_grade"] in (
            ("S", "A", "B") if opt.training else ("S", "A")
        )

    def source(r, cid, g):
        if focus and opt.mode != "meta" and g in ("S", "A", "B"):
            player = state["team"][r]
            if confirmed(r, cid):
                return "confirmed"
            return "pending" if cid in player.get("pool", {}) else "provisional"
        if (focus, r, cid) in observed:
            return "observed"
        if meta["rows"].get(cid, {}).get("roles", {}).get(r):
            return "competitive"
        return "unknown"

    paths = {
        ours: assignments(
            [x for x in selected.values() if x["ours"] == ours],
            lambda c, ours=ours: current_options(ours, c),
        )
        for ours in (True, False)
    }
    if not paths[focus]:
        warnings.append("NO_ASSIGNMENT")
    if opt.mode == "tournament" and focus and pick:
        warnings.append("CONFIRMED_ONLY")
    if target and not meta["n"]["games"]:
        warnings.append("TARGET_EMPTY")
    if any(not x["role"] and not evidence(x["ours"], c) for c, x in selected.items()):
        warnings.append("UNKNOWN_ROLE")
    if not pick and opt.mode != "meta" and not any(k[0] == focus for k in observed):
        warnings.append("NO_SCOUT")
    metric = "presence_count" if pick else "bans"
    denominator = meta["n"]["presence" if pick else "bans"]
    unambiguous = {
        c
        for c, x in selected.items()
        if evidence(x["ours"], c) and len({path[c] for path in paths[x["ours"]]}) == 1
    }
    candidates = []
    baseline = []
    diagnostics = {}
    prior = {x["id"]: x["op"] for x in h}
    blocked = set(state.get("blocked", ()))
    for cid, champ in catalog.items():
        stats = meta["rows"].get(cid, {})
        count = stats.get(metric, 0)
        item = {
            "id": cid,
            "count": count,
            "total": denominator,
            "name": champ.get("name", cid),
        }
        supported = evidence(focus, cid)
        if history_stats:
            diagnostics[cid] = {
                **item,
                "legal": cid not in used,
                "blockers": [
                    *(
                        {"pick": ["USED_PICK"], "ban": ["USED_BAN"]}.get(
                            prior.get(cid), []
                        )
                    ),
                    *(["FEARLESS"] if cid in blocked else []),
                ],
                "roles": {
                    r: {
                        "competitive": stats.get("roles", {}).get(r, 0),
                        "personal": (observed.get((focus, r, cid)) or {}).get("n", 0),
                        "grade": grade(focus, r, cid),
                        "provisional": focus
                        and grade(focus, r, cid) != "?"
                        and cid not in state["team"][r]["pool"],
                        "source": source(r, cid, grade(focus, r, cid)),
                        "blockedBy": [],
                    }
                    for r in roles
                },
            }
        if cid in used:
            continue
        if count and (not opt.role or stats.get("roles", {}).get(opt.role)):
            baseline.append(item)
        possible = []
        for r in roles:
            g = grade(focus, r, cid)
            denied = []
            if g == "C":
                denied.append("POOL_C")
            if (
                history_stats
                and pick
                and focus
                and opt.mode == "personal"
                and g == "B"
                and not opt.training
            ):
                denied.append("B_DISABLED")
            if opt.role and r != opt.role:
                denied.append("ROLE_FILTER")
            if pick and focus and opt.mode == "tournament" and not confirmed(r, cid):
                denied.append("POOL_UNCONFIRMED")
            if r not in supported and (pick or opt.role or supported):
                denied.append("NO_ROLE_EVIDENCE")
            if not any(r not in path.values() for path in paths[focus]):
                denied.append("NO_FREE_ROLE")
            if history_stats:
                diagnostics[cid]["roles"][r]["blockedBy"] = denied
            # The role filter applies to the first pick, but a partner can fill another role.
            if any(code != "ROLE_FILTER" or not consecutive for code in denied):
                continue
            possible.append(
                {
                    "role": r,
                    "grade": g,
                    "source": source(r, cid, g),
                    "provisional": focus
                    and g != "?"
                    and cid not in state["team"][r]["pool"],
                    "sample": stats.get("roles", {}).get(r, 0),
                    "personal": observed.get((focus, r, cid)),
                }
            )
        if not possible:
            continue
        valid = {x["role"] for x in possible}
        context = []
        for row in pairs[cid]:
            other = str(row["other"])
            ally = selected[other]["ours"] == focus
            if (row["type"] == "synergy") != ally or row["role"] not in valid:
                continue
            if not any(
                path[other] == row["other_role"]
                and (not ally or row["role"] not in path.values())
                for path in paths[selected[other]["ours"]]
            ):
                continue
            context.append(
                {
                    **row,
                    "stable": stable(row),
                    "known": bool(selected[other]["role"]),
                    "unambiguous": other in unambiguous,
                    "interval": wilson(row["wins"], row["n"]),
                }
            )
        risk = (
            [
                r
                for r in roles
                if grade(actor, r, cid) in ("S", "A")
                and any(r not in path.values() for path in paths[actor])
            ]
            if not pick
            else []
        )
        candidates.append(
            {
                **item,
                "secondary": stats.get("bans" if pick else "presence_count", 0),
                "secondaryTotal": meta["n"]["bans" if pick else "presence"],
                "roleTotal": meta["n"]["role_games"],
                "options": possible if supported else [],
                "risk": risk,
                "context": [row for row in context if not row.get("experimental")],
                **(
                    {"relations": [row for row in context if row.get("experimental")]}
                    if history_stats and opt.policy != "baseline"
                    else {}
                ),
            }
        )

    def priority(x):
        return (-x["count"], x["name"], x["id"])

    exact = history_stats and check_completion and pick and actor and opt.mode != "meta"
    future = {}
    fixed = {}
    if exact:
        fixed = {
            cid: [x["role"]] if x["role"] else current_options(True, cid)
            for cid, x in selected.items()
            if x["ours"]
        }
        for cid in sorted(catalog.keys() - used):
            poss = [
                r
                for r in evidence(True, cid)
                if grade(True, r, cid) != "C"
                and (grade(True, r, cid) != "B" or opt.training)
                and (opt.mode != "tournament" or confirmed(r, cid))
            ]
            if poss:
                future[cid] = poss

    @cache
    def completion(*locked):
        required = {**fixed, **{cid: [r] for cid, r in locked}}
        return match(
            required, {k: v for k, v in future.items() if k not in required}, roles
        )

    if exact and not paths[True]:
        conflict = match(fixed, {}, roles)
        for cid, entry in diagnostics.items():
            if cid not in used:
                entry["conflict"] = {
                    "slots": conflict["slots"],
                    "champions": [
                        catalog[c].get("name", c)
                        for c in conflict["vertices"]
                        if c in catalog
                    ],
                }

    if exact:
        initial = candidates
        candidates = []
        for x in initial:
            cid = x["id"]
            options = []
            for o in x["options"]:
                r = o["role"]
                audit = completion((cid, r))
                if audit["ok"]:
                    options.append(o)
                    continue
                detail = diagnostics[cid]["roles"][r]
                detail["blockedBy"].append("NO_COMPLETION")
                detail["completion"] = {
                    "slots": audit["slots"],
                    "champions": [
                        catalog[c].get("name", c)
                        for c in audit["vertices"]
                        if c in catalog
                    ],
                }
            if options:
                valid = {o["role"] for o in options}
                candidates.append(
                    {
                        **x,
                        "options": options,
                        "context": [
                            row for row in x["context"] if row["role"] in valid
                        ],
                    }
                )
            else:
                diagnostics[cid]["blockers"].append("NO_COMPLETION")
        if initial and not candidates:
            warnings.append("NO_COMPLETION")
    candidates.sort(key=priority)
    baseline.sort(key=priority)
    # Keep partner roles intact when only the first pick has an explicit role filter.
    partners = {x["id"]: x["options"] for x in candidates} if consecutive else {}
    free = (
        [set(roles).difference(p.values()) for p in paths[focus]] if consecutive else []
    )

    def fits(x, y):
        for a in partners.get(x, ()):
            if opt.role and a["role"] != opt.role:
                continue
            for b in partners.get(y, ()):
                if (
                    a["role"] != b["role"]
                    and any(a["role"] in slots and b["role"] in slots for slots in free)
                    and (not exact or completion((x, a["role"]), (y, b["role"]))["ok"])
                ):
                    yield a, b

    def pair_roles(x, y):
        return [
            [{k: o[k] for k in ("role", "grade", "provisional")} for o in pair]
            for pair in fits(x, y)
        ]

    if consecutive:
        for x in candidates:
            x["follow"] = any(y != x["id"] and any(fits(x["id"], y)) for y in partners)
    if consecutive and opt.role:
        for x in candidates:
            x["options"] = [o for o in x["options"] if o["role"] == opt.role]
            x["context"] = [v for v in x["context"] if v["role"] == opt.role]
        candidates = [x for x in candidates if x["options"]]
    if consecutive and not any(x.get("follow") for x in candidates):
        warnings.append("NO_FOLLOW")
    if consecutive and any(x.get("follow") for x in candidates):
        if history_stats:
            for x in candidates:
                if not x.get("follow"):
                    diagnostics[x["id"]]["blockers"].append("NO_FOLLOW")
        candidates = [x for x in candidates if x.get("follow")]
    diagnosis = {"codes": [], "positions": [], "committed": []}
    if history_stats and pick and actor:
        missing = []
        for r in roles:
            if not candidates and any(r not in path.values() for path in paths[True]):
                legal = [
                    cid
                    for cid in catalog
                    if cid not in used and r in evidence(True, cid)
                ]
                confirmed_available = (
                    [cid for cid in legal if confirmed(r, cid)]
                    if opt.mode == "tournament"
                    else []
                )
                if opt.mode == "tournament" and not confirmed_available:
                    missing.append(r)
                    if any(confirmed(r, c) for c in blocked):
                        diagnosis["codes"].append("FEARLESS_LIMIT")
                    if not legal:
                        diagnosis["codes"].append("NO_POSITION_CANDIDATES")
                    diagnosis["codes"].append("CONFIRMED_POOL_EMPTY")
                elif not legal:
                    missing.append(r)
                    diagnosis["codes"].append("NO_POSITION_CANDIDATES")
        diagnosis["positions"] = missing
        if opt.mode == "tournament":
            diagnosis["committed"] = [
                x["id"]
                for x in selected.values()
                if x["ours"]
                and not any(
                    confirmed(r, x["id"])
                    for r in ([x["role"]] if x["role"] else evidence(True, x["id"]))
                )
            ]
        if diagnosis["committed"]:
            diagnosis["codes"].append("COMMITTED_OUTSIDE_POOL")
    if history_stats and not candidates:
        if (pick and not any(evidence(actor, c) for c in catalog if c not in used)) or (
            not pick and not denominator
        ):
            diagnosis["codes"].append("NO_STATISTICAL_EVIDENCE")
        if pick and ("NO_COMPLETION" in warnings or not paths[actor]):
            diagnosis["codes"].append("COMPOSITION_IMPOSSIBLE")
    diagnosis["codes"] = sorted(set(diagnosis["codes"]))
    report = {
        "diagnosis": diagnosis,
        "candidates": candidates,
        "baseline": baseline[:5],
        "warnings": sorted(set(warnings)),
        "patches": meta["filters"]["patches"],
        "cutoff": meta["cutoff"],
        "consecutive": consecutive,
        "turn": turn,
        "metric": metric,
    }
    if public_roles:
        report["public_roles"] = {
            cid: row["roles"] for cid, row in meta["rows"].items()
        }
    if history_stats:
        report["explorer"] = {
            "filters": {
                **meta["filters"],
                "role": opt.role,
                "mode": opt.mode,
                "target": target,
                "training": opt.training,
            },
            "roleGames": meta["n"]["role_games"],
            "games": meta["n"]["games"],
            "entries": diagnostics,
        }
        report["conditional"] = conditional.summarize(
            sample, candidates, pair_roles, partners
        )
    if history_stats and (opt.capture or opt.policy != "baseline"):
        report["evidenceScope"] = {
            "meta": meta["filters"],
            "version": meta["version"],
            "cutoff": meta["cutoff"],
            "relations": relation_scope,
        }
    if history_stats and opt.policy == "B" and exact:
        # Reserve scenarios only use team options that the player has confirmed.
        reserve = {
            cid: [r for r in rs if confirmed(r, cid)] for cid, rs in future.items()
        }
        report["reserveInputs"] = (
            fixed,
            {cid: rs for cid, rs in reserve.items() if rs},
        )
    return report


def selection_group(option):
    if option["source"] == "confirmed":
        return "training" if option["grade"] == "B" else "confirmed"
    if option["source"] in ("provisional", "observed", "pending"):
        return "support"
    return "competitive"


def recommend(state, catalog, opt, db_path, personal_path, *, check_completion=True):
    result = candidate_set(
        state,
        catalog,
        opt,
        db_path,
        personal_path,
        history_stats=True,
        check_completion=check_completion,
    )
    if result.get("finished"):
        return result
    candidates = result.pop("candidates")
    turn = result["turn"]
    pick = turn["op"] == "pick"
    chosen = []

    entries = result["explorer"]["entries"]
    eligible = {x["id"]: x for x in candidates}
    for cid, entry in entries.items():
        item = eligible.get(cid)
        entry.update(
            eligible=item is not None,
            options=[o["role"] for o in item["options"]] if item else [],
            perspectives=[],
            outcome="EXCLUDED",
        )

    grouped = turn["ours"] and pick and opt.mode == "personal"
    names = ("confirmed", "training", "support", "competitive")
    group_of = (
        {
            x["id"]: next(
                (
                    g
                    for g in names
                    if any(selection_group(o) == g for o in x["options"])
                ),
                "competitive",
            )
            for x in candidates
        }
        if grouped
        else {}
    )
    active_group = next((g for g in names[:-1] if g in group_of.values()), None)
    if grouped:
        result["personalization"] = active_group or "explore"
        for cid, g in group_of.items():
            entries[cid]["group"] = g

    def active_view(x):
        options = [o for o in x["options"] if selection_group(o) == active_group]
        return {
            **x,
            "options": options,
            "context": [
                r for r in x["context"] if any(r["role"] == o["role"] for o in options)
            ],
        }

    def choose(reason, key):
        excluded = {a["id"] for a in chosen}
        group = []
        for i, x in enumerate(candidates):
            value = key(x)
            if value:
                entries[x["id"]]["perspectives"].append(reason)
                if x["id"] not in excluded and (
                    not grouped or group_of[x["id"]] == active_group
                ):
                    item = active_view(x) if grouped else x
                    if selected_value := key(item):
                        group.append((selected_value, i, item))
        if group:
            _, _, x = max(group, key=lambda t: (t[0], -t[1]))
            chosen.append({**x, "reason": reason})

    def support(x, kind):
        return max(
            (
                v["n"]
                for v in x["context"]
                if v["type"] == kind
                and v["stable"]
                and v["delta_a"] > 0
                and (kind != "direct" or v["known"])
            ),
            default=0,
        )

    # Start with a verified direct response within the confirmed cohort when available.
    if grouped and active_group == "confirmed" and turn.get("pickLabel") != "B1":
        choose("Respuesta", lambda x: support(x, "direct"))
    choose("Presencia" if pick else "Bans", lambda x: x["count"])
    if pick:

        def comfort(x):
            choices = [
                (("B", "A", "S").index(o["grade"]), (o["personal"] or {}).get("n", 0))
                for o in x["options"]
                if o["grade"] in ("B", "A", "S")
            ]
            return max(choices, default=())

        if turn["ours"]:
            choose(
                "Confort confirmado",
                lambda x: comfort(
                    {
                        **x,
                        "options": [
                            o for o in x["options"] if o["source"] == "confirmed"
                        ],
                    }
                ),
            )
            if not any(x["reason"] == "Confort confirmado" for x in chosen):
                choose(
                    "Propuesta provisional",
                    lambda x: comfort(
                        {
                            **x,
                            "options": [
                                o for o in x["options"] if o["source"] == "provisional"
                            ],
                        }
                    ),
                )
        if not any(
            x["reason"] in ("Confort confirmado", "Propuesta provisional")
            for x in chosen
        ):
            choose(
                "Experiencia observada",
                lambda x: max(
                    ((o["personal"] or {}).get("n", 0) for o in x["options"]), default=0
                ),
            )
    else:
        choose(
            "Actividad del objetivo",
            lambda x: max(
                ((o["personal"] or {}).get("n", 0) for o in x["options"]), default=0
            ),
        )
    stats = result["conditional"]
    hits = {x["id"]: x["hits"] for x in stats["singles"]}
    # Order-only cohorts are labelled independently. Never combine historical and meta rates.
    choose(
        "Ordinal de equipo" if stats["ordinal"] else "Frecuencia de turno",
        lambda x: hits[x["id"]],
    )
    for kind, label in [
        ("direct", "Respuesta" if pick else "Protección"),
        ("synergy", "Sinergia" if pick else "Ruptura de sinergia"),
    ]:
        if not any(x["reason"] == label for x in chosen):
            choose(label, lambda x, k=kind: support(x, k))
    if pick:
        choose(
            "Flexibilidad", lambda x: len(x["options"]) if len(x["options"]) > 1 else 0
        )
    else:
        choose(
            "Denegación por posición",
            lambda x: (
                max((o["sample"] for o in x["options"]), default=0)
                if turn["phase"] == 2
                else 0
            ),
        )
    if pick and len(chosen) < 3:
        choose(
            "Picks en rol disponible",
            lambda x: max((o["sample"] for o in x["options"]), default=0),
        )
    if len(chosen) < 3:
        choose("Bans observados" if pick else "Presencia", lambda x: x["secondary"])
    if opt.policy != "baseline":
        from contextual_policy import alternatives

        cohort = (
            [
                active_view(x)
                for x in candidates
                if group_of.get(x["id"]) == active_group
            ]
            if grouped
            else candidates
        )
        chosen = alternatives(
            chosen, cohort, candidates, state, opt, result.pop("reserveInputs", None)
        )
        result["policy"] = opt.policy
    if not chosen:
        result["warnings"].append("INSUFFICIENT")
    selected_reasons = {x["id"]: x["reason"] for x in chosen}
    visible = {x["id"] for x in chosen[:5]}
    historical = {row["id"]: row for row in stats["singles"]}
    for cid in eligible:
        entry = entries[cid]
        entry["outcome"] = (
            "VISIBLE"
            if cid in visible
            else "LIMIT"
            if cid in selected_reasons
            else "SECONDARY"
            if grouped and group_of[cid] != active_group
            else "OUTRANKED"
            if entry["perspectives"]
            else "NO_SELECTION_SIGNAL"
        )
        entry["selectedReason"] = selected_reasons.get(cid)
        entry["rotation"] = historical[cid] if stats["matched"] else None
    stats["singles"] = [
        row
        for i, row in enumerate(stats["singles"])
        if stats["matched"] and ((i < 5 and row["hits"]) or row["id"] in visible)
    ]
    return {**result, "items": chosen[:5]}
