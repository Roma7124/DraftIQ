"""Bounded in-process receipt cache, durable only when a draft action is saved."""

from collections import OrderedDict
from threading import Lock
from uuid import uuid4


def snapshot(state, options, result):
    fields = ("op", "id", "ours", "role", "pickLabel", "phase")
    choices = []
    for x in result["items"]:
        fields_used = (
            "id",
            "reason",
            "intent",
            "intentRole",
            "reserve",
            "usedRelation",
            "count",
            "total",
            "secondary",
            "secondaryTotal",
            "options",
            "risk",
        )
        item = {k: x[k] for k in fields_used if k in x}
        if not item.get("usedRelation"):
            label = x["reason"]
            if label in ("Respuesta", "Protección", "Sinergia", "Ruptura de sinergia"):
                kind = "direct" if label in ("Respuesta", "Protección") else "synergy"
                item["usedRelation"] = max(
                    (
                        r
                        for r in x["context"]
                        if r["type"] == kind
                        and r["stable"]
                        and r["delta_a"] > 0
                        and (kind != "direct" or r["known"])
                    ),
                    key=lambda r: r["n"],
                    default=None,
                )
        if x["reason"] in ("Frecuencia de turno", "Ordinal de equipo"):
            item["rotation"] = result["explorer"]["entries"][x["id"]]["rotation"]
        choices.append(item)
    return {
        "schema": 1,
        "engine": "7.8.1",
        "revision": state["rev"],
        "options": options.model_dump(),
        "scope": result.get("evidenceScope"),
        "board": [{k: a[k] for k in fields if k in a} for a in state["history"]],
        "blocked": state["blocked"],
        "side": state["config"]["side"],
        "turn": result.get("turn"),
        "pools": {k: state[k] for k in ("team", "rival", "links")},
        "choices": choices,
        "warnings": result.get("warnings", []),
    }


class Receipts:
    def __init__(self):
        self._cache = OrderedDict()
        self._lock = Lock()

    def remember(self, value):
        token = uuid4().hex
        with self._lock:
            self._cache[token] = value
            if len(self._cache) > 32:
                self._cache.popitem(last=False)
        return token

    def find(self, token, revision):
        with self._lock:
            value = self._cache.get(token)
            return value if value and value["revision"] == revision else None
